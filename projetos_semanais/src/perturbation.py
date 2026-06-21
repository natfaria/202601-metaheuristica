"""
Operadores de perturbação para metaheurísticas baseadas em ILS/VNS.

Este módulo centraliza movimentos de perturbação de grande escala (large
neighbourhood moves) que são agnósticos à metaheurística: podem ser usados
por ILS, VNS, BRKGA-memético, GRASP com ILS, etc.

Operadores disponíveis
----------------------
* ``double_bridge`` — perturbação 4-opt não-sequencial clássica de ILS para CVRP.

Convenção
---------
Todos os operadores recebem uma ``Solution`` e retornam uma ``Solution`` nova
(sem modificar a original). A re-decodificação via Split é feita internamente.
"""
from __future__ import annotations

import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

import numpy as np

from decoders import giant_tour_to_solution, solution_to_tour
from parser import ProblemInstance
from solution import Solution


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
