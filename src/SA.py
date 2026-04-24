import math
import random
import time
from solution import Solution

def run_simulated_annealing(initial_sol, t0=100.0, tf=0.01, alpha=0.99, max_iter=1000):
    """
    Executa o Simulated Annealing para o CVRP.
    
    t0: Temperatura inicial (alta para explorar)
    tf: Temperatura final (baixa para convergir)
    alpha: Fator de resfriamento (0.8 a 0.99)
    """
    current_sol = initial_sol.clone()
    best_sol = initial_sol.clone()
    t = t0
    
    while t > tf:
        for _ in range(max_iter):
            # 1. Gera um vizinho aleatório usando os operadores existentes
            neighbor = generate_random_neighbor(current_sol)
            
            delta = neighbor.total_cost - current_sol.total_cost
            
            # 2. Critério de Aceitação de Metropolis
            if delta < 0 or random.random() < math.exp(-delta / t):
                current_sol = neighbor
                
                # 3. Atualiza o melhor global (sempre respeitando viabilidade)
                if current_sol.is_feasible() and current_sol.total_cost < best_sol.total_cost:
                    best_sol = current_sol.clone()
        
        # 4. Resfriamento Geométrico
        t *= alpha
        
    return best_sol