# Análise e Melhorias do `sa.py` — Simulated Annealing para CVRP

**Data:** 04/05/2026  
**Contexto:** Competição DIMACS — Capacitated VRP  
**Arquivo analisado:** `projetos_semanais/src/sa.py`

---

## Contexto de Competição (DIMACS)

A competição DIMACS avalia via **Primal Integral** (Berthold 2013): a pontuação é a área acima da curva de qualidade ao longo do tempo. Isso significa que **encontrar uma boa solução cedo vale mais** do que encontrar o ótimo no segundo final. O controlador mata o processo no limite de tempo — tipicamente **N segundos** para uma instância de N clientes (A-n80 → 80s, B-n78 → 78s). O SA atual usa ~100s para A-n80, já excede esse limite.

- Referência completa: http://dimacs.rutgers.edu/programs/challenge/vrp/cvrp/
- Regras: http://dimacs.rutgers.edu/files/6916/3848/0327/CVRP_Competition_Rules.pdf

---

## 1. Gargalos de Performance

### 1.1 — `suf_dem1/suf_dem2` em `_delta_2opt_star` é O(n), não O(1)

```python
# Linha ~397 — executa dentro do loop quente de markov_length iterações
suf_dem1 = sum(problem.demands[v] for v in route1[cut_i + 1:])
suf_dem2 = sum(problem.demands[v] for v in route2[cut_j + 1:])
```

Para n=80 com rotas de ~8 clientes, cada chamada a `_delta_2opt_star` percorre em média 4 elementos. Com 35.777 iterações por nível e ~10% do peso sendo 2-OPT\*, são ~3.578 `sum()` de lista por nível de temperatura. Multiplicado por centenas de níveis, é o **maior custo oculto** do motor.

**Solução:** Manter `prefix_demand[r][i] = sum(demands[route[0..i]])` por rota. Com isso, `suf_dem = route_demands[r] - prefix_demand[r][cut]` em O(1). O array de prefixos precisa ser atualizado apenas quando um move altera a rota — O(n) só nos moves aceitos, não em cada avaliação.

**Prós:** Elimina o único gargalo não-O(1) do loop interno. Estimativa de ganho: 15–25% de throughput no 2-OPT\*.  
**Contras:** Adiciona uma estrutura de dados auxiliar para manter sincronizada. Aumenta complexidade de `_apply_2opt_star`, `_apply_shift`, `_apply_or_opt`.

---

### 1.2 — `eligible` list recriada a cada chamada de `_delta_2opt` e `_delta_or_opt`

```python
# _delta_2opt — O(R) lista nova a cada iteração
eligible: List[int] = [idx for idx, r in enumerate(routes) if len(r) >= 2]

# _delta_or_opt — mesmo padrão
eligible: List[int] = [idx for idx, r in enumerate(routes) if len(r) >= 2]
```

Com `markov_length = 35.777` para n=80, isso cria e descarta **35.777 listas Python por nível de temperatura**, mesmo que as rotas não mudem.

**Solução:** Manter `eligible` como variável externa ao loop, atualizando somente quando um move cria/elimina rota ou reduz uma rota a 1 cliente.

**Prós:** Eliminação de 35k+ alocações de lista por nível. Speedup estimado: 5–10%.  
**Contras:** Lógica de manutenção distribuída nos 5 `_apply_*`. Risco de bug se `eligible` ficar dessincronizado.

---

### 1.3 — `_apply_2opt` cria 3 fatias de lista por aplicação

```python
routes[r_idx] = route[:i] + route[i:j + 1][::-1] + route[j + 1:]
```

Cada 2-opt aceito aloca 3 listas temporárias e uma concatenação.

**Solução:** Reversão in-place com dois ponteiros:
```python
def _apply_2opt(routes, r_idx, i, j):
    route = routes[r_idx]
    a, b = i, j
    while a < b:
        route[a], route[b] = route[b], route[a]
        a += 1; b -= 1
```

**Prós:** Zero alocação de memória. Speedup pequeno mas constante.  
**Contras:** Nenhum — é estritamente melhor.

---

## 2. Código Duplicado / Repetido

### 2.1 — Seleção de duas rotas distintas: 4 cópias idênticas ✅ *Implementado*

O padrão abaixo aparece 4 vezes (`_delta_shift`, `_delta_swap`, `_delta_2opt_star`, `_delta_or_opt`):

```python
r1_idx = random.randrange(n_routes)
r2_idx = random.randrange(n_routes - 1)
if r2_idx >= r1_idx:
    r2_idx += 1
```

**Solução:** Extrair `_pick_two_routes(n_routes) -> (int, int)`.

**Prós:** DRY, mais fácil de trocar a estratégia de seleção.  
**Contras:** Microssegundo extra de chamada de função. Irrelevante na prática.

---

### 2.2 — `_compute_extra_vehicles` chamado duas vezes em `_delta_shift` e `_delta_or_opt` ✅ *Implementado*

```python
delta_extra = (
    _compute_extra_vehicles(new_n_routes, k)
    - _compute_extra_vehicles(n_routes, k)
)
```

A diferença é sempre 0 ou −1 (nunca aumenta rotas). Pode ser substituído por:

```python
delta_extra = -1 if (new_n_routes < n_routes and n_routes > k) else 0
```

**Prós:** Elimina 2 chamadas de função + 2 `max()` por avaliação de Shift/Or-Opt.  
**Contras:** Perde generalidade — mas nesse contexto é seguro.

---

### 2.3 — Constantes `_MOVE_*` definidas **depois** da função que as usa ✅ *Implementado*

```python
# Definidas na linha ~820 — APÓS run_simulated_annealing
_MOVE_SHIFT     = 0
_MOVE_SWAP      = 1
...
```

Em Python funciona por acidente, mas é contraintuitivo.

**Solução:** Mover as constantes para o início do arquivo (após os type aliases).

**Prós:** Clareza imediata — quem lê o arquivo de cima vê o espaço de movimentos antes da lógica.  
**Contras:** Nenhum.

---

## 3. Melhorias de Qualidade de Solução

### 3.1 — [ALTO IMPACTO] Candidate Lists nas buscas inter-rota

A vizinhança atual de `_delta_shift` e `_delta_swap` é **completamente aleatória**: qualquer rota de destino pode ser escolhida com igual probabilidade. `local_search.py` já implementou `_build_neighbor_lists(problem, k=7)` cacheado no objeto `problem`.

```python
neighbors = problem._neighbor_lists[c]
candidate_routes = {node_route[nb] for nb in neighbors if nb in node_route and node_route[nb] != r1_idx}
if not candidate_routes:
    return None
r2_idx = random.choice(list(candidate_routes))
```

**Prós:** Foca 100% dos Shifts em movimentos geometricamente plausíveis. Estimativa: dobra a densidade de melhorias por iteração.  
**Contras:** Requer `node_route` dict mantido incrementalmente (O(1) após cada move aceito).

---

### 3.2 — [ALTO IMPACTO] Terminação por tempo (orçamento N segundos) ✅ *Implementado*

Atualmente o SA termina quando `T < T_final`. Para n=80 com `markov_factor=50`, isso leva ~100s — fora do orçamento DIMACS.

**Solução:**
```python
import time
t_start = time.time()
time_limit: float = float(problem.dimension)  # N segundos para N clientes

while T > T_final:
    if time.time() - t_start >= time_limit:
        break
    ...
```

`time_limit=None` desabilita o controle (comportamento legado).

**Prós:** Alinhamento direto com a métrica DIMACS (primal integral). Torna `markov_factor` e `cooling_rate` menos críticos.  
**Contras:** Resultados não são mais determinísticos por número de iterações (variam com carga da máquina).

---

### 3.3 — [MÉDIO IMPACTO] ILS com Double-Bridge como perturbação

```
Estratégia: ILS-SA
  1. Rode SA até convergência parcial (T cai a 1% de T_initial)
  2. Aplique Double-Bridge na melhor solução viável
  3. Reinicie SA com T = 20% de T_initial
  4. Repita enquanto houver orçamento de tempo
```

**Prós:** Sai de ótimos locais profundos que o SA não consegue escapar por Metropolis.  
**Contras:** Aumenta complexidade do `main_proj4.py`. Double-Bridge é O(n) de implementar.

---

### 3.4 — [MÉDIO IMPACTO] Or-Opt de segmento 3

O Or-Opt atual move segmentos de exatamente 2 clientes. Segmentos de 3 capturam estruturas de cluster adicionais.

```
delta_remove = dist[prev][next] - dist[prev][c1] - dist[c3][next]
delta_insert = dist[before][c1] + dist[c3][after] - dist[before][after]
```

**Prós:** Mais diversidade de vizinhança com O(1) por avaliação.  
**Contras:** Peso precisa ser calibrado para não degradar outros operadores.

---

### 3.5 — [BAIXO IMPACTO] 3-Opt intra-rota

Para Set B, algumas instâncias têm rotas longas onde 2-Opt já converge mas ainda há cruzamentos triplos.

**Prós:** Encontra melhorias que 2-Opt nunca encontra.  
**Contras:** Delta de 3-Opt não é O(1) — mais adequado para polimento final pós-SA.

---

### 3.6 — Penalidade adaptativa (α e β dinâmicos) ✅ *Implementado*

Atualmente `α=100`, `β=1000` são fixos. No início do SA (T alta), α deveria ser baixo para permitir exploração infeasível. No final (T baixa), α alto para forçar factibilidade.

```python
# alpha varia de alpha_min (exploração) a alpha_max (intensificação)
t_frac = T / T_initial          # vai de 1.0 → 0.0 ao longo do resfriamento
alpha_t = alpha_max * (1 - t_frac) + alpha_min * t_frac
```

Parâmetros expostos: `alpha_min=10.0`, `alpha_max=200.0`, `beta=1000.0` (fixo).

**Prós:** A fase final do SA foca mais em encontrar soluções feasíveis boas.  
**Contras:** Dois novos parâmetros para calibrar. Risco de exploração insuficiente se α subir rápido demais.

---

## 4. Pontos Positivos do Código Atual

| Ponto | Motivo |
|---|---|
| Deltas em O(1) (exceto 2-OPT\*) | Correto e eficiente para o loop principal |
| Estado incremental sem deriva verificada | Auditado em 5000 iterações, zero erros |
| Early stop atômico | Retorna imediatamente ao ótimo |
| Or-Opt-2 com fórmula compacta | Cancelamento algébrico do arco interno correto e verificado |
| `markov_length = 50 × n^1.5` | Escala bem com tamanho — n=80 recebe 11× mais iterações |
| Fallback infeasível | Nunca retorna `None` — robusto em qualquer contexto |

---

## 5. Resumo Priorizado

| Prioridade | Melhoria | Impacto no GAP | Custo de Impl. | Status |
|---|---|---|---|---|
| 🔴 1 | Terminação por tempo (N segundos) | Direto no DIMACS | Baixo | ✅ |
| 🔴 2 | Candidate Lists em Shift/Swap | Alto (Set A e B) | Médio | Pendente |
| 🟡 3 | Perturbação ILS + Double-Bridge | Alto (instâncias ≥60) | Médio | Pendente |
| 🟡 4 | Prefixo de demanda para 2-OPT\* | Performance pura | Médio | Pendente |
| 🟢 5 | Reversão in-place no 2-Opt | Performance pura | Baixo | Pendente |
| 🟢 6 | `eligible` list cacheada | Performance pura | Baixo | Pendente |
| 🟢 7 | Or-Opt de segmento 3 | GAP marginal | Baixo | Pendente |
| ⚪ 8 | Mover constantes `_MOVE_*` | Qualidade de código | Trivial | ✅ |
| ⚪ 9 | Extrair `_pick_two_routes` | Qualidade de código | Trivial | ✅ |
| ⚪ 10 | Inline `delta_extra` | Performance micro | Trivial | ✅ |
| ⚪ 11 | Penalidade adaptativa α/β | Qualidade solução | Baixo | ✅ |
