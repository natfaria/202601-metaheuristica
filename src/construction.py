"""
Módulo responsável pelas Heurísticas Construtivas.
Gera uma solução inicial viável a partir dos dados brutos do problema.
"""
import time
from typing import Callable, List, Optional, Tuple
from parser import ProblemInstance, read_vrp_instance
from solution import Solution

def calculate_savings(problem: ProblemInstance) -> List[Tuple[int, int, int]]:
    """
    Calcula a lista de economias (savings) do algoritmo de Clarke & Wright.

    Para cada par de clientes (i, j), a economia é definida como:
    ``s(i,j) = d(0,i) + d(0,j) - d(i,j)``, onde 0 é o depósito.

    Parameters
    ----------
    problem : ProblemInstance
        Instância do problema contendo a matriz de distâncias e a dimensão.

    Returns
    -------
    List[Tuple[int, int, int]]
        Lista de tuplas ``(saving, i, j)`` ordenada de forma decrescente
        pelo valor de saving.
    """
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
    """
    Constrói uma solução inicial para o CVRP usando o algoritmo de Clarke & Wright.

    Parte do estado trivial (um veículo por cliente) e itera sobre a lista
    de economias em ordem decrescente, fundindo pares de rotas sempre que
    a fusão for viável (restrição de capacidade e de extremidades).

    Parameters
    ----------
    problem : ProblemInstance
        Instância do problema com capacidade, demandas e matriz de distâncias.

    Returns
    -------
    Solution
        Solução viável construída pela heurística de savings, com rotas
        consolidadas e sem rotas vazias.
    """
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
    

    
    return solution


def clarke_wright_lambda(problem: ProblemInstance, lam: float = 1.0) -> Solution:
    """
    Constrói uma solução inicial para o CVRP usando o algoritmo de Clarke & Wright
    com um parâmetro de escala λ aplicado à distância directa entre clientes.

    A fórmula de savings parametrizada é::

        s(i, j) = d(0, i) + d(0, j) - λ · d(i, j)

    Para λ < 1, a penalização da aresta directa é reduzida, favorecendo fusões
    entre clientes geograficamente dispersos (rotas "abertas").
    Para λ > 1, a penalização aumenta, privilegiando clientes compactos
    (rotas "fechadas").  O caso λ = 1.0 é equivalente ao algoritmo clássico
    :func:`clarke_wright`.

    Parameters
    ----------
    problem : ProblemInstance
        Instância do problema com capacidade, demandas e matriz de distâncias.
    lam : float, optional
        Multiplicador aplicado à distância directa ``d(i, j)`` na fórmula de
        savings.  Por omissão ``1.0`` (comportamento clássico de C&W).

    Returns
    -------
    Solution
        Solução viável construída pela heurística de savings parametrizada,
        com rotas consolidadas e sem rotas vazias.

    See Also
    --------
    clarke_wright : Versão clássica (equivalente a ``lam=1.0``).
    multi_start_clarke_wright : Orquestrador que explora múltiplos valores de λ.
    """
    solution = Solution(problem)
    dist = problem.dist_matrix
    n = problem.dimension

    savings = []
    for i in range(1, n):
        for j in range(i + 1, n):
            s = dist[0][i] + dist[0][j] - lam * dist[i][j]
            savings.append((s, i, j))
    savings.sort(key=lambda x: x[0], reverse=True)

    node_to_route_idx = {i: i - 1 for i in range(1, n)}

    for saving, i, j in savings:
        idx_i = node_to_route_idx[i]
        idx_j = node_to_route_idx[j]

        if idx_i == idx_j:
            continue
        if solution.route_demands[idx_i] + solution.route_demands[idx_j] > problem.capacity:
            continue

        route_i = solution.routes[idx_i]
        route_j = solution.routes[idx_j]

        is_i_start, is_i_end = (route_i[0] == i), (route_i[-1] == i)
        is_j_start, is_j_end = (route_j[0] == j), (route_j[-1] == j)

        if not (is_i_start or is_i_end) or not (is_j_start or is_j_end):
            continue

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
        solution.routes[idx_j] = []
        solution.route_demands[idx_j] = 0

        for node in new_route:
            node_to_route_idx[node] = idx_i

    solution.routes = [r for r in solution.routes if len(r) > 0]
    solution.route_demands = [d for d in solution.route_demands if d > 0]

    # Verifica se todos os clientes foram incluídos nas rotas
    total_clientes = sum(len(r) for r in solution.routes)
    if total_clientes != (problem.dimension - 1):
        raise ValueError(f"Solução corrompida: {total_clientes} nós encontrados.")
    return solution


def multi_start_clarke_wright(
    problem: ProblemInstance,
    pipeline_fn: Callable[['Solution'], 'Solution'],
    lambdas: Optional[List[float]] = None,
) -> Tuple['Solution', float, float]:
    """
    Executa Clarke & Wright para múltiplos valores de λ, aplica um pipeline
    de busca local a cada solução construída e devolve a de menor custo viável.

    Para cada λ em ``lambdas``:

    1. Constrói uma solução inicial via :func:`clarke_wright_lambda`.
    2. Aplica ``pipeline_fn`` à solução construída.
    3. Se a solução for viável e o custo for inferior ao mínimo corrente,
       actualiza o melhor resultado e regista o instante de melhoria.
    4. **Early stopping**: se o custo atingir exactamente ``problem.optimal_value``
       e a solução for viável, interrompe imediatamente os restantes arranques.

    Parameters
    ----------
    problem : ProblemInstance
        Instância do problema com capacidade, demandas e matriz de distâncias.
    pipeline_fn : Callable[[Solution], Solution]
        Função que recebe uma ``Solution`` e devolve a solução após o pipeline
        de busca local completo.
    lambdas : list of float, optional
        Lista de multiplicadores λ a explorar.  
        Por omissão, é gerada a lista ``[0.1, 0.2, ..., 1.1]`` .

    Returns
    -------
    best_solution : Solution
        Solução viável de custo mínimo encontrada após todos os arranques.
    best_lambda : float
        Valor de λ que produziu ``best_solution``.
    time_to_best : float
        Tempo decorrido em segundos desde o início da função até ao momento
        em que ``best_solution`` foi encontrada pela última vez.

    Notes
    -----
    Apenas soluções viáveis (capacidade e limite de veículos) são consideradas
    candidatas ao melhor resultado.  Se nenhum arranque produzir uma solução
    viável, é devolvida a solução do último arranque com ``time_to_best=0``.
    """
    if lambdas is None:
        #lambdas = [0.6, 0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.3, 1.4]
        lambdas = [round(x * 0.1, 1) for x in range(1, 12)]

    best_solution = None
    best_lambda = lambdas[0]
    best_cost = float('inf')
    time_to_best = 0.0
    last_solution = None
    _start = time.time()

    for lam in lambdas:
        sol = clarke_wright_lambda(problem, lam)
        sol = pipeline_fn(sol)
        last_solution = sol
        
        total_nodes = sum(len(r) for r in sol.routes)
        if total_nodes != (problem.dimension - 1):
            continue # Pula se a busca local corrompeu a solução

        if not sol.is_feasible():
            continue

        cost = sol.total_cost
        if cost < best_cost:
            best_cost = cost
            best_solution = sol
            best_lambda = lam
            time_to_best = time.time() - _start

            # Early stopping: atingiu o valor ótimo conhecido
            if problem.optimal_value is not None and cost <= problem.optimal_value:
                break

    # Fallback: se nenhuma solução viável foi encontrada, retorna a última
    if best_solution is None:
        best_solution = last_solution
        time_to_best = time.time() - _start

    return best_solution, best_lambda, time_to_best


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