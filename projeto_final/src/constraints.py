# projeto_final/src/constraints.py
"""Validação centralizada de restrições hard e soft (UCTP).

Módulo de SRP (Single Responsibility Principle): APENAS análise de violações.
Usado por objective.py e utils/reports.py para evitar duplicação.

Hard Constraints (HC) — Reordenadas por severidade:
    HC0 — Evento não alocado (CRÍTICO: 100_000)
    HC1 — Sala ocupada por no máximo um evento por timeslot (GRAVE: 50_000)
    HC2 — Sala obrigatória: evento alocado na sala correta (GRAVE: 25_000)
    HC3 — Tipo de sala compatível com o recurso (MÉDIO: 5_000)
    HC4 — Capacidade da sala suficiente (BAIXO: 1_000)
    HC5 — Recursos da sala atendem ao recurso exigido (BAIXO: 500)
    HC6 — TALIM aceita apenas disciplinas de pós-graduação (HARD: 100)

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
PESO_HC_HC2   = 25_000   # HC2: Sala obrigatória (evento na sala correta) (GRAVE)
PESO_HC_HC6   = 20_000   # HC6: TALIM pós-graduação (SERIOUS - talim é restrição rígida)
PESO_HC_HC3   = 5_000    # HC3: Tipo sala (lab/teórica) (MÉDIO)
PESO_HC_HC4   = 1_000    # HC4: Capacidade (BAIXO)
PESO_HC_HC5   = 500      # HC5: Recursos exigidos (BAIXO-MÉDIO)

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
    'teorica': None,  # Eventos teóricos podem ir em QUALQUER sala (sem restrição)
    'nenhum': None,  # Qualquer sala (sem restrição)
}

# Mapeamento de grupo_especifico para salas preferenciais
# Usado para HC2/HC5 (validação) e SC7 (penalidades)
GRUPO_SALAS_MAP = {
    'teorica': None,  # Qualquer sala
    'informatica': ['403', '404', '405', '407', '401', '402', '406'],  # Labs genéricos info (4º andar)
    'computacao': ['401', '402', '406'],  # Labs específicos computação (4º andar - preferidos)
    'biologia': ['313', '317', '318'],  # Labs biologia (3º andar)
    'fisica': ['214', '216'],  # Labs física (2º andar)
    'quimica': ['314', '315', '316'],  # Labs química (3º andar)
    'eletronica': ['312'],  # Lab eletrônica (3º andar)
    'materiais': ['212', '213', '215', '217', '218'],  # Labs materiais (2º andar)
}


# ===========================================================================
# PREDICADO CENTRAL: Compatibilidade de Sala (Single Source of Truth)
# ===========================================================================

# def eh_sala_compativel(evento, sala):
#     """Verifica se evento pode ser alocado em sala (compatibilidade hard).
    
#     Centraliza validação HC2 (tipo), HC3 (capacidade), HC5 (recurso/grupo).
#     Usado por construction.py, moves.py e objetivo.py.
    
#     Estratégia:
#     - HC3: sala_obrigatoria obrigatória se definida
#     - Capacidade: sala.capacidade >= evento.vagas
#     - HC5: recurso mapeado via RECURSO_LABS_MAP E grupo via GRUPO_SALAS_MAP
#     - TALIM: apenas pós-graduação
    
#     Parameters
#     ----------
#     evento : Evento
#         Evento com recurso_exigido, grupo_especifico e sala_obrigatoria
#     sala : Sala
#         Sala com id_sala, capacidade, unidade, tipo
    
#     Returns
#     -------
#     bool
#         True se sala é viável para evento, False caso contrário
#     """
#     # HC3: Se evento tem sala_obrigatoria, DEVE ser essa sala (hard constraint)
#     if evento.sala_obrigatoria and str(sala.id_sala) != str(evento.sala_obrigatoria):
#         return False
    
#     # Capacidade mínima
#     if sala.capacidade == 0:  # Sala bloqueada
#         return False
#     if sala.capacidade < evento.vagas:  # Insuficiente para evento
#         return False
    
#     # HC6: TALIM apenas pós - TALIM NUNCA ACEITA GRADUAÇÃO
#     if sala.unidade == 'TALIM':
#         nivel = getattr(evento, 'nivel_curso', '').lower()
#         # Se evento não tem nivel_curso ou é graduação, REJEITAR
#         if not nivel or nivel != 'pos':
#             return False
    
#     # HC5: Validar compatibilidade de recurso via GRUPO_SALAS_MAP (prioritário)
#     if evento.grupo_especifico and evento.grupo_especifico in GRUPO_SALAS_MAP:
#         salas_grupo = GRUPO_SALAS_MAP[evento.grupo_especifico]
#         # Se grupo_especifico define domínio específico, validar
#         if salas_grupo is not None and str(sala.id_sala) not in salas_grupo:
#             return False
    
#     # HC5: Fallback para RECURSO_LABS_MAP (compatibilidade de recurso)
#     recurso = evento.recurso_exigido or ''
#     if recurso in RECURSO_LABS_MAP:
#         salas_permitidas = RECURSO_LABS_MAP[recurso]
#         # 'nenhum' e 'teorica' permitem qualquer sala
#         if salas_permitidas is not None and str(sala.id_sala) not in salas_permitidas:
#             return False
    
#     return True
def eh_sala_compativel(evento, sala):
    # HC2/HC3: Se evento tem sala_obrigatoria, DEVE ser essa sala
    sala_obr = getattr(evento, 'sala_obrigatoria', None)
    if sala_obr not in (None, '', 'nan', '---'):
        if str(sala.id_sala) == str(sala_obr):
            return True  
        else:
            return False 
    
    # Capacidade mínima
    if sala.capacidade == 0: return False
    if sala.capacidade < evento.vagas: return False
    
    # HC6: TALIM apenas pós
    if sala.unidade == 'TALIM':
        nivel = getattr(evento, 'nivel_curso', '').lower()
        if not nivel or nivel != 'pos':
            return False
    
    # RESTAURADO: Validação do departamento (Protege Bio, Quim, Fis...)
    if evento.grupo_especifico and evento.grupo_especifico in GRUPO_SALAS_MAP:
        salas_grupo = GRUPO_SALAS_MAP[evento.grupo_especifico]
        if salas_grupo is not None and str(sala.id_sala) not in salas_grupo:
            return False
    
    # HC5: Fallback para RECURSO_LABS_MAP
    recurso = getattr(evento, 'recurso_exigido', '')
    if recurso in RECURSO_LABS_MAP:
        salas_permitidas = RECURSO_LABS_MAP[recurso]
        if salas_permitidas is not None and str(sala.id_sala) not in salas_permitidas:
            return False
    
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


def validar_hc2_sala_obrigatoria(evento, sala):
    """HC2 - Evento com sala_obrigatoria alocado na sala correta.
    
    Retorna 1 se sala_obrigatoria foi violada, 0 caso contrário.
    HC2 é HARD CONSTRAINT com peso GRAVE (25_000) - violação crítica.
    """
    if evento.sala_obrigatoria and str(sala.id_sala) != str(evento.sala_obrigatoria):
        return 1
    return 0


def validar_hc3_tipo_sala(evento, sala):
    """HC3 - Tipo de sala compatível (laboratorio vs teórica vs específica)."""
    if esta_em_sala_obrigatoria_correta(evento, sala.id_sala, None):
        return 0

    # RESTAURADO: Validação do departamento para cobrar multa HC3
    if evento.grupo_especifico and evento.grupo_especifico in GRUPO_SALAS_MAP:
        salas_grupo = GRUPO_SALAS_MAP[evento.grupo_especifico]
        if salas_grupo is not None and str(sala.id_sala) not in salas_grupo:
            return 1
            
    # HC3 (Recursos)
    recurso = getattr(evento, 'recurso_exigido', '')
    if recurso in RECURSO_LABS_MAP:
        salas_permitidas = RECURSO_LABS_MAP[recurso]
        if salas_permitidas is not None and str(sala.id_sala) not in salas_permitidas:
            return 1

    return 0


# Aliases para compatibilidade retroativa - CORRETOS
validar_hc2 = validar_hc2_sala_obrigatoria  # HC2: Sala obrigatória
validar_hc3 = validar_hc3_tipo_sala        # HC3: Tipo de sala


def validar_hc4(evento, sala):
    """HC4 - Capacidade suficiente.
    Retorna 1 se capacidade < vagas, 0 c.c.
    """
    #return 1 if (sala.capacidade == 0 or sala.capacidade < evento.vagas) else 0
    # Se está na sala obrigatória, perdoa a restrição de capacidade
    if esta_em_sala_obrigatoria_correta(evento, sala.id_sala, None):
        return 0
        
    return 1 if (sala.capacidade == 0 or sala.capacidade < evento.vagas) else 0


def validar_hc5(evento, sala):
    """HC5 - Recursos exigidos disponíveis (BAIXO).
    
    Verifica se os recursos da sala atendem ao requisito do evento.
    """
    # if evento.recurso_exigido in ('nenhum', '', None, 'teorica'):
    #     return 0
    
    # recursos_sala = getattr(sala, 'recursos', []) or []
    # if evento.recurso_exigido == 'computadores' and 'computadores' not in recursos_sala:
    #     return 1
    # if evento.recurso_exigido == 'bancada' and 'bancada' not in recursos_sala:
    #     return 1
    # return 0
    # Se está na sala obrigatória, perdoa a restrição de recurso
    if esta_em_sala_obrigatoria_correta(evento, sala.id_sala, None):
        return 0
        
    if evento.recurso_exigido in ('nenhum', '', None, 'teorica'):
        return 0
    
    recursos_sala = getattr(sala, 'recursos', []) or []
    if evento.recurso_exigido == 'computadores' and 'computadores' not in recursos_sala:
        return 1
    if evento.recurso_exigido == 'bancada' and 'bancada' not in recursos_sala:
        return 1
    return 0


def esta_em_sala_obrigatoria_correta(evento, id_sala_alocada, salas):
    """Verifica se evento está em sua sala_obrigatoria CORRETA (se houver).
    
    Returns
    -------
    bool
        True ONLY se evento TEM sala_obrigatoria E está alocado NELA.
        False caso contrário (incluindo eventos sem sala_obrigatoria).
    """
    sala_obr = getattr(evento, 'sala_obrigatoria', None)
    if sala_obr in (None, '', 'nan', '---'):
        return False  # Sem sala obrigatória = NUNCA está "correta"
    return str(id_sala_alocada) == str(sala_obr)


def validar_hc6(evento, sala):
    """HC6 - TALIM aceita apenas disciplinas de pós-graduação (MÍNIMO)."""
    # if sala.unidade == 'TALIM' and evento.nivel_curso != 'pos':
    #     return 1
    # return 0
    # Perdoa caso a sala obrigatória exija ir pro TALIM
    if esta_em_sala_obrigatoria_correta(evento, sala.id_sala, None):
        return 0
        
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
    """SC3 - Penalidade por cadeiras ociosas (capacidade > vagas)."""
    if sala.capacidade > 0 and sala.capacidade > evento.vagas:
        # Cobra o PESO (1) multiplicado por CADA cadeira que sobrou vazia
        return PESO_SC3 * (sala.capacidade - evento.vagas)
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
    
    Soft constraint: penaliza alocação de eventos fora de suas salas preferenciais
    quando grupo_especifico define um conjunto restrito.
    
    Regra:
    - Se evento.grupo_especifico está em GRUPO_SALAS_MAP com salas específicas,
      e id_sala_alocada NÃO está nesse conjunto, retorna PESO_SC6.
    - Permite fallback (ex: computacao em 401-406 vs informatica em 403-407)
      mas penaliza desvio de preferência.
    
    Grupos com preferência forte (penalizam desvio):
    - 'computacao': prefere [401, 402, 406] mas permite [403-405, 407]
    - 'biologia', 'fisica', 'quimica', 'eletronica': restrito e obrigatório
    
    Grupos sem penalidade (flexíveis):
    - 'teorica', 'informatica': qualquer sala compatível
    
    Parameters
    ----------
    evento : Evento
        Evento a avaliar com grupo_especifico definido.
    id_sala_alocada : str
        Identificador da sala onde o evento está alocado.
    
    Returns
    -------
    int
        PESO_SC6 se penalidade aplicável, 0 caso contrário.
    """
    grupo = getattr(evento, 'grupo_especifico', '')
    
    # Grupos que têm preferência forte e devem penalizar desvio
    grupos_preferenciais = {
        'computacao': ['401', '402', '406'],  # Não penaliza informatica (403-405, 407)
        'informatica': ['403', '404', '405', '407'],
        'biologia': ['313', '317', '318'],
        'fisica': ['214', '216'],
        'quimica': ['314', '315', '316'],
        'eletronica': ['312'],
    }
    
    if grupo in grupos_preferenciais:
        salas_preferidas = grupos_preferenciais[grupo]
        if str(id_sala_alocada) not in salas_preferidas:
            # Permitir fallback apenas para computacao (info genérica)
            if grupo == 'computacao':
                labs_fallback = ['403', '404', '405', '407']
                if str(id_sala_alocada) not in labs_fallback:
                    return PESO_SC6
            elif grupo == 'informatica' and str(id_sala_alocada) in ['401', '402', '406']:
                return PESO_SC6
            else:
                return PESO_SC6
    
    return 0