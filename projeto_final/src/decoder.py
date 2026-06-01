"""Estruturas de decodificacao para o problema de timetabling.

O decoder encapsula a representacao de uma solucao candidata por meio de uma
matriz principal de alocacao sala-tempo e estruturas auxiliares de ocupacao por
professor e por grupo de eventos. Essas estruturas servem de base para
verificacao de factibilidade, funcao objetivo e operadores de busca local da
meta-heuristica.

Classes
-------
TimetableDecoder
    Representacao interna da matriz de alocacao e de seus vetores auxiliares.
"""

class TimetableDecoder:
    """Representa a estrutura de solucao para uma instancia de horarios.

    Parameters
    ----------
    salas : dict
        Dicionario de salas carregadas, indexado por identificador.
    horarios : list
        Lista de objetos ``Horario`` que definem os timeslots disponiveis.
    eventos : list
        Lista de eventos academicos que alimenta estruturas auxiliares.

    Attributes
    ----------
    lista_ids_salas : list of str
        Eixo das salas da matriz de alocacao.
    lista_ids_tempos : list of str
        Eixo temporal discretizado da matriz de alocacao.
    professores : list of str
        Professores distintos extraidos dos eventos validos.
    grupos : dict
        Indice de grupos: ``{id_agrupador: [id_evento, ...]}``.
        Garante que o operador de vizinhanca mova todos os eventos de um
        grupo de forma atomica em O(1).
    alocacao_atual : dict
        Localizacao corrente de cada evento: ``{id_evento: (id_sala, id_temporal) | None}``.
        Permite desalocar sem varrer a matriz_alocacao inteira.
    matriz_alocacao : dict
        Matriz principal ``Sala x Tempo``: ``{id_sala: {id_temporal: id_evento | None}}``.
    matriz_professores : dict
        Matriz auxiliar ``Professor x Tempo``: ``{professor: {id_temporal: id_agrupador | None}}``.
        Armazena o id_agrupador (nao a sala) para que HC2 seja O(1):
        conflito real ocorre apenas quando dois agrupadores distintos ocupam
        o mesmo slot do mesmo professor.
    matriz_prof_sala : dict
        Matriz auxiliar ``Professor x Tempo``: ``{professor: {id_temporal: id_sala | None}}``.
        Registra qual sala o professor esta em cada timeslot. Permite que a
        funcao objetivo calcule o custo de deslocamento docente em O(1) sem
        precisar varrer ``alocacao_atual`` a cada avaliacao.
    """
    def __init__(self, salas: dict, horarios: list, eventos: list):
        self.lista_ids_salas = list(salas.keys())
        self.lista_ids_tempos = [h.id_temporal for h in horarios]

        # Professores únicos excluindo marcadores de ausência
        self.professores = list(set(
            e.professor for e in eventos if e.professor not in ('---', 'A Definir', '', 'nan')
        ))

        # Índice de grupos: id_agrupador → lista de id_evento do grupo
        self.grupos = {}
        for e in eventos:
            self.grupos.setdefault(str(e.id_agrupador), []).append(e.id_evento)

        # Localização corrente de cada evento (None = não alocado)
        self.alocacao_atual = {e.id_evento: None for e in eventos}

        # Salas fixas: {id_evento: id_sala} para eventos com pinning (HC6)
        self.pinados = {e.id_evento: e.sala_pinada for e in eventos if e.sala_pinada}

        # Matriz principal S x T
        self.matriz_alocacao = {
            s: {t: None for t in self.lista_ids_tempos}
            for s in self.lista_ids_salas
        }

        # Matriz auxiliar P x T — armazena id_agrupador (str), não id_sala
        self.matriz_professores = {
            p: {t: None for t in self.lista_ids_tempos}
            for p in self.professores
        }

        # Matriz auxiliar P x T — armazena id_sala para custo de deslocamento
        self.matriz_prof_sala = {
            p: {t: None for t in self.lista_ids_tempos}
            for p in self.professores
        }

    def alocar_evento(self, id_evento: int, id_sala: str, id_temporal: str,
                      professor: str, id_agrupador: str):
        """Atualiza a matriz de alocacao e a ocupacao docente.

        Garante que nunca haja dois eventos marcados como alocados no mesmo sala/slot.
        Se já houver um evento alocado no slot, ele é desalocado automaticamente.

        Multiplos eventos do mesmo ``id_agrupador`` podem ocupar o mesmo
        ``id_temporal`` (ex: disciplina que usa sala teorica e laboratorio
        simultaneamente). Nesses casos, ``matriz_professores`` recebe o mesmo
        valor e nao ha sobrescrita semantica indevida.

        Parameters
        ----------
        id_evento : int
            Identificador do evento a ser marcado na matriz principal.
        id_sala : str
            Sala escolhida para a alocacao.
        id_temporal : str
            Slot temporal no formato canonico do decoder.
        professor : str
            Professor associado ao evento, usado na matriz auxiliar.
        id_agrupador : str
            Identificador do grupo ao qual o evento pertence.

        Returns
        -------
        None
        """
        # Se já houver um evento alocado neste slot, desaloca-o primeiro
        ocupante_anterior = self.matriz_alocacao[id_sala][id_temporal]
        if ocupante_anterior is not None and ocupante_anterior != id_evento:
            # Descobre info do ocupante anterior para desalocar corretamente
            # Procura o professor e agrupador do ocupante anterior
            for ev_id, pos in self.alocacao_atual.items():
                if ev_id == ocupante_anterior and pos is not None:
                    # Encontrou o evento ocupante
                    # Para desalocar, precisamos do professor e agrupador
                    # Assumimos que eventos não mudam de professor/agrupador
                    # durante a execução
                    # (Se necessário, pode-se passar eventos como argumento)
                    # Aqui, desalocamos de forma segura:
                    # (Se não encontrar, desaloca só na matriz principal)
                    try:
                        from inspect import isclass
                        # Se self.eventos existe, usa para buscar info
                        eventos = getattr(self, 'eventos', None)
                        if eventos:
                            ev_ant = next(e for e in eventos if e.id_evento == ocupante_anterior)
                            self.desalocar_evento(ocupante_anterior, ev_ant.professor, str(ev_ant.id_agrupador))
                        else:
                            # Fallback: desaloca só na matriz principal
                            self.matriz_alocacao[id_sala][id_temporal] = None
                            self.alocacao_atual[ocupante_anterior] = None
                    except Exception:
                        # Fallback: desaloca só na matriz principal
                        self.matriz_alocacao[id_sala][id_temporal] = None
                        self.alocacao_atual[ocupante_anterior] = None
                    break

        self.matriz_alocacao[id_sala][id_temporal] = id_evento
        self.alocacao_atual[id_evento] = (id_sala, id_temporal)

        if professor in self.matriz_professores:
            # Armazena o agrupador: múltiplos eventos do mesmo grupo escrevem
            # o mesmo valor, sem sobrescrita semântica.
            self.matriz_professores[professor][id_temporal] = str(id_agrupador)
            # Registra a sala para custo de deslocamento (última sala vence em
            # grupos multi-sala, mas o custo de deslocamento usa apenas uma).
            self.matriz_prof_sala[professor][id_temporal] = id_sala

    def desalocar_evento(self, id_evento: int, professor: str, id_agrupador: str):
        """Remove um evento das matrizes de forma segura para grupos multi-sala.

        O slot docente so e liberado quando nenhum outro evento do mesmo grupo
        ainda ocupa o mesmo timeslot, preservando a ocupacao do professor
        para os irmaos do grupo que permanecem alocados.

        Parameters
        ----------
        id_evento : int
            Evento a ser removido.
        professor : str
            Professor do evento, usado para atualizar a matriz auxiliar.
        id_agrupador : str
            Grupo do evento, necessario para verificar irmaos no mesmo slot.

        Returns
        -------
        None
        """
        pos = self.alocacao_atual.get(id_evento)
        if pos is None:
            return  # Evento já não estava alocado

        id_sala, id_temporal = pos
        self.matriz_alocacao[id_sala][id_temporal] = None
        self.alocacao_atual[id_evento] = None

        # Libera o slot docente apenas se nenhum irmão do grupo ainda está
        # neste mesmo timeslot. O grupo tem no máximo 3 eventos → O(1) na prática.
        irmaos = self.grupos.get(str(id_agrupador), [])
        grupo_ainda_no_slot = any(
            self.alocacao_atual.get(ev_id) is not None
            and self.alocacao_atual[ev_id][1] == id_temporal
            for ev_id in irmaos
            if ev_id != id_evento
        )
        if not grupo_ainda_no_slot:
            if professor in self.matriz_professores:
                self.matriz_professores[professor][id_temporal] = None
                self.matriz_prof_sala[professor][id_temporal] = None