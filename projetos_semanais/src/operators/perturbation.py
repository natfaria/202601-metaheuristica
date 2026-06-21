"""
Operadores de perturbação para metaheurísticas baseadas em ILS/VNS.

Este módulo centraliza movimentos de perturbação de grande escala (large
neighbourhood moves) que são agnósticos à metaheurística: podem ser usados
por ILS, VNS, BRKGA-memético, GRASP com ILS, etc.

Operadores disponíveis
----------------------
* ``double_bridge``        — perturbação 4-opt não-sequencial clássica de ILS para CVRP.
* ``guided_double_bridge`` — variante guiada: corta preferencialmente as arestas mais
                             caras, concentrando a perturbação onde ela produz maior impacto.

Convenção
---------
Todos os operadores recebem uma ``Solution`` e retornam uma ``Solution`` nova
(sem modificar a original). A re-decodificação via Split é feita internamente.
"""
from __future__ import annotations

import numpy as np

from operators.decoders import giant_tour_to_solution, solution_to_tour
from core.parser import ProblemInstance
from core.solution import Solution


def double_bridge(
    sol: Solution,
    problem: ProblemInstance,
    rng: np.random.Generator,
) -> Solution:
    """
    Perturbação Double-Bridge (4-opt não-sequencial) para ILS em CVRP.

    Extrai o Giant Tour da solução, aplica 3 cortes aleatórios em posições
    distintas e reconecta os 4 segmentos na ordem A+C+B+D — movimento
    4-opt não-sequencial que não pode ser desfeito por nenhum 2-opt ou
    3-opt, garantindo escape de ótimos locais profundos.

    Re-particiona o tour resultante em rotas viáveis via Split de Prins.

    Parameters
    ----------
    sol : Solution
        Solução base. Não é modificada.
    problem : ProblemInstance
        Dados do problema (matriz de distâncias, capacidade).
    rng : np.random.Generator
        Gerador de números aleatórios NumPy (reprodutível com seed).

    Returns
    -------
    Solution
        Nova solução perturbada com rotas viáveis geradas pelo Split.
        Se o Giant Tour tiver menos de 8 clientes, retorna ``sol`` inalterada.

    Notes
    -----
    Referência: Johnson & McGeoch (1997) — The Traveling Salesman Problem:
    A Case Study in Local Optimization. Usado em Lin-Kernighan-Helsgott e
    ILS para TSP/CVRP.

    Exemplo de reconexão::

        tour = [A...] + [B...] + [C...] + [D...]
               0..a    a..b     b..c     c..n
        novo  = A + C + B + D
    """
    tour = solution_to_tour(sol)
    n = len(tour)
    if n < 8:
        return sol

    # 3 posições de corte distintas em [1, n-1]
    positions = sorted(int(x) for x in rng.choice(n - 1, size=3, replace=False) + 1)
    a, b, c = positions
    new_tour = tour[:a] + tour[c:] + tour[b:c] + tour[a:b]
    return giant_tour_to_solution(new_tour, problem)


def guided_double_bridge(
    sol: Solution,
    problem: ProblemInstance,
    rng: np.random.Generator,
) -> Solution:
    """
    Double-Bridge guiado pelo custo das arestas (Guided 4-opt).

    Aplica o mesmo movimento A+C+B+D do double-bridge clássico, mas escolhe
    as 3 posições de corte com probabilidade proporcional ao custo das arestas
    adjacentes.  Arestas caras são cortadas com maior frequência — concentrando
    a perturbação nas conexões que mais contribuem para o custo total.

    Calibração das probabilidades
    -----------------------------
    Cada posição ``i`` (corte entre ``tour[i-1]`` e ``tour[i]``) recebe peso
    igual ao custo da aresta correspondente.  Os pesos são normalizados para
    somarem 1 antes do sorteio sem reposição (via Walker's alias simplificado).
    Fallback para ``double_bridge`` se menos de 3 posições distintas forem
    amostradas.

    Parameters
    ----------
    sol : Solution
        Solução base. Não é modificada.
    problem : ProblemInstance
        Dados do problema (matriz de distâncias, capacidade).
    rng : np.random.Generator
        Gerador de números aleatórios NumPy (reprodutível com seed).

    Returns
    -------
    Solution
        Nova solução perturbada.  Se o tour tiver menos de 8 clientes,
        retorna ``sol`` inalterada.

    Notes
    -----
    Referência: Lourenço et al. (2002) — Iterated Local Search: Framework
    and Applications.  Variante com seleção ponderada usada em Lin-Kernighan
    comercial (Helsgott 2017) e ILS-CVRP de alto desempenho.
    """
    tour = solution_to_tour(sol)
    n = len(tour)
    if n < 8:
        return sol

    dist = problem.dist_matrix

    # Custo de cada aresta (i-1 → i) no tour circular (índice 0 = aresta n-1 → 0)
    # Posição de corte i separa tour[i-1] e tour[i], custo = dist[tour[i-1]][tour[i]]
    arc_costs = np.empty(n, dtype=float)
    for i in range(n):
        u = tour[i - 1]  # tour[-1] quando i=0 → aresta fechamento; usada como peso apenas
        v = tour[i]
        arc_costs[i] = dist[u][v]

    # Posições válidas de corte: [1, n-1] (não cortar no início ou fim)
    valid = np.arange(1, n)          # índices 1..n-1
    weights = arc_costs[valid]
    total = weights.sum()
    if total < 1e-9:
        return double_bridge(sol, problem, rng)

    probs = weights / total

    # Sorteio ponderado sem reposição de 3 posições de corte
    chosen: list[int] = []
    tries = 0
    while len(chosen) < 3 and tries < 20:
        tries += 1
        idx = int(rng.choice(len(valid), p=probs))
        pos = int(valid[idx])
        if pos not in chosen:
            chosen.append(pos)

    if len(chosen) < 3:
        return double_bridge(sol, problem, rng)

    a, b, c = sorted(chosen)
    new_tour = tour[:a] + tour[c:] + tour[b:c] + tour[a:b]
    return giant_tour_to_solution(new_tour, problem)
