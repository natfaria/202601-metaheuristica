"""
Movimentos de vizinhança para Simulated Annealing no UCTP (alocação de salas).

Inclui:
- Room Shift: move um evento para outra sala no mesmo timeslot.
- Room Swap: troca as salas de dois eventos no mesmo timeslot.
- Suporte a eventos experimentais/laboratoriais que exigem dupla alocação (lab fixo + sala teórica).
"""

import random
from objective import calcular_custo
from constraints import eh_sala_compativel


def room_shift(decoder, eventos, salas, evento_id, rng=None):
    """
    Move o evento de id `evento_id` para uma nova sala viável no mesmo timeslot.
    Retorna True se o movimento foi realizado, False caso contrário.
    """
    
    # Checagem defensiva: garantir que salas é dict
    if not isinstance(salas, dict):
        raise TypeError(f"O objeto 'salas' deve ser um dicionário, mas veio {type(salas)}. Verifique a origem dos dados.")
    
    rng = rng or random
    try:
        ev = next(e for e in eventos if e.id_evento == evento_id)
    except StopIteration:
        return False
    
    # Não mover eventos que já têm sala pinada fixa (HC6)
    if getattr(ev, 'sala_pinada', None) not in (None, '', 'nan', '---'):
        return False

    # Verificar se evento está alocado
    aloc = decoder.alocacao_atual.get(ev.id_evento)
    if aloc is None:
        return False
    
    id_sala, id_temporal = aloc
    candidatas = [s for s in salas.values() if s.id_sala != id_sala]
    rng.shuffle(candidatas)
    for sala in candidatas:
        # Checa restrições hard via eh_sala_compativel (Single Source of Truth)
        if eh_sala_compativel(ev, sala):
            decoder.desalocar_evento(ev.id_evento, ev.professor, ev.id_agrupador)
            decoder.alocar_evento(ev.id_evento, sala.id_sala, id_temporal, ev.professor, ev.id_agrupador)
            return True
    return False


def room_swap(decoder, eventos, salas, evento_id1, evento_id2):
        
    """
    Troca as salas de dois eventos no mesmo timeslot.
    
    NÃO permite trocar eventos com sala_obrigatoria (HC3 — sala fixa por restrição).
    
    Valida após a troca com eh_sala_compativel() que respeita grupo_especifico.
    
    Retorna True se o movimento foi realizado, False caso contrário.
    """
    
    # Checagem defensiva: garantir que salas é dict
    if not isinstance(salas, dict):
        raise TypeError(f"O objeto 'salas' deve ser um dicionário, mas veio {type(salas)}. Verifique a origem dos dados.")
    
    try:
        ev1 = next(e for e in eventos if e.id_evento == evento_id1)
        ev2 = next(e for e in eventos if e.id_evento == evento_id2)
    except StopIteration:
        return False
    
    # Verificar se ambos estão alocados
    aloc1 = decoder.alocacao_atual.get(ev1.id_evento)
    aloc2 = decoder.alocacao_atual.get(ev2.id_evento)
    if aloc1 is None or aloc2 is None:
        return False
    
    sala1, id_temporal1 = aloc1
    sala2, id_temporal2 = aloc2
    
    # Só faz sentido se ambos no mesmo timeslot e salas diferentes
    if id_temporal1 != id_temporal2 or sala1 == sala2:
        return False
    
    # Não trocar eventos com sala obrigatória (HC3 — sala fixa por restrição)
    if getattr(ev1, 'sala_obrigatoria', None) not in (None, '', 'nan', '---'):
        return False
    if getattr(ev2, 'sala_obrigatoria', None) not in (None, '', 'nan', '---'):
        return False
    
    # Validar que a troca respeita eh_sala_compativel para ambos eventos
    sala1_obj = salas.get(sala1)
    sala2_obj = salas.get(sala2)
    if sala1_obj is None or sala2_obj is None:
        return False
    
    if not eh_sala_compativel(ev1, sala2_obj) or not eh_sala_compativel(ev2, sala1_obj):
        return False
    
    # Se ambos viáveis, trocar as salas
    decoder.desalocar_evento(ev1.id_evento, ev1.professor, ev1.id_agrupador)
    decoder.desalocar_evento(ev2.id_evento, ev2.professor, ev2.id_agrupador)
    decoder.alocar_evento(ev1.id_evento, sala2, id_temporal1, ev1.professor, ev1.id_agrupador)
    decoder.alocar_evento(ev2.id_evento, sala1, id_temporal2, ev2.professor, ev2.id_agrupador)
    return True


# Nota: _sala_compativel removida em favor de eh_sala_compativel centralizada em constraints.py
# (Single Source of Truth)

def force_insert(decoder, eventos, salas, evento_id, rng=None):
    """
    Tenta pegar um evento não alocado e forçar a entrada dele numa sala compatível.
    
    NÃO permite forçar eventos com sala_obrigatoria (HC3 — sala fixa por restrição).
    
    Se a sala estiver ocupada, 'chuta' o ocupante atual para a lista de não alocados,
    permitindo que o SA reavalie a grade e tente alocá-lo numa sala menor depois.
    
    Valida com eh_sala_compativel() que respeita grupo_especifico.
    """
    import random
    rng = rng or random
    try:
        ev = next(e for e in eventos if e.id_evento == evento_id)
    except StopIteration:
        return False
    
    # Não inserir eventos que têm sala obrigatória (HC3 — sala fixa por restrição)
    if getattr(ev, 'sala_obrigatoria', None) not in (None, '', 'nan', '---'):
        return False

    # 1. Verifica se realmente está não alocado
    aloc = decoder.alocacao_atual.get(ev.id_evento)
    if aloc is not None:
        return False 

    id_temporal = f"{ev.dia}_{ev.horario}"
    candidatas = list(salas.values())
    rng.shuffle(candidatas)
    
    for sala in candidatas:
        # 2. A sala suporta fisicamente este evento? (HC3, HC4, HC5, HC6, HC7)
        # eh_sala_compativel valida grupo_especifico automaticamente
        if eh_sala_compativel(ev, sala):
            ocupante_id = decoder.matriz_alocacao[sala.id_sala][id_temporal]
            
            if ocupante_id is None:
                # Sorte! Estava vazia. Só colocar.
                decoder.alocar_evento(ev.id_evento, sala.id_sala, id_temporal, ev.professor, str(ev.id_agrupador))
                return True
            else:
                # Ocupada! Não deslocar ocupantes com sala obrigatória.
                try:
                    ocupante = next(e for e in eventos if e.id_evento == ocupante_id)
                    if getattr(ocupante, 'sala_obrigatoria', None) not in (None, '', 'nan', '---'):
                        continue
                    # Desaloca quem estava lá
                    decoder.desalocar_evento(ocupante_id, ocupante.professor, str(ocupante.id_agrupador))
                    # Aloca o evento que estava de fora
                    decoder.alocar_evento(ev.id_evento, sala.id_sala, id_temporal, ev.professor, str(ev.id_agrupador))
                    return True
                except StopIteration:
                    continue
    return False
