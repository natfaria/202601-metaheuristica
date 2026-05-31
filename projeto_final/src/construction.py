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
    HC7 — TALIM aceita apenas disciplinas de pos-graduacao.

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

    # HC7 — TALIM recebe apenas disciplinas de pos
    if sala.unidade == 'TALIM' and evento.nivel_curso != 'pos':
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
    
    elif recurso == 'teorica':
        # HC5 — eventos teóricos de disciplinas divididas (ex: Bioquímica)
        # devem ser alocados apenas em salas teóricas, nunca em laboratórios.
        # Isso garante sincronismo: aula prática no lab, teórica na sala.
        if sala.tipo != 'Teorica':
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
    if sala.unidade == 'TALIM' and evento.nivel_curso != 'pos':
        return False
    if evento.recurso_exigido == 'computadores' and 'computadores' not in sala.recursos:
        return False
    return True


# ---------------------------------------------------------------------------
# Construcao da solucao inicial
# ---------------------------------------------------------------------------

def construir_solucao_inicial(decoder, eventos: list, salas: dict) -> dict:
   
    """Gera uma solucao inicial pela heuristica de Pinning + Agrupamento por Slot + LEF.

    **Heuristica em 5 passos:**
    
    1. Alocar disciplinas com sala pinada (HC6 — sala fixa)
    2. Agrupar disciplinas/turmas restantes por (dia, horario)
    3. Ordenar eventos de cada slot por quantidade de alunos (LEF — Largest Enrollment First)
    4. Alocar salas disponíveis seguindo (HC1-HC5)
    5. Registrar motivo detalhado de falha para eventos não alocados (código HC e explicação)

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
        - ``alocados``: numero de eventos alocados com sucesso
        - ``nao_alocados``: lista de dicts ``{id_evento, disciplina, motivo, codigo_hc}``
        - ``grupos_parciais``: lista de agrupadores com alocacao incompleta

    Notes
    -----
    Restricoes verificadas em tempo de construcao:
    - HC1: Sala ocupada por no máximo um evento por timeslot
    - HC2: Professor sem conflito de agrupador no mesmo timeslot
    - HC3: Capacidade suficiente
    - HC4: Recurso exigido disponível
    - HC5: Tipo de ambiente compatível
    - HC6: Sala fixa para eventos pinados
    """
    
    # Checagem defensiva: garantir que salas é dict
    if not isinstance(salas, dict):
        raise TypeError(f"O argumento 'salas' deve ser um dicionário, mas veio {type(salas)}. Verifique a chamada de construir_solucao_inicial.")
    
    eventos_alocados: set  = set()
    nao_alocados:     list = []
    grupos_parciais:  list = []

    # -----------------------------------------------------------------------
    # FASE 1 — Pre-alocacao de eventos com sala_pinada (HC6)
    # -----------------------------------------------------------------------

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
                'motivo':     f"Sala pinada não existe no inventário",
                'codigo_hc':  "HC6",
                'dia':        ev.dia,
                'horario':    ev.horario,
                'vagas':      ev.vagas,
            })
            continue

        # HC1 — verificar se slot está livre
        slot_livre = id_temporal in decoder.matriz_alocacao[sala_pin] and decoder.matriz_alocacao[sala_pin][id_temporal] is None
        
        # HC2 — verificar se professor está livre
        prof_livre = True
        if ev.professor in decoder.matriz_professores:
            ocupado = decoder.matriz_professores[ev.professor][id_temporal]
            prof_livre = ocupado is None or ocupado == str(ev.id_agrupador)

        if slot_livre and prof_livre:
            # Alocação bem-sucedida
            decoder.alocar_evento(
                ev.id_evento,
                sala_pin,
                id_temporal,
                ev.professor,
                ev.id_agrupador,
            )
            eventos_alocados.add(ev.id_evento)
        else:
            # Falha em Fase 1 — registrar motivo
            motivos = []
            if not slot_livre:
                motivos.append("HC1 — sala pinada ocupada neste timeslot")
            if not prof_livre:
                motivos.append("HC2 — conflito de professor no timeslot")
            nao_alocados.append({
                'id_evento':  ev.id_evento,
                'disciplina': ev.disciplina,
                'motivo':     " | ".join(motivos),
                'codigo_hc':  "HC1/HC2",
                'dia':        ev.dia,
                'horario':    ev.horario,
                'vagas':      ev.vagas,
            })

    # -----------------------------------------------------------------------
    # FASE 2 — Agrupamento por Slot + LEF + Best Fit
    # -----------------------------------------------------------------------

    # 2a. Eventos restantes (não alocados na Fase 1)
    eventos_restantes = [ev for ev in eventos if ev.id_evento not in eventos_alocados]

    # 2b. Agrupar eventos por (dia, horario) — "timeslot"
    slots: dict = defaultdict(list)  # {(dia, horario): [evento1, evento2, ...]}
    for ev in eventos_restantes:
        slot_key = (ev.dia, ev.horario)
        slots[slot_key].append(ev)

    # 2c. Ordenar slots por ordem de dias/horários, mas processar eventos dentro 
    #     de cada slot em ordem LEF (maior quantidade de vagas primeiro)
    slots_ordenados = sorted(slots.items(), key=lambda x: x[0])  # (seg, 08:00), (seg, 09:30), ...

    # 2d. Para cada slot, processar eventos em ordem LEF
    for slot_key, evs_slot in slots_ordenados:
        dia, horario = slot_key
        id_temporal = f"{dia}_{horario}"

        # Ordenar eventos do slot por LEF (maior vagas primeiro)
        evs_ordenados_lef = sorted(evs_slot, key=lambda e: e.vagas, reverse=True)

        alocados_no_slot = 0

        for ev in evs_ordenados_lef:
            # --- Candidatas: todas as salas no inventario ---
            candidatas = list(salas.values())
            motivo_base = None

            # --- Filtragem (HC1, HC2, HC3, HC4, HC5) e diagnostico ---
            compativeis = []
            razoes_falha = []  # Para diagnostico detalhado

            for sala in candidatas:
                falhas = []

                # HC3 — capacidade
                if sala.capacidade == 0 or sala.capacidade < ev.vagas:
                    falhas.append('HC3_capacidade')
                    continue

                # HC7 — TALIM apenas para pos
                if sala.unidade == 'TALIM' and ev.nivel_curso != 'pos':
                    falhas.append('HC7_talim_apenas_pos')
                    continue

                # HC4/HC5 — recurso e tipo
                if not _sala_compativel(ev, sala):
                    if ev.recurso_exigido == 'computadores':
                        if 'computadores' not in sala.recursos:
                            falhas.append('HC4_recurso_computadores')
                        elif sala.tipo != 'Laboratorio de Informatica':
                            falhas.append('HC5_tipo_computadores')
                    elif ev.recurso_exigido == 'bancada':
                        if sala.tipo != 'Laboratorio':
                            falhas.append('HC5_tipo_bancada')
                    continue

                # HC1 — slot livre
                if not (id_temporal in decoder.matriz_alocacao[sala.id_sala] and 
                        decoder.matriz_alocacao[sala.id_sala][id_temporal] is None):
                    falhas.append('HC1_sala_ocupada')
                    continue

                # HC2 — professor sem conflito
                prof_livre = True
                if ev.professor in decoder.matriz_professores:
                    ocupado = decoder.matriz_professores[ev.professor][id_temporal]
                    prof_livre = ocupado is None or ocupado == str(ev.id_agrupador)
                if not prof_livre:
                    falhas.append('HC2_conflito_professor')
                    continue

                # Todas as restrições passaram
                compativeis.append(sala)

            if not compativeis:
                # Fallback: sem sala que satisfaz HC5; tenta ignorar tipo de ambiente
                for sala in salas.values():
                    if not _sala_compativel_sem_hc5(ev, sala):
                        continue
                    if not (id_temporal in decoder.matriz_alocacao[sala.id_sala] and 
                            decoder.matriz_alocacao[sala.id_sala][id_temporal] is None):
                        continue
                    if ev.professor in decoder.matriz_professores:
                        ocupado = decoder.matriz_professores[ev.professor][id_temporal]
                        if ocupado is not None and ocupado != str(ev.id_agrupador):
                            continue
                    compativeis.append(sala)

            if not compativeis:
                # Diagnóstico detalhado: contar quantas salas falham por HC1 e quantas por HC2
                salas_hc1 = 0  # salas ocupadas
                salas_hc2 = 0  # conflito de professor
                salas_livres = []
                for sala in salas.values():
                    # Checa se sala é compatível (HC3, HC4, HC5, HC7)
                    if not _sala_compativel(ev, sala):
                        continue
                    if not (id_temporal in decoder.matriz_alocacao[sala.id_sala] and 
                            decoder.matriz_alocacao[sala.id_sala][id_temporal] is None):
                        salas_hc1 += 1
                        continue
                    # Checa HC2
                    prof_livre = True
                    if ev.professor in decoder.matriz_professores:
                        ocupado = decoder.matriz_professores[ev.professor][id_temporal]
                        prof_livre = ocupado is None or ocupado == str(ev.id_agrupador)
                    if not prof_livre:
                        salas_hc2 += 1
                        continue
                    # Se chegou aqui, sala seria livre para o evento
                    salas_livres.append(sala.id_sala)

                if not any(s.capacidade >= ev.vagas for s in salas.values()):
                    motivo = "sem_sala_com_capacidade_suficiente"
                    codigo = "HC3"
                elif ev.nivel_curso != 'pos' and not any(
                    s.unidade != 'TALIM' and s.capacidade >= ev.vagas for s in salas.values()
                ):
                    motivo = "talim_apenas_pos_sem_alternativa_no_pq"
                    codigo = "HC7"
                elif not any(_sala_compativel(ev, s) for s in salas.values()):
                    motivo = "nenhuma_sala_atende_hc4_hc5"
                    codigo = "HC4/HC5"
                elif salas_hc1 > 0 or salas_hc2 > 0:
                    detalhes = []
                    if salas_hc1 > 0:
                        detalhes.append(f"HC1: {salas_hc1} sala(s) ocupada(s)")
                    if salas_hc2 > 0:
                        detalhes.append(f"HC2: {salas_hc2} sala(s) com conflito de professor")
                    if salas_livres:
                        detalhes.append(f"Salas livres mas não selecionadas: {', '.join(salas_livres)}")
                    motivo = ", ".join(detalhes)
                    if salas_hc1 > 0 and salas_hc2 > 0:
                        codigo = "HC1/HC2"
                    elif salas_hc1 > 0:
                        codigo = "HC1"
                    else:
                        codigo = "HC2"
                else:
                    motivo = "todas_salas_ocupadas_ou_prof_conflito"
                    codigo = "HC1/HC2"

                nao_alocados.append({
                    'id_evento':  ev.id_evento,
                    'disciplina': ev.disciplina,
                    'motivo':     motivo,
                    'codigo_hc':  codigo,
                    'dia':        dia,
                    'horario':    horario,
                    'vagas':      ev.vagas,
                })
                continue

            # --- Best Fit: menor folga de capacidade ---
            melhor = min(compativeis, key=lambda s: s.capacidade - ev.vagas)
            decoder.alocar_evento(
                ev.id_evento,
                melhor.id_sala,
                id_temporal,
                ev.professor,
                ev.id_agrupador,
            )
            eventos_alocados.add(ev.id_evento)
            alocados_no_slot += 1

        # Detecta grupos parcialmente alocados (múltiplas disciplinas no mesmo slot)
        if len(evs_ordenados_lef) > 1 and alocados_no_slot < len(evs_slot):
            # Registrar agrupadores não totalmente alocados neste slot
            for ev in evs_slot:
                if ev.id_evento not in eventos_alocados:
                    agr_id = ev.id_agrupador
                    if agr_id not in grupos_parciais:
                        grupos_parciais.append(agr_id)

    # -----------------------------------------------------------------------
    # Relatorio final
    # -----------------------------------------------------------------------
    total_alocados = len(eventos_alocados)

    if nao_alocados:
        print(f"\n[construction] ⚠ {len(nao_alocados)} evento(s) sem alocacao:")
        for item in nao_alocados:
            codigo = item.get('codigo_hc', '?')
            motivo = item.get('motivo', '?')
            dia = item.get('dia', '?')
            horario = item.get('horario', '?')
            vagas = item.get('vagas', '?')
            print(f"    ev={item['id_evento']:>4} [{codigo}] {dia} {horario:>5} | {vagas:>3} vagas | {motivo}")
            print(f"                     {item['disciplina'][:60]}")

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
