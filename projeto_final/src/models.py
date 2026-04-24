# ==========================================
# ARQUIVO: src/models.py
# DEFINIÇÃO DAS ESTRUTURAS DE DADOS (DOMÍNIO)
# ==========================================

class Sala:
    """
    Representa o recurso físico (o tabuleiro).
    """
    def __init__(self, id_sala, nome_exibicao, capacidade, andar, unidade, tipo, recursos):
        self.id_sala = id_sala                # Chave Única (ex: '201', '405')
        self.nome_exibicao = nome_exibicao    # Nome limpo para relatórios
        self.capacidade = capacidade          # Hard Constraint de vagas
        self.andar = andar                    # Para cálculo de distância vertical
        self.unidade = unidade                # 'PQ' ou 'TALIM' (Distância geográfica)
        self.tipo = tipo                      # 'Teórica' ou 'Laboratório'
        self.recursos = recursos              # Lista de tags (ex: ['computadores', 'lousa'])

    def __repr__(self):
        # Representação visual para facilitar o debug no console
        nome_curto = (self.nome_exibicao[:32] + '...') if len(self.nome_exibicao) > 35 else self.nome_exibicao
        return f"[{self.unidade:^5}] ID: {self.id_sala:<5} | {nome_curto:<35} | Andar: {self.andar:>2} | Cap: {self.capacidade:>3} | Tipo: {self.tipo:<12}"


class Evento:
    """
    Representa a unidade básica de alocação (a peça do jogo).
    Cada linha do agendamento desmembrada torna-se um Evento.
    """
    def __init__(self, id_evento, cod_uc, disciplina, turma, vagas, professor, dia, horario, recurso_exigido):
        self.id_evento = id_evento            # Chave Única (ID composto)
        self.cod_uc = cod_uc                  # Código da Unidade Curricular
        self.disciplina = disciplina          # Nome da disciplina
        self.turma = turma                    # Turma (ex: IA, IB, N1)
        self.vagas = vagas                    # Demanda de assentos
        self.professor = professor            # Chave para transição de deslocamento
        self.dia = dia                        # Dia fixo (seg, ter...)
        self.horario = horario                # Horário fixo (08:00, 10:00...)
        self.recurso_exigido = recurso_exigido # Tag para matching (ex: 'bancada')

    def __repr__(self):
        disc_curta = (self.disciplina[:22] + '..') if len(self.disciplina) > 24 else self.disciplina
        prof = self.professor if self.professor else "A Definir"
        return f"[{self.dia} {self.horario:>5}] {disc_curta:<24} | Turma: {self.turma:<3} | Vagas: {self.vagas:>3} | Prof: {prof:<10}"