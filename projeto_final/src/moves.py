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
    
    Tenta encontrar uma sala melhor (sem violações hard) ou pelo menos diferente.
    """
    
    if not isinstance(salas, dict):
        raise TypeError(f"O objeto 'salas' deve ser um dicionário, mas veio {type(salas)}.")
    
    rng = rng or random
    try:
        ev = next(e for e in eventos if e.id_evento == evento_id)
    except StopIteration:
        return False

    aloc = decoder.alocacao_atual.get(ev.id_evento)
    if aloc is None:
        return False
    
    id_sala, id_temporal = aloc
    
    # MODIFICAÇÃO CRÍTICA: Exigir sala VAZIA (is None) também para candidatas boas
    candidatas_boas = [
        s for s in salas.values() 
        if s.id_sala != id_sala 
        and eh_sala_compativel(ev, s)
        and decoder.matriz_alocacao[s.id_sala].get(id_temporal) is None  # <-- ISSO EVITA A DESTRUIÇÃO
    ]
    
    if candidatas_boas:
        rng.shuffle(candidatas_boas)
        sala = candidatas_boas[0]
        decoder.desalocar_evento(ev.id_evento, ev.professor, str(ev.id_agrupador))
        decoder.alocar_evento(ev.id_evento, sala.id_sala, id_temporal, ev.professor, str(ev.id_agrupador))
        return True
    
    # MODIFICAÇÃO CRÍTICA: Exigir sala VAZIA (is None) nas candidatas ruins
    candidatas_ruins = [
        s for s in salas.values() 
        if s.id_sala != id_sala 
        and s.capacidade > 0
        and decoder.matriz_alocacao[s.id_sala].get(id_temporal) is None
    ]
    
    if candidatas_ruins:
        rng.shuffle(candidatas_ruins)
        sala = candidatas_ruins[0]
        decoder.desalocar_evento(ev.id_evento, ev.professor, str(ev.id_agrupador))
        decoder.alocar_evento(ev.id_evento, sala.id_sala, id_temporal, ev.professor, str(ev.id_agrupador))
        return True
    
    return False


def room_swap(decoder, eventos, salas, evento_id1, evento_id2):
        
    """
    Troca as salas de dois eventos no mesmo timeslot.
    
    NÃO permite trocar eventos com sala_obrigatoria (HC3 — sala fixa por restrição).
    NÃO permite trocar eventos que já estão alocados na sua sala_obrigatoria.
    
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
    
    # Não trocar eventos que já estão na sua sala_obrigatoria
    if str(sala1) == str(ev1.sala_obrigatoria) or str(sala2) == str(ev2.sala_obrigatoria):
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


def desalocar_grad_from_talim(decoder, eventos, salas, rng=None):
    """Desaloca eventos de GRADUAÇÃO do TALIM se houver algum (HC6 enforcement).
    
    Esta vizinhança força o cumprimento de HC6 (TALIM pós-grad only).
    Se há evento de grad em TALIM, desaloca e tenta alocar em PQ.
    
    Retorna True se movimento realizado, False caso não haja violação ou falhe.
    """
    rng = rng or random
    
    # Encontra eventos de grad em TALIM
    talim_sala = next((s for s in salas.values() if s.unidade == 'TALIM'), None)
    if talim_sala is None:
        return False
    
    grad_em_talim = []
    for id_evento, alocacao in decoder.alocacao_atual.items():
        if alocacao is None:
            continue
        id_sala, id_temporal = alocacao
        if id_sala == talim_sala.id_sala:
            # Evento em TALIM - verificar nível
            try:
                ev = next(e for e in eventos if e.id_evento == id_evento)
                if getattr(ev, 'nivel_curso', '') == 'grad':
                    grad_em_talim.append((id_evento, ev, id_temporal))
            except StopIteration:
                pass
    
    if not grad_em_talim:
        return False  # Sem violação HC6
    
    # Pega um grad aleatório do TALIM
    id_evento, ev, id_temporal = rng.choice(grad_em_talim)
    
    # Tenta alocar em sala de PQ compatível
    salas_pq = [s for s in salas.values() 
                if s.unidade != 'TALIM' and 
                s.capacidade > 0 and 
                s.capacidade >= ev.vagas and
                eh_sala_compativel(ev, s)]
    
    if not salas_pq:
        # Nenhuma sala compatível em PQ - deixar não alocado
        decoder.desalocar_evento(ev.id_evento, ev.professor, str(ev.id_agrupador))
        return True
    
    # Aloca em sala de PQ (pode desalocar ocupante se necessário)
    rng.shuffle(salas_pq)
    for sala_pq in salas_pq:
        ocupante_id = decoder.matriz_alocacao[sala_pq.id_sala][id_temporal]
        
        if ocupante_id is None:
            # Sala vazia
            decoder.desalocar_evento(ev.id_evento, ev.professor, str(ev.id_agrupador))
            decoder.alocar_evento(ev.id_evento, sala_pq.id_sala, id_temporal, ev.professor, str(ev.id_agrupador))
            return True
        else:
            # Sala ocupada - tentar desalocar ocupante
            try:
                ocupante = next(e for e in eventos if e.id_evento == ocupante_id)
                if getattr(ocupante, 'sala_obrigatoria', None) not in (None, '', 'nan', '---'):
                    # Ocupante tem sala obrigatória - não desalocar
                    continue
                # Desaloca ocupante e aloca grad
                decoder.desalocar_evento(ocupante_id, ocupante.professor, str(ocupante.id_agrupador))
                decoder.desalocar_evento(ev.id_evento, ev.professor, str(ev.id_agrupador))
                decoder.alocar_evento(ev.id_evento, sala_pq.id_sala, id_temporal, ev.professor, str(ev.id_agrupador))
                return True
            except StopIteration:
                continue
    
    return False


def mixed_group_swap(decoder, eventos, salas, rng=None):
    """
    Operador de swap entre grupos especializados diferentes (MESMO TIMESLOT).
    
    Busca dois eventos de grupos_especifico DIFERENTES que:
    - Estejam alocados no MESMO timeslot
    - NÃO tenham sala_obrigatoria (ou não estejam lá)
    - Possam ser trocados de salas mantendo compatibilidade (eh_sala_compativel)
    
    Causa perturbações maiores ao cruzar domínios especializados.
    
    Retorna True se movimento realizado, False caso contrário.
    """
    rng = rng or random
    
    # Filtrar eventos alocados que podem ser movidos
    alocados_moveveis = []
    for ev in eventos:
        aloc = decoder.alocacao_atual.get(ev.id_evento)
        if aloc is None:
            continue
        
        # Não mover eventos com sala obrigatória
        if getattr(ev, 'sala_obrigatoria', None) not in (None, '', 'nan', '---'):
            continue
        
        # Não mover eventos já na sua sala obrigatória
        id_sala_atual, _ = aloc
        if str(id_sala_atual) == str(ev.sala_obrigatoria):
            continue
        
        # Ter um grupo especializado definido
        grupo = getattr(ev, 'grupo_especifico', '').strip()
        if not grupo or grupo in ('', 'nan', '---'):
            continue
        
        alocados_moveveis.append(ev)
    
    if len(alocados_moveveis) < 2:
        return False
    
    # Encontrar dois eventos de grupos DIFERENTES no MESMO TIMESLOT
    max_tentativas = min(20, len(alocados_moveveis))
    for _ in range(max_tentativas):
        ev1 = rng.choice(alocados_moveveis)
        ev2 = rng.choice(alocados_moveveis)
        
        # Diferentes eventos
        if ev1.id_evento == ev2.id_evento:
            continue
        
        # Diferentes grupos
        grupo1 = getattr(ev1, 'grupo_especifico', '').strip()
        grupo2 = getattr(ev2, 'grupo_especifico', '').strip()
        if grupo1 == grupo2:
            continue
        
        # Ambos alocados
        aloc1 = decoder.alocacao_atual.get(ev1.id_evento)
        aloc2 = decoder.alocacao_atual.get(ev2.id_evento)
        if aloc1 is None or aloc2 is None:
            continue
        
        sala1, id_temporal1 = aloc1
        sala2, id_temporal2 = aloc2
        
        # MESMO TIMESLOT (crítico!)
        if id_temporal1 != id_temporal2:
            continue
        
        # Salas diferentes
        if sala1 == sala2:
            continue
        
        # Validar objetos de sala
        sala1_obj = salas.get(sala1)
        sala2_obj = salas.get(sala2)
        if sala1_obj is None or sala2_obj is None:
            continue
        
        # Validar compatibilidade CRUZADA (ev1→sala2, ev2→sala1)
        if not eh_sala_compativel(ev1, sala2_obj) or not eh_sala_compativel(ev2, sala1_obj):
            continue
        
        # TROCA REALIZADA (ambos no mesmo timeslot)
        decoder.desalocar_evento(ev1.id_evento, ev1.professor, str(ev1.id_agrupador))
        decoder.desalocar_evento(ev2.id_evento, ev2.professor, str(ev2.id_agrupador))
        decoder.alocar_evento(ev1.id_evento, sala2, id_temporal1, ev1.professor, str(ev1.id_agrupador))
        decoder.alocar_evento(ev2.id_evento, sala1, id_temporal1, ev2.professor, str(ev2.id_agrupador))
        return True
    
    return False
"""
Operador ALNS (Adaptive Large Neighborhood Search) para detecção e reparo de violações.

Inspirado em ALNS, este operador:
1. Detecta violações de hard constraints (HC0, HC1, HC3)
2. Tenta reparar pelo menos uma violação
3. Se não houver violação, executa movimento aleatório

A ideia é focar os movimentos do SA em resolver problemas reais da solução.
"""

import random
from constraints import eh_sala_compativel


def alns_repair_hc(decoder, eventos, salas, rng=None):
    """ALNS: detecta violações HC e tenta reparar."""
    rng = rng or random
    
    # HC0: eventos não alocados
    nao_alocados = [e for e in eventos if decoder.alocacao_atual.get(e.id_evento) is None]
    
    if nao_alocados:
        ev = rng.choice(nao_alocados)
        id_temporal = f"{ev.dia}_{ev.horario}"
        
        # Tentar sala compatível
        salas_possiveis = [s for s in salas.values()
                          if decoder.matriz_alocacao[s.id_sala].get(id_temporal) is None
                          and eh_sala_compativel(ev, s)]
        
        if salas_possiveis:
            sala = rng.choice(salas_possiveis)
            decoder.alocar_evento(ev.id_evento, sala.id_sala, id_temporal, ev.professor, str(ev.id_agrupador))
            return True
        
        # Senão, qualquer sala com capacidade
        for sala in salas.values():
            if decoder.matriz_alocacao[sala.id_sala].get(id_temporal) is None and sala.capacidade > 0:
                decoder.alocar_evento(ev.id_evento, sala.id_sala, id_temporal, ev.professor, str(ev.id_agrupador))
                return True
    
    return False

def resource_swap(decoder, eventos, salas, rng=None):
    """
    Caçador de HC3: Tenta trocar eventos que estão em salas do tipo errado
    por eventos no MESMO timeslot que estão em salas especializadas sem precisar delas.
    """
    from constraints import RECURSO_LABS_MAP
    rng = rng or random

    # 1. Encontrar quem está em sala errada (precisa de recurso e não tem)
    violadores = []
    for ev in eventos:
        aloc = decoder.alocacao_atual.get(ev.id_evento)
        if not aloc: continue
        
        id_sala_atual, id_temporal = aloc
        
        # Pula se já está na sala obrigatória
        sala_obr = getattr(ev, 'sala_obrigatoria', None)
        if sala_obr not in (None, '', 'nan', '---') and str(id_sala_atual) == str(sala_obr):
            continue
            
        recurso = getattr(ev, 'recurso_exigido', 'nenhum')
        if recurso in ('nenhum', 'teorica', '', None):
            continue # Não exige sala especial
            
        salas_permitidas = RECURSO_LABS_MAP.get(recurso)
        if salas_permitidas is not None and str(id_sala_atual) not in salas_permitidas:
            violadores.append((ev, id_sala_atual, id_temporal))
            
    if not violadores:
        return False
        
    rng.shuffle(violadores)
    
    for ev1, sala1_id, id_temporal in violadores:
        recurso1 = getattr(ev1, 'recurso_exigido', '')
        salas_permitidas1 = RECURSO_LABS_MAP.get(recurso1, [])
        if not salas_permitidas1:
            continue

        candidatos = []
        # Olhar todas as salas corretas possíveis para o ev1 naquele mesmo horário
        for id_sala_alvo in salas_permitidas1:
            ev2_id = decoder.matriz_alocacao.get(id_sala_alvo, {}).get(id_temporal)
            
            # Se a sala dos sonhos estiver vazia, apenas move para lá!
            if ev2_id is None:
                decoder.desalocar_evento(ev1.id_evento, ev1.professor, str(ev1.id_agrupador))
                decoder.alocar_evento(ev1.id_evento, id_sala_alvo, id_temporal, ev1.professor, str(ev1.id_agrupador))
                return True
            
            # Se estiver ocupada, verifica se o ocupante (ev2) aceita ir para a sala teórica (sala1)
            try:
                ev2 = next(e for e in eventos if e.id_evento == ev2_id)
            except StopIteration:
                continue
                
            sala_obr2 = getattr(ev2, 'sala_obrigatoria', None)
            if sala_obr2 not in (None, '', 'nan', '---'):
                continue # ev2 tem sala fixa, não pode sair
                
            recurso2 = getattr(ev2, 'recurso_exigido', 'nenhum')
            salas_permitidas2 = RECURSO_LABS_MAP.get(recurso2)
            
            # O ev2 aceita a sala1? (Se ele pedir 'nenhum', salas_permitidas2 será None = aceita qualquer uma)
            if salas_permitidas2 is None or str(sala1_id) in salas_permitidas2:
                candidatos.append((ev2, id_sala_alvo))
        
        # Faz a troca com algum dos candidatos viáveis
        if candidatos:
            ev2, id_sala_alvo = rng.choice(candidatos)
            decoder.desalocar_evento(ev1.id_evento, ev1.professor, str(ev1.id_agrupador))
            decoder.desalocar_evento(ev2.id_evento, ev2.professor, str(ev2.id_agrupador))
            
            decoder.alocar_evento(ev1.id_evento, id_sala_alvo, id_temporal, ev1.professor, str(ev1.id_agrupador))
            decoder.alocar_evento(ev2.id_evento, sala1_id, id_temporal, ev2.professor, str(ev2.id_agrupador))
            return True
            
    return False


def intra_group_swap(decoder, eventos, salas, rng=None):
    """
    Operador de sintonia fina: Troca duas disciplinas no MESMO horário que
    exigem o MESMO recurso (ex: computadores) para otimizar as capacidades.
    """
    import random
    rng = rng or random

    # 1. Filtrar eventos alocados que precisam de recurso especial (exclui teóricas)
    candidatos = []
    for ev in eventos:
        aloc = decoder.alocacao_atual.get(ev.id_evento)
        if not aloc: continue
        
        # Pula se tem sala fixa obrigatória
        sala_obr = getattr(ev, 'sala_obrigatoria', None)
        if sala_obr not in (None, '', 'nan', '---'): continue
            
        recurso = getattr(ev, 'recurso_exigido', 'nenhum')
        if recurso in ('nenhum', 'teorica', '', None): continue
        
        id_sala, id_temporal = aloc
        candidatos.append((ev, id_sala, id_temporal, recurso))
        
    if len(candidatos) < 2:
        return False
        
    rng.shuffle(candidatos)
    
    # 2. Tentar achar um par ideal
    for ev1, sala1, t1, rec1 in candidatos:
        # Busca outro evento no mesmo horário e com o mesmo recurso
        possiveis_pares = [
            (ev2, sala2) for ev2, sala2, t2, rec2 in candidatos
            if ev2.id_evento != ev1.id_evento 
            and t2 == t1       # MESMO HORÁRIO
            and rec2 == rec1   # MESMO RECURSO (ex: ambos querem 'computadores')
            and sala1 != sala2 # SALAS DIFERENTES
        ]
        
        if possiveis_pares:
            ev2, sala2 = rng.choice(possiveis_pares)
            
            # Faz a troca direta (como pedem o mesmo recurso, a troca é naturalmente válida)
            decoder.desalocar_evento(ev1.id_evento, ev1.professor, str(ev1.id_agrupador))
            decoder.desalocar_evento(ev2.id_evento, ev2.professor, str(ev2.id_agrupador))
            
            decoder.alocar_evento(ev1.id_evento, sala2, t1, ev1.professor, str(ev1.id_agrupador))
            decoder.alocar_evento(ev2.id_evento, sala1, t1, ev2.professor, str(ev2.id_agrupador))
            return True
            
    return False