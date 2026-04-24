"""Ponto de entrada do motor de meta-heuristica para timetabling.

Este script inicializa a instancia processada, carrega os objetos de dominio e
monta as estruturas de decodificacao que servirao de base para uma estrategia de
busca, como Simulated Annealing. Nesta etapa, o foco e validar que a matriz de
alocacao e os vetores auxiliares foram construidos corretamente.

Functions
---------
main
    Carrega a instancia processada e inicializa o decoder da solucao.
"""

import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from loader import DataLoader
from decoder import TimetableDecoder

def main():
    """Inicializa a instancia e prepara a estrutura de solucao.

    Returns
    -------
    None
        A funcao apenas instancia objetos, imprime diagnosticos e prepara o
        ambiente para futuras heuristicas de busca.
    """
    BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    PRO_DIR = os.path.join(BASE_DIR, 'data', 'processed')

    print("="*60)
    print("INICIALIZANDO MOTOR DE OTIMIZAÇÃO (META-HEURÍSTICA)")
    print("="*60)

    # 1. Carregar Dados (Usando o Loader)
    print("[1] Carregando instâncias da pasta processed...")
    loader = DataLoader(PRO_DIR)
    salas = loader.carregar_salas()
    eventos = loader.carregar_eventos()
    horarios = loader.carregar_horarios()

    print(f"    ✔ {len(salas)} Salas instanciadas.")
    print(f"    ✔ {len(eventos)} Eventos instanciados.")
    print(f"    ✔ {len(horarios)} Timeslots mapeados.")

    # 2. Inicializar o Decoder (A Estrutura de Solução)
    print("\n[2] Construindo estruturas de dados (Decoder)...")
    # Materializa a matriz de alocacao e o vetor auxiliar por professor.
    solucao = TimetableDecoder(salas, horarios, eventos)
    
    dim_s = len(solucao.lista_ids_salas)
    dim_t = len(solucao.lista_ids_tempos)
    dim_p = len(solucao.professores)

    print(f"    ✔ Matriz Principal criada: {dim_s} Salas x {dim_t} Horários")
    print(f"    ✔ Vetor Auxiliar criado: {dim_p} Professores x {dim_t} Horários")

    # 3. Pronto para a busca local
    print("\n[✔] Estruturas prontas. Aguardando implementação do algoritmo de busca.")
    print("="*60)

if __name__ == "__main__":
    main()