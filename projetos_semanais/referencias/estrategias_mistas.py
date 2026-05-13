#!/usr/bin/env python3
"""
Estratégias de otimização dentro do orçamento de tempo fixo (DIMACS).
Análise de quais estratégias podem melhorar os 10 problemas não-ótimos
sem aumentar tempo total.
"""

import os
import csv
from collections import defaultdict

# Ler resultados para análise
all_results = defaultdict(lambda: defaultdict(dict))
non_optimal_instances = {}

csv_files = {
    'BRKGA': ['solutions/brkga/A/resultados_brkga.csv', 'solutions/brkga/B/resultados_brkga.csv'],
    'GA': ['solutions/ga/A/resultados_ga.csv', 'solutions/ga/B/resultados_ga.csv'],
    'GRASP': ['solutions/grasp/A/resultados_grasp.csv', 'solutions/grasp/B/resultados_grasp.csv'],
    'ILS': ['solutions/ils/A/resultados_ils.csv', 'solutions/ils/B/resultados_ils.csv'],
    'SA': ['solutions/sa/A/resultados_sa.csv', 'solutions/sa/B/resultados_sa.csv'],
    'VNS': ['solutions/vns/A/resultados_vns.csv', 'solutions/vns/B/resultados_vns.csv'],
}

for algo_name, csv_list in csv_files.items():
    for csv_file in csv_list:
        if not os.path.exists(csv_file):
            continue
        
        with open(csv_file, 'r', encoding='utf-8') as f:
            content = f.read()
            delimiter = ';' if ';' in content.split('\n')[0] else ','
        
        with open(csv_file, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f, delimiter=delimiter)
            
            for row in reader:
                instance = None
                for key in ['Instancia', 'Instance', 'instance']:
                    if key in row and row[key]:
                        instance = row[key].replace('.vrp', '').strip()
                        break
                
                if not instance:
                    continue
                
                cost = None
                for key in [f'Custo_{algo_name}', f'Custo {algo_name}', 'Custo']:
                    if key in row and row[key]:
                        try:
                            cost = float(row[key])
                            break
                        except:
                            pass
                
                time_taken = None
                for key in ['Tempo', 'Time']:
                    if key in row and row[key]:
                        try:
                            time_taken = float(row[key])
                            break
                        except:
                            pass
                
                optimal = None
                for key in ['Otimo', 'Optimal']:
                    if key in row and row[key]:
                        try:
                            optimal = float(row[key])
                            break
                        except:
                            pass
                
                all_results[instance][algo_name] = {
                    'cost': cost,
                    'time': time_taken,
                    'optimal': optimal
                }

# Identificar não-ótimas
for instance in all_results:
    algos = all_results[instance]
    optimal = None
    for data in algos.values():
        if data['optimal'] is not None:
            optimal = data['optimal']
            break
    
    if optimal is None:
        continue
    
    best_cost = min(d['cost'] for d in algos.values())
    gap = ((best_cost - optimal) / optimal) * 100
    
    if gap > 0.01:
        non_optimal_instances[instance] = {
            'optimal': optimal,
            'best_cost': best_cost,
            'gap': gap,
            'algos': algos
        }

print("="*100)
print("ESTRATÉGIAS DE OTIMIZAÇÃO DENTRO DO ORÇAMENTO DE TEMPO FIXO")
print("="*100)

print(f"\n📊 Instâncias não-ótimas analisadas: {len(non_optimal_instances)}")

# Análise de tempo para cada instância
print("\n" + "="*100)
print("1️⃣  PARALELIZAÇÃO: Qual tempo estamos usando vs. disponível?")
print("="*100)

time_analysis = {}
for instance, data in sorted(non_optimal_instances.items()):
    algos = data['algos']
    
    # Tempo de cada algoritmo
    times = {}
    for algo, algo_data in algos.items():
        if algo_data['time'] is not None:
            times[algo] = algo_data['time']
    
    if times:
        time_analysis[instance] = times
        budget = int(instance.split('-')[1][1:])  # Extract N from A-nXX-kY
        
        # Se rodarmos em sequência
        total_seq = sum(times.values())
        
        # Se rodarmos em paralelo (parallelismo limitado)
        max_time = max(times.values())
        
        print(f"\n{instance} (budget: {budget}s)")
        print(f"  Sequencial:    {total_seq:>6.1f}s (overhead: {(total_seq - budget) / budget * 100:>6.1f}%)")
        print(f"  Paralelo:      {max_time:>6.1f}s (livre: {budget - max_time:>6.1f}s)")
        print(f"  Distribuição:  ", end="")
        for algo, t in sorted(times.items(), key=lambda x: -x[1])[:3]:
            print(f"{algo}({t:.0f}s) ", end="")
        print()

print("\n" + "="*100)
print("2️⃣  SELEÇÃO ADAPTATIVA: Qual algoritmo deveria ser usado?")
print("="*100)

print("\nAnálise de qual algoritmo é melhor para cada tipo de problema:\n")

algo_wins = defaultdict(int)
algo_quality = defaultdict(list)

for instance, data in non_optimal_instances.items():
    algos = data['algos']
    best_cost = data['best_cost']
    
    for algo, algo_data in algos.items():
        cost = algo_data['cost']
        if abs(cost - best_cost) < 0.01:  # Empatou no melhor
            algo_wins[algo] += 1
        
        gap_from_best = ((cost - best_cost) / best_cost) * 100
        algo_quality[algo].append(gap_from_best)

print(f"{'Algorithm':<12} {'Wins':>6} {'Avg Gap from Best':>20} {'Consistency':<15}")
print("-" * 60)

for algo in sorted(algo_wins.keys(), key=lambda x: -algo_wins[x]):
    wins = algo_wins[algo]
    avg_gap = sum(algo_quality[algo]) / len(algo_quality[algo]) if algo_quality[algo] else 0
    
    # Consistência: desvio padrão
    if len(algo_quality[algo]) > 1:
        import statistics
        try:
            std_dev = statistics.stdev(algo_quality[algo])
            consistency = f"σ={std_dev:.2f}%"
        except:
            consistency = "N/A"
    else:
        consistency = "N/A"
    
    print(f"{algo:<12} {wins:>6} {avg_gap:>19.2f}% {consistency:<15}")

print("\n" + "="*100)
print("3️⃣  ESTRATÉGIA SEQUENCIAL COM WARM-START")
print("="*100)

print("""
Estratégia: Rodar algoritmos RÁPIDOS primeiro, depois usar LENTOS como refinamento

Fase 1: Algoritmo RÁPIDO (não usa todo orçamento)
├─ Objetivo: Solução inicial de boa qualidade
├─ Tempo: ~40% do orçamento
└─ Exemplo: SA (~40s), depois GRASP (~20s)

Fase 2: Algoritmo LENTO com WARM-START
├─ Objetivo: Melhorar com busca local intensa
├─ Tempo: ~60% do orçamento remanescente
├─ Inicialização: Usar solução da Fase 1
└─ Exemplo: ILS/VNS com sementes da Fase 1

Vantagem: Ambas fases ganham tempo útil
""")

print("\n" + "="*100)
print("4️⃣  ANÁLISE ESPECÍFICA: O QUE FAZER EM CADA PROBLEMA")
print("="*100)

# Padrão 1: Todos falharam igual (B-n68-k9)
print("\n🔴 PADRÃO 1: TODOS FALHARAM IGUALMENTE (spread pequeno)")
critical = [(inst, data) for inst, data in non_optimal_instances.items() 
            if inst == 'B-n68-k9']

for instance, data in critical:
    times = time_analysis.get(instance, {})
    print(f"\nInstância: {instance}")
    print(f"  Gap: {data['gap']:.2f}%")
    print(f"  Problema: Todos {len(data['algos'])} algoritmos ficam 1-2% acima")
    print(f"\n  Estratégia:")
    print(f"    1. Aumentar exploração: VNS com k=5 ao invés de k=3")
    print(f"    2. Penalidade adaptativa: Usar beta mayor em SA")
    print(f"    3. Hibridização ILS+VNS: Combinar perturbação de ambos")
    print(f"    4. Análise estrutural: Instância é muito restrita?")

# Padrão 2: Spread grande, alguns algoritmos falham
print("\n\n🟠 PADRÃO 2: SPREAD GRANDE (algoritmos discordam)")
spread_cases = [(inst, data) for inst, data in non_optimal_instances.items() 
                if inst in ['A-n64-k9', 'A-n61-k9']]

for instance, data in spread_cases:
    algos = data['algos']
    costs = [d['cost'] for d in algos.values()]
    spread = max(costs) - min(costs)
    
    print(f"\nInstância: {instance}")
    print(f"  Gap: {data['gap']:.2f}%")
    print(f"  Spread: {spread:.1f} (algoritmos discordam)")
    print(f"\n  Estratégia:")
    print(f"    1. Seleção adaptativa: Usar ILS/VNS, evitar GA/BRKGA")
    print(f"    2. Ensemble: Rodar múltiplos melhor, retornar consenso")
    print(f"    3. Revisar operadores: Por que GA falha? (crossover?)")
    print(f"    4. Penalidade customizada: Ajustar para penalizar rotas extras")

# Padrão 3: Quase no ótimo
print("\n\n🟢 PADRÃO 3: PRATICAMENTE NO ÓTIMO (<0.2% gap)")
close_cases = [(inst, data) for inst, data in non_optimal_instances.items() 
               if data['gap'] < 0.2]

for instance, data in close_cases:
    algos = data['algos']
    best_algo = min(algos.items(), key=lambda x: x[1]['cost'])[0]
    
    print(f"\nInstância: {instance}")
    print(f"  Gap: {data['gap']:.3f}% (praticamente ótimo!)")
    print(f"  Melhor algo: {best_algo}")
    print(f"\n  Estratégia:")
    print(f"    1. Otimização fina: Local search mais intenso em final")
    print(f"    2. Time budgeting: Usar último 5% do tempo para 2-opt intenso")
    print(f"    3. Sem mudanças necessárias: Performance adequada")

print("\n" + "="*100)
print("5️⃣  RECOMENDAÇÕES IMPLEMENTÁVEIS")
print("="*100)

print("""
✅ Estratégia 1: ORACLE COM WARM-START (Fácil)
   - Detectar tipo de instância (tamanho, k/n ratio)
   - Para instâncias N < 55: GA/BRKGA + ILS refinement
   - Para instâncias N ≥ 55: GRASP + VNS refinement
   - Usar solução anterior como seed da próxima
   - Tempo: Mesmo orçamento, qualidade melhorada

✅ Estratégia 2: PARALELIZAÇÃO (Médio)
   - Rodar 3 melhores algoritmos em paralelo: ILS, VNS, BRKGA
   - Retornar melhor ao final
   - Tempo: Igual ao algoritmo mais lento (~67s)
   - Qualidade: Garantido >= melhor algoritmo individual

✅ Estratégia 3: TUNING ADAPTATIVO (Médio)
   - Ajustar parâmetros baseado em feedback rápido (primeiros 10s)
   - Se convergência rápida → aumentar exploração
   - Se convergência lenta → mudar operador
   - Exemplo: SA ajusta beta dinamicamente

✅ Estratégia 4: HYBRID PHASE (Difícil)
   - Fase 1 (30s): Construção rápida + busca local
   - Fase 2 (40s): Metaheurística intensiva com seeds múltiplas
   - Exemplo: CW(10s) → SA(15s) → ILS(42s com warm-start SA)

✅ Estratégia 5: ENSEMBLE VOTING (Fácil)
   - Manter histórico das 5 melhores soluções de algoritmos
   - Aplicar local search final nelas
   - Retornar melhor
   - Custo: ~5% do tempo, ganho esperado: 0.1-0.2%
""")

print("\n" + "="*100)
print("6️⃣  ANÁLISE DE VIABILIDADE")
print("="*100)

print("""
🟢 FÁCIL (Implementar hoje):
   ✓ Warm-start entre algoritmos
   ✓ Seleção baseada em características (size, ratio k/n)
   ✓ Time budgeting dinâmico
   ✓ Ensemble simples (votação)

🟡 MÉDIO (Implementar esta semana):
   ✓ Paralelização (3-4 algoritmos)
   ✓ Tuning adaptativo de parâmetros
   ✓ Early stopping inteligente
   ✓ Análise de divergência entre algoritmos

🔴 DIFÍCIL (Implementar depois):
   ✓ Algoritmo totalmente novo
   ✓ Operadores customizados por instância
   ✓ Learning-based selection
""")

print("\n" + "="*100)
