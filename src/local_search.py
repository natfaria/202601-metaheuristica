"""
Módulo de Busca Local para refinamento de soluções do CVRP.
"""
from solution import Solution

def run_2opt(solution: Solution) -> Solution:
    """
    Aplica a heurística 2-Opt em cada rota da solução para reduzir a distância.
    O 2-Opt tenta inverter segmentos da rota para eliminar cruzamentos.
    
    Returns:
        Solution: A solução (potencialmente) melhorada.
    """
    improved = True
    while improved:
        improved = False
        
        for r_idx in range(len(solution.routes)):
            route = solution.routes[r_idx]
            if len(route) < 3: # Precisa de pelo menos 3 nós para tentar inverter
                continue
                
            best_route_cost = solution.problem.calculate_route_cost(route)
            
            # Testa todas as combinações de inversão de segmentos (i, j)
            for i in range(len(route) - 1):
                for j in range(i + 1, len(route)):
                    # Cria uma nova rota invertendo o segmento entre i e j
                    new_route = route[:i] + route[i:j+1][::-1] + route[j+1:]
                    new_cost = solution.problem.calculate_route_cost(new_route)
                    
                    if new_cost < best_route_cost:
                        solution.routes[r_idx] = new_route
                        best_route_cost = new_cost
                        improved = True
        
        if improved:
            solution.calculate_cost()
            
    return solution

if __name__ == "__main__":
    import os
    from parser import read_vrp_instance
    from construction import clarke_wright
    
    test_path = "instances/A/A-n32-k5.vrp"
    
    if os.path.exists(test_path):
        problem = read_vrp_instance(test_path)
        # 1. Gera solução inicial
        sol = clarke_wright(problem)
        custo_inicial = sol.total_cost
        
        print(f"Custo antes da Busca Local: {custo_inicial}")
        
        # 2. Refina com Busca Local
        refined_sol = run_2opt(sol)
        
        print(f"Custo após 2-Opt: {refined_sol.total_cost}")
        print(f"Melhoria real: {custo_inicial - refined_sol.total_cost}")
    else:
        print("Instância não encontrada.")