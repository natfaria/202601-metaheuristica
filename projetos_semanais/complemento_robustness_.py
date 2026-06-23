#!/usr/bin/env python3
"""
Teste de Robustez Paralelizado - Configurable (instâncias x rodadas x algoritmos)

Objetivo: Avaliar a robustez e consistência de cada algoritmo sob múltiplas
execuções nas instâncias de teste, com paralelização completa.

Saída: CSV com colunas (run, algorithm, instance, n, k, bks, fo, time_s, feasible)
       para cada algoritmo em projetos_semanais/reports/<num_instances>_runs/<algoritmo>.csv

Paralelização: Cada tarefa (algoritmo × rodada × instância) roda em um processo separado.
"""
from __future__ import annotations

import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

import time
import csv
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor, as_completed

import numpy as np

from src.parser import read_vrp_instance
from src.ga import GA
from src.brkga import BRKGA
from src.alns import ALNS
from src.sa import SimulatedAnnealing
from src.ils import ILS
from src.vns import VNS
from src.aco import ACO
from src.grasp import GRASP
from src.tabu_search import TabuSearch
from src.construction import clarke_wright


# ─── Configuração ────────────────────────────────────────────────────────────

# TODAS as instâncias disponíveis (A: 27 instâncias, B: 23 instâncias)
ALL_INSTANCES = {
    "A": [
        ("A-n32-k5", 32, 5),
        ("A-n33-k5", 33, 5),
        ("A-n33-k6", 33, 6),
        ("A-n34-k5", 34, 5),
        ("A-n36-k5", 36, 5),
        ("A-n37-k5", 37, 5),
        ("A-n37-k6", 37, 6),
        ("A-n38-k5", 38, 5),
        ("A-n39-k5", 39, 5),
        ("A-n39-k6", 39, 6),
        ("A-n44-k6", 44, 6),
        ("A-n45-k6", 45, 6),
        ("A-n45-k7", 45, 7),
        ("A-n46-k7", 46, 7),
        ("A-n48-k7", 48, 7),
        ("A-n53-k7", 53, 7),
        ("A-n54-k7", 54, 7),
        ("A-n55-k9", 55, 9),
        ("A-n60-k9", 60, 9),
        ("A-n61-k9", 61, 9),
        ("A-n62-k8", 62, 8),
        ("A-n63-k10", 63, 10),
        ("A-n63-k9", 63, 9),
        ("A-n64-k9", 64, 9),
        ("A-n65-k9", 65, 9),
        ("A-n69-k9", 69, 9),
        ("A-n80-k10", 80, 10),
    ],
    "B": [
        ("B-n31-k5", 31, 5),
        ("B-n34-k5", 34, 5),
        ("B-n35-k5", 35, 5),
        ("B-n38-k6", 38, 6),
        ("B-n39-k5", 39, 5),
        ("B-n41-k6", 41, 6),
        ("B-n43-k6", 43, 6),
        ("B-n44-k7", 44, 7),
        ("B-n45-k5", 45, 5),
        ("B-n45-k6", 45, 6),
        ("B-n50-k7", 50, 7),
        ("B-n50-k8", 50, 8),
        ("B-n51-k7", 51, 7),
        ("B-n52-k7", 52, 7),
        ("B-n56-k7", 56, 7),
        ("B-n57-k7", 57, 7),
        ("B-n57-k9", 57, 9),
        ("B-n63-k10", 63, 10),
        ("B-n64-k9", 64, 9),
        ("B-n66-k9", 66, 9),
        ("B-n67-k10", 67, 10),
        ("B-n68-k9", 68, 9),
        ("B-n78-k10", 78, 10),
    ],
}

# SELEÇÃO ESTRATIFICADA: 25 instâncias (14 de A, 11 de B)
# Distribuídas por tamanho para melhor cobertura estatística
def get_stratified_instances(num_a=14, num_b=11):
    """
    Retorna amostra estratificada por tamanho de instância.
    Garante exatamente num_a instâncias de A e num_b de B.
    """
    a_instances = ALL_INSTANCES["A"]
    b_instances = ALL_INSTANCES["B"]
    
    a_small = [x for x in a_instances if x[1] < 45]  # n < 45
    a_medium = [x for x in a_instances if 45 <= x[1] < 65]  # 45 <= n < 65
    a_large = [x for x in a_instances if x[1] >= 65]  # n >= 65
    
    b_small = [x for x in b_instances if x[1] < 45]  # n < 45
    b_medium = [x for x in b_instances if 45 <= x[1] < 65]  # 45 <= n < 65
    b_large = [x for x in b_instances if x[1] >= 65]  # n >= 65
    
    # Função auxiliar para distribuir de forma equilibrada
    def distribute_stratified(small, medium, large, total_needed):
        """Distribui total_needed entre 3 categorias, priorizando equilíbrio."""
        per_group = total_needed // 3
        extra = total_needed % 3
        
        # Aloca base + extras (priorizando pequenas e médias)
        small_need = min(len(small), per_group + (1 if extra > 0 else 0))
        medium_need = min(len(medium), per_group + (1 if extra > 1 else 0))
        large_need = per_group
        
        selected = small[:small_need] + medium[:medium_need]
        
        # Se faltou em alguma categoria, complementa das outras
        current_total = small_need + medium_need
        if current_total < per_group + medium_need:
            large_need = total_needed - small_need - medium_need
        
        large_selected = large[:large_need]
        selected.extend(large_selected)
        
        # Se ainda faltou (porque grandes é pequeno), pega das médias/pequenas
        if len(selected) < total_needed:
            deficit = total_needed - len(selected)
            # Tenta pegar do que sobrou em medium e small
            if len(medium) > medium_need:
                extra_medium = medium[medium_need:medium_need + deficit]
                selected.extend(extra_medium)
                deficit -= len(extra_medium)
            if deficit > 0 and len(small) > small_need:
                extra_small = small[small_need:small_need + deficit]
                selected.extend(extra_small)
        
        return selected[:total_needed]
    
    a_selected = distribute_stratified(a_small, a_medium, a_large, num_a)
    b_selected = distribute_stratified(b_small, b_medium, b_large, num_b)
    
    return a_selected + b_selected

# Configuração padrão
INSTANCES = [
    ("A-n37-k5", "A-n37-k5.vrp"),
    ("A-n37-k6", "A-n37-k6.vrp"),
    ("A-n38-k5", "A-n38-k5.vrp"),
    ("A-n39-k5", "A-n39-k5.vrp"),
    ("A-n39-k6", "A-n39-k6.vrp"),
    ("A-n44-k6", "A-n44-k6.vrp"),
    ("A-n55-k9", "A-n55-k9.vrp"),
    ("A-n60-k9", "A-n60-k9.vrp"),
    ("A-n61-k9", "A-n61-k9.vrp"),
    ("A-n62-k8", "A-n62-k8.vrp"),
    ("A-n63-k10", "A-n63-k10.vrp"),
    ("A-n63-k9", "A-n63-k9.vrp"),
    ("A-n64-k9", "A-n64-k9.vrp"),
    ("B-n39-k5", "B-n39-k5.vrp"),
    ("B-n41-k6", "B-n41-k6.vrp"),
    ("B-n43-k6", "B-n43-k6.vrp"),
    ("B-n44-k7", "B-n44-k7.vrp"),
    ("B-n51-k7", "B-n51-k7.vrp"),
    ("B-n52-k7", "B-n52-k7.vrp"),
    ("B-n56-k7", "B-n56-k7.vrp"),
    ("B-n57-k7", "B-n57-k7.vrp"),
    ("B-n57-k9", "B-n57-k9.vrp"),
    ("B-n63-k10", "B-n63-k10.vrp"),
    ("B-n64-k9", "B-n64-k9.vrp"),
    ("B-n78-k10", "B-n78-k10.vrp"),
]#get_stratified_instances(14, 11)  # 25 instâncias total
NUM_INSTANCES = len(INSTANCES)

ALGORITHMS = {
    "GA": GA,
    "BRKGA": BRKGA,
    "ALNS": ALNS,
    "SA": SimulatedAnnealing,
    "ILS": ILS,
    "VNS": VNS,
    "ACO": ACO,
    "GRASP": GRASP,
    "Tabu": TabuSearch,
}

NUM_RUNS = 30
REPORTS_DIR = Path(__file__).parent / "reports2" / f"{NUM_INSTANCES}_runs"


# ─── Funções Auxiliares ──────────────────────────────────────────────────────

def read_bks_from_sol(filepath: str) -> float | None:
    """Extrai BKS do arquivo .sol (Cost XXXX na última linha)."""
    try:
        with open(filepath, "r") as f:
            for line in f:
                if line.startswith("Cost"):
                    parts = line.split()
                    if len(parts) >= 2:
                        return float(parts[1])
    except Exception:
        pass
    return None


def read_bks_from_vrp(filepath: str) -> float | None:
    """Extrai BKS do COMMENT do arquivo VRP (Optimal value: XXXX)."""
    try:
        with open(filepath, "r") as f:
            for line in f:
                if "Optimal value:" in line or "optimal value:" in line:
                    parts = line.split(":")
                    if len(parts) >= 2:
                        value_str = parts[-1].strip().rstrip(")")
                        return float(value_str)
    except Exception:
        pass
    return None


def get_bks(instance_dir: Path, instance_name: str) -> float | None:
    """
    Obtém BKS primeiro tentando arquivo .sol, depois .vrp.
    """
    # Tenta .sol primeiro (mais confiável)
    sol_file = instance_dir / f"{instance_name}.sol"
    if sol_file.exists():
        bks = read_bks_from_sol(str(sol_file))
        if bks is not None:
            return bks
    
    # Fallback: .vrp
    vrp_file = instance_dir / f"{instance_name}.vrp"
    if vrp_file.exists():
        bks = read_bks_from_vrp(str(vrp_file))
        if bks is not None:
            return bks
    
    return None



def ensure_reports_dir():
    """Cria a pasta reports/ se não existir."""
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)


def run_single_task(task: tuple) -> tuple:
    """
    Roda uma única combinação (algoritmo, rodada, instância) em um processo.
    
    Parameters
    ----------
    task : tuple
        (algo_name, algo_class, instance_name, n, k, group, run_idx)
    
    Returns
    -------
    tuple
        (algo_name, instance_name, run_idx, result_row)
    """
    algo_name, algo_class, instance_name, n, k, group, run_idx = task
    
    try:
        instance_dir = Path(__file__).parent / "instances" / group
        
        # Lê instância
        filepath = instance_dir / f"{instance_name}.vrp"
        problem = read_vrp_instance(str(filepath))
        
        # Obtém BKS
        bks = get_bks(instance_dir, instance_name)
        if bks is None:
            bks = 0.0
        
        # Define time_limit como N (número de clientes)
        time_limit = float(n)
        
        # Executa algoritmo
        t_start = time.time()
        algo = algo_class()
        solution = algo.solve(problem, time_limit=time_limit)
        elapsed = time.time() - t_start
        
        # Extrai resultado
        is_feasible = solution.is_feasible() and len(solution.get_unvisited_clients()) == 0
        fo_value = solution.total_cost if is_feasible else solution.get_penalized_cost()
        
        # Armazena resultado (com algorithm na segunda coluna)
        result_row = {
            "run": run_idx,
            "algorithm": algo_name,
            "instance": instance_name,
            "n": n,
            "k": k,
            "bks": bks,
            "fo": fo_value,
            "time_s": elapsed,
            "feasible": 1 if is_feasible else 0,
        }
        
        return algo_name, instance_name, run_idx, result_row
    
    except Exception as e:
        return algo_name, instance_name, run_idx, None


def run_robustness_test():
    """Executa o teste de robustez com máxima paralelização e salvamento incremental."""
    ensure_reports_dir()

    # Catálogo completo para resolver n/k/grupo a partir do nome da instância.
    # Isso permite usar INSTANCES em múltiplos formatos, como:
    # (name, n, k), (name, file.vrp), (name, n, k, group).
    instance_catalog = {}
    for group, instances in ALL_INSTANCES.items():
        for name, n, k in instances:
            instance_catalog[name] = (n, k, group)
    
    # Converte INSTANCES em lista padronizada (name, n, k, group)
    all_instances = []
    for instance_tuple in INSTANCES:
        if not isinstance(instance_tuple, tuple) or len(instance_tuple) == 0:
            continue

        name = instance_tuple[0]

        if len(instance_tuple) >= 4 and isinstance(instance_tuple[1], (int, float)) and isinstance(instance_tuple[2], (int, float)):
            # Formato: (name, n, k, group)
            n = int(instance_tuple[1])
            k = int(instance_tuple[2])
            group = str(instance_tuple[3])
        elif len(instance_tuple) >= 3 and isinstance(instance_tuple[1], (int, float)) and isinstance(instance_tuple[2], (int, float)):
            # Formato: (name, n, k)
            n = int(instance_tuple[1])
            k = int(instance_tuple[2])
            group = "A" if name.startswith("A") else "B"
        elif len(instance_tuple) >= 2 and isinstance(instance_tuple[1], str):
            # Formato: (name, file.vrp) -> resolve n/k/grupo pelo catálogo
            if name not in instance_catalog:
                raise ValueError(f"Instância '{name}' não encontrada em ALL_INSTANCES para resolver n/k.")
            n, k, group = instance_catalog[name]
        else:
            raise ValueError(f"Formato de instância inválido: {instance_tuple}")

        all_instances.append((name, n, k, group))
    
    print("\n" + "="*100)
    print(f"TESTE DE ROBUSTEZ PARALELIZADO - {NUM_RUNS} Rodadas x {NUM_INSTANCES} Instâncias x {len(ALGORITHMS)} Algoritmos")
    print("="*100)
    print(f"Total: {NUM_RUNS} rodadas × {NUM_INSTANCES} instâncias × {len(ALGORITHMS)} algoritmos = {NUM_RUNS * NUM_INSTANCES * len(ALGORITHMS)} tarefas")
    print(f"Modo: Paralelização máxima + Salvamento Incremental (CSV atualizado em tempo real)")
    print(f"Saída: {REPORTS_DIR}/\n")
    
    # Cria lista de todas as tarefas
    tasks = []
    for algo_name, algo_class in ALGORITHMS.items():
        for run_idx in range(NUM_RUNS):
            for instance_name, n, k, group in all_instances:
                tasks.append((algo_name, algo_class, instance_name, n, k, group, run_idx))
    
    print(f"Submetendo {len(tasks)} tarefas ao pool de processos...\n")
    
    # Armazena resultados
    results = {algo: [] for algo in ALGORITHMS.keys()}
    completed = 0
    
    # CSV fieldnames (com algorithm ao lado de run)
    csv_fieldnames = ["run", "algorithm", "instance", "n", "k", "bks", "fo", "time_s", "feasible"]
    
    # Executa com ProcessPoolExecutor
    with ProcessPoolExecutor() as executor:
        futures = {executor.submit(run_single_task, task): task for task in tasks}
        
        # Coleta resultados conforme completam
        for future in as_completed(futures):
            algo_name, instance_name, run_idx, result_row = future.result()
            completed += 1
            
            if result_row is not None:
                results[algo_name].append(result_row)
                
                # Salva incrementalmente: atualiza CSV do algoritmo
                csv_path = REPORTS_DIR / f"{algo_name}.csv"
                with open(csv_path, "w", newline="") as f:
                    writer = csv.DictWriter(f, fieldnames=csv_fieldnames)
                    writer.writeheader()
                    writer.writerows(sorted(results[algo_name], key=lambda r: (r["instance"], r["run"])))
                
                status = "✓" if result_row["feasible"] == 1 else "✗"
                gap = ((result_row["fo"] - result_row["bks"]) / result_row["bks"] * 100) if result_row["bks"] > 0 else 0
                print(f"[{completed:4d}/{len(tasks)}] {algo_name:12s} | Run {run_idx+1:2d} | {instance_name:15s} | FO={result_row['fo']:8.0f} | Gap={gap:6.2f}% | {status}")
            else:
                print(f"[{completed:4d}/{len(tasks)}] {algo_name:12s} | Run {run_idx+1:2d} | {instance_name:15s} | ERROR")
    
    print(f"\n✅ Todas as {completed} tarefas concluídas!\n")
    
    # Resumo final
    print("\n" + "="*100)
    print("RESUMO FINAL - RESULTADOS CONSOLIDADOS")
    print("="*100)
    
    summary_data = []
    
    for algo_name in sorted(ALGORITHMS.keys()):
        algo_results = results.get(algo_name, [])
        if not algo_results:
            print(f"\n{algo_name:12s}: ❌ Sem resultados")
            continue
        
        fo_values = [r["fo"] for r in algo_results if r["feasible"] == 1]
        feasible_count = sum(1 for r in algo_results if r["feasible"] == 1)
        
        if fo_values:
            avg_fo = np.mean(fo_values)
            std_fo = np.std(fo_values)
            min_fo = np.min(fo_values)
            max_fo = np.max(fo_values)
            avg_time = np.mean([r["time_s"] for r in algo_results])
            
            summary_data.append({
                "algoritmo": algo_name,
                "viáveis": f"{feasible_count}/{len(algo_results)}",
                "média": avg_fo,
                "std": std_fo,
                "mín": min_fo,
                "máx": max_fo,
                "tempo_médio": avg_time,
            })
            
            print(f"{algo_name:12s}: Viáveis={feasible_count:3d}/{len(algo_results):3d} | Média={avg_fo:8.1f} ±{std_fo:6.1f} | Min={min_fo:8.1f} | Max={max_fo:8.1f} | AvgTime={avg_time:6.2f}s")
        else:
            print(f"{algo_name:12s}: ❌ Nenhuma solução viável")
    
    # Salva resumo consolidado
    summary_path = REPORTS_DIR / "RESUMO.csv"
    if summary_data:
        with open(summary_path, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=["algoritmo", "viáveis", "média", "std", "mín", "máx", "tempo_médio"])
            writer.writeheader()
            writer.writerows(summary_data)
        print(f"\n✅ Resumo salvo em {summary_path}")
    
    print("\n" + "="*100)
    print(f"✅ Teste concluído! Todos os resultados em {REPORTS_DIR}/")
    print("="*100 + "\n")


if __name__ == "__main__":
    run_robustness_test()
