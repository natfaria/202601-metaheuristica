"""
Módulo responsável pelas Heurísticas Construtivas.
Gera uma solução inicial viável a partir dos dados brutos do problema.
"""
from typing import List, Tuple
from parser import ProblemInstance, read_vrp_instance
from solution import Solution

def calculate_savings(problem: ProblemInstance) -> List[Tuple[int, int, int]]:
    """Calcula a lista de economias (savings) ordenada de forma decrescente."""
    savings = []
    dist = problem.dist_matrix
    n = problem.dimension
    
    for i in range(1, n):
        for j in range(i + 1, n):
            s = dist[0][i] + dist[0][j] - dist[i][j]
            savings.append((s, i, j))
            
    savings.sort(key=lambda x: x[0], reverse=True)
    return savings

def clarke_wright(problem: ProblemInstance) -> Solution:
    """Algoritmo de Clarke & Wright (Savings)."""
    solution = Solution(problem)
    savings_list = calculate_savings(problem)
    
    # Mapeia qual índice da lista "solution.routes" o cliente pertence
    node_to_route_idx = {i: i - 1 for i in range(1, problem.dimension)}
    
    for saving, i, j in savings_list:
        idx_i = node_to_route_idx[i]
        idx_j = node_to_route_idx[j]
        
        if idx_i == idx_j:
            continue
            
        if solution.route_demands[idx_i] + solution.route_demands[idx_j] > problem.capacity:
            continue
            
        route_i = solution.routes[idx_i]
        route_j = solution.routes[idx_j]
        
        # Restrição de Extremidades
        is_i_start, is_i_end = (route_i[0] == i), (route_i[-1] == i)
        is_j_start, is_j_end = (route_j[0] == j), (route_j[-1] == j)
        
        if not (is_i_start or is_i_end) or not (is_j_start or is_j_end):
            continue
            
        # Merge das rotas
        if is_i_end and is_j_start:
            new_route = route_i + route_j
        elif is_i_start and is_j_end:
            new_route = route_j + route_i
        elif is_i_end and is_j_end:
            new_route = route_i + list(reversed(route_j))
        elif is_i_start and is_j_start:
            new_route = list(reversed(route_i)) + route_j
        else:
            continue
            
        solution.routes[idx_i] = new_route
        solution.route_demands[idx_i] += solution.route_demands[idx_j]
        
        # Invalida a rota antiga
        solution.routes[idx_j] = []
        solution.route_demands[idx_j] = 0
        
        # Atualiza o mapeamento de TODOS os nós da nova rota
        for node in new_route:
            node_to_route_idx[node] = idx_i
            
    # Limpeza final
    solution.routes = [r for r in solution.routes if len(r) > 0]
    solution.route_demands = [d for d in solution.route_demands if d > 0]
    
    # REMOVIDO: solution.calculate_cost() 
    # Agora o custo é acessado via property sol.total_cost no print
    
    return solution

if __name__ == "__main__":
    import os
    test_path = "instances/A/A-n32-k5.vrp"
    if os.path.exists(test_path):
        problem_data = read_vrp_instance(test_path)
        constructed_sol = clarke_wright(problem_data)
        
        print(f"--- Heurística Construtiva: {problem_data.name} ---")
        # O acesso abaixo aciona a função do objective.py automaticamente (via property)
        print(f"Custo Final: {constructed_sol.total_cost}") 
        print(f"Nº de Rotas: {len(constructed_sol.routes)}")
        print(f"Viável? {constructed_sol.is_feasible()}")
    else:
        print("Instância não encontrada.")