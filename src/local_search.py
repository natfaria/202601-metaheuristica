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
            
    return solution

def run_shift(solution: Solution) -> Solution:
    """
    Tenta mover um cliente de uma rota para outra (Inter-Route Shift).
    Testa todas as inserções possíveis em todas as rotas vizinhas.
    """
    improved = True
    problem = solution.problem
    
    while improved:
        improved = False
        
        # Testa cada par de rotas (Rota de Origem e Rota de Destino)
        for idx_origem in range(len(solution.routes)):
            for idx_destino in range(len(solution.routes)):
                if idx_origem == idx_destino:
                    continue
                
                route_origem = solution.routes[idx_origem]
                route_destino = solution.routes[idx_destino]
                
                # Para cada cliente na rota de origem...
                for i, cliente in enumerate(route_origem):
                    # 1. Verifica restrição de capacidade na rota de destino
                    if solution.route_demands[idx_destino] + problem.demands[cliente] > problem.capacity:
                        continue
                    
                    # Custo atual das duas rotas envolvidas
                    custo_atual_par = get_route_cost(route_origem, problem) + \
                                      get_route_cost(route_destino, problem)
                    
                    # 2. Tenta inserir o cliente em cada posição possível da rota de destino
                    for j in range(len(route_destino) + 1):
                        temp_origem = route_origem[:i] + route_origem[i+1:]
                        temp_destino = route_destino[:j] + [cliente] + route_destino[j:]
                        
                        novo_custo_par = get_route_cost(temp_origem, problem) + \
                                         get_route_cost(temp_destino, problem)
                        
                        # 3. Se melhorou, oficializa a mudança
                        if novo_custo_par < custo_atual_par:
                            solution.routes[idx_origem] = temp_origem
                            solution.routes[idx_destino] = temp_destino
                            solution.route_demands[idx_origem] -= problem.demands[cliente]
                            solution.route_demands[idx_destino] += problem.demands[cliente]
                            improved = True
                            break
                    if improved: break
                if improved: break
                
        # Limpeza: se uma rota ficou vazia, será removida na próxima iteração do loop principal
        if improved:
            solution.routes = [r for r in solution.routes if r]
            solution.route_demands = [d for d in solution.route_demands if d > 0]
            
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

        # 3. Tenta Shift Inter-Route
        sol = run_shift(sol)
        print(f"Custo após Shift (Inter): {sol.total_cost}")

        print(f"Melhoria total: {custo_inicial - refined_sol.total_cost}")
        print(f"Viável? {refined_sol.is_feasible()}")
    else:
        print("Instância não encontrada para teste.")