"""
Módulo de leitura para instâncias do Capacitated Vehicle Routing Problem (CVRP).
Focado no formato TSPLIB.
"""
import math
import os
import re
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
    optimal_value: Optional[int] = None
    max_vehicles: Optional[int] = None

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
    Fontes dos dados:
      - **optimal_value**: Campo COMMENT do .vrp (ex: "Optimal value: 784")
        É a fonte autoritária — NUNCA sobrescrever com dados do .sol.
      - **max_vehicles**: Campo COMMENT "No of trucks: N" ou fallback
        do nome (ex: "A-n51-k5" → k=5). O arquivo .sol pode ser usado
        como confirmação, mas o .vrp é a fonte principal.

    Importante: O arquivo .sol contém uma solução conhecida cujo custo
    pode ser ótimo, mas não é garantido. O optimal_value confiável
    sempre vem do .vrp.
    """
    with open(filepath, 'r') as f:
        lines = f.readlines()

    name = ""
    dimension = 0
    capacity = 0
    optimal_value = None
    max_vehicles = None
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
        elif line.startswith("COMMENT"):
            # Extrair valor ótimo
            if "Optimal value:" in line:
                try:
                    opt_str = line.split("Optimal value:")[-1].replace(")", "").strip()
                    optimal_value = int(opt_str)
                except ValueError:
                    pass
            # Extrair limite de veículos da linha COMMENT ("No of trucks: N")
            trucks_match = re.search(r"No of trucks:\s*(\d+)", line)
            if trucks_match:
                max_vehicles = int(trucks_match.group(1))
        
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
    # Fórmula: math.floor(d + 0.5) — equivalente exato ao (int)round() do C
    # usado pelo controlador DIMACS (iSolution.cpp).
    # Diferença em relação ao round() do Python: round() usa banker's rounding
    # (arredonda .5 para o par mais próximo), enquanto C round() e floor(d+0.5)
    # arredondam .5 sempre para cima. Para instâncias sem distâncias x.5 (sets
    # A e B) o resultado é idêntico; para instâncias X e CMT pode diferir.
    dist_matrix = [[0] * dimension for _ in range(dimension)]
    for i in range(dimension):
        for j in range(dimension):
            if i == j: continue
            x1, y1 = coords[i]
            x2, y2 = coords[j]
            d = math.sqrt((x1 - x2)**2 + (y1 - y2)**2)
            dist_matrix[i][j] = math.floor(d + 0.5)

    # Fallback: extrair max_vehicles do nome da instância (ex: A-n51-k7 -> 7)
    if max_vehicles is None:
        k_match = re.search(r"-k(\d+)", os.path.basename(filepath), re.IGNORECASE)
        if k_match:
            max_vehicles = int(k_match.group(1))

    return ProblemInstance(
        name=name,
        dimension=dimension,
        capacity=capacity,
        coords=coords,
        demands=demands,
        dist_matrix=dist_matrix,
        optimal_value=optimal_value,
        max_vehicles=max_vehicles,
    )
    
    
def read_sol_instance(filepath: str) -> Tuple[Optional[int], Optional[int]]:
    """
    Lê informações básicas de um arquivo .sol (solução).

    O arquivo .sol contém:
      - Routes: linhas começando com "Route #" (total de rotas usadas)
      - Cost: linha começando com "Cost" (custo total da solução)

    ⚠️ IMPORTANTE: O custo do .sol NÃO deve ser usado como optimal_value.
    O arquivo .sol contém uma solução conhecida (geralmente ótima, mas
    não garantido), então seu custo é apenas informativo.

    O optimal_value correto deve vir SEMPRE do arquivo .vrp
    (campo COMMENT "Optimal value: ...").

    Parameters
    ----------
    filepath : str
        Caminho para arquivo .sol

    Returns
    -------
    num_routes : Optional[int]
        Número de rotas na solução (ou None se não encontrado)
    solution_cost : Optional[int]
        Custo da solução no .sol (ou None se não encontrado)
        ⚠️ NÃO é o optimal_value — apenas informativo
    """
    if not os.path.exists(filepath):
        return None, None
    
    num_routes = 0
    solution_cost = None
    try:
        with open(filepath, 'r') as f:
            for line in f:
                line = line.strip()
                if line.startswith("Route #"):
                    num_routes += 1
                elif line.startswith("Cost"):
                    solution_cost = int(line.split()[-1])
    except Exception:
        return None, None
    
    return num_routes if num_routes > 0 else None, solution_cost

def read_vrp_with_sol(filepath_vrp: str) -> ProblemInstance:
    """
    Lê instância CVRP combinando dados do .vrp e .sol.

    O .vrp contém:
      - Ótimo (COMMENT "Optimal value: ...") — valor prioritário
      - Max veículos (fallback via "-kN" no nome)

    O .sol contém:
      - Número de rotas da solução (para extrair max_vehicles)
      - Custo da solução — usado como fallback para optimal_value
        se o .vrp não contiver "Optimal value:" no COMMENT

    Prioridade de optimal_value:
      1. COMMENT "Optimal value: ..." no .vrp (instâncias A, B)
      2. Cost do .sol como fallback (instâncias X: BKS está no .sol)

    Parameters
    ----------
    filepath_vrp : str
        Caminho para arquivo .vrp

    Returns
    -------
    ProblemInstance
        Instância com optimal_value do .vrp ou do .sol (fallback)
    """
    problem = read_vrp_instance(filepath_vrp)
    filepath_sol = filepath_vrp.replace('.vrp', '.sol')
    
    num_routes, solution_cost = read_sol_instance(filepath_sol)
    
    if num_routes is not None:
        problem.max_vehicles = num_routes
    
    # Se optimal_value não foi encontrado no .vrp, usa o custo do .sol como fallback
    # (para instâncias como X onde o BKS está no arquivo .sol)
    if problem.optimal_value is None and solution_cost is not None:
        problem.optimal_value = solution_cost
    
    return problem

if __name__ == "__main__":
    test_path = "instances/A/A-n32-k5.vrp"
    if os.path.exists(test_path):
        problem = read_vrp_with_sol(test_path)
        print(f"--- Instância {problem.name} ---")
        print(f"Ótimo Conhecido: {problem.optimal_value}")