"""Funcoes utilitarias de limpeza e normalizacao para o pipeline de timetabling.

Este modulo concentra regras de parsing textual aplicadas sobre os arquivos
brutos fornecidos pela secretaria e pelo inventario de salas. As rotinas aqui
transformam descricoes livres em atributos estruturados da instancia de
otimizacao, como identificador de sala, andar, recursos disponiveis e metadados
de disciplina.

Functions
---------
extrair_id_e_andar
    Extrai o identificador numerico da sala e infere o andar.
limpar_nome_sala
    Remove detalhes operacionais do nome bruto de uma sala.
mapear_recursos
    Converte colunas de inventario em tags de recursos.
normalizar_codigo_uc
    Padroniza o codigo textual da unidade curricular.
normalizar_timeslot
    Corrige tipografias em dia e horario e valida contra a grade institucional.
corrigir_turma
    Ajusta o prefixo da turma (I/N) para ser consistente com o horario alocado.
classificar_periodo
    Converte um horario canonico no periodo academico institucional.
inferir_recurso
    Estima o recurso exigido por um evento academico.
decompor_disciplina
    Divide a descricao textual de disciplina em campos estruturados.
"""

import re

# Horários válidos da grade institucional UNIFESP.
# Qualquer slot fora desta lista é descartado no pipeline com aviso.
HORARIOS_VALIDOS = {'08:00', '10:00', '13:30', '15:30', '19:00', '21:00'}

# Mapeamento canônico de dias da semana (inclui variações com acento).
DIAS_VALIDOS = {'seg', 'ter', 'qua', 'qui', 'sex', 'sab'}
_NORMALIZACAO_DIA = {
    'sáb': 'sab', 'sab.': 'sab',
    'seg.': 'seg', 'ter.': 'ter', 'qua.': 'qua',
    'qui.': 'qui', 'sex.': 'sex',
}

# Mapeamento de disciplinas para laboratórios específicos (pinagem obrigatória)
# Chave: keyword de disciplina (em minúsculas para busca)
# Valor: código da sala (sala_pinada)
DISCIPLINA_PARA_LAB_ESPECIFICO = {
    # Andar 4: Labs Computacionais ECOMP (Prioridade 1)
    'compiladores': '401',                      # Lab. de Sist. Comp.: Compiladores
    'comunicação digital': '401',              # Lab. de Sist. Comp.: Comunicação Digital
    'sistemas embarcados': '402',              # Sistemas Embarcados
    'lab. de controle': '406',                 # Lab. de Controle Aplicado
    'controle aplicado': '406',                # Variante: Controle Aplicado
    
    # Andar 3: Labs Especializados
    'bioquímica': '317',                       # Laboratório de Bioquímica / Engenharia Bioquímica
    'circuitos elétricos': '312',             # Laboratório de Circuitos Elétricos / Circuitos Elétricos II
    'transducao': '312',                       # Transdução de Grandezas Biomédicas (pode usar 312)
    'instrumentos eletromédicos': '313',      # Instrumentos Eletromédicos
    'eletromagnetismo': '314',                # Fenômenos Eletromagnéticos Experimental
    'fenômenos eletromagnéticos': '314',      # Variante completa
    'fisiologia humana': '318',                # Fisiologia Humana I
    
    # Andar 2: Labs Especializados de Física
    'fenômenos mecânicos': '214',             # Fenômenos Mecânicos Experimental
    'fenômenos do contínuo': '216',           # Fenômenos do Contínuo Experimental
}


def normalizar_timeslot(dia_raw, horario_raw, turma_raw=''):
    """Canonicaliza dia e horario e valida contra a grade institucional.

    Corrige variações tipográficas frequentes nos dados da secretaria:
    - Acento em dia: 'sáb' -> 'sab'
    - Separador incorreto no horário: '08;00' -> '08:00'
    - Letra 'h' como separador: '13h30' -> '13:30'
    - Horário 18:00 com turma noturna (NA, NB, NC...) → converte para 19:00

    Parameters
    ----------
    dia_raw : str
        Dia da semana como vem do CSV bruto.
    horario_raw : str
        Horário como vem do CSV bruto.
    turma_raw : str, optional
        Turma para detectar 18:00 → 19:00 conversion. Default: ''.

    Returns
    -------
    tuple[str, str] or None
        Par ``(dia_canonico, horario_canonico)`` se o slot for válido após
        normalização, ou ``None`` se o slot não pertencer à grade institucional.
        Retorna ``None`` também para entradas vazias ou nulas.
    """
    dia = str(dia_raw).strip().lower()
    hor = str(horario_raw).strip()

    if not dia or dia in ('nan', ''):
        return None
    
    dia = dia.replace('-feira', '').strip()
    mapeamento_extenso = {
        'segunda': 'seg', 'terça': 'ter', 'quarta': 'qua', 
        'quinta': 'qui', 'sexta': 'sex', 'sábado': 'sab'
    }
    dia = mapeamento_extenso.get(dia, dia)

    # Normaliza o dia: remove acentos e abreviações com ponto
    dia = _NORMALIZACAO_DIA.get(dia, dia)

    if dia not in DIAS_VALIDOS:
        return None
    
    if 'às' in hor:
        hor = hor.split('às')[0].strip()

    # Normaliza o horário: troca ';' ou 'h' por ':' e remove espaços
    hor = re.sub(r'[;h]', ':', hor)
    hor = re.sub(r'\s+', '', hor)

    # Ajuste especial: 18:00 com turma noturna (NA, NB, NC...) → converte para 19:00
    # (próximo slot do turno noturno que começa em 19:00)
    if hor == '18:00':
        turma_str = str(turma_raw).strip().upper()
        if turma_str and turma_str[0] == 'N':
            hor = '19:00'

    if hor not in HORARIOS_VALIDOS:
        return None

    return dia, hor


def corrigir_turma(turma_raw, horario_canonico):
    """Ajusta o prefixo de turma (I/N) para ser consistente com o horario.

    A secretaria usa a convenção:
    - Prefixo 'I' (Integral): turmas diurnas, alocadas em horários de Manhã
      (08:00, 10:00) ou Tarde (13:30, 15:30).
    - Prefixo 'N' (Noturno): turmas noturnas, alocadas em horários de Noite
      (19:00, 21:00).
    - Sufixo alfabético (A, B, C...): identifica a subturma quando a demanda
      exige múltiplos professores/salas para a mesma disciplina.
      Ex: IA, IB, IC = três subturmas do Integral; NA, NB = duas do Noturno.

    Quando o prefixo original é inconsistente com o horário (ex: turma 'I' às
    19:00 ou turma 'N' às 13:30), esta função corrige o prefixo mantendo o
    sufixo intacto.

    Parameters
    ----------
    turma_raw : str
        Identificador de turma como vem do CSV bruto (pode ser None/nan).
    horario_canonico : str
        Horário já normalizado no formato 'HH:MM'.

    Returns
    -------
    str
        Turma com prefixo corrigido, ou a turma original se não se enquadrar
        na convenção I/N ou se o horário for desconhecido.
    """
    turma = str(turma_raw).strip()
    if turma in ('nan', '', '---'):
        # Turma não informada: atribui prefixo pelo horário
        prefixo = 'N' if horario_canonico in ('19:00', '21:00') else 'I'
        return prefixo

    periodo = classificar_periodo(horario_canonico)
    prefixo_original = turma[0].upper()
    sufixo = turma[1:] if len(turma) > 1 else ''

    if prefixo_original == 'I' and periodo == 'Noite':
        return 'N' + sufixo
    if prefixo_original == 'N' and periodo in ('Manha', 'Tarde'):
        return 'I' + sufixo

    return turma


def classificar_periodo(horario_canonico):
    """Converte um horario canonico no periodo academico institucional.

    Períodos UNIFESP:
    - Manhã  : 08:00 e 10:00
    - Tarde  : 13:30 e 15:30
    - Noite  : 19:00 e 21:00

    Parameters
    ----------
    horario_canonico : str
        Horário no formato 'HH:MM', já normalizado por ``normalizar_timeslot``.

    Returns
    -------
    str
        Um de: ``'Manha'``, ``'Tarde'`` ou ``'Noite'``.
        Retorna ``'Indeterminado'`` para horários fora da grade conhecida.
    """
    mapa = {
        '08:00': 'Manha', '10:00': 'Manha',
        '13:30': 'Tarde', '15:30': 'Tarde',
        '19:00': 'Noite', '21:00': 'Noite',
    }
    return mapa.get(horario_canonico, 'Indeterminado')


def normalizar_nivel_curso(valor, disciplina=''):
    """Normaliza o nivel academico para ``'pos'`` ou ``'grad'``.

    Se o valor vier vazio/invalido, tenta inferir por palavras-chave do nome
    da disciplina. Fallback padrao: ``'grad'``.
    """
    bruto = str(valor or '').strip().lower()
    disc = str(disciplina or '').strip().lower()

    pos_tokens = ('pos', 'pós', 'mestrado', 'doutorado', 'stricto', 'lato')
    grad_tokens = ('grad', 'graduacao', 'graduação', 'bacharelado', 'licenciatura')

    if any(tok in bruto for tok in pos_tokens):
        return 'pos'
    if any(tok in bruto for tok in grad_tokens):
        return 'grad'

    if any(tok in disc for tok in pos_tokens):
        return 'pos'

    return 'grad'

def extrair_id_e_andar(nome_bruto):
    """Extrai o codigo numerico da sala e o respectivo andar.

    Parameters
    ----------
    nome_bruto : Any
        Texto original da coluna de inventario que descreve a sala ou
        laboratorio.

    Returns
    -------
    tuple[str, int]
        Par ``(id_sala, andar)``. Quando nenhum padrao valido e encontrado,
        retorna ``("ALT", -1)`` como marcador alternativo.
    """
    # Busca um identificador de sala no padrao institucional de tres digitos.
    match = re.search(r'\b([1-4]\d{2})\b', str(nome_bruto))
    if match:
        id_sala = str(match.group(1))
        return id_sala, int(id_sala[0])
    return "ALT", -1

def limpar_nome_sala(nome_bruto):
    """Remove ruido operacional do nome exibido da sala.

    Parameters
    ----------
    nome_bruto : Any
        Nome textual original vindo do inventario de salas.

    Returns
    -------
    str
        Nome padronizado para exibicao e uso em relatorios da instancia.
    """
    nome = str(nome_bruto)
    # Elimina capacidade e andar do texto para manter apenas o rotulo da sala.
    nome = re.sub(r'-?\s*\d+\s*lugares', '', nome, flags=re.IGNORECASE)
    nome = re.sub(r'-?\s*\d+º\s*andar', '', nome, flags=re.IGNORECASE)
    nome = re.sub(r'(lab\.?|sala)\s*\d+', '', nome, flags=re.IGNORECASE)
    return nome.strip(" -:").title() or "Sala Teórica"

def mapear_recursos(row):
    """Traduz o inventario bruto de equipamentos em tags compactas.

    Parameters
    ----------
    row : pandas.Series or Mapping
        Registro de inventario de uma sala com colunas de equipamentos.

    Returns
    -------
    str
        Lista de recursos separada por virgula ou ``"nenhum"`` quando a sala
        nao possui marcadores relevantes para a alocacao.
    """
    tags = []
    # Mapeia nomes verbosos das colunas do inventario para tags operacionais.
    mapeamento = {
        'Quantidade de computadores': 'computadores',
        'Quantidade de projetores': 'projetor',
        'Televisores': 'tv',
        'Microondas': 'microondas',
        'Geladeiras': 'geladeira'
    }
    for coluna, tag in mapeamento.items():
        valor = str(row.get(coluna, '---')).strip()
        if valor != '---' and valor != '0':
            tags.append(tag)
    return ",".join(tags) if tags else "nenhum"

def extrair_capacidade_sala(row):
    """
    Extrai a capacidade da sala com um sistema de fallback (cascata).
    Tenta primeiro a coluna oficial de carteiras. Se estiver vazia ou '---',
    tenta as colunas alternativas de assentos/cadeiras.
    
    Parameters
    ----------
    row : pandas.Series or Mapping
        Registro bruto da sala vindo do CSV.
        
    Returns
    -------
    int
        Capacidade final validada da sala. Retorna 0 se não encontrar nada.
    """
    # Ordem de prioridade da cascata
    colunas_prioridade = [
        'Quantidade de carteiras de alunos 2026',
        'Quantidade de carteiras de alunos 2025',
        'Quantidade de cadeiras (diversos modelos e alturas)',
        'Mesas de computadores individuais',
        'Quantidade de assentos (poltronas)'
    ]
    
    for coluna in colunas_prioridade:
        valor_raw = str(row.get(coluna, '---')).strip()
        
        # Se não for um valor vazio/inválido
        if valor_raw not in ('', 'nan', 'None', '---', '-'):
            try:
                # Usa float primeiro para evitar erro se houver '42.0'
                capacidade = int(float(valor_raw))
                if capacidade > 0:
                    return capacidade  # Achou um valor válido, interrompe a cascata!
            except ValueError:
                continue # Se for texto lixo, pula para a próxima coluna
                
    return 0 # Fallback final se todas as colunas falharem

def normalizar_codigo_uc(valor):
    """Padroniza o codigo de unidade curricular para chave textual.

    Parameters
    ----------
    valor : Any
        Valor bruto da coluna de codigo de UC.

    Returns
    -------
    str
        Codigo sem casas decimais residuais e sem espacos nas extremidades.
    """
    return str(valor).split('.')[0].strip()

def inferir_recurso(disciplina, alocacao_historica=""):
    """Infere o recurso exigido por um evento academico com suporte a tags específicas.

    Parameters
    ----------
    disciplina : Any
        Nome da unidade curricular ou atividade academica.
    alocacao_historica : Any, optional
        Anotacao textual da secretaria com preferencias ou historico de sala.

    Returns
    -------
    str
        Tag de recurso usada pelo decoder e por restricoes de alocacao.
        Valores possíveis:
        - 'computadores': Requer Laboratorio de Informatica (andar 4).
        - 'fisica': Lab especializado de Física (salas 214, 216).
        - 'quimica': Lab especializado de Química (salas 314, 315, 316).
        - 'biologia': Lab especializado de Biologia (salas 313, 317, 318).
        - 'materiais': Lab especializado de Materiais (salas 212, 213, 215, 217, 218, 313).
        - 'eletronica': Lab especializado de Eletrônica (sala 312).
        - 'computacao': Requer Laboratório de Computação (salas 401, 402, 406).
        - 'informatica': Requer Laboratório de Informática (salas 403, 404, 405, 407).
        - 'bancada': Fallback genérico para laboratório especializado (compatível com anterior).
        - 'teorica': Requer Sala Teórica (para eventos teóricos de disciplinas divididas).
        - 'nenhum': Aceita qualquer tipo de sala.

    Notes
    -----
    A estratégia segue uma ordem de prioridade:
    1. Histórico aponta para lab específico (ex: sala 313 → 'biologia')
    2. Disciplina tem keywords específicas (ex: 'Bioquímica' → 'biologia')
    3. Fallback para 'bancada' genérico (retrocompatibilidade)
    4. Default: 'nenhum'
    
    O valor 'teorica' é gerado automaticamente no pipeline para eventos teóricos
    de disciplinas com partes prática + teórica (ex: Laboratório de Bioquímica),
    garantindo que a alocação ocorra apenas em salas teóricas e não em laboratórios.
    """
    disc_lower = str(disciplina).lower()
    aloc_lower = str(alocacao_historica).lower()

    # Sinal primário: histórico aponta especificamente para Lab. de Informática (salas 4xx, andar 4).
    # Outros "lab" (212-218, 312-318) são labs especializados de engenharia/ciências, não de TI.
    import re as _re
    is_lab_informatica = bool(_re.search(r'\b4\d{2}\b', aloc_lower))

    # 'lab' no nome da disciplina → disciplina de laboratório presencial
    is_lab_disc = 'lab' in disc_lower

    # Sem histórico: pode inferir por keywords de disciplina
    sem_historico = aloc_lower.strip() in ('', 'nan', '-', '---', 'none')

    # --- PRIORIDADE 1: Informatica (computadores) ---
    # HC5 computadores: histórico em Lab.Informatica  OU  sem histórico e nome é claramente TI
    if is_lab_informatica:
        return 'computadores'
    if sem_historico and any(x in disc_lower for x in [
        'computação', 'algoritmos', 'programação', 'software', 'embarcados',
    ]):
        return 'computadores'

    # --- PRIORIDADE 2: Tags Específicas (Redução de Domínio) ---
    # Verificar se histórico aponta para um lab específico conhecido
    lab_especifico = None
    if not sem_historico:
        # Mapa de salas para tags específicas
        sala_tag_map = {
            '214': 'fisica', '216': 'fisica',  # Andar 2
            '312': 'eletronica',               # Andar 3
            '313': 'biologia', '317': 'biologia', '318': 'biologia',
            '314': 'quimica', '315': 'quimica', '316': 'quimica',
        }
        # Extrai número de sala do histórico (ex: "LAB 317" → "317")
        match_sala = _re.search(r'\b(\d{3})\b', aloc_lower)
        if match_sala:
            sala_extraida = match_sala.group(1)
            lab_especifico = sala_tag_map.get(sala_extraida)
        if lab_especifico:
            return lab_especifico

    # --- PRIORIDADE 3: Keywords de Tags Específicas ---
    # Se não há histórico, tentar inferir por keywords
    if sem_historico and is_lab_disc:
        # IMPORTANTE: Ordem de prioridade importa! Termos específicos ANTES de genéricos.
        # Ex: "bioquímica" deve ser 'quimica', não 'biologia' (mesmo tendo 'bio')
        
        # Química (inclui bioquímica - checando ANTES de 'bio' genérico)
        # 'bioquí' e 'bioqu' são específicos de bioquímica (química)
        if any(x in disc_lower for x in ['bioquí', 'bioqu', 'química', 'quimica']):
            return 'quimica'
        
        # Física
        if any(x in disc_lower for x in ['física', 'fisica', 'fenomen']):
            return 'fisica'
        
        # Biologia (termos genéricos, depois de químicaespecíficos)
        # Nota: 'microb' em microbiologia deve ser biologia
        if any(x in disc_lower for x in ['biologia', 'microb', 'fisiologia', 'anatomia', 'biomedicas']):
            return 'biologia'
        
        if any(x in disc_lower for x in ['materiais', 'metais', 'cerâmicas', 'ceramicas']):
            return 'materiais'
        
        if any(x in disc_lower for x in ['eletrônica', 'eletronica']):
            return 'eletronica'
        
        if any(x in disc_lower for x in ['sistemas computacionais', 'computacionais', 'controle', 'programacao', 'software']):
            return 'computacao'
        
        if any(x in disc_lower for x in ['informática', 'informatica', 
                                         'programação', 'programacao', 
                                         'algoritmos', 'grafos', 'Programação', 'programacao'
                                         'inteligência artificial', 'inteligencia artificial', 
                                         'logica', 'redes', 'banco de dados', 'engenharia de software']):
            return 'informatica'

    # --- PRIORIDADE 4: Fallback Genérico (Retrocompatibilidade) ---
    # HC5 bancada: nome da disciplina contém 'lab' E indica laboratório presencial
    if is_lab_disc:
        return 'bancada'

    # --- DEFAULT: Nenhum requisito especial ---
    return 'nenhum'


def inferir_grupo_especifico(disciplina):
    """Infere o grupo especializado de uma disciplina para SC6.

    Parameters
    ----------
    disciplina : Any
        Nome da unidade curricular ou atividade academica.

    Returns
    -------
    str
        Tag de grupo especializado:
        - 'ecomp': Engenharia de Computação (SC6 prefere labs 401, 402, 406)
        - '': vazio (sem preferência especial)

    Notes
    -----
    ECOMP inclui disciplinas de Sistemas Embarcados, Compiladores, Controle
    Aplicado e Comunicação Digital, que devem preferencialmente ser alocadas
    em labs 401, 402, 406 (em vez de genéricos 403-407).
    """
    disc_lower = str(disciplina).lower()

    # Keywords de ECOMP
    ecomp_keywords = [
        'embarcados', 'compiladores', 'compilador',
        'controle aplicado', 'controle', 'controle de processos',
        'comunicação digital', 'comunicacao digital', 'comunicação',
    ]

    if any(kw in disc_lower for kw in ecomp_keywords):
        return 'ecomp'

    return ''

def detectar_tipo_sala_por_codigo(id_sala):
    """Classifica sala como Teorica ou Laboratorio baseado no codigo.
    
    Regras:
    - Salas teoricas: 201-210 e 301-310
    - Laboratorios: 211+, 311+ e 4xx
    - Labs ECOMP (preferenciais): 401, 402, 406
    
    Parameters
    ----------
    id_sala : str
        Codigo numerico da sala (ex: '305', '317', '401')
        
    Returns
    -------
    str
        'Sala Teórica' ou 'Laboratorio' ou 'Laboratorio de Informatica'
    """
    try:
        num = int(str(id_sala).strip())
        
        # Salas teoricas: 201-210 e 301-310
        if (201 <= num <= 210) or (301 <= num <= 310):
            return 'Sala Teórica'
        
        # Labs informatica (andar 4)
        if 400 <= num <= 499:
            return 'Laboratorio de Informatica'
        
        # Demais labs (211+, 311+)
        if num >= 211:
            return 'Laboratorio'
            
        return 'Sala Teórica'  # Fallback
    except (ValueError, AttributeError):
        return 'Sala Teórica'

def detectar_lab_especifico(disciplina, alocacao_historica=""):
    """Identifica se disciplina requer laboratorio especifico fixo.
    
    Casos especiais:
    - Laboratorio de Bioquimica → LAB 317
    - Laboratorio de Circuitos Eletricos → LAB 312
    - Engenharia Bioquimica → LAB 317
    
    Parameters
    ----------
    disciplina : str
        Nome da disciplina
    alocacao_historica : str, optional
        Alocacao historica da secretaria
        
    Returns
    -------
    str
        Codigo do laboratorio (ex: '317', '312') ou string vazia
    """
    disc_lower = str(disciplina).lower()
    aloc_lower = str(alocacao_historica).lower()
    
    # Bioquimica sempre em LAB 317
    if 'bioquí' in disc_lower or 'bioqui' in disc_lower:
        return '317'
    
    # Circuitos Eletricos em LAB 312
    if 'circuitos elétricos' in disc_lower or 'circuitos eletricos' in disc_lower:
        return '312'
        
    return ''

def decompor_disciplina(texto_uc):
    """Separa codigo, nome e creditos a partir do texto consolidado da UC.

    Parameters
    ----------
    texto_uc : Any
        Texto no formato esperado pelo pipeline, como ``"123 - Disciplina (4)"``.

    Returns
    -------
    tuple[str, str, str]
        Tripla com identificador da disciplina, nome e quantidade de creditos.
        Quando o padrao nao e encontrado, campos faltantes recebem ``"---"``.
    """
    texto = str(texto_uc).replace('"', '').strip()
    # Captura codigo, nome e creditos opcionais em uma unica passagem regex.
    match = re.search(r'^(\d+)\s*-\s*(.*?)(?:\s*\((\d+)\))?$', texto)
    if match:
        return match.group(1), match.group(2).strip(), match.group(3) if match.group(3) else "---"
    return "---", texto, "---"


def extrair_sala_lab_do_historico(alocacao_historica: str) -> str:
    """Extrai código da sala de um string como 'LAB 317(TER)' ou 'LAB 401 (QUI)'.
    
    Procura por padrão 'LAB XXX' no texto histórico e retorna o código.
    Útil para detectar labs específicos já alocados historicamente.
    
    Parameters
    ----------
    alocacao_historica : str
        String de alocação histórica (ex: "LAB 317(TER)", "LAB 401 (QUI)")
    
    Returns
    -------
    str
        Código da sala (ex: "317", "401") ou string vazia se não encontrar
    """
    import re
    match = re.search(r'LAB\s*(\d{3})', str(alocacao_historica).upper())
    if match:
        return match.group(1)
    return ''


def buscar_lab_por_keyword(disciplina: str) -> str:
    """Procura por lab específico usando palavras-chave da disciplina.
    
    Utiliza DISCIPLINA_PARA_LAB_ESPECIFICO para mapear nomes de disciplinas
    aos seus labs específicos obrigatórios.
    
    Parameters
    ----------
    disciplina : str
        Nome da disciplina
    
    Returns
    -------
    str
        Código do lab (ex: "317", "401") ou string vazia se sem correspondência
    """
    disc_lower = str(disciplina).lower()
    
    for keyword, lab_id in DISCIPLINA_PARA_LAB_ESPECIFICO.items():
        if keyword.lower() in disc_lower:
            return lab_id  # Retorna primeira match (por ordem no dicionário)
    
    return ''


def extrair_teor_e_lab_do_historico(alocacao_historica: str) -> tuple[str, str]:
    """Extrai ambas as salas (teórica e lab) de um string de alocação histórica.
    
    Exemplo:
    - "SL305(SEG-QUA) / LAB 318 (SEG-QUA)" → ("305", "318")
    - "SL303(SEG-QUA)/ LAB 313(SEG-QUA)" → ("303", "313")
    - "LAB 317" → ("", "317")
    - "SL305" → ("305", "")
    
    Parameters
    ----------
    alocacao_historica : str
        String de alocação histórica com possíveis múltiplas salas
    
    Returns
    -------
    tuple[str, str]
        Par (id_sala_teorica, id_sala_lab)
    """
    import re
    
    alocacao_str = str(alocacao_historica).upper()
    
    # Procura por "LAB XXX" para extrair o lab
    lab_match = re.search(r'LAB\s*(\d{3})', alocacao_str)
    id_lab = lab_match.group(1) if lab_match else ''
    
    # Procura por "SL XXX" ou "SL-XXX" para extrair a sala teórica
    sl_match = re.search(r'SL[- ]?(\d{3})', alocacao_str)
    id_teorica = sl_match.group(1) if sl_match else ''
    
    # Se não encontrou "SL" mas tem outras salas (ex: "305"), trata como teórica
    if not id_teorica and not id_lab:
        # Tenta encontrar qualquer código de 3 dígitos (primeiro é teórico, segundo é lab)
        todas_salas = re.findall(r'\b([1-4]\d{2})\b', alocacao_str)
        if len(todas_salas) >= 2:
            id_teorica = todas_salas[0]
            id_lab = todas_salas[1]
        elif len(todas_salas) == 1:
            # Só tem uma sala, determine se é teórica ou lab pela localização
            if 'LAB' in alocacao_str:
                id_lab = todas_salas[0]
            else:
                id_teorica = todas_salas[0]
    
    return id_teorica, id_lab
