#!/usr/bin/env python3
"""
Teste de Robustez Paralelizado - 10 Rodadas x 10 Instâncias x 9 Algoritmos

Objetivo: Avaliar a robustez e consistência de cada algoritmo sob múltiplas
execuções nas instâncias de teste, com paralelização por algoritmo.

Saída: CSV com colunas (rodada, instância, n, k, bks, valor_FO, tempo_s)
       para cada algoritmo em projetos_semanais/reports/<algoritmo>.csv

Paralelização: Cada algoritmo roda em um processo separado (ProcessPoolExecutor).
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

INSTANCES = {
    "A": [
        ("A-n32-k5", 32, 5),
        ("A-n45-k6", 45, 6),
        ("A-n62-k8", 62, 8),
        ("A-n69-k9", 69, 9),
        ("A-n80-k10", 80, 10),
    ],
    "B": [
        ("B-n31-k5", 31, 5),
        ("B-n50-k8", 50, 8),
        ("B-n57-k9", 57, 9),
        ("B-n68-k9", 68, 9),
        ("B-n78-k10", 78, 10),
    ],
}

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

NUM_RUNS = 10
REPORTS_DIR = Path(__file__).parent / "reports"


# ─── Funções Auxiliares ──────────────────────────────────────────────────────

def read_bks_from_vrp(filepath: str) -> float | None:
    """Extrai BKS do COMMENT do arquivo VRP."""
    try:
        with open(filepath, "r") as f:
            for line in f:
                if "Optimal value:" in line or "optimal value:" in line:
                    parts = line.split(":")
                    if len(parts) >= 2:
                        return float(parts[-1].strip())
    except Exception:
        pass
    return None


def ensure_reports_dir():
    """Cria a pasta reports/ se não existir."""
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)


def run_algorithm_all_instances(algo_config: tuple) -> tuple:
    """
    Roda um algoritmo em todas as instâncias por NUM_RUNS rodadas.
    Executado em um processo separado.
    
    Parameters
    ----------
    algo_config : tuple
        (algo_name, algo_class)
    
    Returns
    -------
    tuple
        (algo_name, lista_de_resultados)
    """
    algo_name, algo_class = algo_config
    
    # Concatena todas as instâncias
    all_instances = []
    for group in ["A", "B"]:
        for name, n, k in INSTANCES[group]:
            all_instances.append((name, n, k, group))
    
    algo_results = []
    
    print(f"[{algo_name:12s}] Iniciando {NUM_RUNS} rodadas x {len(all_instances)} instâncias")
    
    # Para cada rodada
    for run_idx in range(NUM_RUNS):
        # Para cada instância
        for instance_name, n, k, group in all_instances:
            try:
                filepath = Path(__file__).parent / "instances" / group / f"{instance_name}.vrp"
                
                # Lê instância e BKS
                problem = read_vrp_instance(str(filepath))
                bks = read_bks_from_vrp(str(filepath))
                
                if bks is None:
                    bks = 0.0
                
                # Define time_limit baseado na dimensão
                time_limit = min(float(n), 30.0)
                
                # Executa algoritmo
                t_start = time.time()
                algo = algo_class()
                solution = algo.solve(problem, time_limit=time_limit)
                elapsed = time.time() - t_start
                
                # Extrai resultado
                is_feasible = solution.is_feasible() and len(solution.get_unvisited_clients()) == 0
                fo_value = solution.total_cost if is_feasible else solution.get_penalized_cost()
                
                # Armazena resultado
                result_row = {
                    "run": run_idx,
                    "instance": instance_name,
                    "n": n,
                    "k": k,
                    "bks": bks,
                    "fo": fo_value,
                    "time_s": elapsed,
                    "feasible": 1 if is_feasible else 0,
                }
                algo_results.append(result_row)
                
            except Exception as e:
                print(f"[{algo_name:12s}] Run {run_idx+1:2d} | {instance_name:15s} | ERROR: {str(e)[:40]}")
    
    print(f"[{algo_name:12s}] ✅ Concluído: {len(algo_results)} resultados")
    return algo_name, algo_results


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
        filepath = Path(__file__).parent / "instances" / group / f"{instance_name}.vrp"
        
        # Lê instância e BKS
        problem = read_vrp_instance(str(filepath))
        bks = read_bks_from_vrp(str(filepath))
        
        if bks is None:
            bks = 0.0
        
        # Define time_limit baseado na dimensão
        time_limit = min(float(n), 30.0)
        
        # Executa algoritmo
        t_start = time.time()
        algo = algo_class()
        solution = algo.solve(problem, time_limit=time_limit)
        elapsed = time.time() - t_start
        
        # Extrai resultado
        is_feasible = solution.is_feasible() and len(solution.get_unvisited_clients()) == 0
        fo_value = solution.total_cost if is_feasible else solution.get_penalized_cost()
        
        # Armazena resultado
        result_row = {
            "run": run_idx,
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
    """Executa o teste de robustez com máxima paralelização."""
    ensure_reports_dir()
    
    print("\n" + "="*100)
    print("TESTE DE ROBUSTEZ PARALELIZADO - 10 Rodadas x 10 Instâncias x 9 Algoritmos")
    print("="*100)
    print(f"Total: {NUM_RUNS} rodadas × 10 instâncias × {len(ALGORITHMS)} algoritmos = 900 tarefas")
    print(f"Modo: Paralelização por tarefa (1 processo por combinação de algoritmo+instância)")
    print(f"Saída: {REPORTS_DIR}/\n")
    
    # Concatena todas as instâncias
    all_instances = []
    for group in ["A", "B"]:
        for name, n, k in INSTANCES[group]:
            all_instances.append((name, n, k, group))
    
    # Cria lista de todas as tarefas (algoritmo, rodada, instância)
    tasks = []
    for algo_name, algo_class in ALGORITHMS.items():
        for run_idx in range(NUM_RUNS):
            for instance_name, n, k, group in all_instances:
                tasks.append((algo_name, algo_class, instance_name, n, k, group, run_idx))
    
    print(f"Submetendo {len(tasks)} tarefas ao pool de processos...")
    
    # Armazena resultados
    results = {algo: [] for algo in ALGORITHMS.keys()}
    completed = 0
    
    # Executa com ProcessPoolExecutor (max_workers = número de CPUs)
    with ProcessPoolExecutor() as executor:
        futures = {executor.submit(run_single_task, task): task for task in tasks}
        
        # Coleta resultados conforme completam
        for future in as_completed(futures):
            algo_name, instance_name, run_idx, result_row = future.result()
            completed += 1
            
            if result_row is not None:
                results[algo_name].append(result_row)
                status = "✓" if result_row["feasible"] == 1 else "✗"
                gap = ((result_row["fo"] - result_row["bks"]) / result_row["bks"] * 100) if result_row["bks"] > 0 else 0
                print(f"[{completed:3d}/{len(tasks)}] {algo_name:12s} | Run {run_idx+1:2d} | {instance_name:15s} | FO={result_row['fo']:8.0f} | Gap={gap:6.2f}% | {status}")
            else:
                print(f"[{completed:3d}/{len(tasks)}] {algo_name:12s} | Run {run_idx+1:2d} | {instance_name:15s} | ERROR")
    
    print(f"\n✅ Todas as {completed} tarefas concluídas!\n")
    
    # Salva resultados por algoritmo
    for algo_name in ALGORITHMS.keys():
        algo_results = results[algo_name]
        csv_path = REPORTS_DIR / f"{algo_name}.csv"
        
        if algo_results:
            with open(csv_path, "w", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=["run", "instance", "n", "k", "bks", "fo", "time_s", "feasible"])
                writer.writeheader()
                writer.writerows(sorted(algo_results, key=lambda r: (r["instance"], r["run"])))
            
            print(f"[CSV] {algo_name:12s}: {csv_path}")
    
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
