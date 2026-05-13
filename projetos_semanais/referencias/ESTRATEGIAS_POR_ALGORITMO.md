# 🎯 Estratégias Isoladas por Metaheurística (Sem Hibridização)

## ❌ Estratégias Rejeitadas
- ❌ Oracle com Warm-Start (mistura algoritmos)
- ❌ Ensemble Refinement (mistura algoritmos)
- ❌ Adaptive Phases (mistura construção + metaheurística)

## ✅ Estratégias Válidas (Dentro de Cada Algoritmo)

---

## 🏆 RANKING: Estratégias por Viabilidade e Impacto

### 🥇 ESTRATÉGIA 1: Tuning Dinâmico de Parâmetros (⭐⭐⭐ MÁXIMO IMPACTO)

**Aplicável a**: Todos os 7 algoritmos  
**Princípio**: Ajustar parâmetros baseado nas **características da instância**, não cruzar algoritmos

**Implementação por algoritmo**:

#### GA/BRKGA:
```python
def tune_ga_params(instance):
    N = instance.dimension
    k = instance.min_vehicles
    ratio = k / N
    
    if N < 50:
        return {'pop_size': 100, 'elite_pct': 0.20, 'mut_prob': 0.15}
    elif N < 65:
        return {'pop_size': 150, 'elite_pct': 0.15, 'mut_prob': 0.10}
    else:
        return {'pop_size': 200, 'elite_pct': 0.10, 'mut_prob': 0.08}
```

#### VNS:
```python
def tune_vns_params(instance):
    N = instance.dimension
    if N >= 65:  # Duras
        return {'k_max': 6, 'ls_intensity': 'high'}
    else:
        return {'k_max': 4, 'ls_intensity': 'medium'}
```

#### ILS:
```python
def tune_ils_params(instance):
    N = instance.dimension
    if N >= 65:  # Duras = accept mais
        return {'theta': 0.15, 'pt_strength': 0.30}
    else:
        return {'theta': 0.05, 'pt_strength': 0.20}
```

#### SA:
```python
def tune_sa_params(instance):
    N = instance.dimension
    k = instance.min_vehicles
    if N >= 65:
        return {'T0': 50.0, 'alpha': 0.95, 'cooling': 'geometric'}
    else:
        return {'T0': 30.0, 'alpha': 0.98, 'cooling': 'logarithmic'}
```

**Tempo de implementação**: 2-3 horas (1 hora por algoritmo)  
**Ganho esperado**: 10-25% nas não-ótimas  
**Risco**: Baixo (parâmetros são ajustes local, sem mudança arquitetura)

---

### 🥈 ESTRATÉGIA 2: Early Stopping Adaptativo com Diversificação (⭐⭐⭐ MÉDIO-ALTO)

**Aplicável a**: VNS, ILS, BRKGA, GA  
**Princípio**: Monitorar convergência e adaptar exploração vs. exploração **dentro** do algoritmo

#### VNS Adaptativo:
```python
def vns_with_adaptive_stopping(instance):
    best_cost = float('inf')
    no_improve_iterations = 0
    k_max = 4
    
    while time.time() - start < budget:
        # Phase 1: Exploração (primeiros 30% do tempo)
        if time_elapsed < budget * 0.3:
            k = min(k + 1, k_max)  # Aumentar vizinhança
        
        # Phase 2: Intensificação (últimos 70%)
        else:
            k = 1  # Voltar exploração local
        
        # Shaking com k atual
        candidate = double_bridge_k_level(best, k)
        
        # VND
        candidate = vnd_local_search(candidate)
        
        # Update
        if candidate.cost < best_cost:
            best_cost = candidate.cost
            no_improve_iterations = 0
        else:
            no_improve_iterations += 1
            if no_improve_iterations > 10:
                # Reinjetar diversidade
                k_max = min(k_max + 1, 6)
                no_improve_iterations = 0
    
    return best
```

#### ILS Adaptativo:
```python
def ils_with_adaptive_perturbation(instance):
    best = initial_solution
    pt_strength = 0.20  # Começa fraco
    no_improve = 0
    
    while time.time() - start < budget:
        # Aumentar perturbação se sem progresso
        if no_improve > 8:
            pt_strength = min(pt_strength + 0.05, 0.50)
            no_improve = 0
        else:
            pt_strength = max(pt_strength - 0.02, 0.10)  # Reduzir se melhorando
        
        # Perturbar com força dinâmica
        candidate = double_bridge_with_strength(best, pt_strength)
        
        # LS
        candidate = vnd_local_search(candidate)
        
        # Atualizar com Threshold Accepting dinâmico
        theta = theta_base * (1.0 + no_improve / 20)
        if cost(candidate) <= cost(best) * (1 + theta):
            best = candidate
            no_improve = 0
        else:
            no_improve += 1
    
    return best
```

**Tempo de implementação**: 2-3 horas  
**Ganho esperado**: 5-15% das não-ótimas  
**Risco**: Baixo (mudanças internas, sem quebra de interface)

---

### 🥉 ESTRATÉGIA 3: Operadores Locais Adaptativos (⭐⭐ MÉDIO)

**Aplicável a**: Todos (local search é comum)  
**Princípio**: Escolher qual operador (2-opt, shift, swap) executar baseado em **estado da solução**

#### Implementação genérica:
```python
def adaptive_local_search(solution):
    """Escolher operador baseado na situação"""
    
    # 1. Se há muitas rotas demais = priorizar shift (consolidar)
    if len(solution.routes) > problem.min_vehicles + 2:
        op_priority = ['shift', 'swap', '2opt', 'or-opt']
    
    # 2. Se rotas muito grandes = priorizar 2-opt (balancear)
    elif max(route_size) > avg_route_size * 1.5:
        op_priority = ['2opt', 'swap', 'shift']
    
    # 3. Se muita capacidade desperdiçada = priorizar or-opt
    elif avg_utilization < 0.75:
        op_priority = ['or-opt', 'shift', 'swap']
    
    # 4. Default = 2-opt
    else:
        op_priority = ['2opt', 'shift', 'swap']
    
    # Aplicar operadores em ordem de prioridade
    improved = True
    for operator in op_priority:
        improved |= apply_operator(solution, operator)
    
    return improved
```

**Tempo de implementação**: 1-2 horas  
**Ganho esperado**: 2-5% das não-ótimas  
**Risco**: Baixo (operadores existem, só mudar ordem)

---

### 🟠 ESTRATÉGIA 4: Intensificação/Diversificação Balanceada (⭐⭐ MÉDIO)

**Aplicável a**: BRKGA, GA, GRASP  
**Princípio**: Alternar entre exploração local intensa vs. exploração global

#### BRKGA com fases:
```python
def brkga_with_adaptive_phases(instance):
    phase_duration = generation // 2  # 50% gerações em cada fase
    
    # FASE 1: Intensificação (elite > 20%, mutação baixa)
    for gen in range(phase_duration):
        elite_pct = 0.25
        mutant_pct = 0.10
        elite_partner_pct = 0.65
        
        population = evolve(population, elite_pct, mutant_pct, elite_partner_pct)
    
    # FASE 2: Diversificação (elite < 10%, mutação alta)
    for gen in range(phase_duration, total_generations):
        elite_pct = 0.05
        mutant_pct = 0.25
        elite_partner_pct = 0.70
        
        population = evolve(population, elite_pct, mutant_pct, elite_partner_pct)
    
    return best_from_population(population)
```

**Tempo de implementação**: 1-2 horas  
**Ganho esperado**: 3-8% das não-ótimas  
**Risco**: Baixo (configuração de fases apenas)

---

### 🟡 ESTRATÉGIA 5: Penalidades Dinâmicas Inteligentes (⭐ BAIXO-MÉDIO)

**Aplicável a**: SA (já implementado), ILS, VNS  
**Princípio**: Ajustar pesos de penalidade baseado em **quão perto está do ótimo estimado**

#### SA com penalidades adaptativas:
```python
def sa_with_adaptive_penalties(instance):
    alpha = 1.0  # Peso capacidade
    beta = 1.0   # Peso extra-rotas
    
    # Estimar qualidade esperada (histórico + heurística)
    expected_cost = estimate_lower_bound(instance)
    
    while not converged:
        current_delta = evaluate_move()
        
        # Se acima do ótimo esperado, penalizar mais violações
        if current_cost > expected_cost * 1.2:
            alpha = 2.0  # Aumentar penalidade
            beta = 2.0
        else:
            alpha = 0.5  # Relaxar penalidade
            beta = 0.5
        
        penalized_delta = current_delta + alpha * overload + beta * extra_vehicles
        
        if accept(penalized_delta):
            current = neighbor
```

**Tempo de implementação**: 1-2 horas  
**Ganho esperado**: 2-5% das não-ótimas  
**Risco**: Médio (requer ajuste cuidadoso)

---

## 📊 RANKING FINAL POR IMPACTO

| # | Estratégia | Aplicável | Tempo | Ganho | Risco | Prioridade |
|---|-----------|-----------|--------|-------|-------|-----------|
| 🥇 | **Tuning Dinâmico** | 7/7 | 3h | 10-25% | 🟢 Baixo | HOJE |
| 🥈 | **Early Stopping Adaptativo** | 4/7 | 2-3h | 5-15% | 🟢 Baixo | HOJE |
| 🥉 | **Operadores Adaptativos** | 7/7 | 1-2h | 2-5% | 🟢 Baixo | AMANHÃ |
| 4️⃣ | **Fases Balanceadas** | 3/7 | 1-2h | 3-8% | 🟢 Baixo | AMANHÃ |
| 5️⃣ | **Penalidades Dinâmicas** | 3/7 | 1-2h | 2-5% | 🟡 Médio | SEMANA |

---

## 🚀 PLANO DE IMPLEMENTAÇÃO (SEM HIBRIDIZAÇÃO)

### ✅ Dia 1 (Hoje) - 4-5 horas
```
1. Tuning Dinâmico
   ├─ GA: params baseado em N, k/N ratio
   ├─ BRKGA: elite_pct, mutant_pct por tamanho
   ├─ VNS: k_max adaptativo
   ├─ ILS: theta, pt_strength por dificuldade
   └─ SA: T0, cooling por perfil

2. Early Stopping Adaptativo
   ├─ VNS: k que cresce/diminui per convergência
   ├─ ILS: pt_strength que adapta
   └─ BRKGA: elite_pct que muda entre fases
```

### ✅ Dia 2 - 2-3 horas
```
3. Operadores Adaptativos
   └─ Priorizar operators baseado em estado solução

4. Fases Balanceadas
   └─ BRKGA/GA com intensificação → diversificação
```

### ✅ Dia 3+ (se houver tempo)
```
5. Penalidades Dinâmicas
   └─ Ajustar pesos durante execução
```

---

## 🎯 GANHO ESPERADO TOTAL

Se implementar **Estratégias 1 + 2** (~5h):
- **10-25% das não-ótimas podem melhorar**
- **Equivalente a: 2-3 novas instâncias atingindo ótimo**
- **Das 10 não-ótimas: esperado 2-3 ficarem ótimas**

---

## ⚠️ Validação Importante

**Cada estratégia será testada isoladamente**:
```bash
# Testar GA com tuning vs. sem tuning
python main_ga.py A-n64-k9  # Com estratégia
# Comparar: nova solução vs. solução anterior

# Mesmo para VNS, ILS, etc.
```

**Sem cruzar resultados entre algoritmos.**
