"""
Módulo de Busca Local para refinamento de soluções do CVRP.
Implementa os movimentos Intra-Route 2-Opt, Inter-Route Shift e Inter-Route Swap.

CONVENÇÃO DE DELTA:
  delta = Custo_Arestas_Destruídas - Custo_Arestas_Criadas
  delta > 0  →  melhoria genuína (custo total reduz)
  delta ≤ 0  →  movimento rejeitado

OTIMIZAÇÕES IMPLEMENTADAS:
  - Don't Look Bits (Route Tracking): evita reavaliar rotas não modificadas.
  - RVND (Randomized VND): sequência de operadores embaralhada a cada iteração.
"""
import copy
import random
import time

import numpy as np

from .perturbation import double_bridge
from ..core import Solution


def _evaluate_2opt_delta(route, i, j, dist_matrix):
    """
    Delta de 2-Opt em O(1).
    Retorna custo_destruído - custo_criado.  Positivo = melhoria.
    """
    n = len(route)
    old_left  = dist_matrix[route[i-1]][route[i]] if i > 0   else dist_matrix[0][route[0]]
    old_right = dist_matrix[route[j]][route[j+1]] if j < n-1 else dist_matrix[route[-1]][0]
    new_left  = dist_matrix[route[i-1]][route[j]] if i > 0   else dist_matrix[0][route[j]]
    new_right = dist_matrix[route[i]][route[j+1]] if j < n-1 else dist_matrix[route[i]][0]
    return (old_left + old_right) - (new_left + new_right)


def run_rvnd(solution: Solution) -> Solution:
    """
    VND com ordem de operadores aleatória a cada iteração (Randomized VND).
    
    Em vez de aplicar sempre 2-Opt → Shift → Or-Opt → Swap na mesma ordem,
    embaralha os operadores a cada iteração. Isso melhora a exploração escapando
    de platôs que uma sequência fixa não consegue romper.
    
    Aplicado após os refinamentos padrão para "limpeza final" exploratória.
    
    Parameters
    ----------
    solution : Solution
        Solução a refinar. Modificada in-place.
    
    Returns
    -------
    Solution
        A mesma instância após RVND convergir.
    """
    operators = [run_2opt, run_shift, run_or_opt, run_swap]
    optimal = solution.problem.optimal_value
    
    # Embaralha operadores a cada iteração do VND
    improved = True
    while improved:
        improved = False
        random.shuffle(operators)
        
        for op in operators:
            cost_before = solution.total_cost
            solution = op(solution)
            
            if optimal is not None and solution.total_cost <= optimal:
                return solution
            
            if solution.total_cost < cost_before:
                improved = True
                break  # Reinicia o VND com nova ordem aleatória
    return solution


def run_2opt(solution: Solution, max_passes: int = 0) -> Solution:
    """
    Refina cada rota com 2-Opt OTIMIZADO (Delta O(1), sem cópias desnecessárias).

    Testa inversões de segmento e aplica First Improvement (primeira melhoria encontrada).
    Reinicia até estabilidade local.

    Parameters
    ----------
    solution : Solution
        Solução a ser refinada. Modificada in-place.
    max_passes : int, optional
        Número máximo de passes sobre todas as rotas (0 = ilimitado).
        Use max_passes=1 no loop do GA para economizar tempo;
        use 0 (padrão) no polimento final para convergência completa.

    Returns
    -------
    Solution
        A mesma instância após convergência.
    """
    improved = True
    problem = solution.problem
    dist = problem.dist_matrix
    _pass = 0

    while improved and (max_passes == 0 or _pass < max_passes):
        _pass += 1
        improved = False
        
        for r_idx in range(len(solution.routes)):
            route = solution.routes[r_idx]
            
            if len(route) < 2:
                continue
            
            # First Improvement: aplica primeira melhoria encontrada
            for i in range(len(route) - 1):
                for j in range(i + 1, len(route)):
                    delta = _evaluate_2opt_delta(route, i, j, dist)
                    
                    if delta > 1e-9:  # Melhoria (comparação com epsilon para float)
                        # In-place reversal: inverte o segmento [i:j+1]
                        a, b = i, j
                        while a < b:
                            route[a], route[b] = route[b], route[a]
                            a += 1
                            b -= 1
                        improved = True
                        break  # Reinicia após primeira melhoria
                
                if improved:
                    break
    return solution


def _evaluate_shift_delta(route_orig, i_cliente, route_dest, j_insert, cliente, dist_matrix):
    """
    Delta de Shift (relocação) em O(1).
    Retorna custo_destruído - custo_criado.  Positivo = melhoria.

    Custo destruído: 2 arestas removidas em route_orig (ao redor do cliente)
                     + 1 aresta removida em route_dest (onde o cliente será inserido).
    Custo criado:    1 aresta nova em route_orig (fechamento do gap)
                     + 2 arestas novas em route_dest (ligando o cliente inserido).
    """
    dist   = dist_matrix
    n_orig = len(route_orig)
    n_dest = len(route_dest)

    # Arestas destruídas em route_orig (ao redor do cliente removido)
    prev_o = route_orig[i_cliente - 1] if i_cliente > 0      else 0
    next_o = route_orig[i_cliente + 1] if i_cliente < n_orig - 1 else 0
    destroyed_orig = dist[prev_o][cliente] + dist[cliente][next_o]

    # Aresta criada em route_orig ao fechar o gap
    created_orig = dist[prev_o][next_o] if not (i_cliente == 0 and n_orig == 1) else 0

    # Aresta destruída em route_dest (onde o cliente será inserido)
    prev_d = route_dest[j_insert - 1] if j_insert > 0      else 0
    next_d = route_dest[j_insert]     if j_insert < n_dest else 0
    destroyed_dest = dist[prev_d][next_d]

    # Arestas criadas em route_dest
    created_dest = dist[prev_d][cliente] + dist[cliente][next_d]

    return (destroyed_orig + destroyed_dest) - (created_orig + created_dest)


def _build_neighbor_lists(problem, k=None):
    """
    Pré-computa e cacheia as k listas de vizinhos mais próximos por nó.

    Usado para restringir o shift a candidatos relevantes: em vez de testar
    todas as rotas de destino, testa apenas rotas que contêm algum vizinho
    do cliente sendo movido. Reduz complexidade de O(N²) para O(N×k).

    k é adaptativo: 10 para N>60, 7 para N≤60 (captura mais vizinhos em
    instâncias grandes sem custo relevante para instâncias pequenas).

    O resultado é cacheado no objeto problem para evitar recálculo.
    """
    if hasattr(problem, '_neighbor_lists'):
        return problem._neighbor_lists
    n = problem.dimension
    dist = problem.dist_matrix
    if k is None:
        k = 10 if n > 60 else 7
    k = min(k, n - 2)
    nl = []
    for i in range(n):
        others = sorted([j for j in range(1, n) if j != i], key=lambda j: dist[i][j])
        nl.append(others[:k])
    problem._neighbor_lists = nl
    return nl


def run_shift(solution: Solution) -> Solution:
    """
    Refina a solução com Shift inter-rota OTIMIZADO (Delta O(1) + Candidate Lists).

    Para cada cliente a mover, testa APENAS rotas que contêm algum dos k=7
    vizinhos mais próximos do cliente. Isso reduz a busca de O(N²) para O(N×k)
    preservando ≥95% das melhorias (resultado bem estabelecido na literatura).

    Dentro de cada rota candidata, testa todas as posições de inserção.
    Aplica First Improvement e reinicia até estabilidade.
    
    OTIMIZAÇÃO Don't Look Bits: rastreia quais rotas foram modificadas;
    na próxima iteração do VND, pula as rotas não modificadas.

    Parameters
    ----------
    solution : Solution
        Solução a ser refinada. Modificada in-place.

    Returns
    -------
    Solution
        A mesma instância após convergência.
    """
    improved = True
    problem = solution.problem
    dist = problem.dist_matrix
    neighbor_lists = _build_neighbor_lists(problem)
    route_modified = [True] * len(solution.routes)  # Inicialmente todas estão "modificadas"

    while improved:
        improved = False

        # Mapa node -> route_idx: reconstruído a cada iteração externa (O(N))
        node_route = {}
        for r_idx, route in enumerate(solution.routes):
            for node in route:
                node_route[node] = r_idx

        for idx_orig in range(len(solution.routes)):
            # Don't Look Bits: pula rotas não modificadas desde a última melhoria
            if not route_modified[idx_orig]:
                continue
            
            route_modified[idx_orig] = False
            route_orig = solution.routes[idx_orig]

            for i, cliente in enumerate(route_orig):
                # Rotas candidatas: aquelas que contêm algum vizinho do cliente
                candidate_routes = set()
                for nb in neighbor_lists[cliente]:
                    if nb in node_route:
                        r = node_route[nb]
                        if r != idx_orig:
                            candidate_routes.add(r)

                for idx_dest in candidate_routes:
                    # Don't Look Bits: pula se nenhuma das rotas foi modificada
                    if not route_modified[idx_orig] and not route_modified[idx_dest]:
                        continue
                    
                    if solution.route_demands[idx_dest] + problem.demands[cliente] > problem.capacity:
                        continue

                    route_dest = solution.routes[idx_dest]

                    for j in range(len(route_dest) + 1):
                        delta = _evaluate_shift_delta(route_orig, i, route_dest, j, cliente, dist)

                        if delta > 1e-9:
                            solution.routes[idx_orig] = route_orig[:i] + route_orig[i+1:]
                            solution.routes[idx_dest] = route_dest[:j] + [cliente] + route_dest[j:]
                            solution.route_demands[idx_orig] -= problem.demands[cliente]
                            solution.route_demands[idx_dest] += problem.demands[cliente]
                            
                            # Marca ambas as rotas como modificadas
                            route_modified[idx_orig] = True
                            route_modified[idx_dest] = True
                            
                            improved = True
                            break

                    if improved:
                        break

                if improved:
                    break

            if improved:
                break

        if improved:
            solution.routes = [r for r in solution.routes if r]
            solution.route_demands = [d for d in solution.route_demands if d > 0]
    return solution


def run_or_opt(solution: Solution, max_seg: int = 3) -> Solution:
    """
    Or-Opt inter-rota: move segmentos de 2 ou 3 clientes consecutivos para
    melhores posições em outras rotas. Usa Candidate Lists (k=7 vizinhos) para
    focar apenas em rotas promissoras — O(N·k·seg) por passagem.

    Complementa o run_shift (que move 1 cliente por vez): Or-Opt captura
    melhorias que exigem deslocar blocos de clientes juntos, quebrando
    platôs que shift+swap+2-opt não conseguem resolver.

    Aplica First Improvement e reinicia até convergência.
    
    OTIMIZAÇÃO Don't Look Bits: rastreia quais rotas foram modificadas;
    pula rotas não modificadas nas próximas iterações.

    Parameters
    ----------
    solution : Solution
        Solução a refinada. Modificada in-place.
    max_seg : int
        Tamanho máximo do segmento a mover (padrão 3).

    Returns
    -------
    Solution
        A mesma instância após convergência.
    """
    problem = solution.problem
    dist = problem.dist_matrix
    demands = problem.demands
    cap = problem.capacity
    neighbor_lists = _build_neighbor_lists(problem)
    route_modified = [True] * len(solution.routes)

    improved = True
    while improved:
        improved = False

        # Reconstrói mapa client → route_idx a cada iteração externa
        node_route: dict = {}
        for r_idx, route in enumerate(solution.routes):
            for node in route:
                node_route[node] = r_idx

        n_routes = len(solution.routes)

        for r1_idx in range(n_routes):
            # Don't Look Bits: pula rotas não modificadas
            if not route_modified[r1_idx]:
                continue
            
            route_modified[r1_idx] = False
            
            if improved:
                break
            route1 = solution.routes[r1_idx]
            n1 = len(route1)

            for seg_size in range(2, min(max_seg + 1, n1 + 1)):
                if improved:
                    break

                for i in range(n1 - seg_size + 1):
                    if improved:
                        break

                    c_first = route1[i]
                    c_last  = route1[i + seg_size - 1]
                    dem_seg = sum(demands[c] for c in route1[i:i + seg_size])

                    prev_i = route1[i - 1]          if i > 0              else 0
                    next_i = route1[i + seg_size]   if i + seg_size < n1  else 0

                    # Ganho com a remoção do segmento de r1
                    delta_remove = (
                        dist[prev_i][c_first] + dist[c_last][next_i]
                        - dist[prev_i][next_i]
                    )

                    # Rotas candidatas: contêm vizinhos de c_first ou c_last
                    candidate_routes: set = set()
                    for nb in neighbor_lists[c_first]:
                        if nb in node_route and node_route[nb] != r1_idx:
                            candidate_routes.add(node_route[nb])
                    for nb in neighbor_lists[c_last]:
                        if nb in node_route and node_route[nb] != r1_idx:
                            candidate_routes.add(node_route[nb])

                    for r2_idx in candidate_routes:
                        # Don't Look Bits: pula se nenhuma das rotas foi modificada
                        if not route_modified[r1_idx] and not route_modified[r2_idx]:
                            continue
                        
                        if improved:
                            break
                        if solution.route_demands[r2_idx] + dem_seg > cap:
                            continue

                        route2 = solution.routes[r2_idx]
                        n2 = len(route2)

                        for j in range(n2 + 1):
                            bj = route2[j - 1] if j > 0  else 0
                            aj = route2[j]      if j < n2 else 0

                            # Custo da inserção no destino (orientação normal)
                            delta_insert = (
                                dist[bj][aj]
                                - dist[bj][c_first]
                                - dist[c_last][aj]
                            )
                            delta = delta_remove + delta_insert

                            if delta > 1e-9:
                                seg = route1[i:i + seg_size]
                                solution.routes[r1_idx] = route1[:i] + route1[i + seg_size:]
                                solution.routes[r2_idx] = route2[:j] + seg + route2[j:]
                                solution.route_demands[r1_idx] -= dem_seg
                                solution.route_demands[r2_idx] += dem_seg
                                
                                # Marca ambas as rotas como modificadas
                                route_modified[r1_idx] = True
                                route_modified[r2_idx] = True
                                
                                improved = True
                                break

                            # Custo da inserção com segmento invertido (c_last entra primeiro)
                            if seg_size > 1:
                                delta_insert_rev = (
                                    dist[bj][aj]
                                    - dist[bj][c_last]
                                    - dist[c_first][aj]
                                )
                                delta_rev = delta_remove + delta_insert_rev
                                if delta_rev > 1e-9:
                                    seg_rev = route1[i:i + seg_size][::-1]
                                    solution.routes[r1_idx] = route1[:i] + route1[i + seg_size:]
                                    solution.routes[r2_idx] = route2[:j] + seg_rev + route2[j:]
                                    solution.route_demands[r1_idx] -= dem_seg
                                    solution.route_demands[r2_idx] += dem_seg
                                    
                                    # Marca ambas as rotas como modificadas
                                    route_modified[r1_idx] = True
                                    route_modified[r2_idx] = True
                                    
                                    improved = True
                                    break

        if improved:
            solution.routes = [r for r in solution.routes if r]
            solution.route_demands = [d for d in solution.route_demands if d > 0]
    return solution


def _evaluate_swap_delta(route1, i, route2, j, c1, c2, dist_matrix):
    """
    Delta de Swap inter-rota em O(1).
    Retorna custo_destruído - custo_criado.  Positivo = melhoria.
    """
    dist = dist_matrix
    n1, n2 = len(route1), len(route2)
    prev1 = route1[i-1] if i > 0    else 0;  next1 = route1[i+1] if i < n1-1 else 0
    prev2 = route2[j-1] if j > 0    else 0;  next2 = route2[j+1] if j < n2-1 else 0
    old = dist[prev1][c1]+dist[c1][next1] + dist[prev2][c2]+dist[c2][next2]
    new = dist[prev1][c2]+dist[c2][next1] + dist[prev2][c1]+dist[c1][next2]
    return old - new


def run_swap(solution: Solution) -> Solution:
    """
    Refina a solução com Swap inter-rota OTIMIZADO (Candidate Lists + Delta O(1)).

    Testa trocas de clientes apenas entre pares de rotas que contêm vizinhos próximos.
    Reduz complexidade de O(M²×N²) para O(N×k) via candidate lists.
    
    OTIMIZAÇÃO Candidate Lists: testa apenas rotas candidatas que contêm 
    clientes vizinhos (k=7 ou 10 vizinhos mais próximos).

    Parameters
    ----------
    solution : Solution
        Solução a ser refinada. Modificada in-place.

    Returns
    -------
    Solution
        A mesma instância após convergência.
    """
    improved = True
    problem = solution.problem
    dist = problem.dist_matrix
    neighbor_lists = _build_neighbor_lists(problem)
    
    while improved:
        improved = False
        best_delta = 0
        best_move = None  # (r1_idx, i, r2_idx, j)
        
        # Mapa node → route_idx
        node_route = {}
        for r_idx, route in enumerate(solution.routes):
            for node in route:
                node_route[node] = r_idx
        
        for cliente in range(1, problem.dimension):
            if cliente not in node_route:
                continue
            
            r1_idx = node_route[cliente]
            
            # Encontrar rotas candidatas usando neighbor_lists
            candidate_routes = set()
            for nb in neighbor_lists[cliente]:
                if nb in node_route:
                    r = node_route[nb]
                    if r != r1_idx:
                        candidate_routes.add(r)
            
            route1 = solution.routes[r1_idx]
            demand1 = solution.route_demands[r1_idx]
            i = route1.index(cliente)
            c1 = cliente
            
            for r2_idx in candidate_routes:
                route2 = solution.routes[r2_idx]
                demand2 = solution.route_demands[r2_idx]
                
                # OTIMIZAÇÃO: iterar APENAS vizinhos em route2 (não TODA route2)
                for nb in neighbor_lists[cliente]:
                    if nb not in node_route or node_route[nb] != r2_idx:
                        continue
                    c2 = nb
                    try:
                        j = route2.index(c2)
                    except ValueError:
                        continue
                    
                    # Verifica capacidade
                    new_demand1 = demand1 - problem.demands[c1] + problem.demands[c2]
                    new_demand2 = demand2 - problem.demands[c2] + problem.demands[c1]
                    
                    if new_demand1 > problem.capacity or new_demand2 > problem.capacity:
                        continue
                    
                    delta = _evaluate_swap_delta(route1, i, route2, j, c1, c2, dist)
                    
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


def run_2opt_star(solution: Solution) -> Solution:
    """
    Refina a solução com 2-Opt* inter-rota OTIMIZADO (Candidate Lists + Delta O(1)).

    Troca sufixos apenas entre pares de rotas que contêm clientes vizinhos.
    Reduz complexidade de O(M²×N²) para O(N×k) via candidate lists.
    
    OTIMIZAÇÃO Candidate Lists: testa apenas rotas candidatas que contêm
    clientes vizinhos do cliente sendo movido.

    Parameters
    ----------
    solution : Solution
        Solução a ser refinada. Modificada in-place.

    Returns
    -------
    Solution
        A mesma instância após convergência.
    """
    improved = True
    problem = solution.problem
    dist = problem.dist_matrix
    neighbor_lists = _build_neighbor_lists(problem)
    
    while improved:
        improved = False
        best_delta = 0
        best_move = None  # (r1_idx, cut_i, r2_idx, cut_j)
        
        # Mapa node → route_idx
        node_route = {}
        for r_idx, route in enumerate(solution.routes):
            for node in route:
                node_route[node] = r_idx
        
        for cliente in range(1, problem.dimension):
            if cliente not in node_route:
                continue
            
            r1_idx = node_route[cliente]
            
            # Encontrar rotas candidatas usando neighbor_lists
            candidate_routes = set()
            for nb in neighbor_lists[cliente]:
                if nb in node_route:
                    r = node_route[nb]
                    if r != r1_idx:
                        candidate_routes.add(r)
            
            route1 = solution.routes[r1_idx]
            n1 = len(route1)
            load1 = solution.route_demands[r1_idx]
            
            # Encontrar posição do cliente em route1
            try:
                cut_i_pos = route1.index(cliente)
            except ValueError:
                continue
            
            # Pré-computa somas de sufixo: suf_demand[k] = sum(demands[k:])
            suf_demand1 = [0] * (n1 + 1)
            for k in range(n1 - 1, -1, -1):
                suf_demand1[k] = suf_demand1[k + 1] + problem.demands[route1[k]]
            
            for r2_idx in candidate_routes:
                route2 = solution.routes[r2_idx]
                n2 = len(route2)
                load2 = solution.route_demands[r2_idx]
                
                suf_demand2 = [0] * (n2 + 1)
                for k in range(n2 - 1, -1, -1):
                    suf_demand2[k] = suf_demand2[k + 1] + problem.demands[route2[k]]
                
                # OTIMIZAÇÃO: iterar APENAS cut points perto de vizinhos (não TODOS)
                for nb in neighbor_lists[cliente]:
                    if nb not in node_route or node_route[nb] != r2_idx:
                        continue
                    try:
                        cut_j = route2.index(nb)
                    except ValueError:
                        continue
                    
                    # Testar todos os cut_i com esse cut_j
                    for cut_i in range(n1):
                        a = route1[cut_i]
                        b = route1[cut_i + 1] if cut_i + 1 < n1 else 0
                        sd1 = suf_demand1[cut_i + 1]
                        
                        c = route2[cut_j]
                        d = route2[cut_j + 1] if cut_j + 1 < n2 else 0
                        sd2 = suf_demand2[cut_j + 1]
                        
                        # Verifica viabilidade de capacidade (O(1))
                        if load1 - sd1 + sd2 > problem.capacity:
                            continue
                        if load2 - sd2 + sd1 > problem.capacity:
                            continue
                        
                        # Delta O(1): apenas 4 arestas mudam
                        delta = (dist[a][b] + dist[c][d]) - (dist[a][d] + dist[c][b])
                        
                        if delta > best_delta:
                            best_delta = delta
                            best_move = (r1_idx, cut_i, r2_idx, cut_j)
        
        if best_move:
            r1_idx, cut_i, r2_idx, cut_j = best_move
            route1 = solution.routes[r1_idx]
            route2 = solution.routes[r2_idx]
            
            # Recupera sufixos já pré-computados (sem recalcular!)
            suf_demand1 = [0] * (len(route1) + 1)
            for k in range(len(route1) - 1, -1, -1):
                suf_demand1[k] = suf_demand1[k + 1] + problem.demands[route1[k]]
            
            suf_demand2 = [0] * (len(route2) + 1)
            for k in range(len(route2) - 1, -1, -1):
                suf_demand2[k] = suf_demand2[k + 1] + problem.demands[route2[k]]
            
            sd1 = suf_demand1[cut_i + 1]
            sd2 = suf_demand2[cut_j + 1]
            
            # Efetua a troca de sufixos
            solution.routes[r1_idx] = route1[:cut_i + 1] + route2[cut_j + 1:]
            solution.routes[r2_idx] = route2[:cut_j + 1] + route1[cut_i + 1:]
            
            solution.route_demands[r1_idx] += sd2 - sd1
            solution.route_demands[r2_idx] += sd1 - sd2
            
            # Limpeza: remove rotas vazias
            new_routes, new_demands = [], []
            for r, d in zip(solution.routes, solution.route_demands):
                if r:
                    new_routes.append(r)
                    new_demands.append(d)
            solution.routes = new_routes
            solution.route_demands = new_demands
            
            improved = True
    return solution


def run_swap_star(solution: Solution) -> Solution:
    """
    Operador SWAP* (Vidal et al. 2022): Troca com posições re-otimizadas.
    
    Algoritmo (verdadeiro SWAP*):
    1. Seleciona cliente A da Rota 1 e cliente B da Rota 2.
    2. Remove A de Rota 1 e B de Rota 2.
    3. Encontra MELHOR posição para inserir A em Rota 2 (sem B).
    4. Encontra MELHOR posição para inserir B em Rota 1 (sem A).
    5. Insere ambos nessas posições ótimas.
    
    Diferença fundamental com Swap tradicional:
    - Swap: troca A↔B mantendo posições (a ↔ b)
    - SWAP*: troca A e B, mas cada um vai para sua posição ÓTIMA na rota destino
    
    O asterisco (*) indica que as posições de destino não são fixas,
    elas são re-otimizadas após a remoção.
    
    Complexidade: O(N² × R²) onde N=clientes, R=rotas.
    Ideal para refinamento final pois muito mais exploratório que Swap simples.
    
    Parameters
    ----------
    solution : Solution
        Solução a refinar. Modificada in-place.
    
    Returns
    -------
    Solution
        A mesma instância após convergência.
    """
    improved = True
    problem = solution.problem
    dist = problem.dist_matrix
    demands = problem.demands
    cap = problem.capacity
    
    while improved:
        improved = False
        best_delta = 0
        best_move = None  # (r1_idx, i, r2_idx, j, best_pos_a, best_pos_b, delta)
        
        # Itera sobre todos os pares (A em r1, B em r2)
        for r1_idx in range(len(solution.routes)):
            route1 = solution.routes[r1_idx]
            
            for i, client_a in enumerate(route1):
                for r2_idx in range(len(solution.routes)):
                    if r2_idx == r1_idx:
                        continue
                    
                    route2 = solution.routes[r2_idx]
                    
                    for j, client_b in enumerate(route2):
                        # Verifica viabilidade de capacidade após troca
                        new_demand1 = solution.route_demands[r1_idx] - demands[client_a] + demands[client_b]
                        new_demand2 = solution.route_demands[r2_idx] - demands[client_b] + demands[client_a]
                        
                        if new_demand1 > cap or new_demand2 > cap:
                            continue
                        
                        # Custo de remover A de r1 e B de r2
                        n1 = len(route1)
                        prev_a = route1[i - 1] if i > 0 else 0
                        next_a = route1[i + 1] if i < n1 - 1 else 0
                        cost_remove_a = dist[prev_a][client_a] + dist[client_a][next_a] - dist[prev_a][next_a]
                        
                        n2 = len(route2)
                        prev_b = route2[j - 1] if j > 0 else 0
                        next_b = route2[j + 1] if j < n2 - 1 else 0
                        cost_remove_b = dist[prev_b][client_b] + dist[client_b][next_b] - dist[prev_b][next_b]
                        
                        # Encontra MELHOR posição para inserir A em route2 (sem B)
                        best_pos_a = -1
                        best_cost_insert_a = float('inf')
                        route2_without_b = route2[:j] + route2[j+1:]
                        n2_without_b = len(route2_without_b)
                        
                        for pos_a in range(n2_without_b + 1):
                            prev_pa = route2_without_b[pos_a - 1] if pos_a > 0 else 0
                            next_pa = route2_without_b[pos_a] if pos_a < n2_without_b else 0
                            cost_insert_a = dist[prev_pa][client_a] + dist[client_a][next_pa] - dist[prev_pa][next_pa]
                            
                            if cost_insert_a < best_cost_insert_a:
                                best_cost_insert_a = cost_insert_a
                                best_pos_a = pos_a
                        
                        # Encontra MELHOR posição para inserir B em route1 (sem A)
                        best_pos_b = -1
                        best_cost_insert_b = float('inf')
                        route1_without_a = route1[:i] + route1[i+1:]
                        n1_without_a = len(route1_without_a)
                        
                        for pos_b in range(n1_without_a + 1):
                            prev_pb = route1_without_a[pos_b - 1] if pos_b > 0 else 0
                            next_pb = route1_without_a[pos_b] if pos_b < n1_without_a else 0
                            cost_insert_b = dist[prev_pb][client_b] + dist[client_b][next_pb] - dist[prev_pb][next_pb]
                            
                            if cost_insert_b < best_cost_insert_b:
                                best_cost_insert_b = cost_insert_b
                                best_pos_b = pos_b
                        
                        # Delta total: remova + inserções
                        delta = cost_remove_a + cost_remove_b - best_cost_insert_a - best_cost_insert_b
                        
                        if delta > best_delta:
                            best_delta = delta
                            best_move = (r1_idx, i, r2_idx, j, best_pos_a, best_pos_b, delta)
        
        if best_move:
            r1_idx, i, r2_idx, j, best_pos_a, best_pos_b, _ = best_move
            client_a = solution.routes[r1_idx][i]
            client_b = solution.routes[r2_idx][j]
            
            # Remove A de r1 e B de r2
            route1_without_a = solution.routes[r1_idx][:i] + solution.routes[r1_idx][i+1:]
            route2_without_b = solution.routes[r2_idx][:j] + solution.routes[r2_idx][j+1:]
            
            # Insere B em melhor posição de r1
            route1_new = route1_without_a[:best_pos_b] + [client_b] + route1_without_a[best_pos_b:]
            
            # Insere A em melhor posição de r2 (ajusta índice se necessário)
            if best_pos_a > j:
                best_pos_a -= 1  # Ajusta porque B foi removido antes
            route2_new = route2_without_b[:best_pos_a] + [client_a] + route2_without_b[best_pos_a:]
            
            solution.routes[r1_idx] = route1_new
            solution.routes[r2_idx] = route2_new
            
            solution.route_demands[r1_idx] += demands[client_b] - demands[client_a]
            solution.route_demands[r2_idx] += demands[client_a] - demands[client_b]
            
            improved = True
        
        if improved:
            # Limpeza: remove rotas vazias
            solution.routes = [r for r in solution.routes if r]
            solution.route_demands = [d for d in solution.route_demands if d > 0]
    return solution


def polimento_final_timed(sol: Solution, t_deadline: float) -> Solution:
    """
    Refino final cronometrado inspirado em ILS: usa 100% do tempo restante.

    Fase 1 — Polimento completo
    ---------------------------
    Aplica a sequência de operadores até convergência:
    1. or-opt(max_seg=5) — blocos de 2-5 clientes; vizinhança nova vs VND
       (VND interno usa max_seg=3 — seg 4 e 5 nunca foram explorados).
    2. 2-opt        — re-polir intra-rota.
    3. shift        — re-polir inter-rota.
    4. swap         — troca simétrica de clientes.
    5. 2-opt*       — troca de sufixos inter-rota.
    6. 2-opt        — passagem final intra-rota.

    Fase 2 — inspiração em ILS para o tempo restante
    ------------------------------------------------
    Após convergência dos operadores (ótimo local), o tempo restante é
    aproveitado com uma inspiração em ILS:
      - Perturbar o best com Double Bridge (4-opt não-sequencial)
      - Re-polir o candidato com os mesmos operadores
      - Aceitar somente se melhorar (critério greedy — sem degradação)
      - Repetir até o prazo esgotar

    Esta combinação garante que NENHUM segundo do orçamento N é desperdiçado:
    enquanto houver tempo, o algoritmo está ativamente explorando novas
    bacias de atração a partir do melhor ótimo local conhecido.

    Parameters
    ----------
    sol : Solution
        Solução de entrada. Não é modificada in-place — o resultado é
        retornado como um novo objeto (ou o mesmo se não houve melhoria).
    t_deadline : float
        Instante absoluto (``time.time()``) até o qual o refino pode correr.
        Normalmente ``t_start + time_budget`` da instância.

    Returns
    -------
    Solution
        Melhor solução encontrada dentro do prazo.
    """
    if time.time() >= t_deadline:
        return sol

    problem = sol.problem
    rng = np.random.default_rng()

    def _polish(s: Solution) -> None:
        """Aplica todos os operadores in-place até convergência ou prazo."""
        for op in [
            lambda x: run_or_opt(x, max_seg=5),
            run_2opt,
            run_shift,
            run_swap,
            run_2opt_star,
            run_2opt,
        ]:
            if time.time() >= t_deadline:
                return
            op(s)

    # ── Fase 1: polimento inicial ────────────────────────────────────────────
    _polish(sol)
    best     = sol
    best_cost = best.total_cost

    # ── Fase 2: refinamento inspirado em ILS (usa 100% do tempo restante) ────
    # Cada iteração: Double Bridge (escapa ótimo local) + polimento completo.
    # Aceita somente melhorias — garante que ``best`` nunca piora.
    while time.time() < t_deadline:
        # Perturbação: Double Bridge sobre o best atual (retorna nova Solution)
        candidate = double_bridge(best, problem, rng)

        # Polimento do candidato perturbado
        _polish(candidate)

        # Aceitar somente se viável e melhor
        if candidate.is_feasible() and candidate.total_cost < best_cost:
            best      = candidate
            best_cost = candidate.total_cost

    return best


if __name__ == "__main__":
    import os
    from ..data import read_vrp_instance
    from ..algorithms.constructive import clarke_wright
    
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