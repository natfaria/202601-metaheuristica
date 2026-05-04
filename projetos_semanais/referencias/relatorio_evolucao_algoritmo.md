# Relatório Técnico — Análise e Roteiro de Evolução do Algoritmo Memético CVRP

**Data:** 04 de maio de 2026  
**Base:** Sets A e B (Augerat), com visão prospectiva para Sets E, CMT, Golden e X  
**Arquivos analisados:** `local_search.py`, `ga.py`, `construction.py`, `solution.py`

---

## 1. Estado Atual — Diagnóstico de Complexidade

### 1.1 Arquitetura Resumida

```
clarke_wright() → chrom_inicial
    ↓
run_genetic_algorithm()
    ├─ decode_chromosome()       ← Split DP O(N²)
    ├─ _evaluate_light()         ← Split + 2-opt
    ├─ _evaluate_deep()          ← Split + Shift + 2-opt  (20% dos filhos)
    └─ polimento_final()         ← 2opt + Shift + Swap + 2opt* + 2opt
```

### 1.2 Tabela de Complexidade por Operador

| Módulo / Função | Complexidade por chamada | Observação |
|---|---|---|
| `decode_chromosome` (Split DP) | **O(N²)** | Loop duplo `i` × `j` |
| `run_2opt` | **O(N²)** por passagem, O(N² × iter) total | intra-rota, First Improvement |
| `run_shift` | **O(N × k)** por passagem | vizinhos cacheados, k=7 |
| `run_swap` | **O(N²)** por passagem | Best Improvement, sem candidate lists |
| `run_2opt_star` | **O(N²)** por passagem | Best Improvement, pares de sufixos |
| `_build_neighbor_lists` | **O(N² log N)** — uma vez, cacheado | `sorted()` por nó |
| `clarke_wright` | **O(N² log N)** | `calculate_savings` + sort |
| `compute_fitness` | **O(N)** | `get_total_cost` via `get_route_cost` |

**Custo por geração** (pop_size P, 20% deep):

$$C_{geração} \approx P \times O(N^2)_{\text{Split}} + 0.2P \times O(N \cdot k)_{\text{shift}} + 0.2P \times O(N^2)_{\text{2-opt}} = O(P \cdot N^2)$$

Para N=63, P=189, isso é ~2,2 milhões de operações por geração — manejável. Para N=300 (CMT), seria ~17 milhões apenas no Split, multiplicado pelo tamanho da população.

---

## 2. Projeção de Escalabilidade

### 2.1 Tempo estimado por set com a fórmula atual `T = max(10, N²/80)`

| Set | N típico | T budget | Gerações estimadas |
|---|---|---|---|
| A/B (Augerat) | 30–77 | 11–74 s | 50–200 ✅ |
| E (Christofides) | 51–101 | 33–127 s | 20–80 ⚠️ |
| CMT | 100–199 | 125–495 s | 5–15 ❌ (Split domina) |
| Golden | 200–480 | 500–2880 s | inviável sem refatoração |
| X (Uchoa) | 100–1000 | 125–12500 s | inviável |

O gargalo não é o tempo de relógio — é que para N≥150, **o Split O(N²) consumiria >80% do budget** apenas decodificando cromossomos, sem restar tempo útil para busca local.

---

## 3. Bottlenecks Identificados e Melhorias Recomendadas

---

### 3.1 Split DP — de O(N²) para O(N × k)  ← **Maior ganho possível**

**Problema atual:** O loop interno `for j in range(i, n)` testa todos os clientes até ultrapassar capacidade. Para N=300, isso é até 90.000 avaliações por cromossomo, multiplicado pelo tamanho da população.

**Solução: Split com Listas de Candidatos Granulares** (Prins 2004, versão otimizada)

A ideia é que, no Giant Tour, o depósito de uma nova rota só faz sentido econômico entre clientes que são vizinhos geográficos. O Split pode ser **podado**: em vez de `for j in range(i, n)`, avançar `j` enquanto o próximo cliente `chrom[j+1]` é vizinho próximo de `chrom[j]`. Quando `chrom[j+1]` não está nos k vizinhos mais próximos de `chrom[j]`, há grande chance que a DP já não melhorará além desse ponto.

**Implementação proposta:**

```python
# Pré-computar: para cada cliente c, conjunto dos k=10 vizinhos mais próximos
# (já existe como _build_neighbor_lists, mas com k=7 e apenas para shift)
# Ampliar para k=10 e usar no Split:

def decode_chromosome_fast(chrom, problem):
    neighbor_sets = _build_neighbor_sets(problem, k=10)  # dict: node → set de vizinhos
    n = len(chrom)
    V = [math.inf] * (n + 1)
    V[0] = 0
    P = [-1] * (n + 1)
    toll = _route_toll(problem)

    for i in range(n):
        demand = 0
        cost = 0
        for j in range(i, n):
            c = chrom[j]
            demand += problem.demands[c]
            if demand > problem.capacity:
                break
            # custo incremental — igual ao atual
            if j == i:
                cost = dist[0][c] + dist[c][0] + toll
            else:
                prev_c = chrom[j-1]
                cost = cost - dist[prev_c][0] + dist[prev_c][c] + dist[c][0]
            if V[i] + cost < V[j+1]:
                V[j+1] = V[i] + cost
                P[j+1] = i
            # PODA: usar threshold de distância relativa
            # Cortar quando dist[chrom[j]][chrom[j+1]] > λ × avg_dist_depot
            # com λ ≈ 3.0 (calibrar empiricamente)
```

**Ganho esperado:** Para N=300, reduz de O(N²) = 90.000 operações para O(N×k) = 3.000 operações por cromossomo — **redução de 30×**.

> **Nota de cautela:** A poda do Split precisa ser validada empiricamente. Uma poda muito agressiva pode tornar o Split sub-ótimo (não encontra a partição ótima do Giant Tour). A literatura recomenda usar o critério de distância relativa: cortar quando `dist[chrom[j]][chrom[j+1]] > λ × avg_dist_depot`, com λ ≈ 3.0.

---

### 3.2 `run_swap` — adicionar Candidate Lists

**Problema atual:** `run_swap` é Best Improvement com O(N²) pares, sem candidate lists. É o único operador que ainda faz varredura completa sem restrição.

**Solução:** Reutilizar `_build_neighbor_lists(problem, k=10)`. Para cada cliente `c1` na rota 1, testar swap apenas com clientes que estão nos k vizinhos mais próximos de `c1`. A estrutura `node_route` (dict node→route_idx) já existe em `run_shift` e poderia ser compartilhada.

```python
# Em run_swap, substituir o duplo loop por:
for r1_idx, route1 in enumerate(solution.routes):
    for i, c1 in enumerate(route1):
        for nb in neighbor_lists[c1]:
            r2_idx = node_route.get(nb)
            if r2_idx is None or r2_idx == r1_idx:
                continue
            j = solution.routes[r2_idx].index(nb)  # ← ainda O(N), ver §3.5
            # ... avaliar delta e aplicar
```

**Ganho esperado:** O(N × k) em vez de O(N²). Para k=10, N=300: de 90.000 para 3.000 pares avaliados.

---

### 3.3 `run_2opt_star` — poda por distância de corte

**Problema atual:** `run_2opt_star` testa todos os pares `(cut_i, cut_j)` de todas as combinações de rotas — O(N² × k_rotas²). Para N=200 com k=20 rotas, são 20.000 pares por par de rotas × 190 pares de rotas = potencialmente 3,8 milhões de avaliações por passagem.

**Solução:** Antes de entrar no loop `cut_j`, verificar se a última aresta da rota 1 (aresta `a → b`) é "economicamente interessante" para qualquer aresta da rota 2. Critério: `dist[a][d] < dist[a][b] + threshold`. Isso equivale a usar a lista de vizinhos de `a` para filtrar pontos de corte promissores na rota 2.

```python
# Poda por vizinhança no 2-opt*:
for cut_i in range(n1):
    a = route1[cut_i]
    # Apenas testar cortes na rota 2 onde route2[cut_j+1] é vizinho de a
    for nb in neighbor_lists[a]:
        r2_idx = node_route.get(nb)
        if r2_idx is None or r2_idx == r1_idx:
            continue
        cut_j = # posição de nb na rota 2 - 1 (usar position_map, §3.5)
        # avaliar delta
```

---

### 3.4 `_build_neighbor_lists` — de `sorted()` para `numpy.argpartition`

**Problema atual:** Cada nó usa `sorted([j for j in range(1,n) if j!=i], key=lambda j: dist[i][j])` — O(N log N) por nó, O(N² log N) total. Para N=300, isso é ~270.000 comparações de sort só para construir as listas.

**Solução:** Usar `numpy.argpartition` (O(N) parcial) para obter os k menores sem ordenar o array inteiro:

```python
import numpy as np

def _build_neighbor_lists_fast(problem, k=20):
    if hasattr(problem, '_neighbor_lists'):
        return problem._neighbor_lists
    dist = np.array(problem.dist_matrix)
    n = problem.dimension
    nl = []
    for i in range(n):
        row = dist[i].copy()
        row[i] = np.inf                       # exclui self
        row[0] = np.inf if i != 0 else row[0] # exclui depósito
        # argpartition: O(N) para obter os k menores (sem ordenar o resto)
        idx = np.argpartition(row, k)[:k]
        # ordena apenas os k elementos (O(k log k) << O(N log N))
        idx = idx[np.argsort(row[idx])]
        nl.append(idx.tolist())
    problem._neighbor_lists = nl
    return nl
```

**Ganho:** Para N=300, construção em ~1ms em vez de ~50ms. Crítico porque é chamado uma vez por instância, mas em benchmarks de múltiplas instâncias o custo acumula.

---

### 3.5 Estrutura de Dados Auxiliar: `node_position_map`

**Problema atual:** Em `run_swap`, após identificar um vizinho `nb` pelo candidate list, localizar sua posição na rota exige `route.index(nb)` — O(N) por busca. Para N=300, k=10 vizinhos, 300 clientes: 300 × 10 × O(N) = O(N²) no pior caso, anulando o ganho do candidate list.

**Solução:** Manter um dicionário `node_position = {node: (r_idx, pos_in_route)}` sincronizado após cada movimento aceito. Já existe `node_route` parcialmente para isso — seria uma extensão natural:

```python
# Em run_shift e run_swap, manter adicionalmente:
node_position: dict[int, tuple[int, int]] = {}
for r_idx, route in enumerate(solution.routes):
    for pos, node in enumerate(route):
        node_position[node] = (r_idx, pos)

# Após mover o cliente, atualizar apenas as rotas afetadas (O(|rota|), não O(N))
# Custo de manutenção: O(|rota_orig| + |rota_dest|) por movimento aceito
```

**Ganho:** Elimina a busca linear, tornando o lookup O(1). Para N=300, a diferença entre `run_swap` com e sem esse mapa pode ser de 5–10×.

---

### 3.6 Representação da Solução — `route_demands` como `array.array`

**Problema atual:** `route_demands` é uma lista Python de inteiros. Para N=300 com 30 rotas, o acesso é rápido, mas a comparação de capacidade em tight loops (`solution.route_demands[idx] + demands[c] > capacity`) envolve overhead de boxing/unboxing de objetos Python.

**Solução:** Usar `array.array('i', ...)` (array tipado de C) ou `numpy.ndarray` para `route_demands`. O acesso é ~3× mais rápido em tight loops numéricos.

---

### 3.7 Geração de População Inicial — Múltiplas Heurísticas Construtivas

**Problema atual:** `population[0]` é C&W, todos os demais são `random.shuffle(chrom_inicial)` — efetivamente tours aleatórios. Para N>100, tours aleatórios produzem soluções com custo ~3–5× o ótimo. O GA passa os primeiros 30–50% do budget só "emergindo da aleatoriedade".

**Soluções propostas (ordem de impacto):**

#### a) Greedy Nearest Neighbor com múltiplos pontos de partida

Para cada cliente `s` (ou uma amostra de N/4 clientes), construir um tour NN começando de `s`. O tour resultante tem custo ~20–30% acima do ótimo — muito melhor que aleatório. Complexidade O(N² × amostra), viável até N~500.

```python
def greedy_nn_tour(problem, start_client):
    """Giant Tour por vizinho mais próximo a partir de start_client."""
    unvisited = set(range(1, problem.dimension))
    tour = []
    current = start_client
    unvisited.remove(current)
    tour.append(current)
    while unvisited:
        nearest = min(unvisited, key=lambda c: problem.dist_matrix[current][c])
        tour.append(nearest)
        unvisited.remove(nearest)
        current = nearest
    return tour
```

#### b) Christofides-like savings com ordem aleatória de fusão

Rodar Clarke-Wright múltiplas vezes com perturbação na ordem dos savings (adicionar ruído uniforme ao valor de saving antes de ordenar). Cada run produz uma solução ligeiramente diferente mas estruturalmente boa.

#### c) Sweep Algorithm

Ordenar clientes por ângulo polar em torno do depósito → particionar em setores → otimizar cada setor com NN. Produz soluções com estrutura geográfica limpa, complementar ao C&W que é guiado por distância.

#### d) Para N>200: POPMUSIC (POP-based MUsic for CVRP)

Dividir os clientes em subproblemas de tamanho fixo (~30 clientes), resolver cada subproblema com o GA atual, e recompor. Evita que o GA tente otimizar 300 clientes de uma vez.

---

### 3.8 Crossover — de OX para crossover orientado a rotas

**Problema atual:** Order Crossover (OX) opera sobre o Giant Tour como permutação linear. Ele preserva a ordem relativa dos clientes, mas ignora completamente a estrutura de rotas. Dois pais com rotas excelentes podem produzir um filho cujo Split gera rotas completamente diferentes das dos pais — o genetic material (estrutura de rotas) é destruído pelo Split.

**Solução: Route-Preserving Crossover (RPX)**

O crossover por rotas opera diretamente sobre as rotas, não sobre o Giant Tour:

1. Selecionar aleatoriamente uma rota do pai 1
2. Copiar essa rota para o filho
3. Remover do pai 2 todos os clientes que já estão no filho
4. Reconstituir as rotas restantes do pai 2 e inserir no filho

Para a arquitetura Giant Tour atual, uma versão simplificada seria **Giant Tour Crossover com blocos protegidos:**

```python
def route_aware_crossover(p1_sol, p2_sol, problem):
    """
    Crossover que preserva 1 rota inteira de cada pai no Giant Tour filho.
    """
    # Sortear uma rota de p1 para preservar
    protected_route = random.choice(p1_sol.routes)
    protected_set = set(protected_route)

    # Montar Giant Tour: rota protegida primeiro, depois clientes de p2 em ordem
    child_chrom = list(protected_route)
    for c in solution_to_chromosome(p2_sol):
        if c not in protected_set:
            child_chrom.append(c)
    return child_chrom
```

**Ganho esperado:** Reduz o número de gerações necessárias para reconvergir após crossover. Para N=100, a diferença entre OX puro e crossover orientado a rotas é tipicamente 1–3% no gap final.

---

### 3.9 Fenwick Tree para Split com múltiplos veículos mínimos

**Contexto:** Algumas instâncias têm `min_vehicles` fixo (ex: A-n32-k5 exige exatamente k=5 rotas). O Split atual minimiza custo sem restrição de número mínimo de rotas, delegando o ajuste para a penalidade de fitness. Isso cria uma tensão: o Split pode gerar N-rotas (uma por cliente) com custo mínimo de aresta, mas fitness horrível.

**Solução: Split DP com duas dimensões** — custo e contagem de rotas:

```python
# V[i][k] = custo mínimo de partir chrom[0:i] em exatamente k rotas
# Complexidade: O(N² × K) onde K = min_vehicles ≈ N/10
# Para K pequeno (2–15), viável até N~200
```

Uma **Fenwick Tree (Binary Indexed Tree)** seria útil aqui para manter o mínimo rolling de `V[j][k-1]` conforme `j` avança no loop interno — permitindo encontrar o melhor `i` antecessor em O(log N) em vez de O(N).

Para os Sets A e B (K ≤ 10), o Split bidimensional simples O(N² × K) já é viável. A Fenwick Tree se justifica apenas para Sets com N>500 ou K>20.

---

### 3.10 Hash Table para detecção de duplicatas na população

**Problema atual:** A diversidade é medida por `len(set(fitnesses))` — dois cromossomos distintos com fitness igual são tratados como clones.

**Solução:** Usar um hash do cromossomo como chave de um `set` para detecção exata de duplicatas:

```python
def chrom_hash(chrom):
    # tuple é hashable; para N=300, criar tuple de 300 ints é O(N)
    return hash(tuple(chrom))

# No loop de geração:
population_hashes = {chrom_hash(c) for c in population}
# Ao gerar filho: se chrom_hash(child) in population_hashes → remutar
```

**Ganho:** Detecção de clones exata, não aproximada por fitness. Custo O(N) por hash + O(1) lookup.

---

## 4. Roteiro de Implementação Priorizado

### Fase 1 — Sets A, B, E (N ≤ 100) — Melhorias de Qualidade

| Prioridade | Mudança | Arquivo | Ganho estimado |
|---|---|---|---|
| 🔴 Alta | Candidate lists em `run_swap` (k=10) | `local_search.py` | 2–3× speedup, -1% gap |
| 🔴 Alta | `node_position_map` em `run_shift` e `run_swap` | `local_search.py` | elimina `index()` O(N) |
| 🟡 Média | Crossover orientado a rotas (RPX) | `ga.py` | -1–2% gap em N>60 |
| 🟡 Média | Greedy NN tours na população inicial | `ga.py` | -2–5% gap (elimina tours aleatórios) |
| 🟢 Baixa | `numpy.argpartition` em `_build_neighbor_lists` | `local_search.py` | ganho na construção |

### Fase 2 — Sets CMT, P (N = 100–200) — Escalabilidade

| Prioridade | Mudança | Arquivo | Ganho estimado |
|---|---|---|---|
| 🔴 Alta | Split com poda por distância (O(N×k)) | `ga.py` | 10–30× speedup no Split |
| 🔴 Alta | `array.array` para `route_demands` | `solution.py` | 2–3× em loops de demanda |
| 🟡 Média | Split DP bidimensional com `min_vehicles` | `ga.py` | elimina tensão penalidade |
| 🟡 Média | `T_CAP = 120s` no time_limit | `main_proj5.py` | protege budget total |

### Fase 3 — Sets Golden, X (N > 200) — Reesquema Arquitetural

Para esses sets, o GA memético baseado em Giant Tour + Split O(N²) não é competitivo. O estado da arte usa:

1. **HGS-CVRP (Vidal 2022):** Split O(N) com listas granulares + SREX crossover + busca local SISR (Slack Induction by String Removal) — O(N log N) por iteração.
2. **LKH-3:** Lin-Kernighan com estruturas de dados avançadas, decompõe o grafo em subgrafos esparsos.
3. **POPMUSIC:** decomposição em subproblemas de tamanho fixo + otimização paralela.

O passo mais impactante para uma implementação acadêmica seria a **busca local SISR** (Christiaens & Vanden Berghe, 2020): remover strings de clientes contíguos de uma rota e reinserir em outras rotas via cheapest insertion. É O(N × l) onde l é o comprimento da string (l ≈ 4–8), e supera 2-opt e shift em instâncias grandes.

---

## 5. Impacto Quantitativo Esperado

Resultados atuais (benchmark 04/05/2026) e estimativa após Fase 1:

| Instância | Ótimo | Gap atual | Gap esperado (Fase 1) |
|---|---|---|---|
| A-n32-k5 | 784 | 0.00% | 0.00% |
| A-n33-k6 | 742 | 0.00% | 0.00% |
| A-n37-k6 | 949 | 0.63% | ~0.0–0.3% |
| A-n45-k6 | 944 | 0.95% | ~0.0–0.5% |
| A-n53-k7 | 1010 | 0.99% | ~0.3–0.7% |
| A-n63-k9 | 1616 | 3.90% | ~1.5–2.5% |

A instância A-n63-k9 com gap de 3.90% é o principal alvo — a combinação de `run_swap` com candidate lists + crossover orientado a rotas deve afetar mais essa instância (mais rotas = mais oportunidades de trocas inter-rota que o swap atual não explora eficientemente).

---

## 6. Referências

- **Prins (2004):** "A simple and effective evolutionary algorithm for the vehicle routing problem." — Split DP original.
- **Vidal et al. (2012, 2022):** "A hybrid genetic algorithm with adaptive diversity management for a large class of vehicle routing problems with time-windows." + HGS-CVRP.
- **Christiaens & Vanden Berghe (2020):** "Slack Induction by String Removals for Vehicle Routing Problems." — SISR.
- **Rochat & Taillard (1995):** "Probabilistic diversification and intensification in local search for vehicle routing." — POPMUSIC precursor.
- **Uchoa et al. (2017):** "New benchmark instances for the capacitated vehicle routing problem." — Set X.
- **CVRPLib:** https://galgos.inf.puc-rio.br/cvrplib/
