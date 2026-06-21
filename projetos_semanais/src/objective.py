"""
Módulo responsável pelo cálculo da Função Objetivo e Avaliação de Movimentos.
"""
import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

from typing import List
from parser import ProblemInstance

def get_route_cost(route: List[int], problem: ProblemInstance) -> int:
    """
    Calcula o custo de deslocamento de uma única rota, incluindo o depósito.

    Percorre o arco depósito→primeiro cliente, todos os arcos consecutivos
    entre clientes e o arco último cliente→depósito.

    Parameters
    ----------
    route : List[int]
        Lista de índices de clientes que compõem a rota (sem o depósito).
        Retorna 0 imediatamente se a lista estiver vazia.
    problem : ProblemInstance
        Instância do problema que fornece a matriz de distâncias
        ``problem.dist_matrix``.

    Returns
    -------
    int
        Custo inteiro total da rota (distância euclidiana arredondada).
    """
    if not route:
        return 0
    
    dist = problem.dist_matrix
    cost = dist[0][route[0]]  # Depósito -> Primeiro
    
    for i in range(len(route) - 1):
        cost += dist[route[i]][route[i+1]]
        
    cost += dist[route[-1]][0]  # Último -> Depósito
    return cost

def get_total_cost(routes: List[List[int]], problem: ProblemInstance) -> int:
    """
    Calcula o custo total da solução somando o custo de todas as rotas.

    Parameters
    ----------
    routes : List[List[int]]
        Lista de rotas; cada rota é uma lista de índices de clientes.
    problem : ProblemInstance
        Instância do problema que fornece a matriz de distâncias.

    Returns
    -------
    int
        Somatório dos custos individuais de todas as rotas.
    """
    return sum([get_route_cost(r, problem) for r in routes])