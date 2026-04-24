"""
Módulo responsável pelo cálculo da Função Objetivo e Avaliação de Movimentos.
"""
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
    if not route: return 0
    d = problem.dist_matrix
    
    # Arco 1: Depósito -> Primeiro cliente
    c1 = d[0][route[0]]
    
    # Arcos intermediários
    c_mid = 0
    for i in range(len(route) - 1):
        c_mid += d[route[i]][route[i+1]]
        
    # Arco final: Último cliente -> Depósito
    c_last = d[route[-1]][0]
    
    return c1 + c_mid + c_last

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
    return sum(get_route_cost(r, problem) for r in routes)