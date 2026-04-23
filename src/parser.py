"""
Módulo de leitura para instâncias do Capacitated Vehicle Routing Problem (CVRP).
Focado no formato TSPLIB.
"""
import math
import os
from dataclasses import dataclass
from typing import List, Tuple, Optional

@dataclass
class ProblemInstance:
    """
    Estrutura de dados imutável que representa uma instância do CVRP.

    Contém todas as informações físicas do problema lidas do arquivo .vrp,
    incluindo a matriz de distâncias pré-calculada.

    Attributes
    ----------
    name : str
        Identificador textual da instância (campo NAME do arquivo .vrp).
    dimension : int
        Número total de nós, incluindo o depósito (nó 0).
    capacity : int
        Capacidade máxima de carga de cada veículo.
    coords : List[Tuple[float, float]]
        Lista de coordenadas (x, y) de cada nó, indexada de 0 a
        ``dimension - 1``.
    demands : List[int]
        Lista de demandas de cada nó, indexada de 0 a ``dimension - 1``.
        O depósito (índice 0) tem demanda 0.
    dist_matrix : List[List[int]]
        Matriz de distâncias inteiras pré-calculadas (arredondamento EUC_2D).
        ``dist_matrix[i][j]`` é a distância inteira do nó i ao nó j.
    optimal_value : int or None, optional
        Valor ótimo conhecido extraído do campo COMMENT do arquivo, quando
        disponível. ``None`` se não informado.
    """
    name: str
    dimension: int
    capacity: int
    coords: List[Tuple[float, float]]
    demands: List[int]
    dist_matrix: List[List[int]]
    optimal_value: Optional[int] = None  # <--- NOVA PROPRIEDADE

def read_vrp_instance(filepath: str) -> ProblemInstance:
    """
    Lê um arquivo .vrp no formato TSPLIB e retorna os dados da instância.

    Processa o cabeçalho (NAME, DIMENSION, CAPACITY, COMMENT), a seção
    NODE_COORD_SECTION e a seção DEMAND_SECTION. Ao final, pré-calcula a
    matriz de distâncias inteiras usando a métrica euclidiana 2D (EUC_2D)
    com arredondamento padrão TSPLIB (``int(dist + 0.5)``).

    Parameters
    ----------
    filepath : str
        Caminho absoluto ou relativo para o arquivo ``.vrp``.

    Returns
    -------
    ProblemInstance
        Objeto populado com todos os dados da instância e a matriz de
        distâncias pré-calculada.

    Notes
    -----
    O valor ótimo é extraído apenas quando a linha COMMENT contém a
    substring ``"Optimal value:"``.
    """
    with open(filepath, 'r') as f:
        lines = f.readlines()

    name = ""
    dimension = 0
    capacity = 0
    optimal_value = None  # Variável temporária para guardar o ótimo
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
        # NOVA LÓGICA: Extrair o valor ótimo da linha COMMENT
        elif line.startswith("COMMENT") and "Optimal value:" in line:
            try:
                opt_str = line.split("Optimal value:")[-1].replace(")", "").strip()
                optimal_value = int(opt_str)
            except ValueError:
                pass
        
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

    # Pré-cálculo da matriz de distâncias
    dist_matrix = [[0] * dimension for _ in range(dimension)]
    for i in range(dimension):
        for j in range(dimension):
            if i == j: 
                continue
            x1, y1 = coords[i]
            x2, y2 = coords[j]
            dist = math.sqrt((x1 - x2)**2 + (y1 - y2)**2)
            dist_matrix[i][j] = int(dist + 0.5) 

    return ProblemInstance(
        name=name,
        dimension=dimension,
        capacity=capacity,
        coords=coords,
        demands=demands,
        dist_matrix=dist_matrix,
        optimal_value=optimal_value  # Passando o valor para a classe
    )

if __name__ == "__main__":
    test_path = "instances/A/A-n32-k5.vrp"
    if os.path.exists(test_path):
        problem = read_vrp_instance(test_path)
        print(f"--- Instância {problem.name} ---")
        print(f"Ótimo Conhecido: {problem.optimal_value}")