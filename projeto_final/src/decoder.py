"""Estruturas de decodificacao para o problema de timetabling.

O decoder encapsula a representacao de uma solucao candidata por meio de uma
matriz principal de alocacao sala-tempo e uma estrutura auxiliar de ocupacao por
professor. Essas estruturas servem de base para verificacao de factibilidade,
funcao objetivo e operadores de busca local da meta-heuristica.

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
        Lista de eventos academicos que alimenta estruturas auxiliares, como a
        relacao de professores.

    Attributes
    ----------
    lista_ids_salas : list of str
        Eixo das salas da matriz de alocacao.
    lista_ids_tempos : list of str
        Eixo temporal discretizado da matriz de alocacao.
    professores : list of str
        Professores distintos extraidos dos eventos validos.
    matriz_alocacao : dict
        Matriz principal ``Sala x Tempo`` com os eventos alocados.
    matriz_professores : dict
        Matriz auxiliar ``Professor x Tempo`` com a ocupacao docente.
    """
    def __init__(self, salas: dict, horarios: list, eventos: list):
        self.lista_ids_salas = list(salas.keys())
        self.lista_ids_tempos = [h.id_temporal for h in horarios]
        
        # Cria lista de professores únicos a partir dos eventos
        self.professores = list(set([e.professor for e in eventos if e.professor != '---']))

        # MATRIZ PRINCIPAL (O Tabuleiro)
        # S x T: Dicionário de dicionários {id_sala: {id_temporal: id_evento}}
        self.matriz_alocacao = {
            s: {t: None for t in self.lista_ids_tempos} 
            for s in self.lista_ids_salas
        }

        # VETOR AUXILIAR (Para a Função Objetivo / Distância)
        # P x T: Dicionário de dicionários {professor: {id_temporal: id_sala}}
        self.matriz_professores = {
            p: {t: None for t in self.lista_ids_tempos} 
            for p in self.professores
        }

    def alocar_evento(self, id_evento: int, id_sala: str, id_temporal: str, professor: str):
        """Atualiza a matriz de alocacao e a ocupacao docente.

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

        Returns
        -------
        None
            O metodo apenas atualiza as estruturas internas da solucao.
        """
        self.matriz_alocacao[id_sala][id_temporal] = id_evento
        
        if professor in self.matriz_professores:
            self.matriz_professores[professor][id_temporal] = id_sala