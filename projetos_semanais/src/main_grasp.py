"""
Ponto de entrada principal para o GRASP - CVRP com Greedy Randomized
Adaptive Search Procedure.

Pipeline por instância
----------------------
1. Leitura da instância via ``read_vrp_instance``.
2. Construção da solução de referência com ``clarke_wright`` (baseline para
   a coluna "Inicial" na tabela — o GRASP constrói internamente suas sementes).
3. Refinamento via ``run_grasp`` com budget = problem.dimension segundos (DIMACS).
4. Salvamento do arquivo ``.sol`` individual (apenas soluções viáveis).
5. Relatório em CSV e TXT no padrão dos demais projetos.
"""
import glob
import os
import time

from construction import clarke_wright
from grasp import run_grasp
from parser import read_vrp_instance
from utils import salvar_solucao
from local_search import run_2opt, run_shift, run_swap, run_2opt_star


def polimento_final(sol):
    """Polimento pós-GRASP: aplica todos os operadores até convergência total."""
    sol = run_2opt(sol)
    sol = run_shift(sol)
    sol = run_swap(sol)
    sol = run_2opt_star(sol)
    sol = run_2opt(sol)
    return sol


def run_all_instances(folder_path: str) -> None:
    """
    Executa o pipeline de GRASP para todas as instâncias ``.vrp`` em ``folder_path``.

    Para cada instância:

    1. Constrói solução de referência com Clarke & Wright (λ = 1.0) para
       reportar o custo inicial na tabela comparativa.
    2. Aplica GRASP com budget = N segundos (DIMACS: 1 s/nó).
    3. Aplica polimento final se ainda houver tempo.
    4. Salva o arquivo ``.sol`` se a solução final for viável.

    Saídas produzidas
    -----------------
    * Tabela formatada por instância no terminal.
    * ``resultados_grasp.csv`` com colunas separadas por ``;``.
    * ``solution_<grupo>_grasp.txt`` com a tabela em arquivo texto.
    * Um arquivo ``.sol`` por instância viável em ``solutions/grasp/<grupo>/``.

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
    pasta_projeto        = os.path.join("solutions", "grasp")
    pasta_solucoes_grupo = os.path.join(pasta_projeto, grupo)
    os.makedirs(pasta_solucoes_grupo, exist_ok=True)

    arquivo_csv       = os.path.join(pasta_solucoes_grupo, "resultados_grasp.csv")
    arquivo_relatorio = os.path.join(pasta_projeto, f"solution_{grupo}_grasp.txt")

    with open(arquivo_csv, "w") as csv_file, open(arquivo_relatorio, "w") as txt_file:

        # ── Cabeçalhos ───────────────────────────────────────────────────────
        csv_file.write(
            "Instancia;Dim;Cap;Custo_Inicial;Custo_GRASP;Tempo;Viavel;Otimo;Gap\n"
        )

        cabecalho = (
            f"{'Instância':<15} | {'Dim':<3} | {'Cap':<4} | "
            f"{'Inicial':<7} | {'GRASP':<7} | {'Tempo(s)':<8} | "
            f"{'V':<1} | {'Ótimo':<6} | {'Gap'}"
        )
        sep = "-" * len(cabecalho)

        txt_file.write(f"EXECUÇÃO GRASP - GRUPO {grupo}\n")
        txt_file.write("=" * len(cabecalho) + "\n")
        txt_file.write(cabecalho + "\n")
        txt_file.write(sep + "\n")

        print(f"\n{'=' * len(cabecalho)}")
        print(f"EXECUÇÃO GRASP - GRUPO {grupo}")
        print("=" * len(cabecalho))
        print(cabecalho)
        print(sep)

        # ── Loop por instância ───────────────────────────────────────────────
        for filepath in arquivos:
            nome_arquivo = os.path.basename(filepath)
            nome_base    = os.path.splitext(nome_arquivo)[0]

            try:
                problem = read_vrp_instance(filepath)
                N = problem.dimension
                limite_grasp = float(N)   # DIMACS: 1 s por nó
                print(f" -> {nome_arquivo}: N={N}, limite={limite_grasp:.0f}s ...", end="\r")

                # Solução de referência: C&W clássico (apenas para coluna "Inicial")
                sol_ref    = clarke_wright(problem)
                custo_inicial = sol_ref.total_cost

                # GRASP — constrói e refina internamente
                t_start    = time.time()
                sol_grasp  = run_grasp(problem, time_limit=limite_grasp)
                tempo_grasp = time.time() - t_start

                custo_grasp = sol_grasp.total_cost
                viavel      = sol_grasp.is_feasible()

                # Polimento final (bypass se já atingiu o ótimo)
                if problem.optimal_value is not None and sol_grasp.total_cost <= problem.optimal_value:
                    sol_final = sol_grasp
                else:
                    sol_final   = polimento_final(sol_grasp)
                    tempo_grasp = time.time() - t_start

                custo_grasp = sol_final.total_cost
                viavel      = sol_final.is_feasible()

                # Cálculo do Gap
                otimo = problem.optimal_value
                if otimo and viavel:
                    gap      = ((custo_grasp - otimo) / otimo) * 100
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
                    salvar_solucao(sol_grasp, nome_base, pasta_solucoes_grupo)

                # CSV
                csv_file.write(
                    f"{nome_arquivo};{problem.dimension};{problem.capacity};"
                    f"{custo_inicial};{custo_grasp};"
                    f"{tempo_grasp:.3f};{viavel};{otimo_str};{gap_str}\n"
                )

                # Linha da tabela
                v_status = "Y" if viavel else "N"
                linha = (
                    f"{nome_arquivo:<15} | {problem.dimension:<3} | "
                    f"{problem.capacity:<4} | {custo_inicial:<7} | {custo_grasp:<7} | "
                    f"{tempo_grasp:<8.3f} | {v_status:<1} | {otimo_str:<6} | {gap_str}"
                )
                print(linha)
                txt_file.write(linha + "\n")

            except Exception as exc:
                msg = f"{nome_arquivo:<15} | ERRO: {exc}"
                print(msg)
                txt_file.write(msg + "\n")

        # ── Rodapé ───────────────────────────────────────────────────────────
        txt_file.write(sep + "\n")
        txt_file.write(
            f"Fim do processamento: {time.strftime('%d/%m/%Y %H:%M:%S')}\n"
        )

    print(sep)
    print(f"Relatório salvo em: {arquivo_relatorio}")


if __name__ == "__main__":
    run_all_instances("instances/A")
