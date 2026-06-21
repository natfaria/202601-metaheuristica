"""
Ponto de entrada principal para ALNS (Adaptive Large Neighborhood Search) — CVRP.

Pipeline por instância
----------------------
1. Leitura da instância via ``read_vrp_instance``.
2. Construção da solução inicial com ``clarke_wright``.
3. Refinamento via ``run_alns`` com budget = problem.dimension segundos (DIMACS).
4. Salvamento do arquivo ``.sol`` individual (apenas soluções viáveis).
5. Relatório em CSV e TXT no padrão dos demais projetos.
"""
import glob
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))

from construction import clarke_wright, force_feasibility
from local_search import polimento_final_timed
from parser import read_vrp_with_sol
from alns import run_alns
from utils import salvar_solucao, CSVReportWriter, format_result_line, get_result_headers


def run_all_instances(folder_path: str) -> None:
    """
    Executa o pipeline de ALNS para todas as instâncias ``.vrp`` em ``folder_path``.

    Parameters
    ----------
    folder_path : str
        Caminho para a pasta que contém os arquivos ``.vrp``.
        O basename da pasta é usado como identificador do grupo.
    """
    padrao   = os.path.join(folder_path, "*.vrp")
    arquivos = sorted(glob.glob(padrao))

    if not arquivos:
        print(f"Erro: Nenhuma instância encontrada em {folder_path}")
        return

    # ── Preparação de pastas ─────────────────────────────────────────────────
    grupo                = os.path.basename(folder_path)
    pasta_projeto        = os.path.join("solutions", "alns")
    pasta_solucoes_grupo = os.path.join(pasta_projeto, grupo)
    os.makedirs(pasta_solucoes_grupo, exist_ok=True)

    csv_header, cabecalho, sep = get_result_headers("ALNS")

    print(f"\n{'=' * len(cabecalho)}")
    print(f"EXECUÇÃO ALNS - GRUPO {grupo}")
    print("=" * len(cabecalho))
    print(cabecalho)
    print(sep)

    with CSVReportWriter(pasta_solucoes_grupo, "resultados_alns.csv", csv_header) as writer:
        for filepath in arquivos:
            nome_arquivo = os.path.basename(filepath)
            nome_base    = os.path.splitext(nome_arquivo)[0]

            try:
                problem = read_vrp_with_sol(filepath)
                N       = problem.dimension
                limite  = float(N)   # DIMACS: 1 s/nó
                # Reserva tempo para refino final
                refine_secs = max(3.0, N * 0.08)

                print(f" -> {nome_arquivo}: N={N}, limite={limite:.0f}s ...", end="\r")

                # Solução inicial
                sol_inicial   = clarke_wright(problem)
                custo_inicial = sol_inicial.total_cost

                # ALNS principal
                t_start  = time.time()
                sol_alns = run_alns(
                    sol_inicial,
                    time_limit=limite - refine_secs,
                    destroy_size=0.15 + (0.1 if N > 60 else 0.0),  # Adapta ao tamanho
                    theta_max=0.05,
                    use_metropolis=False  # Usa Threshold Accepting (mais rápido) ao invés de Metropolis
                )
                tempo    = time.time() - t_start

                custo_alns = sol_alns.total_cost
                viavel     = sol_alns.is_feasible()

                # Refino final
                if problem.optimal_value is None or sol_alns.total_cost > problem.optimal_value:
                    sol_alns   = polimento_final_timed(sol_alns, t_start + limite)
                    custo_alns = sol_alns.total_cost
                    viavel     = sol_alns.is_feasible()

                # ✅ Força viabilidade se necessário (realocar clientes faltantes)
                if not viavel:
                    sol_alns   = force_feasibility(sol_alns)
                    custo_alns = sol_alns.total_cost
                    viavel     = sol_alns.is_feasible()

                # Persistência da solução
                if viavel:
                    salvar_solucao(sol_alns, nome_base, pasta_solucoes_grupo)

                # Formatação centralizada de resultado
                linha_terminal, linha_csv = format_result_line(
                    instance_name=nome_base,
                    dimension=N,
                    capacity=problem.capacity,
                    initial_cost=custo_inicial,
                    final_cost=custo_alns,
                    elapsed_time=tempo,
                    is_feasible=viavel,
                    optimal_value=problem.optimal_value,
                    num_vehicles=len(sol_alns.routes),
                )

                print(f"\r{linha_terminal}")
                writer.write_row(linha_csv)

            except Exception as e:
                erro = f"{nome_arquivo:<15} | ERRO: {e}"
                print(erro)

    print(sep)
    print(f"\nResultados salvos em: {pasta_solucoes_grupo}")


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("Uso: python main_alns.py <pasta_instancias>")
        print("Exemplo: python main_alns.py ../instances/A")
        sys.exit(1)

    run_all_instances(sys.argv[1])
