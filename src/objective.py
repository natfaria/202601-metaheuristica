"""
Módulo responsável pelo cálculo da Função Objetivo e Avaliação de Movimentos.
"""
from typing import List
from parser import ProblemInstance

def get_route_cost(route: List[int], problem: ProblemInstance) -> int:
    """Calcula o custo total de uma única rota (incluindo depósito)."""
    if not route:
        return 0
    
    dist = problem.dist_matrix
    cost = dist[0][route[0]]  # Depósito -> Primeiro
    
    for i in range(len(route) - 1):
        cost += dist[route[i]][route[i+1]]
        
    cost += dist[route[-1]][0]  # Último -> Depósito
    return cost

def get_total_cost(routes: List[List[int]], problem: ProblemInstance) -> int:
    """Calcula o custo total de todas as rotas da solução."""
    return sum(get_route_cost(r, problem) for r in routes)