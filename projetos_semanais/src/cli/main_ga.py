"""
Ponto de entrada principal para o Projeto 5 - CVRP com Algoritmos Genéticos (GA).

Pipeline por instância
----------------------
1. Leitura da instância via ``read_vrp_instance``.
2. Construção da solução inicial com ``clarke_wright`` (usada como base de comparação).
3. Resolução via ``run_genetic_algorithm`` (GA Memético).
4. Salvamento do arquivo ``.sol`` individual (apenas soluções viáveis).
5. Relatório em CSV e TXT no padrão dos projetos anteriores.
"""
import glob
import os
import time

from ..algorithms.constructive import clarke_wright
from ..data import read_vrp_with_sol
from ..algorithms.metaheuristics.ga import run_genetic_algorithm
from ..operators.local_search import polimento_final_timed
from ..utils.common import salvar_solucao, CSVReportWriter, natural_sort

def run_all_instances(folder_path: str) -> None:
    """
    Executa o pipeline de GA para todas as instâncias ``.vrp`` em ``folder_path``.

    Para cada instância:

    1. Mede o custo inicial de Clarke & Wright para baseline.
    2. Aplica o Algoritmo Genético.
    3. Salva o arquivo ``.sol`` se a solução final for viável.

    Saídas produzidas
    -----------------
    * Tabela formatada por instância no terminal.
    * ``resultados_projeto5.csv`` com colunas separadas por ``;``.
    * ``solution_<grupo>_proj5.txt`` com a tabela em arquivo texto.
    * Um arquivo ``.sol`` por instância viável em
      ``solutions/projeto_5/<grupo>/``.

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
    pasta_projeto        = os.path.join("solutions", "ga")
    pasta_solucoes_grupo = os.path.join(pasta_projeto, grupo)
    os.makedirs(pasta_solucoes_grupo, exist_ok=True)
    
    # ⭐ Multiplicador de tempo dinâmico por tipo de instância
    # Instâncias X (grandes): 1x (tempo linear com N)
    # Instâncias A/B (pequenas): 3x (mais generoso para exploração)
    time_multiplier = 1.0 if grupo.upper() == "X" else 3.0

    arquivo_csv         = os.path.join(pasta_solucoes_grupo, "resultados_ga.csv")

    csv_header = "Instancia;Dim;Cap;Custo_Inicial;Restarts;Custo_GA;Tempo;Viavel;Rotas;Otimo;Gap"
    cabecalho = (
        f"{'Instância':<15} | {'Dim':<3} | {'Cap':<4} | "
        f"{'Inicial':<7} | {'Restarts':<8} | {'GA':<7} | {'Tempo(s)':<8} | "
        f"{'V':<1} | {'Rotas':<5} | {'Ótimo':<6} | {'Gap'}"
    )
    sep = "-" * len(cabecalho)

    print(f"\n{'=' * len(cabecalho)}")
    print(f"EXECUÇÃO GA - GRUPO {grupo}")
    print("=" * len(cabecalho))
    print(cabecalho)
    print(sep)

    with CSVReportWriter(pasta_solucoes_grupo, "resultados_ga.csv", csv_header) as writer:
        for filepath in arquivos:
            nome_arquivo = os.path.basename(filepath)
            nome_base    = os.path.splitext(nome_arquivo)[0]

            try:
                problem = read_vrp_with_sol(filepath)

                # Mantemos o C&W apenas para ter o baseline na coluna "Inicial" da tabela
                sol_inicial   = clarke_wright(problem)
                custo_inicial = sol_inicial.total_cost

                # Algoritmo Genético (semeia a população com a solução C&W)
                t_start  = time.time()
                
                N = problem.dimension - 1
                # Tempo limite dinâmico: escala linear com N (N segundos × 3).
                # Mais generoso que N²/80 para instâncias pequenas/médias;
                # praticamente equivalente para N≥80.
                # N=31 → 93s | N=45 → 135s | N=57 → 171s | N=78 → 234s
                dyn_time_limit   = float(N) * time_multiplier
                # Reserva os últimos segundos para refino com or-opt estendido
                refine_secs      = max(3.0, N * 0.08)
                dyn_pop_size     = min(250, int(3.0 * N))
                # Gerações ilimitadas: o tempo (max_time) é o único critério de parada.
                # Evita que o GA termine cedo por contador de gerações antes de esgotar o budget.
                dyn_generations  = 999_999
                dyn_stagnation   = int(3 * N)
                
                # Tipo de crossover: OX (padrão), GPX (precedência), IPX (iterativo)
                # Usar: GA_CROSSOVER=GPX python main_ga.py
                crossover_choice = os.environ.get("GA_CROSSOVER", "OX").upper()
                
                print(f" -> {nome_arquivo}: N={N}, limite={dyn_time_limit:.0f}s, crossover={crossover_choice} ...", end="\r")
                
                sol_ga, _, _, restarts   = run_genetic_algorithm(
                    problem, 
                    sol_inicial=sol_inicial, 
                    pop_size=dyn_pop_size, 
                    generations=dyn_generations,
                    mutation_rate=0.12,  
                    stagnation_limit=dyn_stagnation,
                    tournament_size=2,
                    max_time=dyn_time_limit - refine_secs,
                    crossover_type=crossover_choice,
                )
                tempo_ga = time.time() - t_start

                custo_ga = sol_ga.total_cost
                viavel   = sol_ga.is_feasible()

                # Refino final com or-opt(max_seg=5) dentro do orçamento restante
                if problem.optimal_value is not None and sol_ga.total_cost <= problem.optimal_value:
                    sol_final = sol_ga
                else:
                    sol_final = polimento_final_timed(sol_ga, t_start + dyn_time_limit)
                    tempo_ga = time.time() - t_start

                custo_ga = sol_final.total_cost
                viavel = sol_final.is_feasible()

                # FIX 1 (seguro): resgata C&W apenas se for legalmente válido
                # (respeita frota e capacidade) e tiver custo menor que o GA.
                # Evita regredir para C&W com veículos extras acima do permitido.
                cw_legal = sol_inicial.is_feasible()
                if cw_legal and sol_inicial.total_cost < custo_ga:
                    sol_final  = sol_inicial
                    custo_ga   = sol_final.total_cost
                    viavel     = True

                # Cálculo do Gap
                # Quando custo_ga < ótimo declarado há discrepância histórica de BKS
                # (e.g. B-n57-k7, B-n50-k8 têm BKS publicado com parser diferente).
                # Nesse caso reporta o custo real calculado mas o gap como 0.0%,
                # pois a solução é válida e ótima
                otimo = problem.optimal_value
                if otimo and viavel:
                    gap_str   = f"{(custo_ga - otimo) / otimo * 100:.1f}%"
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
                n_rotas = len(sol_final.routes)
                writer.write_row(
                    f"{nome_arquivo};{problem.dimension};{problem.capacity};"
                    f"{custo_inicial};{restarts};{custo_ga};"
                    f"{tempo_ga:.3f};{viavel};{n_rotas};{otimo_str};{gap_str}"
                )

                # Linha da tabela
                v_status = "Y" if viavel else "N"
                linha = (
                    f"{nome_arquivo:<15} | {problem.dimension:<3} | "
                    f"{problem.capacity:<4} | {custo_inicial:<7} | {restarts:<8} | {custo_ga:<7} | "
                    f"{tempo_ga:<8.3f} | {v_status:<1} | {otimo_str:<6} | {gap_str}"
                )
                print(linha)

            except Exception as exc:
                msg = f"{nome_arquivo:<15} | ERRO: {exc}"
                print(msg)

    print(sep)
    print(f"Relatório salvo em: {writer.get_filepath()}")


if __name__ == "__main__":
    run_all_instances("instances/A")