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
        Verifica se a solução respeita as restrições do CVRP.

        Retorna ``True`` apenas se todas as rotas estiverem dentro da capacidade
        do veículo e o número de rotas não exceder o limite de veículos da
        instância (quando informado em ``problem.max_vehicles``).

        Returns
        -------
        bool
            ``True`` se a solução for viável; ``False`` caso contrário.
        """
        
        # Checar capacidade é obrigatório; se falhar, a solução é inviável independentemente do número de veículos
        cap_ok = all(demand <= self.problem.capacity for demand in self.route_demands)
        if not cap_ok:
            return False

        
        # Checar se todas as rotas estão atendendo clientes distintos e se o número de rotas não excede o limite
        clientes_atendidos = set()
        for route in self.routes:
            for cliente in route:
                clientes_atendidos.add(cliente)
        if clientes_atendidos != set(range(1, self.problem.dimension)):
            return False
        
        # Checar limite de veículos, se especificado. Se não houver limite, a solução é viável
        if self.problem.max_vehicles is None:
            return True
        return len(self.routes) <= self.problem.max_vehicles # Se houver limite, a solução é viável apenas se o número de rotas for menor ou igual a esse limite

    def extra_vehicles(self) -> int:
        """
        Retorna o número de rotas acima do limite de veículos da instância.

        Se ``problem.max_vehicles`` não for informado, retorna 0.
        """
        if self.problem.max_vehicles is None:
            return 0
        return max(0, len(self.routes) - self.problem.max_vehicles)

    def clone(self) -> 'Solution':
        """
        Cria uma cópia rápida da solução para testes de movimentos de busca local.

        Usa compreensão de lista (5-10x mais rápido que copy.deepcopy).

        Returns
        -------
        Solution
            Nova instância com ``routes`` e ``route_demands`` independentes.
        """
        new_sol = Solution(self.problem)
        # OTIMIZADO: Compreensão de lista é 5-10x mais rápido que copy.deepcopy()
        new_sol.routes = [r[:] for r in self.routes]
        new_sol.route_demands = self.route_demands[:]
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