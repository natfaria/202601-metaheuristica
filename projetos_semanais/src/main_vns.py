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

from construction import clarke_wright
from local_search import run_2opt, run_shift, run_swap, run_2opt_star
from parser import read_vrp_instance
from vns import run_vns
from utils import salvar_solucao


def polimento_final(sol):
    """Polimento pós-VNS: aplica todos os operadores até convergência total."""
    sol = run_2opt(sol)
    sol = run_shift(sol)
    sol = run_swap(sol)
    sol = run_2opt_star(sol)
    sol = run_2opt(sol)
    return sol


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

    arquivo_csv       = os.path.join(pasta_solucoes_grupo, "resultados_vns.csv")
    arquivo_relatorio = os.path.join(pasta_projeto, f"solution_{grupo}_vns.txt")

    with open(arquivo_csv, "w") as csv_file, open(arquivo_relatorio, "w") as txt_file:

        # ── Cabeçalhos ───────────────────────────────────────────────────────
        csv_file.write(
            "Instancia;Dim;Cap;Custo_Inicial;Custo_VNS;Tempo;Viavel;Otimo;Gap\n"
        )

        cabecalho = (
            f"{'Instância':<15} | {'Dim':<3} | {'Cap':<4} | "
            f"{'Inicial':<7} | {'VNS':<7} | {'Tempo(s)':<8} | "
            f"{'V':<1} | {'Ótimo':<6} | {'Gap'}"
        )
        sep = "-" * len(cabecalho)

        txt_file.write(f"EXECUÇÃO VNS - GRUPO {grupo}\n")
        txt_file.write("=" * len(cabecalho) + "\n")
        txt_file.write(cabecalho + "\n")
        txt_file.write(sep + "\n")

        print(f"\n{'=' * len(cabecalho)}")
        print(f"EXECUÇÃO VNS - GRUPO {grupo}")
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
                limite_vns = float(N)  # DIMACS: 1 s/nó
                print(f" -> {nome_arquivo}: N={N}, limite={limite_vns:.0f}s ...", end="\r")

                # Solução inicial rápida (C&W clássico)
                sol_inicial   = clarke_wright(problem)
                custo_inicial = sol_inicial.total_cost

                # VNS principal
                t_start  = time.time()
                sol_vns  = run_vns(sol_inicial, time_limit=limite_vns)
                tempo_vns = time.time() - t_start

                custo_vns = sol_vns.total_cost
                viavel    = sol_vns.is_feasible()

                # Polimento final apenas se não atingiu o ótimo
                if problem.optimal_value is None or sol_vns.total_cost > problem.optimal_value:
                    sol_vns   = polimento_final(sol_vns)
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
                linha = (
                    f"{nome_arquivo:<15} | {problem.dimension:<3} | "
                    f"{problem.capacity:<4} | {custo_inicial:<7} | {custo_vns:<7} | "
                    f"{tempo_vns:<8.3f} | {v_status:<1} | {otimo_str:<6} | {gap_str}"
                )
                print(linha)
                txt_file.write(linha + "\n")
                csv_file.write(
                    f"{nome_arquivo};{problem.dimension};{problem.capacity};"
                    f"{custo_inicial};{custo_vns};{tempo_vns:.3f};"
                    f"{v_status};{otimo_str};{gap_str}\n"
                )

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
