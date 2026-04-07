"""
Módulo de leitura (Parser) para instâncias do Capacitated Vehicle Routing Problem (CVRP).
Focado em extrair dados de arquivos no formato TSPLIB (Grupo A, B, P, etc.).
"""
import math
import os

def read_vrp_instance(path):
    """
    Lê um arquivo .vrp, no formato TSPLIB, e extrai os dados da instância CVRP.

    Esta função processa o cabeçalho e as seções de coordenadas e demandas. 
    Ela também pré-calcula a matriz de distâncias usando a métrica EUC_2D, 
    que exige o arredondamento para o inteiro mais próximo (nint).
    
    Nota sobre Indexação:
        Os nós no arquivo começam em 1, onde geralmente o nó 1 é o depósito. 
        No dicionário retornado, os nós são indexados a partir de 0.
        Portanto, o depósito será acessado através do índice 0.

    Args:
        path (str): Caminho para o arquivo da instância (ex: '../instances/A/A-n32-k5.vrp').

    Returns:
        dict: Dicionário contendo os dados estruturados:
            - 'name' (str): Nome da instância.
            - 'dimension' (int): Número total de nós (clientes + depósito).
            - 'capacity' (int): Capacidade máxima do veículo (Q).
            - 'coords' (list of tuples): Lista com as coordenadas (x, y) de cada nó.
            - 'demands' (list of int): Lista com a demanda de cada nó.
            - 'dist_matrix' (list of lists): Matriz N x N de distâncias calculadas.
    """
    with open(path, 'r') as f:
        lines = f.readlines()

    data = {
        'coords': [],
        'demands': [],
        'capacity': 0,
        'dimension': 0,
        'name': ""
    }

    mode = None
    for line in lines:
        line = line.strip()
        if not line or line == "EOF": 
            continue

        # Processamento do Cabeçalho
        if line.startswith("NAME"): 
            data['name'] = line.split(":")[-1].strip()
        elif line.startswith("DIMENSION"): 
            data['dimension'] = int(line.split(":")[-1])
        elif line.startswith("CAPACITY"): 
            data['capacity'] = int(line.split(":")[-1])
        
        # Controle de Seções
        elif line.startswith("NODE_COORD_SECTION"):
            mode = "COORDS"
            continue
        elif line.startswith("DEMAND_SECTION"):
            mode = "DEMANDS"
            continue
        elif line.startswith("DEPOT_SECTION"):
            mode = None # O depósito é lido sequencialmente, pode-se ignorar as flags extras
            continue

        # Leitura de Dados
        if mode == "COORDS":
            parts = line.split()
            # Formato esperado: ID X Y
            data['coords'].append((float(parts[1]), float(parts[2])))
        elif mode == "DEMANDS":
            parts = line.split()
            # Formato esperado: ID Demanda
            data['demands'].append(int(parts[1]))

    # Pré-cálculo da matriz de distâncias (Métrica EUC_2D)
    n = data['dimension']
    dist_matrix = [[0] * n for _ in range(n)]
    
    for i in range(n):
        for j in range(n):
            if i == j: 
                continue
            x1, y1 = data['coords'][i]
            x2, y2 = data['coords'][j]
            
            # Distância Euclidiana exata
            dist = math.sqrt((x1 - x2)**2 + (y1 - y2)**2)
            
            # Arredondamento oficial TSPLIB (nint: nearest integer)
            dist_matrix[i][j] = int(dist + 0.5) 

    data['dist_matrix'] = dist_matrix
    return data

if __name__ == "__main__":
    caminho_teste = "instances/A/A-n32-k5.vrp"
    
    if os.path.exists(caminho_teste):
        instancia = read_vrp_instance(caminho_teste)
        print(f"--- Instância {instancia['name']} carregada com sucesso ---")
        print(f"Dimensão: {instancia['dimension']} nós")
        print(f"Capacidade (Q): {instancia['capacity']}")
        print(f"Coordenada do Depósito: {instancia['coords'][0]}")
        print(f"Distância do Depósito ao Nó 2 (índice 1): {instancia['dist_matrix'][0][1]}")
    else:
        print(f"Arquivo não encontrado: {caminho_teste}")