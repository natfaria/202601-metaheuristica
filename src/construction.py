"""
Módulo responsável pelas Heurísticas Construtivas.
Gera uma solução inicial viável a partir dos dados brutos do problema.
"""
from typing import List, Tuple
from parser import ProblemInstance, read_vrp_instance
from solution import Solution

def calculate_savings(problem: ProblemInstance) -> List[Tuple[int, int, int]]:
    """
    Calcula a lista de economias (savings) para todos os pares de clientes (i, j).
    A fórmula da economia de unir i e j é: S_ij = dist(0, i) + dist(0, j) - dist(i, j)
    
    Args:
        problem (ProblemInstance): Instância contendo os dados do problema.
        
    Returns:
        List[Tuple[int, int, int]]: Lista de tuplas contendo (ganho, nó_i, nó_j), 
        ordenada do maior ganho para o menor.
    """
    savings = []
    dist = problem.dist_matrix
    n = problem.dimension
    
    # Ignora o depósito (índice 0) e calcula ganhos para pares únicos de clientes
    for i in range(1, n):
        for j in range(i + 1, n):
            # Ganho ao evitar voltar ao depósito entre i e j
            s = dist[0][i] + dist[0][j] - dist[i][j]
            savings.append((s, i, j))
            
    # Ordena a lista pelo ganho (index 0 da tupla), de forma decrescente
    savings.sort(key=lambda x: x[0], reverse=True)
    return savings

def clarke_wright(problem: ProblemInstance) -> Solution:
    """
    Constrói uma solução inicial do CVRP usando o Algoritmo de Clarke & Wright.
    
    Args:
        problem (ProblemInstance): Instância contendo os dados do problema.
        
    Returns:
        Solution: Solução viável com rotas fundidas baseadas nas maiores economias.
    """
    # 1. Instancia o estado zero (uma rota individual para cada cliente)
    solution = Solution(problem)
    
    # 2. Calcula e ordena todos os ganhos possíveis
    savings_list = calculate_savings(problem)
    
    # 3. Dicionário auxiliar para encontrar a rota atual de um nó em O(1)
    # Mapeia qual índice da lista "solution.routes" o cliente pertence no momento.
    node_to_route_idx = {i: i - 1 for i in range(1, problem.dimension)}
    
    # 4. Avalia os ganhos e tenta realizar as fusões
    for saving, i, j in savings_list:
        idx_i = node_to_route_idx[i]
        idx_j = node_to_route_idx[j]
        
        # Regra 1: Os nós já estão na mesma rota?
        if idx_i == idx_j:
            continue
            
        # Regra 2: Restrição de Capacidade (Q)
        if solution.route_demands[idx_i] + solution.route_demands[idx_j] > problem.capacity:
            continue
            
        route_i = solution.routes[idx_i]
        route_j = solution.routes[idx_j]
        
        # Regra 3: Restrição de Extremidades (Ambos devem estar nas pontas)
        is_i_start = (route_i[0] == i)
        is_i_end = (route_i[-1] == i)
        is_j_start = (route_j[0] == j)
        is_j_end = (route_j[-1] == j)
        
        if not (is_i_start or is_i_end) or not (is_j_start or is_j_end):
            continue
            
        # 5. Executa a fusão das rotas (Merge)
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
            
        # Atualiza a estrutura da Solução com a nova rota combinada
        solution.routes[idx_i] = new_route
        solution.route_demands[idx_i] += solution.route_demands[idx_j]
        
        # Invalida a rota antiga do J
        solution.routes[idx_j] = []
        solution.route_demands[idx_j] = 0
        
        # Atualiza o mapeamento de todos os nós da nova rota para o novo índice
        for node in new_route:
            node_to_route_idx[node] = idx_i
            
    # 6. Limpeza: remove as rotas que ficaram vazias após os merges
    solution.routes = [r for r in solution.routes if len(r) > 0]
    solution.route_demands = [d for d in solution.route_demands if d > 0]
    
    # Recalcula o custo total da nova configuração de rotas
    solution.calculate_cost()
    
    return solution

if __name__ == "__main__":
    import os
    
    # Caminho relativo considerando execução da raiz do projeto
    test_path = "instances/A/A-n32-k5.vrp"
    
    if os.path.exists(test_path):
        problem_data = read_vrp_instance(test_path)
        
        # Gera a solução inicial inteligente
        constructed_sol = clarke_wright(problem_data)
        
        print(f"--- Heurística Construtiva: {problem_data.name} ---")
        print(f"Custo Final: {constructed_sol.total_cost}")
        print(f"Nº de Rotas: {len(constructed_sol.routes)}")
        print(f"Viável? {constructed_sol.is_feasible()}")
        
        print("\nDetalhes das Rotas:")
        for idx, r in enumerate(constructed_sol.routes):
            print(f"Rota {idx+1}: {r} (Carga: {constructed_sol.route_demands[idx]})")
    else:
        print(f"Arquivo não encontrado em: {test_path}")