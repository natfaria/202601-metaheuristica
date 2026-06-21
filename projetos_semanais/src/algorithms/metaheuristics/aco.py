"""
Motor de Colônia de Formigas (ACO - Ant Colony Optimization) para o CVRP.

Implementa ACO com:
  - Feromônio em arestas (reforço das boas rotas)
  - Construção gulosa baseada em heurística + feromônio
  - Evaporação e depósito de feromônio adaptativo
  - Best-fit para seleção de clientes
"""
from __future__ import annotations

import copy
import math
import random
import time
from typing import List, Optional, Tuple

import numpy as np

from local_search.local_search import run_2opt
from core.parser import ProblemInstance
from core.solution import Solution


# ─── Classe para gerenciar Feromônio ──────────────────────────────────────────

class PheromoneMat:
    """
    Matriz de feromônio para ACO em CVRP.
    
    Armazena concentração de feromônio em cada aresta (i, j).
    Implementa evaporação e depósito com saturação.
    """
    
    def __init__(self, dimension: int, initial_value: float = 1.0):
        self.n = dimension
        self.pheromone = [[initial_value for _ in range(dimension)] for _ in range(dimension)]
        self.min_pheromone = 0.01
        self.max_pheromone = 100.0
    
    def get(self, i: int, j: int) -> float:
        """Retorna concentração de feromônio entre i e j."""
        return self.pheromone[i][j]
    
    def deposit(self, i: int, j: int, amount: float) -> None:
        """Deposita feromônio na aresta (i,j)."""
        self.pheromone[i][j] = min(
            self.max_pheromone,
            self.pheromone[i][j] + amount
        )
        self.pheromone[j][i] = self.pheromone[i][j]  # Simétrico
    
    def evaporate(self, rate: float) -> None:
        """Evapora feromônio em todas as arestas."""
        for i in range(self.n):
            for j in range(self.n):
                self.pheromone[i][j] = max(
                    self.min_pheromone,
                    self.pheromone[i][j] * (1 - rate)
                )


# ─── Construção Gulosa + Feromônio (Best-Fit) ────────────────────────────────

def _construct_solution_aco(
    problem: ProblemInstance,
    pheromone: PheromoneMat,
    alpha: float = 1.0,
    beta: float = 2.0,
) -> Solution:
    """
    Constrói uma solução usando construção gulosa baseada em feromônio.
    
    Começa com cada cliente em sua própria rota (trivial) e iterativamente
    move clientes para a melhor rota (best-fit) considerando feromônio
    e distância.
    
    Parameters
    ----------
    problem : ProblemInstance
        Instância do problema.
    pheromone : PheromoneMat
        Matriz de feromônio atual.
    alpha : float
        Peso do feromônio (vs. heurística de distância).
    beta : float
        Peso da heurística (inverso da distância).
    
    Returns
    -------
    Solution
        Solução construída.
    """
    solution = Solution(problem)
    dist = problem.dist_matrix
    
    improved = True
    iterations = 0
    while improved and iterations < 100:
        iterations += 1
        improved = False
        
        # Mapeia cliente -> índice de rota
        node_to_route = {}
        for r_idx, route in enumerate(solution.routes):
            for node in route:
                node_to_route[node] = r_idx
        
        # Tenta mover cada cliente para a melhor rota
        for src_idx in range(len(solution.routes)):
            route_src = solution.routes[src_idx]
            
            for client_idx, client in enumerate(route_src):
                best_dst_idx = -1
                best_score = -float('inf')
                best_insert_pos = -1
                
                # Testa todas as rotas de destino (best-fit)
                for dst_idx in range(len(solution.routes)):
                    if dst_idx == src_idx:
                        continue
                    
                    # Verifica capacidade
                    if solution.route_demands[dst_idx] + problem.demands[client] > problem.capacity:
                        continue
                    
                    route_dst = solution.routes[dst_idx]
                    
                    # Testa todas as posições em dst
                    for insert_pos in range(len(route_dst) + 1):
                        prev_n = route_dst[insert_pos - 1] if insert_pos > 0 else 0
                        next_n = route_dst[insert_pos] if insert_pos < len(route_dst) else 0
                        
                        # Custo da aresta atual em dst
                        cost_insert = dist[prev_n][client] + dist[client][next_n]
                        cost_remove = dist[prev_n][next_n]
                        delta_cost = cost_insert - cost_remove
                        
                        # Score baseado em feromônio + heurística
                        # ⚠️ PROTEÇÃO: delta_cost pode ser -1, causando divisão por zero em 1/(1+delta_cost)
                        phe = pheromone.get(prev_n, next_n)
                        heuristic = 1.0 / max(1e-6, 1.0 + delta_cost)  # Proteção contra divisão por zero
                        
                        score = (phe ** alpha) * (heuristic ** beta)
                        
                        if score > best_score:
                            best_score = score
                            best_dst_idx = dst_idx
                            best_insert_pos = insert_pos
                
                # Se encontrou movimento melhor, aplica
                if best_dst_idx != -1:
                    c = solution.routes[src_idx].pop(client_idx)
                    solution.routes[best_dst_idx].insert(best_insert_pos, c)
                    solution.route_demands[src_idx] -= problem.demands[c]
                    solution.route_demands[best_dst_idx] += problem.demands[c]
                    improved = True
                    break
            
            if improved:
                break
    
    return solution


def _deposit_pheromone(sol: Solution, pheromone: PheromoneMat, amount: float) -> None:
    """
    Deposita feromônio nas arestas da solução (reforço).
    """
    dist = sol.problem.dist_matrix
    
    for route in sol.routes:
        if len(route) == 0:
            continue
        
        # Depósito de origem para primeiro cliente
        pheromone.deposit(0, route[0], amount)
        
        # Arestas entre clientes
        for i in range(len(route) - 1):
            pheromone.deposit(route[i], route[i + 1], amount)
        
        # Último cliente para depósito
        pheromone.deposit(route[-1], 0, amount)


# ─── Motor Principal ──────────────────────────────────────────────────────────

def run_aco(
    sol_inicial: Solution,
    time_limit: Optional[float] = None,
    seed: Optional[int] = None,
    n_ants: int = 20,
    alpha: float = 1.0,
    beta: float = 2.0,
    evaporation_rate: float = 0.1,
) -> Solution:
    """
    Executa Colônia de Formigas (ACO) no CVRP.
    
    Parameters
    ----------
    sol_inicial : Solution
        Solução inicial (usada para calibração).
    time_limit : float, optional
        Budget em segundos. Padrão: problem.dimension.
    seed : int, optional
        Semente para reprodutibilidade.
    n_ants : int, optional
        Número de formigas por iteração. Padrão: 20.
    alpha : float, optional
        Peso do feromônio. Padrão: 1.0.
    beta : float, optional
        Peso da heurística (inverso da distância). Padrão: 2.0.
    evaporation_rate : float, optional
        Taxa de evaporação por iteração. Padrão: 0.1.
    
    Returns
    -------
    Solution
        Melhor solução encontrada.
    
    Algoritmo
    ---------
    1. Inicializa matriz de feromônio.
    2. Para cada iteração:
       a. Constrói n_ants soluções usando heurística + feromônio.
       b. Refina cada uma com 2-Opt local.
       c. Deposita feromônio proporcional à qualidade da solução.
       d. Evapora feromônio globalmente.
       e. Atualiza melhor solução encontrada.
    """
    if seed is not None:
        random.seed(seed)
        np.random.seed(seed)
    
    if time_limit is None:
        time_limit = float(sol_inicial.problem.dimension) * 3.0
    
    problem = sol_inicial.problem
    optimal = problem.optimal_value
    pheromone = PheromoneMat(problem.dimension, initial_value=1.0)
    
    best_sol = sol_inicial.clone()
    best_sol = run_2opt(best_sol, max_passes=3)
    best_cost = best_sol.total_cost
    
    # Proteção contra divisão por zero
    if best_cost <= 0:
        best_cost = 1.0  # Valor mínimo para evitar divisão por zero
    
    # Calibração: deposita feromônio na solução inicial
    _deposit_pheromone(best_sol, pheromone, 1.0 / best_cost)
    
    iteration = 0
    t_start = time.time()
    
    while time.time() - t_start < time_limit:
        iteration += 1
        
        # Constrói soluções por formigas
        ant_solutions = []
        for _ in range(n_ants):
            sol = _construct_solution_aco(problem, pheromone, alpha, beta)
            sol = run_2opt(sol, max_passes=1)
            ant_solutions.append(sol)
        
        # Encontra melhor solução desta iteração
        best_ant_sol = min(ant_solutions, key=lambda s: s.total_cost)
        best_ant_cost = best_ant_sol.total_cost
        
        # Proteção contra divisão por zero
        if best_ant_cost <= 0:
            best_ant_cost = best_cost if best_cost > 0 else 1.0
        
        # Atualiza best global
        if best_ant_cost < best_cost:
            best_sol = best_ant_sol.clone()
            best_cost = best_ant_cost
            # ⭐ Early stop: atingiu BKS
            if optimal is not None and best_sol.is_feasible() and best_cost <= optimal:
                break
        
        # Deposita feromônio: melhor da iteração
        deposit_amount = 1.0 / max(best_ant_cost, 1e-6)  # Proteção adicional
        _deposit_pheromone(best_ant_sol, pheromone, deposit_amount)
        
        # Deposita menos na melhor global (reforço mais fraco)
        if best_ant_cost > best_cost:
            deposit_amount_global = 0.5 / max(best_cost, 1e-6)  # Proteção adicional
            _deposit_pheromone(best_sol, pheromone, deposit_amount_global)
        
        # Evaporação global
        pheromone.evaporate(evaporation_rate)
    
    # ── Garantir viabilidade: consolidar se necessário ───────────────────────
    result_sol = best_sol
    if not result_sol.is_feasible() and problem.min_vehicles is not None:
        from algorithms.constructive.construction import ensure_feasible_routes
        result_sol = ensure_feasible_routes(result_sol, problem)

    return result_sol
