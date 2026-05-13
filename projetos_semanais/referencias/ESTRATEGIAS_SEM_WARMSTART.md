# 🎯 Estratégias Isoladas (Sem Warm-Start)

## ✅ 4 Estratégias Viáveis - Melhorias Internas Apenas

---

## 🥇 ESTRATÉGIA 1: Early Stopping Adaptativo (⭐⭐⭐ MÁXIMA PRIORIDADE)

**Aplicável**: VNS, ILS, BRKGA, GA  
**Tempo extra**: 0 min  
**Ganho esperado**: 5-15%

**Princípio**: Monitorar convergência e adaptar exploração/intensificação **durante execução**.

### VNS - Adaptação Dinâmica de k_max

```python
def vns_adaptive_neighborhood(problem, time_budget):
    best = initial_solution(problem)
    k_max = 4
    k = 1
    no_improve_count = 0
    
    while time.time() - start < time_budget:
        # Incrementar k se sem progresso
        if no_improve_count > 5:
            k_max = min(k_max + 1, 6)
            no_improve_count = 0
            print(f"  → Aumentando k_max para {k_max} (sem progresso)")
        
        # Shaking com k atual
        candidate = double_bridge_k_neighbors(best, k)
        candidate = vnd_local_search(candidate)
        
        # Atualizar
        if cost(candidate) < cost(best):
            best = candidate
            k = 1  # Reset k para intensificação local
            no_improve_count = 0
        else:
            no_improve_count += 1
            k = min(k + 1, k_max)  # Aumentar vizinhança
    
    return best
```

**Ganho**: 5-10% das não-ótimas podem melhorar

---

### ILS - Perturbação Adaptativa

```python
def ils_adaptive_perturbation(problem, time_budget):
    best = initial_solution(problem)
    perturbation_strength = 0.20  # Começa fraco
    no_improve = 0
    
    while time.time() - start < time_budget:
        # Aumentar perturbação se muitas rejeições
        if no_improve > 8:
            perturbation_strength = min(perturbation_strength + 0.05, 0.50)
            no_improve = 0
            print(f"  → Aumentando perturbação para {perturbation_strength}")
        else:
            # Diminuir perturbação se melhorando
            perturbation_strength = max(perturbation_strength - 0.02, 0.10)
        
        # Perturbar
        candidate = double_bridge_with_strength(best, perturbation_strength)
        candidate = vnd_local_search(candidate)
        
        # Acceptance
        if cost(candidate) < cost(best):
            best = candidate
            no_improve = 0
        else:
            no_improve += 1
    
    return best
```

**Ganho**: 8-15% das não-ótimas

---

### BRKGA - Fases Adaptativas

```python
def brkga_adaptive_phases(problem, time_budget, total_generations):
    population = random_population(pop_size)
    best = best_from_population(population)
    
    # Fases baseadas em tempo, não em gerações fixas
    phase_time = time_budget / 2
    t_phase1_start = time.time()
    
    phase_1 = True  # Intensificação
    
    while time.time() - start < time_budget:
        time_in_phase = time.time() - t_phase1_start
        
        # Trocar de fase no meio do tempo
        if time_in_phase > phase_time:
            phase_1 = False
        
        if phase_1:
            # INTENSIFICAÇÃO: elite alta, mutação baixa
            elite_pct = 0.25
            mutant_pct = 0.05
            elite_partner_pct = 0.70
        else:
            # DIVERSIFICAÇÃO: elite baixa, mutação alta
            elite_pct = 0.05
            mutant_pct = 0.30
            elite_partner_pct = 0.65
        
        population = evolve(population, elite_pct, mutant_pct, elite_partner_pct)
        
        best_new = best_from_population(population)
        if cost(best_new) < cost(best):
            best = best_new
    
    return best
```

**Ganho**: 5-12% das não-ótimas

---

## 🥈 ESTRATÉGIA 2: Operadores Adaptativos de Local Search (⭐⭐⭐ ALTA)

**Aplicável**: Todos (muda qual LS rodar)  
**Tempo extra**: 0 min  
**Ganho esperado**: 3-8%

**Princípio**: Escolher qual operador (2-opt, shift, swap, or-opt) aplicar conforme **estado atual da solução**.

```python
def adaptive_local_search(solution, problem):
    """
    Escolher operador baseado em características da solução.
    Em vez de sempre fazer 2-opt → shift → swap,
    adapta sequência conforme problema.
    """
    
    # Diagnosticar estado
    n_routes = len(solution.routes)
    capacity_ok = all(r.load <= problem.capacity for r in solution.routes)
    avg_route_size = sum(len(r.customers) for r in solution.routes) / n_routes
    max_route_size = max(len(r.customers) for r in solution.routes)
    avg_capacity_usage = sum(r.load for r in solution.routes) / (n_routes * problem.capacity)
    
    # Decidir estratégia
    if n_routes > problem.min_vehicles + 2:
        # Muitas rotas = consolidar com SHIFT (mover clientes entre rotas)
        print("  → Prioridade: SHIFT (consolidar rotas)")
        order = ['shift', 'or-opt', '2opt', 'swap']
    
    elif max_route_size > avg_route_size * 1.8:
        # Rotas muito desbalanceadas = 2-OPT (melhor sequenciamento)
        print("  → Prioridade: 2-OPT (balancear rotas)")
        order = ['2opt', 'swap', 'or-opt', 'shift']
    
    elif avg_capacity_usage < 0.65:
        # Capacidade desperdiçada = OR-OPT (reagrupar pequenas sequências)
        print("  → Prioridade: OR-OPT (melhorar utilização)")
        order = ['or-opt', 'shift', '2opt', 'swap']
    
    else:
        # Default = 2-opt puro
        print("  → Prioridade: 2-OPT (default)")
        order = ['2opt', 'shift', 'swap', 'or-opt']
    
    # Aplicar operadores em ordem
    improved = True
    iteration = 0
    while improved and iteration < 3:
        improved = False
        for operator in order:
            if operator == '2opt':
                improved |= apply_2opt_iterative(solution)
            elif operator == 'shift':
                improved |= apply_shift_iterative(solution)
            elif operator == 'swap':
                improved |= apply_swap_iterative(solution)
            elif operator == 'or-opt':
                improved |= apply_or_opt_iterative(solution)
        iteration += 1
    
    return solution
```

**Onde aplicar**: Em cada `main_*.py`, substituir LS sequencial por LS adaptativo

**Ganho**: 3-8% das não-ótimas

---

## 🥉 ESTRATÉGIA 3: Tuning Dinâmico de Parâmetros (⭐⭐ MÉDIO)

**Aplicável**: Todos  
**Tempo extra**: 0 min  
**Ganho esperado**: 2-8%

**Princípio**: Ajustar parâmetros baseado em **tamanho da instância**.

```python
def get_tuned_parameters(problem):
    """
    Retorna parâmetros otimizados conforme dimensão.
    """
    N = problem.dimension
    k = problem.min_vehicles
    ratio_k_n = k / N
    
    if N < 50:
        return {
            'ga': {'pop_size': 100, 'elite_pct': 0.20, 'mutation_prob': 0.15},
            'brkga': {'pop_size': 150, 'pe': 0.10, 'pm': 0.01},
            'vns': {'k_max': 3, 'ls_intensity': 'medium'},
            'ils': {'theta': 0.05, 'perturbation_strength': 0.20},
            'sa': {'T0': 30.0, 'alpha': 0.98, 'cooling': 'logarithmic'},
        }
    
    elif N < 65:
        return {
            'ga': {'pop_size': 150, 'elite_pct': 0.15, 'mutation_prob': 0.12},
            'brkga': {'pop_size': 200, 'pe': 0.08, 'pm': 0.015},
            'vns': {'k_max': 4, 'ls_intensity': 'medium'},
            'ils': {'theta': 0.08, 'perturbation_strength': 0.25},
            'sa': {'T0': 40.0, 'alpha': 0.96, 'cooling': 'geometric'},
        }
    
    else:  # N >= 65 (instâncias duras)
        return {
            'ga': {'pop_size': 200, 'elite_pct': 0.10, 'mutation_prob': 0.08},
            'brkga': {'pop_size': 300, 'pe': 0.05, 'pm': 0.02},
            'vns': {'k_max': 6, 'ls_intensity': 'high'},
            'ils': {'theta': 0.15, 'perturbation_strength': 0.35},
            'sa': {'T0': 50.0, 'alpha': 0.95, 'cooling': 'geometric'},
        }
```

**Onde aplicar**: Chamar no início de cada `main_*.py`:
```python
params = get_tuned_parameters(problem)
# Usar params['algoritmo'] para inicializar
```

**Ganho**: 2-8% das não-ótimas

---

## 🟠 ESTRATÉGIA 4: Penalidades Dinâmicas (⭐⭐ MÉDIO)

**Aplicável**: SA, ILS  
**Tempo extra**: 0 min  
**Ganho esperado**: 1-5%

**Princípio**: Ajustar pesos de violação conforme **distância do ótimo estimado**.

```python
def sa_with_dynamic_penalties(problem, time_budget):
    """SA com penalidades que mudam conforme qualidade da solução"""
    
    current = initial_solution(problem)
    best = current
    
    # Estimar lower bound (heurística)
    lower_bound = estimate_lower_bound(problem)
    
    T = initial_temperature(problem)
    alpha = 0.96
    
    while time.time() - start < time_budget:
        neighbor = random_neighbor(current)
        delta_cost = cost(neighbor) - cost(current)
        
        # Calcular penalidades dinâmicas
        gap_to_optimum = (cost(current) - lower_bound) / lower_bound
        
        if gap_to_optimum > 0.15:
            # Longe do ótimo = penalizar violações MAIS
            penalty_capacity = 2.0
            penalty_routes = 2.0
        elif gap_to_optimum > 0.05:
            # Média distância
            penalty_capacity = 1.5
            penalty_routes = 1.5
        else:
            # Perto do ótimo = penalizar MENOS
            penalty_capacity = 1.0
            penalty_routes = 1.0
        
        # Delta com penalidades
        overload_neighbor = calculate_overload(neighbor)
        extra_routes_neighbor = max(0, len(neighbor.routes) - problem.min_vehicles)
        
        delta_penalized = (delta_cost + 
                          penalty_capacity * (overload_neighbor - current.overload) +
                          penalty_routes * (extra_routes_neighbor - current.extra_routes))
        
        # Acceptance
        if delta_penalized < 0 or random() < exp(-delta_penalized / T):
            current = neighbor
            if cost(neighbor) < cost(best):
                best = neighbor
        
        T *= alpha
    
    return best
```

**Ganho**: 1-5% das não-ótimas

---

## 📊 RANKING FINAL (Sem Warm-Start)

| # | Estratégia | Tempo | Ganho | Risco | Implementação |
|---|-----------|--------|-------|-------|---------|
| 🥇 | **Early Stopping** | 0 min | 5-15% | 🟢 Baixo | 2h |
| 🥈 | **Operadores Adaptativos** | 0 min | 3-8% | 🟢 Baixo | 2-3h |
| 🥉 | **Tuning Dinâmico** | 0 min | 2-8% | 🟢 Baixo | 1-2h |
| 4️⃣ | **Penalidades Dinâmicas** | 0 min | 1-5% | 🟡 Médio | 1-2h |

---

## 🚀 PLANO IMPLEMENTAÇÃO (Hoje)

### 📅 Prioritário (2-3h)

**Estratégia 1: Early Stopping Adaptativo**
- [ ] VNS: `k_max` adapta conforme convergência
- [ ] ILS: `perturbation_strength` adapta
- [ ] BRKGA: Fases (intensificação → diversificação)

**Ganho esperado**: 5-15% 🎯

---

### 📅 Complementar (2-3h)

**Estratégia 2: Operadores Adaptativos**
- [ ] Detectar estado da solução (rotas, capacidade)
- [ ] Escolher LS baseado em estado
- [ ] Aplicar sequência adaptativa

**Ganho esperado**: +3-8% 🎯

---

### 📅 Opcional (1-2h)

**Estratégia 3: Tuning Dinâmico**
- [ ] Mapear parâmetros por tamanho (N < 50, 50-65, >= 65)
- [ ] Chamar antes de cada algoritmo

**Ganho esperado**: +2-8% 🎯

---

## 🎯 Ganho Esperado Total

**Implementar Estratégias 1 + 2** (~5h):

- Early Stopping: **2-4 das 10 não-ótimas podem melhorar** (5-15%)
- Operadores Adaptativos: **1-2 extras podem melhorar** (3-8%)
- **Total esperado**: **3-5 das 10 não-ótimas atingem ótimo** 🎯

---

## 📝 Checklist de Implementação

- [ ] Implementar `vns_adaptive_neighborhood()` em main_vns.py
- [ ] Implementar `ils_adaptive_perturbation()` em main_ils.py
- [ ] Implementar `brkga_adaptive_phases()` em main_brkga.py
- [ ] Implementar `adaptive_local_search()` em local_search.py
- [ ] Chamar em todos os main_*.py onde faz LS
- [ ] Implementar `get_tuned_parameters()` em utils.py
- [ ] Usar tuned params em cada main_*.py
- [ ] Testar: rodar um par de instâncias com/sem estratégias

---

## ✨ Resumo

Todas essas 4 estratégias **não consomem tempo extra**, apenas **redistribuem** o tempo N de forma mais inteligente. São mudanças **internas** a cada algoritmo, sem hibridização.

Qual quer começar a implementar?
