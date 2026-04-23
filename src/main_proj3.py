"""
Ponto de entrada principal para o Projeto 3 - CVRP.
Pipeline completo: C&W -> 2-Opt -> Shift -> Swap -> 2-Opt (Final)
"""
import os
import glob
import time
from parser import read_vrp_instance
from construction import clarke_wright
from local_search import run_2opt, run_shift, run_swap, run_2opt_star
from utils import salvar_solucao  # <--- Importando da sua nova caixa de ferramentas

def run_all_instances(folder_path: str):
    """
    Executa o pipeline completo de otimização para todas as instâncias .vrp
    encontradas em ``folder_path``.

    Pipeline por instância
    ----------------------
    1. Leitura via ``read_vrp_instance``.
    2. Construção com Clarke & Wright (``clarke_wright``).
    3. Refinamento intra-rota com 2-Opt inicial (``run_2opt``).
    4. Refinamento inter-rota com Shift (``run_shift``).
    5. Refinamento inter-rota com Swap 1-1 (``run_swap``).
    6. Segundo refinamento intra-rota com 2-Opt final (``run_2opt``).
    7. Salvamento do arquivo ``.sol`` individual via ``salvar_solucao``.

    Saídas produzidas
    -----------------
    * Tabela formatada por instância no terminal.
    * ``resultados_projeto3.csv`` com colunas separadas por ``;``,
      contendo custos em cada etapa, tempo, viabilidade, ótimo e gap.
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
        csv_file.write("Instancia;Dim;Cap;CW;2Opt_I;Shift;Swap;2Opt*;2Opt_F;Tempo;Viavel;Otimo;Gap\n")
        
        # Cabeçalho da Tabela
        cabecalho = (f"{'Instância':<15} | {'Dim':<3} | {'Cap':<3} | {'CW':<5} | {'2Opt(I)':<7} | {'Shift':<5} | "
                     f"{'Swap':<5} | {'2Opt*':<7} | {'2Opt(F)':<7} | {'Tempo':<7} | {'V':<1} | {'Ótimo':<5} | {'Gap'}")
        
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
            
            start_time = time.time()
            
            try:
                # Otimização
                problem = read_vrp_instance(filepath)
                sol = clarke_wright(problem)
                custo_cw = sol.total_cost
                
                sol = run_2opt(sol)
                custo_2opt_i = sol.total_cost
                
                sol = run_shift(sol)
                custo_shift = sol.total_cost
                
                sol = run_swap(sol)
                custo_swap = sol.total_cost

                sol = run_2opt_star(sol)
                custo_2opt_star = sol.total_cost

                sol = run_2opt(sol)
                custo_2opt_f = sol.total_cost
                
                tempo_total = time.time() - start_time
                viavel = sol.is_feasible()
                
                # Cálculo do Gap
                otimo = problem.optimal_value
                if otimo:
                    gap = ((custo_2opt_f - otimo) / otimo) * 100
                    gap_str = f"{gap:.1f}%"
                    otimo_str = str(otimo)
                else:
                    gap_str = "N/A"
                    otimo_str = "N/A"

                # 1. Guardar ficheiro .sol individual (agora usando o utils)
                salvar_solucao(sol, nome_base, pasta_solucoes_grupo)
                
                # 2. Escrever no CSV
                csv_file.write(f"{nome_arquivo};{problem.dimension};{problem.capacity};"
                               f"{custo_cw};{custo_2opt_i};{custo_shift};{custo_swap};{custo_2opt_star};{custo_2opt_f};"
                               f"{tempo_total:.3f};{viavel};{otimo_str};{gap_str}\n")
                
                # 3. Montar a linha da tabela e imprimir
                v_status = "Y" if viavel else "N"
                linha = (f"{nome_arquivo:<15} | {problem.dimension:<3} | {problem.capacity:<3} | {custo_cw:<5} | "
                         f"{custo_2opt_i:<7} | {custo_shift:<5} | {custo_swap:<5} | "
                         f"{custo_2opt_star:<7} | {custo_2opt_f:<7} | {tempo_total:<7.3f} | {v_status:<1} | {otimo_str:<5} | {gap_str}")
                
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