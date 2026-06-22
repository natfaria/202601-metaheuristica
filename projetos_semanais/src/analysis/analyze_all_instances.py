#!/usr/bin/env python3
"""
Comprehensive analysis: Compare ALL instances (A, B, tmp) across all algorithms.
Identifies instances that did NOT reach known optimum.
"""

import os
import sys
import csv
from collections import defaultdict

sys.path.insert(0, os.path.dirname(__file__))

# Get script directory for resolving relative paths
script_dir = os.path.dirname(os.path.abspath(__file__))
base_dir = os.path.dirname(os.path.dirname(script_dir))  # Up to projetos_semanais

# Store: instance -> algo -> {cost, optimal}
all_results = defaultdict(dict)

# CSV files to process (prioritizing newer versions)
csv_files = {
    # Main metaheuristics (latest)
    'BRKGA': [os.path.join(base_dir, 'solutions/brkga/A/resultados_brkga.csv'), os.path.join(base_dir, 'solutions/brkga/B/resultados_brkga.csv'), os.path.join(base_dir, 'solutions/brkga/tmp/resultados_brkga.csv')],
    'GA': [os.path.join(base_dir, 'solutions/ga/A/resultados_ga.csv'), os.path.join(base_dir, 'solutions/ga/B/resultados_ga.csv'), os.path.join(base_dir, 'solutions/ga/tmp/resultados_ga.csv')],
    'GRASP': [os.path.join(base_dir, 'solutions/grasp/A/resultados_grasp.csv'), os.path.join(base_dir, 'solutions/grasp/B/resultados_grasp.csv'), os.path.join(base_dir, 'solutions/grasp/tmp/resultados_grasp.csv')],
    'ILS': [os.path.join(base_dir, 'solutions/ils/A/resultados_ils.csv'), os.path.join(base_dir, 'solutions/ils/B/resultados_ils.csv'), os.path.join(base_dir, 'solutions/ils/tmp/resultados_ils.csv')],
    'SA': [os.path.join(base_dir, 'solutions/sa/A/resultados_sa.csv'), os.path.join(base_dir, 'solutions/sa/B/resultados_sa.csv'), os.path.join(base_dir, 'solutions/sa/tmp/resultados_sa.csv')],
    'VNS': [os.path.join(base_dir, 'solutions/vns/A/resultados_vns.csv'), os.path.join(base_dir, 'solutions/vns/B/resultados_vns.csv'), os.path.join(base_dir, 'solutions/vns/tmp/resultados_vns.csv')],
    # Older projects (for reference)
    'Heuristics': [os.path.join(base_dir, 'solutions/heuristics/A/resultados_finais.csv'), os.path.join(base_dir, 'solutions/heuristics/A/resultados_projeto3.csv')],
    'SA_old': [os.path.join(base_dir, 'solutions/projeto_4/A/resultados_projeto4.csv'), os.path.join(base_dir, 'solutions/projeto_4/B/resultados_projeto4.csv')],
    'GA_old': [os.path.join(base_dir, 'solutions/projeto_5/A/resultados_projeto5.csv'), os.path.join(base_dir, 'solutions/projeto_5/B/resultados_projeto5.csv')],
}

print("="*90)
print("READING ALL RESULTS (A, B, tmp)")
print("="*90 + "\n")

for algo_name, csv_list in csv_files.items():
    total_read = 0
    
    for csv_file in csv_list:
        if not os.path.exists(csv_file):
            continue
        
        try:
            with open(csv_file, 'r', encoding='utf-8') as f:
                content = f.read()
                delimiter = ';' if ';' in content.split('\n')[0] else ','
            
            with open(csv_file, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f, delimiter=delimiter)
                
                for row in reader:
                    # Get instance name
                    instance = None
                    for key in ['Instancia', 'Instance', 'instance', 'INSTANCE']:
                        if key in row and row[key]:
                            instance = row[key].replace('.vrp', '').strip()
                            break
                    
                    if not instance:
                        continue
                    
                    # Get cost
                    cost = None
                    for key in [f'Custo_{algo_name}', f'Custo {algo_name}', 'Custo', 'Cost', 'CUSTO']:
                        if key in row and row[key]:
                            try:
                                cost = float(row[key])
                                break
                            except:
                                pass
                    
                    if cost is None:
                        continue
                    
                    # Get optimal
                    optimal = None
                    for key in ['Otimo', 'Optimal', 'OTIMO']:
                        if key in row and row[key]:
                            try:
                                optimal = float(row[key])
                                break
                            except:
                                pass
                    
                    all_results[instance][algo_name] = {
                        'cost': cost,
                        'optimal': optimal
                    }
                    total_read += 1
        
        except Exception as e:
            print(f"⚠ Error reading {csv_file}: {e}")
    
    if total_read > 0:
        print(f"✓ {algo_name:<15}: {total_read} results")

print(f"\nTotal unique instances: {len(all_results)}")

# Analysis
print("\n" + "="*90)
print("COMPREHENSIVE ANALYSIS")
print("="*90)

# Find best for each instance and check if at optimum
instance_status = {}
for instance, algos in all_results.items():
    optimal = None
    for algo_data in algos.values():
        if algo_data['optimal'] is not None:
            optimal = algo_data['optimal']
            break
    
    if optimal is None:
        continue
    
    best_cost = min(d['cost'] for d in algos.values())
    best_algo = min(algos.items(), key=lambda x: x[1]['cost'])[0]
    gap = ((best_cost - optimal) / optimal) * 100
    
    instance_status[instance] = {
        'optimal': optimal,
        'best_cost': best_cost,
        'best_algo': best_algo,
        'gap': gap,
        'at_optimal': gap < 0.01
    }

# Separate instances
at_optimal = {k: v for k, v in instance_status.items() if v['at_optimal']}
not_at_optimal = {k: v for k, v in instance_status.items() if not v['at_optimal']}

print(f"\nInstances AT optimum: {len(at_optimal)}")
print(f"Instances NOT at optimum: {len(not_at_optimal)}\n")

if not_at_optimal:
    print("="*90)
    print("INSTANCES NOT AT OPTIMUM (sorted by gap)")
    print("="*90 + "\n")
    
    print(f"{'Instance':<20} {'Optimum':>12} {'Best':>12} {'Gap%':>10} {'Algorithm':<12} {'Algos Tested'}")
    print("-" * 90)
    
    for instance, status in sorted(not_at_optimal.items(), key=lambda x: -x[1]['gap']):
        algos_count = len(all_results[instance])
        algos_str = ', '.join(all_results[instance].keys())
        
        print(f"{instance:<20} {status['optimal']:>12.1f} {status['best_cost']:>12.1f} "
              f"{status['gap']:>10.2f}% {status['best_algo']:<12} ({algos_count})")
    
    # Group by gap size
    print("\n" + "="*90)
    print("GROUPED BY GAP SEVERITY")
    print("="*90)
    
    critical = {k: v for k, v in not_at_optimal.items() if v['gap'] > 1.0}
    high = {k: v for k, v in not_at_optimal.items() if 0.5 < v['gap'] <= 1.0}
    medium = {k: v for k, v in not_at_optimal.items() if 0.1 < v['gap'] <= 0.5}
    low = {k: v for k, v in not_at_optimal.items() if v['gap'] <= 0.1}
    
    print(f"\n🔴 CRITICAL (gap > 1.0%): {len(critical)} instances")
    for inst, status in sorted(critical.items(), key=lambda x: -x[1]['gap']):
        print(f"   {inst:<18} {status['gap']:>6.2f}% (best: {status['best_algo']})")
    
    print(f"\n🟠 HIGH (0.5%-1.0%): {len(high)} instances")
    for inst, status in sorted(high.items(), key=lambda x: -x[1]['gap']):
        print(f"   {inst:<18} {status['gap']:>6.2f}% (best: {status['best_algo']})")
    
    print(f"\n🟡 MEDIUM (0.1%-0.5%): {len(medium)} instances")
    for inst, status in sorted(medium.items(), key=lambda x: -x[1]['gap']):
        print(f"   {inst:<18} {status['gap']:>6.2f}% (best: {status['best_algo']})")
    
    print(f"\n🟢 LOW (<0.1%): {len(low)} instances")
    for inst, status in sorted(low.items(), key=lambda x: -x[1]['gap']):
        print(f"   {inst:<18} {status['gap']:>6.2f}% (best: {status['best_algo']})")

else:
    print("✓✓✓ ALL instances reached known optimum!\n")

# Algorithm performance
print("\n" + "="*90)
print("ALGORITHM PERFORMANCE")
print("="*90)

main_algos = ['BRKGA', 'GA', 'GRASP', 'ILS', 'SA', 'VNS']
perf = {}

for algo in main_algos:
    tested = sum(1 for inst in all_results if algo in all_results[inst])
    with_optimal = sum(1 for inst in all_results if algo in all_results[inst] 
                      and all_results[inst][algo]['optimal'] is not None)
    at_opt = sum(1 for inst in all_results if algo in all_results[inst] 
                 and all_results[inst][algo]['optimal'] is not None
                 and abs(all_results[inst][algo]['cost'] - all_results[inst][algo]['optimal']) < 0.01)
    
    perf[algo] = {
        'tested': tested,
        'with_optimal': with_optimal,
        'at_optimal': at_opt,
        'pct': 100 * at_opt / with_optimal if with_optimal > 0 else 0
    }

print(f"\n{'Algorithm':<12} {'Tested':>8} {'With Opt':>10} {'At Opt':>8} {'%':>8}")
print("-" * 50)

for algo in sorted(perf.keys(), key=lambda x: -perf[x]['pct']):
    p = perf[algo]
    print(f"{algo:<12} {p['tested']:>8} {p['with_optimal']:>10} {p['at_optimal']:>8} {p['pct']:>7.1f}%")

print("\n" + "="*90)
