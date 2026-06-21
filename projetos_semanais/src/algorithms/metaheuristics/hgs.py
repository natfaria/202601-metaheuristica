"""
HGS (Hybrid Genetic Search) para CVRP — GA com Elite Pool e Biased Fitness.

Extensão do GA clássico com:
- Elite pool: armazena top-K soluções viáveis encontradas globalmente
- Biased fitness: favorece soluções viáveis e diversas
- Reinserção elitista: reinsere elite em gerações determinísticas
"""
from __future__ import annotations

from typing import List, Optional, Tuple
from core.solution import Solution
from core.objective import get_total_cost
from core.parser import ProblemInstance


class ElitePool:
    """
    Pool de elite — armazena top-K soluções viáveis e não-dominadas.
    
    Métricas de ranking:
    1. Viabilidade (crítico)
    2. Custo total
    3. Número de rotas
    
    Soluções infeasíveis podem estar presentes se pool não tiver K viáveis ainda.
    """
    
    def __init__(self, problem: ProblemInstance, pool_size: int = 10):
        self.problem = problem
        self.pool_size = pool_size
        self.pool: List[Tuple[Solution, float, int, bool]] = []
        # (solução, custo, num_rotas, is_feasible)
    
    def add(self, sol: Solution) -> bool:
        """
        Tenta adicionar solução ao pool.
        Retorna True se aceitou (melhor que worst no pool ou pool não cheio).
        """
        is_feas = sol.is_feasible()
        cost = get_total_cost(sol.routes, self.problem)
        num_routes = len(sol.routes)
        entry = (sol.clone(), cost, num_routes, is_feas)
        
        # Se pool cheio, comparar com pior
        if len(self.pool) >= self.pool_size:
            # Ranking: viáveis > inviáveis; dentre viáveis: menor custo
            worst_idx = self._rank_worst()
            _, worst_cost, _, worst_feas = self.pool[worst_idx]
            
            # Aceitar se melhor que worst
            if is_feas and not worst_feas:
                # Sempre aceita viável sobre inviável
                self.pool[worst_idx] = entry
                return True
            elif is_feas and worst_feas:
                if cost < worst_cost:
                    self.pool[worst_idx] = entry
                    return True
            elif not is_feas and not worst_feas:
                if cost < worst_cost:  # melhor infeasível
                    self.pool[worst_idx] = entry
                    return True
            return False
        else:
            # Pool não cheio, sempre aceita
            self.pool.append(entry)
            return True
    
    def _rank_worst(self) -> int:
        """Retorna índice da pior solução no pool."""
        def sort_key(item):
            _, cost, _, is_feas = item
            return (not is_feas, cost)  # (False, inf) < (True, cost)
        worst_idx = max(range(len(self.pool)), key=lambda i: sort_key(self.pool[i]))
        return worst_idx
    
    def best(self) -> Optional[Solution]:
        """Retorna melhor solução viável, ou None se pool vazio."""
        feasibles = [sol for sol, _, _, is_feas in self.pool if is_feas]
        if feasibles:
            return min(feasibles, key=lambda s: get_total_cost(s.routes, self.problem))
        return None
    
    def sample(self, k: int = 1) -> List[Solution]:
        """Amostra k soluções aleatoriamente (com reposição)."""
        import random
        if not self.pool:
            return []
        return [random.choice(self.pool)[0] for _ in range(k)]
    
    def diversity_score(self, sol: Solution) -> float:
        """
        Mede dissimilaridade média de sol com pool.
        Baseado em Hamming distance do Giant Tour (número de posições diferentes).
        Retorna valor em [0, 1]: 1 = máxima diversidade, 0 = idêntico.
        """
        if not self.pool:
            return 1.0
        from operators.decoders import solution_to_tour
        sol_tour = solution_to_tour(sol)
        distances = []
        for pool_sol, _, _, _ in self.pool:
            pool_tour = solution_to_tour(pool_sol)
            # Hamming distance (posições diferentes)
            hamming = sum(1 for a, b in zip(sol_tour, pool_tour) if a != b)
            distances.append(hamming / len(sol_tour))
        return sum(distances) / len(distances)


def biased_fitness(
    sol: Solution,
    precomputed_cost: Optional[int] = None,
    elite_pool: Optional[ElitePool] = None,
    diversity_weight: float = 0.01,
) -> float:
    """
    Fitness com viés: penaliza infeasível, recompensa diversidade.
    
    fitness = base_fitness + diversity_bonus
    
    onde:
    - base_fitness = custo + penalidades (do GA clássico)
    - diversity_bonus = -diversity_weight * diversity_score(elite_pool)
      (negativo porque queremos minimizar, então desconto se diverso)
    """
    from core.objective import get_total_cost
    
    k = sol.problem.min_vehicles or 0
    if precomputed_cost is None:
        cost = get_total_cost(sol.routes, sol.problem)
    else:
        cost = precomputed_cost
    
    n_extra = max(0, len(sol.routes) - k)
    base_fitness = cost
    if n_extra > 0:
        base_fitness += 5000 * n_extra
    
    # Bônus de diversidade: favorece soluções afastadas do pool
    if elite_pool is not None and elite_pool.pool:
        div_score = elite_pool.diversity_score(sol)
        # Desconto negativo: se sol é diversa, fitness diminui (melhor)
        base_fitness -= diversity_weight * div_score * 100
    
    return base_fitness
