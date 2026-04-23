"""
Módulo de Busca Local para refinamento de soluções do CVRP.
Implementa os movimentos Intra-Route 2-Opt, Inter-Route Shift e Inter-Route Swap.
"""
from solution import Solution
from objective import get_route_cost

def run_2opt(solution: Solution) -> Solution:
    """
    Refina cada rota da solução com a heurística intra-rota 2-Opt.

    Em cada iteração, testa todas as combinações de inversão de segmento
    ``(i, j)`` dentro de cada rota. Aplica a inversão assim que um
    movimento de melhoria é encontrado (First Improvement por rota),
    reiniciando o laço externo até estabilidade global.

    Parameters
    ----------
    solution : Solution
        Solução a ser refinada. Modificada in-place.

    Returns
    -------
    Solution
        A mesma instância de ``solution`` após convergência do 2-Opt.

    Notes
    -----
    A heurística 2-Opt não altera ``route_demands``, pois apenas reordena
    clientes dentro da mesma rota.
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
    Refina a solução com a heurística inter-rota Shift (1,0).

    Tenta remover um cliente de uma rota de origem e inseri-lo em todas
    as posições possíveis de uma rota de destino. Aplica o primeiro
    movimento que reduzir o custo combinado do par de rotas
    (First Improvement) e reinicia a varredura.

    Parameters
    ----------
    solution : Solution
        Solução a ser refinada. Modificada in-place.

    Returns
    -------
    Solution
        A mesma instância de ``solution`` após convergência do Shift.

    Notes
    -----
    Rotas que ficarem vazias após um Shift são removidas ao final de
    cada iteração do laço externo.
    A restrição de capacidade da rota de destino é verificada antes
    de avaliar o custo.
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

def run_swap(solution: Solution) -> Solution:
    """
    Refina a solução com a heurística inter-rota Swap (1,1).

    Dois clientes de rotas distintas trocam de posição simultaneamente.
    Em cada iteração externa, avalia todos os pares ``(c1 ∈ r1, c2 ∈ r2)``
    com ``r2 > r1`` e aplica somente a troca de maior redução de custo
    (Best Improvement), reiniciando até convergência.

    Parameters
    ----------
    solution : Solution
        Solução a ser refinada. Modificada in-place.

    Returns
    -------
    Solution
        A mesma instância de ``solution`` após convergência do Swap.

    Notes
    -----
    A restrição de capacidade é validada para ambas as rotas antes de
    avaliar o custo da troca. ``route_demands`` é atualizado in-place
    após cada troca aceita.
    """
    improved = True
    problem = solution.problem

    while improved:
        improved = False
        best_delta = 0
        best_move = None  # (r1_idx, pos_i, r2_idx, pos_j)

        for r1_idx in range(len(solution.routes)):
            for r2_idx in range(r1_idx + 1, len(solution.routes)):
                route1 = solution.routes[r1_idx]
                route2 = solution.routes[r2_idx]

                demand1 = solution.route_demands[r1_idx]
                demand2 = solution.route_demands[r2_idx]

                cost_before = get_route_cost(route1, problem) + get_route_cost(route2, problem)

                for i, c1 in enumerate(route1):
                    for j, c2 in enumerate(route2):
                        # Verifica restrição de capacidade nas duas rotas após a troca
                        new_demand1 = demand1 - problem.demands[c1] + problem.demands[c2]
                        new_demand2 = demand2 - problem.demands[c2] + problem.demands[c1]

                        if new_demand1 > problem.capacity or new_demand2 > problem.capacity:
                            continue

                        # Avalia o custo das rotas com a troca aplicada
                        temp_route1 = route1[:i] + [c2] + route1[i+1:]
                        temp_route2 = route2[:j] + [c1] + route2[j+1:]

                        new_cost = get_route_cost(temp_route1, problem) + get_route_cost(temp_route2, problem)
                        delta = cost_before - new_cost

                        if delta > best_delta:
                            best_delta = delta
                            best_move = (r1_idx, i, r2_idx, j)

        if best_move:
            r1_idx, i, r2_idx, j = best_move
            c1 = solution.routes[r1_idx][i]
            c2 = solution.routes[r2_idx][j]

            solution.routes[r1_idx][i] = c2
            solution.routes[r2_idx][j] = c1

            solution.route_demands[r1_idx] += problem.demands[c2] - problem.demands[c1]
            solution.route_demands[r2_idx] += problem.demands[c1] - problem.demands[c2]

            improved = True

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

        # 4. Tenta Swap (1,1) Inter-Route
        sol = run_swap(sol)
        print(f"Custo após Swap (1,1) Inter: {sol.total_cost}")

        print(f"Melhoria total: {custo_inicial - refined_sol.total_cost}")
        print(f"Viável? {refined_sol.is_feasible()}")
    else:
        print("Instância não encontrada para teste.")