"""
Ponto de entrada principal para o ILS — CVRP com Iterated Local Search.

Pipeline por instância
----------------------
1. Leitura da instância via ``read_vrp_with_sol`` (inclui .sol se disponível).
2. Construção da solução inicial com ``clarke_wright`` (rápido e viável).
3. Refinamento via ``run_ils`` com budget = problem.dimension segundos (DIMACS).
4. Salvamento do arquivo ``.sol`` individual (apenas soluções viáveis).
5. Relatório em CSV e TXT no padrão dos demais projetos.
"""
import glob
import os
import time

from algorithms.constructive.construction import clarke_wright
from local_search.local_search import polimento_final_timed
from core.parser import read_vrp_with_sol
from algorithms.metaheuristics.ils import run_ils
from utils.utils import salvar_solucao, CSVReportWriter, natural_sort, SolutionFormatter


def run_all_instances(folder_path: str) -> None:
    """
    Executa o pipeline de ILS para todas as instâncias ``.vrp`` em ``folder_path``.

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
    pasta_projeto        = os.path.join("solutions", "ils")
    pasta_solucoes_grupo = os.path.join(pasta_projeto, grupo)
    os.makedirs(pasta_solucoes_grupo, exist_ok=True)    
    # ⭐ Multiplicador de tempo dinâmico por tipo de instância
    # Instâncias X (grandes): 1x (tempo linear com N)
    # Instâncias A/B (pequenas): 3x (mais generoso para exploração)
    time_multiplier = 1.0 if grupo.upper() == "X" else 3.0

    # ── Preparação do formatador ─────────────────────────────────────────────
    formatter = SolutionFormatter(algo_name="ILS")
    cabecalho, csv_header = formatter.get_headers()
    sep = "-" * len(cabecalho)
    sep = "-" * len(cabecalho)

    print(f"\n{'=' * len(cabecalho)}")
    print(f"EXECUÇÃO ILS - GRUPO {grupo}")
    print("=" * len(cabecalho))
    print(cabecalho)
    print(sep)

    with CSVReportWriter(pasta_solucoes_grupo, "resultados_ils.csv", csv_header) as writer:
        for filepath in arquivos:
            nome_arquivo = os.path.basename(filepath)
            nome_base    = os.path.splitext(nome_arquivo)[0]

            try:
                problem = read_vrp_with_sol(filepath)
                N       = problem.dimension
                limite  = float(N) * 3.0   # DIMACS: 1 s/nó × 3
                # Reserva os últimos segundos para refino com or-opt estendido
                refine_secs = max(3.0, N * 0.08)

                print(f" -> {nome_arquivo}: N={N}, limite={limite:.0f}s ...", end="\r")

                # Solução inicial rápida (C&W clássico)
                sol_inicial   = clarke_wright(problem)
                custo_inicial = sol_inicial.total_cost

                # ILS principal (recebe N - refine_secs)
                t_start  = time.time()
                sol_ils  = run_ils(sol_inicial, time_limit=limite - refine_secs)
                tempo    = time.time() - t_start

                custo_ils = sol_ils.total_cost
                viavel    = sol_ils.is_feasible()

                # Refino final com or-opt(max_seg=5) dentro do orçamento restante
                if problem.optimal_value is None or sol_ils.total_cost > problem.optimal_value:
                    sol_ils  = polimento_final_timed(sol_ils, t_start + limite)
                    custo_ils = sol_ils.total_cost
                    viavel    = sol_ils.is_feasible()

                # Persiste solução viável
                if viavel:
                    salvar_solucao(sol_ils, nome_base, pasta_solucoes_grupo)

                # Formata saída para terminal e CSV (centralizado)
                linha_terminal, linha_csv = formatter.format_result(
                    nome_arquivo=nome_arquivo,
                    problema=problem,
                    solucao=sol_ils,
                    custo_inicial=custo_inicial,
                    custo_final=custo_ils,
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
        print("Uso: python main_ils.py <pasta_instancias>")
        print("Exemplo: python main_ils.py ../instances/A")
        sys.exit(1)

    run_all_instances(sys.argv[1])
