"""
Módulo de leitura (Parser) para instâncias do Capacitated Vehicle Routing Problem (CVRP).
Focado no formato TSPLIB .
"""
import math
import os
from dataclasses import dataclass
from typing import List, Tuple

@dataclass
class ProblemInstance:
    """Estrutura de dados que representa os dados físicos e imutáveis de uma instância CVRP."""
    name: str
    dimension: int
    capacity: int
    coords: List[Tuple[float, float]]
    demands: List[int]
    dist_matrix: List[List[int]]

def read_vrp_instance(filepath: str) -> ProblemInstance:
    """
    Lê um arquivo .vrp e extrai os dados da instância.
    Pré-calcula a matriz de distâncias usando a métrica EUC_2D (arredondamento para o inteiro mais próximo).
    
    Args:
        filepath (str): Caminho para o arquivo .vrp.
        
    Returns:
        ProblemInstance: Um objeto contendo todos os dados estruturados.
    """
    with open(filepath, 'r') as f:
        lines = f.readlines()

    name = ""
    dimension = 0
    capacity = 0
    coords = []
    demands = []

    mode = None
    for line in lines:
        line = line.strip()
        if not line or line == "EOF": 
            continue

        # Processamento do cabeçalho
        if line.startswith("NAME"): 
            name = line.split(":")[-1].strip()
        elif line.startswith("DIMENSION"): 
            dimension = int(line.split(":")[-1])
        elif line.startswith("CAPACITY"): 
            capacity = int(line.split(":")[-1])
        
        # Controle de seções
        elif line.startswith("NODE_COORD_SECTION"):
            mode = "COORDS"
            continue
        elif line.startswith("DEMAND_SECTION"):
            mode = "DEMANDS"
            continue
        elif line.startswith("DEPOT_SECTION"):
            mode = None 
            continue

        # Leitura dos dados
        if mode == "COORDS":
            parts = line.split()
            coords.append((float(parts[1]), float(parts[2])))
        elif mode == "DEMANDS":
            parts = line.split()
            demands.append(int(parts[1]))

    # Pré-cálculo da matriz de distâncias com a métrica EUC_2D da TSPLIB
    dist_matrix = [[0] * dimension for _ in range(dimension)]
    
    for i in range(dimension):
        for j in range(dimension):
            if i == j: 
                continue
            x1, y1 = coords[i]
            x2, y2 = coords[j]
            
            # Distância Euclidiana exata
            dist = math.sqrt((x1 - x2)**2 + (y1 - y2)**2)
            
            # Arredondamento oficial TSPLIB, nint: inteiro mais próximo
            dist_matrix[i][j] = int(dist + 0.5) 

    # Retorna o dataclass estruturado
    return ProblemInstance(
        name=name,
        dimension=dimension,
        capacity=capacity,
        coords=coords,
        demands=demands,
        dist_matrix=dist_matrix
    )

if __name__ == "__main__":
    test_path = "instances/A/A-n32-k5.vrp"
    
    if os.path.exists(test_path):
        problem = read_vrp_instance(test_path)
        print(f"--- Instância {problem.name} carregada com sucesso ---")
        print(f"Dimensão: {problem.dimension} nós")
        print(f"Capacidade (Q): {problem.capacity}")
        print(f"Coordenada do Depósito: {problem.coords[0]}")
        print(f"Distância do Depósito ao Nó 2: {problem.dist_matrix[0][1]}")
    else:
        print(f"Arquivo não encontrado: {test_path}")