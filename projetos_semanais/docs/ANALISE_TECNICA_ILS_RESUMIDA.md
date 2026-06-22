# Analise Tecnica Resumida do ILS (CVRP)

## 1. O que e ILS (resumo)
Iterated Local Search (ILS) combina:
1. busca local forte para chegar a um otimo local;
2. perturbacao para escapar da bacia de atracao;
3. nova busca local;
4. criterio de aceitacao para decidir o novo incumbente.

No projeto, o ILS foi implementado para CVRP com Threshold Accepting e reinicio por estagnacao.

## 2. Fluxo do algoritmo

### 2.1 Fluxo visual

```mermaid
flowchart TD
    A[Construcao inicial: Clarke and Wright] --> B[VND inicial]
    B --> C[incumbent e best_global]
    C --> D{Tempo restante?}
    D -- Nao --> Z[Retorna melhor viavel]
    D -- Sim --> E[Double-Bridge x k]
    E --> F[VND no candidato]
    F --> G{Aceita por Threshold?}
    G -- Sim --> H[incumbent = candidate]
    H --> I{Melhora best_global?}
    I -- Sim --> J[best_global = candidate; k=1]
    I -- Nao --> D
    J --> D
    G -- Nao --> K[stagnation_count + 1]
    K --> L{Atingiu limite?}
    L -- Sim --> M[restart: incumbent=best_global; k=2]
    L -- Nao --> D
    M --> D
```

### 2.2 Pseudocodigo curto

```text
incumbent <- VND(solucao_inicial)
best_global <- incumbent
k <- 1

enquanto tempo:
    theta <- decrescente no tempo (2% ate 0)
    candidate <- VND(perturb(incumbent, k))

    se candidate aceito por threshold:
        incumbent <- candidate
        se candidate melhora best_global:
            best_global <- candidate
            k <- 1
    senao:
        conta estagnacao

    se estagnou muito:
        incumbent <- best_global
        k <- 2

retorna melhor viavel encontrado
```

## 3. Parametros da implementacao
Arquivo principal: `src/ils.py`

- `_THETA_MAX = 0.02`
  - aceita ate 2% de piora relativa no incumbent.
- `_CONVERGENCE_FRAC = 0.20`
  - ultimos 20% do tempo com `theta = 0` (fase gulosa).
- `stagnation_limit = max(10, N // 5)`
  - define quando reiniciar a busca.
- `k` (forca da perturbacao)
  - `k=1` normal; `k=2` apos estagnacao.

Time limit:
- `ILS.solve`: padrao `3*N` segundos.
- `robustness_test.py`: usa `N` segundos.

## 4. Estruturas de dados

### 4.1 Solucao (`src/solution.py`)
- `routes: List[List[int]]`
- `route_demands: List[int]`
- `total_cost` calculado sob demanda (sem cache incremental)
- checagem de viabilidade por capacidade, cobertura e limite de veiculos

### 4.2 Estruturas auxiliares
- `_neighbor_lists` (cache em `problem`) para reduzir candidatos em movimentos inter-rota.
- `node_route` para mapear cliente -> rota durante busca local.
- `suf_demand` no 2-opt* para viabilidade O(1).

## 5. Movimentos e operadores
Arquivo: `src/local_search.py`

VND do ILS usa, nesta ordem:
1. `run_2opt` (intra-rota)
2. `run_shift` (inter-rota, 1 cliente)
3. `run_or_opt` (inter-rota, blocos 2..3)
4. `run_2opt_star` (inter-rota, troca de sufixos)

Detalhes:
- deltas O(1) para avaliacao rapida de movimentos;
- `run_shift` e `run_or_opt` usam candidate lists;
- `run_swap` existe no projeto, mas nao entra no VND do `run_ils`.

## 6. Perturbacao e aceitacao

Perturbacao (`src/perturbation.py`):
- Double-Bridge sobre giant tour;
- redecodificacao por split para obter rotas viaveis.

Aceitacao (`src/ils.py`):
- Threshold Accepting com custo penalizado para excesso de veiculos:

`penalized = total_cost + 2.0 * (total_cost / num_routes) * extra_vehicles`

## 7. Estrutura funcional do codigo

- `construction.py`: gera solucao inicial (Clarke and Wright).
- `ils.py`: motor ILS (loop, aceitacao, estagnacao, restart).
- `local_search.py`: operadores de refinamento.
- `perturbation.py`: operador Double-Bridge.
- `solution.py` + `objective.py`: representacao e custo.
- `main_ils.py`: pipeline de execucao em lote.

## 8. Conclusao curta
A implementacao segue o paradigma ILS classico, mas com ajustes tecnicos importantes:
- Threshold Accepting temporal;
- penalizacao por excesso de veiculos;
- perturbacao estrutural forte (Double-Bridge);
- VND multi-vizinhanca com operadores eficientes (delta O(1)).
