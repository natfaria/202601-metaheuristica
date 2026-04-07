"""
Módulo responsável por representar e gerenciar o estado de uma solução do CVRP.
"""
import copy
from typing import List
from parser import ProblemInstance
from objective import get_total_cost

class Solution:
    """
    Representa uma solução para o CVRP. 
    Atua como um contêiner de dados para rotas e demandas.
    """
    
    def __init__(self, problem: ProblemInstance):
        """Inicializa a solução no estado trivial (um cliente por rota)."""
        self.problem = problem
        
        # Cada cliente (1 a N-1) começa em sua própria rota
        self.routes: List[List[int]] = [[i] for i in range(1, problem.dimension)]
        
        # Demandas iniciais de cada rota
        self.route_demands: List[int] = [problem.demands[i] for i in range(1, problem.dimension)]

    @property
    def total_cost(self) -> int:
        """
        Calcula o custo total dinamicamente.
        Garante que o custo nunca esteja 'desatualizado' em relação às rotas.
        """
        return get_total_cost(self.routes, self.problem)

    def is_feasible(self) -> bool:
        """Verifica a viabilidade baseada na capacidade Q."""
        return all(demand <= self.problem.capacity for demand in self.route_demands)

    def clone(self) -> 'Solution':
        """Retorna uma cópia profunda da solução para testes de movimentos."""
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