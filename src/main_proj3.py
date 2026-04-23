"""
Ponto de entrada principal para o Projeto 3 - CVRP.
Pipeline completo via Multi-Start C&W(λ): para cada λ em {0.6…1.4} constrói
uma solução com Clarke & Wright parametrizado e aplica o pipeline de busca
local 2-Opt → Shift → Swap → 2-Opt* → 2-Opt, retendo a melhor solução.
"""
import os
import glob
import time
from parser import read_vrp_instance
from construction import clarke_wright, multi_start_clarke_wright
from local_search import run_2opt, run_shift, run_swap, run_2opt_star
from utils import salvar_solucao  # <--- Importando da sua nova caixa de ferramentas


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
    * ``resultados_projeto3.csv`` com colunas separadas por ``;``,
      contendo o melhor λ, custo final, tempo, viabilidade, ótimo e gap.
    * ``solution_<grupo>_proj3.txt`` com a mesma tabela em arquivo texto.
    * Um arquivo ``.sol`` por instância dentro de
      ``solutions/projeto_3/<grupo>/``.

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
    pasta_projeto = os.path.join("solutions", "projeto_3")
    pasta_solucoes_grupo = os.path.join(pasta_projeto, grupo)
    
    os.makedirs(pasta_solucoes_grupo, exist_ok=True)
    
    # Caminhos para os arquivos aglomerados
    arquivo_csv = os.path.join(pasta_solucoes_grupo, "resultados_projeto3.csv")
    arquivo_relatorio_txt = os.path.join(pasta_projeto, f"solution_{grupo}_proj3.txt")

    with open(arquivo_csv, 'w') as csv_file, open(arquivo_relatorio_txt, 'w') as txt_file:
        # Cabeçalho do CSV
        csv_file.write("Instancia;Dim;Cap;Best_Lambda;Custo_Final;Tempo;Viavel;Otimo;Gap\n")
        
        # Cabeçalho da Tabela
        cabecalho = (f"{'Instância':<15} | {'Dim':<3} | {'Cap':<3} | {'Best_λ':<6} | "
                     f"{'Final':<7} | {'Tempo':<7} | {'V':<1} | {'Ótimo':<5} | {'Gap'}")
        
        # Escreve o cabeçalho no arquivo de relatório .txt
        txt_file.write(f"EXECUÇÃO PROJETO 3 - GRUPO {grupo}\n")
        txt_file.write("=" * len(cabecalho) + "\n")
        txt_file.write(cabecalho + "\n")
        txt_file.write("-" * len(cabecalho) + "\n")

        # Imprime o cabeçalho no terminal
        print("\n" + "="*len(cabecalho))
        print(f"EXECUÇÃO PROJETO 3 - GRUPO {grupo}")
        print("="*len(cabecalho))
        print(cabecalho)
        print("-" * len(cabecalho))

        for filepath in arquivos:
            nome_arquivo = os.path.basename(filepath)
            nome_base = os.path.splitext(nome_arquivo)[0]
            
            print(f" -> Processando {nome_arquivo}...", end="\r")
            
            try:
                # Otimização via Multi-Start C&W(λ)
                problem = read_vrp_instance(filepath)
<<<<<<< HEAD
                sol, best_lam, tempo_total = multi_start_clarke_wright(problem, _run_pipeline)
                custo_final = sol.total_cost
=======
                sol, best_lam = multi_start_clarke_wright(problem, _run_pipeline)
                custo_final = sol.total_cost
                
                tempo_total = time.time() - start_time
>>>>>>> 9f5be01f6b6544300f250fa5424175c6e69f88b9
                viavel = sol.is_feasible()
                
                # Cálculo do Gap
                otimo = problem.optimal_value
                if otimo:
                    gap = ((custo_final - otimo) / otimo) * 100
                    gap_str = f"{gap:.1f}%"
                    otimo_str = str(otimo)
                else:
                    gap_str = "N/A"
                    otimo_str = "N/A"

                # 1. Guardar ficheiro .sol individual (agora usando o utils)
                salvar_solucao(sol, nome_base, pasta_solucoes_grupo)
                
                # 2. Escrever no CSV
                csv_file.write(f"{nome_arquivo};{problem.dimension};{problem.capacity};"
                               f"{best_lam:.1f};{custo_final};"
                               f"{tempo_total:.3f};{viavel};{otimo_str};{gap_str}\n")
                
                # 3. Montar a linha da tabela e imprimir
                v_status = "Y" if viavel else "N"
                linha = (f"{nome_arquivo:<15} | {problem.dimension:<3} | {problem.capacity:<3} | {best_lam:<6.1f} | "
                         f"{custo_final:<7} | {tempo_total:<7.3f} | {v_status:<1} | {otimo_str:<5} | {gap_str}")
                
                print(linha)
                txt_file.write(linha + "\n") # Salva também no relatório TXT
                
            except Exception as e:
                print(f"{nome_arquivo:<15} | ERRO: {e}")

        # Fechamento do arquivo TXT
        txt_file.write("-" * len(cabecalho) + "\n")
        txt_file.write(f"Fim do processamento: {time.strftime('%d/%m/%Y %H:%M:%S')}\n")

    print("-" * len(cabecalho))
    print(f"✅ Relatório salvo em: {arquivo_relatorio_txt}")

if __name__ == "__main__":
    run_all_instances("instances/A")