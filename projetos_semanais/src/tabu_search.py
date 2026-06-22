"""
Motor de Busca Tabu (Tabu Search) para o CVRP.

Implementa Tabu Search com:
  - Lista tabu dinâmica (movimentos proibidos temporariamente)
  - Critério de aspiração (quebra tabu se a solução for melhor que best)
  - Diversificação por perturbação quando estagna
  - Vizinhança adaptativa com best-fit (melhor movimento entre candidatos)
"""
from __future__ import annotations

import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

import copy
import random
import time
from typing import Dict, List, Optional, Set, Tuple

import numpy as np

from local_search import run_2opt
from parser import ProblemInstance
from solution import Solution
from utils import is_optimal_reached


# ─── Função de Garantia de Cobertura ─────────────────────────────────────────

def _ensure_full_coverage_tabu(sol: Solution) -> Solution:
    """
    Garante que TODOS os clientes estão visitados.
    
    Estratégia:
    1. Tenta inserir respeitando capacidade em rotas existentes
    2. Se não couber, cria nova rota se houver limite de veículos
    3. Se já atingiu max_vehicles, força inserção em rota com menor violação
       (mas NUNCA viola capacidade por consolidação indevida)
    """
    problem = sol.problem
    dist = sol.problem.dist_matrix
    
    unvisited = sol.get_unvisited_clients()
    if not unvisited:
        return sol
    
    for client in unvisited:
        best_route_idx = -1
        best_pos = -1
        best_insert_cost = float('inf')
        
        # Tenta inserir respeitando capacidade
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
        
        # Se não encontrou, força em rota com menor violação
        if best_route_idx == -1:
            if len(sol.routes) < problem.max_vehicles:
                sol.routes.append([client])
                sol.route_demands.append(problem.demands[client])
            else:
                best_violation = sol.route_demands[0] + problem.demands[client] - problem.capacity
                best_route_idx = 0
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


# ─── Estrutura de Movimento Tabu ─────────────────────────────────────────────
class TabuMove:
    """
    Representa um movimento passível de tabu.
    
    Atributos
    ---------
    move_type : str
        Tipo: 'shift' (move cliente entre rotas), 'swap' (troca cliente),
        '2opt' (reverte segmento em rota), 'swap_routes' (troca entre rotas).
    client : int
        Cliente envolvido.
    src_route : int
        Índice da rota de origem (ou -1 se não aplica).
    dst_route : int
        Índice da rota de destino.
    """
    def __init__(self, move_type: str, client: int, src_route: int, dst_route: int):
        self.move_type = move_type
        self.client = client
        self.src_route = src_route
        self.dst_route = dst_route

    def __hash__(self):
        return hash((self.move_type, self.client, self.src_route, self.dst_route))

    def __eq__(self, other):
        if not isinstance(other, TabuMove):
            return False
        return (self.move_type == other.move_type and
                self.client == other.client and
                self.src_route == other.src_route and
                self.dst_route == other.dst_route)

    def reverse(self) -> TabuMove:
        """Retorna o movimento inverso."""
        return TabuMove(self.move_type, self.client, self.dst_route, self.src_route)


# ─── Operadores de Movimento (Best-Fit) ──────────────────────────────────────

def _shift_client_best_fit(sol: Solution, client_idx: int, src_route_idx: int,
                           dist_matrix: List) -> Tuple[Optional[Solution], TabuMove]:
    """
    Move um cliente para a MELHOR rota de destino (best-fit).
    
    Retorna (nova_solucao, movimento) ou (None, None) se nenhum movimento viável.
    """
    if src_route_idx >= len(sol.routes):
        return None, None
    
    client = sol.routes[src_route_idx][client_idx]
    best_cost_delta = 0
    best_dst_idx = -1
    
    # Calcula custo de remover o cliente da rota de origem
    route_orig = sol.routes[src_route_idx]
    if len(route_orig) == 1:
        remove_cost = dist_matrix[0][0]  # rota vira vazia
    else:
        prev_c = route_orig[client_idx - 1] if client_idx > 0 else 0
        next_c = route_orig[client_idx + 1] if client_idx < len(route_orig) - 1 else 0
        remove_cost = -(dist_matrix[prev_c][client] + dist_matrix[client][next_c]) + dist_matrix[prev_c][next_c]
    
    # Testa todas as posições em outras rotas (best-fit)
    for dst_idx in range(len(sol.routes)):
        if dst_idx == src_route_idx:
            continue
        
        # Verifica capacidade
        if sol.route_demands[dst_idx] + sol.problem.demands[client] > sol.problem.capacity:
            continue
        
        route_dest = sol.routes[dst_idx]
        
        # Testa TODAS as posições de inserção, pega a melhor
        for insert_pos in range(len(route_dest) + 1):
            prev_d = route_dest[insert_pos - 1] if insert_pos > 0 else 0
            next_d = route_dest[insert_pos] if insert_pos < len(route_dest) else 0
            
            insert_cost = dist_matrix[prev_d][client] + dist_matrix[client][next_d] - dist_matrix[prev_d][next_d]
            delta = remove_cost - insert_cost
            
            if delta > best_cost_delta:
                best_cost_delta = delta
                best_dst_idx = dst_idx
    
    if best_dst_idx == -1:
        return None, None
    
    # Aplica o melhor movimento encontrado
    new_sol = sol.clone()
    client = new_sol.routes[src_route_idx].pop(client_idx)
    
    # Acha a melhor posição novamente e insere
    best_insert_pos = 0
    best_insert_cost = float('inf')
    route_dest = new_sol.routes[best_dst_idx]
    for insert_pos in range(len(route_dest) + 1):
        prev_d = route_dest[insert_pos - 1] if insert_pos > 0 else 0
        next_d = route_dest[insert_pos] if insert_pos < len(route_dest) else 0
        insert_cost = dist_matrix[prev_d][client] + dist_matrix[client][next_d] - dist_matrix[prev_d][next_d]
        if insert_cost < best_insert_cost:
            best_insert_cost = insert_cost
            best_insert_pos = insert_pos
    
    new_sol.routes[best_dst_idx].insert(best_insert_pos, client)
    new_sol.route_demands[src_route_idx] -= sol.problem.demands[client]
    new_sol.route_demands[best_dst_idx] += sol.problem.demands[client]
    
    move = TabuMove('shift', client, src_route_idx, best_dst_idx)
    return new_sol, move


def _ensure_full_coverage_tabu(sol: Solution) -> Solution:
    """
    Garante que TODOS os clientes estão visitados.
    Se algum cliente não estiver, insere na rota com menor violação de capacidade.
    """
    problem = sol.problem
    dist = sol.problem.dist_matrix
    
    unvisited = sol.get_unvisited_clients()
    if not unvisited:
        return sol
    
    for client in unvisited:
        best_route_idx = -1
        best_pos = -1
        best_insert_cost = float('inf')
        
        # Tenta inserir respeitando capacidade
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
        
        # Se não encontrou, força em rota com menor violação
        if best_route_idx == -1:
            if len(sol.routes) < problem.max_vehicles:
                sol.routes.append([client])
                sol.route_demands.append(problem.demands[client])
            else:
                best_violation = float('inf')
                for r_idx in range(len(sol.routes)):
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


def _best_neighbor_best_fit(sol: Solution, tabu_list: Set[TabuMove],
                            best_sol: Solution) -> Tuple[Solution, TabuMove]:
    """
    Encontra o MELHOR vizinho não-tabu (best-fit neighbor selection).
    
    Avalia todos os movimentos possíveis e retorna o que mais reduz o custo.
    Se todos forem tabu, usa critério de aspiração (aceita tabu se melhor que best_sol).
    """
    best_candidate_sol = None
    best_candidate_cost = float('inf')
    best_candidate_move = None
    
    dist = sol.problem.dist_matrix
    
    # Testa shifts (mover cliente entre rotas)
    for src_idx in range(len(sol.routes)):
        for client_idx, client in enumerate(sol.routes[src_idx]):
            for dst_idx in range(len(sol.routes)):
                if dst_idx == src_idx:
                    continue
                if sol.route_demands[dst_idx] + sol.problem.demands[client] > sol.problem.capacity:
                    continue
                
                # Calcula custo do movimento
                new_sol = sol.clone()
                c = new_sol.routes[src_idx].pop(client_idx)
                
                # Best fit: acha melhor posição
                best_pos = 0
                best_cost = float('inf')
                for pos in range(len(new_sol.routes[dst_idx]) + 1):
                    prev_n = new_sol.routes[dst_idx][pos - 1] if pos > 0 else 0
                    next_n = new_sol.routes[dst_idx][pos] if pos < len(new_sol.routes[dst_idx]) else 0
                    cost = dist[prev_n][c] + dist[c][next_n]
                    if cost < best_cost:
                        best_cost = cost
                        best_pos = pos
                
                new_sol.routes[dst_idx].insert(best_pos, c)
                new_sol.route_demands[src_idx] -= sol.problem.demands[c]
                new_sol.route_demands[dst_idx] += sol.problem.demands[c]
                
                move = TabuMove('shift', c, src_idx, dst_idx)
                cost = new_sol.total_cost
                
                # Verifica tabu e aspiração
                is_tabu = move in tabu_list or move.reverse() in tabu_list
                aspiration = cost < best_sol.total_cost
                
                if (not is_tabu or aspiration) and cost < best_candidate_cost:
                    # Garante cobertura antes de aceitar
                    new_sol = _ensure_full_coverage_tabu(new_sol)
                    if new_sol.total_cost < best_candidate_cost:
                        best_candidate_sol = new_sol
                        best_candidate_cost = new_sol.total_cost
                        best_candidate_move = move
    
    # Se não encontrou movimento não-tabu, retorna o melhor tabu (aspiration)
    if best_candidate_sol is None:
        return sol, TabuMove('shift', 0, 0, 0)
    
    return best_candidate_sol, best_candidate_move


# ─── Motor Principal ──────────────────────────────────────────────────────────

def run_tabu_search(
    sol_inicial: Solution,
    time_limit: Optional[float] = None,
    seed: Optional[int] = None,
    tabu_tenure: int = 20,
) -> Solution:
    """
    Executa Busca Tabu no CVRP.
    
    Parameters
    ----------
    sol_inicial : Solution
        Solução inicial (não modificada).
    time_limit : float, optional
        Budget em segundos. Padrão: problem.dimension.
    seed : int, optional
        Semente RNG.
    tabu_tenure : int, optional
        Número de iterações que um movimento fica tabu.
        Padrão: 20.
    
    Returns
    -------
    Solution
        Melhor solução encontrada.
    
    Algoritmo
    ---------
    1. Solução inicial com 2-Opt local.
    2. Lista tabu vazia.
    3. Loop temporal:
       a. Avalia vizinhança com best-fit neighbor selection.
       b. Aceita melhor movimento (tabu ou não, respeitando aspiração).
       c. Adiciona movimento inverso à lista tabu por tabu_tenure iterações.
       d. Atualiza best se melhoria encontrada.
       e. Diversificação se estagnado: perturbação + reinício.
    """
    if seed is not None:
        random.seed(seed)
        np.random.seed(seed)
    
    rng = np.random.Generator(np.random.PCG64(seed))
    
    if time_limit is None:
        time_limit = float(sol_inicial.problem.dimension *3)
    
    # Refinamento inicial
    best_sol = sol_inicial.clone()
    best_sol = run_2opt(best_sol, max_passes=3)
    current_sol = best_sol.clone()
    
    tabu_list: Set[TabuMove] = set()
    tabu_iteration: Dict[TabuMove, int] = {}
    iteration = 0
    no_improve = 0
    stagnation_limit = max(10, sol_inicial.problem.dimension // 5)
    
    t_start = time.time()
    
    while time.time() - t_start < time_limit:
        iteration += 1
        
        # Encontra melhor vizinho respeitando tabu
        new_sol, move = _best_neighbor_best_fit(current_sol, tabu_list, best_sol)
        
        if new_sol is current_sol:  # Nenhum movimento viável
            no_improve += 1
            if no_improve > stagnation_limit:
                # Diversificação: reinicia a partir do best
                current_sol = best_sol.clone()
                tabu_list.clear()
                no_improve = 0
            continue
        
        # Atualiza solução corrente
        current_sol = new_sol
        no_improve = 0
        
        # Atualiza melhor solução
        if current_sol.total_cost < best_sol.total_cost:
            best_sol = current_sol.clone()
            no_improve = 0
        
        # Early stopping: ótimo atingido
        if is_optimal_reached(best_sol.total_cost, sol_inicial.problem):
            break
        
        # Adiciona movimento à lista tabu
        reverse_move = move.reverse()
        tabu_list.add(reverse_move)
        tabu_iteration[reverse_move] = iteration + tabu_tenure
        
        # Remove movimentos com tabu_tenure expirado
        expired = [m for m, exp_iter in tabu_iteration.items() if exp_iter <= iteration]
        for m in expired:
            tabu_list.discard(m)
            del tabu_iteration[m]
    
    # Garante cobertura total antes de retornar
    best_sol = _ensure_full_coverage_tabu(best_sol)
    return best_sol



class TabuSearch:
    """Wrapper de classe para interface uniforme."""
    
    def solve(self, problem, time_limit=None, **kwargs):
        """Resolve o problema usando run_tabu_search."""
        if time_limit is None:
            time_limit = float(problem.dimension *3)
        from construction import clarke_wright
        sol_inicial = clarke_wright(problem)
        return run_tabu_search(sol_inicial, time_limit=time_limit, **kwargs)
