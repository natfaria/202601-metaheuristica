"""
Ponto de entrada principal para Busca Tabu (Tabu Search) — CVRP.

Pipeline por instância
----------------------
1. Leitura da instância via ``read_vrp_instance``.
2. Construção da solução inicial com ``clarke_wright``.
3. Refinamento via ``run_tabu_search`` com budget = problem.dimension segundos (DIMACS).
4. Salvamento do arquivo ``.sol`` individual (apenas soluções viáveis).
5. Relatório em CSV e TXT no padrão dos demais projetos.
"""
import glob
import os
import time

from ..algorithms.constructive import clarke_wright
from ..operators.local_search import polimento_final_timed
from ..data import read_vrp_with_sol
from ..algorithms.metaheuristics.tabu_search import run_tabu_search
from ..utils.common import salvar_solucao, CSVReportWriter, natural_sort


def run_all_instances(folder_path: str) -> None:
    """
    Executa o pipeline de Busca Tabu para todas as instâncias ``.vrp`` em ``folder_path``.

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
    pasta_projeto        = os.path.join("solutions", "tabu_search")
    pasta_solucoes_grupo = os.path.join(pasta_projeto, grupo)
    os.makedirs(pasta_solucoes_grupo, exist_ok=True)

    csv_header = "Instancia;Dim;Cap;Custo_Inicial;Custo_Tabu;Tempo;Viavel;Rotas;Otimo;Gap"
    cabecalho = (
        f"{'Instância':<15} | {'Dim':<3} | {'Cap':<4} | "
        f"{'Inicial':<7} | {'Tabu':<7} | {'Tempo(s)':<8} | "
        f"{'V':<1} | {'Rotas':<5} | {'Ótimo':<6} | {'Gap'}"
    )
    sep = "-" * len(cabecalho)

    print(f"\n{'=' * len(cabecalho)}")
    print(f"EXECUÇÃO TABU SEARCH - GRUPO {grupo}")
    print("=" * len(cabecalho))
    print(cabecalho)
    print(sep)

    with CSVReportWriter(pasta_solucoes_grupo, "resultados_tabu_search.csv", csv_header) as writer:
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

                # Tabu Search principal
                t_start  = time.time()
                sol_ts   = run_tabu_search(
                    sol_inicial,
                    time_limit=limite - refine_secs,
                    tabu_tenure=max(7, N // 10)
                )
                tempo    = time.time() - t_start

                custo_ts = sol_ts.total_cost
                viavel   = sol_ts.is_feasible()

                # Refino final
                if problem.optimal_value is None or sol_ts.total_cost > problem.optimal_value:
                    sol_ts   = polimento_final_timed(sol_ts, t_start + limite)
                    custo_ts = sol_ts.total_cost
                    viavel   = sol_ts.is_feasible()

                # Gap
                otimo = problem.optimal_value
                if otimo is not None and otimo > 0:
                    gap = f"{((custo_ts - otimo) / otimo) * 100:.2f}%"
                else:
                    gap = "N/A"

                # Persistência da solução
                if viavel:
                    salvar_solucao(sol_ts, nome_base, pasta_solucoes_grupo)

                # Saída formatada
                n_rotas = len(sol_ts.routes)
                linha_terminal = (
                    f"{nome_base:<15} | {N:<3} | {problem.capacity:<4} | "
                    f"{custo_inicial:<7} | {custo_ts:<7} | {tempo:<8.2f} | "
                    f"{'S' if viavel else 'N':<1} | {n_rotas:<5} | {str(otimo):<6} | {gap}"
                )
                linha_csv = (
                    f"{nome_base};{N};{problem.capacity};"
                    f"{custo_inicial};{custo_ts};{tempo:.4f};"
                    f"{'S' if viavel else 'N'};{n_rotas};{otimo};{gap}\n"
                )

                print(f"\r{linha_terminal}")
                writer.write_row(linha_csv.rstrip())

            except Exception as e:
                erro = f"{nome_arquivo:<15} | ERRO: {e}"
                print(erro)

    print(sep)
    print(f"\nResultados salvos em: {pasta_solucoes_grupo}")


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("Uso: python main_tabu_search.py <pasta_instancias>")
        print("Exemplo: python main_tabu_search.py ../instances/A")
        sys.exit(1)

    run_all_instances(sys.argv[1])
