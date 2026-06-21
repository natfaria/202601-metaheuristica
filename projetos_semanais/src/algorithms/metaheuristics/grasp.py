"""
Motor GRASP Reativo com Memória de Arcos (Frequency-Based GRASP) para o CVRP.

Arquitectura
------------
GRASP puro estendido com dois mecanismos que combatem a amnésia característica
do GRASP padrão sem violar o paradigma multi-start (cada iteração constrói
uma solução do zero, sem perturbação de soluções anteriores):

1. **Reactive GRASP — Prais & Ribeiro (2000)**
   O parâmetro α de aleatoriedade da RCL é escolhido adaptativamente
   de um conjunto discreto ``{0.1, 0.2, 0.3, 0.4, 0.5}``. A cada
   ``UPDATE_FREQ`` iterações, as probabilidades são actualizadas pela razão
   ``q* / q_avg(bin)`` — bins que historicamente geram melhores sementes
   recebem maior peso. Bins ainda não explorados recebem peso neutro (1.0)
   para garantir exploração uniforme nas primeiras iterações.

2. **Memória de Arcos com Pool de Elite**
   Mantém as ``POOL_SIZE`` melhores soluções distintas (por custo inteiro).
   A ``freq[i][j]`` conta quantas vezes o arco (i,j) aparece nas rotas do
   pool (actualização incremental O(N) por entrada/saída). O saving guiado é::

       s'(i,j) = s_original(i,j) + β · freq[i][j]

   onde ``β = BETA_FRACTION · s_mean`` (fracção do saving médio; mais
   robusto que s_max, que pode ser inflacionado por clientes periféricos).

   **Lazy Update**: ``biased_savings`` é recalculada — O(N² log N) — apenas
   quando o pool é modificado. Iterações que não alteram o pool reutilizam
   a lista em cache sem nenhum custo extra.

Furos da proposta original e correcções aplicadas
--------------------------------------------------
* **Divisão por zero**: bins não explorados nas primeiras iterações recebem
  peso 1.0 antes de haver estatísticas, evitando ``ZeroDivisionError``.

* **β baseado em s_mean**: em vez de 10 % do s_max (instável para instâncias
  com clientes periféricos que inflacionam o saving máximo), usa-se 10 % do
  saving médio, proporcional à escala típica da instância.

* **s_min da janela RCL**: calculado a partir de ``biased_savings[-1]``, não
  da lista original. Garante que a janela [threshold, s_max] reflecte os
  savings efectivamente usados na iteração corrente.

* **Simetria da freq_matrix**: ``calculate_savings`` gera ``(s, i, j)`` com
  ``i < j``. A matriz é mantida simétrica (``freq[a][b] == freq[b][a]``)
  para que o lookup ``freq[i][j]`` esteja correcto independentemente da
  ordem dos índices nos arcos das rotas.

* **Distinção no pool**: duas soluções com o mesmo custo inteiro são
  consideradas equivalentes (a primeira é mantida). Evita poluir a
  freq_matrix com estruturas geometricamente idênticas.

Complexidades por iteração
--------------------------
* Construção C&W randomizado: O(N · M) onde M = N(N-1)/2
* VND: O(N²) amortizado
* Lazy update de savings (quando pool muda): O(N² log N)
* Actualização incremental de freq_matrix: O(N) por mudança no pool
* Actualização de alpha_probs: O(K) a cada UPDATE_FREQ iterações
"""
from __future__ import annotations

import time
from typing import Optional

import numpy as np

from algorithms.constructive.construction import calculate_savings
from local_search.local_search import run_2opt, run_shift
from core.parser import ProblemInstance
from core.solution import Solution
from vns import _vnd


# ---------------------------------------------------------------------------
# Hiper-parâmetros
# ---------------------------------------------------------------------------

_ALPHA_BINS: list[float] = [0.1, 0.2, 0.3, 0.4, 0.5]
_N_BINS: int = len(_ALPHA_BINS)
_UPDATE_FREQ: int = 50           # iterações entre actualizações de alpha_probs
_POOL_SIZE: int = 10             # tamanho máximo do pool de elite
_BETA_FRACTION: float = 0.1      # β = BETA_FRACTION * s_mean

# Estratégia A — VND em dois níveis
# Após VND rápido (N1+N2), só corre VND completo (N1→N4) se o custo
# ficar dentro deste factor do melhor global.  Multiplica iterações em ~3-5×
# para instâncias grandes sem sacrificar qualidade nos candidatos promissores.
_VND_FULL_THRESHOLD: float = 1.05   # custo_fast ≤ best * 1.05 → roda VND completo

# Estratégia B — Decaimento de frequências por estagnação
# Quando passam _STAGNATION_FACTOR iterações de VND *completo* sem melhoria
# no best, as frequências são divididas por 2 (bit-shift) para libertar o
# algoritmo de bacias de atracção dominantes.
_STAGNATION_FULL_VND_FACTOR: int = 10  # threshold = max(5, n // factor)
_FREQ_DECAY_SHIFT: int = 1             # freq >>= 1  (÷2 por decaimento)


# ---------------------------------------------------------------------------
# Pool de Elite com Frequência de Arcos
# ---------------------------------------------------------------------------

class _ElitePool:
    """
    Pool das POOL_SIZE melhores soluções distintas com matriz de frequência.

    Mantém as soluções ordenadas por custo crescente. Distinção por custo
    inteiro: se uma solução com o mesmo custo já existe no pool, a nova é
    rejeitada.

    A ``freq`` é simétrica e actualizada incrementalmente: quando uma solução
    entra, seus arcos são somados; quando sai, são subtraídos — O(N) por
    operação em vez de O(K·N) para reconstruir do zero.
    """

    def __init__(self, k: int, n: int) -> None:
        self.k = k
        self.solutions: list[Solution] = []   # ordenada por custo crescente
        self._cost_set: set[int] = set()      # custos presentes (lookup O(1))
        self.freq: list[list[int]] = [[0] * n for _ in range(n)]
        self.modified: bool = False           # flag para lazy update

    def _apply_arcs(self, sol: Solution, sign: int) -> None:
        """Incrementa (sign=+1) ou decrementa (sign=-1) arcos na freq_matrix.

        Inclui arcos depósito↔cliente para completude, mas apenas os arcos
        cliente↔cliente (i,j com i,j ≥ 1) são usados no bias de savings.
        A matriz é mantida simétrica: freq[a][b] == freq[b][a].
        """
        for route in sol.routes:
            nodes = [0] + route + [0]
            for a, b in zip(nodes, nodes[1:]):
                self.freq[a][b] += sign
                self.freq[b][a] += sign   # simetria garantida

    def decay_frequencies(self) -> None:
        """Divide todas as frequências por 2 (bit-shift) para atenuar o bias.

        Chamado quando o GRASP fica estagnado: o sinal de frequência acumulado
        das melhores soluções conhecidas é preservado (shape mantida), mas o
        peso absoluto é reduzido a metade, libertando a construção de bacias
        de atracção dominantes sem apagar completamente a memória adquirida.
        Marca o pool como modificado para forçar o lazy update dos savings.
        """
        n = len(self.freq)
        for i in range(n):
            for j in range(n):
                self.freq[i][j] >>= _FREQ_DECAY_SHIFT
        self.modified = True

    def try_insert(self, sol: Solution) -> bool:
        """Tenta inserir ``sol`` no pool. Retorna True se o pool foi alterado."""
        cost = sol.total_cost

        # Rejeita duplicata de custo
        if cost in self._cost_set:
            return False

        if len(self.solutions) < self.k:
            # Pool não cheio: insere e reordena
            self._apply_arcs(sol, +1)
            self.solutions.append(sol)
            self.solutions.sort(key=lambda s: s.total_cost)
            self._cost_set.add(cost)
            self.modified = True
            return True

        # Pool cheio: substitui a pior se a nova for estritamente melhor
        worst = self.solutions[-1]
        if cost < worst.total_cost:
            self._apply_arcs(worst, -1)
            self._cost_set.discard(worst.total_cost)
            self._apply_arcs(sol, +1)
            self.solutions[-1] = sol
            self.solutions.sort(key=lambda s: s.total_cost)
            self._cost_set.add(cost)
            self.modified = True
            return True

        return False


# ---------------------------------------------------------------------------
# Reactive GRASP — actualização de probabilidades
# ---------------------------------------------------------------------------

def _update_alpha_probs(
    alpha_count: list[int],
    alpha_cost_sum: list[float],
    best_cost: float,
) -> list[float]:
    """
    Actualiza a distribuição de probabilidade dos bins de α.

    Peso do bin i = ``q* / avg_cost(i)``:
    - avg_cost ≈ q* → peso ≈ 1 (bin excelente).
    - avg_cost >> q* → peso ≪ 1 (bin fraco).
    - Bin inexplorado → peso = 1.0 (incentiva exploração inicial).

    Parameters
    ----------
    alpha_count : list[int]
        Número de vezes que cada bin foi usado.
    alpha_cost_sum : list[float]
        Soma acumulada dos custos das soluções de cada bin.
    best_cost : float
        Melhor custo global encontrado até ao momento.

    Returns
    -------
    list[float]
        Probabilidades normalizadas (somam 1.0).
    """
    weights: list[float] = []
    for i in range(_N_BINS):
        if alpha_count[i] == 0:
            weights.append(1.0)  # bin inexplorado: peso neutro
        else:
            avg = alpha_cost_sum[i] / alpha_count[i]
            weights.append(best_cost / avg if avg > 0 else 1.0)
    total = sum(weights)
    return [w / total for w in weights]


# ---------------------------------------------------------------------------
# VND em dois níveis (Estratégia A)
# ---------------------------------------------------------------------------

def _vnd_fast(sol: Solution) -> Solution:
    """
    VND rápido: apenas N1 (2-Opt intra) e N2 (Shift inter).

    Cobre a maior parte do ganho do VND completo em fracção do tempo.
    Usado como filtro antes do VND completo: se o custo após este VND
    rápido não for promissor, o VND completo é omitido, poupando 60-80 %
    do tempo de busca local por iteração.

    O reinício a N1 em caso de melhoria é mantido — mesma semântica do VND
    completo mas com conjunto de vizinhanças reduzido.
    """
    operators = [run_2opt, run_shift]
    optimal = sol.problem.optimal_value
    l = 0
    while l < len(operators):
        cost_before = sol.total_cost
        sol = operators[l](sol)
        if optimal is not None and sol.total_cost <= optimal:
            return sol
        if sol.total_cost < cost_before:
            l = 0
        else:
            l += 1
    return sol


# ---------------------------------------------------------------------------
# Savings Guiados por Memória (recalculado por lazy update)
# ---------------------------------------------------------------------------

def _build_biased_savings(
    savings_list: list,
    freq: list[list[int]],
    beta: float,
) -> list:
    """
    Reconstrói a lista de savings com bias de frequência de arcos.

    ``s'(i,j) = s_original(i,j) + β · freq[i][j]``

    Retorna nova lista ordenada de forma decrescente por s'.
    Chamada apenas quando o pool de elite é modificado (lazy update).
    """
    biased = [(s + beta * freq[i][j], i, j) for s, i, j in savings_list]
    biased.sort(key=lambda x: x[0], reverse=True)
    return biased


# ---------------------------------------------------------------------------
# Construção Randomizada — C&W com RCL sobre savings guiados
# ---------------------------------------------------------------------------

def _randomized_clarke_wright(
    problem: ProblemInstance,
    biased_savings: list,
    alpha: float,
    rng: np.random.Generator,
) -> Solution:
    """
    Constrói solução via Clarke & Wright com RCL aplicada sobre savings guiados.

    A janela RCL é definida como::

        [s_max - α · (s_max - s_min), s_max]

    onde s_max e s_min são calculados a partir de ``biased_savings`` (não da
    lista original), garantindo consistência com os savings efectivamente usados.

    Parameters
    ----------
    problem : ProblemInstance
    biased_savings : list of (float, int, int)
        Lista de savings guiados, ordenada de forma decrescente.
    alpha : float
        Parâmetro de aleatoriedade em [0, 1].
        0 → C&W determinístico; 1 → qualquer fusão válida entra na RCL.
    rng : np.random.Generator

    Returns
    -------
    Solution
        Solução viável construída via fusões randomizadas.
    """
    solution = Solution(problem)
    node_to_route_idx = {i: i - 1 for i in range(1, problem.dimension)}

    # s_min da lista biased (não da original) — necessário para a janela RCL correcta
    s_min = biased_savings[-1][0] if biased_savings else 0.0

    while True:
        rcl: list = []
        s_max: Optional[float] = None
        threshold: Optional[float] = None

        for saving, i, j in biased_savings:
            idx_i = node_to_route_idx[i]
            idx_j = node_to_route_idx[j]

            if idx_i == idx_j:
                continue

            if (solution.route_demands[idx_i] + solution.route_demands[idx_j]
                    > problem.capacity):
                continue

            route_i = solution.routes[idx_i]
            route_j = solution.routes[idx_j]

            is_i_start = route_i[0] == i
            is_i_end   = route_i[-1] == i
            is_j_start = route_j[0] == j
            is_j_end   = route_j[-1] == j

            if not (is_i_start or is_i_end) or not (is_j_start or is_j_end):
                continue

            # Primeiro saving válido define s_max e o limiar da RCL
            if s_max is None:
                s_max = saving
                threshold = s_max - alpha * (s_max - s_min)

            if saving < threshold:
                break  # savings abaixo do limiar — encerra varredura

            rcl.append((i, j, idx_i, idx_j,
                        is_i_start, is_i_end,
                        is_j_start, is_j_end))

        if not rcl:
            break  # nenhuma fusão viável — construção encerrada

        # Sorteia uniformemente dentro da RCL
        chosen = rcl[rng.integers(len(rcl))]
        i, j, idx_i, idx_j, is_i_start, is_i_end, is_j_start, is_j_end = chosen

        route_i = solution.routes[idx_i]
        route_j = solution.routes[idx_j]

        if is_i_end and is_j_start:
            new_route = route_i + route_j
        elif is_i_start and is_j_end:
            new_route = route_j + route_i
        elif is_i_end and is_j_end:
            new_route = route_i + list(reversed(route_j))
        else:  # is_i_start and is_j_start
            new_route = list(reversed(route_i)) + route_j

        solution.routes[idx_i] = new_route
        solution.route_demands[idx_i] += solution.route_demands[idx_j]
        solution.routes[idx_j] = []
        solution.route_demands[idx_j] = 0

        for node in new_route:
            node_to_route_idx[node] = idx_i

    solution.routes = [r for r in solution.routes if r]
    solution.route_demands = [d for d in solution.route_demands if d > 0]
    return solution


# ---------------------------------------------------------------------------
# Motor principal — run_grasp
# ---------------------------------------------------------------------------

def run_grasp(
    problem: ProblemInstance,
    time_limit: Optional[float] = None,
    seed: Optional[int] = None,
) -> Solution:
    """
    Executa o GRASP Reativo com Memória de Arcos (Frequency-Based GRASP).

    O loop roda estritamente enquanto ``time.time() - t_start < time_limit``,
    usando 100 % do budget disponível. Não há critério de parada por
    estagnação — cada segundo a mais pode revelar uma nova semente promissora.

    Parameters
    ----------
    problem : ProblemInstance
        Instância do problema com capacidade, demandas e matriz de distâncias.
    time_limit : float, optional
        Budget em segundos. Padrão: ``problem.dimension`` (DIMACS: 1 s/nó).
    seed : int, optional
        Semente para reprodutibilidade. ``None`` → não-determinístico.

    Returns
    -------
    Solution
        Melhor solução encontrada dentro do budget.
    """
    rng = np.random.default_rng(seed)

    if time_limit is None:
        time_limit = float(problem.dimension)

    optimal = problem.optimal_value
    n = problem.dimension

    # ── Pré-computação (uma única vez) ───────────────────────────────────────
    savings_list = calculate_savings(problem)

    # β baseado no saving médio: mais robusto que s_max para instâncias
    # com clientes periféricos que inflacionariam o bias de forma excessiva
    if savings_list:
        s_mean = sum(s for s, _, _ in savings_list) / len(savings_list)
        beta = _BETA_FRACTION * s_mean
    else:
        beta = 0.0

    # ── Estado inicial ───────────────────────────────────────────────────────
    pool = _ElitePool(k=_POOL_SIZE, n=n)
    biased_savings: list = list(savings_list)   # sem bias até o pool ser populado

    # Reactive GRASP
    alpha_count:    list[int]   = [0]           * _N_BINS
    alpha_cost_sum: list[float] = [0.0]         * _N_BINS
    alpha_probs:    list[float] = [1.0/_N_BINS] * _N_BINS

    best: Optional[Solution] = None
    best_cost: float = float('inf')
    fallback_sol: Optional[Solution] = None
    fallback_feasible: Optional[Solution] = None
    iter_count: int = 0

    # Estratégia B — contador de estagnação em iterações de VND completo
    stagnation_threshold: int = max(5, n // _STAGNATION_FULL_VND_FACTOR)
    full_vnd_since_best: int = 0

    t_start = time.time()

    # ── Loop principal (usa 100% do budget) ──────────────────────────────────
    while time.time() - t_start < time_limit:

        # ── Lazy update de savings guiados (Estratégia B trigger) ─────────
        if pool.modified:
            biased_savings = _build_biased_savings(savings_list, pool.freq, beta)
            pool.modified = False

        # ── Fase 1: Sorteio de α (Reactive GRASP) ─────────────────────────
        bin_idx = int(rng.choice(_N_BINS, p=alpha_probs))
        alpha   = _ALPHA_BINS[bin_idx]

        # ── Fase 2: Construção guiada por memória de arcos ─────────────────
        sol = _randomized_clarke_wright(problem, biased_savings, alpha, rng)

        # ── Fase 3a: VND rápido (N1+N2) — filtro de sementes ──────────────
        # Estratégia A: a maioria das iterações para aqui.  Para instâncias
        # grandes (N>50) isso multiplica o número de sementes exploradas em
        # ~3-5× em relação ao VND completo em todas as iterações.
        sol = _vnd_fast(sol)
        cost_fast = sol.total_cost

        # Sempre acumula estatísticas com o custo pós-VND rápido (proxy
        # rápido de qualidade da semente; evita inconsistência entre bins)
        if sol.is_feasible():
            alpha_count[bin_idx]    += 1
            alpha_cost_sum[bin_idx] += cost_fast
            if fallback_feasible is None:
                fallback_feasible = sol

        # ── Fase 3b: VND completo (N1→N4) — apenas para candidatos ────────
        # promissores: cost_fast dentro de _VND_FULL_THRESHOLD do best global.
        # Na primeira iteração best_cost=inf, portanto o VND completo é
        # sempre executado para estabelecer uma baseline sólida.
        if cost_fast <= best_cost * _VND_FULL_THRESHOLD:
            sol  = _vnd(sol)
            cost = sol.total_cost

            # ── Atualiza best global ──────────────────────────────────────
            if sol.is_feasible() and cost < best_cost:
                best_cost = cost
                best = sol
                full_vnd_since_best = 0
                if optimal is not None and best_cost <= optimal:
                    # ── Garantir viabilidade: consolidar se necessário ───────────────────────
    result_sol = best
    if not result_sol.is_feasible() and problem.min_vehicles is not None:
        from algorithms.constructive.construction import ensure_feasible_routes
        result_sol = ensure_feasible_routes(result_sol, problem)

    return result_sol
            else:
                full_vnd_since_best += 1

            # ── Tenta inserir no pool (actualiza freq_matrix se aceite) ───
            if sol.is_feasible():
                pool.try_insert(sol)

            # ── Estratégia B: decaimento de frequências por estagnação ────
            # Após stagnation_threshold iterações de VND completo sem
            # melhoria, divide as frequências por 2 para libertar o algoritmo
            # de bacias de atracção dominantes sem perder a memória estrutural.
            if full_vnd_since_best >= stagnation_threshold:
                pool.decay_frequencies()
                full_vnd_since_best = 0

        # ── Actualiza distribuição de α a cada UPDATE_FREQ iterações ──────
        fallback_sol = sol if fallback_sol is None else fallback_sol
        iter_count += 1
        if iter_count % _UPDATE_FREQ == 0 and best_cost < float('inf'):
            alpha_probs = _update_alpha_probs(
                alpha_count, alpha_cost_sum, best_cost
            )

    # Fallback de segurança: budget expirou antes da primeira iteração completa
    if best is None:
        if fallback_feasible is not None:
            best = fallback_feasible
        else:
            best = fallback_sol if fallback_sol is not None else _vnd(
                _randomized_clarke_wright(problem, savings_list, 0.2, rng)
            )

    # ── Garantir viabilidade: consolidar se necessário ───────────────────────
    result_sol = best
    if not result_sol.is_feasible() and problem.min_vehicles is not None:
        from algorithms.constructive.construction import ensure_feasible_routes
        result_sol = ensure_feasible_routes(result_sol, problem)

    return result_sol
