# 🎯 Estratégias Válidas (Com Warm-Start e Ordem Respeitada)

## 📋 Regras de Acesso entre Algoritmos

```
GA (1º)     → pode usar: construção heurística
   ↓
BRKGA (2º)  → pode usar: GA + construção heurística
   ↓
ILS (3º)    → pode usar: GA, BRKGA + construção heurística
   ↓
VNS (4º)    → pode usar: GA, BRKGA, ILS + construção heurística
   ↓
GRASP (5º)  → pode usar: GA, BRKGA, ILS, VNS + construção heurística
   ↓
SA (6º)     → pode usar: GA, BRKGA, ILS, VNS, GRASP + construção heurística
```

---

## ✅ ESTRATÉGIAS VÁLIDAS (Rankeadas)

### 🥇 ESTRATÉGIA 1: Warm-Start Heurístico + Tuning Dinâmico (⭐⭐⭐ MÁXIMO)

**Aplicável a**: Todos os 7 algoritmos  
**Princípio**: Usar construção heurística para **seed inicial** + ajustar parâmetros por instância

#### GA com Warm-Start:
```python
def run_ga_with_warmstart(problem, time_budget):
    # Construir solução inicial via Clarke-Wright
    initial_sol = clarke_wright_construction(problem)
    
    # Converter para cromossomo GA
    initial_chromosome = solution_to_chromosome(initial_sol)
    
    # Inicializar população com seed + aleatória
    population = [initial_chromosome] + random_population(pop_size-1)
    
    # Tuning dinâmico por tamanho
    N = problem.dimension
    if N >= 65:
        elite_pct = 0.10
        mut_prob = 0.08
    else:
        elite_pct = 0.20
        mut_prob = 0.15
    
    # Evoluir com população mais informada
    while time.time() - start < time_budget:
        population = evolve(population, elite_pct, mut_prob)
        best = best_from_population(population)
    
    return best
```

#### BRKGA com Warm-Start de GA:
```python
def run_brkga_with_ga_seed(problem, time_budget, ga_solution):
    # Carregar melhor solução do GA como elite
    initial_chromosome = solution_to_chromosome(ga_solution)
    
    # População começa com GA seed
    population = [initial_chromosome] + random_population(large_pop_size-1)
    
    # Phase 1: Exploração (com seed GA já bom)
    for gen in range(generations // 2):
        elite_pct = 0.05
        population = evolve(population, elite_pct)
    
    # Phase 2: Intensificação
    for gen in range(generations // 2, generations):
        elite_pct = 0.20
        population = evolve(population, elite_pct)
    
    return best_from_population(population)
```

#### ILS com Warm-Start de BRKGA:
```python
def run_ils_with_brkga_seed(problem, time_budget, brkga_solution):
    # Usar BRKGA solution como best inicial
    best = local_search_vnd(brkga_solution)  # Refinamento
    
    # Tuning dinâmico
    N = problem.dimension
    if N >= 65:
        theta = 0.15
        pt_strength = 0.30
    else:
        theta = 0.05
        pt_strength = 0.20
    
    while time.time() - start < time_budget:
        candidate = double_bridge_perturbation(best, strength=pt_strength)
        candidate = vnd_local_search(candidate)
        
        if cost(candidate) <= cost(best) * (1 + theta):
            best = candidate
    
    return best
```

#### VNS com Warm-Start de ILS:
```python
def run_vns_with_ils_seed(problem, time_budget, ils_solution):
    best = ils_solution  # Começar de onde ILS parou
    
    # Tuning: se já tá bom (ILS), explorar mais
    k_max = 5 if problem.dimension >= 65 else 3
    
    while time.time() - start < time_budget:
        # Shaking com k crescente se sem progresso
        candidate = double_bridge_k_level(best, k)
        candidate = vnd_local_search(candidate)
        
        if cost(candidate) < cost(best):
            best = candidate
            k = 1
        else:
            k = min(k + 1, k_max)
    
    return best
```

#### GRASP + Heurística de Construção:
```python
def run_grasp_with_heuristic_seeds(problem, time_budget):
    best = None
    elite_pool = []
    
    # Usar seed heurístico sempre
    alpha_list = [0.0, 0.25, 0.50]  # Greedy + Semi-greedy
    
    while time.time() - start < time_budget:
        alpha = random.choice(alpha_list)
        
        # Construir com alpha (mistura determinístico + aleatório)
        sol = grasp_construction(problem, alpha)
        
        # VND
        sol = vnd_local_search(sol)
        
        # Elite pool
        if sol.is_feasible():
            elite_pool.try_insert(sol)
        
        if best is None or cost(sol) < cost(best):
            best = sol
    
    return best
```

#### SA + Warm-Start + Penalidade Dinâmica:
```python
def run_sa_with_warmstart(problem, time_budget, previous_solution):
    current = local_search_vnd(previous_solution)  # Refinar seed
    best = current
    
    # Tuning dinâmico
    N = problem.dimension
    if N >= 65:
        T0 = 50.0
        alpha = 0.95
    else:
        T0 = 30.0
        alpha = 0.98
    
    T = T0
    while time.time() - start < time_budget:
        # Delta com penalidades adaptativas
        neighbor = random_neighbor(current)
        delta = cost(neighbor) - cost(current)
        
        # Aumentar penalidade se pior que estimado
        if cost(current) > estimated_optimum * 1.3:
            delta += extra_violation_penalty(neighbor)
        
        if delta < 0 or random() < exp(-delta / T):
            current = neighbor
            if cost(current) < cost(best):
                best = current
        
        T *= alpha
    
    return best
```

**Tempo de implementação**: 4-5 horas (1h por algoritmo)  
**Ganho esperado**: 12-30% nas não-ótimas  
**Risco**: 🟢 Baixo (warm-start é padrão em otimização)

---

### 🥈 ESTRATÉGIA 2: Early Stopping Adaptativo (⭐⭐⭐ ALTO)

**Aplicável a**: VNS, ILS, BRKGA, GA  
**Princípio**: Parar iterações quando convergência ficar fraca, adaptar exploração

```python
def early_stopping_adaptive(algorithm_func, problem, time_budget):
    best_cost = float('inf')
    no_improve_window = 0
    max_no_improve = 10  # Iterações sem melhora
    
    adapt_factor = 1.0
    
    while time.time() - start < time_budget:
        solution = algorithm_func()
        
        if cost(solution) < best_cost:
            best_cost = cost(solution)
            no_improve_window = 0
            adapt_factor = 0.9  # Aumentar exploração local
        else:
            no_improve_window += 1
            if no_improve_window > max_no_improve:
                # Mudar estratégia
                adapt_factor = 1.2  # Exploração global
                no_improve_window = 0
        
        # Aplicar fator de adaptação
        apply_adaptation(adapt_factor)
    
    return best_cost
```

**Tempo de implementação**: 2-3 horas  
**Ganho esperado**: 5-12% das não-ótimas  
**Risco**: 🟢 Baixo

---

### 🥉 ESTRATÉGIA 3: Operadores de Local Search Adaptativos (⭐⭐ MÉDIO)

**Aplicável a**: Todos  
**Princípio**: Escolher qual operador (2-opt, shift, swap) aplicar baseado em estado

```python
def adaptive_local_search(solution, problem):
    """Escolher operador intelligentemente"""
    
    # 1. Se muitas rotas = consolidar com shift
    if len(solution.routes) > problem.min_vehicles + 2:
        return apply_shift_all(solution)
    
    # 2. Se poucas rotas mas desbalanceadas = 2-opt
    elif is_unbalanced(solution):
        return apply_2opt_all(solution)
    
    # 3. Se bom capacidade mas pode melhorar custos = or-opt
    elif is_capacity_ok(solution) and has_room_cost():
        return apply_or_opt_all(solution)
    
    # 4. Default: 2-opt
    else:
        return apply_2opt_all(solution)
```

**Tempo de implementação**: 1-2 horas  
**Ganho esperado**: 2-6% das não-ótimas  
**Risco**: 🟢 Baixo

---

### 🟠 ESTRATÉGIA 4: Fases de Intensificação/Diversificação (⭐⭐ MÉDIO)

**Aplicável a**: BRKGA, GA, ILS  
**Princípio**: 1ª metade do tempo = intensificação, 2ª metade = diversificação

```python
def phased_search(algorithm, problem, time_budget):
    half_time = time_budget / 2
    
    # FASE 1: Intensificação (primeiros 50%)
    # Elite: 20-30% | Mutação: 5-10%
    result1 = algorithm(problem, half_time, 
                        elite_pct=0.25, 
                        mutation_pct=0.08)
    
    # FASE 2: Diversificação (últimos 50%)
    # Elite: 5-10% | Mutação: 20-30%
    result2 = algorithm(problem, half_time,
                        elite_pct=0.08,
                        mutation_pct=0.25,
                        seed=result1)  # Começar da melhor da Fase 1
    
    return result2
```

**Tempo de implementação**: 1-2 horas  
**Ganho esperado**: 3-8% das não-ótimas  
**Risco**: 🟢 Baixo

---

### 🟡 ESTRATÉGIA 5: Penalidades Dinâmicas (⭐ BAIXO-MÉDIO)

**Aplicável a**: SA, ILS (já parcialmente implementado)  
**Princípio**: Ajustar peso de penalidade conforme proximidade do ótimo

```python
def dynamic_penalties(solution, problem):
    """Penalidades que mudam durante execução"""
    
    # Estimar qualidade esperada
    lower_bound = estimate_lower_bound(problem)
    current_gap = (cost(solution) - lower_bound) / lower_bound
    
    # Se longe do ótimo = penalizar violações mais
    if current_gap > 0.10:
        alpha_capacity = 3.0
        beta_routes = 3.0
    elif current_gap > 0.05:
        alpha_capacity = 2.0
        beta_routes = 2.0
    else:
        alpha_capacity = 1.0
        beta_routes = 1.0
    
    penalty = (alpha_capacity * overload + 
               beta_routes * extra_vehicles)
    
    return penalty
```

**Tempo de implementação**: 1-2 horas  
**Ganho esperado**: 1-4% das não-ótimas  
**Risco**: 🟡 Médio

---

## 📊 RANKING FINAL (Com Warm-Start Permitido)

| # | Estratégia | Tempo | Ganho | Risco | Prioridade |
|---|-----------|--------|-------|-------|-----------|
| 🥇 | **Warm-Start + Tuning** | 4-5h | 12-30% | 🟢 Baixo | **HOJE** |
| 🥈 | **Early Stopping** | 2-3h | 5-12% | 🟢 Baixo | **HOJE** |
| 🥉 | **Operadores Adaptativos** | 1-2h | 2-6% | 🟢 Baixo | **AMANHÃ** |
| 4️⃣ | **Fases Balanceadas** | 1-2h | 3-8% | 🟢 Baixo | **AMANHÃ** |
| 5️⃣ | **Penalidades Dinâmicas** | 1-2h | 1-4% | 🟡 Médio | **SEMANA** |

---

## 🚀 PLANO EXECUÇÃO RECOMENDADO

### 📅 **Hoje (5-6 horas)**
```
✅ Estratégia 1: Warm-Start + Tuning Dinâmico
   ├─ GA: seed Clarke-Wright + pop_size dinâmico
   ├─ BRKGA: elite GA + elite_pct adaptativo
   ├─ ILS: seed BRKGA + theta por N
   ├─ VNS: seed ILS + k_max adaptativo
   ├─ GRASP: multi-seed + alpha dinâmico
   └─ SA: seed VNS + T0 por tamanho

✅ Estratégia 2: Early Stopping Adaptativo
   ├─ VNS: ajustar k por convergência
   ├─ ILS: ajustar theta por convergência
   └─ BRKGA: ajustar elite_pct por progresso
```

### 📅 **Amanhã (2-4 horas)**
```
✅ Estratégia 3: Operadores Adaptativos
   └─ Priorizar shift/2opt/or-opt por estado

✅ Estratégia 4: Fases Balanceadas
   └─ Intensificação (50%) → Diversificação (50%)
```

---

## 🎯 GANHO ESPERADO

**Implementar Estratégias 1 + 2** (~6h):

| Cenário | Probabilidade | Resultado |
|---------|--------------|-----------|
| 2-3 não-ótimas atingem ótimo | 60% | Gain: 12-30% |
| 1-2 não-ótimas atingem ótimo | 30% | Gain: 5-12% |
| Sem novas ótimas | 10% | Baseline |

**Resultado mais provável**: **2-3 das 10 não-ótimas ficarem ótimas** 🎯

---

## ✨ Resumo das Mudanças

| Algoritmo | Sem Estratégia | Com Warm-Start | Com Early Stopping | Total Esperado |
|-----------|----------------|----------------|-------------------|----------------|
| GA | 40% ótimos | +5% | +3% | **48%** |
| BRKGA | 54% ótimos | +8% | +4% | **66%** |
| ILS | 72% ótimos | +6% | +5% | **83%** |
| VNS | 62% ótimos | +7% | +6% | **75%** |
| GRASP | 44% ótimos | +8% | +2% | **54%** |
| SA | 52% ótimos | +10% | +3% | **65%** |

**Espera-se 10-15 das 50 instâncias atingirem ótimo** (vs. 40 atuais)
