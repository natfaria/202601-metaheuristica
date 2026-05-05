"""
BRKGA – Biased Random-Key Genetic Algorithm para o CVRP.

Referências
-----------
* Gonçalves & Resende (2011) – Biased random-key genetic algorithms for
  combinatorial optimization. J. Heuristics 17(5):487–525.
* Vidal et al. (2022) – Hybrid genetic search for the CVRP: Open-source
  implementation and SWAP* neighborhood. Computers & OR 140:105643.
* Nazari et al. práticas de implementação de BRKGA para roteamento:
  população ≥ 5·N, elite ≤ 25 %, mutantes ~10-15 %, p_elite ≈ 0.70.

Representação
-------------
Cada indivíduo é um array NumPy de floats em [0, 1) de tamanho (N-1),
onde N = problem.dimension. O índice i do array representa o cliente i+1.
O argsort do array define o Giant Tour (sequência de clientes por visita).

Decodificador
-------------
Giant Tour → Split de Prins (2004) com pedágio por rota.
Idêntico ao decode_chromosome do GA, mas aplicado em random keys.

Dinâmica
--------
Cada geração:
  1. Avalia toda a população (decode + Split).
  2. Ordena por fitness crescente.
  3. Elite (p_elite × pop_size) é mantida intacta.
  4. Local search leve (shift + 2-opt/1 passe) aplicada APENAS na elite.
  5. Mutantes (p_mutant × pop_size) = random keys puros.
  6. Filhos = crossover uniforme parametrizado entre (elite, não-elite):
     gene_filho[i] = elite[i] se rand < p_inherit_elite, senão não-elite[i].

Integração Memética
-------------------
Busca local aplicada apenas nos indivíduos que comporão a elite, evitando
o gargalo de aplicar LS em toda a população a cada geração.
"""
from __future__ import annotations

import math
import time
from typing import List, Optional, Tuple

import numpy as np

from local_search import run_2opt, run_shift, run_2opt_star, run_swap, run_or_opt
from objective import get_total_cost
from parser import ProblemInstance
from solution import Solution

# ---------------------------------------------------------------------------
# Tipos auxiliares
# ---------------------------------------------------------------------------
Individual = np.ndarray   # shape (n_clients,), dtype float64, valores em [0, 1)
Population = List[Individual]


# ---------------------------------------------------------------------------
# Pedágio por rota (cache no objeto problem — mesmo padrão do GA)
# ---------------------------------------------------------------------------

def _route_toll(problem: ProblemInstance) -> float:
    """50% da distância média depósito→cliente. Desencoraja fragmentação."""
    if hasattr(problem, "_cached_route_toll"):
        return problem._cached_route_toll
    n = problem.dimension
    avg = sum(problem.dist_matrix[0][c] for c in range(1, n)) / (n - 1)
    problem._cached_route_toll = avg * 0.5
    return problem._cached_route_toll


# ---------------------------------------------------------------------------
# Decodificador: random keys → Giant Tour → Split → Solution
# ---------------------------------------------------------------------------

def _decode(keys: Individual, problem: ProblemInstance) -> Solution:
    """
    Converte um vetor de random keys em Solution via Giant Tour + Split.

    Giant Tour: argsort dos keys (ordem crescente de key define prioridade
    de visita), clientes indexados 1..N-1.

    Split de Prins (2004):
      DP sobre o Giant Tour que particiona em rotas sem violar capacidade.
      V[0] = 0; V[j+1] = min_i ( V[i] + custo_rota(i..j) ) s.t. demand ≤ Q.
    """
    n_clients = problem.dimension - 1
    # Giant Tour: clientes 1..n ordenados pelo key crescente
    tour: List[int] = (np.argsort(keys) + 1).tolist()

    dist = problem.dist_matrix
    demands = problem.demands
    cap = problem.capacity
    toll = _route_toll(problem)

    V = [math.inf] * (n_clients + 1)
    V[0] = 0.0
    P = [-1] * (n_clients + 1)

    for i in range(n_clients):
        demand = 0
        cost = 0.0
        for j in range(i, n_clients):
            c = tour[j]
            demand += demands[c]
            if demand > cap:
                break
            if j == i:
                cost = dist[0][c] + dist[c][0] + toll
            else:
                prev_c = tour[j - 1]
                cost = cost - dist[prev_c][0] + dist[prev_c][c] + dist[c][0]
            new_v = V[i] + cost
            if new_v < V[j + 1]:
                V[j + 1] = new_v
                P[j + 1] = i

    # Reconstrução das rotas pelo back-tracking do Split
    routes: List[List[int]] = []
    route_demands: List[int] = []
    curr = n_clients
    while curr > 0:
        prev = P[curr]
        if prev == -1:
            # Fallback: coloca tudo em rota única (infactível pode ocorrer se
            # a instância tiver demanda unitária > capacidade, o que não acontece)
            prev = 0
        segment = tour[prev:curr]
        routes.append(segment)
        route_demands.append(sum(demands[c] for c in segment))
        curr = prev

    routes.reverse()
    route_demands.reverse()

    sol = Solution(problem)
    sol.routes = routes
    sol.route_demands = route_demands
    return sol


# ---------------------------------------------------------------------------
# Fitness penalizado
# ---------------------------------------------------------------------------

def _fitness(sol: Solution) -> float:
    """
    fitness = custo_total + α·avg_route_cost·n_rotas_extras

    Penalidade adaptativa (α=2): permite que soluções com k+1 rotas de boa
    qualidade permaneçam competitivas, mantendo diversidade na população.
    """
    problem = sol.problem
    k = problem.min_vehicles or 0
    cost = get_total_cost(sol.routes, problem)
    n_extra = max(0, len(sol.routes) - k)
    if n_extra > 0:
        avg = cost / len(sol.routes)
        return cost + 2.0 * avg * n_extra
    return float(cost)


# ---------------------------------------------------------------------------
# Crossover Uniforme Parametrizado (BRKGA)
# ---------------------------------------------------------------------------

def _parameterized_uniform_crossover(
    elite: Individual,
    non_elite: Individual,
    p_elite: float,
    rng: np.random.Generator,
) -> Individual:
    """
    Para cada gene do filho, escolhe o gene do pai elite com probabilidade
    p_elite; do pai não-elite com (1 - p_elite).

    Operação vetorizada via NumPy: O(n_clients) sem loop Python.
    """
    mask = rng.random(len(elite)) < p_elite
    return np.where(mask, elite, non_elite)


# ---------------------------------------------------------------------------
# Conversão inversa: Solution → random keys (Lamarckian update)
# ---------------------------------------------------------------------------

def _solution_to_keys(
    sol: Solution,
    n_clients: int,
    rng: np.random.Generator,
) -> Individual:
    """
    Codifica uma Solution como random keys preservando a ordem de visita.

    Técnica: distribui keys em [0,1) na ordem do Giant Tour (concatenação
    das rotas), com pequeno jitter para garantir que argsort seja estável
    e para introduzir diversidade mínima entre indivíduos irmãos.

    Este passo é essencial para a evolução Lamarckiana: após a LS melhorar
    a solução de um indivíduo elite, seus keys são atualizados para refletir
    a estrutura de rota melhorada — o crossover subsequente então herda essa
    estrutura aprimorada, não o estado original antes da LS.
    """
    tour: List[int] = []
    for route in sol.routes:
        tour.extend(route)

    keys = np.empty(n_clients, dtype=np.float64)
    for rank, client in enumerate(tour):
        # Base: rank/(n_clients) + jitter em [0, 0.5/n_clients) para unicidade
        keys[client - 1] = (rank + rng.random() * 0.5) / n_clients

    return np.clip(keys, 0.0, 1.0 - 1e-10)


# ---------------------------------------------------------------------------
# Busca local leve (elites)
# ---------------------------------------------------------------------------

def _local_search_elite(sol: Solution) -> Tuple[Solution, float]:
    """
    Shift + 2-Opt com 1 passe aplicado à solução.
    Retorna (solução_refinada, fitness).
    """
    sol = run_shift(sol)
    sol = run_2opt(sol, max_passes=1)
    return sol, _fitness(sol)


# ---------------------------------------------------------------------------
# Motor principal
# ---------------------------------------------------------------------------

def run_brkga(
    problem: ProblemInstance,
    sol_inicial: Optional[Solution] = None,
    pop_size: Optional[int] = None,
    p_elite: float = 0.20,
    p_mutant: float = 0.15,
    p_inherit_elite: float = 0.70,
    time_limit: Optional[float] = None,
    seed: Optional[int] = None,
) -> Solution:
    """
    Executa o BRKGA para o CVRP em duas fases:

    **Fase 1 – Evolução pura (75% do budget):**
    Sem busca local no laço. Pop grande → muitas gerações → diversidade.
    Apenas decode + Split + fitness a cada geração. O crossover BRKGA
    acumula boas sub-sequências do Giant Tour ao longo das gerações.

    **Fase 2 – LS agressiva (25% do budget):**
    Aplica shift → swap → 2-opt → 2-opt* nos melhores indivíduos da
    população final. Múltiplos candidatos são polidos para escapar de
    diferentes ótimos locais.

    Esta divisão é alinhada com a literatura (Linfati et al. 2022; Vidal 2022):
    para CVRP em Python, LS domina o tempo de CPU, então é mais eficiente
    concentrá-la ao final sobre as melhores soluções encontradas pela evolução.

    Parameters
    ----------
    problem : ProblemInstance
        Instância do CVRP.
    sol_inicial : Solution, optional
        Solução de seeding (Clarke & Wright). Se None, usa permutação aleatória.
    pop_size : int, optional
        Tamanho da população. Se None, calibrado como min(150, max(40, 5·N)).
    p_elite : float
        Fração da população mantida como elite (default 0.20).
    p_mutant : float
        Fração da nova população composta por mutantes (default 0.15).
    p_inherit_elite : float
        Probabilidade de herdar gene do pai elite no crossover (default 0.70).
    seed : int, optional
        Semente RNG para reprodutibilidade.

    Returns
    -------
    Solution
        Melhor solução viável encontrada dentro do budget de tempo (N segundos).
    """
    t_start = time.time()
    if time_limit is None:
        time_limit = float(problem.dimension)  # DIMACS: 1 s por nó

    rng = np.random.default_rng(seed)
    n_clients = problem.dimension - 1

    # ── Divisão do budget: 75% evolução, 25% LS final ───────────────────────
    # Para N≤40, reserva pelo menos 8s para LS; para N grandes, 25% é suficiente.
    budget_ls   = max(8.0, time_limit * 0.25)
    budget_evol = time_limit - budget_ls

    # ── Calibração da população ──────────────────────────────────────────────
    # Sem LS no loop, decode é rápido (O(N²) Python ≈ 0.5ms para N=32).
    # Pop grande → mais diversidade → evolução mais eficaz.
    if pop_size is None:
        pop_size = min(150, max(40, 5 * n_clients))

    n_elite     = max(2, int(p_elite  * pop_size))
    n_mutant    = max(1, int(p_mutant * pop_size))
    n_crossover = pop_size - n_elite - n_mutant

    # Estagnação: reinicia não-elite após N//3 gerações sem melhoria
    stagnation_limit = max(8, n_clients // 3)
    stagnation_count = 0

    # ── Inicialização da população ──────────────────────────────────────────
    population: Population = []

    if sol_inicial is not None:
        # Indivíduo 0: seeding com C&W (preserva ordem de visita)
        tour_cw: List[int] = []
        for route in sol_inicial.routes:
            tour_cw.extend(route)
        seed_keys = np.empty(n_clients, dtype=np.float64)
        for rank, client in enumerate(tour_cw):
            seed_keys[client - 1] = (rank + 0.5 * rng.random()) / n_clients
        population.append(np.clip(seed_keys, 0.0, 1.0 - 1e-10))
    else:
        population.append(rng.random(n_clients))

    # Demais: random keys puros
    for _ in range(pop_size - 1):
        population.append(rng.random(n_clients))

    # ── Melhor solução global (inicializada com C&W se disponível) ───────────
    best_sol: Optional[Solution] = sol_inicial
    best_fit: float = _fitness(sol_inicial) if sol_inicial is not None else float("inf")
    _prev_best_fit = best_fit

    # ── Fase 1: Evolução pura ────────────────────────────────────────────────
    while time.time() - t_start < budget_evol:

        # Decodifica e avalia toda a população (sem LS)
        fitnesses: List[float] = []
        for ind in population:
            sol = _decode(ind, problem)
            fitnesses.append(_fitness(sol))

        # Ordena por fitness crescente
        order = sorted(range(pop_size), key=lambda i: fitnesses[i])
        population = [population[i] for i in order]
        fitnesses  = [fitnesses[i]  for i in order]

        # Rastreia melhor solução (decodifica apenas o melhor indivíduo)
        if fitnesses[0] < best_fit:
            best_fit = fitnesses[0]
            best_sol = _decode(population[0], problem)

        # Detecção de estagnação → injeção de diversidade
        if best_fit < _prev_best_fit:
            _prev_best_fit  = best_fit
            stagnation_count = 0
        else:
            stagnation_count += 1

        if stagnation_count >= stagnation_limit:
            # Reinicia não-elite com keys aleatórios; mantém elite intacta
            for i in range(n_elite, pop_size):
                population[i] = rng.random(n_clients)
            stagnation_count = 0

        # Construção da nova geração
        new_pop: Population = []

        # Elite intacta
        for i in range(n_elite):
            new_pop.append(population[i].copy())

        # Mutantes: diversidade pura
        for _ in range(n_mutant):
            new_pop.append(rng.random(n_clients))

        # Filhos: crossover uniforme parametrizado (vetorizado)
        elite_arr = population[:n_elite]
        non_elite = population[n_elite:]
        n_ne = len(non_elite)

        e_idxs  = rng.integers(0, n_elite, size=n_crossover)
        ne_idxs = rng.integers(0, n_ne,    size=n_crossover)
        masks   = rng.random((n_crossover, n_clients)) < p_inherit_elite

        for ci in range(n_crossover):
            child = np.where(masks[ci], elite_arr[e_idxs[ci]], non_elite[ne_idxs[ci]])
            new_pop.append(child)

        population = new_pop

    # ── Fase 2: LS agressiva nos melhores candidatos ─────────────────────────
    # Decodifica os n_elite melhores indivíduos da última geração
    # e aplica shift → swap → 2-opt → 2-opt* em cada um.
    # Roda candidatos em ordem de fitness até esgotar o budget.

    # Reordena a última geração antes de decodificar candidatos
    last_fits = []
    for ind in population:
        sol = _decode(ind, problem)
        last_fits.append((_fitness(sol), sol))
    last_fits.sort(key=lambda x: x[0])

    best_sol_cost = get_total_cost(best_sol.routes, problem) if best_sol else float("inf")

    for _, cand_sol in last_fits[:n_elite]:
        if time.time() - t_start >= time_limit:
            break
        # LS completa: shift → swap → 2-opt → 2-opt*
        s = run_shift(cand_sol)
        if time.time() - t_start < time_limit:
            s = run_swap(s)
        if time.time() - t_start < time_limit:
            s = run_2opt(s)
        if time.time() - t_start < time_limit:
            s = run_2opt_star(s)
        if s.is_feasible():
            c = get_total_cost(s.routes, problem)
            if c < best_sol_cost:
                best_sol_cost = c
                best_sol = s

    # ── Fallback: garante retorno de solução viável ──────────────────────────
    if best_sol is None or not best_sol.is_feasible():
        best_sol = _decode(population[0], problem)

    return best_sol
