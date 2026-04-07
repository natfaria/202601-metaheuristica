"""
Módulo de Busca Local para refinamento de soluções do CVRP.
Implementa o movimento Intra-Route 2-Opt.
"""
from solution import Solution
from objective import get_route_cost

def run_2opt(solution: Solution) -> Solution:
    """
    Aplica a heurística 2-Opt em cada rota da solução para reduzir a distância.
    O 2-Opt tenta inverter segmentos da rota para eliminar cruzamentos.
    """
    improved = True
    problem = solution.problem
    
    while improved:
        improved = False
        
        for r_idx in range(len(solution.routes)):
            route = solution.routes[r_idx]
            
            # Para o 2-opt fazer sentido, a rota precisa de pelo menos 2 clientes
            if len(route) < 2:
                continue
                
            # Busca o custo da rota atual usando o módulo objective
            best_route_cost = get_route_cost(route, problem)
            
            # Testa todas as combinações de inversão de segmentos (i, j)
            for i in range(len(route) - 1):
                for j in range(i + 1, len(route)):
                    # Cria uma nova rota invertendo o segmento entre os índices i e j
                    # Ex: [A, B, C, D] com i=1, j=2 -> [A, C, B, D]
                    new_route = route[:i] + route[i:j+1][::-1] + route[j+1:]
                    
                    # Avalia apenas a rota modificada (muito mais rápido!)
                    new_cost = get_route_cost(new_route, problem)
                    
                    if new_cost < best_route_cost:
                        solution.routes[r_idx] = new_route
                        best_route_cost = new_cost
                        improved = True
        
        # Não precisamos chamar calculate_cost(). 
        # Na próxima vez que acessarmos solution.total_cost, o valor estará certo.
            
    return solution

if __name__ == "__main__":
    import os
    from parser import read_vrp_instance
    from construction import clarke_wright
    
    test_path = "instances/A/A-n32-k5.vrp"
    
    if os.path.exists(test_path):
        problem_data = read_vrp_instance(test_path)
        
        # 1. Gera solução inicial (Clarke & Wright)
        sol = clarke_wright(problem_data)
        custo_inicial = sol.total_cost
        
        print(f"--- Refinamento de Solução ---")
        print(f"Custo inicial (C&W): {custo_inicial}")
        
        # 2. Refina com Busca Local
        refined_sol = run_2opt(sol)
        
        print(f"Custo após 2-Opt: {refined_sol.total_cost}")
        print(f"Melhoria total: {custo_inicial - refined_sol.total_cost}")
        print(f"Viável? {refined_sol.is_feasible()}")
    else:
        print("Instância não encontrada para teste.")