"""
Ponto de entrada principal para o VNS - CVRP com Variable Neighborhood Search.

Pipeline por instância
----------------------
1. Leitura da instância via ``read_vrp_instance``.
2. Construção da solução inicial com ``clarke_wright`` (baseline rápido;
   o VNS parte de uma solução já viável para o VND convergir mais rápido).
3. Refinamento via ``run_vns`` com budget = problem.dimension segundos (DIMACS).
4. Salvamento do arquivo ``.sol`` individual (apenas soluções viáveis).
5. Relatório em CSV e TXT no padrão dos demais projetos.
"""
import glob
import os
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))

from construction import clarke_wright
from local_search import polimento_final_timed
from parser import read_vrp_with_sol
from vns import run_vns
from utils import salvar_solucao, CSVReportWriter, format_result_line, get_result_headers


def run_all_instances(folder_path: str) -> None:
    """
    Executa o pipeline de VNS para todas as instâncias ``.vrp`` em ``folder_path``.

    Para cada instância:

    1. Constrói solução inicial com Clarke & Wright (λ = 1.0).
    2. Aplica GVNS com budget = N segundos (DIMACS: 1 s/nó).
    3. Aplica polimento final se ainda houver tempo.
    4. Salva o arquivo ``.sol`` se a solução final for viável.

    Saídas produzidas
    -----------------
    * Tabela formatada por instância no terminal.
    * ``resultados_vns.csv`` com colunas separadas por ``;``.
    * ``solution_<grupo>_vns.txt`` com a tabela em arquivo texto.
    * Um arquivo ``.sol`` por instância viável em ``solutions/vns/<grupo>/``.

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
    pasta_projeto        = os.path.join("solutions", "vns")
    pasta_solucoes_grupo = os.path.join(pasta_projeto, grupo)
    os.makedirs(pasta_solucoes_grupo, exist_ok=True)

    csv_header, cabecalho, sep = get_result_headers("VNS")

    print(f"\n{'=' * len(cabecalho)}")
    print(f"EXECUÇÃO VNS - GRUPO {grupo}")
    print("=" * len(cabecalho))
    print(cabecalho)
    print(sep)

    with CSVReportWriter(pasta_projeto, f"resultados_vns_{grupo}.csv", csv_header) as writer:
        # ── Loop por instância ───────────────────────────────────────────────
        for filepath in arquivos:
            nome_arquivo = os.path.basename(filepath)
            nome_base    = os.path.splitext(nome_arquivo)[0]

            try:
                problem = read_vrp_with_sol(filepath)
                N = problem.dimension
                limite_vns = float(N)  # DIMACS: 1 s/nó
                # Reserva os últimos segundos para refino com or-opt estendido
                refine_secs = max(3.0, N * 0.08)
                print(f" -> {nome_arquivo}: N={N}, limite={limite_vns:.0f}s ...", end="\r")

                # Solução inicial rápida (C&W clássico)
                sol_inicial   = clarke_wright(problem)
                custo_inicial = sol_inicial.total_cost

                # VNS principal (recebe N - refine_secs)
                t_start  = time.time()
                sol_vns  = run_vns(sol_inicial, time_limit=limite_vns - refine_secs)
                tempo_vns = time.time() - t_start

                custo_vns = sol_vns.total_cost
                viavel    = sol_vns.is_feasible()

                # Refino final com or-opt(max_seg=5) dentro do orçamento restante
                if problem.optimal_value is None or sol_vns.total_cost > problem.optimal_value:
                    sol_vns   = polimento_final_timed(sol_vns, t_start + limite_vns)
                    custo_vns = sol_vns.total_cost
                    viavel    = sol_vns.is_feasible()

                # Salva solução se viável
                if viavel:
                    salvar_solucao(sol_vns, nome_base, pasta_solucoes_grupo)

                # Formatação centralizada de resultado
                linha_terminal, linha_csv = format_result_line(
                    instance_name=nome_base,
                    dimension=problem.dimension,
                    capacity=problem.capacity,
                    initial_cost=custo_inicial,
                    final_cost=custo_vns,
                    elapsed_time=tempo_vns,
                    is_feasible=viavel,
                    optimal_value=problem.optimal_value,                    num_vehicles=len(sol_vns.routes),                )

                print(linha_terminal)
                writer.write_row(linha_csv)

            except Exception as exc:
                msg = f"{nome_arquivo:<15} | ERRO: {exc}"
                print(msg)

    print(sep)
    print(f"Relatório salvo em: {writer.get_filepath()}")


if __name__ == "__main__":
    run_all_instances("instances/A")
