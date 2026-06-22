"""
Motor de Busca Adaptativa de Vizinhança Larga (ALNS) para o CVRP.

Implementa ALNS com:
  - Operadores de destruição: random, worstcost, frequência
  - Operadores de reparação: greedy, best-fit
  - Pesos adaptativos baseados em histórico de qualidade
  - Critério de aceitação: threshold accepting + Metropolis (opcional)

Integração com Simulated Annealing (SA)
----------------------------------------
O ALNS pode usar o critério de aceitação de Metropolis do SA, permitindo
que a busca explore pioras com probabilidade controlada por temperatura:

    P(aceitar) = exp(-delta_cost / T)

onde delta_cost > 0 é a piora e T é a temperatura decrescente.
"""
from __future__ import annotations

import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

import math
import random
import time
from typing import Callable, List, Optional, Tuple

import numpy as np

from local_search import run_2opt
from parser import ProblemInstance
from solution import Solution
from utils import is_optimal_reached


# ─── Função de Garantia de Cobertura ─────────────────────────────────────────

def _ensure_full_coverage_alns(sol: Solution) -> Solution:
    """
    Garante que TODOS os clientes estão visitados (cobertura obrigatória).
    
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
        
        # Coleta todos os clientes (list comprehension otimizado)
        all_clients = [c for route in destroyed.routes for c in route]
        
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


class ShawRuinDestruction(DestructionOperator):
    """
    Shaw Ruin: Remove clientes similares (vizinhança coesa).
    
    Similaridade baseada em:
    - Distância Euclidiana
    - Demanda (volume)
    - Sequência na rota
    """
    
    def __init__(self):
        super().__init__("shaw_ruin")
    
    def destroy(self, sol: Solution, rng: np.random.Generator, k: int) -> Tuple[Solution, List[int]]:
        dist = sol.problem.dist_matrix
        demands = sol.problem.demands
        destroyed = sol.clone()
        removed_clients = []
        
        # Seleciona seed aleatório
        all_clients = [c for route in sol.routes for c in route]
        if not all_clients:
            return destroyed, removed_clients
        
        seed = rng.choice(all_clients)
        removed_clients.append(seed)
        
        # Remove seed
        for r_idx, route in enumerate(destroyed.routes):
            if seed in route:
                pos = route.index(seed)
                route.pop(pos)
                destroyed.route_demands[r_idx] -= demands[seed]
                break
        
        # Encontra clientes similares ao seed
        similarity_scores = {}
        for client in all_clients:
            if client == seed or client in removed_clients:
                continue
            
            # Similaridade: combinação de distância + demanda
            dist_similarity = -dist[seed][client]
            demand_diff = abs(demands[seed] - demands[client])
            demand_similarity = -demand_diff
            
            # Score combinado (ponderado)
            similarity = 0.7 * dist_similarity + 0.3 * demand_similarity
            similarity_scores[client] = similarity
        
        # Remove k-1 clientes mais similares
        if similarity_scores:
            similar_clients = sorted(similarity_scores.keys(),
                                    key=lambda c: similarity_scores[c],
                                    reverse=True)[:k-1]
            
            for client in similar_clients:
                for r_idx, route in enumerate(destroyed.routes):
                    if client in route:
                        pos = route.index(client)
                        route.pop(pos)
                        destroyed.route_demands[r_idx] -= demands[client]
                        removed_clients.append(client)
                        break
        
        return destroyed, removed_clients


class RouteRemovalDestruction(DestructionOperator):
    """
    Route Removal: Remove rotas inteiras para reorganização.
    
    Estratégia: Seleciona rotas com maior custo ou desequilíbrio,
    remove todos os clientes e permite reinserção estratégica.
    """
    
    def __init__(self):
        super().__init__("route_removal")
    
    def destroy(self, sol: Solution, rng: np.random.Generator, k: int) -> Tuple[Solution, List[int]]:
        destroyed = sol.clone()
        removed_clients = []
        
        # Número de rotas a remover
        num_routes_to_remove = max(1, int(np.ceil(len(destroyed.routes) * 0.15)))
        
        # Estratégia: Remover rotas com maior custo
        route_costs = []
        for r_idx, route in enumerate(sol.routes):
            route_cost = 0
            for pos in range(len(route)):
                prev_n = route[pos - 1] if pos > 0 else 0
                next_n = route[pos + 1] if pos < len(route) - 1 else 0
                curr_n = route[pos]
                route_cost += sol.problem.dist_matrix[prev_n][curr_n]
            route_costs.append((r_idx, route_cost))
        
        # Seleciona piores rotas (maior custo)
        worst_routes = sorted(route_costs, key=lambda x: x[1], reverse=True)[:num_routes_to_remove]
        
        # Remove clientes dessas rotas
        for r_idx, _ in worst_routes:
            for client in destroyed.routes[r_idx]:
                removed_clients.append(client)
            destroyed.routes[r_idx] = []
            destroyed.route_demands[r_idx] = 0
        
        # Limpa rotas vazias
        destroyed.routes = [r for r in destroyed.routes if r]
        destroyed.route_demands = [d for d in destroyed.route_demands if d > 0]
        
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
    
    NÃO força inserção violando capacidade. Clientes não atendidos 
    resultam em penalidade via get_penalized_cost().
    """
    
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
            
            # Fase 1: Tenta inserir em rota existente respeitando capacidade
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
            
            # Fase 2: Se não achou rota viável, tenta criar nova (respeitando max_vehicles)
            if best_route_idx == -1:
                if len(repaired.routes) < problem.max_vehicles:
                    repaired.routes.append([client])
                    repaired.route_demands.append(problem.demands[client])
                # else: cliente fica unvisited (penalidade aplicada)
            else:
                repaired.routes[best_route_idx].insert(best_pos, client)
                repaired.route_demands[best_route_idx] += problem.demands[client]
        
        # Clientes não atendidos (unvisited) resultam em penalidade
        return repaired


class ForceInsertionRepair(RepairOperator):
    """
    Operador especializado que tenta maximizar cobertura de clientes.

    Estratégia:
    1. Tenta inserir em posição de menor custo em qualquer rota (respeitando capacidade)
    2. Se nenhuma rota viável encontrada:
       - Se há espaço de veículos: cria nova rota
       - Senão: cliente fica unvisited (penalidade via get_penalized_cost)
    
    NÃO força inserção violando capacidade.
    """

    def __init__(self):
        super().__init__("force_insertion")

    def repair(self, sol: Solution, removed_clients: List[int]) -> Solution:
        """Reinsere clientes respeitando viabilidade."""
        dist = sol.problem.dist_matrix
        repaired = sol.clone()
        problem = sol.problem

        for client in removed_clients:
            best_route_idx = -1
            best_pos = -1
            best_insert_cost = float('inf')
            
            # Fase 1: Tenta inserir em rota existente respeitando capacidade
            for r_idx in range(len(repaired.routes)):
                if repaired.route_demands[r_idx] + problem.demands[client] > problem.capacity:
                    continue  # Pula rotas já sobre-capacidade
                
                route = repaired.routes[r_idx]
                for pos in range(len(route) + 1):
                    prev_n = route[pos - 1] if pos > 0 else 0
                    next_n = route[pos] if pos < len(route) else 0
                    
                    insert_cost = dist[prev_n][client] + dist[client][next_n] - dist[prev_n][next_n]
                    
                    if insert_cost < best_insert_cost:
                        best_insert_cost = insert_cost
                        best_route_idx = r_idx
                        best_pos = pos

            # Fase 2: Se não achou rota viável, tenta criar nova rota
            if best_route_idx == -1 and len(repaired.routes) < problem.max_vehicles:
                repaired.routes.append([client])
                repaired.route_demands.append(problem.demands[client])
                continue
            
            # Fase 3: Executa inserção (se encontrou espaço viável)
            if best_route_idx >= 0:
                repaired.routes[best_route_idx].insert(best_pos, client)
                repaired.route_demands[best_route_idx] += problem.demands[client]
            # else: cliente fica unvisited (penalidade aplicada)
        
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
            
            # Fase 2: Se não achou rota viável, tenta criar nova rota
            if best_route_idx == -1:
                if len(repaired.routes) < problem.max_vehicles:
                    repaired.routes.append([client])
                    repaired.route_demands.append(problem.demands[client])
                # else: cliente fica unvisited (penalidade aplicada)
            else:
                repaired.routes[best_route_idx].insert(best_pos, client)
                repaired.route_demands[best_route_idx] += problem.demands[client]
        
        return repaired


# ─── Critério de Aceitação: Metropolis (Integração com SA) ──────────────────

def _metropolis_accept(delta_cost: int, temperature: float) -> bool:
    """
    Critério de Metropolis para aceitação de movimentos com Simulated Annealing.

    Baseado no critério de aceitação do SA:
    - Se delta_cost <= 0: aceita (melhoria ou indiferente).
    - Se delta_cost > 0: aceita com probabilidade exp(-delta_cost / T).

    Parameters
    ----------
    delta_cost : int
        Diferença de custo: candidate_cost - incumbent_cost.
        Se negativo, é melhoria; se positivo, é piora.
    temperature : float
        Temperatura atual (resfriamento geométrico).
        T alto → tolera pioras; T baixo → guloso.

    Returns
    -------
    bool
        True para aceitar, False para rejeitar.
    """
    if delta_cost <= 0:
        return True  # Sempre aceita melhoria
    
    if temperature < 1e-6:
        return False  # Evita overflow
    
    # Metropolis: P = exp(-delta / T)
    probability = math.exp(-delta_cost / temperature)
    return random.random() < probability


def _metropolis_accept(delta_cost: int, temperature: float) -> bool:
    """
    Critério de Metropolis para aceitação de movimentos.

    Baseado no critério de aceitação do Simulated Annealing:
    - Se delta_cost <= 0: aceita (melhoria ou indiferente).
    - Se delta_cost > 0: aceita com probabilidade exp(-delta_cost / T).

    Parameters
    ----------
    delta_cost : int
        Diferença de custo: candidate_cost - incumbent_cost.
        Se negativo, é melhoria; se positivo, é piora.
    temperature : float
        Temperatura atual do resfriamento. Valores maiores → maior tolerância
        a pioras. Valores menores → mais guloso.

    Returns
    -------
    bool
        True se o movimento deve ser aceito, False caso contrário.

    Notes
    -----
    O critério de Metropolis é fundamental para exploração:
    - T alta (início): aceita pioras com alta probabilidade.
    - T baixa (fim): aceit apenas pequenas pioras ou melhorias.
    - Integra-se ao ALNS permitindo escapar de ótimos locais
      enquanto usa a diversidade dos operadores de destruição/reparação.
    """
    if delta_cost <= 0:
        return True  # Sempre aceita melhoria
    
    # Se temperature é muito pequena, evita overflow em exp()
    if temperature < 1e-6:
        return False
    
    # Critério de Metropolis: P = exp(-delta / T)
    probability = math.exp(-delta_cost / temperature)
    return random.random() < probability


# ─── Motor Principal ──────────────────────────────────────────────────────────

def run_alns(
    sol_inicial: Solution,
    time_limit: Optional[float] = None,
    seed: Optional[int] = None,
    destroy_size: float = 0.2,
    theta_max: float = 0.05,
    use_metropolis: bool = True,
    T_initial: Optional[float] = None,
    cooling_rate: float = 0.9995,
) -> Solution:
    """
    Executa ALNS (Adaptive Large Neighborhood Search) no CVRP com suporte a Metropolis.

    O ALNS combina destruição/reparação adaptativa com critério de aceitação flexível:
    - Threshold Accepting (padrão): aceita pioras até theta_max * custo_incumbente.
    - Metropolis (opcional): aceita pioras com probabilidade exp(-delta / T), integrando
      com Simulated Annealing para melhor exploração do espaço de soluções.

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
        Aceitação de pioras (Threshold): até theta_max * custo_incumbente. 
        Padrão: 0.05 (5%). Ignorado se use_metropolis=True.
    use_metropolis : bool, optional
        Se True, usa critério de Metropolis (SA) para aceitação.
        Se False, usa Threshold Accepting. Padrão: True.
    T_initial : float, optional
        Temperatura inicial para Metropolis. Padrão: 10 * cost_inicial.
        Ignorado se use_metropolis=False.
    cooling_rate : float, optional
        Taxa de resfriamento: T *= cooling_rate a cada iteração.
        Padrão: 0.9995. Ignorado se use_metropolis=False.
    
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
       d. Aceita baseado em Metropolis (SA) ou Threshold Accepting.
       e. Atualiza pesos dos operadores baseado em sucesso.
    """
    if seed is not None:
        random.seed(seed)
        np.random.seed(seed)
    
    rng = np.random.Generator(np.random.PCG64(seed))
    
    if time_limit is None:
        time_limit = float(sol_inicial.problem.dimension *3)
    
    problem = sol_inicial.problem
    N = problem.dimension
    destroy_k = max(2, int(destroy_size * N))
    
    # Inicializa operadores
    destruction_ops = [
        RandomDestruction(), 
        WorstCostDestruction(),
        ShawRuinDestruction(),
        RouteRemovalDestruction()
    ]
    repair_ops = [BestFitRepair(), GreedyRepair(), ForceInsertionRepair()]
    
    # Refino inicial
    best_sol = sol_inicial.clone()
    best_sol = run_2opt(best_sol, max_passes=3)
    incumbent = best_sol.clone()
    incumbent_cost = incumbent.total_cost
    
    # ── Inicialização de Metropolis (SA) ──────────────────────────────────────
    if use_metropolis:
        if T_initial is None:
            # Temperatura inicial: 10% do custo da solução inicial
            T_initial = 0.1 * best_sol.total_cost
        T = T_initial
        cooling_rate = 0.996  # Taxa de resfriamento por iteração (T *= cooling_rate)
    
    t_start = time.time()
    iteration = 0
    
    while time.time() - t_start < time_limit:
        iteration += 1
        
        # Early stopping: verifica a cada iteração se BKS foi alcançado
        # (para parar instantaneamente ao encontrar o ótimo)
        if is_optimal_reached(best_sol.total_cost, problem):
            break
        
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
        candidate = run_2opt(candidate, max_passes=1)
        
        # ✅ NOVO: Usar penalidade para soluções inviáveis
        # Se inviável: calcula custo com penalidade
        # Se viável: usa custo normal
        if candidate.is_feasible():
            candidate_cost = candidate.total_cost
            is_candidate_feasible = True
        else:
            candidate_cost = candidate.get_penalized_cost(penalty_factor=1000.0)
            is_candidate_feasible = False
        
        # De forma similar para incumbent
        if incumbent.is_feasible():
            incumbent_cost_for_comparison = incumbent.total_cost
        else:
            incumbent_cost_for_comparison = incumbent.get_penalized_cost(penalty_factor=1000.0)
        
        # ── Critério de aceitação: Metropolis (SA) ou Threshold ──────────────
        if use_metropolis:
            # Usa critério de Metropolis: aceita pioras com probabilidade T-dependente
            delta_cost = candidate_cost - incumbent_cost_for_comparison
            accept_move = _metropolis_accept(delta_cost, T)
        else:
            # Usa Threshold Accepting: aceita pioras até theta * custo
            time_frac = (time.time() - t_start) / time_limit
            theta = theta_max * (1.0 - time_frac)  # Vai de theta_max a 0
            threshold = incumbent_cost_for_comparison * (1.0 + theta)
        
        accepted = False
        # Melhor solução encontrada (se viável E melhor, ou se viável E anterior era inviável)
        best_cost_comparable = best_sol.get_penalized_cost() if not best_sol.is_feasible() else best_sol.total_cost
        
        if candidate_cost < best_cost_comparable:
            # Nova melhor solução
            best_sol = candidate.clone()
            incumbent = candidate.clone()
            incumbent_cost = candidate_cost
            accepted = True
            destroy_op.improvement_count += 1
            repair_op.improvement_count += 1
            
            # Early stopping: ótimo atingido (apenas se viável)
            if is_candidate_feasible and is_optimal_reached(candidate.total_cost, problem):
                break
        elif use_metropolis:
            # Usa critério de Metropolis para pioras (já calculado acima)
            if accept_move:
                incumbent = candidate.clone()
                incumbent_cost = candidate_cost
                accepted = True
        elif candidate_cost <= threshold:
            # Usa Threshold Accepting: aceita piora dentro do threshold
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
        
        # ── Resfriamento da temperatura (Metropolis) ─────────────────────────
        if use_metropolis:
            T *= cooling_rate
    
    # Garante cobertura total antes de retornar
    best_sol = _ensure_full_coverage_alns(best_sol)
    return best_sol


# ─── Wrapper de Classe para Interface Uniforme ─────────────────────────────────

class ALNS:
    """Wrapper da função run_alns para interface uniforme com outros algoritmos."""
    
    def solve(self, problem: ProblemInstance, time_limit: float = None, **kwargs) -> Solution:
        """Resolve o problema usando ALNS."""
        if time_limit is None:
            time_limit = float(problem.dimension *3)
        
        # Construção inicial (Clarke-Wright)
        from construction import clarke_wright
        sol_inicial = clarke_wright(problem)
        
        return run_alns(sol_inicial, time_limit=time_limit, **kwargs)
