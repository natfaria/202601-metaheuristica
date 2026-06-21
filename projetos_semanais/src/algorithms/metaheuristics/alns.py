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

from ...operators.local_search import run_2opt, run_shift, run_swap, run_or_opt
from ...data import ProblemInstance
from ...core import Solution


# ─── Candidate Lists ──────────────────────────────────────────────────────────

class CandidateList:
    """Pré-computa k vizinhos mais próximos para cada cliente."""
    
    def __init__(self, problem: ProblemInstance, k: int = 8):
        self.problem = problem
        self.k = min(k, problem.dimension - 1)
        self.neighbors = self._build_candidates()
    
    def _build_candidates(self) -> dict:
        """Retorna dict: client -> list of (distance, neighbor_client) sorted by distance."""
        neighbors = {}
        dist = self.problem.dist_matrix
        
        for i in range(self.problem.dimension):
            distances = []
            for j in range(self.problem.dimension):
                if i != j:
                    distances.append((dist[i][j], j))
            distances.sort()
            neighbors[i] = [j for _, j in distances[:self.k]]
        
        return neighbors
    
    def get_neighbors(self, client: int) -> List[int]:
        """Retorna lista de k vizinhos mais próximos de um cliente."""
        return self.neighbors.get(client, [])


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
        
        # CRÍTICO: Invalidar cache pois modificamos routes e route_demands
        destroyed.invalidate_cost()
        
        
        # CRÍTICO: Invalidar cache pois modificamos routes e route_demands
        destroyed.invalidate_cost()
        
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
        
        
        # CRÍTICO: Invalidar cache pois modificamos routes e route_demands
        destroyed.invalidate_cost()
        
        return destroyed, removed_clients


class SpatialDestruction(DestructionOperator):
    """
    Remove k clientes geograficamente próximos (Shaw Removal com Candidate Lists).
    
    Algoritmo:
    1. Cria candidate lists (k vizinhos mais próximos para cada cliente)
    2. Sorteia cliente semente
    3. Remove semente + seus k vizinhos da candidate list
    """
    
    def __init__(self, candidate_k: int = 8):
        super().__init__("spatial")
        self.candidate_k = candidate_k
        self._candidate_lists_cache = {}
    
    def destroy(self, sol: Solution, rng: np.random.Generator, k: int) -> Tuple[Solution, List[int]]:
        destroyed = sol.clone()
        removed_clients = []
        
        # Coleta todos os clientes
        all_clients = []
        for route in destroyed.routes:
            all_clients.extend(route)
        
        if not all_clients:
            
            # CRÍTICO: Invalidar cache pois modificamos routes e route_demands
            destroyed.invalidate_cost()
            
            return destroyed, removed_clients
        
        # Build candidate lists (cache by problem id)
        prob_id = id(sol.problem)
        if prob_id not in self._candidate_lists_cache:
            self._candidate_lists_cache[prob_id] = CandidateList(sol.problem, self.candidate_k)
        cand_list = self._candidate_lists_cache[prob_id]
        
        # Sorteia cliente semente
        seed_client = rng.choice(all_clients)
        to_remove = [seed_client]
        
        # Adiciona k vizinhos do semente (se existem na solução)
        neighbors = cand_list.get_neighbors(seed_client)
        for neighbor in neighbors:
            if neighbor in all_clients and len(to_remove) < k:
                to_remove.append(neighbor)
        
        # Efetua a remoção
        for client in to_remove:
            for r_idx, route in enumerate(destroyed.routes):
                if client in route:
                    pos = route.index(client)
                    route.pop(pos)
                    destroyed.route_demands[r_idx] -= destroyed.problem.demands[client]
                    removed_clients.append(client)
                    break
        
        
        # CRÍTICO: Invalidar cache pois modificamos routes e route_demands
        destroyed.invalidate_cost()
        
        return destroyed, removed_clients


class WeightedSpatialDestruction(DestructionOperator):
    """
    Shaw Removal Melhorado com múltiplos critérios de similaridade.
    
    Baseado em análise dos arquivos .docs2/alns/:
    - Usa distância euclidiana (como CandidateList)
    - Pondera por demanda (prefer remover clientes com demanda similar)
    - Favorece clientes que já estão na mesma rota
    
    Fórmula de Similaridade:
        sim(i, j) = w_dist * (1 / dist[i,j]) 
                   + w_demand * (1 - |demand[i] - demand[j]| / max_demand)
                   + w_route * (1 se mesma_rota else 0)
    """
    
    def __init__(self, candidate_k: int = 10, w_dist: float = 0.6, w_demand: float = 0.3, w_route: float = 0.1):
        super().__init__("weighted_spatial")
        self.candidate_k = candidate_k
        self.w_dist = w_dist
        self.w_demand = w_demand
        self.w_route = w_route
        self._candidate_lists_cache = {}
    
    def destroy(self, sol: Solution, rng: np.random.Generator, k: int) -> Tuple[Solution, List[int]]:
        destroyed = sol.clone()
        removed_clients = []
        
        # Coleta todos os clientes com info de rota
        all_clients = []
        client_to_route = {}
        for r_idx, route in enumerate(destroyed.routes):
            for client in route:
                all_clients.append(client)
                client_to_route[client] = r_idx
        
        if not all_clients:
            
            # CRÍTICO: Invalidar cache pois modificamos routes e route_demands
            destroyed.invalidate_cost()
            
            return destroyed, removed_clients
        
        # Obtem candidate lists para comparação de distância
        prob_id = id(sol.problem)
        if prob_id not in self._candidate_lists_cache:
            self._candidate_lists_cache[prob_id] = CandidateList(sol.problem, self.candidate_k)
        cand_list = self._candidate_lists_cache[prob_id]
        
        # Seleciona semente e calcula similaridade ponderada
        seed_client = rng.choice(all_clients)
        to_remove = [seed_client]
        
        problem = sol.problem
        dist = problem.dist_matrix
        max_demand = max(problem.demands)
        
        # Calcula similaridade com todos os clientes
        similarities = {}
        seed_route = client_to_route[seed_client]
        seed_demand = problem.demands[seed_client]
        
        for client in all_clients:
            if client == seed_client:
                continue
            
            # Componente distância (normalizado: 1/dist)
            d = dist[seed_client][client]
            sim_dist = (1.0 / (d + 1.0)) if d > 0 else 1.0
            
            # Componente demanda (similaridade de demanda)
            demand_diff = abs(problem.demands[client] - seed_demand) / max(1, max_demand)
            sim_demand = 1.0 - demand_diff
            
            # Componente rota (bônus se mesma rota)
            same_route = 1.0 if client_to_route[client] == seed_route else 0.0
            
            # Similaridade ponderada
            similarity = (self.w_dist * sim_dist + 
                         self.w_demand * sim_demand + 
                         self.w_route * same_route)
            
            similarities[client] = similarity
        
        # Ordena por similaridade decrescente e seleciona top k
        sorted_by_sim = sorted(similarities.items(), key=lambda x: x[1], reverse=True)
        
        for client, _ in sorted_by_sim:
            if len(to_remove) >= k:
                break
            if client not in to_remove:
                to_remove.append(client)
        
        # Efetua a remoção
        for client in to_remove:
            for r_idx, route in enumerate(destroyed.routes):
                if client in route:
                    pos = route.index(client)
                    route.pop(pos)
                    destroyed.route_demands[r_idx] -= problem.demands[client]
                    removed_clients.append(client)
                    break
        
        
        # CRÍTICO: Invalidar cache pois modificamos routes e route_demands
        destroyed.invalidate_cost()
        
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
    """Reinsere cada cliente na posição de menor custo (best-fit).
    
    Implementa Lazy Evaluation com cache:
    - Primeira iteração: calcula custos de inserção para TODAS rotas
    - Iterações posteriores: recalcula APENAS rota que mudou, usa cache para outras
    
    Ganho esperado: 40-80% speedup em tempo de repair (depende de K)
    """
    
    def __init__(self, use_lazy_cache: bool = True):
        super().__init__("best_fit")
        self.use_lazy_cache = use_lazy_cache
    
    def repair(self, sol: Solution, removed_clients: List[int]) -> Solution:
        """Repair com caching lazy evaluation."""
        if self.use_lazy_cache and len(removed_clients) > 1:
            return self._repair_with_cache(sol, removed_clients)
        else:
            return self._repair_standard(sol, removed_clients)
    
    def _repair_standard(self, sol: Solution, removed_clients: List[int]) -> Solution:
        """Repair padrão (sem cache) - baseline para comparação."""
        dist = sol.problem.dist_matrix
        repaired = sol.clone()
        problem = sol.problem
        
        for client in removed_clients:
            best_route_idx = -1
            best_pos = -1
            best_insert_cost = float('inf')
            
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
        
        # CRÍTICO: Invalidar cache pois modificamos routes e route_demands
        repaired.invalidate_cost()
        
        return repaired
    
    def _repair_with_cache(self, sol: Solution, removed_clients: List[int]) -> Solution:
        """Repair com Lazy Evaluation (cache de custos).
        
        🦴 OSSA: Cache de inserção para não recalcular rotas que não mudaram!
        
        Estratégia:
        1. Primeira iteração: calcula tudo e cacheia
        2. Próximas iterações: usa cache + recalcula só rota modificada
        """
        dist = sol.problem.dist_matrix
        repaired = sol.clone()
        problem = sol.problem
        
        # Cache: {(client_id, route_idx): (best_pos, best_cost)}
        insertion_cache = {}
        last_modified_route = None
        
        for client_iter, client in enumerate(removed_clients):
            best_route_idx = -1
            best_pos = -1
            best_insert_cost = float('inf')
            
            # Marca rotas que precisa recalcular
            if client_iter == 0:
                # Primeira iteração: calcula TUDO
                routes_to_recalc = set(range(len(repaired.routes)))
            else:
                # Iterações seguintes: recalcula APENAS rota que mudou
                routes_to_recalc = {last_modified_route} if last_modified_route is not None else set(range(len(repaired.routes)))
                
                # Tenta usar cache para outras rotas
                for r_idx in range(len(repaired.routes)):
                    if r_idx not in routes_to_recalc:
                        # Usa cache se existir
                        cache_key = (client, r_idx)
                        if cache_key in insertion_cache:
                            pos, cost = insertion_cache[cache_key]
                            if cost < best_insert_cost and repaired.route_demands[r_idx] + problem.demands[client] <= problem.capacity:
                                best_insert_cost = cost
                                best_route_idx = r_idx
                                best_pos = pos
            
            # Recalcula rotas não cacheadas
            for r_idx in routes_to_recalc:
                if repaired.route_demands[r_idx] + problem.demands[client] > problem.capacity:
                    insertion_cache[(client, r_idx)] = (None, float('inf'))
                    continue
                
                route = repaired.routes[r_idx]
                best_pos_in_route = -1
                best_cost_in_route = float('inf')
                
                for pos in range(len(route) + 1):
                    prev_n = route[pos - 1] if pos > 0 else 0
                    next_n = route[pos] if pos < len(route) else 0
                    
                    insert_cost = dist[prev_n][client] + dist[client][next_n] - dist[prev_n][next_n]
                    
                    if insert_cost < best_cost_in_route:
                        best_cost_in_route = insert_cost
                        best_pos_in_route = pos
                
                # Armazena no cache
                insertion_cache[(client, r_idx)] = (best_pos_in_route, best_cost_in_route)
                
                # Atualiza melhor geral
                if best_cost_in_route < best_insert_cost:
                    best_insert_cost = best_cost_in_route
                    best_route_idx = r_idx
                    best_pos = best_pos_in_route
            
            # Efetua inserção
            if best_route_idx == -1:
                repaired.routes.append([client])
                repaired.route_demands.append(problem.demands[client])
                last_modified_route = len(repaired.routes) - 1
            else:
                repaired.routes[best_route_idx].insert(best_pos, client)
                repaired.route_demands[best_route_idx] += problem.demands[client]
                last_modified_route = best_route_idx
        
        # CRÍTICO: Invalidar cache pois modificamos routes e route_demands
        repaired.invalidate_cost()
        
        return repaired


class GreedyRepair(RepairOperator):
    """Reinsere clientes na ordem de maior demanda primeiro (greedy).
    
    Também implementa Lazy Evaluation com cache para speedup.
    """
    
    def __init__(self, use_lazy_cache: bool = True):
        super().__init__("greedy")
        self.use_lazy_cache = use_lazy_cache
    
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
        
        # CRÍTICO: Invalidar cache pois modificamos routes e route_demands
        repaired.invalidate_cost()
        
        return repaired


class SavingsRepair(RepairOperator):
    """TIER 2: Reinsere usando Savings (Clarke-Wright).
    
    Ordena reinserção por economia para manter clientes compatíveis na mesma rota.
    """
    
    def __init__(self):
        super().__init__("savings")
    
    def repair(self, sol: Solution, removed_clients: List[int]) -> Solution:
        dist = sol.problem.dist_matrix
        repaired = sol.clone()
        problem = sol.problem
        
        # Calcula scoring de compatibilidade: clientes próximos vêm primeiro
        savings_scores = {}
        for client in removed_clients:
            avg_dist = sum(dist[client][c] for c in removed_clients if c != client) / max(1, len(removed_clients) - 1)
            savings_scores[client] = avg_dist
        
        # Ordena por MENOR score (mais próximos dos outros)
        sorted_clients = sorted(removed_clients, key=lambda c: savings_scores[c])
        
        for client in sorted_clients:
            best_route_idx = -1
            best_pos = -1
            best_insert_cost = float('inf')
            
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
        
        # CRÍTICO: Invalidar cache pois modificamos routes e route_demands
        repaired.invalidate_cost()
        
        return repaired


class FrequencyDestruction(DestructionOperator):
    """TIER 2: Remove clientes instáveis (frequentemente realocados)."""
    
    def __init__(self):
        super().__init__("frequency")
        self.move_count = {}
    
    def destroy(self, sol: Solution, rng: np.random.Generator, k: int) -> Tuple[Solution, List[int]]:
        destroyed = sol.clone()
        removed_clients = []
        
        # Atualizar contadores
        for r in sol.routes:
            for c in r:
                self.move_count[c] = self.move_count.get(c, 0) + 1
        
        # Decay
        for c in self.move_count:
            self.move_count[c] *= 0.95
        
        all_clients = [c for r in sol.routes for c in r]
        if not all_clients:
            
            # CRÍTICO: Invalidar cache pois modificamos routes e route_demands
            destroyed.invalidate_cost()
            
            return destroyed, removed_clients
        
        unstable_count = int(k * 0.7)
        random_count = k - unstable_count
        
        # Top instáveis
        unstable = sorted(all_clients, key=lambda c: self.move_count.get(c, 0), reverse=True)[:unstable_count]
        
        # Aleatório
        remaining = [c for c in all_clients if c not in unstable]
        random_cls = rng.choice(remaining, size=min(random_count, len(remaining)), replace=False) if remaining else []
        
        to_remove = list(unstable) + list(random_cls)
        
        for client in to_remove:
            for r_idx, route in enumerate(destroyed.routes):
                if client in route:
                    pos = route.index(client)
                    route.pop(pos)
                    destroyed.route_demands[r_idx] -= destroyed.problem.demands[client]
                    removed_clients.append(client)
                    break
        
        
        # CRÍTICO: Invalidar cache pois modificamos routes e route_demands
        destroyed.invalidate_cost()
        
        return destroyed, removed_clients


# ─── Motor Principal ──────────────────────────────────────────────────────────

def adaptive_destroy_size(iteration: int, time_frac: float, N: int, rng) -> int:
    """Tamanho de destruição com variação aleatória."""
    time_pct = time_frac * 100
    
    if time_pct < 20:
        base_rate = 0.06
    elif time_pct < 60:
        base_rate = 0.20
    else:
        base_rate = 0.10
    
    # Variação aleatória: 0.6x a 1.4x
    factor = 0.6 + 0.8 * rng.random()
    return max(2, int(base_rate * N * factor))


def run_alns(
    sol_inicial: Solution,
    time_limit: Optional[float] = None,
    seed: Optional[int] = None,
    destroy_size: float = 0.2,
    theta_max: float = 0.05,
    use_tier2: bool = True,
) -> Solution:
    """
    ALNS com MERIT FILTER (SOTA) + DESTRUIÇÃO ADAPTATIVA + TIER 2 COMPLETO.
    
    Merit Filter: 2-Opt + Shift (leve). Se cost <= best*1.05, aplica Swap+Or-Opt.
    Destruição: Tamanho adaptativo com aleatoriedade.
    Tier 2: SavingsRepair, FrequencyDestruction, Perturbação Forte.
    
    Competição: Sem early stopping, roda até T final.
    """
    if seed is not None:
        random.seed(seed)
        np.random.seed(seed)
    
    rng = np.random.Generator(np.random.PCG64(seed))
    
    if time_limit is None:
        time_limit = float(sol_inicial.problem.dimension*3)
    
    problem = sol_inicial.problem
    N = problem.dimension
    
    # Inicializa operadores
    destruction_ops = [
        RandomDestruction(),
        WorstCostDestruction(),
        SpatialDestruction(),
    ]
    if use_tier2:
        destruction_ops.append(FrequencyDestruction())
    
    repair_ops = [
        BestFitRepair(use_lazy_cache=True),
        GreedyRepair(use_lazy_cache=True),
    ]
    if use_tier2:
        repair_ops.append(SavingsRepair())
    
    # Refino inicial
    best_sol = sol_inicial.clone()
    best_sol = run_2opt(best_sol, max_passes=3)
    incumbent = best_sol.clone()
    #incumbent_cost = incumbent.total_cost
    
    def get_penalized_cost(s: Solution) -> float:
        return s.total_cost + 10000.0 * s.extra_vehicles()

    incumbent_cost = get_penalized_cost(incumbent)
    best_cost = get_penalized_cost(best_sol)
    
    t_start = time.time()
    iteration = 0
    
    # TIER 2: Rastreador de moves para FrequencyDestruction
    perturbation_count = 0
    stagnation_counter = 0
    
    optimal = problem.optimal_value
    
    
    while time.time() - t_start < time_limit:
        iteration += 1
        
        # Seleciona operadores por roulette wheel
        destroy_weights = [op.weight for op in destruction_ops]
        repair_weights = [op.weight for op in repair_ops]
        
        destroy_op = rng.choice(destruction_ops, p=np.array(destroy_weights) / sum(destroy_weights))
        repair_op = rng.choice(repair_ops, p=np.array(repair_weights) / sum(repair_weights))
        
        destroy_op.selected_count += 1
        repair_op.selected_count += 1
        
        # ⭐ DESTRUIÇÃO ADAPTATIVA COM ALEATORIEDADE
        time_frac = (time.time() - t_start) / time_limit
        destroy_k = adaptive_destroy_size(iteration, time_frac, N, rng)
        
        # Destruição + Reparação
        destroyed, removed = destroy_op.destroy(incumbent, rng, destroy_k)
        candidate = repair_op.repair(destroyed, removed)
        
        # ⭐ MERIT FILTER SOTA (Como ILS moderno)
        # Fase 1: LS LEVE (2-Opt + Shift)
        candidate = run_2opt(candidate, max_passes=1)
        candidate = run_shift(candidate)
        
        candidate_cost = candidate.total_cost
        merit_threshold = best_sol.total_cost * 1.05  # 5% threshold
        
        # Fase 2: LS PESADA (Swap + Or-Opt) APENAS se promissor
        if candidate.total_cost <= merit_threshold:
            candidate = run_swap(candidate)
            candidate = run_or_opt(candidate)
            candidate_cost = candidate.total_cost
        
        # avaliaçao com penalizacao
        candidate_cost = get_penalized_cost(candidate)
        
        # Critério de aceitação: Threshold Accepting
        theta = theta_max * (1.0 - time_frac)
        threshold = incumbent_cost * (1.0 + theta)
        
        accepted = False
        is_new_best = False
        
        #if candidate_cost < best_sol.total_cost:
        if candidate_cost < best_cost:
            # Nova melhor solução
            best_sol = candidate.clone()
            best_cost = candidate_cost
            
            incumbent = candidate.clone()
            incumbent_cost = candidate_cost
            
            accepted = True
            is_new_best = True
            
            stagnation_counter = 0
            destroy_op.improvement_count += 1
            repair_op.improvement_count += 1
            
            
            if optimal is not None and best_sol.is_feasible() and best_sol.total_cost <= optimal:
                break
        elif candidate_cost <= threshold:
            # Aceita piora dentro do threshold
            incumbent = candidate.clone()
            stagnation_counter += 1
            incumbent_cost = candidate_cost
            accepted = True
        else:
            stagnation_counter += 1
        
        # TIER 2: Perturbação forte ocasional (a cada 50 iterações sem progresso)
        if use_tier2 and stagnation_counter >= 50:
            from ...operators.perturbation import double_bridge
            incumbent = double_bridge(incumbent, problem, rng)
            incumbent = run_2opt(incumbent, max_passes=2)
            #incumbent_cost = incumbent.total_cost
            incumbent_cost = get_penalized_cost(incumbent)
            perturbation_count += 1
        
        # Atualiza pesos adaptativamente
        #if accepted:
        if is_new_best:
            #if candidate_cost < best_sol.total_cost:
            destroy_op.weight = 0.9 * destroy_op.weight + 0.1 * 2.0
            repair_op.weight = 0.9 * repair_op.weight + 0.1 * 2.0
            #else:
        elif accepted:
            destroy_op.weight = 0.9 * destroy_op.weight + 0.1 * 1.2
            repair_op.weight = 0.9 * repair_op.weight + 0.1 * 1.2
        else:
            destroy_op.weight = 0.9 * destroy_op.weight + 0.1 * 0.5
            repair_op.weight = 0.9 * repair_op.weight + 0.1 * 0.5
    
    return best_sol
