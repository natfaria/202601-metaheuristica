"""Diagnóstico detalhado dos eventos não alocados."""

import os
import sys
sys.path.append(os.path.join(os.path.dirname(__file__), 'src'))

from loader import DataLoader
from decoder import TimetableDecoder
from construction import construir_solucao_inicial, _sala_compativel

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
PRO_DIR = os.path.join(BASE_DIR, 'data', 'processed')

# Carregar dados
print("Carregando dados...")
loader = DataLoader(PRO_DIR)
salas = loader.carregar_salas()
eventos = loader.carregar_eventos()
horarios = loader.carregar_horarios()

# Eventos não alocados conhecidos
nao_alocados_ids = [187, 272, 274]

print("\n" + "="*80)
print("DIAGNÓSTICO DE EVENTOS NÃO ALOCADOS")
print("="*80)

for ev_id in nao_alocados_ids:
    ev = next((e for e in eventos if e.id_evento == ev_id), None)
    if not ev:
        print(f"\n❌ Evento {ev_id} não encontrado!")
        continue
    
    print(f"\n{'─'*80}")
    print(f"EVENT ID: {ev_id} | {ev.disciplina}")
    print(f"{'─'*80}")
    print(f"  Professor: {ev.professor}")
    print(f"  Turma: {ev.turma}")
    print(f"  Vagas: {ev.vagas}")
    print(f"  Dia: {ev.dia}")
    print(f"  Horário: {ev.horario}")
    print(f"  Nível: {ev.nivel_curso}")
    print(f"  Recurso exigido: {ev.recurso_exigido}")
    print(f"  Sala pinada: {ev.sala_pinada}")
    
    id_temporal = f"{ev.dia}_{ev.horario}"
    
    # 1. Verificar se há salas compatíveis (HC3-HC7)
    print(f"\n  [1] SALAS COMPATÍVEIS (HC3-HC5,HC7):")
    compatibles = [s for s in salas.values() if _sala_compativel(ev, s)]
    print(f"      → Total de {len(compatibles)} salas compatíveis")
    if len(compatibles) <= 10:
        for s in compatibles[:10]:
            print(f"         • {s.id_sala:6} | {s.nome[:30]:30} | cap={s.capacidade:3} | {s.tipo[:20]:20}")
    else:
        for s in compatibles[:5]:
            print(f"         • {s.id_sala:6} | {s.nome[:30]:30} | cap={s.capacidade:3} | {s.tipo[:20]:20}")
        print(f"         ... e mais {len(compatibles) - 5}")
    
    # 2. Verificar quais estão livres neste timeslot (HC1)
    print(f"\n  [2] DISPONIBILIDADE NO TIMESLOT '{id_temporal}' (HC1):")
    livres = []
    ocupadas = []
    for s in compatibles:
        ocupado = False
        # Verificar se algum evento já está nesta sala neste timeslot
        for e2 in eventos:
            if e2.id_evento == ev_id:
                continue
            if (e2.dia == ev.dia and e2.horario == ev.horario and 
                hasattr(e2, '_alocacao_test') and getattr(e2, '_alocacao_test') == s.id_sala):
                ocupado = True
                break
        if ocupado:
            ocupadas.append(s)
        else:
            livres.append(s)
    
    print(f"      Livres: {len(livres)} | Ocupadas: {len(ocupadas)}")
    if livres:
        for s in livres[:5]:
            print(f"         ✓ {s.id_sala:6} LIVRE")
    if ocupadas:
        print(f"      Ocupadas:")
        for s in ocupadas[:5]:
            print(f"         ✗ {s.id_sala:6} OCUPADA")
    
    # 3. Verificar conflito de professor (HC2)
    print(f"\n  [3] CONFLITO DE PROFESSOR (HC2):")
    print(f"      Professor: {ev.professor}")
    print(f"      ID Agrupador: {ev.id_agrupador}")
    
    # Simular: procurar outros eventos do mesmo professor no mesmo timeslot
    outros_prof = [e for e in eventos if e.professor == ev.professor 
                   and e.dia == ev.dia and e.horario == ev.horario 
                   and e.id_evento != ev_id]
    
    if outros_prof:
        print(f"      ⚠ Há {len(outros_prof)} outro(s) evento(s) do mesmo professor neste timeslot:")
        for e2 in outros_prof[:5]:
            print(f"         • ev={e2.id_evento} | {e2.disciplina[:30]:30} | agrupador={e2.id_agrupador}")
    else:
        print(f"      ✓ Nenhum conflito de professor neste timeslot")
    
    # 4. Resumo
    print(f"\n  [RESUMO]")
    print(f"    • Salas compatíveis: {len(compatibles)}")
    print(f"    • Salas livres no slot: {len(livres)}")
    print(f"    • Conflito professor: {len(outros_prof) > 0}")
    
    if len(compatibles) > 0 and len(livres) == 0:
        print(f"    ⚠ CAUSA: Todas as {len(compatibles)} salas compatíveis estão ocupadas!")
    elif len(compatibles) == 0:
        print(f"    ⚠ CAUSA: Nenhuma sala é compatível com os requisitos!")
    elif len(outros_prof) > 0:
        print(f"    ⚠ CAUSA: Professor está ocupado neste timeslot!")

print("\n" + "="*80)
