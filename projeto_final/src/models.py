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
    tipo : str
        Classificacao do ambiente: 'Teorica', 'Laboratorio' ou
        'Laboratorio de Informatica'. Usado em HC5 (tipo de ambiente).
    andar : int
        Andar fisico do edificio. -1 indica valor nao disponivel.
        Usado em SC2 (fidelidade de andar). Salas do campus TALIM usam
        unidade='TALIM' e contribuem para SC4 (deslocamento docente).
    """
    id_sala: str
    nome: str
    capacidade: int
    unidade: str
    recursos: List[str]
    tipo: str
    andar: int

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
    nivel_curso : str
        Nivel academico da oferta: ``'grad'`` ou ``'pos'``.
    recurso_exigido : str
        Recurso minimo exigido para uma alocacao valida.
    dia : str
        Dia historico de alocacao originado do agendamento secretarial.
        Timeslot fixo — nao e variavel de decisao do otimizador.
    horario : str
        Horario historico no formato 'HH:MM'.
        Timeslot fixo — nao e variavel de decisao do otimizador.
    periodo : str
        Periodo academico derivado do horario: 'Manha', 'Tarde' ou 'Noite'.
        Metadado de entrada; compatibilidade com turma e verificada no pipeline.
    alocacao_historica : str
        Referencia a sala original registrada pela secretaria.
        Usado em SC1 (fidelidade de sala) e SC2 (fidelidade de andar).
    """
    id_evento: int
    id_agrupador: str
    cod_uc: str
    disciplina: str
    professor: str
    turma: str
    vagas: int
    nivel_curso: str
    recurso_exigido: str
    dia: str
    horario: str
    periodo: str
    alocacao_historica: str
    sala_obrigatoria: str | None = None
    """Sala obrigatória para eventos com restrição de sala específica (HC3).

    Contém o ID numérico da sala quando o evento DEVE ser alocado em uma sala específica:
    - Labs especializados: '313', '317', '318' (biologia), '214', '216' (física), etc.
    - Computação específica: '401', '402', '406' (NOT '403'-'405', '407' que são genéricos)
    
    ``None`` ou vazio ('') indica flexibilidade: evento pode usar qualquer sala compatível.
    
    Derivado pelo pipeline (features.py determinar_sala_obrigatoria) baseado em:
    - sala_pinada histórica que mapeia para salas específicas
    - recurso_exigido que requer salas especializadas
    """
    sala_pinada: str | None = None
    """DEPRECATED: Use sala_obrigatoria. Mantido para compatibilidade retroativa."""
    
    grupo_especifico: str = ""
    """Classificação do grupo de recurso/disciplina para compatibilidade e heurísticas.

    Valores possíveis (derivados de sala_obrigatoria e recurso_exigido):
    - ``'teorica'``: Eventos teóricos, sem sala obrigatória (flexível)
    - ``'informatica'``: Computadores em labs genéricos (403-405, 407) - flexível
    - ``'computacao'``: Computadores em labs específicos (401, 402, 406) - preferencial
    - ``'biologia'``: Labs biologia (313, 317, 318) - obrigatório
    - ``'fisica'``: Labs física (214, 216) - obrigatório
    - ``'quimica'``: Labs química (314, 315, 316) - obrigatório
    - ``'eletronica'``: Lab eletrônica (312) - obrigatório
    - ``'materiais'``: Labs materiais (212-218) - obrigatório (raro)
    - ``''`` (vazio): Genérico sem preferência especial
    
    Usado para:
    - HC2/HC5: Reduzir domínio de salas compatíveis
    - SC7: Penalizar alocação fora de salas preferenciais
    - Heurísticas em construction.py e moves.py
    """

@dataclass
class Horario:
    """Representa um timeslot discreto do problema de horarios.

    Attributes
    ----------
    dia : str
        Dia da semana associado ao slot (ex: 'seg', 'ter').
    horario : str
        Faixa de horario dentro do dia no formato 'HH:MM' (ex: '08:00').
    periodo : str
        Periodo academico institucional: 'Manha', 'Tarde' ou 'Noite'.
        Derivado do horario conforme grade UNIFESP:
        Manha = 08:00 e 10:00; Tarde = 13:30 e 15:30; Noite = 19:00 e 21:00.
    id_temporal : str
        Identificador derivado usado como chave na matriz de alocacao.
    """
    dia: str
    horario: str
    periodo: str
    id_temporal: str = field(init=False)  # Ex: "seg_08:00"

    def __post_init__(self):
        """Constroi a chave temporal canonica apos a inicializacao.

        Returns
        -------
        None
            O metodo apenas popula ``id_temporal`` com base em ``dia`` e
            ``horario``.
        """
        self.id_temporal = f"{self.dia}_{self.horario}"