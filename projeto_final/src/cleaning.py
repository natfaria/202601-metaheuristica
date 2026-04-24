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
inferir_recurso
    Estima o recurso exigido por um evento academico.
decompor_disciplina
    Divide a descricao textual de disciplina em campos estruturados.
"""

import re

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
    """Infere o recurso exigido por um evento academico.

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

    Notes
    -----
    A inferencia combina heuristicas lexicais sobre a disciplina e anotacoes
    administrativas para aproximar o tipo de ambiente necessario.
    """
    disc_lower = str(disciplina).lower()
    aloc_lower = str(alocacao_historica).lower()
    
    # Se a anotação da secretaria menciona especificamente um laboratório
    is_lab = 'lab' in aloc_lower

    if is_lab or any(x in disc_lower for x in ['computação', 'algoritmos', 'sistemas', 'programação', 'software', 'embarcados']):
        return 'computadores'
    if any(x in disc_lower for x in ['química', 'quimica', 'biologia', 'bio']):
        return 'bancada'
    if any(x in disc_lower for x in ['física', 'fisica', 'materiais']):
        return 'equipamentos_fisica'
    return 'nenhum'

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