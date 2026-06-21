"""
Módulo responsável por representar e gerenciar o estado de uma solução do CVRP.

OTIMIZAÇÃO: Cache Lazy (inspirado em solver C++ elite)
  - Separa custo de distância e penalização por excesso de veículos
  - Recalcula apenas quando flag _cost_dirty=True
  - Operadores podem atualizar incrementalmente evitando recálculo total
"""
import copy
from typing import List
from .. import data as parser
from .objective import get_total_cost

class Solution:
    """
    Representa e gerencia o estado dinâmico de uma solução do CVRP.

    Atua como contêiner mutável de rotas e demandas, com cache lazy de custo
    para evitar recálculos desnecessários durante busca local.

    Attributes
    ----------
    problem : ProblemInstance
        Referência ao problema associado (imutável).
    routes : List[List[int]]
        Lista de rotas; cada rota é uma lista de índices de clientes.
    route_demands : List[int]
        Carga atual de cada rota, na mesma ordem de ``routes``.
    _distance_cost : int
        Cache do custo total de distâncias (recalculado quando _cost_dirty=True).
    _cost_dirty : bool
        Flag indicando que cache está inválido (True = recalcular, False = usar cache).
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
        
        # CACHE LAZY: Custo de distância e flag de invalidação
        self._distance_cost = get_total_cost(self.routes, self.problem)
        self._cost_dirty = False

    @property
    def total_cost(self) -> int:
        """
        Custo total da solução com cache lazy.

        Se _cost_dirty=True, recalcula; caso contrário, retorna cache.
        Penalização por excesso de veículos: +10000 por rota acima do limite.

        Returns
        -------
        int
            Somatório das distâncias + penalização por veículos extras.
        """
        # Recalcular apenas se invalidado
        if self._cost_dirty:
            self._distance_cost = get_total_cost(self.routes, self.problem)
            self._cost_dirty = False
        
        # Somar penalização por excesso de veículos
        extra_veh = self.extra_vehicles()
        return self._distance_cost + (10000 * extra_veh)
    
    @property
    def penalized_cost(self) -> int:
        """
        Alias para total_cost (compatibilidade com interface C++).
        """
        return self.total_cost
    
    def invalidate_cost(self):
        """
        Marca o cache de custo como inválido.
        
        Chamar após modificações diretas em routes/route_demands
        que não forem feitas via operadores que já atualizam o cache.
        """
        self._cost_dirty = True

    def is_feasible(self) -> bool:
        """
        Verifica se a solução respeita as restrições do CVRP.

        Retorna ``True`` apenas se todas as rotas estiverem dentro da capacidade
        do veículo e o número de rotas não exceder o limite de veículos da
        instância (quando informado em ``problem.min_vehicles``).

        Returns
        -------
        bool
            ``True`` se a solução for viável; ``False`` caso contrário.
        """
        cap_ok = all(demand <= self.problem.capacity for demand in self.route_demands)
        if not cap_ok:
            return False
        if self.problem.min_vehicles is None:
            return True
        return len(self.routes) <= self.problem.min_vehicles

    def extra_vehicles(self) -> int:
        """
        Retorna o número de rotas acima do limite de veículos da instância.

        Se ``problem.min_vehicles`` não for informado, retorna 0.
        """
        if self.problem.min_vehicles is None:
            return 0
        return max(0, len(self.routes) - self.problem.min_vehicles)

    def clone(self) -> 'Solution':
        """
        Cria uma cópia rápida da solução para testes de movimentos de busca local.

        Usa compreensão de lista (5-10x mais rápido que copy.deepcopy).
        Copia também os flags de cache lazy.

        Returns
        -------
        Solution
            Nova instância com ``routes``, ``route_demands``, e cache independentes.
        """
        new_sol = Solution(self.problem)
        # OTIMIZADO: Compreensão de lista é 5-10x mais rápido que copy.deepcopy()
        new_sol.routes = [r[:] for r in self.routes]
        new_sol.route_demands = self.route_demands[:]
        # Copia estado do cache
        new_sol._distance_cost = self._distance_cost
        new_sol._cost_dirty = self._cost_dirty
        return new_sol

if __name__ == "__main__":
    from ..data import read_vrp_instance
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