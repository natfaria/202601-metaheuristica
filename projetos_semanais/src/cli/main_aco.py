"""
Ponto de entrada principal para ACO (Ant Colony Optimization) — CVRP.

Pipeline por instância
----------------------
1. Leitura da instância via ``read_vrp_with_sol`` (inclui .sol se disponível).
2. Construção da solução inicial com ``clarke_wright``.
3. Refinamento via ``run_aco`` com budget = problem.dimension segundos (DIMACS).
4. Salvamento do arquivo ``.sol`` individual (apenas soluções viáveis).
5. Relatório em CSV e TXT no padrão dos demais projetos.
"""
import glob
import os
import time

from algorithms.constructive.construction import clarke_wright
from local_search.local_search import polimento_final_timed
from core.parser import read_vrp_with_sol
from algorithms.metaheuristics.aco import run_aco
from utils.utils import salvar_solucao, CSVReportWriter, natural_sort, SolutionFormatter


def run_all_instances(folder_path: str) -> None:
    """
    Executa o pipeline de ACO para todas as instâncias ``.vrp`` em ``folder_path``.

    Parameters
    ----------
    folder_path : str
        Caminho para a pasta que contém os arquivos ``.vrp``.
        O basename da pasta é usado como identificador do grupo.
    """
    padrao   = os.path.join(folder_path, "*.vrp")
    arquivos = natural_sort(glob.glob(padrao))

    if not arquivos:
        print(f"Erro: Nenhuma instância encontrada em {folder_path}")
        return

    # ── Preparação de pastas ─────────────────────────────────────────────────
    grupo                = os.path.basename(folder_path)
    pasta_projeto        = os.path.join("solutions", "aco")
    pasta_solucoes_grupo = os.path.join(pasta_projeto, grupo)
    os.makedirs(pasta_solucoes_grupo, exist_ok=True)

    # ── Preparação do formatador ─────────────────────────────────────────────
    formatter = SolutionFormatter(algo_name="ACO")
    cabecalho, csv_header = formatter.get_headers()
    sep = "-" * len(cabecalho)

    print(f"\n{'=' * len(cabecalho)}")
    print(f"EXECUÇÃO ACO - GRUPO {grupo}")
    print("=" * len(cabecalho))
    print(cabecalho)
    print(sep)

    with CSVReportWriter(pasta_solucoes_grupo, "resultados_aco.csv", csv_header) as writer:
        for filepath in arquivos:
            nome_arquivo = os.path.basename(filepath)
            nome_base    = os.path.splitext(nome_arquivo)[0]

            try:
                problem = read_vrp_with_sol(filepath)
                N       = problem.dimension
                # Multiplicador dinâmico: X (grandes) → 1x, A/B (pequenas) → 3x
                time_mult = 1.0 if nome_base[0].upper() == "X" else 3.0
                limite  = float(N) * time_mult  # DIMACS: 1 s/nó × time_mult
                # Reserva tempo para refino final
                refine_secs = max(3.0, N * 0.08)

                print(f" -> {nome_arquivo}: N={N}, limite={limite:.0f}s ...", end="\r")

                # Solução inicial
                sol_inicial   = clarke_wright(problem)
                custo_inicial = sol_inicial.total_cost

                # ACO principal
                t_start  = time.time()
                sol_aco  = run_aco(
                    sol_inicial,
                    time_limit=limite - refine_secs,
                    n_ants=max(10, N // 3),
                    alpha=1.0,
                    beta=2.0,
                    evaporation_rate=0.1
                )
                tempo    = time.time() - t_start

                custo_aco = sol_aco.total_cost
                viavel    = sol_aco.is_feasible()

                # Refino final
                if problem.optimal_value is None or sol_aco.total_cost > problem.optimal_value:
                    sol_aco   = polimento_final_timed(sol_aco, t_start + limite)
                    custo_aco = sol_aco.total_cost
                    viavel    = sol_aco.is_feasible()

                # Persistência da solução
                if viavel:
                    salvar_solucao(sol_aco, nome_base, pasta_solucoes_grupo)

                # Formata saída para terminal e CSV (centralizado)
                linha_terminal, linha_csv = formatter.format_result(
                    nome_arquivo=nome_arquivo,
                    problema=problem,
                    solucao=sol_aco,
                    custo_inicial=custo_inicial,
                    custo_final=custo_aco,
                    tempo=tempo,
                    viavel=viavel
                )
                
                writer.write_row(linha_csv)
                print(f"\r{linha_terminal}")
            
            except Exception as e:
                print(f"{nome_arquivo:<15} | ERRO: {e}")

    print(sep)
    print(f"\nResultados salvos em: {pasta_solucoes_grupo}")


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("Uso: python main_aco.py <pasta_instancias>")
        print("Exemplo: python main_aco.py ../instances/A")
        sys.exit(1)

    run_all_instances(sys.argv[1])
