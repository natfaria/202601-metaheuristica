"""
Ponto de entrada principal para o Projeto de Heurísticas - CVRP.

Pipeline completo via Multi-Start C&W(λ): para cada λ em {0.6…1.4} constrói
uma solução com Clarke & Wright parametrizado e aplica o pipeline de busca
local 2-Opt → Shift → Swap → 2-Opt* → 2-Opt, retendo a melhor solução.
"""
import glob
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))

from parser import read_vrp_with_sol
from construction import clarke_wright, multi_start_clarke_wright
from local_search import run_2opt, run_shift, run_swap, run_2opt_star
from utils import salvar_solucao, CSVReportWriter, format_result_line, get_result_headers


def _run_pipeline(sol):
    """
    Aplica o pipeline completo de busca local a uma solução do CVRP.

    Encadeia os cinco operadores de refinamento na ordem óptima determinada
    pela análise do espaço de vizinhança de cada operador::

        2-Opt → Shift → Swap → 2-Opt* → 2-Opt

    Parameters
    ----------
    sol : Solution
        Solução inicial (geralmente produzida por uma heurística construtiva).
        Modificada in-place pelos operadores de busca local.

    Returns
    -------
    Solution
        Solução refinada após convergência de todos os operadores.

    Notes
    -----
    Ordem de aplicação e justificação:

    1. **2-Opt (inicial)** — elimina cruzamentos intra-rota imediatamente após
       a construção, antes dos operadores inter-rota verem a solução.
    2. **Shift** — redistribuição grosseira de clientes individuais entre
       rotas; aproveita a liberdade de capacidade antes que o Swap a consuma.
    3. **Swap (1,1)** — troca bilateral fina de clientes quando o Shift já
       convergiu.
    4. **2-Opt*** — troca de sufixos entre pares de rotas; supera a barreira
       de capacidade do Swap ao compensar cargas de forma agregada.
    5. **2-Opt (final)** — recorrente para eliminar cruzamentos intra-rota
       reintroduzidos pelas trocas de sufixos do 2-Opt*.
    """
    sol = run_2opt(sol)
    sol = run_shift(sol)
    sol = run_swap(sol)
    sol = run_2opt_star(sol)
    sol = run_2opt(sol)
    return sol


def run_all_instances(folder_path: str):
    """
    Executa o pipeline de otimização Multi-Start para todas as instâncias .vrp
    encontradas em ``folder_path``.

    Pipeline por instância
    ----------------------
    1. Leitura via ``read_vrp_instance``.
    2. Multi-Start Clarke & Wright (``multi_start_clarke_wright``): constrói
       soluções com λ ∈ {0.6, 0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.3, 1.4} e
       aplica o pipeline de busca local ``_run_pipeline`` (2-Opt → Shift →
       Swap → 2-Opt* → 2-Opt) a cada arranque, retendo a solução de menor
       custo e o λ correspondente.
    3. Salvamento do arquivo ``.sol`` individual via ``salvar_solucao``.

    Saídas produzidas
    -----------------
    * Tabela formatada por instância no terminal.
    * ``resultados_heuristics.csv`` com colunas separadas por ``;``,
      contendo o melhor λ, custo final, tempo, viabilidade, ótimo e gap.
    * ``solution_<grupo>_heuristics.txt`` com a mesma tabela em arquivo texto.
    * Um arquivo ``.sol`` por instância dentro de
      ``solutions/heuristics/<grupo>/``.


    Parameters
    ----------
    folder_path : str
        Caminho para a pasta que contém os arquivos ``.vrp``.
        O nome da pasta (``basename``) é usado como identificador do
        grupo nas subpastas de saída e nos nomes dos relatórios.
    """
    padrao = os.path.join(folder_path, "*.vrp")
    arquivos = glob.glob(padrao)
    arquivos.sort()

    if not arquivos:
        print(f"Erro: Nenhuma instância encontrada em {folder_path}")
        return

    # Preparação de pastas
    grupo = os.path.basename(folder_path)
    pasta_projeto = os.path.join("solutions", "heuristics")
    pasta_solucoes_grupo = os.path.join(pasta_projeto, grupo)
    
    os.makedirs(pasta_projeto, exist_ok=True)
    
    csv_header, cabecalho, sep = get_result_headers("Heuristics")

    print("\n" + "="*len(cabecalho))
    print(f"EXECUÇÃO PROJETO HEURÍSTICAS - GRUPO {grupo}")
    print("="*len(cabecalho))
    print(cabecalho)
    print(sep)

    with CSVReportWriter(pasta_projeto, f"resultados_heuristics_{grupo}.csv", csv_header) as writer:
        # Cria pasta de soluções para salvar .sol por grupo
        os.makedirs(pasta_solucoes_grupo, exist_ok=True)
        
        for filepath in arquivos:
            nome_arquivo = os.path.basename(filepath)
            nome_base = os.path.splitext(nome_arquivo)[0]
            
            print(f" -> Processando {nome_arquivo}...", end="\r")
            
            try:
                # Otimização via Multi-Start C&W(λ)
                problem = read_vrp_with_sol(filepath)
                sol, best_lam, tempo_total = multi_start_clarke_wright(problem, _run_pipeline)
                custo_final = sol.total_cost
                viavel = sol.is_feasible()
                
                # 1. Guardar ficheiro .sol individual apenas se viável
                if viavel:
                    salvar_solucao(sol, nome_base, pasta_solucoes_grupo)

                # Formatação centralizada de resultado
                _, linha_csv_base = format_result_line(
                    instance_name=nome_arquivo,
                    dimension=problem.dimension,
                    capacity=problem.capacity,
                    initial_cost=0,  # Não temos custo inicial em heurísticas
                    final_cost=custo_final,
                    elapsed_time=tempo_total,
                    is_feasible=viavel,
                    optimal_value=problem.optimal_value,  # BKS do .vrp COMMENT
                    num_vehicles=len(sol.routes),
                )

                # Customiza para Heurísticas: insere coluna de best_lambda
                # Original CSV: "Instancia;Dim;Cap;InitCost;FinalCost;Tempo;Viavel;Veiculos;Otimo;Gap"
                # Nova com Best_Lambda: "Instancia;Dim;Cap;Best_Lambda;FinalCost;Tempo;Viavel;Veiculos;Otimo;Gap"
                partes = linha_csv_base.split(';')
                linha_csv = f"{partes[0]};{partes[1]};{partes[2]};{best_lam:.1f};{partes[4]};{partes[5]};{partes[6]};{partes[7]};{partes[8]};{partes[9]}"
                
                # 2. Escrever no CSV
                writer.write_row(linha_csv)
                
                # 3. Montar a linha da tabela com lambda extra
                v_status = partes[6]
                otimo_str = partes[8]
                gap_str = partes[9]
                veiculos_str = partes[7]
                linha = (f"{nome_arquivo:<15} | {problem.dimension:<3} | {problem.capacity:<3} | {best_lam:<6.1f} | "
                         f"{custo_final:<7} | {tempo_total:<7.3f} | {v_status:<1} | {veiculos_str:<4} | {otimo_str:<6} | {gap_str}")
                
                print(linha)
                
            except Exception as e:
                print(f"{nome_arquivo:<15} | ERRO: {e}")

        print(sep)
        print(f"Relatório salvo em: {writer.get_filepath()}")

if __name__ == "__main__":
    run_all_instances("instances/A")