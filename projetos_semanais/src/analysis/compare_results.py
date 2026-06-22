#!/usr/bin/env python3
"""
Compare optimal results across all algorithms on tmp instances.
Identifies which instances have NOT reached the known optimum.
"""

import os
import sys
import csv
from collections import defaultdict

sys.path.insert(0, os.path.dirname(__file__))

# Get script directory for resolving relative paths
script_dir = os.path.dirname(os.path.abspath(__file__))
base_dir = os.path.dirname(os.path.dirname(script_dir))  # Up to projetos_semanais

# Dictionary to store results
best_by_instance = {}
all_results = defaultdict(dict)

# CSV files to process
csv_files = {
    'BRKGA': os.path.join(base_dir, 'solutions/brkga/tmp/resultados_brkga.csv'),
    'GA': os.path.join(base_dir, 'solutions/ga/tmp/resultados_ga.csv'),
    'GRASP': os.path.join(base_dir, 'solutions/grasp/tmp/resultados_grasp.csv'),
    'ILS': os.path.join(base_dir, 'solutions/ils/tmp/resultados_ils.csv'),
    'SA': os.path.join(base_dir, 'solutions/sa/tmp/resultados_sa.csv'),
    'VNS': os.path.join(base_dir, 'solutions/vns/tmp/resultados_vns.csv'),
}

print("Reading result files...\n")

for algo_name, csv_file in csv_files.items():
    if not os.path.exists(csv_file):
        print(f"⚠ {algo_name}: File not found - {csv_file}")
        continue
    
    try:
        with open(csv_file, 'r', encoding='utf-8') as f:
            content = f.read()
            delimiter = ';' if ';' in content.split('\n')[0] else ','
        
        with open(csv_file, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f, delimiter=delimiter)
            count = 0
            
            for row in reader:
                # Get instance name
                instance = None
                for key in ['Instancia', 'Instance', 'instance']:
                    if key in row and row[key]:
                        instance = row[key].replace('.vrp', '')
                        break
                
                if not instance:
                    continue
                
                # Get cost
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
                
                # Get optimal
                optimal = None
                if 'Otimo' in row and row['Otimo']:
                    try:
                        optimal = float(row['Otimo'])
                    except:
                        pass
                
                all_results[algo_name][instance] = {
                    'cost': cost,
                    'optimal': optimal
                }
                
                # Update best found
                if instance not in best_by_instance:
                    best_by_instance[instance] = {
                        'cost': cost,
                        'optimal': optimal,
                        'algo': algo_name
                    }
                elif cost < best_by_instance[instance]['cost']:
                    best_by_instance[instance] = {
                        'cost': cost,
                        'optimal': optimal,
                        'algo': algo_name
                    }
                
                count += 1
        
        print(f"✓ {algo_name:<12}: {count} results")
    except Exception as e:
        print(f"✗ {algo_name}: Error - {e}")

# Analysis
print("\n" + "="*80)
print("ANALYSIS: INSTANCES THAT DID NOT REACH OPTIMUM")
print("="*80)

not_optimal = {}
for instance, data in best_by_instance.items():
    if data['optimal'] is not None:
        cost = data['cost']
        optimal = data['optimal']
        gap = ((cost - optimal) / optimal) * 100
        
        if gap > 0.01:  # tolerance
            not_optimal[instance] = {
                'cost': cost,
                'optimal': optimal,
                'gap': gap,
                'best_algo': data['algo']
            }

if not_optimal:
    print(f"\nInstances that did NOT reach optimum: {len(not_optimal)}\n")
    print(f"{'Instance':<20} {'Optimum':>12} {'Best':>12} {'Gap%':>10} {'Best Algo':<12}")
    print("-" * 68)
    
    sorted_list = sorted(not_optimal.items(), key=lambda x: -x[1]['gap'])
    
    for instance, data in sorted_list:
        print(f"{instance:<20} {data['optimal']:>12.1f} {data['cost']:>12.1f} "
              f"{data['gap']:>10.2f}% {data['best_algo']:<12}")
else:
    print(f"\n✓✓✓ ALL tested instances reached optimum!")

# Summary by algorithm
print("\n" + "="*80)
print("SUMMARY BY ALGORITHM")
print("="*80)

for algo in sorted(all_results.keys()):
    instances_tested = len(all_results[algo])
    instances_with_optimal = sum(1 for inst in all_results[algo] 
                                 if all_results[algo][inst]['optimal'] is not None)
    instances_at_optimal = sum(1 for inst in all_results[algo] 
                               if all_results[algo][inst]['optimal'] is not None 
                               and abs(all_results[algo][inst]['cost'] - 
                                      all_results[algo][inst]['optimal']) < 0.01)
    
    if instances_with_optimal > 0:
        pct = 100 * instances_at_optimal / instances_with_optimal
        print(f"\n{algo}:")
        print(f"  Instances tested:    {instances_tested}")
        print(f"  With known optimum:  {instances_with_optimal}")
        print(f"  At optimum:          {instances_at_optimal} ({pct:.1f}%)")

print("\n" + "="*80)
print(f"TOTAL UNIQUE INSTANCES: {len(best_by_instance)}")
print("="*80)
