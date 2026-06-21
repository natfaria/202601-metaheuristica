"""
Ponto de entrada principal para o Projeto 4 - CVRP com Simulated Annealing.

Pipeline por instância
----------------------
1. Leitura da instância via ``read_vrp_instance``.
2. Construção da solução inicial com ``clarke_wright`` (solução rápida,
   sem multi-start, pois o SA irá explorar o espaço de busca).
3. Refinamento via ``run_simulated_annealing``.
4. Salvamento do arquivo ``.sol`` individual (apenas soluções viáveis).
5. Relatório em CSV e TXT no padrão do Projeto 3.
"""
import glob
import os
import time

from ..algorithms.constructive import clarke_wright
from ..data import read_vrp_with_sol
from ..operators.local_search import polimento_final_timed
from ..algorithms.metaheuristics.sa import run_simulated_annealing
from ..utils.common import salvar_solucao, CSVReportWriter, natural_sort

def run_all_instances(folder_path: str) -> None:
    """
    Executa o pipeline de SA para todas as instâncias ``.vrp`` em ``folder_path``.

    Para cada instância:

    1. Constrói solução inicial com Clarke & Wright padrão (λ = 1.0).
    2. Aplica Simulated Annealing com configuração padrão.
    3. Salva o arquivo ``.sol`` se a solução final for viável.

    Saídas produzidas
    -----------------
    * Tabela formatada por instância no terminal.
    * ``resultados_projeto4.csv`` com colunas separadas por ``;``.
    * ``solution_<grupo>_proj4.txt`` com a tabela em arquivo texto.
    * Um arquivo ``.sol`` por instância viável em
      ``solutions/projeto_4/<grupo>/``.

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
    pasta_projeto        = os.path.join("solutions", "sa")
    pasta_solucoes_grupo = os.path.join(pasta_projeto, grupo)
    
    # ⭐ Multiplicador de tempo dinâmico por tipo de instância
    # Instâncias X (grandes): 1x (tempo linear com N)
    # Instâncias A/B (pequenas): 3x (mais generoso para exploração)
    time_multiplier = 1.0 if grupo.upper() == "X" else 3.0
    os.makedirs(pasta_solucoes_grupo, exist_ok=True)

    arquivo_csv         = os.path.join(pasta_solucoes_grupo, "resultados_sa.csv")

    csv_header = "Instancia;Dim;Cap;Custo_Inicial;Custo_SA;Tempo;Viavel;Rotas;Otimo;Gap"
    cabecalho = (
        f"{'Instância':<15} | {'Dim':<3} | {'Cap':<4} | "
        f"{'Inicial':<7} | {'SA':<7} | {'Tempo(s)':<8} | "
        f"{'V':<1} | {'Rotas':<5} | {'Ótimo':<6} | {'Gap'}"
    )
    sep = "-" * len(cabecalho)

    print(f"\n{'=' * len(cabecalho)}")
    print(f"EXECUÇÃO SA - GRUPO {grupo}")
    print("=" * len(cabecalho))
    print(cabecalho)
    print(sep)

    with CSVReportWriter(pasta_solucoes_grupo, "resultados_sa.csv", csv_header) as writer:
        for filepath in arquivos:
            nome_arquivo = os.path.basename(filepath)
            nome_base    = os.path.splitext(nome_arquivo)[0]

            try:
                problem = read_vrp_with_sol(filepath)
                N = problem.dimension
                limite_sa = float(N) * time_multiplier   # DIMACS: 1 s por nó × 3
                # Reserva os últimos segundos para refino com or-opt estendido
                refine_secs = max(3.0, N * 0.08)
                print(f" -> {nome_arquivo}: N={N}, limite={limite_sa:.0f}s ...", end="\r")

                # Solução inicial rápida (C&W clássico, λ = 1.0)
                sol_inicial   = clarke_wright(problem)
                custo_inicial = sol_inicial.total_cost

                # Simulated Annealing (recebe N - refine_secs)
                t_start  = time.time()
                sol_sa   = run_simulated_annealing(sol_inicial, time_limit=limite_sa - refine_secs)
                tempo_sa = time.time() - t_start

                custo_sa = sol_sa.total_cost
                viavel   = sol_sa.is_feasible()

                # Refino final com or-opt(max_seg=5) dentro do orçamento restante
                if problem.optimal_value is not None and sol_sa.total_cost <= problem.optimal_value:
                    sol_final = sol_sa
                else:
                    sol_final = polimento_final_timed(sol_sa, t_start + limite_sa)
                    tempo_sa = time.time() - t_start

                custo_sa = sol_final.total_cost
                viavel = sol_final.is_feasible()

                # Cálculo do Gap
                otimo = problem.optimal_value
                if otimo and viavel:
                    gap     = ((custo_sa - otimo) / otimo) * 100
                    gap_str  = f"{gap:.1f}%"
                    otimo_str = str(otimo)
                elif otimo:
                    gap_str   = "N/A(inf)"
                    otimo_str = str(otimo)
                else:
                    gap_str   = "N/A"
                    otimo_str = "N/A"

                # Persiste solução viável
                if viavel:
                    salvar_solucao(sol_final, nome_base, pasta_solucoes_grupo)

                # CSV
                v_status = "Y" if viavel else "N"
                n_rotas = len(sol_final.routes)
                writer.write_row(
                    f"{nome_arquivo};{problem.dimension};{problem.capacity};"
                    f"{custo_inicial};{custo_sa};"
                    f"{tempo_sa:.3f};{v_status};{n_rotas};{otimo_str};{gap_str}"
                )

                # Linha da tabela
                linha = (
                    f"{nome_arquivo:<15} | {problem.dimension:<3} | "
                    f"{problem.capacity:<4} | {custo_inicial:<7} | {custo_sa:<7} | "
                    f"{tempo_sa:<8.3f} | {v_status:<1} | {n_rotas:<5} | {otimo_str:<6} | {gap_str}"
                )
                print(linha)

            except Exception as exc:
                msg = f"{nome_arquivo:<15} | ERRO: {exc}"
                print(msg)

    print(sep)
    print(f"Relatório salvo em: {writer.get_filepath()}")


if __name__ == "__main__":
    run_all_instances("instances/A")
