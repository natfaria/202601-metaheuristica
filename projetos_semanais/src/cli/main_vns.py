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
import time

from ..algorithms.constructive import clarke_wright
from ..operators.local_search import polimento_final_timed
from ..data import read_vrp_with_sol
from ..algorithms.metaheuristics.vns import run_vns
from ..utils.common import salvar_solucao, CSVReportWriter, natural_sort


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
    arquivos = natural_sort(glob.glob(padrao))

    if not arquivos:
        print(f"Erro: Nenhuma instância encontrada em {folder_path}")
        return

    # ── Preparação de pastas ─────────────────────────────────────────────────
    grupo                = os.path.basename(folder_path)
    pasta_projeto        = os.path.join("solutions", "vns")
    pasta_solucoes_grupo = os.path.join(pasta_projeto, grupo)
    os.makedirs(pasta_solucoes_grupo, exist_ok=True)
    
    # ⭐ Multiplicador de tempo dinâmico por tipo de instância
    # Instâncias X (grandes): 1x (tempo linear com N)
    # Instâncias A/B (pequenas): 3x (mais generoso para exploração)
    time_multiplier = 1.0 if grupo.upper() == "X" else 3.0

    arquivo_csv = os.path.join(pasta_projeto, f"resultados_vns_{grupo}.csv")

    csv_header = "Instancia;Dim;Cap;Custo_Inicial;Custo_VNS;Tempo;Viavel;Rotas;Otimo;Gap"
    cabecalho = (
        f"{'Instância':<15} | {'Dim':<3} | {'Cap':<4} | "
        f"{'Inicial':<7} | {'VNS':<7} | {'Tempo(s)':<8} | "
        f"{'V':<1} | {'Rotas':<5} | {'Ótimo':<6} | {'Gap'}"
    )
    sep = "-" * len(cabecalho)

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
                limite_vns = float(N) * time_multiplier  # DIMACS: 1 s/nó × 3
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

                # Cálculo do Gap
                if problem.optimal_value is not None:
                    gap      = (custo_vns - problem.optimal_value) / problem.optimal_value * 100
                    otimo_str = str(problem.optimal_value)
                    gap_str  = f"{gap:.2f}%"
                else:
                    otimo_str = "N/A"
                    gap_str  = "N/A"

                v_status = "Y" if viavel else "N"
                n_rotas = len(sol_final.routes)
                linha = (
                    f"{nome_arquivo:<15} | {problem.dimension:<3} | "
                    f"{problem.capacity:<4} | {custo_inicial:<7} | {custo_vns:<7} | "
                    f"{tempo_vns:<8.3f} | {v_status:<1} | {n_rotas:<5} | {otimo_str:<6} | {gap_str}"
                )
                print(linha)
                writer.write_row(
                    f"{nome_arquivo};{problem.dimension};{problem.capacity};"
                    f"{custo_inicial};{custo_vns};{tempo_vns:.3f};"
                    f"{v_status};{n_rotas};{otimo_str};{gap_str}"
                )

            except Exception as exc:
                msg = f"{nome_arquivo:<15} | ERRO: {exc}"
                print(msg)

    print(sep)
    print(f"Relatório salvo em: {writer.get_filepath()}")


if __name__ == "__main__":
    run_all_instances("instances/A")
