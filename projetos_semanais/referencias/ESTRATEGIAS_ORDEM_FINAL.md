# 🎯 Estratégias Finais - Ordem Confirmada do Menu

## 📋 Ordem de Execução (Conforme main.py)

```
1. Heurísticas Construtivas + Busca Local
   ↓
2. SA - Simulated Annealing
   ↓
3. GA - Algoritmos Genéticos
   ↓
4. BRKGA - Biased Random-Key Genetic Algorithm
   ↓
5. VNS - Variable Neighborhood Search
   ↓
6. GRASP - Greedy Randomized Adaptive Search
   ↓
7. ILS - Iterated Local Search
```

## ✅ Regras de Dependência

- **GA (3º)** pode usar: Heurísticas (1º) + SA (2º) como warm-start
- **BRKGA (4º)** pode usar: Heurísticas + SA + GA como warm-start  
- **VNS (5º)** pode usar: Heurísticas + SA + GA + BRKGA como warm-start
- **GRASP (6º)** pode usar: Heurísticas + SA + GA + BRKGA + VNS como warm-start
- **ILS (7º)** pode usar: Heurísticas + SA + GA + BRKGA + VNS + GRASP como warm-start

---

## 🥇 ESTRATÉGIA 1: Warm-Start em Cadeia + Tuning Dinâmico

### GA (3º) - Com Seed de SA

```python
def run_ga_with_warmstart(problem, time_budget):
    # Usar best_sol de SA como seed (warm-start)
    from main_sa import load_best_solution_sa
    sa_best = load_best_solution_sa(problem)
    
    if sa_best and sa_best.is_feasible():
        # Começar com GA seeded por SA
        initial_chromosome = solution_to_chromosome(sa_best)
    else:
        # Fallback: Clarke-Wright
        initial_chromosome = solution_to_chromosome(clarke_wright(problem))
    
    # Tuning dinâmico por tamanho
    N = problem.dimension
    if N >= 65:
        pop_size = 200
        elite_pct = 0.10
        mut_prob = 0.08
    else:
        pop_size = 100
        elite_pct = 0.20
        mut_prob = 0.15
    
    # Inicializar população
    population = [initial_chromosome] + random_population(pop_size - 1)
    
    # Evoluir
    while time.time() - start < time_budget:
        population = evolve(population, elite_pct, mut_prob)
    
    return best_from_population(population)
```

### BRKGA (4º) - Com Seed de GA

```python
def run_brkga_with_warmstart(problem, time_budget):
    # Usar best_sol de GA como elite inicial
    from main_ga import load_best_solution_ga
    ga_best = load_best_solution_ga(problem)
    
    initial_chromosome = solution_to_chromosome(ga_best if ga_best else clarke_wright(problem))
    
    # Tuning dinâmico
    N = problem.dimension
    if N >= 65:
        pop_size = 300
        elite_pct = 0.05
    else:
        pop_size = 200
        elite_pct = 0.10
    
    # População começa com GA seed
    population = [initial_chromosome] + random_population(pop_size - 1)
    
    # Phase 1: Exploração (50%)
    for gen in range(total_generations // 2):
        population = evolve(population, elite_pct=0.05)
    
    # Phase 2: Intensificação (50%)
    for gen in range(total_generations // 2, total_generations):
        population = evolve(population, elite_pct=0.20)
    
    return best_from_population(population)
```

### VNS (5º) - Com Seed de BRKGA

```python
def run_vns_with_warmstart(problem, time_budget):
    # Usar best_sol de BRKGA
    from main_brkga import load_best_solution_brkga
    brkga_best = load_best_solution_brkga(problem)
    
    best = brkga_best if brkga_best else local_search(clarke_wright(problem))
    
    # Tuning dinâmico
    N = problem.dimension
    k_max = 5 if N >= 65 else 3
    
    while time.time() - start < time_budget:
        # Shaking com k adaptativo
        candidate = double_bridge_k_level(best, k)
        candidate = vnd_local_search(candidate)
        
        if cost(candidate) < cost(best):
            best = candidate
            k = 1
        else:
            k = min(k + 1, k_max)
    
    return best
```

### GRASP (6º) - Com Seeds de VNS

```python
def run_grasp_with_warmstart(problem, time_budget):
    from main_vns import load_best_solution_vns
    vns_best = load_best_solution_vns(problem)
    
    # Usar VNS como seed + construção heurística
    elite_pool = []
    if vns_best:
        elite_pool.append(vns_best)
    
    while time.time() - start < time_budget:
        # GRASP: Construção com alpha aleatório
        alpha = random.choice([0.0, 0.25, 0.50, 0.75])
        sol = grasp_construction(problem, alpha)
        
        # VND
        sol = vnd_local_search(sol)
        
        # Elite pool
        if sol.is_feasible():
            elite_pool.try_insert(sol)
    
    return best_from_pool(elite_pool)
```

### ILS (7º) - Com Seeds de GRASP

```python
def run_ils_with_warmstart(problem, time_budget):
    from main_grasp import load_best_solution_grasp
    grasp_best = load_best_solution_grasp(problem)
    
    # Começar com melhor de GRASP
    best = grasp_best if grasp_best else local_search(clarke_wright(problem))
    best = vnd_local_search(best)  # Refinamento
    
    # Tuning dinâmico
    N = problem.dimension
    if N >= 65:
        theta = 0.15
        pt_strength = 0.30
    else:
        theta = 0.05
        pt_strength = 0.20
    
    no_improve_count = 0
    
    while time.time() - start < time_budget:
        # Perturbar
        candidate = double_bridge_perturbation(best, strength=pt_strength)
        candidate = vnd_local_search(candidate)
        
        # Acceptance com theta dinâmico
        theta_adaptive = theta * (1.0 + no_improve_count / 20)
        
        if cost(candidate) <= cost(best) * (1 + theta_adaptive):
            best = candidate
            no_improve_count = 0
        else:
            no_improve_count += 1
            # Aumentar perturbação se sem progresso
            if no_improve_count > 8:
                pt_strength = min(pt_strength + 0.05, 0.50)
                no_improve_count = 0
    
    return best
```

---

## 🥈 ESTRATÉGIA 2: Early Stopping Adaptativo

Monitorar convergência e adaptar comportamento **dentro** do algoritmo.

### VNS com Early Stopping:
```python
def vns_early_stopping_adaptive(problem, time_budget):
    best = load_best_solution_brkga(problem)  # Seed
    no_improve_iterations = 0
    k_max = 4
    
    while time.time() - start < time_budget:
        # Se muitas iterações sem melhora, aumentar exploração
        if no_improve_iterations > 10:
            k_max = min(k_max + 1, 6)
            no_improve_iterations = 0
        
        # Shaking
        candidate = double_bridge_k_level(best, k)
        candidate = vnd_local_search(candidate)
        
        if cost(candidate) < cost(best):
            best = candidate
            no_improve_iterations = 0
        else:
            no_improve_iterations += 1
    
    return best
```

### ILS com Early Stopping:
```python
def ils_early_stopping_adaptive(problem, time_budget):
    best = load_best_solution_grasp(problem)  # Seed
    no_improve_count = 0
    pt_strength = 0.20
    
    while time.time() - start < time_budget:
        # Se sem progresso, aumentar perturbação
        if no_improve_count > 8:
            pt_strength = min(pt_strength + 0.05, 0.50)
            no_improve_count = 0
        else:
            pt_strength = max(pt_strength - 0.02, 0.10)
        
        # Perturbar com força adaptativa
        candidate = double_bridge_perturbation(best, strength=pt_strength)
        candidate = vnd_local_search(candidate)
        
        if cost(candidate) < cost(best):
            best = candidate
            no_improve_count = 0
        else:
            no_improve_count += 1
    
    return best
```

---

## 📊 RANKING FINAL (Ordem Respeitada)

| # | Estratégia | Tempo | Ganho | Risco | Prioridade |
|---|-----------|--------|-------|-------|-----------|
| 🥇 | **Warm-Start em Cadeia + Tuning** | 5-6h | 12-30% | 🟢 Baixo | **HOJE** |
| 🥈 | **Early Stopping Adaptativo** | 2-3h | 5-12% | 🟢 Baixo | **HOJE** |
| 🥉 | **Operadores Adaptativos** | 1-2h | 2-6% | 🟢 Baixo | **AMANHÃ** |
| 4️⃣ | **Fases Balanceadas** | 1-2h | 3-8% | 🟢 Baixo | **AMANHÃ** |
| 5️⃣ | **Penalidades Dinâmicas** | 1-2h | 1-4% | 🟡 Médio | **SEMANA** |

---

## 🚀 PLANO EXECUÇÃO

### 📅 Hoje (5-6h)

**Estratégia 1: Warm-Start em Cadeia**

```
1. GA:   Seed ← SA (melhor solução salva)
2. BRKGA: Seed ← GA
3. VNS:  Seed ← BRKGA
4. GRASP: Multi-seed + elite de VNS
5. ILS:  Seed ← GRASP
```

**Estratégia 2: Early Stopping**

```
- VNS: k_max cresce se sem progresso
- ILS: pt_strength adapta por convergência
- BRKGA: elite_pct muda entre fases
```

---

## 🎯 Ganho Esperado

**Implementar Estratégias 1 + 2** (~6h):

- **Cadeia de warm-start**: Cada algoritmo herda qualidade do anterior
  - GA recebe solução já boa de SA → melhor inicialização
  - BRKGA recebe elite do GA → menos gerações exploratórias
  - VNS começa de BRKGA (já otimizado) → foca refinamento
  - GRASP herda VNS como baseline → elite pool melhor
  - ILS começa de GRASP → menos rejeições iniciais

- **Resultado esperado**: **2-3 das 10 não-ótimas atingem ótimo** 🎯

---

## 📝 Pseudo-Código Simplificado

```python
# Para cada algoritmo (i), na sequência:

def run_algorithm_i_with_strategy():
    # 1. Carregar melhor solução do algoritmo anterior
    previous_best = load_best_from_algorithm(i-1)
    
    # 2. Converter para formato interno (se necessário)
    seed = solution_to_internal_format(previous_best or clarke_wright())
    
    # 3. Inicializar com seed (warm-start)
    initialize_with_seed(seed)
    
    # 4. Tuning dinâmico por tamanho da instância
    params = tune_parameters(problem.dimension)
    
    # 5. Executar com early stopping adaptativo
    while time_remaining():
        if convergence_weak():
            increase_exploration()
        result = iterate_with_params(params)
    
    # 6. Salvar melhor solução
    save_best_solution(result)
    
    return result
```

---

## ✨ Checklist de Implementação

- [ ] **GA**: Adicionar warm-start de SA + tuning dinâmico
- [ ] **BRKGA**: Adicionar warm-start de GA + fases adaptativas
- [ ] **VNS**: Adicionar warm-start de BRKGA + early stopping
- [ ] **GRASP**: Adicionar elite pool baseada em VNS
- [ ] **ILS**: Adicionar warm-start de GRASP + perturbação adaptativa
- [ ] **SA**: Já tem warm-start, adicionar early stopping
- [ ] Criar funções para salvar/carregar melhor solução de cada algoritmo
- [ ] Validar cadeia: cada algoritmo melhora sobre o anterior

