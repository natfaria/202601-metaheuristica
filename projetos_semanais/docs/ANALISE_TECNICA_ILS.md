# Analise Tecnica do ILS (Iterated Local Search) no Projeto

## 1. Objetivo do documento
Este documento descreve:
- como funciona o ILS tradicional;
- como o ILS foi implementado neste projeto;
- parametros, estruturas de dados e criterio de aceitacao;
- movimentos e operadores de busca local;
- organizacao funcional do codigo e fluxo de execucao.

Escopo: CVRP (Capacitated Vehicle Routing Problem), com foco no modulo ILS em `projetos_semanais/src`.

## 2. ILS tradicional: visao conceitual
O ILS classico segue o ciclo:

1. Gerar uma solucao inicial viavel.
2. Aplicar busca local ate um otimo local.
3. Perturbar a solucao para sair da bacia de atracao atual.
4. Reaplicar busca local na solucao perturbada.
5. Aplicar criterio de aceitacao (apenas melhoria ou aceitacao controlada de piora).
6. Atualizar melhor solucao global e repetir ate o criterio de parada.

Estrutura conceitual:

- `S0` -> busca local -> `S*` (otimo local inicial)
- loop:
  - `S*` -> perturbacao -> `S'`
  - `S'` -> busca local -> `S''`
  - aceitacao (`S* <- S''` sob regra definida)
  - atualiza `best_global`

Pontos-chave no ILS tradicional:
- Intensificacao: busca local forte (VND, VNS, etc.).
- Diversificacao: perturbacao de media/alta intensidade.
- Equilibrio exploracao-explotacao: controlado por aceitacao e forca da perturbacao.

## 3. Fluxo do algoritmo (visao operacional)

### 3.1 Fluxo logico (alto nivel)

```mermaid
flowchart TD
  A[Solucao inicial S0] --> B[VND em S0]
  B --> C[incumbent = best_global]
  C --> D{Tempo restante > 0?}
  D -- Nao --> Z[Retorna melhor solucao viavel]
  D -- Sim --> E[Perturba com k Double-Bridge]
  E --> F[Refina candidato com VND]
  F --> G[Atualiza best_feasible_global se melhor]
  G --> H{Aceita pelo Threshold Accepting?}
  H -- Sim --> I[incumbent = candidate]
  I --> J{Melhora best_global?}
  J -- Sim --> K[best_global = candidate; k = 1]
  J -- Nao --> D
  K --> D
  H -- Nao --> L[stagnation_count += 1]
  L --> M{stagnation >= limite?}
  M -- Sim --> N[incumbent = best_global; k = 2; reset stagnation]
  M -- Nao --> D
  N --> D
```

### 3.2 Pseudocodigo do `run_ils`

```text
entrada: sol_inicial, time_limit, seed

incumbent <- VND(copy(sol_inicial))
best_global <- incumbent
best_feasible_global <- incumbent (se viavel)
stagnation_count <- 0
k <- 1

enquanto houver tempo:
  theta <- agenda temporal (de THETA_MAX ate 0; 0 no fim)
  candidate_raw <- perturb(incumbent, k)
  candidate <- VND(candidate_raw)

  se candidate viavel e melhor que best_feasible_global:
    best_feasible_global <- candidate

  se penalized(candidate) <= penalized(incumbent) * (1 + theta):
    incumbent <- candidate
    stagnation_count <- 0

    se candidate melhor que best_global:
      best_global <- candidate
      k <- 1
  senao:
    stagnation_count <- stagnation_count + 1

  se stagnation_count >= stagnation_limit:
    incumbent <- best_global
    k <- 2
    stagnation_count <- 0

retornar best_feasible_global se existir; senao best_global
```

## 4. Estruturas de dados no projeto

### 3.1 Estrutura principal de solucao (`Solution`)
Arquivo: `src/solution.py`

A representacao e:
- `problem`: referencia para `ProblemInstance`.
- `routes: List[List[int]]`: cada rota e uma lista de clientes (sem deposito 0).
- `route_demands: List[int]`: carga total por rota, sincronizada com `routes`.
- `total_cost` (property): custo recalculado sob demanda via `get_total_cost(routes, problem)`.

Observacoes importantes:
- Nao ha cache incremental de custo na classe `Solution`.
- A viabilidade e checada por capacidade, cobertura de todos os clientes e limite de veiculos (`max_vehicles`).
- Ha suporte a custo penalizado (`get_penalized_cost`) para contextos gerais, mas no ILS principal o criterio usa `_penalized_cost` local em `ils.py`.

### 3.2 Estrutura da instancia (`ProblemInstance`)
Arquivo: `src/parser.py`

Campos relevantes para o ILS:
- `dimension`, `capacity`, `demands`, `dist_matrix`.
- `optimal_value` (quando conhecido).
- `max_vehicles` (limite de rotas).

### 3.3 Estruturas auxiliares para performance
Arquivos: `src/local_search.py`, `src/decoders.py`

- `_neighbor_lists` cacheado em `problem`: lista dos k vizinhos mais proximos por no.
  - k adaptativo: 10 (N>60) ou 7 (N<=60).
  - reduz candidatos em `run_shift` e `run_or_opt`.
- `node_route` (mapa cliente -> indice da rota): reconstruido por iteracao externa em operadores inter-rota.
- `suf_demand` em `run_2opt_star`: soma de sufixos para checagem de capacidade O(1).

## 5. Funcao objetivo e avaliacao

### 4.1 Custo base
Arquivo: `src/objective.py`

- `get_route_cost(route)`: deposito -> clientes -> deposito.
- `get_total_cost(routes)`: soma dos custos de todas as rotas.

### 4.2 Custo usado no criterio de aceitacao do ILS
Arquivo: `src/ils.py`

O ILS usa `_penalized_cost(sol)`:
- se nao excede numero de veiculos: usa `total_cost`.
- se excede: adiciona penalidade proporcional ao custo medio de rota:

`penalized = total_cost + 2.0 * (total_cost / num_routes) * extra_vehicles`

Isso evita aceitar facilmente solucoes com rotas extras quando ha limite de veiculos.

## 6. Parametrizacao do ILS nesta implementacao
Arquivo: `src/ils.py`

### 5.1 Parametros globais
- `_THETA_MAX = 0.02`
  - aceita ate 2% de piora relativa no incumbent (Threshold Accepting).
- `_CONVERGENCE_FRAC = 0.20`
  - nos ultimos 20% do tempo, `theta = 0` (fase gulosa final).

### 5.2 Parametros dinamicos
- `stagnation_limit = max(10, N // 5)`
  - reinicio apos esse numero de iteracoes sem aceitacao.
- `k` (forca da perturbacao, numero de Double-Bridge consecutivos)
  - inicia em 1;
  - apos estagnacao, sobe para 2;
  - volta para 1 quando ha melhoria global.

### 5.3 Time budget
Existem dois contextos principais:
- `ILS.solve(...)`: default `time_limit = 3 * N`.
- `robustness_test.py`: passa `time_limit = N` explicitamente.

Portanto, a parametrizacao de tempo muda conforme o pipeline de execucao.

## 7. Movimento de perturbacao (diversificacao)
Arquivo: `src/perturbation.py`

Operador principal: `double_bridge(...)`
- converte solucao para giant tour (`solution_to_tour`).
- escolhe 3 cortes aleatorios distintos.
- reconecta segmentos em ordem `A + C + B + D` (4-opt nao sequencial).
- reconstrui rotas viaveis via split (`giant_tour_to_solution`).

Caracteristicas:
- operador forte para escapar de otimos locais profundos.
- mantem viabilidade de capacidade apos redecodificacao.

## 8. Busca local usada no ILS (intensificacao)
Arquivo: `src/local_search.py`

No ILS, o VND interno usa a sequencia:
1. `run_2opt`
2. `run_shift`
3. `run_or_opt` (padrao `max_seg=3`)
4. `run_2opt_star`

Regra VND:
- se houver melhoria na vizinhanca atual, volta para a primeira vizinhanca.
- para quando nenhuma vizinhanca melhora.

### 7.1 Operadores e tipo de movimento

- `run_2opt` (intra-rota)
  - inverte segmentos da mesma rota.
  - delta O(1), first improvement.

- `run_shift` (inter-rota, 1 cliente)
  - move um cliente de rota origem para rota destino.
  - usa candidate lists por vizinhos proximos.
  - delta O(1), first improvement.

- `run_or_opt` (inter-rota, blocos)
  - move segmentos de tamanho 2..3 no VND do ILS.
  - avalia insercao normal e invertida.
  - usa candidate lists.

- `run_2opt_star` (inter-rota)
  - troca sufixos entre duas rotas.
  - checa capacidade em O(1) com sufixos de demanda.
  - best improvement.

Observacao:
- `run_swap` existe no modulo e e usado no polimento final cronometrado (`polimento_final_timed`), mas nao entra na sequencia VND do `run_ils`.

## 9. Criterio de aceitacao e controle de estagnacao
Arquivo: `src/ils.py`

### 8.1 Threshold Accepting
A regra e:
- calcula `threshold_cost = penalized(incumbent) * (1 + theta)`
- aceita `candidate` se `penalized(candidate) <= threshold_cost`

`theta` e adaptativo com o tempo:
- janela final (`20%` do budget): `theta = 0`
- antes disso: decresce linearmente de `0.02` ate `0`

Efeito pratico:
- inicio: exploracao com aceitacao de pequenas pioras.
- final: explotacao gulosa para consolidar qualidade.

### 8.2 Restart por estagnacao
Se `stagnation_count >= stagnation_limit`:
- `incumbent <- best_global`
- `k <- 2` (perturbacao mais forte)
- `stagnation_count <- 0`

Isso evita ficar preso em uma unica bacia de atracao.

## 10. Fluxo funcional do codigo

### 9.1 Fluxo no nucleo (`run_ils`)
1. Recebe `sol_inicial`.
2. Aplica `_vnd` e define `incumbent` e `best_global`.
3. Loop ate estourar tempo:
   - perturba (`_perturb` com Double-Bridge);
   - refina (`_vnd`);
   - atualiza melhor viavel global;
   - aplica Threshold Accepting;
   - atualiza `best_global` se houver melhoria real;
   - aplica restart se estagnado.
4. Retorna `best_feasible_global` (se existir), senao `best_global`.

### 9.2 Orquestracao por classe (`ILS`)
- `ILS.solve(problem, time_limit=None, **kwargs)`:
  - constroi solucao inicial via `clarke_wright`;
  - chama `run_ils(...)`.

### 9.3 Pipeline de execucao em lote
Arquivo: `src/main_ils.py`

- le instancia;
- gera construcao inicial (Clarke & Wright);
- roda ILS no budget principal;
- opcionalmente aplica `polimento_final_timed` no tempo reservado.

No `robustness_test.py`, o pipeline chama `algo.solve(..., time_limit=N)` para comparar algoritmos no mesmo budget por instancia.

## 11. Decisoes de design observadas

1. Separacao clara entre:
- construcao inicial (`construction.py`),
- perturbacao (`perturbation.py`),
- busca local (`local_search.py`),
- motor ILS (`ils.py`),
- custo e viabilidade (`solution.py` + `objective.py`).

2. Reuso de representacoes:
- conversao `Solution <-> Giant Tour` centralizada em `decoders.py`.
- facilita compartilhar operadores entre ILS, BRKGA e outras metaheuristicas.

3. Estrategia hibrida de desempenho:
- deltas O(1) para movimentos locais;
- filtragem de candidatos por vizinhos (candidate lists);
- caches no `ProblemInstance` para reduzir recomputacao.

4. Criterio de aceitacao robusto:
- Threshold Accepting no incumbent (nao apenas improvement-only),
- com fase final gulosa para convergencia.

## 12. Diferencas entre ILS tradicional e esta implementacao

Semelhancas com o ILS tradicional:
- ciclo perturbacao + busca local + aceitacao.
- uso de melhor global e controle de estagnacao.

Ajustes especificos deste projeto:
- aceitacao por Threshold Accepting com `theta` dependente do tempo.
- penalizacao explicita para excesso de veiculos no custo de aceitacao.
- perturbacao Double-Bridge sobre giant tour com redecodificacao por split.
- VND fixo com 4 vizinhancas no nucleo.
- orcamento com variantes de tempo conforme o pipeline (3N em uso geral, N na robustez).

## 13. Resumo tecnico
A implementacao de ILS neste projeto e um ILS moderno para CVRP com:
- intensificacao forte (VND multi-vizinhanca);
- diversificacao estrutural (Double-Bridge + split);
- aceitacao controlada de piora (Threshold Accepting);
- mecanismos de estabilidade (restart por estagnacao, fase gulosa final);
- foco em eficiencia computacional (deltas O(1), candidate lists e caches).

Do ponto de vista funcional, o codigo esta modularizado de forma coerente, com fronteiras claras entre representacao, busca local, perturbacao e orquestracao do motor ILS.
