"""
Módulo responsável por representar e gerenciar o estado de uma solução do CVRP.
"""
import copy
from typing import List
from parser import ProblemInstance

class Solution:
    """
    Representa uma solução mutável para o Problema de Roteamento de Veículos.
    Mantém o controle das rotas atuais, cargas dos veículos e custo total.
    """
    
    def __init__(self, problem: ProblemInstance):
        """
        Inicializa a solução no 'estado zero' (trivial).
        Cada cliente é alocado em uma rota exclusiva de ida e volta ao depósito.
        
        Args:
            problem (ProblemInstance): Dados imutáveis da instância lida pelo parser.
        """
        self.problem = problem
        
        # Estado Inicial: Uma rota individual para cada cliente (ignora o depósito 0)
        # Ex: [[1], [2], [3], ..., [31]]
        self.routes: List[List[int]] = [[i] for i in range(1, problem.dimension)]
        
        # Controle de carga: Demanda inicial de cada rota isolada
        self.route_demands: List[int] = [problem.demands[i] for i in range(1, problem.dimension)]
        
        self.total_cost: int = 0
        self.calculate_cost()

    def calculate_cost(self) -> int:
        """
        Calcula a função objetivo (distância total percorrida).
        Inclui implicitamente o custo de saída do depósito (0) e retorno a ele.
        
        Returns:
            int: O custo total da solução atual.
        """
        dist_matrix = self.problem.dist_matrix
        cost = 0
        
        for route in self.routes:
            if not route: # Ignora rotas que ficaram vazias após fusões
                continue
                
            # Ida do depósito para o primeiro cliente da rota
            cost += dist_matrix[0][route[0]]
            
            # Caminho entre os clientes dentro da rota
            for i in range(len(route) - 1):
                cost += dist_matrix[route[i]][route[i+1]]
                
            # Volta do último cliente para o depósito
            cost += dist_matrix[route[-1]][0]
            
        self.total_cost = cost
        return self.total_cost

    def is_feasible(self) -> bool:
        """
        Verifica se a solução atual respeita a restrição de capacidade do veículo (Q).
        
        Returns:
            bool: True se for viável, False se houver estouro de capacidade.
        """
        for demand in self.route_demands:
            if demand > self.problem.capacity:
                return False
        return True

    def clone(self) -> 'Solution':
        """
        Cria uma cópia profunda (deep copy) da solução atual. 
        Essencial para testar movimentos na Busca Local sem alterar o estado original.
        
        Returns:
            Solution: Uma cópia independente da solução.
        """
        # Criamos uma nova instância vazia
        new_sol = Solution(self.problem)
        
        # Sobrescrevemos os dados recém-criados com cópias exatas do estado atual
        new_sol.routes = copy.deepcopy(self.routes)
        new_sol.route_demands = self.route_demands.copy()
        new_sol.total_cost = self.total_cost
        
        return new_sol

if __name__ == "__main__":
    from parser import read_vrp_instance
    import os
    
    # Testando o arquivo de forma isolada
    test_path = "instances/A/A-n32-k5.vrp"
    
    if os.path.exists(test_path):
        # 1. Lê os dados físicos
        instancia = read_vrp_instance(test_path)
        
        # 2. Cria o estado zero da solução
        solucao = Solution(instancia)
        
        print("--- Estrutura Inicial (Estado Zero) Criada ---")
        print(f"Viável? {solucao.is_feasible()}")
        print(f"Total de Rotas Isoladas: {len(solucao.routes)}")
        print(f"Custo Inicial (Pior Cenário): {solucao.total_cost}")
        print(f"Rotas Atuais (Top 3): {solucao.routes[:3]}")
    else:
        print("Arquivo de teste não encontrado na raiz.")