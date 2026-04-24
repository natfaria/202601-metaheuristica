import re

def extrair_id_e_andar(nome_bruto):
    match = re.search(r'\b([1-4]\d{2})\b', str(nome_bruto))
    if match:
        id_sala = str(match.group(1))
        return id_sala, int(id_sala[0])
    return "ALT", -1

def limpar_nome_sala(nome_bruto):
    nome = str(nome_bruto)
    nome = re.sub(r'-?\s*\d+\s*lugares', '', nome, flags=re.IGNORECASE)
    nome = re.sub(r'-?\s*\d+º\s*andar', '', nome, flags=re.IGNORECASE)
    nome = re.sub(r'(lab\.?|sala)\s*\d+', '', nome, flags=re.IGNORECASE)
    return nome.strip(" -:").title() or "Sala Teórica"

def mapear_recursos(row):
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
    return str(valor).split('.')[0].strip()

def inferir_recurso(disciplina, alocacao_historica=""):
    """
    Infere necessidade de recurso cruzando o nome da disciplina e a anotação da secretaria.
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
    texto = str(texto_uc).replace('"', '').strip()
    match = re.search(r'^(\d+)\s*-\s*(.*?)(?:\s*\((\d+)\))?$', texto)
    if match:
        return match.group(1), match.group(2).strip(), match.group(3) if match.group(3) else "---"
    return "---", texto, "---"