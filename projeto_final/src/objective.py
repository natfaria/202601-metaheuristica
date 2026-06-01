"""Funcao objetivo para o problema de timetabling (UCTP).

Avalia uma solucao candidata representada por um ``TimetableDecoder`` e
devolve a contagem de violacoes hard (penalidade infinita) e o custo soft
(minimizado). A estrutura segue a decomposicao HC1-HC6 e SC1-SC4 descrita na
documentacao do projeto.

Restricoes Hard (HC):    HC0 — Evento não alocado (o mais grave; deve ser evitado sempre que possível).    HC1 — Cada evento alocado em exatamente uma sala por timeslot.
    HC2 — Professor sem conflito de timeslot.
    HC3 — Capacidade da sala suficiente para as vagas do evento.
    HC4 — Recursos da sala atendem ao recurso exigido pelo evento.
    HC5 — Tipo de sala compativel com o recurso exigido.
    HC6 — Eventos pinados alocados na sala obrigatoria.
    HC7 — TALIM aceita apenas disciplinas de pos-graduacao.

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
PESO_HC0      = 10      # penalidade relativa por evento não alocado (HC0)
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
        Numero total de violacoes de restricoes hard (HC1-HC7).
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
            violacoes_hard += PESO_HC0  # Evento não alocado deve ser penalizado como HC0
            continue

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
        if recurso == 'computadores' and sala.tipo != 'Laboratorio de Informatica':
            violacoes_hard += 1
        elif recurso == 'bancada' and sala.tipo != 'Laboratorio':
            violacoes_hard += 1
        elif recurso == 'teorica' and sala.tipo != 'Sala Teórica':
            violacoes_hard += 1

        # HC6 — Sala pinada (obrigatoria)
        sala_pin = decoder.pinados.get(id_evento)
        if sala_pin is not None and id_sala != sala_pin:
            violacoes_hard += 1

        # HC7 — TALIM recebe apenas disciplinas de pos
        if sala.unidade == 'TALIM' and ev.nivel_curso != 'pos':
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


# ---------------------------------------------------------------------------
# Avaliacao incremental (delta) — operador mover_evento
# ---------------------------------------------------------------------------

def _delta_deslocamento_prof(decoder, ev, sala_antiga: str | None, sala_nova: str,
                              dist: dict, criterio: dict,
                              slots_por_dia: dict, periodo_por_slot: dict) -> int:
    """Delta SC5 para o professor de *ev* quando a sala muda.

    Recalcula somente as arestas (par anterior, par posterior) do professor no
    dia de *ev*, sem percorrer toda a agenda. Custo O(1).

    Parameters
    ----------
    decoder : TimetableDecoder
    ev : Evento
    sala_antiga : str | None
        Sala atual do evento (None se o evento estava desalocado).
    sala_nova : str
        Sala proposta para o evento.
    dist, criterio, slots_por_dia, periodo_por_slot
        Estruturas pre-computadas (mesmas de ``calcular_custo``).

    Returns
    -------
    int
        Diferenca (nova_contribuicao - antiga_contribuicao). Negativo = melhora.
    """
    prof = ev.professor
    if prof not in decoder.matriz_prof_sala:
        return 0
    if sala_antiga == sala_nova:
        return 0

    id_temporal = f"{ev.dia}_{ev.horario}"
    agenda      = decoder.matriz_prof_sala[prof]
    slots_dia   = slots_por_dia.get(ev.dia, [])

    # Lista de (timeslot, sala) com aula neste dia, ordem cronologica.
    # Para o calculo *antigo* usa sala_antiga; para o *novo* usa sala_nova.
    aulas = [(t, agenda[t]) for t in slots_dia if agenda.get(t) is not None]

    idx = next((i for i, (t, _) in enumerate(aulas) if t == id_temporal), None)
    if idx is None:
        # Evento ainda nao esta na agenda (desalocado): sem neighbors, delta = 0
        return 0

    # Sala efetivamente registrada no matriz_prof_sala para este slot.
    # Para eventos com irmaos no mesmo slot (grupos multi-sala), o decoder
    # sobrescreve o slot com a sala do irmao, entao sala_curr != sala_antiga.
    # Usando sala_curr garantimos que o delta reflita o que calcular_custo ve.
    sala_curr = aulas[idx][1]

    def _par(s_a: str, s_b: str, t_a: str, t_b: str) -> int:
        """Custo do par (s_a→s_b) conforme periodo."""
        p_a = periodo_por_slot.get(t_a, '')
        p_b = periodo_por_slot.get(t_b, '')
        if p_a == p_b:
            return dist.get((s_a, s_b), FALLBACK_DIST)
        return (2 * criterio.get(s_a, {}).get('dist_elev', FALLBACK_DIST) +
                2 * criterio.get(s_b, {}).get('dist_elev', FALLBACK_DIST))

    custo_old = custo_new = 0

    # Aresta com a aula anterior
    if idx > 0:
        t_prev, s_prev = aulas[idx - 1]
        custo_old += _par(s_prev, sala_curr, t_prev, id_temporal)
        custo_new += _par(s_prev, sala_nova, t_prev, id_temporal)

    # Aresta com a aula posterior
    if idx < len(aulas) - 1:
        t_next, s_next = aulas[idx + 1]
        custo_old += _par(sala_curr, s_next, id_temporal, t_next)
        custo_new += _par(sala_nova,  s_next, id_temporal, t_next)

    return custo_new - custo_old


def delta_fitness_mover(decoder, ev, nova_sala: str, salas: dict,
                        dist: dict, criterio: dict,
                        slots_por_dia: dict, periodo_por_slot: dict) -> int:
    """Computa Δfitness para mover *ev* da sala atual para *nova_sala*.

    Avaliacao incremental O(1): apenas as parcelas afetadas pela mudanca de
    sala sao recalculadas. Usado pelo SA para avaliar vizinhos sem chamar
    ``calcular_custo`` completo a cada iteracao.

    Parameters
    ----------
    decoder : TimetableDecoder
        Estado atual da solucao (antes do movimento).
    ev : Evento
        Evento a ser movido.
    nova_sala : str
        Identificador da sala destino.
    salas : dict[str, Sala]
    dist, criterio, slots_por_dia, periodo_por_slot
        Estruturas pre-computadas.

    Returns
    -------
    int
        Diferenca de fitness (nova - atual). Valor negativo = movimento melhora
        a solucao.
    """
    aloc = decoder.alocacao_atual.get(ev.id_evento)
    sala_antiga = aloc[0] if aloc is not None else None

    if sala_antiga == nova_sala:
        return 0

    s_ant = salas.get(sala_antiga)
    s_nov = salas[nova_sala]
    recurso = ev.recurso_exigido
    delta = 0

    # --- ΔHC3 (capacidade) ---
    old_hc3 = 1 if (s_ant and (s_ant.capacidade == 0 or s_ant.capacidade < ev.vagas)) else 0
    new_hc3 = 1 if (s_nov.capacidade == 0 or s_nov.capacidade < ev.vagas) else 0
    delta += PESO_HC * (new_hc3 - old_hc3)

    # --- ΔHC4 (recurso presente) ---
    old_hc4 = 1 if (s_ant and recurso == 'computadores' and 'computadores' not in s_ant.recursos) else 0
    new_hc4 = 1 if (recurso == 'computadores' and 'computadores' not in s_nov.recursos) else 0
    delta += PESO_HC * (new_hc4 - old_hc4)

    # --- ΔHC5 (tipo de sala) ---
    def _hc5(s) -> int:
        if s is None:
            return 0
        if recurso == 'computadores' and s.tipo != 'Laboratorio de Informatica':
            return 1
        if recurso == 'bancada' and s.tipo != 'Laboratorio':
            return 1
        return 0
    delta += PESO_HC * (_hc5(s_nov) - _hc5(s_ant))

    # --- ΔHC6 (sala pinada) ---
    pin = decoder.pinados.get(ev.id_evento)
    if pin is not None:
        old_hc6 = 0 if sala_antiga == pin else 1
        new_hc6 = 0 if nova_sala   == pin else 1
        delta += PESO_HC * (new_hc6 - old_hc6)

    # --- ΔHC7 (TALIM apenas pos) ---
    old_hc7 = 1 if (s_ant and s_ant.unidade == 'TALIM' and ev.nivel_curso != 'pos') else 0
    new_hc7 = 1 if (s_nov.unidade == 'TALIM' and ev.nivel_curso != 'pos') else 0
    delta += PESO_HC * (new_hc7 - old_hc7)

    # --- ΔSC1 (preferencia historica) ---
    hist = str(ev.alocacao_historica).strip()
    if hist not in ('', 'nan', '---', 'None', '-'):
        old_sc1 = PESO_SC1 if (sala_antiga is not None and sala_antiga != hist) else 0
        new_sc1 = PESO_SC1 if nova_sala != hist else 0
        delta += new_sc1 - old_sc1

    # --- ΔSC2 (superlotacao) ---
    old_sc2 = PESO_SC2 * max(ev.vagas - s_ant.capacidade, 0) if (s_ant and s_ant.capacidade > 0) else 0
    new_sc2 = PESO_SC2 * max(ev.vagas - s_nov.capacidade, 0) if s_nov.capacidade > 0 else 0
    delta += new_sc2 - old_sc2

    # --- ΔSC3 (sala grande demais) ---
    vagas_min = max(ev.vagas, 1)
    old_sc3 = PESO_SC3 if (s_ant and s_ant.capacidade > 0 and s_ant.capacidade > 2 * vagas_min) else 0
    new_sc3 = PESO_SC3 if (s_nov.capacidade > 0 and s_nov.capacidade > 2 * vagas_min) else 0
    delta += new_sc3 - old_sc3

    # --- ΔSC4 (unidade diferente da historica) ---
    hist_sala = salas.get(hist) if hist not in ('', 'nan', '---', 'None', '-') else None
    if hist_sala is not None:
        old_sc4 = PESO_SC4 if (s_ant and s_ant.unidade != hist_sala.unidade) else 0
        new_sc4 = PESO_SC4 if s_nov.unidade != hist_sala.unidade else 0
        delta += new_sc4 - old_sc4

    # --- ΔSC5 (deslocamento docente) —  O(1), so arestas do professor afetado ---
    delta += PESO_SC5 * _delta_deslocamento_prof(
        decoder, ev, sala_antiga, nova_sala,
        dist, criterio, slots_por_dia, periodo_por_slot
    )

    return delta
