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
import sys
import os
import glob
import pandas as pd
from pathlib import Path

# ── Configuração de paths ────────────────────────────────────────────────────
_ROOT          = os.path.dirname(os.path.abspath(__file__))
_PROJ_DIR      = os.path.join(_ROOT, "projetos_semanais")
_INSTANCES_DIR = os.path.join(_PROJ_DIR, "instances")

# Adiciona projetos_semanais/ ao path (não src/) para que imports relativos funcionem
# Os módulos em src/cli/ usam "from ..algorithms" que requer pacote completo
if _PROJ_DIR not in sys.path:
    sys.path.insert(0, _PROJ_DIR)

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
    from src.cli.main_heuristics import run_all_instances  # importação adiada para isolar contexto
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
    from src.cli.main_sa import run_all_instances  # importação adiada para isolar contexto
    run_all_instances(folder_path)


def run_ga(folder_path: str) -> None:
    """
    Executa o Projeto 5: Algoritmos Genéticos.

    Parameters
    ----------
    folder_path : str
        Caminho absoluto para a pasta de instâncias ``.vrp``.
    """
    from src.cli.main_ga import run_all_instances  # importação adiada para isolar contexto
    run_all_instances(folder_path)
    
def run_brkga(folder_path: str) -> None:
    """
    Executa o Projeto 6: Biased Random-Key Genetic Algorithm (BRKGA).

    Parameters
    ----------
    folder_path : str
        Caminho absoluto para a pasta de instâncias ``.vrp``.
    """
    from src.cli.main_brkga import run_all_instances  # importação adiada para isolar contexto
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
    from src.cli.main_vns import run_all_instances  # importação adiada para isolar contexto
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
    from src.cli.main_grasp import run_all_instances  # importação adiada para isolar contexto
    run_all_instances(folder_path)
    
def run_ils(folder_path: str) -> None:
    """
    Executa o Projeto 9: ILS — Iterated Local Search.

    Parameters
    ----------
    folder_path : str
        Caminho absoluto para a pasta de instâncias ``.vrp``.
    """
    from src.cli.main_ils import run_all_instances  # importação adiada para isolar contexto
    run_all_instances(folder_path)


def run_tabu_search(folder_path: str) -> None:
    """
    Executa o Projeto 10: Tabu Search (TS).

    Lista tabu dinâmica com critério de aspiração, best-fit neighbor selection
    e diversificação automática por perturbação.

    Parameters
    ----------
    folder_path : str
        Caminho absoluto para a pasta de instâncias ``.vrp``.
    """
    from src.cli.main_tabu_search import run_all_instances  # importação adiada para isolar contexto
    run_all_instances(folder_path)


def run_aco(folder_path: str) -> None:
    """
    Executa o Projeto 11: ACO — Ant Colony Optimization.

    Feromônio em arestas com construção gulosa, depósito adaptativo
    e best-fit para reparação de soluções.

    Parameters
    ----------
    folder_path : str
        Caminho absoluto para a pasta de instâncias ``.vrp``.
    """
    from src.cli.main_aco import run_all_instances  # importação adiada para isolar contexto
    run_all_instances(folder_path)


def run_alns(folder_path: str) -> None:
    """
    Executa o Projeto 12: ALNS — Adaptive Large Neighborhood Search.

    Operadores de destruição (random, worst-cost) + reparação (best-fit, greedy)
    com pesos adaptativos e threshold accepting.

    Parameters
    ----------
    folder_path : str
        Caminho absoluto para a pasta de instâncias ``.vrp``.
    """
    from src.cli.main_alns import run_all_instances  # importação adiada para isolar contexto
    run_all_instances(folder_path)


# =================================
# Execução de todos os projetos
# =================================

def run_all_projects() -> None:
    """
    Executa todos os 10 projetos de metaheurísticas em sequência.

    Para cada projeto, roda todas as instâncias disponíveis (A, B, C, etc.)
    e salva os resultados em suas respectivas pastas de soluções.

    O usuário pode interromper com Ctrl+C a qualquer momento.
    """
    # Lista de todos os projetos em ordem
    _ALL_PROJECTS = [
        ("1", run_heuristic, "Heurísticas Construtivas + Busca Local"),
        ("2", run_sa, "SA - Simulated Annealing"),
        ("3", run_ga, "GA - Algoritmos Genéticos"),
        ("4", run_brkga, "BRKGA - Biased Random-Key Genetic Algorithm"),
        ("5", run_vns, "VNS - Variable Neighborhood Search (GVNS)"),
        ("6", run_grasp, "GRASP - Greedy Randomized Adaptive Search"),
        ("7", run_ils, "ILS - Iterated Local Search"),
        ("8", run_tabu_search, "TS - Tabu Search"),
        ("9", run_aco, "ACO - Ant Colony Optimization"),
        ("10", run_alns, "ALNS - Adaptive Large Neighborhood Search"),
    ]

    # Obtém as pastas de instâncias disponíveis
    if not os.path.isdir(_INSTANCES_DIR):
        print(f"Erro: pasta de instâncias não encontrada em {_INSTANCES_DIR}")
        return

    subfolders = sorted(
        d for d in os.listdir(_INSTANCES_DIR)
        if os.path.isdir(os.path.join(_INSTANCES_DIR, d))
    )

    if not subfolders:
        print(f"Erro: nenhuma pasta de instâncias encontrada em {_INSTANCES_DIR}")
        return

    instance_folders = [os.path.join(_INSTANCES_DIR, d) for d in subfolders]

    print("\n" + "="*60)
    print("  EXECUÇÃO BATCH DE TODOS OS PROJETOS")
    print("="*60)
    print(f"  Instâncias: {', '.join(subfolders)}")
    print(f"  Projetos: 10 metaheurísticas")
    print("="*60 + "\n")

    project_count = 0
    failed_projects = []

    for project_id, runner, project_name in _ALL_PROJECTS:
        project_count += 1
        print(f"\n{'█'*60}")
        print(f"  [{project_count}/10] {project_name}")
        print(f"{'█'*60}\n")

        try:
            for instance_folder in instance_folders:
                folder_name = os.path.basename(instance_folder)
                print(f"\n  → Instâncias: {folder_name}")
                print(f"  {'─'*56}")
                runner(instance_folder)

            print(f"\n  ✓ {project_name} — Concluído com sucesso")

        except KeyboardInterrupt:
            print(f"\n  ⚠ Execução interrompida pelo usuário durante {project_name}")
            failed_projects.append(project_name)
            raise
        except Exception as exc:
            print(f"\n  ✗ Erro em {project_name}: {exc}")
            failed_projects.append(f"{project_name} (erro: {exc})")

    print("\n" + "="*60)
    print("  RESUMO DA EXECUÇÃO BATCH")
    print("="*60)
    print(f"  Projetos executados: {project_count - len(failed_projects)}/10")

    if failed_projects:
        print(f"\n  Projetos com problemas:")
        for proj in failed_projects:
            print(f"    - {proj}")
    else:
        print(f"\n  ✓ Todos os projetos executados com sucesso!")

    print("="*60 + "\n")

 
    
# =================================
# Projeto Final
# =================================

def run_final(_folder=None) -> None:
    """
    Projeto Final: CAP — Classroom Assignment Problem (UNIFESP).

    Exibe sub-menu com duas opções:
      1. Rodar o pipeline de dados (raw → interim → processed)
      2. Rodar o motor de otimização (carrega processed, inicializa decoder)
    """
    import importlib.util

    _FINAL_ROOT = os.path.join(_ROOT, "projeto_final")
    _FINAL_SRC  = os.path.join(_FINAL_ROOT, "src")

    def _import(name: str):
        """Carrega um módulo de projeto_final/src/ sem conflito de nomes."""
        filepath = os.path.join(_FINAL_SRC, f"{name}.py")
        spec = importlib.util.spec_from_file_location(f"_pf_{name}", filepath)
        mod  = importlib.util.module_from_spec(spec)
        # Garante que imports internos do módulo resolvam corretamente
        if _FINAL_SRC not in sys.path:
            sys.path.insert(0, _FINAL_SRC)
        spec.loader.exec_module(mod)
        return mod

    _SUBMENU = """\

╔══════════════════════════════════════════════════════════╗
║      Projeto Final — CAP / UNIFESP (2026/1)              ║
╠══════════════════════════════════════════════════════════╣
║  1.  Rodar Pipeline de Dados                             ║
║      (raw → interim → processed + distâncias)            ║
║  2.  Rodar Motor de Otimização                           ║
║      (carrega processed, inicializa decoder)             ║
║  V.  Voltar ao menu principal                            ║
║  Q.  Sair do programa                                    ║
╚══════════════════════════════════════════════════════════╝"""

    while True:
        print(_SUBMENU)
        sub = input("Escolha uma opção: ").strip().lower()

        if sub in ("v", "0", "voltar"):
            break

        elif sub in ("q", "sair", "exit"):
            print("\n  Até logo!")
            sys.exit(0)

        elif sub == "1":
            print("\n" + "="*60)
            print("  PIPELINE DE DADOS — CAP")
            print("="*60)
            try:
                build_data = _import("build_data")
                build_data.main()
            except Exception as exc:
                print(f"\n  ❌ Erro no pipeline: {exc}")

        elif sub == "2":
            print("\n" + "="*60)
            print("  MOTOR DE OTIMIZAÇÃO — CAP")
            print("="*60)
            try:
                motor = _import("main")
                motor.main()
            except Exception as exc:
                print(f"\n  ❌ Erro no motor: {exc}")

        else:
            print("  Opção inválida. Digite 1, 2, V ou Q.")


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


# ── Menu de Projetos Semanais (Metaheurísticas) ──────────────────────────────

_METAHEURISTICS_MENU = """\

╔══════════════════════════════════════════════════════════╗
║          Projetos Semanais - Metaheurísticas             ║
╠══════════════════════════════════════════════════════════╣
║  1.  Heurísticas Construtivas + Busca Local              ║
║  2.  SA - Simulated Annealing                            ║
║  3.  GA - Algoritmos Genéticos                           ║
║  4.  BRKGA - Biased Random-Key Genetic Algorithm         ║
║  5.  VNS - Variable Neighborhood Search (GVNS)           ║
║  6.  GRASP - Greedy Randomized Adaptive Search Procedure ║
║  7.  ILS - Iterated Local Search                         ║
║  8.  TS - Tabu Search                                    ║
║  9.  ACO - Ant Colony Optimization                       ║
║  10. ALNS - Adaptive Large Neighborhood Search           ║
║                                                          ║
║  T.  Rodar TODAS as metaheurísticas                      ║
║  R.  Gerar Relatório Final                               ║
║                                                          ║
║  V.  Voltar ao menu principal                            ║
║  Q.  Sair do programa                                    ║
╚══════════════════════════════════════════════════════════╝"""

_MH_HANDLERS = {
    "1": run_heuristic,
    "2": run_sa,
    "3": run_ga,
    "4": run_brkga,
    "5": run_vns,
    "6": run_grasp,
    "7": run_ils,
    "8": run_tabu_search,
    "9": run_aco,
    "10": run_alns,
}

_MH_NAMES = {
    "1": "Heurísticas Construtivas + Busca Local",
    "2": "SA - Simulated Annealing",
    "3": "GA - Algoritmos Genéticos",
    "4": "BRKGA - Biased Random-Key Genetic Algorithm",
    "5": "VNS - Variable Neighborhood Search (GVNS)",
    "6": "GRASP - Greedy Randomized Adaptive Search Procedure",
    "7": "ILS - Iterated Local Search",
    "8": "TS - Tabu Search",
    "9": "ACO - Ant Colony Optimization",
    "10": "ALNS - Adaptive Large Neighborhood Search",
}


def run_metaheuristics_menu() -> None:
    """Loop do menu de projetos semanais (metaheurísticas)."""
    while True:
        print(_METAHEURISTICS_MENU)
        choice = input("Escolha uma opção: ").strip().lower()

        if choice in ("v", "0", "voltar"):
            break

        elif choice in ("q", "sair", "exit"):
            print("\n  Até logo!")
            sys.exit(0)

        elif choice == "t":
            # Executa todas as metaheurísticas
            try:
                run_all_projects()
            except KeyboardInterrupt:
                print("\n  Execução batch interrompida pelo usuário.")
            except Exception as exc:
                print(f"\n  Erro durante execução batch: {exc}")
            continue

        elif choice == "r":
            # Gera relatório final
            try:
                consolidar_relatorio()
            except Exception as exc:
                print(f"\n  Erro ao gerar relatório: {exc}")
            continue

        elif choice in _MH_HANDLERS:
            # Executa metaheurística individual
            folder = _ask_folder()
            try:
                if isinstance(folder, list):
                    for subfolder in folder:
                        print(f"\n{'─'*58}")
                        print(f"  {_MH_NAMES.get(choice, 'Metaheurística')}")
                        print(f"  Instâncias: {os.path.basename(subfolder)}")
                        print(f"{'─'*58}")
                        _MH_HANDLERS[choice](subfolder)
                else:
                    _MH_HANDLERS[choice](folder)
            except KeyboardInterrupt:
                print("\n  Execução interrompida pelo usuário.")
            except Exception as exc:
                print(f"\n  Erro durante a execução: {exc}")
            continue

        else:
            print(f"  Opção inválida. Digite 1-10, T, R, V ou Q.")


# ── Menu principal ───────────────────────────────────────────────────────────

_MAIN_MENU = """\

╔══════════════════════════════════════════════════════════╗
║                    Menu Principal (2026/1)               ║
╠══════════════════════════════════════════════════════════╣
║  1.  Projetos Semanais (Metaheurísticas)                 ║
║  2.  Projeto Final (CAP / UNIFESP)                       ║
║                                                          ║
║  Q.  Sair                                                ║
╚══════════════════════════════════════════════════════════╝"""


def main() -> None:
    """Loop principal do menu de orquestração."""
    while True:
        print(_MAIN_MENU)
        choice = input("Escolha uma opção: ").strip().lower()

        if choice in ("q", "sair", "exit"):
            print("Encerrando. Até logo!")
            break

        elif choice == "1":
            # Abre menu de projetos semanais
            try:
                run_metaheuristics_menu()
            except KeyboardInterrupt:
                print("\n  Execução interrompida pelo usuário.")
            except Exception as exc:
                print(f"\n  Erro: {exc}")
            continue

        elif choice == "2":
            # Abre menu do projeto final
            try:
                run_final()
            except KeyboardInterrupt:
                print("\n  Execução interrompida pelo usuário.")
            except Exception as exc:
                print(f"\n  Erro: {exc}")
            continue

        else:
            print(f"  Opção inválida. Digite 1, 2 ou Q para sair.")

# ============================================================================
# 🦴 CONSOLIDADOR CAVEMAN - TABELA FINAL
# ============================================================================

def consolidar_relatorio():
    """GORGA! Gera tabela final com TUDO - todas instâncias x todas metha
    
    COMO USAR:
    1. python main.py
    2. No menu, digita: cons
    3. Gera relatorio_final.csv automaticamente
    
    OU rodando direto: python -c "from main import consolidar_relatorio; consolidar_relatorio()"
    """
    from collections import defaultdict
    
    print("\n" + "="*80)
    print("🦴 CONSOLIDADOR - TABELA FINAL 🦴")
    print("="*80)
    print("\n1️⃣  Lendo CSVs...")
    
    dados = defaultdict(dict)
    
    for csv_f in glob.glob('resultados/**/*.csv', recursive=True):
        try:
            df = pd.read_csv(csv_f)
            partes = Path(csv_f).parts
            metha = partes[partes.index('resultados')+1] if 'resultados' in partes else 'UNKNOWN'
            
            for _, row in df.iterrows():
                if pd.isna(row.get('instance_name')):
                    continue
                nome = row['instance_name']
                dados[nome][metha] = {
                    'OF': row.get('best_cost', row.get('objective_value')),
                    'RPD': row.get('rpd', row.get('gap')),
                    'T': row.get('best_found_at_s', row.get('time_best_found')),
                    'N': row.get('dimension', row.get('N')),
                    'K': row.get('num_vehicles', row.get('K')),
                    'BKS': row.get('bks', row.get('best_known')),
                }
        except:
            pass
    
    if not dados:
        print("❌ Nenhum CSV em 'resultados/'!")
        return
    
    ms = set().union(*[set(v.keys()) for v in dados.values()])
    print(f"✓ {len(dados)} instâncias, {len(ms)} metha")
    print(f"   {', '.join(sorted(ms))}")
    
    def fmt(v, t='f'):
        if v is None or pd.isna(v):
            return '-'
        try:
            x = float(v)
        except:
            return '-'
        return f'{x:.2f}' if t=='f' else (f'{x:.1f}s' if t=='t' else f'{int(x)}')
    
    print("\n2️⃣  Gerando tabela...")
    
    ms_l = sorted(ms)
    is_l = sorted(dados.keys())
    
    cab = ['Instância', 'N', 'K', 'BKS']
    for m in ms_l:
        cab.extend([f'{m}_OF', f'{m}_RPD(%)', f'{m}_Best(s)'])
    cab.extend(['Status', 'Gap(%)'])
    
    linhas = [cab]
    
    for nome in is_l:
        inst = dados[nome]
        bks = n = k = None
        for m, v in inst.items():
            bks = bks or v.get('BKS')
            n = n or v.get('N')
            k = k or v.get('K')
        
        lin = [nome, fmt(n, 'i'), fmt(k, 'i'), fmt(bks, 'f')]
        mgap = float('inf')
        otim = False
        
        for m in ms_l:
            if m in inst:
                of, rp, t = inst[m].get('OF'), inst[m].get('RPD'), inst[m].get('T')
                lin.extend([fmt(of, 'f'), fmt(rp, 'f'), fmt(t, 't')])
                if rp:
                    try:
                        r = float(rp)
                        mgap = min(mgap, r)
                        otim = otim or (r < 0.5)
                    except:
                        pass
            else:
                lin.extend(['-', '-', '-'])
        
        lin.append('✓' if otim else 'no')
        lin.append(fmt(mgap, 'f') if mgap<float('inf') else '-')
        linhas.append(lin)
    
    df = pd.DataFrame(linhas[1:], columns=linhas[0])
    df.to_csv('relatorio_final.csv', index=False, encoding='utf-8')
    
    print(f"✓ Salvo: relatorio_final.csv")
    print("\n3️⃣  PREVIEW (10 linhas):")
    print(df.head(10).to_string(index=False))
    print("\n" + "="*80 + "\n")

if __name__ == "__main__":
    main()
