"""
Menu de Orquestração dos Projetos de CVRP.

Permite selecionar interativamente qual projeto executar e em qual
conjunto de instâncias.  Cada projeto é isolado em sua própria função
``run_N``, mantendo o código modular e os módulos originais intactos.

Uso
---
Execute a partir da raiz do workspace::

    python main.py

Estrutura esperada do workspace
--------------------------------
::

    202601-Metaheuristica/
    ├── main.py                   ← este arquivo
    └── projetos_semanais/
        ├── instances/
        │   ├── A/  *.vrp
        │   └── B/  *.vrp
        ├── solutions/
        └── src/
            ├── main_proj3.py
            ├── main_proj4.py
            └── ...
"""
import os
import sys

# ── Configuração de paths ────────────────────────────────────────────────────
_ROOT          = os.path.dirname(os.path.abspath(__file__))
_PROJ_DIR      = os.path.join(_ROOT, "projetos_semanais")
_SRC_DIR       = os.path.join(_PROJ_DIR, "src")
_INSTANCES_DIR = os.path.join(_PROJ_DIR, "instances")

# Adiciona src/ ao path para que os imports internos funcionem
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

# Os pipelines dos projetos usam caminhos relativos (ex.: "solutions/...")
# portanto precisam que o CWD seja projetos_semanais/
os.chdir(_PROJ_DIR)


# ── Funções de projeto ───────────────────────────────────────────────────────

def run_heuristic(folder_path: str) -> None:
    """
    Executa o Projeto 3: Heurísticas Construtivas + Busca Local Determinística.

    Pipeline Multi-Start Clarke & Wright (λ ∈ {0.6 … 1.4}) seguido de
    2-Opt → Shift → Swap → 2-Opt* → 2-Opt para cada solução construída.

    Parameters
    ----------
    folder_path : str
        Caminho absoluto para a pasta de instâncias ``.vrp``.
    """
    from main_proj3 import run_all_instances  # importação adiada para isolar contexto
    run_all_instances(folder_path)


def run_sa(folder_path: str) -> None:
    """
    Executa o Projeto 4: Simulated Annealing.

    Solução inicial via Clarke & Wright clássico (λ = 1.0), refinada pelo
    motor de SA com resfriamento geométrico e vizinhança estocástica.

    Parameters
    ----------
    folder_path : str
        Caminho absoluto para a pasta de instâncias ``.vrp``.
    """
    from main_sa import run_all_instances  # importação adiada para isolar contexto
    run_all_instances(folder_path)


def run_ga(folder_path: str) -> None:
    """
    Executa o Projeto 5: Algoritmos Genéticos.

    Parameters
    ----------
    folder_path : str
        Caminho absoluto para a pasta de instâncias ``.vrp``.
    """
    from main_ga import run_all_instances  # importação adiada para isolar contexto
    run_all_instances(folder_path)
    
def run_brkga(folder_path: str) -> None:
    """
    Executa o Projeto 6: Biased Random-Key Genetic Algorithm (BRKGA).

    Parameters
    ----------
    folder_path : str
        Caminho absoluto para a pasta de instâncias ``.vrp``.
    """
    from main_brkga import run_all_instances  # importação adiada para isolar contexto
    run_all_instances(folder_path)


def run_vns(folder_path: str) -> None:
    """
    Executa o Projeto 7: VNS — Variable Neighborhood Search (GVNS).

    Shaking via k Double-Bridge moves + VND interno
    (2-Opt → Shift → Or-Opt → 2-Opt*) com reinício clássico.

    Parameters
    ----------
    folder_path : str
        Caminho absoluto para a pasta de instâncias ``.vrp``.
    """
    from main_vns import run_all_instances  # importação adiada para isolar contexto
    run_all_instances(folder_path)

def run_grasp(folder_path: str) -> None:
    """
    Executa o Projeto 8: GRASP — Greedy Randomized Adaptive Search Procedure.
    Pipeline por instância
    ----------------------
    1. Leitura da instância via ``read_vrp_instance``.
    2. Construção da solução de referência com ``clarke_wright`` (baseline para
       a coluna "Inicial" na tabela — o GRASP constrói internamente suas sementes).
    3. Refinamento via ``run_grasp`` com budget = problem.dimension segundos (DIMACS).
    4. Salvamento do arquivo ``.sol`` individual (apenas soluções viáveis).
    5. Relatório em CSV e TXT no padrão dos demais projetos.       
    """
    from main_grasp import run_all_instances  # importação adiada para isolar contexto
    run_all_instances(folder_path)
    
def run_ils(folder_path: str) -> None:
    """
    Executa o Projeto 9: ILS — Iterated Local Search.

    Parameters
    ----------
    folder_path : str
        Caminho absoluto para a pasta de instâncias ``.vrp``.
    """
    from main_ils import run_all_instances  # importação adiada para isolar contexto
    run_all_instances(folder_path)
 
    
# =================================
# Projeto Final
# =================================

def run_final(folder_path: str) -> None:
    """
    Placeholder para o Projeto Final.

    Este projeto ainda não foi implementado.

    Parameters
    ----------
    folder_path : str
        Caminho absoluto para a pasta de instâncias ``.vrp`` (ignorado).
    """
    from projeto_final.src.main import main as run_projeto_final  # importação adiada para isolar contexto
    run_projeto_final()
    print("\n[Projeto Final] — Em desenvolvimento.")
    print("UNIFESP - Classroom Assignment Problem (CAP).")


# ── Seleção de pasta de instâncias ──────────────────────────────────────────

def _ask_folder() -> "str | list[str]":
    """
    Exibe as subpastas disponíveis em ``instances/`` e solicita uma escolha.

    O usuário pode selecionar uma pasta pelo número, digitar um caminho
    personalizado, ou escolher executar **todas** as subpastas de uma vez.

    Returns
    -------
    str
        Caminho absoluto para a pasta de instâncias escolhida.
    list[str]
        Lista de todos os caminhos absolutos quando o usuário escolhe "Todas".
    """
    if not os.path.isdir(_INSTANCES_DIR):
        print(f"Aviso: pasta de instâncias não encontrada em {_INSTANCES_DIR}")
        path = input("Informe o caminho completo para a pasta de instâncias: ").strip()
        return path

    subfolders = sorted(
        d for d in os.listdir(_INSTANCES_DIR)
        if os.path.isdir(os.path.join(_INSTANCES_DIR, d))
    )

    all_idx = len(subfolders) + 1

    print("\nPastas de instâncias disponíveis:")
    for idx, name in enumerate(subfolders, start=1):
        print(f"  {idx:>2}. {name}")
    print(f"  {all_idx:>2}. Todas as instâncias (executa cada subpasta em sequência)")
    print(f"   0. Digitar caminho manualmente")

    while True:
        raw = input("Escolha uma opção: ").strip()

        if raw == "0":
            path = input("Caminho para a pasta de instâncias: ").strip()
            if os.path.isdir(path):
                return path
            print("  Caminho inválido. Tente novamente.")

        elif raw.isdigit() and int(raw) == all_idx:
            return [os.path.join(_INSTANCES_DIR, d) for d in subfolders]

        elif raw.isdigit() and 1 <= int(raw) <= len(subfolders):
            return os.path.join(_INSTANCES_DIR, subfolders[int(raw) - 1])

        else:
            print(f"  Opção inválida. Digite um número de 0 a {all_idx}.")


# ── Menu principal ───────────────────────────────────────────────────────────

_MENU = """\

╔══════════════════════════════════════════════════════════╗
║               Metaheurísticas (2026/1)                   ║
╠══════════════════════════════════════════════════════════╣
║  1.  Heurísticas Construtivas + Busca Local              ║
║  2.  SA - Simulated Annealing                            ║
║  3.  GA - Algoritmos Genéticos                           ║
║  4.  BRKGA - Biased Random-Key Genetic Algorithm         ║
║  5.  VNS - Variable Neighborhood Search (GVNS)           ║
║  6.  GRASP - Greedy Randomized Adaptive Search Procedure ║
║  7.  ILS - Iterated Local Search                         ║
║                                                          ║
║  11. Projeto Final                                       ║
║  0.  Sair                                                ║
╚══════════════════════════════════════════════════════════╝"""

_HANDLERS = {
    "1": run_heuristic,
    "2": run_sa,
    "3": run_ga,
    "4": run_brkga,
    "5": run_vns,
    "6": run_grasp,
    "7": run_ils,
    "11": run_final,
}


def main() -> None:
    """Loop principal do menu de orquestração."""
    while True:
        print(_MENU)
        choice = input("Escolha um projeto: ").strip()

        if choice == "0":
            print("Encerrando. Até logo!")
            break

        if choice not in _HANDLERS:
            print(f"  Opção inválida. Digite de 0 a 7 ou 11.")
            continue
        elif choice == "11":
            print("\nCAP - Classroom Assignment Problem.\n\n")
            folder = None  # O Projeto Final não requer pasta de instâncias
        else:
            folder = _ask_folder()

        try:
            if isinstance(folder, list):
                for subfolder in folder:
                    print(f"\n{'─'*58}")
                    print(f"  Executando: {os.path.basename(subfolder)}")
                    print(f"{'─'*58}")
                    _HANDLERS[choice](subfolder)
            else:
                _HANDLERS[choice](folder)
        except KeyboardInterrupt:
            print("\n  Execução interrompida pelo usuário.")
        except Exception as exc:
            print(f"\n  Erro durante a execução: {exc}")


if __name__ == "__main__":
    main()
