#!/usr/bin/env python3
"""
Deep analysis: For each instance NOT at optimum, show detailed performance.
"""

import os
import sys
import csv
from collections import defaultdict

sys.path.insert(0, os.path.dirname(__file__))

# Get script directory for resolving relative paths
script_dir = os.path.dirname(os.path.abspath(__file__))
base_dir = os.path.dirname(os.path.dirname(script_dir))  # Up to projetos_semanais

all_results = defaultdict(dict)

csv_files = {
    'BRKGA': [os.path.join(base_dir, 'solutions/brkga/A/resultados_brkga.csv'), os.path.join(base_dir, 'solutions/brkga/B/resultados_brkga.csv'), os.path.join(base_dir, 'solutions/brkga/tmp/resultados_brkga.csv')],
    'GA': [os.path.join(base_dir, 'solutions/ga/A/resultados_ga.csv'), os.path.join(base_dir, 'solutions/ga/B/resultados_ga.csv'), os.path.join(base_dir, 'solutions/ga/tmp/resultados_ga.csv')],
    'GRASP': [os.path.join(base_dir, 'solutions/grasp/A/resultados_grasp.csv'), os.path.join(base_dir, 'solutions/grasp/B/resultados_grasp.csv'), os.path.join(base_dir, 'solutions/grasp/tmp/resultados_grasp.csv')],
    'ILS': [os.path.join(base_dir, 'solutions/ils/A/resultados_ils.csv'), os.path.join(base_dir, 'solutions/ils/B/resultados_ils.csv'), os.path.join(base_dir, 'solutions/ils/tmp/resultados_ils.csv')],
    'SA': [os.path.join(base_dir, 'solutions/sa/A/resultados_sa.csv'), os.path.join(base_dir, 'solutions/sa/B/resultados_sa.csv'), os.path.join(base_dir, 'solutions/sa/tmp/resultados_sa.csv')],
    'VNS': [os.path.join(base_dir, 'solutions/vns/A/resultados_vns.csv'), os.path.join(base_dir, 'solutions/vns/B/resultados_vns.csv'), os.path.join(base_dir, 'solutions/vns/tmp/resultados_vns.csv')],
}

for algo_name, csv_list in csv_files.items():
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
                    instance = None
                    for key in ['Instancia', 'Instance', 'instance', 'INSTANCE']:
                        if key in row and row[key]:
                            instance = row[key].replace('.vrp', '').strip()
                            break
                    
                    if not instance:
                        continue
                    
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
                    
                    optimal = None
                    for key in ['Otimo', 'Optimal', 'OTIMO']:
                        if key in row and row[key]:
                            try:
                                optimal = float(row[key])
                                break
                            except:
                                pass
                    
                    # Get more info if available
                    time = None
                    viable = None
                    for key in ['Tempo', 'Time']:
                        if key in row and row[key]:
                            try:
                                time = float(row[key])
                                break
                            except:
                                pass
                    
                    for key in ['Viavel', 'Feasible']:
                        if key in row:
                            viable = row[key]
                            break
                    
                    all_results[instance][algo_name] = {
                        'cost': cost,
                        'optimal': optimal,
                        'time': time,
                        'viable': viable
                    }
        
        except Exception as e:
            pass

# Find instances NOT at optimum
not_optimal_instances = []
for instance, algos in sorted(all_results.items()):
    optimal = None
    for algo_data in algos.values():
        if algo_data['optimal'] is not None:
            optimal = algo_data['optimal']
            break
    
    if optimal is None:
        continue
    
    best_cost = min(d['cost'] for d in algos.values())
    gap = ((best_cost - optimal) / optimal) * 100
    
    if gap > 0.01:
        not_optimal_instances.append((instance, optimal, best_cost, gap, algos))

print("="*100)
print("DETAILED ANALYSIS: INSTANCES NOT AT OPTIMUM")
print("="*100)

for instance, optimal, best_cost, gap, algos in sorted(not_optimal_instances, key=lambda x: -x[3]):
    print(f"\n{'━'*100}")
    print(f"  {instance.upper()}")
    print(f"  Optimum: {optimal:.1f}  |  Best found: {best_cost:.1f}  |  Gap: {gap:.2f}%")
    print(f"{'━'*100}")
    
    # Sort by cost
    sorted_algos = sorted(algos.items(), key=lambda x: x[1]['cost'])
    
    print(f"\n  {'Algorithm':<12} {'Cost':>10} {'Gap%':>10} {'Time(s)':>10} {'Feasible':<10}")
    print(f"  {'-'*54}")
    
    for algo, data in sorted_algos:
        algo_gap = ((data['cost'] - optimal) / optimal) * 100
        marker = "✓ OPTIMAL" if algo_gap < 0.01 else f"{algo_gap:>6.2f}%"
        time_str = f"{data['time']:.1f}" if data['time'] is not None else "N/A"
        viable_str = str(data['viable']) if data['viable'] is not None else "N/A"
        
        print(f"  {algo:<12} {data['cost']:>10.1f} {marker:>10} {time_str:>10} {viable_str:<10}")
    
    # Analysis
    best_algo = min(sorted_algos, key=lambda x: x[1]['cost'])[0]
    print(f"\n  💡 Best algorithm: {best_algo}")
    print(f"  💡 Gap to optimum: {gap:.2f}% (costs {best_cost - optimal:.1f} more)")
    
    # Check if there's a clear winner
    costs = [d['cost'] for d in algos.values()]
    if len(set(costs)) == 1:
        print(f"  ⚠️  All algorithms found the SAME solution (not optimal by {gap:.2f}%)")
    else:
        worst = max(costs)
        best = min(costs)
        spread = worst - best
        print(f"  📊 Algorithm spread: {spread:.1f} (range: {best:.1f} to {worst:.1f})")

print("\n" + "="*100)
print("SUMMARY")
print("="*100)

# Group by severity
critical = [x for x in not_optimal_instances if x[3] > 1.0]
high = [x for x in not_optimal_instances if 0.5 < x[3] <= 1.0]
medium = [x for x in not_optimal_instances if 0.1 < x[3] <= 0.5]
low = [x for x in not_optimal_instances if x[3] <= 0.1]

print(f"\n🔴 CRITICAL (>1.0%): {len(critical)}")
for inst, opt, best, gap, _ in critical:
    print(f"   {inst:<20} {gap:>6.2f}%")

print(f"\n🟠 HIGH (0.5-1.0%): {len(high)}")
for inst, opt, best, gap, _ in high:
    print(f"   {inst:<20} {gap:>6.2f}%")

print(f"\n🟡 MEDIUM (0.1-0.5%): {len(medium)}")
for inst, opt, best, gap, _ in medium:
    print(f"   {inst:<20} {gap:>6.2f}%")

print(f"\n🟢 LOW (<0.1%): {len(low)}")
for inst, opt, best, gap, _ in low:
    print(f"   {inst:<20} {gap:>6.2f}%")

print(f"\n{'='*100}\n")
