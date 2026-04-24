"""
Ponto de entrada para o Projeto 4 - CVRP com Simulated Annealing.

Pipeline por instância
----------------------
Multi-Start C&W(λ) → 2-Opt → Shift → Swap → 2-Opt* → 2-Opt → SA

Para cada λ ∈ {0.6, 0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.3, 1.4}:
  1. Constrói solução inicial via Clarke & Wright parametrizado.
  2. Aplica o pipeline determinístico de busca local (_run_pipeline).
  3. Refina com Simulated Annealing de custo penalizado (_run_pipeline_sa).
  4. Retém a melhor solução **viável** (respeita Q e k).

Saídas produzidas
-----------------
* Tabela formatada no terminal.
* ``resultados_projeto4.csv`` com colunas separadas por ``;``.
* ``solution_<grupo>_proj4.txt`` com a tabela em arquivo texto.
* Um arquivo ``.sol`` por instância em ``solutions/projeto_4/<grupo>/``.
"""
import os
import glob
import time

from parser import read_vrp_instance
from construction import multi_start_clarke_wright
from local_search import run_2opt, run_shift, run_swap, run_2opt_star
from SA import run_simulated_annealing
from utils import salvar_solucao


def _run_pipeline(sol):
    """
    Pipeline determinístico de busca local.

    Encadeia: 2-Opt → Shift → Swap → 2-Opt* → 2-Opt.
    """
    sol = run_2opt(sol)
    sol = run_shift(sol)
    sol = run_swap(sol)
    sol = run_2opt_star(sol)
    sol = run_2opt(sol)
    return sol


def _run_pipeline_sa(sol):
    """
    Pipeline completo: busca local determinística seguida de SA estocástico.

    O SA parte do mínimo local encontrado pelo pipeline, explorando
    soluções com custo penalizado para escapar de ótimos locais,
    incluindo soluções temporariamente inviáveis no espaço k.
    """
    sol = _run_pipeline(sol)
    sol = run_simulated_annealing(sol)
    return sol


def run_all_instances(folder_path: str):
    """
    Executa o pipeline SA para todas as instâncias .vrp em ``folder_path``.

    Parameters
    ----------
    folder_path : str
        Caminho para a pasta que contém os ficheiros ``.vrp``.
    """
    padrao = os.path.join(folder_path, "*.vrp")
    arquivos = glob.glob(padrao)
    arquivos.sort()

    if not arquivos:
        print(f"Erro: Nenhuma instância encontrada em {folder_path}")
        return

    grupo = os.path.basename(folder_path)
    pasta_projeto = os.path.join("solutions", "projeto_4")
    pasta_solucoes_grupo = os.path.join(pasta_projeto, grupo)
    os.makedirs(pasta_solucoes_grupo, exist_ok=True)

    arquivo_csv = os.path.join(pasta_solucoes_grupo, "resultados_projeto4.csv")
    arquivo_relatorio_txt = os.path.join(pasta_projeto, f"solution_{grupo}_proj4.txt")

    with open(arquivo_csv, 'w') as csv_file, open(arquivo_relatorio_txt, 'w') as txt_file:
        csv_file.write("Instancia;Dim;Cap;k;Best_Lambda;Custo_Final;Tempo;Viavel;Otimo;Gap\n")

        cabecalho = (
            f"{'Instância':<15} | {'Dim':<3} | {'Cap':<3} | {'k':<2} | {'Best_λ':<6} | "
            f"{'Final':<7} | {'Tempo':<7} | {'V':<1} | {'Ótimo':<5} | {'Gap'}"
        )

        txt_file.write(f"EXECUÇÃO PROJETO 4 (SA) - GRUPO {grupo}\n")
        txt_file.write("=" * len(cabecalho) + "\n")
        txt_file.write(cabecalho + "\n")
        txt_file.write("-" * len(cabecalho) + "\n")

        print("\n" + "=" * len(cabecalho))
        print(f"EXECUÇÃO PROJETO 4 (SA) - GRUPO {grupo}")
        print("=" * len(cabecalho))
        print(cabecalho)
        print("-" * len(cabecalho))

        for filepath in arquivos:
            nome_arquivo = os.path.basename(filepath)
            nome_base = os.path.splitext(nome_arquivo)[0]

            print(f" -> Processando {nome_arquivo}...", end="\r")

            try:
                problem = read_vrp_instance(filepath)
                sol, best_lam, tempo_total = multi_start_clarke_wright(problem, _run_pipeline_sa)
                
                custo_final = sol.total_cost
                viavel = sol.is_feasible()
                
                k_val = problem.min_vehicles if problem.min_vehicles is not None else "N/A"
                
                # Cálculo do Gap (apenas para soluções viáveis)
                otimo = problem.optimal_value
                if otimo and viavel:
                    gap = ((custo_final - otimo) / otimo) * 100
                    gap_str = f"{gap:.1f}%"
                    otimo_str = str(otimo)
                elif otimo:
                    gap_str = "N/A(inf)"
                    otimo_str = str(otimo)
                else:
                    gap_str = "N/A"
                    otimo_str = "N/A"

                # Guardar ficheiro .sol individual apenas se viável
                if viavel:
                    salvar_solucao(sol, nome_base, pasta_solucoes_grupo)

                csv_file.write(
                    f"{nome_arquivo};{problem.dimension};{problem.capacity};"
                    f"{k_val};{best_lam:.1f};{custo_final};"
                    f"{tempo_total:.3f};{viavel};{otimo_str};{gap_str}\n"
                )

                v_status = "Y" if viavel else "N"
                linha = (
                    f"{nome_arquivo:<15} | {problem.dimension:<3} | {problem.capacity:<3} | "
                    f"{k_val:<2} | {best_lam:<6.1f} | {custo_final:<7} | "
                    f"{tempo_total:<7.3f} | {v_status:<1} | {otimo_str:<5} | {gap_str}"
                )

                print(linha)
                txt_file.write(linha + "\n")

            except Exception as e:
                print(f"{nome_arquivo:<15} | ERRO: {e}")

        txt_file.write("-" * len(cabecalho) + "\n")
        txt_file.write(f"Fim do processamento: {time.strftime('%d/%m/%Y %H:%M:%S')}\n")

    print("-" * len(cabecalho))
    print(f"✅ Relatório salvo em: {arquivo_relatorio_txt}")


if __name__ == "__main__":
    run_all_instances("instances/A")
    print ('\n\n')
    run_all_instances("instances/B")
