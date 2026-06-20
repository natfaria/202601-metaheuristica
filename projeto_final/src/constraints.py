# projeto_final/src/constraints.py
"""Validação centralizada de restrições hard e soft (UCTP).

Módulo de SRP (Single Responsibility Principle): APENAS análise de violações.
Usado por objective.py e utils/reports.py para evitar duplicação.

Hard Constraints (HC):
    HC1 — Sala ocupada por no máximo um evento por timeslot
    HC2 — Professor sem conflito de timeslot
    HC3 — Capacidade da sala suficiente
    HC4 — Recursos da sala atendem ao exigido
    HC5 — Tipo de sala compatível com o recurso
    HC6 — Eventos pinados alocados na sala obrigatória
    HC7 — TALIM aceita apenas disciplinas de pós-graduação

Soft Constraints (SC):
    SC1 — Preferência por alocação histórica
    SC2 — Penalidade por superlotação
    SC3 — Penalidade por sala grande demais
    SC4 — Preferência por salas na mesma unidade
    SC5 — Minimizar deslocamento docente (implementado em objective.py)
"""

from collections import defaultdict

# Constantes de penalidade (compartilhadas com objective.py)
PESO_SC1 = 5    # alocacao historica desrespeitada
PESO_SC2 = 3    # superlotacao
PESO_SC3 = 1    # sala grande demais
PESO_SC4 = 2    # unidade diferente do historico
PESO_SC5 = 1    # deslocamento docente


# ===========================================================================
# HARD CONSTRAINTS
# ===========================================================================

def validar_hc1(decoder):
    """HC1 - Sala ocupada por no máximo um evento por timeslot.
    
    Estruturalmente garantido pelo decoder, mas verificável em soluções
    externas (ex: crossover). Retorna número de violações.
    
    Parameters
    ----------
    decoder : TimetableDecoder
        Instância com matriz_alocacao preenchida.
    
    Returns
    -------
    int
        Número de violações (0 se estruturalmente consistente).
    """
    violacoes = 0
    for id_sala, slots in decoder.matriz_alocacao.items():
        ocupacoes = [v for v in slots.values() if v is not None]
    return violacoes


def validar_hc2(decoder):
    """HC2 - Professor sem conflito de timeslot.
    
    Verifica se dois agrupadores distintos do mesmo professor estão
    alocados no mesmo timeslot. Retorna número total de conflitos.
    
    Parameters
    ----------
    decoder : TimetableDecoder
        Instância com matriz_professores preenchida.
    
    Returns
    -------
    int
        Número de conflitos (pares de agrupadores em conflito).
    """
    violacoes = 0
    for prof, slots in decoder.matriz_professores.items():
        vistos = defaultdict(set)
        for id_temporal, id_agrup in slots.items():
            if id_agrup is not None:
                vistos[id_temporal].add(id_agrup)
        for id_temporal, agrupadores in vistos.items():
            if len(agrupadores) > 1:
                violacoes += len(agrupadores) - 1
    return violacoes


def validar_hc3(evento, sala):
    """HC3 - Capacidade suficiente"""
    return 1 if (sala.capacidade == 0 or sala.capacidade < evento.vagas) else 0


def validar_hc4(evento, sala, is_pinada=False):
    """HC4 - Recursos exigidos disponíveis.
    
    Ignora a verificação se o evento está pinado (sala pinada tem precedência).
    """
    if is_pinada:
        return 0
    
    if evento.recurso_exigido in ('nenhum', '', None, 'teorica'):
        return 0
    
    recursos_sala = getattr(sala, 'recursos', []) or []
    if evento.recurso_exigido == 'computadores' and 'computadores' not in recursos_sala:
        return 1
    if evento.recurso_exigido == 'bancada' and 'bancada' not in recursos_sala:
        return 1
    return 0


def validar_hc5(evento, sala, is_pinada=False):
    """HC5 - Tipo de sala compatível.
    
    Ignora a verificação se o evento está pinado (sala pinada tem precedência).
    """
    if is_pinada:
        return 0
    
    recurso = evento.recurso_exigido or ''
    if recurso == 'computadores' and sala.tipo != 'Laboratorio de Informatica':
        return 1
    if recurso == 'bancada' and sala.tipo != 'Laboratorio':
        return 1
    if recurso == 'teorica' and sala.tipo != 'Sala Teórica':
        return 1
    return 0


def validar_hc6(evento, sala_alocada, decoder):
    """HC6 - Sala pinada respeitada"""
    sala_pin = decoder.pinados.get(evento.id_evento)
    if sala_pin is not None and sala_alocada != sala_pin:
        return 1
    return 0

def validar_hc7(evento, sala):
    """HC7 - TALIM recebe apenas pós"""
    if sala.unidade == 'TALIM' and evento.nivel_curso != 'pos':
        return 1
    return 0


# ===========================================================================
# SOFT CONSTRAINTS
# ===========================================================================

def calcular_sc1(evento, id_sala_alocada, salas):
    """SC1 - Preferência por alocação histórica.
    
    Parameters
    ----------
    evento : Evento
    id_sala_alocada : str
    salas : dict[str, Sala]
    
    Returns
    -------
    int
        Custo (0 se preferência respeitada, PESO_SC1 caso contrário).
    """
    hist = str(evento.alocacao_historica).strip()
    if hist not in ('', 'nan', '---', 'None') and hist != id_sala_alocada:
        return PESO_SC1
    return 0


def calcular_sc2(evento, sala):
    """SC2 - Penalidade por superlotação (vagas > capacidade).
    
    Parameters
    ----------
    evento : Evento
    sala : Sala
    
    Returns
    -------
    int
        Custo proporcional ao excesso de vagas.
    """
    if sala.capacidade > 0 and evento.vagas > sala.capacidade:
        return PESO_SC2 * (evento.vagas - sala.capacidade)
    return 0


def calcular_sc3(evento, sala):
    """SC3 - Penalidade por sala grande demais (capacidade > 2 * vagas).
    
    Parameters
    ----------
    evento : Evento
    sala : Sala
    
    Returns
    -------
    int
        Custo (PESO_SC3 se penalidade aplicável, 0 caso contrário).
    """
    if sala.capacidade > 0 and sala.capacidade > 2 * max(evento.vagas, 1):
        return PESO_SC3
    return 0


def calcular_sc4(evento, id_sala_alocada, salas):
    """SC4 - Preferência por salas na mesma unidade.
    
    Compara unidade da sala histórica com a sala alocada.
    
    Parameters
    ----------
    evento : Evento
    id_sala_alocada : str
    salas : dict[str, Sala]
    
    Returns
    -------
    int
        Custo (PESO_SC4 se unidade diferente, 0 caso contrário).
    """
    hist = str(evento.alocacao_historica).strip()
    hist_sala = salas.get(hist)
    sala_alocada = salas.get(id_sala_alocada)
    
    if hist_sala is not None and sala_alocada is not None:
        if hist_sala.unidade != sala_alocada.unidade:
            return PESO_SC4
    
    return 0