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

from construction import clarke_wright
from parser import read_vrp_instance
from sa import run_simulated_annealing
from utils import salvar_solucao
from local_search import run_2opt, run_shift, run_swap, run_2opt_star

def polimento_final(sol):
    sol = run_2opt(sol)
    sol = run_shift(sol)
    sol = run_swap(sol)
    sol = run_2opt_star(sol)
    sol = run_2opt(sol)
    return sol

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
    arquivos = sorted(glob.glob(padrao))

    if not arquivos:
        print(f"Erro: Nenhuma instância encontrada em {folder_path}")
        return

    # ── Preparação de pastas ─────────────────────────────────────────────────
    grupo                = os.path.basename(folder_path)
    pasta_projeto        = os.path.join("solutions", "projeto_4")
    pasta_solucoes_grupo = os.path.join(pasta_projeto, grupo)
    os.makedirs(pasta_solucoes_grupo, exist_ok=True)

    arquivo_csv         = os.path.join(pasta_solucoes_grupo, "resultados_projeto4.csv")
    arquivo_relatorio   = os.path.join(pasta_projeto, f"solution_{grupo}_proj4.txt")

    with open(arquivo_csv, "w") as csv_file, open(arquivo_relatorio, "w") as txt_file:

        # ── Cabeçalhos ───────────────────────────────────────────────────────
        csv_file.write(
            "Instancia;Dim;Cap;Custo_Inicial;Custo_SA;Tempo;Viavel;Otimo;Gap\n"
        )

        cabecalho = (
            f"{'Instância':<15} | {'Dim':<3} | {'Cap':<4} | "
            f"{'Inicial':<7} | {'SA':<7} | {'Tempo(s)':<8} | "
            f"{'V':<1} | {'Ótimo':<6} | {'Gap'}"
        )
        sep = "-" * len(cabecalho)

        txt_file.write(f"EXECUÇÃO PROJETO 4 (SA) - GRUPO {grupo}\n")
        txt_file.write("=" * len(cabecalho) + "\n")
        txt_file.write(cabecalho + "\n")
        txt_file.write(sep + "\n")

        print(f"\n{'=' * len(cabecalho)}")
        print(f"EXECUÇÃO PROJETO 4 (SA) - GRUPO {grupo}")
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
                limite_sa = float(N)   # DIMACS: 1 s por nó
                print(f" -> {nome_arquivo}: N={N}, limite={limite_sa:.0f}s ...", end="\r")

                # Solução inicial rápida (C&W clássico, λ = 1.0)
                sol_inicial   = clarke_wright(problem)
                custo_inicial = sol_inicial.total_cost

                # Simulated Annealing
                t_start  = time.time()
                sol_sa   = run_simulated_annealing(sol_inicial)
                tempo_sa = time.time() - t_start

                custo_sa = sol_sa.total_cost
                viavel   = sol_sa.is_feasible()

                # Bypass do polimento final se o SA já atingiu o ótimo conhecido
                if problem.optimal_value is not None and sol_sa.total_cost <= problem.optimal_value:
                    sol_final = sol_sa
                    # tempo_sa já captura o instante exato do early stop — não sobrescreve
                else:
                    sol_final = polimento_final(sol_sa)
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
                    salvar_solucao(sol_sa, nome_base, pasta_solucoes_grupo)

                # CSV
                csv_file.write(
                    f"{nome_arquivo};{problem.dimension};{problem.capacity};"
                    f"{custo_inicial};{custo_sa};"
                    f"{tempo_sa:.3f};{viavel};{otimo_str};{gap_str}\n"
                )

                # Linha da tabela
                v_status = "Y" if viavel else "N"
                linha = (
                    f"{nome_arquivo:<15} | {problem.dimension:<3} | "
                    f"{problem.capacity:<4} | {custo_inicial:<7} | {custo_sa:<7} | "
                    f"{tempo_sa:<8.3f} | {v_status:<1} | {otimo_str:<6} | {gap_str}"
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
