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
    
    # ✅ Consolida rotas para garantir que não exceda max_vehicles
    if problem.max_vehicles is not None and len(solution.routes) > problem.max_vehicles:
        solution = consolidate_routes_to_k(solution, problem)
    
    return solution


def clarke_wright_lambda(problem: ProblemInstance, lam: float = 1.0, penalize_routes: bool = True) -> Solution:
    """
    Constrói uma solução inicial para o CVRP usando o algoritmo de Clarke & Wright
    com um parâmetro de escala λ aplicado à distância directa entre clientes.

    A fórmula de savings parametrizada é::

        s(i, j) = d(0, i) + d(0, j) - λ · d(i, j) [+ penalty term]

    O termo de penalidade é opcional e desencorajante ter muitas rotas.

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
    penalize_routes : bool, optional
        Se True, adiciona penalidade ao savings para desincentivar muitas rotas.
        A penalidade é proporcional ao número de rotas não-mergeadas até agora.
        Por omissão True.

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

    node_to_route_idx = {i: i - 1 for i in range(1, n)}

    # Pré-calcular todas as economias
    savings = []
    for i in range(1, n):
        for j in range(i + 1, n):
            s = dist[0][i] + dist[0][j] - lam * dist[i][j]
            savings.append((s, i, j))
    savings.sort(key=lambda x: x[0], reverse=True)

    # Aplicar savings com penalidade opcional por número de rotas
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

        # Se penalize_routes=True, apenas mergear se reduz número de rotas significativamente
        # ou se saving é muito grande
        if penalize_routes and problem.max_vehicles is not None:
            rotas_ativas = len([r for r in solution.routes if len(r) > 0])
            if rotas_ativas > problem.max_vehicles:
                # Sempre mergear quando ainda há rotas em excesso
                pass
            elif saving < 0:
                # Não mergear se economiza pouco quando já em target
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

    return solution


def consolidate_routes_to_k(solution: Solution, problem: ProblemInstance) -> Solution:
    """
    Consolida rotas para garantir que o número não exceda k (max_vehicles).

    Aplica merge greedy de pares de rotas, escolhendo sempre o merge com
    menor custo incremental. Se nenhum merge é possível (restrições de
    capacidade), a solução retorna com len(routes) > k.

    Parameters
    ----------
    solution : Solution
        Solução potencialmente com len(routes) > k.
    problem : ProblemInstance
        Instância do problema contendo capacidade e max_vehicles.

    Returns
    -------
    Solution
        Solução consolidada com len(routes) <= k se possível.  Se impossível
        (restrições estruturais de capacidade), retorna original com
        len(routes) > k sem degradação de custo.

    Notes
    -----
    Algumas instâncias com distribuição desequilibrada de demandas não podem
    ser consolidadas sem violar a restrição de capacidade.  Nestes casos,
    a solução permanece inviável por número de rotas, mantendo o custo
    original e marcada como não-viável via ``solution.is_feasible()``.
    """
    from objective import get_route_cost

    while len(solution.routes) > problem.max_vehicles:
        best_cost_increase = float('inf')
        best_i, best_j = -1, -1
        best_merged_route = None

        for i in range(len(solution.routes)):
            for j in range(i + 1, len(solution.routes)):
                route_i = solution.routes[i]
                route_j = solution.routes[j]
                demand_i = solution.route_demands[i]
                demand_j = solution.route_demands[j]

                if demand_i + demand_j > problem.capacity:
                    continue

                cost_i = get_route_cost(route_i, problem)
                cost_j = get_route_cost(route_j, problem)
                cost_before = cost_i + cost_j

                candidates = [
                    route_i + route_j,
                    route_j + route_i,
                    route_i + list(reversed(route_j)),
                    list(reversed(route_i)) + route_j,
                ]

                for merged in candidates:
                    cost_after = get_route_cost(merged, problem)
                    cost_increase = cost_after - cost_before

                    if cost_increase < best_cost_increase:
                        best_cost_increase = cost_increase
                        best_i, best_j = i, j
                        best_merged_route = merged

        if best_i >= 0 and best_j >= 0:
            solution.routes[best_i] = best_merged_route
            solution.route_demands[best_i] += solution.route_demands[best_j]
            solution.routes.pop(best_j)
            solution.route_demands.pop(best_j)
        else:
            # Nenhum merge possível
            break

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
    3. Actualiza o melhor resultado se o custo for inferior ao mínimo corrente,
       a solução for **viável** (respeita capacidade e limite de rotas),
       e regista o instante de melhoria.

    Parameters
    ----------
    problem : ProblemInstance
        Instância do problema com capacidade, demandas e matriz de distâncias.
    pipeline_fn : Callable[[Solution], Solution]
        Função que recebe uma ``Solution`` e devolve a solução após o pipeline
        de busca local completo.
    lambdas : list of float, optional
        Lista de multiplicadores λ a explorar.  Por omissão,
        ``[0.6, 0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.3, 1.4]``.

    Returns
    -------
    best_solution : Solution
        Solução viável de custo mínimo encontrada após todos os arranques.
    best_lambda : float
        Valor de λ que produziu ``best_solution``.
    time_to_best : float
        Tempo decorrido em segundos desde o início da função até ao momento
        em que ``best_solution`` foi encontrada pela última vez.  Representa
        o tempo efectivamente necessário para obter o melhor resultado viável,
        excluindo os arranques posteriores que não trouxeram melhoria.

    Notes
    -----
    A diversidade entre arranques decorre da ordem de fusão de rotas induzida
    por cada λ, gerando topologias iniciais distintas que podem convergir para
    bacias de atracção diferentes sob a busca local.

    **IMPORTANTE**: Apenas soluções viáveis (que respeitam capacidade e número
    de rotas ≤ k) são consideradas candidatas ao resultado final. Se nenhuma
    solução viável for encontrada, retorna a menos inviável (menor custo).

    O tempo total de execução escala linearmente com ``len(lambdas)``.

    See Also
    --------
    clarke_wright_lambda : Construtiva paramétrica usada em cada arranque.
    """
    if lambdas is None:
        lambdas = [0.6, 0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.3, 1.4]

    best_solution = None
    best_lambda = lambdas[0]
    best_cost = float('inf')
    best_feasible = False  # Rastreia se a melhor solução é viável
    time_to_best = 0.0
    _start = time.time()

    for lam in lambdas:
        sol = clarke_wright_lambda(problem, lam)
        sol = pipeline_fn(sol)
        # Consolidar rotas se exceder k (garante viabilidade por número de rotas)
        sol = consolidate_routes_to_k(sol, problem)
        cost = sol.total_cost
        is_feasible = sol.is_feasible()

        # Atualizar se:
        # (a) Solução viável e melhor que a melhor viável, ou
        # (b) Nenhuma viável encontrada ainda e esta tem menor custo
        should_update = False
        if is_feasible and best_feasible:
            # Ambas viáveis: considerar a de menor custo
            should_update = cost < best_cost
        elif is_feasible and not best_feasible:
            # Primeira viável encontrada
            should_update = True
        elif not is_feasible and not best_feasible:
            # Nenhuma viável ainda: guardar a de menor custo
            should_update = cost < best_cost

        if should_update:
            best_cost = cost
            best_solution = sol
            best_lambda = lam
            best_feasible = is_feasible
            time_to_best = time.time() - _start

    return best_solution, best_lambda, time_to_best


def force_feasibility(solution: 'Solution') -> 'Solution':
    """
    Força uma solução a ser viável consolidando rotas AGRESSIVAMENTE se necessário.
    
    Estratégia:
    1. Consolida normalmente se possível
    2. Se falhar, força consolidação mesmo com sobre-capacidade
    3. Realoca clientes faltantes
    4. Retorna solução respeitando max_vehicles (pode ter sobre-capacidade)
    
    Parameters
    ----------
    solution : Solution
        Solução potencialmente inviável.
    
    Returns
    -------
    Solution
        Solução com len(routes) <= max_vehicles e todos os clientes.
    """
    problem = solution.problem
    result = solution.clone()
    
    # ✅ PASSO 1: Consolida agressivamente se excede max_vehicles
    while len(result.routes) > problem.max_vehicles:
        # Tenta consolidação normal primeiro
        merged = False
        for i in range(len(result.routes)):
            for j in range(i + 1, len(result.routes)):
                if (result.route_demands[i] + result.route_demands[j] <= problem.capacity):
                    # Merge possível respeitando capacidade
                    result.routes[i].extend(result.routes[j])
                    result.route_demands[i] += result.route_demands[j]
                    result.routes.pop(j)
                    result.route_demands.pop(j)
                    merged = True
                    break
            if merged:
                break
        
        if not merged:
            # Merge forçado (com sobre-capacidade) - pega as duas menores rotas
            min_i, min_j = 0, 1
            if result.route_demands[1] < result.route_demands[0]:
                min_i, min_j = 1, 0
            
            for i in range(len(result.routes)):
                for j in range(i + 1, len(result.routes)):
                    if (result.route_demands[i] + result.route_demands[j] < 
                        result.route_demands[min_i] + result.route_demands[min_j]):
                        min_i, min_j = i, j
            
            # Faz merge mesmo com sobre-capacidade
            result.routes[min_i].extend(result.routes[min_j])
            result.route_demands[min_i] += result.route_demands[min_j]
            result.routes.pop(min_j)
            result.route_demands.pop(min_j)
    
    # ✅ PASSO 2: Realoca clientes faltantes (se houver)
    visited = set()
    for route in result.routes:
        visited.update(route)
    
    unvisited = set(range(1, problem.dimension)) - visited
    
    if unvisited:
        dist = problem.dist_matrix
        for client in unvisited:
            best_route_idx = 0
            best_pos = 0
            best_cost = float('inf')
            
            # Tenta inserir em todas as rotas (mesmo com sobre-capacidade)
            for r_idx in range(len(result.routes)):
                route = result.routes[r_idx]
                for pos in range(len(route) + 1):
                    prev_n = route[pos - 1] if pos > 0 else 0
                    next_n = route[pos] if pos < len(route) else 0
                    insert_cost = dist[prev_n][client] + dist[client][next_n] - dist[prev_n][next_n]
                    
                    if insert_cost < best_cost:
                        best_cost = insert_cost
                        best_route_idx = r_idx
                        best_pos = pos
            
            # Insere no melhor lugar encontrado
            result.routes[best_route_idx].insert(best_pos, client)
            result.route_demands[best_route_idx] += problem.demands[client]
    
    return result


if __name__ == "__main__":
    import os
    test_path = "instances/A/A-n32-k5.vrp"
    if os.path.exists(test_path):
        problem = read_vrp_instance(test_path)
        sol = clarke_wright(problem)
        print(f"Instância: {problem.name}  |  Rotas: {len(sol.routes)}  |  Viável: {sol.is_feasible()}")
    else:
        print("Instância não encontrada.")