"""
Simulated Annealing (SA) para o Capacitated Vehicle Routing Problem (CVRP).

Design
------
* Cópia leve (_light_copy): evita deepcopy — copia apenas as listas internas.
* Custo penalizado: custo real + penalidade por veículo extra (restrição k).
  Permite que o SA navegue em zonas inviáveis para tentar fundir rotas.
* Movimentos aleatórios com delta O(1) (2-Opt, Shift, Swap, 2-Opt*).
  Os movimentos são aplicados in-place; só se copia a solução ao actualizar o best.
* Pesos adaptativos: favorece Shift quando há rotas a mais (excesso de k).
* Paragem antecipada ao atingir o óptimo conhecido.
"""
import math
import random
from typing import Optional, Tuple, List

from parser import ProblemInstance
from solution import Solution
from objective import get_total_cost


# ---------------------------------------------------------------------------
# Utilitários internos
# ---------------------------------------------------------------------------

def _light_copy(sol: Solution) -> Solution:
    """
    Cria uma cópia leve da solução sem recorrer a deepcopy.

    Apenas ``routes`` (lista de listas) e ``route_demands`` são copiados;
    ``problem`` é referência partilhada (objecto imutável).
    """
    new_sol = object.__new__(Solution)
    new_sol.problem = sol.problem
    new_sol.routes = [r[:] for r in sol.routes]
    new_sol.route_demands = sol.route_demands[:]
    return new_sol


def _penalized_cost(sol: Solution, penalty: int) -> int:
    """
    Custo total com penalidade por excesso de veículos.

    ``P(sol) = cost(sol) + max(0, len(routes) - k) * penalty``
    """
    base = get_total_cost(sol.routes, sol.problem)
    k = sol.problem.min_vehicles
    if k is not None:
        excess = max(0, len(sol.routes) - k)
        return base + excess * penalty
    return base


# ---------------------------------------------------------------------------
# Movimentos aleatórios: retornam (delta_penalizado, move_descriptor) ou
# (None, None) quando nenhum movimento viável foi encontrado.
# ---------------------------------------------------------------------------

def _random_2opt(
    sol: Solution, dist: List[List[int]]
) -> Tuple[Optional[int], Optional[tuple]]:
    """Selecciona aleatoriamente uma inversão de segmento intra-rota (2-Opt)."""
    eligible = [idx for idx, r in enumerate(sol.routes) if len(r) >= 2]
    if not eligible:
        return None, None

    r_idx = random.choice(eligible)
    route = sol.routes[r_idx]
    n = len(route)

    i = random.randint(0, n - 2)
    j = random.randint(i + 1, n - 1)

    a = route[i - 1] if i > 0 else 0
    b = route[i]
    c = route[j]
    d = route[j + 1] if j < n - 1 else 0

    delta = (dist[a][c] + dist[b][d]) - (dist[a][b] + dist[c][d])
    return delta, ('2opt', r_idx, i, j)


def _random_shift(
    sol: Solution, dist: List[List[int]], penalty: int
) -> Tuple[Optional[int], Optional[tuple]]:
    """Desloca um cliente aleatório para uma posição aleatória noutra rota (Shift)."""
    if len(sol.routes) < 2:
        return None, None

    problem = sol.problem
    r_from = random.randrange(len(sol.routes))
    route_from = sol.routes[r_from]
    pos_from = random.randrange(len(route_from))
    c = route_from[pos_from]
    demand_c = problem.demands[c]

    valid_to = [
        i for i in range(len(sol.routes))
        if i != r_from and sol.route_demands[i] + demand_c <= problem.capacity
    ]
    if not valid_to:
        return None, None

    r_to = random.choice(valid_to)
    route_to = sol.routes[r_to]
    pos_to = random.randint(0, len(route_to))

    n_from = len(route_from)
    prev_from = route_from[pos_from - 1] if pos_from > 0 else 0
    next_from = route_from[pos_from + 1] if pos_from < n_from - 1 else 0
    delta_remove = dist[prev_from][next_from] - dist[prev_from][c] - dist[c][next_from]

    n_to = len(route_to)
    prev_to = route_to[pos_to - 1] if pos_to > 0 else 0
    next_to = route_to[pos_to] if pos_to < n_to else 0
    delta_insert = dist[prev_to][c] + dist[c][next_to] - dist[prev_to][next_to]

    delta_cost = delta_remove + delta_insert

    k = problem.min_vehicles
    delta_penalty = 0
    if k is not None and n_from == 1 and len(sol.routes) > k:
        delta_penalty = -penalty

    return delta_cost + delta_penalty, ('shift', r_from, pos_from, r_to, pos_to)


def _random_swap(
    sol: Solution, dist: List[List[int]]
) -> Tuple[Optional[int], Optional[tuple]]:
    """Troca dois clientes aleatórios de rotas distintas (Swap 1,1)."""
    if len(sol.routes) < 2:
        return None, None

    problem = sol.problem
    r1 = random.randrange(len(sol.routes))
    r2 = random.randrange(len(sol.routes))
    if r1 == r2:
        return None, None

    route1, route2 = sol.routes[r1], sol.routes[r2]
    p1 = random.randrange(len(route1))
    p2 = random.randrange(len(route2))
    c1, c2 = route1[p1], route2[p2]

    new_d1 = sol.route_demands[r1] - problem.demands[c1] + problem.demands[c2]
    new_d2 = sol.route_demands[r2] - problem.demands[c2] + problem.demands[c1]
    if new_d1 > problem.capacity or new_d2 > problem.capacity:
        return None, None

    n1, n2 = len(route1), len(route2)
    prev1 = route1[p1 - 1] if p1 > 0 else 0
    next1 = route1[p1 + 1] if p1 < n1 - 1 else 0
    delta1 = dist[prev1][c2] + dist[c2][next1] - dist[prev1][c1] - dist[c1][next1]

    prev2 = route2[p2 - 1] if p2 > 0 else 0
    next2 = route2[p2 + 1] if p2 < n2 - 1 else 0
    delta2 = dist[prev2][c1] + dist[c1][next2] - dist[prev2][c2] - dist[c2][next2]

    return delta1 + delta2, ('swap', r1, p1, r2, p2)


def _random_2opt_star(
    sol: Solution, dist: List[List[int]], penalty: int
) -> Tuple[Optional[int], Optional[tuple]]:
    """Troca os sufixos de dois pares de rotas aleatórios (2-Opt*)."""
    if len(sol.routes) < 2:
        return None, None

    problem = sol.problem
    r1 = random.randrange(len(sol.routes))
    r2 = random.randrange(len(sol.routes))
    if r1 == r2:
        return None, None

    route1, route2 = sol.routes[r1], sol.routes[r2]
    n1, n2 = len(route1), len(route2)
    cut1 = random.randrange(n1)
    cut2 = random.randrange(n2)

    sd1 = sum(problem.demands[c] for c in route1[cut1 + 1:])
    sd2 = sum(problem.demands[c] for c in route2[cut2 + 1:])

    if sol.route_demands[r1] - sd1 + sd2 > problem.capacity:
        return None, None
    if sol.route_demands[r2] - sd2 + sd1 > problem.capacity:
        return None, None

    a = route1[cut1]
    b = route1[cut1 + 1] if cut1 + 1 < n1 else 0
    c = route2[cut2]
    d = route2[cut2 + 1] if cut2 + 1 < n2 else 0

    delta = (dist[a][d] + dist[c][b]) - (dist[a][b] + dist[c][d])
    return delta, ('2opt_star', r1, cut1, r2, cut2)


# ---------------------------------------------------------------------------
# Selecção adaptativa de operador
# ---------------------------------------------------------------------------

def _generate_neighbor(
    sol: Solution, dist: List[List[int]], penalty: int
) -> Tuple[Optional[int], Optional[tuple]]:
    """
    Selecciona aleatoriamente um operador e retorna (delta, move).

    Quando há rotas a mais (excess > 0), o Shift recebe peso extra (60 %)
    para maximizar as hipóteses de eliminar uma rota.
    """
    k = sol.problem.min_vehicles
    excess = (len(sol.routes) - k) if (k is not None) else 0

    if excess > 0:
        r = random.randint(0, 99)
        if r < 20:
            return _random_2opt(sol, dist)
        elif r < 80:
            return _random_shift(sol, dist, penalty)
        elif r < 90:
            return _random_swap(sol, dist)
        else:
            return _random_2opt_star(sol, dist, penalty)
    else:
        op = random.randint(0, 3)
        if op == 0:
            return _random_2opt(sol, dist)
        elif op == 1:
            return _random_shift(sol, dist, penalty)
        elif op == 2:
            return _random_swap(sol, dist)
        else:
            return _random_2opt_star(sol, dist, penalty)


# ---------------------------------------------------------------------------
# Aplicação de movimentos in-place
# ---------------------------------------------------------------------------

def _apply_move(sol: Solution, move: tuple) -> None:
    """Aplica o movimento descrito pela tupla ``move`` à solução in-place."""
    kind = move[0]

    if kind == '2opt':
        _, r_idx, i, j = move
        sol.routes[r_idx][i:j + 1] = sol.routes[r_idx][i:j + 1][::-1]

    elif kind == 'shift':
        _, r_from, pos_from, r_to, pos_to = move
        problem = sol.problem
        c = sol.routes[r_from][pos_from]
        demand_c = problem.demands[c]

        sol.routes[r_to].insert(pos_to, c)
        del sol.routes[r_from][pos_from]
        sol.route_demands[r_from] -= demand_c
        sol.route_demands[r_to] += demand_c

        if not sol.routes[r_from]:
            del sol.routes[r_from]
            del sol.route_demands[r_from]

    elif kind == 'swap':
        _, r1, p1, r2, p2 = move
        problem = sol.problem
        c1, c2 = sol.routes[r1][p1], sol.routes[r2][p2]
        sol.routes[r1][p1] = c2
        sol.routes[r2][p2] = c1
        sol.route_demands[r1] += problem.demands[c2] - problem.demands[c1]
        sol.route_demands[r2] += problem.demands[c1] - problem.demands[c2]

    elif kind == '2opt_star':
        _, r1, cut1, r2, cut2 = move
        problem = sol.problem
        route1, route2 = sol.routes[r1], sol.routes[r2]
        suffix1 = route1[cut1 + 1:]
        suffix2 = route2[cut2 + 1:]
        sd1 = sum(problem.demands[c] for c in suffix1)
        sd2 = sum(problem.demands[c] for c in suffix2)
        sol.routes[r1] = route1[:cut1 + 1] + suffix2
        sol.routes[r2] = route2[:cut2 + 1] + suffix1
        sol.route_demands[r1] += sd2 - sd1
        sol.route_demands[r2] += sd1 - sd2

        new_routes, new_demands = [], []
        for r, d in zip(sol.routes, sol.route_demands):
            if r:
                new_routes.append(r)
                new_demands.append(d)
        sol.routes = new_routes
        sol.route_demands = new_demands





# ---------------------------------------------------------------------------
# Simulated Annealing principal
# ---------------------------------------------------------------------------

def run_simulated_annealing(
    initial_sol: Solution,
    alpha: float = 0.9998,
    T_min: float = 1.0,
    max_iter: int = 100_000,
    no_improve_limit: int = 10_000,
    accept_prob: float = 0.50,
    worsening_pct: float = 0.05,
) -> Solution:
    """
    Refina uma solução do CVRP via Simulated Annealing com custo penalizado.

    Temperatura inicial: T0 = -(worsening_pct * cost0) / ln(accept_prob)
    Resfriamento geométrico: T = T * alpha
    Parada: T < T_min  ou  iter_no_improve >= no_improve_limit  ou  cost == optimal
    """
    problem = initial_sol.problem
    dist = problem.dist_matrix

    k = problem.min_vehicles
    cost0 = get_total_cost(initial_sol.routes, problem)
    if k and k > 0:
        penalty = max(1, int(cost0 / k * 2))
    else:
        penalty = cost0

    worsening_ref = worsening_pct * cost0
    T = -worsening_ref / math.log(accept_prob) if 0 < accept_prob < 1 else worsening_ref / math.log(2)

    current = _light_copy(initial_sol)
    current_pcost = _penalized_cost(current, penalty)

    if initial_sol.is_feasible():
        best_sol = _light_copy(initial_sol)
        best_cost = cost0
    else:
        best_sol = None
        best_cost = float('inf')

    if (
        best_sol is not None
        and problem.optimal_value is not None
        and best_cost == problem.optimal_value
    ):
        return best_sol

    iter_no_improve = 0

    for _ in range(max_iter):
        if T < T_min or iter_no_improve >= no_improve_limit:
            break

        delta, move = _generate_neighbor(current, dist, penalty)

        if move is not None and (delta <= 0 or random.random() < math.exp(-delta / T)):
            _apply_move(current, move)
            current_pcost += delta

            if current.is_feasible():
                true_cost = get_total_cost(current.routes, problem)
                if true_cost < best_cost:
                    best_sol = _light_copy(current)
                    best_cost = true_cost
                    iter_no_improve = 0

                    if problem.optimal_value is not None and best_cost == problem.optimal_value:
                        T *= alpha
                        break
                else:
                    iter_no_improve += 1
            else:
                iter_no_improve += 1

        T *= alpha

    return best_sol if best_sol is not None else initial_sol


if __name__ == "__main__":
    import os
    from parser import read_vrp_instance
    from construction import clarke_wright_lambda
    from local_search import run_2opt, run_shift, run_swap, run_2opt_star

    test_path = "../instances/A/A-n32-k5.vrp"
    if os.path.exists(test_path):
        problem = read_vrp_instance(test_path)

        sol = clarke_wright_lambda(problem, lam=1.0)
        sol = run_2opt(sol)
        sol = run_shift(sol)
        sol = run_swap(sol)
        sol = run_2opt_star(sol)
        sol = run_2opt(sol)
        print(f"Antes do SA: custo={sol.total_cost}, rotas={len(sol.routes)}, viável={sol.is_feasible()}")

        sol_sa = run_simulated_annealing(sol)
        print(f"Após  o SA: custo={sol_sa.total_cost}, rotas={len(sol_sa.routes)}, viável={sol_sa.is_feasible()}")
        print(f"Ótimo conhecido: {problem.optimal_value}")
    else:
        print("Instância não encontrada.")