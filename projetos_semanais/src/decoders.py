"""
Decodificadores de representação para o CVRP.

Este módulo centraliza a lógica de conversão entre representações de solução,
eliminando duplicação entre GA (Giant Tour por permutação) e BRKGA (Giant Tour
por random-keys). Ambos usam a mesma DP de Split — este é o único lugar onde
ela vive.

Responsabilidades
-----------------
* ``route_toll``            — pedágio por rota usado pelo Split (cache por instância).
* ``split_prins``           — DP de Split de Prins (2004): Giant Tour → rotas viáveis.
* ``giant_tour_to_solution``— wrapper público: tour (lista de clientes) → Solution.
* ``solution_to_tour``      — inverso: concatena rotas em Giant Tour sem depósito.
* ``random_keys_to_tour``   — converte vetor de random-keys (BRKGA) em Giant Tour.
* ``solution_to_keys``      — Lamarckian update: Solution → random-keys preservando ordem.

Uso típico
----------
GA::

    from decoders import giant_tour_to_solution, solution_to_tour
    sol = giant_tour_to_solution(chromosome, problem)

BRKGA::

    from decoders import random_keys_to_tour, giant_tour_to_solution, solution_to_keys
    tour = random_keys_to_tour(keys)
    sol  = giant_tour_to_solution(tour, problem)
    keys = solution_to_keys(sol, n_clients, rng)

ILS / VNS / GRASP::

    from decoders import giant_tour_to_solution, solution_to_tour
    tour = solution_to_tour(sol)
    # ... perturbar tour ...
    sol  = giant_tour_to_solution(tour, problem)
"""
from __future__ import annotations

import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

import math
from typing import List

import numpy as np

from parser import ProblemInstance
from solution import Solution


# ---------------------------------------------------------------------------
# Pedágio por rota (cache no objeto problem)
# ---------------------------------------------------------------------------

def route_toll(problem: ProblemInstance) -> float:
    """
    Retorna o pedágio por nova rota usado pelo Split de Prins.

    Valor = 50% da distância média depósito→cliente. Desencoraja que o Split
    fragmente a solução em mais rotas do que o necessário, alinhando a DP com
    a penalidade adaptativa da função de fitness dos motores GA/BRKGA.

    Cacheado no objeto ``problem`` para evitar recálculo (O(N) na primeira
    chamada, O(1) nas seguintes).

    Parameters
    ----------
    problem : ProblemInstance
        Instância do problema.

    Returns
    -------
    float
        Pedágio por rota.
    """
    if hasattr(problem, "_cached_route_toll"):
        return problem._cached_route_toll
    n = problem.dimension
    avg = sum([problem.dist_matrix[0][c] for c in range(1, n)]) / (n - 1)
    problem._cached_route_toll = avg * 0.5
    return problem._cached_route_toll


# ---------------------------------------------------------------------------
# Split de Prins (2004)
# ---------------------------------------------------------------------------

def split_prins(tour: List[int], problem: ProblemInstance) -> Solution:
    """
    Particiona um Giant Tour em rotas viáveis via programação dinâmica.

    Implementa o algoritmo de Split de Prins (2004): dado um tour de N clientes
    (sem o depósito), encontra a partição de menor custo que respeita a
    restrição de capacidade de cada veículo.

    Complexidade: O(N²) no pior caso; na prática O(N·k) onde k é o número
    médio de clientes por rota.

    Parameters
    ----------
    tour : List[int]
        Giant Tour — lista de índices de clientes (1 a N-1) na ordem de visita,
        sem incluir o depósito (nó 0).
    problem : ProblemInstance
        Instância do problema com matriz de distâncias, demandas e capacidade.

    Returns
    -------
    Solution
        Solução viável com rotas construídas pelo backtracking da DP.

    Notes
    -----
    O pedágio ``route_toll(problem)`` é somado ao custo da primeira aresta de
    cada rota para desincentivar fragmentação excessiva (mesmo valor usado em
    GA e BRKGA antes da extração deste módulo).
    """
    n_clients = len(tour)
    dist = problem.dist_matrix
    demands = problem.demands
    cap = problem.capacity
    toll = route_toll(problem)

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

    # Backtracking para reconstruir as rotas
    routes: List[List[int]] = []
    route_demands: List[int] = []
    curr = n_clients
    while curr > 0:
        prev = P[curr]
        if prev == -1:
            # Fallback: se DP não encontrou solução viável, deixa clients unvisited
            # (serão penalizados via get_penalized_cost, não violam capacidade)
            # Inicia do cliente mais próximo do final
            prev = 0
        
        segment = tour[prev:curr]
        segment_demand = sum([demands[c] for c in segment])
        
        # ✅ NOVO: Validar capacidade antes de adicionar segment
        if segment_demand <= problem.capacity:
            routes.append(segment)
            route_demands.append(segment_demand)
        # else: segment fica unvisited (penalidade aplicada em get_penalized_cost)
        
        curr = prev

    routes.reverse()
    route_demands.reverse()

    sol = Solution(problem)
    sol.routes = routes
    sol.route_demands = route_demands
    return sol


# ---------------------------------------------------------------------------
# Conversões Giant Tour ↔ Solution
# ---------------------------------------------------------------------------

def giant_tour_to_solution(tour: List[int], problem: ProblemInstance) -> Solution:
    """
    Converte um Giant Tour em Solution via Split de Prins.

    Wrapper público de ``split_prins`` para uso nos motores GA e BRKGA.

    Parameters
    ----------
    tour : List[int]
        Giant Tour (lista de clientes sem o depósito).
    problem : ProblemInstance
        Instância do problema.

    Returns
    -------
    Solution
        Solução decodificada.
    """
    return split_prins(tour, problem)


def solution_to_tour(solution: Solution) -> List[int]:
    """
    Extrai o Giant Tour de uma Solution concatenando todas as rotas.

    Inverso de ``giant_tour_to_solution`` no sentido estrutural:
    o tour resultante pode ser re-decodificado via Split, mas não
    necessariamente reproduz as mesmas rotas (depende do pedágio).

    Usado por: GA (Lamarckian update), ILS (Double-Bridge), VNS.

    Parameters
    ----------
    solution : Solution
        Solução cujas rotas serão linearizadas.

    Returns
    -------
    List[int]
        Lista de clientes na ordem de visita (sem depósito).
    """
    tour: List[int] = []
    for route in solution.routes:
        tour.extend(route)
    return tour


# ---------------------------------------------------------------------------
# Random-keys (BRKGA)
# ---------------------------------------------------------------------------

def random_keys_to_tour(keys: np.ndarray) -> List[int]:
    """
    Converte um vetor de random-keys em Giant Tour.

    O argsort crescente dos keys define a prioridade de visita dos clientes.
    Clientes indexados 1..len(keys) (depósito = 0 não aparece).

    Parameters
    ----------
    keys : np.ndarray
        Array float64 de tamanho n_clients = N-1, valores em [0, 1).

    Returns
    -------
    List[int]
        Giant Tour com clientes indexados de 1 a n_clients.
    """
    return (np.argsort(keys) + 1).tolist()


def solution_to_keys(
    solution: Solution,
    n_clients: int,
    rng: np.random.Generator,
) -> np.ndarray:
    """
    Codifica uma Solution como random-keys preservando a ordem de visita.

    Técnica: distribui keys em [0, 1) na ordem do Giant Tour com jitter
    para garantir unicidade e introduzir diversidade mínima entre irmãos.

    Usado pelo update Lamarckiano do BRKGA: após a LS melhorar um indivíduo
    elite, seus keys são recalculados para refletir a nova estrutura de rota,
    permitindo que o crossover herde a topologia melhorada.

    Parameters
    ----------
    solution : Solution
        Solução pós-busca-local.
    n_clients : int
        Número de clientes (= problem.dimension - 1).
    rng : np.random.Generator
        Gerador NumPy para o jitter (reprodutível com seed).

    Returns
    -------
    np.ndarray
        Array float64 de tamanho n_clients com keys em [0, 1).
    """
    tour = solution_to_tour(solution)
    keys = np.empty(n_clients, dtype=np.float64)
    for rank, client in enumerate(tour):
        keys[client - 1] = (rank + rng.random() * 0.5) / n_clients
    return np.clip(keys, 0.0, 1.0 - 1e-10)
