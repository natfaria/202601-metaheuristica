"""
Auto-parametrização para metaheurísticas — calibração sem amostragem cara.

Heurísticas simples baseadas em:
- Dimensão do problema (N)
- Número de veículos (k)
- Tamanho médio de rota
- Capacidade dos veículos
"""
from __future__ import annotations
from typing import Dict, Any
from core.parser import ProblemInstance


def auto_tune_sa(problem: ProblemInstance) -> Dict[str, Any]:
    """
    Auto-tune para SA (Simulated Annealing).
    
    Retorna dict com parâmetros calibrados:
    - alpha_min: penalidade mínima (início, exploração)
    - alpha_max: penalidade máxima (fim, intensificação)
    - beta_min: penalidade veículos mínima (fim, refino custo)
    - beta_max: penalidade veículos máxima (início, força k)
    """
    N = problem.dimension
    k_vehicles = problem.min_vehicles or 5
    
    return {
        'alpha_min': max(30.0, 60.0 * (N / 100.0) ** 0.3),
        'alpha_max': max(100.0, 250.0 * (N / 100.0) ** 0.4),
        'beta_min': max(100.0, 250.0 * (k_vehicles / 10.0) ** 0.5),
        'beta_max': max(1000.0, 3000.0 * (k_vehicles / 10.0) ** 0.6),
    }


def auto_tune_vns(problem: ProblemInstance) -> Dict[str, Any]:
    """
    Auto-tune para VNS (Variable Neighborhood Search).
    
    Retorna dict com parâmetros recomendados:
    - k_min: vizinhança mínima inicial
    - k_max: vizinhança máxima
    - reset_threshold: iterações para reset
    """
    N = problem.dimension
    k_vehicles = problem.min_vehicles or 5
    
    return {
        'k_min': 2,
        'k_max': min(5, max(3, N // 20)),  # cresce com instância
        'reset_threshold': max(100, int(500 * (N / 100.0) ** 0.4)),
    }


def auto_tune_ils(problem: ProblemInstance) -> Dict[str, Any]:
    """
    Auto-tune para ILS (Iterated Local Search).
    
    Retorna dict com parâmetros recomendados:
    - perturbation_strength: força de perturbação (1-5)
    - accept_worse_threshold: aceita piora até quanto (fração de custo)
    """
    N = problem.dimension
    
    return {
        'perturbation_strength': max(1, min(4, N // 50)),  # 1-4
        'accept_worse_threshold': 0.01 * (N / 100.0),  # aumenta com N
    }


def auto_tune_grasp(problem: ProblemInstance) -> Dict[str, Any]:
    """
    Auto-tune para GRASP (Greedy Randomized Adaptive Search).
    
    Retorna dict com parâmetros recomendados:
    - alpha: randomização na fase construtiva (0.0-1.0)
    - num_iterations: número de iterações GRASP
    """
    N = problem.dimension
    k_vehicles = problem.min_vehicles or 5
    
    return {
        'alpha': min(0.9, 0.3 + 0.001 * N),  # maior randomização para instâncias grandes
        'num_iterations': max(50, int(200 * (k_vehicles / 10.0) ** 0.3)),
    }


def auto_tune_aco(problem: ProblemInstance) -> Dict[str, Any]:
    """
    Auto-tune para ACO (Ant Colony Optimization).
    
    Retorna dict com parâmetros recomendados:
    - n_ants: número de formigas
    - evaporation_rate: taxa de evaporação (0-1)
    - alpha, beta: pesos de feromônio e distância
    """
    N = problem.dimension
    
    return {
        'n_ants': max(10, min(50, N // 5)),  # 10-50 formigas
        'evaporation_rate': 0.05 + 0.01 * (N / 1000.0),  # aumenta lentamente
        'alpha': 1.0,
        'beta': 2.0 + 0.5 * (N / 100.0),  # favorece distância em grandes instâncias
    }


def auto_tune_alns(problem: ProblemInstance) -> Dict[str, Any]:
    """
    Auto-tune para ALNS (Adaptive Large Neighborhood Search).
    
    Retorna dict com parâmetros recomendados:
    - destroy_size: fração de clientes a destruir (0.05-0.25)
    - theta_max: parâmetro de adaptação de pesos
    """
    N = problem.dimension
    
    return {
        'destroy_size': min(0.20, 0.05 + 0.03 * (N / 200.0)),  # maior para grandes
        'theta_max': 0.05,
    }


def auto_tune_ga(problem: ProblemInstance) -> Dict[str, Any]:
    """
    Auto-tune para GA (Genetic Algorithm).
    
    Retorna dict com parâmetros recomendados:
    - pop_size: tamanho da população
    - generations: gerações máximas
    - mutation_rate: taxa de mutação
    - stagnation_limit: gerações para restart
    """
    N = problem.dimension
    
    return {
        'pop_size': max(30, min(100, int(50 * (N / 50.0) ** 0.3))),
        'generations': max(100, int(300 * (N / 100.0) ** 0.2)),
        'mutation_rate': 0.1 + 0.05 * (N / 100.0),
        'stagnation_limit': max(20, int(50 * (N / 100.0) ** 0.4)),
    }
