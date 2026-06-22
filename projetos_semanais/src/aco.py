"""
Motor de Colônia de Formigas (ACO - Ant Colony Optimization) para o CVRP.

Implementa ACO com:
  - Feromônio em arestas (reforço das boas rotas)
  - Construção gulosa baseada em heurística + feromônio
  - Evaporação e depósito de feromônio adaptativo
  - Best-fit para seleção de clientes
"""
from __future__ import annotations

import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

import copy
import math
import random
import time
from typing import List, Optional, Tuple

import numpy as np

from local_search import run_2opt
from parser import ProblemInstance
from solution import Solution
from utils import is_optimal_reached


def _ensure_full_coverage(sol: Solution) -> Solution:
    """
    Garante que TODOS os clientes de 1 a N-1 estão visitados.
    Se algum cliente não estiver em nenhuma rota, insere em melhor posição.
    
    Estratégia:
    1. Tenta inserir respeitando capacidade em rotas existentes
    2. Se não couber, cria nova rota se houver limite de veículos
    3. Se já atingiu max_vehicles, força inserção em rota com menor violação
       (mas NUNCA viola capacidade por consolidação indevida)
    """
    problem = sol.problem
    dist = problem.dist_matrix
    
    unvisited = sol.get_unvisited_clients()
    if not unvisited:
        return sol  # Todos visitados, ok
    
    # Tenta inserir cada cliente unvisited em melhor posição
    for client in unvisited:
        best_route_idx = -1
        best_pos = -1
        best_insert_cost = float('inf')
        
        # Fase 1: Tenta inserir respeitando capacidade
        for r_idx in range(len(sol.routes)):
            if sol.route_demands[r_idx] + problem.demands[client] > problem.capacity:
                continue
            
            route = sol.routes[r_idx]
            for pos in range(len(route) + 1):
                prev_n = route[pos - 1] if pos > 0 else 0
                next_n = route[pos] if pos < len(route) else 0
                insert_cost = dist[prev_n][client] + dist[client][next_n] - dist[prev_n][next_n]
                
                if insert_cost < best_insert_cost:
                    best_insert_cost = insert_cost
                    best_route_idx = r_idx
                    best_pos = pos
        
        # Fase 2: Se não encontrou dentro de capacidade, cria nova rota se possível
        if best_route_idx == -1:
            if len(sol.routes) < problem.max_vehicles:
                sol.routes.append([client])
                sol.route_demands.append(problem.demands[client])
            else:
                # Já atingiu max_vehicles: deve forçar inserção
                # Escolhe rota com MENOR violação de capacidade
                best_route_idx = 0
                best_violation = sol.route_demands[0] + problem.demands[client] - problem.capacity
                for r_idx in range(1, len(sol.routes)):
                    violation = sol.route_demands[r_idx] + problem.demands[client] - problem.capacity
                    if violation < best_violation:
                        best_violation = violation
                        best_route_idx = r_idx
                
                sol.routes[best_route_idx].append(client)
                sol.route_demands[best_route_idx] += problem.demands[client]
        else:
            sol.routes[best_route_idx].insert(best_pos, client)
            sol.route_demands[best_route_idx] += problem.demands[client]
    
    return sol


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
                        phe = pheromone.get(prev_n, next_n)
                        # Evitar divisão por zero: adicionar epsilon se delta_cost <= -1
                        heuristic = 1.0 / max(1.0 + delta_cost, 0.1)
                        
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

def _ensure_full_coverage(sol: Solution) -> Solution:
    """
    Garante que TODOS os clientes de 1 a N-1 estão visitados.
    Se algum cliente não estiver em nenhuma rota, insere em melhor posição.
    """
    problem = sol.problem
    dist = problem.dist_matrix
    
    unvisited = sol.get_unvisited_clients()
    if not unvisited:
        return sol  # Todos visitados, ok
    
    # Tenta inserir cada cliente unvisited em melhor posição
    for client in unvisited:
        best_route_idx = -1
        best_pos = -1
        best_insert_cost = float('inf')
        
        # Fase 1: Tenta inserir respeitando capacidade
        for r_idx in range(len(sol.routes)):
            if sol.route_demands[r_idx] + problem.demands[client] > problem.capacity:
                continue
            
            route = sol.routes[r_idx]
            for pos in range(len(route) + 1):
                prev_n = route[pos - 1] if pos > 0 else 0
                next_n = route[pos] if pos < len(route) else 0
                insert_cost = dist[prev_n][client] + dist[client][next_n] - dist[prev_n][next_n]
                
                if insert_cost < best_insert_cost:
                    best_insert_cost = insert_cost
                    best_route_idx = r_idx
                    best_pos = pos
        
        # Fase 2: Se não encontrou, cria nova rota (OBRIGATÓRIO)
        if best_route_idx == -1:
            if len(sol.routes) < problem.max_vehicles:
                sol.routes.append([client])
                sol.route_demands.append(problem.demands[client])
            else:
                # Deve forcefully inserir mesmo violando capacidade (penalidade)
                # ou encontrar a rota com MENOR violação
                best_route_idx = 0
                best_violation = problem.capacity + problem.demands[client]
                for r_idx in range(len(sol.routes)):
                    violation = sol.route_demands[r_idx] + problem.demands[client] - problem.capacity
                    if violation < best_violation:
                        best_violation = violation
                        best_route_idx = r_idx
                
                # Insere na rota com menor violação
                route = sol.routes[best_route_idx]
                best_pos = len(route)  # Coloca no final
                sol.routes[best_route_idx].append(client)
                sol.route_demands[best_route_idx] += problem.demands[client]
        else:
            sol.routes[best_route_idx].insert(best_pos, client)
            sol.route_demands[best_route_idx] += problem.demands[client]
    
    return sol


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
        time_limit = float(sol_inicial.problem.dimension *3)
    
    problem = sol_inicial.problem
    pheromone = PheromoneMat(problem.dimension, initial_value=1.0)
    
    best_sol = sol_inicial.clone()
    best_sol = run_2opt(best_sol, max_passes=3)
    best_cost = best_sol.total_cost
    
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
        
        # Atualiza best global
        if best_ant_cost < best_cost:
            best_sol = best_ant_sol.clone()
            best_cost = best_ant_cost
        
        # Early stopping: ótimo atingido
        if is_optimal_reached(best_cost, problem):
            break
        
        # Deposita feromônio: melhor da iteração
        deposit_amount = 1.0 / best_ant_cost
        _deposit_pheromone(best_ant_sol, pheromone, deposit_amount)
        
        # Deposita menos na melhor global (reforço mais fraco)
        if best_ant_cost > best_cost:
            deposit_amount_global = 0.5 / best_cost
            _deposit_pheromone(best_sol, pheromone, deposit_amount_global)
        
        # Evaporação global
        pheromone.evaporate(evaporation_rate)
    
    # Garantir cobertura total antes de retornar
    best_sol = _ensure_full_coverage(best_sol)
    return best_sol



class ACO:
    """Wrapper de classe para interface uniforme."""
    
    def solve(self, problem, time_limit=None, **kwargs):
        """Resolve o problema usando run_aco."""
        if time_limit is None:
            time_limit = float(problem.dimension *3)
        from construction import clarke_wright
        sol_inicial = clarke_wright(problem)
        return run_aco(sol_inicial, time_limit=time_limit, **kwargs)

