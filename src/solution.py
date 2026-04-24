"""
Módulo responsável por representar e gerenciar o estado de uma solução do CVRP.
"""
import copy
from typing import List
import parser
from objective import get_total_cost

class Solution:
    """
    Representa e gerencia o estado dinâmico de uma solução do CVRP.

    Atua como contêiner mutável de rotas e demandas, expondo o custo
    total como propriedade calculada sob demanda.

    Attributes
    ----------
    problem : ProblemInstance
        Referência ao problema associado (imutável).
    routes : List[List[int]]
        Lista de rotas; cada rota é uma lista de índices de clientes
        (inteiros de 1 a ``problem.dimension - 1``), sem incluir o depósito.
    route_demands : List[int]
        Carga atual de cada rota, na mesma ordem de ``routes``.
        Mantida sincronizada manualmente pelos operadores de busca local.
    """
    
    def __init__(self, problem: parser.ProblemInstance):
        """
        Inicializa a solução no estado trivial: cada cliente em sua própria rota.

        Parameters
        ----------
        problem : ProblemInstance
            Instância do problema cujos dados serão usados para construir
            e validar a solução.
        """
        self.problem = problem
        
        # Cada cliente (1 a N-1) começa em sua própria rota
        self.routes: List[List[int]] = [[i] for i in range(1, problem.dimension)]
        
        # Demandas iniciais de cada rota
        self.route_demands: List[int] = [problem.demands[i] for i in range(1, problem.dimension)]

    @property
    def total_cost(self) -> int:
        """
        Custo total da solução, calculado dinamicamente.

        Soma o custo de todas as rotas via ``get_total_cost``, garantindo
        que o valor nunca fique desatualizado em relação ao estado de
        ``routes``.

        Returns
        -------
        int
            Somatório das distâncias percorridas em todas as rotas,
            incluindo os trechos depósito→primeiro e último→depósito.
        """
        return get_total_cost(self.routes, self.problem)

    def is_feasible(self) -> bool:
        """
        Verifica se a solução respeita as restrições de capacidade e número de veículos.

        Returns
        -------
        bool
            ``True`` se todas as rotas tiverem demanda acumulada menor ou igual a
            ``problem.capacity`` e o número de rotas não exceder
            ``problem.min_vehicles`` (quando definido); ``False`` caso contrário.
        """
        # Checa capacidade de cada rota
        if not all(demand <= self.problem.capacity for demand in self.route_demands):
            return False
        # Checa numero de veículos apenas se min_vehicles for conhecido (não None)
        if (self.problem.min_vehicles is not None) and (len(self.routes) > self.problem.min_vehicles):
            return False
        return True

    def clone(self) -> 'Solution':
        """
        Cria e retorna uma cópia profunda da solução.

        Útil para testar movimentos de busca local sem modificar o
        objeto original.

        Returns
        -------
        Solution
            Nova instância com ``routes`` e ``route_demands`` completamente
            independentes da solução original.
        """
        new_sol = Solution(self.problem)
        new_sol.routes = copy.deepcopy(self.routes)
        new_sol.route_demands = self.route_demands.copy()
        return new_sol

if __name__ == "__main__":
    from parser import read_vrp_instance
    import os
    
    test_path = "instances/A/A-n32-k5.vrp"
    if os.path.exists(test_path):
        instancia = read_vrp_instance(test_path)
        solucao = Solution(instancia)
        
        print("--- Estrutura Solution (Refatorada) ---")
        print(f"Viável? {solucao.is_feasible()}")
        # Note que acessamos como atributo, mas o Python executa a função por baixo:
        print(f"Custo Dinâmico: {solucao.total_cost}") 
    else:
        print("Arquivo de teste não encontrado.")