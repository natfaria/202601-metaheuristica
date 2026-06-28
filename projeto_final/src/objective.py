"""Funcao objetivo para o problema de timetabling (UCTP).

Avalia uma solucao candidata representada por um ``TimetableDecoder`` e
devolve a contagem de violacoes hard (penalidade infinita) e o custo soft
(minimizado). A estrutura segue a decomposicao HC1-HC6 e SC1-SC4 descrita na
documentacao do projeto.

Restricoes Hard (HC) — Ordenadas por severidade:
    HC0 — Evento não alocado (CRÍTICO: 100_000).
    HC1 — Cada evento em no máximo uma sala por timeslot (GRAVE: 50_000).
    HC2 — Tipo de sala compatível com o recurso (MÉDIO: 5_000).
    HC3 — Evento pinado na sala obrigatória (MÉDIO: 4_000).
    HC4 — Capacidade da sala suficiente (BAIXO: 1_000).
    HC5 — Recursos da sala atendem ao exigido (BAIXO: 500).
    HC6 — TALIM apenas pós-graduação (MÍNIMO: 100).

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
from constraints import (
    validar_hc1, validar_hc2, validar_hc3, validar_hc4, validar_hc5,
    validar_hc6, esta_em_sala_obrigatoria_correta,
    calcular_sc1, calcular_sc2, calcular_sc3, calcular_sc4, calcular_sc6,
    PESO_SC1, PESO_SC2, PESO_SC3, PESO_SC4, PESO_SC5, PESO_SC6,
    # Hierarquia: HC0 (100K) > HC1 (50K) > HC2 (25K) > HC6 (20K) > HC3 (5K) > HC4 (1K) > HC5 (500)
    PESO_HC0, PESO_HC_HC1, PESO_HC_HC2, PESO_HC_HC3, 
    PESO_HC_HC4, PESO_HC_HC5, PESO_HC_HC6
)

# ---------------------------------------------------------------------------
# Constantes de penalidade (compatibilidade)
# ---------------------------------------------------------------------------
FALLBACK_DIST = 1000   # distancia usada quando par nao esta no dicionario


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
    """Avalia uma solucao candidata e retorna violacoes ponderadas e custo soft.

    HIERARQUIA DE HARD CONSTRAINTS (severidade decrescente: HC0 >> HC6):
    0. HC0 — Evento não alocado (CRÍTICO: 100_000)
    1. HC1 — Sala ≤1 evento/slot (GRAVE: 50_000)
    2. HC2 — Tipo sala compatível (MÉDIO: 5_000)
    3. HC3 — Evento pinado na sala fixa (MÉDIO: 4_000)
    4. HC4 — Capacidade suficiente (BAIXO: 1_000)
    5. HC5 — Recursos exigidos (BAIXO: 500)
    6. HC6 — TALIM pós (MÍNIMO: 100)

    Parameters
    ----------
    decoder : TimetableDecoder
    eventos : list of Evento
    salas : dict[str, Sala]
    dist : dict[tuple[str, str], int]
    criterio : dict[str, dict]
    slots_por_dia : dict[str, list[str]]
    periodo_por_slot : dict[str, str]

    Returns
    -------
    violacoes_hard : int
        Soma ponderada de todas as violações hard (HC0-HC7).
    custo_soft : int
        Soma ponderada de violações soft (SC1-SC6).
    """
    violacoes_hard = 0
    custo_soft     = 0

    # Indice rapido: id_evento -> Evento
    ev_por_id = {e.id_evento: e for e in eventos}

    # ------------------------------------------------------------------
    # HC0 — Eventos não alocados (CRÍTICO)
    # ------------------------------------------------------------------
    for id_evento, alocacao in decoder.alocacao_atual.items():
        if alocacao is None:
            violacoes_hard += PESO_HC0

    # ------------------------------------------------------------------
    # HC1 — Sala ocupada por no máximo um evento por timeslot (GRAVE)
    # ------------------------------------------------------------------
    violacoes_hard += PESO_HC_HC1 * validar_hc1(decoder)

    # ------------------------------------------------------------------
    # HC2-HC6 + SC1-SC6 — por evento alocado
    # Aplicar pesos diferenciados para cada HC
    # ------------------------------------------------------------------
    for id_evento, alocacao in decoder.alocacao_atual.items():
        if alocacao is None:
            # Já contado em HC0
            continue

        id_sala, _ = alocacao
        sala = salas.get(id_sala)
        ev   = ev_por_id.get(id_evento)
        
        if sala is None or ev is None:
            continue

        # HC2 — Sala obrigatória: evento na sala correta (GRAVE: 25_000)
        violacoes_hard += PESO_HC_HC2 * validar_hc2(ev, sala)

        # Se evento está em sua sala_obrigatória correta, isentar de HC3/HC4/HC5
        em_sala_obrigatoria = esta_em_sala_obrigatoria_correta(ev, id_sala, salas)
        
        if not em_sala_obrigatoria:
            # HC3 — Tipo de sala compatível (MÉDIO: 5_000)
            violacoes_hard += PESO_HC_HC3 * validar_hc3(ev, sala)

            # HC4 — Capacidade (BAIXO: 1_000)
            violacoes_hard += PESO_HC_HC4 * validar_hc4(ev, sala)

            # HC5 — Recursos exigidos (BAIXO: 500)
            violacoes_hard += PESO_HC_HC5 * validar_hc5(ev, sala)

        # HC6 — TALIM apenas pós (SEMPRE VERIFICADO, 20_000)
        violacoes_hard += PESO_HC_HC6 * validar_hc6(ev, sala)

        # SC1 — Preferência histórica
        custo_soft += calcular_sc1(ev, id_sala, salas)

        # SC2 — Superlotação (vagas > capacidade)
        custo_soft += calcular_sc2(ev, sala)

        # SC3 — Sala grande demais (capacidade > 2 * vagas)
        custo_soft += calcular_sc3(ev, sala)

        # SC4 — Unidade diferente da histórica
        custo_soft += calcular_sc4(ev, id_sala, salas)

        # SC6 — Preferência de salas preferenciais para ECOMP
        custo_soft += calcular_sc6(ev, id_sala)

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

    # --- ΔSC6 (preferência de salas preferenciais para ECOMP) ---
    # SC6 só penaliza se evento tem grupo_especifico == 'ecomp'
    # SC6 = 0 se sala é uma dos labs preferenciais [401, 402, 406]
    # SC6 = PESO_SC6 caso contrário (fallback para 403-407, com penalidade)
    grupo = getattr(ev, 'grupo_especifico', '')
    if grupo == 'ecomp':
        labs_preferenciais = ['401', '402', '406']
        old_sc6 = PESO_SC6 if (sala_antiga is not None and str(sala_antiga) not in labs_preferenciais) else 0
        new_sc6 = PESO_SC6 if str(nova_sala) not in labs_preferenciais else 0
        delta += new_sc6 - old_sc6

    # --- ΔSC5 (deslocamento docente) —  O(1), so arestas do professor afetado ---
    delta += PESO_SC5 * _delta_deslocamento_prof(
        decoder, ev, sala_antiga, nova_sala,
        dist, criterio, slots_por_dia, periodo_por_slot
    )

    return delta
