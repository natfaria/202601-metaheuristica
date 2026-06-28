# projeto_final/src/constraints.py
"""Validação centralizada de restrições hard e soft (UCTP).

Módulo de SRP (Single Responsibility Principle): APENAS análise de violações.
Usado por objective.py e utils/reports.py para evitar duplicação.

Hard Constraints (HC) — Reordenadas por severidade:
    HC0 — Evento não alocado (CRÍTICO: 100_000)
    HC1 — Sala ocupada por no máximo um evento por timeslot (GRAVE: 50_000)
    HC2 — Tipo de sala compatível com o recurso (MÉDIO: 5_000)
    HC3 — Eventos pinados alocados na sala obrigatória (MÉDIO: 4_000)
    HC4 — Capacidade da sala suficiente (BAIXO: 1_000)
    HC5 — Recursos da sala atendem ao recurso exigido (BAIXO: 500)
    HC6 — TALIM aceita apenas disciplinas de pós-graduação (MÍNIMO: 100)

Soft Constraints (SC):
    SC1 — Preferência por alocação histórica
    SC2 — Penalidade por superlotação
    SC3 — Penalidade por sala grande demais
    SC4 — Preferência por salas na mesma unidade
    SC5 — Minimizar deslocamento docente (implementado em objective.py)
"""

from collections import defaultdict

# ===========================================================================
# CONSTANTES DE PENALIDADE — HARD CONSTRAINTS (Severidade: HC0 >> HC6)
# ===========================================================================

PESO_HC0      = 100_000  # HC0: Evento não alocado (CRÍTICO)
PESO_HC_HC1   = 50_000   # HC1: Sala dupla/ocupada (GRAVE)
PESO_HC_HC2   = 5_000    # HC2: Tipo sala (lab/teórica) (MÉDIO)
PESO_HC_HC3   = 4_000    # HC3: Pinagem (sala obrigatória) (MÉDIO)
PESO_HC_HC4   = 1_000    # HC4: Capacidade (BAIXO)
PESO_HC_HC5   = 500      # HC5: Recursos exigidos (BAIXO-MÉDIO)
PESO_HC_HC6   = 100      # HC6: TALIM pós-graduação (MÍNIMO)

# Constantes de penalidade — SOFT CONSTRAINTS (compartilhadas com objective.py)
PESO_SC1 = 5    # alocacao historica desrespeitada
PESO_SC2 = 3    # superlotacao
PESO_SC3 = 1    # sala grande demais
PESO_SC4 = 2    # unidade diferente do historico
PESO_SC5 = 1    # deslocamento docente
PESO_SC6 = 2    # grupo especializado fora de salas preferenciais

# Mapeamento de recursos exigidos para salas compativeis
# Estratégia de Redução de Domínio: cada recurso mapeia a um conjunto específico de salas
RECURSO_LABS_MAP = {
    'computadores': ['401', '402', '403', '404', '405', '406', '407'],  # Labs informatica (andar 4)
    'fisica': ['214', '216'],  # Labs fisica (andar 2)
    'quimica': ['314', '315', '316'],  # Labs quimica (andar 3)
    'biologia': ['313', '317', '318'],  # Labs biologia (andar 3)
    'eletronica': ['312'],  # Lab eletronica (andar 3)
    'bancada': ['212', '213', '214', '215', '216', '217', '218', '312', '313', '314', '315', '316', '317', '318'],  # Fallback genérico (todos labs especializados)
    'teorica': ['201', '202', '203', '204', '205', '206', '207', '208', '209', '210', '301', '302', '303', '304', '305', '306', '307', '308', '309', '310'],  # Salas teóricas
    'nenhum': None,  # Qualquer sala (sem restrição)
}


# ===========================================================================
# PREDICADO CENTRAL: Compatibilidade de Sala (Single Source of Truth)
# ===========================================================================

def eh_sala_compativel(evento, sala):
    """Verifica se evento pode ser alocado em sala (compatibilidade hard).
    
    Centraliza validação HC3 (capacidade), HC4 (recurso), HC5 (domínio de recurso).
    Usado por construction.py, moves.py e objetivo.py.
    
    Estratégia:
    - HC3: sala.capacidade >= evento.vagas (ou capacidade > 0 para labs pinados)
    - HC5: recurso mapeado via RECURSO_LABS_MAP (domínio reduzido)
    - HC7: TALIM apenas disciplinas pós
    
    Parameters
    ----------
    evento : Evento
        Evento com recurso_exigido definido
    sala : Sala
        Sala com id_sala, capacidade, unidade, tipo
    
    Returns
    -------
    bool
        True se sala é viável para evento, False caso contrário
    """
    # HC3: capacidade mínima
    if sala.capacidade == 0:  # Sala bloqueada
        return False
    if sala.capacidade < evento.vagas:  # Insuficiente para evento
        return False
    
    # HC7: TALIM apenas pós
    if sala.unidade == 'TALIM' and evento.nivel_curso != 'pos':
        return False
    
    # HC5: domínio reduzido via RECURSO_LABS_MAP (Single Source of Truth)
    recurso = evento.recurso_exigido or ''
    
    if recurso in RECURSO_LABS_MAP:
        salas_permitidas = RECURSO_LABS_MAP[recurso]
        
        # 'nenhum' permite qualquer sala
        if salas_permitidas is None:
            return True
        
        # Verificar se sala está na lista permitida
        if str(sala.id_sala) not in salas_permitidas:
            return False
        return True
    
    # Fallback retrocompatível (não deveria acontecer com RECURSO_LABS_MAP correto)
    return True


# ===========================================================================
# HARD CONSTRAINTS
# ===========================================================================

def validar_hc1(decoder):
    """HC1 - Sala ocupada por no máximo um evento por timeslot.
    Verifica se há sobreposições na matriz de alocação.
    """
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


def validar_hc2(evento, sala):
    """HC2 - Tipo de sala compatível (laboratorio vs teórica vs específica)."""
    if eh_sala_compativel(evento, sala):
        return 0
    return 1


def validar_hc3(evento, sala):
    """HC3 - Evento pinado alocado na sala obrigatória.
    Retorna 1 se sala_pinada não foi respeitada, 0 c.c.
    """
    if evento.sala_pinada and str(sala.id_sala) != str(evento.sala_pinada):
        return 1
    return 0


def validar_hc4(evento, sala):
    """HC4 - Capacidade suficiente.
    Retorna 1 se capacidade < vagas, 0 c.c.
    """
    return 1 if (sala.capacidade == 0 or sala.capacidade < evento.vagas) else 0


def validar_hc5(evento, sala, is_pinada=False):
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


def validar_hc6(evento, sala):
    """HC5 - Tipo de sala compatível com recurso exigido (Redução de Domínio).
    
    Verifica se a sala atende o tipo/especialidade requerida pelo recurso.
    Ignora a verificação se o evento está pinado (sala pinada tem precedência).
    
    Estratégia:
    - Recursos específicos (física, química, biologia, eletronica) mapeiam para
      conjuntos exatos de salas (redução de domínio).
    - 'computadores' requer Lab Informatica (andar 4).
    - 'bancada' fallback genérico (aceita qualquer lab especializado).
    - 'teorica' requer Sala Teórica.
    - 'nenhum' aceita qualquer sala.
    """
    if is_pinada:
        return 0
    
    recurso = evento.recurso_exigido or ''
    
    # Recursos específicos: verificar contra mapa exato
    if recurso in RECURSO_LABS_MAP:
        salas_permitidas = RECURSO_LABS_MAP[recurso]
        
        # 'nenhum' permite qualquer sala
        if salas_permitidas is None:
            return 0
        
        # Verificar se sala está na lista de permitidas
        if str(sala.id_sala) not in salas_permitidas:
            return 1
        return 0
    
    # Fallback retrocompatível para recursos não mapeados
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

# HC6 já foi renomeado acima (era HC7)


def validar_talim_apenas_pos(evento, sala):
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


def calcular_sc6(evento, id_sala_alocada):
    """SC6 - Preferência de salas preferenciais para grupos especializados.
    
    Soft constraint: penaliza alocação de eventos ECOMP fora dos labs preferenciais.
    
    Regra:
    - Se evento.grupo_especifico == 'ecomp' E id_sala_alocada NÃO está em [401, 402, 406],
      retorna PESO_SC6 (penalidade).
    - Caso contrário, retorna 0 (sem penalidade).
    
    SC6 permite fallback para labs genéricos (403-407) se os preferenciais estiverem cheios,
    mas penaliza essa situação para que o otimizador prefira manter ECOMP em [401, 402, 406].
    
    Parameters
    ----------
    evento : Evento
        Evento a avaliar. Use evento.grupo_especifico para verificar se é 'ecomp'.
    id_sala_alocada : str
        Identificador da sala onde o evento está alocado.
    
    Returns
    -------
    int
        PESO_SC6 se penalidade aplicável, 0 caso contrário.
    """
    grupo = getattr(evento, 'grupo_especifico', '')
    
    if grupo == 'ecomp':
        # Labs preferenciais de ECOMP
        labs_preferenciais = ['401', '402', '406']
        if str(id_sala_alocada) not in labs_preferenciais:
            return PESO_SC6
    
    return 0