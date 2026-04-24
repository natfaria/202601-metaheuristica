import re

def extrair_id_e_andar(nome_bruto):
    """Localiza o número da sala e define o andar pelo primeiro dígito."""
    match = re.search(r'\b([1-4]\d{2})\b', str(nome_bruto))
    if match:
        id_sala = str(match.group(1))
        return id_sala, int(id_sala[0])
    return "ALT", -1

def limpar_nome_sala(nome_bruto):
    """Remove informações redundantes para deixar o nome limpo."""
    nome = str(nome_bruto)
    nome = re.sub(r'-?\s*\d+\s*lugares', '', nome, flags=re.IGNORECASE)
    nome = re.sub(r'-?\s*\d+º\s*andar', '', nome, flags=re.IGNORECASE)
    nome = re.sub(r'(lab\.?|sala)\s*\d+', '', nome, flags=re.IGNORECASE)
    return nome.strip(" -:").title() or "Sala Teórica"

def mapear_recursos(row):
    """Analisa colunas de equipamentos e retorna lista de tags."""
    tags = []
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
    """Remove o .0 de códigos interpretados como decimais pelo pandas."""
    return str(valor).split('.')[0].strip()

def inferir_recurso_por_nome(disciplina):
    """Define a necessidade de recursos com base em palavras-chave no nome da UC."""
    disc_lower = str(disciplina).lower()
    if any(x in disc_lower for x in ['computação', 'algoritmos', 'sistemas', 'programação', 'software', 'embarcados']):
        return 'computadores'
    if any(x in disc_lower for x in ['química', 'quimica', 'biologia', 'bio']):
        return 'bancada'
    if any(x in disc_lower for x in ['física', 'fisica', 'materiais']):
        return 'equipamentos_fisica'
    return 'nenhum'