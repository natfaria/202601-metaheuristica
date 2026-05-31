"""
Movimentos de vizinhança para Simulated Annealing no UCTP (alocação de salas).

Inclui:
- Room Shift: move um evento para outra sala no mesmo timeslot.
- Room Swap: troca as salas de dois eventos no mesmo timeslot.
- Suporte a eventos experimentais/laboratoriais que exigem dupla alocação (lab fixo + sala teórica).
"""

import random
import copy
import math
from objective import calcular_custo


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
    
    # Verificar se evento está alocado
    aloc = decoder.alocacao_atual.get(ev.id_evento)
    if aloc is None:
        return False
    
    id_sala, id_temporal = aloc
    candidatas = [s for s in salas.values() if s.id_sala != id_sala]
    rng.shuffle(candidatas)
    for sala in candidatas:
        # Checa restrições hard (HC3-HC7)
        if _sala_compativel(ev, sala):
            decoder.desalocar_evento(ev.id_evento, ev.professor, ev.id_agrupador)
            decoder.alocar_evento(ev.id_evento, sala.id_sala, id_temporal, ev.professor, ev.id_agrupador)
            return True
    return False


def room_swap(decoder, eventos, salas, evento_id1, evento_id2):
        
    """
    Troca as salas de dois eventos no mesmo timeslot.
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
    
    # Checa restrições para ambos após swap
    if _sala_compativel(ev1, salas[sala2]) and _sala_compativel(ev2, salas[sala1]):
        decoder.desalocar_evento(ev1.id_evento, ev1.professor, ev1.id_agrupador)
        decoder.desalocar_evento(ev2.id_evento, ev2.professor, ev2.id_agrupador)
        decoder.alocar_evento(ev1.id_evento, sala2, id_temporal1, ev1.professor, ev1.id_agrupador)
        decoder.alocar_evento(ev2.id_evento, sala1, id_temporal2, ev2.professor, ev2.id_agrupador)
        return True
    return False


def _sala_compativel(ev, sala):
    """
    Checa restrições hard para alocação de um evento em uma sala.
    Inclui regra especial para eventos experimentais/laboratoriais que exigem dupla alocação.
    
    Verifica:
    - HC3: capacidade suficiente
    - HC4: recurso exigido disponível
    - HC5: tipo de ambiente compatível
    - HC7: TALIM aceita apenas disciplinas de pós-graduação
    """
    # HC3: capacidade
    if sala.capacidade == 0:
        return False
    
    # Regra especial: eventos experimentais/lab com sala fixa e capacidade menor que vagas
    if getattr(ev, 'sala_pinada', None):
        if sala.id_sala != ev.sala_pinada:
            return False # Proíbe fuga para outra sala
        # Permite dupla alocação no lab fixo
        if sala.capacidade >= max(ev.vagas // 2, 1):
            return True
        return False
    
    # Normal: exige capacidade >= vagas
    if sala.capacidade < ev.vagas:
        return False
    
    # HC7: TALIM só pós
    if getattr(sala, 'unidade', '') == 'TALIM' and getattr(ev, 'nivel_curso', 'grad') != 'pos':
        return False
    
    # HC4 e HC5: verificar recursos
    recurso = getattr(ev, 'recurso_exigido', 'nenhum')
    
    if recurso == 'computadores':
        # HC4: recurso presente
        if 'computadores' not in getattr(sala, 'recursos', []):
            return False
        # HC5: tipo correto (Laboratorio de Informatica)
        if getattr(sala, 'tipo', '') != 'Laboratorio de Informatica':
            return False
    
    elif recurso == 'bancada':
        # HC5: tipo laboratorio
        if getattr(sala, 'tipo', '') != 'Laboratorio':
            return False
    
    return True

def simulated_annealing(
    decoder,
    eventos,
    salas,
    dist,
    criterio,
    slots_por_dia,
    periodo_por_slot,
    max_iter=1000,
    temp_inicial=1000.0,
    temp_final=1.0,
    alpha=0.995,
    seed=None,
    verbose=True
):
    """
    Loop principal do Simulated Annealing para UCTP.
    Aplica movimentos Room Shift e Room Swap, respeitando dupla alocação para laboratórios.
    """
    rng = random.Random(seed)
    
    # Estado inicial
    melhor_decoder = copy.deepcopy(decoder)
    vh, cs = calcular_custo(
        melhor_decoder, eventos, salas, dist, criterio, slots_por_dia, periodo_por_slot
    )
    melhor_custo = vh * 10_000 + cs
    atual_decoder = copy.deepcopy(decoder)
    atual_custo = melhor_custo
    temp = temp_inicial
    iteracao = 0
    
    ev_ids = [e.id_evento for e in eventos]
    n_eventos = len(ev_ids)
    
    if verbose:
        print(f"[SA] Iniciando: custo inicial = {atual_custo}")
    
    while temp > temp_final and iteracao < max_iter:
        # Escolhe movimento: shift ou swap
        if rng.random() < 0.5:
            # Room Shift
            evento_id = rng.choice(ev_ids)
            vizinho = copy.deepcopy(atual_decoder)
            if room_shift(vizinho, eventos, salas, evento_id, rng):
                vh_novo, cs_novo = calcular_custo(
                    vizinho, eventos, salas, dist, criterio, slots_por_dia, periodo_por_slot
                )
                novo_custo = vh_novo * 10_000 + cs_novo
                delta = novo_custo - atual_custo
                if delta < 0 or rng.random() < math.exp(-delta / temp):
                    atual_decoder = vizinho
                    atual_custo = novo_custo
                    if novo_custo < melhor_custo:
                        melhor_decoder = copy.deepcopy(vizinho)
                        melhor_custo = novo_custo
        else:
            # Room Swap
            evento_id1, evento_id2 = rng.sample(ev_ids, 2)
            vizinho = copy.deepcopy(atual_decoder)
            if room_swap(vizinho, eventos, salas, evento_id1, evento_id2):
                vh_novo, cs_novo = calcular_custo(
                    vizinho, eventos, salas, dist, criterio, slots_por_dia, periodo_por_slot
                )
                novo_custo = vh_novo * 10_000 + cs_novo
                delta = novo_custo - atual_custo
                if delta < 0 or rng.random() < math.exp(-delta / temp):
                    atual_decoder = vizinho
                    atual_custo = novo_custo
                    if novo_custo < melhor_custo:
                        melhor_decoder = copy.deepcopy(vizinho)
                        melhor_custo = novo_custo
        
        temp *= alpha
        iteracao += 1
        if verbose and iteracao % 100 == 0:
            print(f"[SA] it={iteracao} temp={temp:.2f} custo={atual_custo} melhor={melhor_custo}")
    
    if verbose:
        print(f"[SA] Finalizado: melhor custo = {melhor_custo}")
    return melhor_decoder, melhor_custo
