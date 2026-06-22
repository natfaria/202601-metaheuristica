#!/usr/bin/env python3
"""
Detailed comparison: shows which algorithms got closest to optimum for each instance.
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
    'BRKGA': os.path.join(base_dir, 'solutions/brkga/tmp/resultados_brkga.csv'),
    'GA': os.path.join(base_dir, 'solutions/ga/tmp/resultados_ga.csv'),
    'GRASP': os.path.join(base_dir, 'solutions/grasp/tmp/resultados_grasp.csv'),
    'ILS': os.path.join(base_dir, 'solutions/ils/tmp/resultados_ils.csv'),
    'SA': os.path.join(base_dir, 'solutions/sa/tmp/resultados_sa.csv'),
    'VNS': os.path.join(base_dir, 'solutions/vns/tmp/resultados_vns.csv'),
}

print("Reading tmp results...\n")

for algo_name, csv_file in csv_files.items():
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
                for key in ['Instancia', 'Instance', 'instance']:
                    if key in row and row[key]:
                        instance = row[key].replace('.vrp', '')
                        break
                
                if not instance:
                    continue
                
                cost = None
                for key in [f'Custo_{algo_name}', f'Custo {algo_name}', 'Custo', 'Cost']:
                    if key in row and row[key]:
                        try:
                            cost = float(row[key])
                            break
                        except:
                            pass
                
                if cost is None:
                    continue
                
                optimal = None
                if 'Otimo' in row and row['Otimo']:
                    try:
                        optimal = float(row['Otimo'])
                    except:
                        pass
                
                all_results[instance][algo_name] = {
                    'cost': cost,
                    'optimal': optimal
                }
    except Exception as e:
        print(f"Error reading {algo_name}: {e}")

# Display detailed results per instance
print("="*90)
print("DETAILED RESULTS FOR TMP INSTANCES")
print("="*90)

for instance in sorted(all_results.keys()):
    algos = all_results[instance]
    
    # Get optimal
    optimal = None
    for algo_data in algos.values():
        if algo_data['optimal'] is not None:
            optimal = algo_data['optimal']
            break
    
    if optimal is None:
        continue
    
    # Find best and if at optimum
    best_cost = min(d['cost'] for d in algos.values())
    at_optimum = abs(best_cost - optimal) < 0.01
    
    print(f"\n{instance}:")
    print(f"  Optimum: {optimal:.1f}")
    print(f"  {'Algorithm':<12} {'Cost':>10} {'Gap%':>10} {'Feasible':>10}")
    print(f"  {'-'*45}")
    
    # Sort by cost
    sorted_algos = sorted(algos.items(), key=lambda x: x[1]['cost'])
    
    for algo, data in sorted_algos:
        gap = ((data['cost'] - optimal) / optimal) * 100
        marker = "✓ OPTIMAL" if gap < 0.01 else f"{gap:>6.2f}%"
        
        print(f"  {algo:<12} {data['cost']:>10.1f} {marker:>10}")
    
    if not at_optimum:
        print(f"  ⚠ NOT at optimum (best gap: {((best_cost - optimal) / optimal) * 100:.2f}%)")

print("\n" + "="*90)
print("INSTANCES NOT AT OPTIMUM")
print("="*90)

not_optimal_instances = []
for instance in sorted(all_results.keys()):
    algos = all_results[instance]
    optimal = None
    for algo_data in algos.values():
        if algo_data['optimal'] is not None:
            optimal = algo_data['optimal']
            break
    
    if optimal is None:
        continue
    
    best_cost = min(d['cost'] for d in algos.values())
    if abs(best_cost - optimal) > 0.01:
        gap = ((best_cost - optimal) / optimal) * 100
        not_optimal_instances.append((instance, optimal, best_cost, gap))

if not_optimal_instances:
    print(f"\n{len(not_optimal_instances)} instances still above optimum:\n")
    for instance, optimal, best_cost, gap in sorted(not_optimal_instances, key=lambda x: -x[3]):
        print(f"  {instance:<20} Opt:{optimal:>8.1f}  Best:{best_cost:>8.1f}  Gap:{gap:>6.2f}%")
else:
    print(f"\n✓✓✓ ALL instances at optimum!")
