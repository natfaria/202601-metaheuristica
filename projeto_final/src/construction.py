"""Heuristica construtiva para geracao da solucao inicial de timetabling.

Implementa uma estrategia de Duas Fases para popular o ``TimetableDecoder``
com uma solucao factivel (ou quasi-factivel) a partir do zero:

Fase 1 — Pre-alocacao Fixa (Pinning)
    Eventos com ``sala_pinada`` sao alocados antes de qualquer outro, garantindo
    que HC6 seja respeitado desde o inicio. Casos em que a sala pinada esta
    bloqueada (outra disciplina ou conflito de professor) sao reportados e
    transferidos para a Fase 2, onde SO a sala pinada sera tentada novamente.

Fase 2 — Largest Enrollment First (LEF) + Best Fit
    Os eventos restantes sao ordenados de forma decrescente pelo numero maximo
    de vagas do grupo (LEF). Para cada evento, o conjunto de salas compativeis
    com capacidade, recurso exigido e tipo de ambiente (HC3, HC4, HC5) e
    filtrado, e a sala escolhida e a que deixa o menor numero de cadeiras vazias
    (Best Fit), minimizando desperdicio de capacidade.

Restricoes verificadas durante a construcao (hard constraints):
    HC1 — Sala ocupada por no maximo um evento por timeslot.
    HC2 — Professor sem conflito de agrupador no mesmo timeslot.
    HC3 — Capacidade suficiente.
    HC4 — Recurso exigido disponivel.
    HC5 — Tipo de ambiente compativel.
    HC6 — Sala fixa para eventos pinados.

Functions
---------
construir_solucao_inicial
    Ponto de entrada principal. Retorna o decoder populado e um relatorio
    com os eventos que nao conseguiram alocacao.
_sala_compativel
    Predicado interno que verifica HC3, HC4 e HC5 para um par (evento, sala).
"""

from collections import defaultdict


# ---------------------------------------------------------------------------
# Predicado de compatibilidade (HC3 + HC4 + HC5)
# ---------------------------------------------------------------------------

def _sala_compativel(evento, sala) -> bool:
    """Retorna True se a sala atende as restricoes hard de capacidade e recurso.

    Verifica:
    - HC3: ``sala.capacidade >= evento.vagas`` (sala nao bloqueada).
    - HC4: recurso exigido presente em ``sala.recursos`` (para computadores).
    - HC5: tipo de sala compativel com o recurso:
        - ``computadores`` → ``sala.tipo == 'Laboratorio de Informatica'``
        - ``bancada``      → ``sala.tipo == 'Laboratorio'``
        - ``nenhum``       → qualquer tipo de sala e aceito.

    Parameters
    ----------
    evento : Evento
    sala : Sala

    Returns
    -------
    bool
    """
    # HC3 — capacidade minima; capacidade 0 = sala bloqueada
    if sala.capacidade == 0 or sala.capacidade < evento.vagas:
        return False

    recurso = evento.recurso_exigido

    if recurso == 'computadores':
        # HC4 — recurso presente
        if 'computadores' not in sala.recursos:
            return False
        # HC5 — tipo correto (sala teorica pode ter computadores do professor,
        # mas nao oferece estacoes para alunos)
        if sala.tipo != 'Laboratorio de Informatica':
            return False

    elif recurso == 'bancada':
        # HC5 — laboratorio especializado; bancada nao consta em sala.recursos
        if sala.tipo != 'Laboratorio':
            return False

    return True


def _sala_compativel_sem_hc5(evento, sala) -> bool:
    """Predicado de fallback: verifica apenas HC3 e HC4, ignorando HC5 (tipo).

    Usado quando nao ha nenhuma sala que satisfaca completamente HC5 para o
    recurso exigido — caso estrutural do inventario onde labs especializados
    nao tem capacidade suficiente (ex: bancada com vagas > cap de todos os labs).
    A violacao de HC5 e aceita pela construcao e penalizada pelo objetivo.
    """
    if sala.capacidade == 0 or sala.capacidade < evento.vagas:
        return False
    if evento.recurso_exigido == 'computadores' and 'computadores' not in sala.recursos:
        return False
    return True


# ---------------------------------------------------------------------------
# Construcao da solucao inicial
# ---------------------------------------------------------------------------

def construir_solucao_inicial(decoder, eventos: list, salas: dict) -> dict:
    """Gera uma solucao inicial pelo metodo de Duas Fases (Pinning + LEF/Best-Fit).

    Parameters
    ----------
    decoder : TimetableDecoder
        Instancia do decoder ja inicializada (sem alocacoes previas).
    eventos : list of Evento
        Lista completa de eventos da instancia.
    salas : dict[str, Sala]
        Inventario de salas indexado por ``id_sala``.

    Returns
    -------
    dict
        Relatorio de construcao com as chaves:
        ``alocados``         — numero de eventos alocados com sucesso.
        ``nao_alocados``     — lista de dicts ``{id_evento, disciplina, motivo}``.
        ``grupos_parciais``  — lista de agrupadores com alocacao incompleta.

    Notes
    -----
    Restricoes verificadas em tempo de construcao:
    HC1 (unicidade de sala/slot), HC2 (conflito docente), HC3 (capacidade),
    HC4 (recurso), HC5 (tipo), HC6 (sala pinada).

    Eventos pinados cujas salas estejam bloqueadas no momento da Fase 1 sao
    re-tentados na Fase 2 EXCLUSIVAMENTE na sala pinada. Se ainda assim falharem,
    sao reportados como nao-alocados com motivo ``'pinada_conflito'``.
    """
    eventos_alocados: set  = set()
    nao_alocados:     list = []
    grupos_parciais:  list = []

    # -----------------------------------------------------------------------
    # Helpers internos
    # -----------------------------------------------------------------------

    def _slot_livre(id_sala: str, id_temporal: str) -> bool:
        """Retorna True se a sala esta vazia naquele timeslot (HC1)."""
        return decoder.matriz_alocacao[id_sala][id_temporal] is None

    def _professor_livre(professor: str, id_temporal: str, id_agrupador: str) -> bool:
        """Retorna True se nao ha conflito de agrupador (HC2).

        Permite que o mesmo agrupador ocupe o slot (eventos simultaneos do
        mesmo grupo em salas distintas).
        """
        if professor not in decoder.matriz_professores:
            return True  # professor sem rastreamento (ex: 'A Definir')
        ocupado = decoder.matriz_professores[professor][id_temporal]
        return ocupado is None or ocupado == str(id_agrupador)

    def _alocar(evento, id_sala: str) -> None:
        """Chama decoder.alocar_evento e registra em eventos_alocados."""
        id_temporal = f"{evento.dia}_{evento.horario}"
        decoder.alocar_evento(
            evento.id_evento,
            id_sala,
            id_temporal,
            evento.professor,
            evento.id_agrupador,
        )
        eventos_alocados.add(evento.id_evento)

    # -----------------------------------------------------------------------
    # FASE 1 — Pre-alocacao de eventos com sala_pinada (HC6)
    # -----------------------------------------------------------------------
    pinados_pendentes: list = []  # pinados que falharam na Fase 1

    for ev in eventos:
        if ev.sala_pinada is None:
            continue

        id_temporal = f"{ev.dia}_{ev.horario}"
        sala_pin    = ev.sala_pinada

        # Sala pinada pode nao estar no inventario (ex: sala bloqueada retirada)
        if sala_pin not in salas:
            nao_alocados.append({
                'id_evento':  ev.id_evento,
                'disciplina': ev.disciplina,
                'motivo':     f"pinada_ausente (sala '{sala_pin}' nao esta no inventario)",
            })
            continue

        sala_ok   = _slot_livre(sala_pin, id_temporal)
        prof_ok   = _professor_livre(ev.professor, id_temporal, ev.id_agrupador)

        if sala_ok and prof_ok:
            _alocar(ev, sala_pin)
        else:
            # Guardado para re-tentativa exclusiva na Fase 2
            motivo = []
            if not sala_ok:
                motivo.append('sala_ocupada')
            if not prof_ok:
                motivo.append('conflito_professor')
            pinados_pendentes.append((ev, '+'.join(motivo)))

    # -----------------------------------------------------------------------
    # FASE 2 — LEF + Best Fit para eventos nao alocados
    # -----------------------------------------------------------------------

    # 2a. Separa eventos restantes (nao pinados + pinados com falha na Fase 1)
    eventos_restantes = [ev for ev in eventos if ev.id_evento not in eventos_alocados]

    # Inclui pinados pendentes na lista geral (serao tratados com restricao extra)
    pinados_ids = {ev.id_evento for ev, _ in pinados_pendentes}

    # 2b. Agrupa por id_agrupador e ordena decrescente por max(vagas) do grupo
    grupos: dict = defaultdict(list)
    for ev in eventos_restantes:
        grupos[ev.id_agrupador].append(ev)

    grupos_ordenados = sorted(
        grupos.items(),
        key=lambda item: max(ev.vagas for ev in item[1]),
        reverse=True,
    )

    # 2c. Aloca evento a evento dentro de cada grupo
    for id_agrupador, evs_grupo in grupos_ordenados:
        alocados_no_grupo = 0

        for ev in evs_grupo:
            id_temporal = f"{ev.dia}_{ev.horario}"

            # --- Candidatas: todas as salas no inventario ---
            if ev.id_evento in pinados_ids:
                # Evento pinado com falha na Fase 1: tenta EXCLUSIVAMENTE a sala pinada
                candidatas = [salas[ev.sala_pinada]] if ev.sala_pinada in salas else []
                motivo_base = 'pinada_conflito'
            else:
                candidatas = list(salas.values())
                motivo_base = 'sem_sala_compativel'

            # --- Filtragem (HC1, HC2, HC3, HC4, HC5) ---
            compativeis = []
            for sala in candidatas:
                if not _sala_compativel(ev, sala):
                    continue
                if not _slot_livre(sala.id_sala, id_temporal):
                    continue
                if not _professor_livre(ev.professor, id_temporal, id_agrupador):
                    continue
                compativeis.append(sala)

            if not compativeis and ev.id_evento not in pinados_ids:
                # Fallback: sem sala que satisfaz HC5; tenta ignorar tipo de ambiente
                # (violacao soft aceita pela construcao, penalizada no objetivo).
                for sala in salas.values():
                    if not _sala_compativel_sem_hc5(ev, sala):
                        continue
                    if not _slot_livre(sala.id_sala, id_temporal):
                        continue
                    if not _professor_livre(ev.professor, id_temporal, id_agrupador):
                        continue
                    compativeis.append(sala)

            if not compativeis:
                nao_alocados.append({
                    'id_evento':  ev.id_evento,
                    'disciplina': ev.disciplina,
                    'motivo':     motivo_base,
                })
                continue

            # --- Best Fit: menor folga de capacidade ---
            melhor = min(compativeis, key=lambda s: s.capacidade - ev.vagas)
            _alocar(ev, melhor.id_sala)
            alocados_no_grupo += 1

        # Detecta grupos parcialmente alocados (multi-sala no mesmo slot)
        evs_mesmo_slot = [
            ev for ev in evs_grupo
            if len({(e.dia, e.horario) for e in evs_grupo}) == 1
        ]
        if len(evs_mesmo_slot) > 1 and alocados_no_grupo < len(evs_grupo):
            grupos_parciais.append(id_agrupador)

    # -----------------------------------------------------------------------
    # Relatorio final
    # -----------------------------------------------------------------------
    total_alocados = len(eventos_alocados)

    if nao_alocados:
        print(f"\n[construction] ⚠ {len(nao_alocados)} evento(s) sem alocacao:")
        for item in nao_alocados:
            print(f"    ev={item['id_evento']:>4}  {item['disciplina'][:50]:<50}  [{item['motivo']}]")

    if grupos_parciais:
        print(f"\n[construction] ⚠ {len(grupos_parciais)} grupo(s) com alocacao parcial "
              f"(salas simultaneas): agrupadores {grupos_parciais}")

    print(f"\n[construction] ✔ {total_alocados}/{len(eventos)} eventos alocados "
          f"({len(nao_alocados)} sem sala).")

    return {
        'alocados':        total_alocados,
        'nao_alocados':    nao_alocados,
        'grupos_parciais': grupos_parciais,
    }
