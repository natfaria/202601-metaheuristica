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
from objective import preparar_slots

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

    # 1. Carregar Dados
    print("[1] Carregando instâncias da pasta processed...")
    loader = DataLoader(PRO_DIR)
    salas = loader.carregar_salas()
    eventos = loader.carregar_eventos()
    horarios = loader.carregar_horarios()
    dist = loader.carregar_distancias()
    criterio = loader.carregar_criterio_elevador()

    print(f"    ✔ {len(salas)} Salas instanciadas.")
    print(f"    ✔ {len(eventos)} Eventos instanciados.")
    print(f"    ✔ {len(horarios)} Timeslots mapeados.")
    print(f"    ✔ {len(dist)} pares de distância carregados.")
    print(f"    ✔ {len(criterio)} salas com critério de elevador.")

    # 2. Inicializar o Decoder (A Estrutura de Solução)
    print("\n[2] Construindo estruturas de dados (Decoder)...")
    solucao = TimetableDecoder(salas, horarios, eventos)
    
    # --- PROVA DE VIDA DAS ESTRUTURAS ---
    print("\n[3] INSPEÇÃO TÉCNICA DAS MATRIZES:")
    
    # Exemplo 1: Dimensões Reais
    dim_s = len(solucao.lista_ids_salas)
    dim_t = len(solucao.lista_ids_tempos)
    dim_p = len(solucao.professores)
    print(f"    ▶ Espaço de Busca: {dim_s * dim_t} posições sala-tempo.")
    print(f"    ▶ Conflitos Docentes: Monitorando {dim_p} professores em {dim_t} horários.")

    # Exemplo 2: Amostra da Matriz de Alocação (Primeiras 3 salas e 3 horários)
    amostra_salas = solucao.lista_ids_salas[:3]
    amostra_tempos = solucao.lista_ids_tempos[:3]
    print(f"\n    AMOSTRA DA MATRIZ S x T (Conteúdo inicial):")
    for s in amostra_salas:
        linha = [str(solucao.matriz_alocacao[s][t]) for t in amostra_tempos]
        print(f"      Sala {s:4} | Horários: {linha}")

    # Exemplo 3: Amostra do Vetor de Professores (Primeiros 2 professores)
    amostra_prof = solucao.professores[:2]
    print(f"\n    AMOSTRA DO VETOR P x T (Ocupação docente):")
    for p in amostra_prof:
        nome_curto = (p[:20] + '..') if len(p) > 20 else p
        print(f"      Prof. {nome_curto:22} | Slots: {len(solucao.matriz_professores[p])} inicializados.")

    # 4. Verificação da Matriz de Distâncias
    print("\n[4] VERIFICAÇÃO DA MATRIZ DE DISTÂNCIAS:")
    ids_salas = set(salas.keys())
    ids_dist  = {a for a, _ in dist.keys()}

    ausentes = ids_salas - ids_dist
    extras   = ids_dist - ids_salas  # na dist mas não no inventário (ex: Talim)

    n_salas_dist = len(ids_dist)
    print(f"    ▶ Salas no inventário:       {len(ids_salas)}")
    print(f"    ▶ Salas cobertas pela dist:  {n_salas_dist}")

    if ausentes:
        print(f"    ⚠ Salas SEM distância ({len(ausentes)}): {sorted(ausentes)}")
    else:
        print(f"    ✔ Todas as salas do inventário têm distância mapeada.")

    if extras:
        print(f"    ℹ Salas na dist mas fora do inventário: {sorted(extras)}")

    # Amostra de valores representativos
    print(f"\n    AMOSTRA DE DISTÂNCIAS (sala_a → sala_b):")
    amostras = [
        ('210', '210'), ('201', '210'), ('201', '301'),
        ('310', '407'), ('201', '103'), ('103', '407'),
    ]
    for a, b in amostras:
        val = dist.get((a, b), 'N/A')
        print(f"      dist({a:6} → {b:8}) = {val}")

    # Amostra do critério de elevador
    print(f"\n    AMOSTRA DO CRITÉRIO DE ELEVADOR (dist até elevador do andar):")
    for sid in ['201', '310', '407', '103']:
        info = criterio.get(sid, {})
        ancora = info.get('sala_ancora') or '—'
        print(f"      Sala {sid:6} | pav={str(info.get('pavimento','?')):>2}  "
              f"ancora={str(ancora):>4}  "
              f"dist_elev={str(info.get('dist_elev','?')):>3}  "
              f"talim={info.get('is_talim','?')}")

    # 5. Pré-computa estruturas temporais
    slots_por_dia, periodo_por_slot = preparar_slots(horarios)
    print(f"\n[5] Estruturas temporais pré-computadas: {len(slots_por_dia)} dias, "
          f"{len(periodo_por_slot)} slots.")

    print("\n[✔] Estruturas validadas com sucesso. Pronto para a meta-heurística.")
    print("="*60)

if __name__ == "__main__":
    main()