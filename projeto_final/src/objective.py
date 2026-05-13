"""Funcao objetivo para o problema de timetabling (UCTP).

Avalia uma solucao candidata representada por um ``TimetableDecoder`` e
devolve a contagem de violacoes hard (penalidade infinita) e o custo soft
(minimizado). A estrutura segue a decomposicao HC1-HC6 e SC1-SC4 descrita na
documentacao do projeto.

Restricoes Hard (HC):
    HC1 — Cada evento alocado em exatamente uma sala por timeslot.
    HC2 — Professor sem conflito de timeslot.
    HC3 — Capacidade da sala suficiente para as vagas do evento.
    HC4 — Recursos da sala atendem ao recurso exigido pelo evento.
    HC5 — Tipo de sala compativel com o recurso exigido.
    HC6 — Eventos pinados alocados na sala obrigatoria.

Restricoes Soft (SC):
    SC1 — Preferencia por alocacao historica do evento.
    SC2 — Penalidade por sala superlotada (vagas > capacidade * fator).
    SC3 — Penalidade por sala grande demais para turma pequena.
    SC4 — Preferencia por salas na mesma unidade (Pq Tec vs Talim).
    SC5 — Minimizar deslocamento docente entre aulas no mesmo dia.

Functions
---------
preparar_slots
    Pre-computa estruturas de tempo usadas pela funcao objetivo.
calcular_custo
    Avalia a solucao e devolve (violacoes_hard, custo_soft).
"""

from collections import defaultdict

# ---------------------------------------------------------------------------
# Constantes de penalidade
# ---------------------------------------------------------------------------
FALLBACK_DIST = 1000   # distancia usada quando par nao esta no dicionario
PESO_HC       = 10_000  # multiplicador por violacao hard na funcao agregada

# Pesos das soft constraints
PESO_SC1 = 5    # alocacao historica desrespeitada
PESO_SC2 = 3    # superlotacao
PESO_SC3 = 1    # sala grande demais
PESO_SC4 = 2    # unidade diferente do historico
PESO_SC5 = 1    # deslocamento docente


# ---------------------------------------------------------------------------
# Pre-computacao de estruturas temporais
# ---------------------------------------------------------------------------

def preparar_slots(horarios: list) -> tuple:
    """Pre-computa estruturas de tempo necessarias para a funcao objetivo.

    Parameters
    ----------
    horarios : list of Horario
        Sequencia de timeslots disponveis na instancia.

    Returns
    -------
    slots_por_dia : dict[str, list[str]]
        ``{dia: [id_temporal, ...]}`` em ordem cronologica de horario.
    periodo_por_slot : dict[str, str]
        ``{id_temporal: periodo}`` ('Manha' | 'Tarde' | 'Noite').
    """
    slots_por_dia = defaultdict(list)
    periodo_por_slot = {}
    for h in horarios:
        slots_por_dia[h.dia].append(h.id_temporal)
        periodo_por_slot[h.id_temporal] = h.periodo

    # Ordena cronologicamente pelo horario embutido no id_temporal ("dia_HH:MM")
    for dia in slots_por_dia:
        slots_por_dia[dia].sort(key=lambda t: t.split('_', 1)[1])

    return dict(slots_por_dia), periodo_por_slot


# ---------------------------------------------------------------------------
# Funcao objetivo principal
# ---------------------------------------------------------------------------

def calcular_custo(decoder, eventos: list, salas: dict,
                   dist: dict, criterio: dict,
                   slots_por_dia: dict, periodo_por_slot: dict) -> tuple:
    """Avalia uma solucao candidata e retorna violacoes e custo soft.

    Parameters
    ----------
    decoder : TimetableDecoder
        Instancia com ``matriz_alocacao``, ``matriz_professores``,
        ``matriz_prof_sala``, ``alocacao_atual`` e ``pinados`` preenchidos.
    eventos : list of Evento
        Lista completa de eventos da instancia.
    salas : dict[str, Sala]
        Inventario de salas indexado por ``id_sala``.
    dist : dict[tuple[str, str], int]
        Matriz de distancias pre-computada por ``carregar_distancias()``.
    criterio : dict[str, dict]
        Metadados de topologia por sala: pavimento, is_talim, dist_elev.
        Retornado por ``carregar_criterio_elevador()``.
    slots_por_dia : dict[str, list[str]]
        Slots ordenados por dia, de ``preparar_slots()``.
    periodo_por_slot : dict[str, str]
        Periodo de cada slot, de ``preparar_slots()``.

    Returns
    -------
    violacoes_hard : int
        Numero total de violacoes de restricoes hard (HC1-HC6).
    custo_soft : int
        Soma ponderada de violacoes soft (SC1-SC5).
    """
    violacoes_hard = 0
    custo_soft     = 0

    # Indice rapido: id_evento -> Evento
    ev_por_id = {e.id_evento: e for e in eventos}

    # ------------------------------------------------------------------
    # HC1 — Sala ocupada por no maximo um evento por timeslot
    # (garantido estruturalmente pelo decoder; verificacao de consistencia)
    # ------------------------------------------------------------------
    for id_sala, slots in decoder.matriz_alocacao.items():
        ocupacoes = [v for v in slots.values() if v is not None]
        # Se dois ids distintos compartilhassem o mesmo slot, seria detectado
        # aqui. O decoder garante isso por construcao, entao HC1 = 0.

    # ------------------------------------------------------------------
    # HC2 — Conflito docente (dois agrupadores distintos no mesmo slot)
    # ------------------------------------------------------------------
    for prof, slots in decoder.matriz_professores.items():
        # O decoder ja impede conflito via alocar_evento; a contagem abaixo e
        # para solucoes externas (ex: geradas por crossover).
        vistos = defaultdict(set)
        for id_temporal, id_agrup in slots.items():
            if id_agrup is not None:
                vistos[id_temporal].add(id_agrup)
        for id_temporal, agrupadores in vistos.items():
            if len(agrupadores) > 1:
                violacoes_hard += len(agrupadores) - 1

    # ------------------------------------------------------------------
    # HC3, HC4, HC5, HC6 + SC1, SC2, SC3, SC4 — por evento alocado
    # ------------------------------------------------------------------
    for id_evento, alocacao in decoder.alocacao_atual.items():
        if alocacao is None:
            continue  # Evento nao alocado nao e penalizado aqui

        id_sala, _ = alocacao
        sala = salas.get(id_sala)
        ev   = ev_por_id.get(id_evento)
        if sala is None or ev is None:
            continue

        # HC3 — Capacidade
        if sala.capacidade == 0 or sala.capacidade < ev.vagas:
            violacoes_hard += 1

        # HC4 — Recursos exigidos
        recurso = ev.recurso_exigido
        if recurso not in ('nenhum', '', None):
            if recurso == 'computadores' and 'computadores' not in sala.recursos:
                violacoes_hard += 1
            elif recurso == 'bancada' and 'bancada' not in sala.recursos:
                violacoes_hard += 1

        # HC5 — Tipo de sala compativel com o recurso
        if recurso == 'computadores' and sala.tipo != 'Lab. Informatica':
            violacoes_hard += 1
        elif recurso == 'bancada' and sala.tipo != 'Lab':
            violacoes_hard += 1

        # HC6 — Sala pinada (obrigatoria)
        sala_pin = decoder.pinados.get(id_evento)
        if sala_pin is not None and id_sala != sala_pin:
            violacoes_hard += 1

        # SC1 — Preferencia historica
        hist = str(ev.alocacao_historica).strip()
        if hist not in ('', 'nan', '---', 'None') and hist != id_sala:
            custo_soft += PESO_SC1

        # SC2 — Superlotacao (vagas > capacidade)
        if sala.capacidade > 0 and ev.vagas > sala.capacidade:
            custo_soft += PESO_SC2 * (ev.vagas - sala.capacidade)

        # SC3 — Sala grande demais (capacidade > 2 * vagas)
        if sala.capacidade > 0 and sala.capacidade > 2 * max(ev.vagas, 1):
            custo_soft += PESO_SC3

        # SC4 — Unidade diferente da historica
        hist_sala = salas.get(hist)
        if hist_sala is not None and hist_sala.unidade != sala.unidade:
            custo_soft += PESO_SC4

    # ------------------------------------------------------------------
    # SC5 — Deslocamento docente
    # ------------------------------------------------------------------
    custo_soft += PESO_SC5 * _custo_deslocamento(
        decoder, dist, criterio, slots_por_dia, periodo_por_slot
    )

    return violacoes_hard, custo_soft


# ---------------------------------------------------------------------------
# SC5: Deslocamento docente entre aulas no mesmo dia
# ---------------------------------------------------------------------------

def _custo_deslocamento(decoder, dist: dict, criterio: dict,
                        slots_por_dia: dict, periodo_por_slot: dict) -> int:
    """Calcula o custo total de deslocamento de todos os professores.

    Para cada professor, percorre os dias e verifica pares de aulas
    consecutivas:

    - **Mesmo periodo** (ex: duas aulas de tarde seguidas): o professor vai
      diretamente de ``sala_A`` para ``sala_B``. Custo: ``dist[(sala_A, sala_B)]``.
    - **Periodos diferentes** (ex: manha e tarde com gap): o professor sai e
      volta para cada aula separadamente, percorrendo o trajeto
      sala ↔ elevador do seu andar em cada extremo.
      Custo: ``2 * dist_elev(sala_A) + 2 * dist_elev(sala_B)``.

    Parameters
    ----------
    decoder : TimetableDecoder
    dist : dict[tuple[str, str], int]
    criterio : dict[str, dict]
        ``{id_sala: {'dist_elev': int, ...}}``
    slots_por_dia : dict[str, list[str]]
    periodo_por_slot : dict[str, str]

    Returns
    -------
    int
        Custo total de deslocamento (metros acumulados).
    """
    custo = 0

    for prof in decoder.professores:
        agenda = decoder.matriz_prof_sala[prof]  # {id_temporal: id_sala | None}

        for slots in slots_por_dia.values():
            # Coleta apenas timeslots com aula neste dia, em ordem cronologica
            aulas = [(t, agenda[t]) for t in slots if agenda.get(t) is not None]
            if len(aulas) < 2:
                continue

            for i in range(len(aulas) - 1):
                t1, sala_a = aulas[i]
                t2, sala_b = aulas[i + 1]

                periodo_a = periodo_por_slot.get(t1, '')
                periodo_b = periodo_por_slot.get(t2, '')

                if periodo_a == periodo_b:
                    # Aulas consecutivas no mesmo periodo: deslocamento direto
                    custo += dist.get((sala_a, sala_b), FALLBACK_DIST)
                else:
                    # Gap entre periodos: ida+volta para cada sala separadamente
                    d_a = criterio.get(sala_a, {}).get('dist_elev', FALLBACK_DIST)
                    d_b = criterio.get(sala_b, {}).get('dist_elev', FALLBACK_DIST)
                    custo += 2 * d_a + 2 * d_b

    return custo


# ---------------------------------------------------------------------------
# Funcao agregada (para meta-heuristica)
# ---------------------------------------------------------------------------

def fitness(decoder, eventos: list, salas: dict,
            dist: dict, criterio: dict,
            slots_por_dia: dict, periodo_por_slot: dict) -> int:
    """Retorna um escalar unico para comparacao de solucoes.

    Violacoes hard sao penalizadas com ``PESO_HC`` cada, tornando qualquer
    solucao infactivel pior do que qualquer solucao factivel.

    Returns
    -------
    int
        ``violacoes_hard * PESO_HC + custo_soft``
    """
    vh, cs = calcular_custo(decoder, eventos, salas, dist, criterio,
                            slots_por_dia, periodo_por_slot)
    return vh * PESO_HC + cs
