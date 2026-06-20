"""
Motor de Busca Adaptativa de Vizinhança Larga (ALNS) para o CVRP.

Implementa ALNS com:
  - Operadores de destruição: random, worstcost, frequência
  - Operadores de reparação: greedy, best-fit
  - Pesos adaptativos baseados em histórico de qualidade
  - Critério de aceitação: threshold accepting
"""
from __future__ import annotations

import random
import time
from typing import Callable, List, Optional, Tuple

import numpy as np

from local_search import run_2opt, run_shift, run_swap, run_or_opt
from parser import ProblemInstance
from solution import Solution


# ─── Operadores de Destruição ────────────────────────────────────────────────

class DestructionOperator:
    """Operador que remove k clientes de uma solução."""
    
    def __init__(self, name: str):
        self.name = name
        self.weight = 1.0
        self.selected_count = 0
        self.improvement_count = 0
    
    def destroy(self, sol: Solution, rng: np.random.Generator, k: int) -> Tuple[Solution, List[int]]:
        """
        Remove k clientes aleatoriamente.
        
        Retorna (solução com k clientes removidos, lista de clientes removidos).
        """
        raise NotImplementedError


class RandomDestruction(DestructionOperator):
    """Remove k clientes aleatoriamente."""
    
    def __init__(self):
        super().__init__("random")
    
    def destroy(self, sol: Solution, rng: np.random.Generator, k: int) -> Tuple[Solution, List[int]]:
        destroyed = sol.clone()
        removed_clients = []
        
        # Coleta todos os clientes
        all_clients = []
        for route in destroyed.routes:
            all_clients.extend(route)
        
        # Remove k aleatoriamente
        to_remove = rng.choice(all_clients, size=min(k, len(all_clients)), replace=False)
        
        for client in to_remove:
            # Encontra e remove o cliente
            for r_idx, route in enumerate(destroyed.routes):
                if client in route:
                    pos = route.index(client)
                    route.pop(pos)
                    destroyed.route_demands[r_idx] -= destroyed.problem.demands[client]
                    removed_clients.append(client)
                    break
        
        return destroyed, removed_clients


class WorstCostDestruction(DestructionOperator):
    """Remove k clientes com maior custo de inserção."""
    
    def __init__(self):
        super().__init__("worstcost")
    
    def destroy(self, sol: Solution, rng: np.random.Generator, k: int) -> Tuple[Solution, List[int]]:
        dist = sol.problem.dist_matrix
        destroyed = sol.clone()
        removed_clients = []
        
        # Calcula custo de cada cliente (distância para vizinhos)
        client_costs = {}
        for r_idx, route in enumerate(sol.routes):
            for pos, client in enumerate(route):
                prev_n = route[pos - 1] if pos > 0 else 0
                next_n = route[pos + 1] if pos < len(route) - 1 else 0
                cost = dist[prev_n][client] + dist[client][next_n]
                client_costs[client] = cost
        
        # Seleciona k piores
        worst_clients = sorted(client_costs.keys(), 
                              key=lambda c: client_costs[c], 
                              reverse=True)[:k]
        
        for client in worst_clients:
            for r_idx, route in enumerate(destroyed.routes):
                if client in route:
                    pos = route.index(client)
                    route.pop(pos)
                    destroyed.route_demands[r_idx] -= destroyed.problem.demands[client]
                    removed_clients.append(client)
                    break
        
        return destroyed, removed_clients


class SpatialDestruction(DestructionOperator):
    """
    Remove k clientes que são geograficamente próximos (Shaw Removal).
    
    Algoritmo:
    1. Sorteia um cliente semente aleatoriamente.
    2. Remove os k clientes mais próximos (em termos de distância euclidiana) do semente.
    
    Intuição: clientes próximos tendem a ser servidos juntos; removê-los permite
    que o operador de reparação explore novas configurações de rotas.
    """
    
    def __init__(self):
        super().__init__("spatial")
    
    def destroy(self, sol: Solution, rng: np.random.Generator, k: int) -> Tuple[Solution, List[int]]:
        dist = sol.problem.dist_matrix
        destroyed = sol.clone()
        removed_clients = []
        
        # Coleta todos os clientes
        all_clients = []
        for route in destroyed.routes:
            all_clients.extend(route)
        
        if not all_clients:
            return destroyed, removed_clients
        
        # Sorteia cliente semente
        seed_client = rng.choice(all_clients)
        
        # Calcula distância do semente para todos os outros clientes
        distances_to_seed = []
        for client in all_clients:
            if client != seed_client:
                d = dist[seed_client][client]
                distances_to_seed.append((d, client))
        
        # Ordena por distância crescente e tira os k mais próximos
        distances_to_seed.sort(key=lambda x: x[0])
        closest_k = [c for _, c in distances_to_seed[:min(k, len(distances_to_seed))]]
        
        # Remove o semente também (já que será destruído)
        to_remove = [seed_client] + closest_k
        to_remove = to_remove[:k]  # Garante que não exceda k
        
        # Efetua a remoção
        for client in to_remove:
            for r_idx, route in enumerate(destroyed.routes):
                if client in route:
                    pos = route.index(client)
                    route.pop(pos)
                    destroyed.route_demands[r_idx] -= destroyed.problem.demands[client]
                    removed_clients.append(client)
                    break
        
        return destroyed, removed_clients


# ─── Operadores de Reparação ─────────────────────────────────────────────────

class RepairOperator:
    """Operador que reinsere clientes removidos."""
    
    def __init__(self, name: str):
        self.name = name
        self.weight = 1.0
        self.selected_count = 0
        self.improvement_count = 0
    
    def repair(self, sol: Solution, removed_clients: List[int]) -> Solution:
        """Reinsere clientes removidos e retorna solução completa."""
        raise NotImplementedError


class BestFitRepair(RepairOperator):
    """Reinsere cada cliente na posição de menor custo (best-fit)."""
    
    def __init__(self):
        super().__init__("best_fit")
    
    def repair(self, sol: Solution, removed_clients: List[int]) -> Solution:
        dist = sol.problem.dist_matrix
        repaired = sol.clone()
        problem = sol.problem
        
        for client in removed_clients:
            best_route_idx = -1
            best_pos = -1
            best_insert_cost = float('inf')
            
            # Best-fit: testa todas as rotas e posições
            for r_idx in range(len(repaired.routes)):
                if repaired.route_demands[r_idx] + problem.demands[client] > problem.capacity:
                    continue
                
                route = repaired.routes[r_idx]
                for pos in range(len(route) + 1):
                    prev_n = route[pos - 1] if pos > 0 else 0
                    next_n = route[pos] if pos < len(route) else 0
                    
                    insert_cost = dist[prev_n][client] + dist[client][next_n] - dist[prev_n][next_n]
                    
                    if insert_cost < best_insert_cost:
                        best_insert_cost = insert_cost
                        best_route_idx = r_idx
                        best_pos = pos
            
            # Se não achou rota viável, cria nova rota
            if best_route_idx == -1:
                repaired.routes.append([client])
                repaired.route_demands.append(problem.demands[client])
            else:
                repaired.routes[best_route_idx].insert(best_pos, client)
                repaired.route_demands[best_route_idx] += problem.demands[client]
        
        return repaired


class GreedyRepair(RepairOperator):
    """Reinsere clientes na ordem de maior demanda primeiro (greedy)."""
    
    def __init__(self):
        super().__init__("greedy")
    
    def repair(self, sol: Solution, removed_clients: List[int]) -> Solution:
        dist = sol.problem.dist_matrix
        repaired = sol.clone()
        problem = sol.problem
        
        # Ordena por demanda decrescente
        sorted_clients = sorted(removed_clients, 
                               key=lambda c: problem.demands[c], 
                               reverse=True)
        
        for client in sorted_clients:
            best_route_idx = -1
            best_pos = -1
            best_insert_cost = float('inf')
            
            # Greedy: pega primeira rota viável com boa posição
            for r_idx in range(len(repaired.routes)):
                if repaired.route_demands[r_idx] + problem.demands[client] > problem.capacity:
                    continue
                
                route = repaired.routes[r_idx]
                for pos in range(len(route) + 1):
                    prev_n = route[pos - 1] if pos > 0 else 0
                    next_n = route[pos] if pos < len(route) else 0
                    
                    insert_cost = dist[prev_n][client] + dist[client][next_n] - dist[prev_n][next_n]
                    
                    if insert_cost < best_insert_cost:
                        best_insert_cost = insert_cost
                        best_route_idx = r_idx
                        best_pos = pos
            
            if best_route_idx == -1:
                repaired.routes.append([client])
                repaired.route_demands.append(problem.demands[client])
            else:
                repaired.routes[best_route_idx].insert(best_pos, client)
                repaired.route_demands[best_route_idx] += problem.demands[client]
        
        return repaired


# ─── Motor Principal ──────────────────────────────────────────────────────────

def run_alns(
    sol_inicial: Solution,
    time_limit: Optional[float] = None,
    seed: Optional[int] = None,
    destroy_size: float = 0.2,
    theta_max: float = 0.05,
) -> Solution:
    """
    Executa ALNS (Adaptive Large Neighborhood Search) no CVRP.
    
    Parameters
    ----------
    sol_inicial : Solution
        Solução inicial.
    time_limit : float, optional
        Budget em segundos. Padrão: problem.dimension.
    seed : int, optional
        Semente para reprodutibilidade.
    destroy_size : float, optional
        Fração de clientes a remover: destroy_size * N. Padrão: 0.2 (20%).
    theta_max : float, optional
        Aceitação de pioras: até theta_max * custo_incumbente. Padrão: 0.05 (5%).
    
    Returns
    -------
    Solution
        Melhor solução encontrada.
    
    Algoritmo
    ---------
    1. Operadores de destruição e reparação com pesos adaptativos.
    2. Loop temporal:
       a. Seleciona operadores baseado em pesos (roulette wheel).
       b. Destrói k clientes, repara.
       c. Refina com 2-Opt local.
       d. Aceita baseado em threshold accepting.
       e. Atualiza pesos dos operadores baseado em sucesso.
    """
    if seed is not None:
        random.seed(seed)
        np.random.seed(seed)
    
    rng = np.random.Generator(np.random.PCG64(seed))
    
    if time_limit is None:
        time_limit = float(sol_inicial.problem.dimension)
    
    problem = sol_inicial.problem
    N = problem.dimension
    destroy_k = max(2, int(destroy_size * N))
    
    # Inicializa operadores
    destruction_ops = [RandomDestruction(), WorstCostDestruction(), SpatialDestruction()]
    repair_ops = [BestFitRepair(), GreedyRepair()]
    
    # Refino inicial
    best_sol = sol_inicial.clone()
    best_sol = run_2opt(best_sol, max_passes=3)
    incumbent = best_sol.clone()
    incumbent_cost = incumbent.total_cost
    
    t_start = time.time()
    iteration = 0
    
    while time.time() - t_start < time_limit:
        iteration += 1
        
        # Seleciona operadores por roulette wheel (proporcional aos pesos)
        destroy_weights = [op.weight for op in destruction_ops]
        repair_weights = [op.weight for op in repair_ops]
        
        destroy_op = rng.choice(destruction_ops, p=np.array(destroy_weights) / sum(destroy_weights))
        repair_op = rng.choice(repair_ops, p=np.array(repair_weights) / sum(repair_weights))
        
        destroy_op.selected_count += 1
        repair_op.selected_count += 1
        
        # Destruição + Reparação
        destroyed, removed = destroy_op.destroy(incumbent, rng, destroy_k)
        candidate = repair_op.repair(destroyed, removed)
        
        # Busca Local Inter-rota Obrigatória (após repair e antes do critério de aceitação)
        # 2-Opt é leve; shift + swap + or-opt são mais caros
        candidate = run_2opt(candidate, max_passes=1)
        candidate = run_shift(candidate)
        candidate = run_swap(candidate)
        candidate = run_or_opt(candidate)
        
        candidate_cost = candidate.total_cost
        
        # Critério de aceitação: Threshold Accepting
        time_frac = (time.time() - t_start) / time_limit
        theta = theta_max * (1.0 - time_frac)  # Vai de theta_max a 0
        threshold = incumbent_cost * (1.0 + theta)
        
        accepted = False
        if candidate_cost < best_sol.total_cost:
            # Nova melhor solução
            best_sol = candidate.clone()
            incumbent = candidate.clone()
            incumbent_cost = candidate_cost
            accepted = True
            destroy_op.improvement_count += 1
            repair_op.improvement_count += 1
        elif candidate_cost <= threshold:
            # Aceita piora dentro do threshold
            incumbent = candidate.clone()
            incumbent_cost = candidate_cost
            accepted = True
        
        # Atualiza pesos adaptativamente
        if accepted:
            if candidate_cost < best_sol.total_cost:
                destroy_op.weight = 0.9 * destroy_op.weight + 0.1 * 2.0  # Bom
            else:
                destroy_op.weight = 0.9 * destroy_op.weight + 0.1 * 1.5  # Aceitável
            
            if candidate_cost < best_sol.total_cost:
                repair_op.weight = 0.9 * repair_op.weight + 0.1 * 2.0
            else:
                repair_op.weight = 0.9 * repair_op.weight + 0.1 * 1.5
        else:
            # Reduz peso de operadores que não melhoraram
            destroy_op.weight = 0.9 * destroy_op.weight + 0.1 * 0.5
            repair_op.weight = 0.9 * repair_op.weight + 0.1 * 0.5
    
    return best_sol
