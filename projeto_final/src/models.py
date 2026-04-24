"""Modelos de dados do dominio de alocacao academica.

As dataclasses deste modulo representam as entidades centrais usadas pelo loader
e pelo decoder: salas, eventos academicos e horarios discretizados da matriz de
alocacao.

Classes
-------
Sala
    Entidade que descreve uma sala ou laboratorio disponivel.
Evento
    Entidade que representa uma aula ou atividade a ser alocada.
Horario
    Entidade que descreve um timeslot discreto do problema.
"""

from dataclasses import dataclass, field
from typing import List

@dataclass
class Sala:
    """Representa uma sala elegivel para a instancia de timetabling.

    Attributes
    ----------
    id_sala : str
        Identificador unico da sala no inventario processado.
    nome : str
        Nome amigavel de exibicao da sala.
    capacidade : int
        Quantidade maxima de estudantes suportada pela sala.
    unidade : str
        Campus ou unidade administrativa associada a sala.
    recursos : list of str
        Lista de recursos disponiveis para atender restricoes de alocacao.
    """
    id_sala: str
    nome: str
    capacidade: int
    unidade: str
    recursos: List[str]

@dataclass
class Evento:
    """Representa um evento academico atomico da instancia de otimizacao.

    Attributes
    ----------
    id_evento : int
        Identificador unico da linha de evento processada.
    id_agrupador : str
        Chave que conecta clones oriundos do mesmo registro bruto.
    cod_uc : str
        Codigo da unidade curricular.
    disciplina : str
        Nome descritivo da disciplina.
    professor : str
        Docente associado ao evento.
    turma : str
        Identificador da turma ou oferta.
    vagas : int
        Quantidade de estudantes previstos para o evento.
    recurso_exigido : str
        Recurso minimo exigido para uma alocacao valida.
    """
    id_evento: int
    id_agrupador: str
    cod_uc: str
    disciplina: str
    professor: str
    turma: str
    vagas: int
    recurso_exigido: str

@dataclass
class Horario:
    """Representa um timeslot discreto do problema de horarios.

    Attributes
    ----------
    dia : str
        Dia da semana associado ao slot.
    horario : str
        Faixa de horario dentro do dia.
    turno : str
        Turno academico ao qual o slot pertence.
    id_temporal : str
        Identificador derivado usado como chave na matriz de alocacao.
    """
    dia: str
    horario: str
    turno: str
    id_temporal: str = field(init=False) # Ex: "seg_08:00"

    def __post_init__(self):
        """Constroi a chave temporal canonica apos a inicializacao.

        Returns
        -------
        None
            O metodo apenas popula ``id_temporal`` com base em ``dia`` e
            ``horario``.
        """
        self.id_temporal = f"{self.dia}_{self.horario}"