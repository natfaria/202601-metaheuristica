"""
Módulo responsável pelas Heurísticas Construtivas.
Gera uma solução inicial viável a partir dos dados brutos do problema.
"""
import time
from typing import Callable, List, Optional, Tuple
from core.parser import ProblemInstance, read_vrp_instance
from core.solution import Solution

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
        if penalize_routes and problem.min_vehicles is not None:
            rotas_ativas = len([r for r in solution.routes if len(r) > 0])
            if rotas_ativas > problem.min_vehicles:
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
    Consolida rotas para garantir que o número não exceda k (min_vehicles).

    Aplica merge greedy de pares de rotas, escolhendo sempre o merge com
    menor custo incremental. Se nenhum merge é possível (restrições de
    capacidade), a solução retorna com len(routes) > k.

    Parameters
    ----------
    solution : Solution
        Solução potencialmente com len(routes) > k.
    problem : ProblemInstance
        Instância do problema contendo capacidade e min_vehicles.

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
    from core.objective import get_route_cost

    while len(solution.routes) > problem.min_vehicles:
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


def ensure_feasible_routes(solution: Solution, problem: ProblemInstance) -> Solution:
    """
    Garante que a solução respeita o limite de veículos, aplicando agressivamente
    consolidação com shift entre rotas se necessário.

    Estratégia:
    1. Tenta merge greedy (padrão)
    2. Se falha, tenta reorganizar clientes entre rotas usando shift
    3. Se ainda falhar, força criação de solution vazia e deixa inviável

    Parameters
    ----------
    solution : Solution
        Solução potencialmente com len(routes) > k.
    problem : ProblemInstance
        Instância do problema contendo capacidade e min_vehicles.

    Returns
    -------
    Solution
        Solução com len(routes) <= k quando possível. Se impossível, mantém
        como está (marcada inviável) mas tenta ao máximo.
    """
    from core.objective import get_route_cost
    
    # Se já é viável, retorna
    if solution.is_feasible():
        return solution
    
    # Fase 1: Merge greedy
    solution = consolidate_routes_to_k(solution, problem)
    if solution.is_feasible():
        return solution
    
    # Fase 2: Tenta deslocar clientes entre rotas para liberar espaço para merges
    # Estratégia: move cliente de rota i para rota j se cabem em j e se liberta espaço em i
    max_attempts = 1000
    attempts = 0
    
    while len(solution.routes) > problem.min_vehicles and attempts < max_attempts:
        attempts += 1
        moved = False
        
        # Para cada cliente, tenta mover para outra rota
        for r_src in range(len(solution.routes)):
            if moved or len(solution.routes) <= problem.min_vehicles:
                break
            
            route_src = solution.routes[r_src][:]
            demand_src = solution.route_demands[r_src]
            
            for client_idx in range(len(route_src)):
                client = route_src[client_idx]
                client_demand = problem.demands[client]
                
                # Para cada rota destino, tenta mover cliente para lá
                for r_dst in range(len(solution.routes)):
                    if r_src == r_dst:
                        continue
                    if len(solution.routes) <= problem.min_vehicles:
                        break
                    
                    route_dst = solution.routes[r_dst]
                    demand_dst = solution.route_demands[r_dst]
                    
                    # Verifica se cabe
                    if demand_dst + client_demand <= problem.capacity:
                        # Move cliente
                        solution.routes[r_src] = route_src[:client_idx] + route_src[client_idx+1:]
                        solution.route_demands[r_src] -= client_demand
                        
                        solution.routes[r_dst] = route_dst + [client]
                        solution.route_demands[r_dst] += client_demand
                        
                        # Se liberou rota (agora vazia), tenta merge
                        if len(solution.routes[r_src]) == 0:
                            solution.routes.pop(r_src)
                            solution.route_demands.pop(r_src)
                        
                        moved = True
                        break
                
                if moved:
                    break
        
        # A cada k iterações, tenta merge agressivamente
        if attempts % 50 == 0 or moved:
            old_len = len(solution.routes)
            solution = consolidate_routes_to_k(solution, problem)
            
            if solution.is_feasible():
                return solution
    
    return solution


def force_consolidate_to_k_with_2opt(solution: Solution, problem: ProblemInstance, max_iterations: int = 100) -> Solution:
    """
    Força consolidação de rotas para <= k usando 2-opt quando merge greedy falha.

    Se após merge greedy ainda houver mais de k rotas, aplica 2-opt intra-rota
    para remover custos desnecessários e potencialmente liberar espaço de capacidade
    para futuras consolidações, depois tenta merge novamente.

    Parameters
    ----------
    solution : Solution
        Solução potencialmente com len(routes) > k.
    problem : ProblemInstance
        Instância do problema contendo capacidade e min_vehicles.
    max_iterations : int, optional
        Máximo de iterações de 2-opt + merge. Por omissão 100.

    Returns
    -------
    Solution
        Solução com len(routes) <= k se possível viável. Se estruturalmente impossível
        (capacidade máxima com todos os clientes), retorna com len(routes) > k.
    """
    from core.objective import get_route_cost
    
    # Primeiro tenta merge greedy padrão
    solution = consolidate_routes_to_k(solution, problem)
    
    if len(solution.routes) <= problem.min_vehicles:
        return solution
    
    # Fallback: tenta 2-opt + merge iterativo
    for iteration in range(max_iterations):
        if len(solution.routes) <= problem.min_vehicles:
            return solution
        
        # Aplica 2-opt leve em cada rota (até 1 iteração)
        improved = False
        for r_idx in range(len(solution.routes)):
            route = solution.routes[r_idx]
            if len(route) < 4:  # muito curta para 2-opt
                continue
            
            for i in range(len(route)):
                for j in range(i + 2, min(i + 4, len(route))):  # apenas janela local
                    # Tenta reverse
                    new_route = route[:i] + list(reversed(route[i:j+1])) + route[j+1:]
                    old_cost = get_route_cost(route, problem)
                    new_cost = get_route_cost(new_route, problem)
                    
                    if new_cost < old_cost:
                        solution.routes[r_idx] = new_route
                        improved = True
                        break
                if improved:
                    break
        
        # Tenta merge novamente
        old_count = len(solution.routes)
        solution = consolidate_routes_to_k(solution, problem)
        
        # Se conseguiu reduzir, continua
        if len(solution.routes) < old_count:
            continue
        
        # Se não conseguiu melhorar e não melhorou com 2-opt, para
        if not improved:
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


if __name__ == "__main__":
    import os
    test_path = "instances/A/A-n32-k5.vrp"
    if os.path.exists(test_path):
        problem = read_vrp_instance(test_path)
        sol = clarke_wright(problem)
        print(f"Instância: {problem.name}  |  Rotas: {len(sol.routes)}  |  Viável: {sol.is_feasible()}")
    else:
        print("Instância não encontrada.")