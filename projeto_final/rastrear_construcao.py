"""Rastreamento detalhado da heurística construtiva para eventos não alocados."""

import os
import sys
sys.path.append(os.path.join(os.path.dirname(__file__), 'src'))

from loader import DataLoader
from decoder import TimetableDecoder
from collections import defaultdict

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
PRO_DIR = os.path.join(BASE_DIR, 'data', 'processed')

# Carregar dados
print("Carregando dados...")
loader = DataLoader(PRO_DIR)
salas = loader.carregar_salas()
eventos = loader.carregar_eventos()
horarios = loader.carregar_horarios()

# Criar decoder
decoder = TimetableDecoder(salas, horarios, eventos)

# Agrupar eventos por timeslot
slots = defaultdict(list)
for ev in eventos:
    if ev.sala_pinada is None:  # Excluir pinados
        key = (ev.dia, ev.horario)
        slots[key].append(ev)

# Ordenar eventos por vagas (LEF)
for key in slots:
    slots[key].sort(key=lambda e: -max(e.vagas, 1))

print("\n" + "="*80)
print("TIMESLOTS PROCESSADOS PELA HEURÍSTICA CONSTRUTIVA")
print("="*80)

nao_alocados_ids = {187, 272, 274}

for (dia, horario) in sorted(slots.keys()):
    id_temporal = f"{dia}_{horario}"
    eventos_slot = slots[(dia, horario)]
    
    nao_alocados_neste = [e for e in eventos_slot if e.id_evento in nao_alocados_ids]
    
    if nao_alocados_neste or len(eventos_slot) > 10:
        print(f"\n{'─'*80}")
        print(f"TIMESLOT: {dia:6} {horario:6} ({id_temporal:15}) → {len(eventos_slot)} eventos")
        print(f"{'─'*80}")
        
        # Mostrar status de salas para este timeslot
        salas_ocupadas = set()
        for e2 in eventos:
            if e2.id_evento != e2.id_evento and (e2.dia, e2.horario) == (dia, horario):
                # Verificar se e2 foi alocado (simulação de estado)
                pass
        
        for i, ev in enumerate(eventos_slot[:15]):
            marker = "❌ NÃO ALOCADO" if ev.id_evento in nao_alocados_ids else ""
            print(f"  {i+1:2}. ev={ev.id_evento:3} | {ev.disciplina[:40]:40} | "
                  f"prof={ev.professor[:15]:15} | vagas={ev.vagas:3} {marker}")
        
        if len(eventos_slot) > 15:
            print(f"  ... e mais {len(eventos_slot) - 15} eventos")

# Verificar: esses eventos estão no final do processamento?
print("\n" + "="*80)
print("ANÁLISE: ORDEM DE PROCESSAMENTO")
print("="*80)

for nao_aloc_id in nao_alocados_ids:
    ev = next((e for e in eventos if e.id_evento == nao_aloc_id), None)
    if ev:
        key = (ev.dia, ev.horario)
        slot_eventos = sorted(slots[key], key=lambda e: -max(e.vagas, 1))
        posicao = next((i for i, e in enumerate(slot_eventos) if e.id_evento == nao_aloc_id), -1)
        total = len(slot_eventos)
        
        print(f"\nEvento {nao_aloc_id} ({ev.disciplina}):")
        print(f"  • Timeslot: {ev.dia} {ev.horario}")
        print(f"  • Posição no LEF: {posicao + 1} / {total}")
        print(f"  • Vagas: {ev.vagas}")
        if posicao >= total - 3:
            print(f"  ⚠ ENTRE OS ÚLTIMOS 3 — possível conflito tardio!")
