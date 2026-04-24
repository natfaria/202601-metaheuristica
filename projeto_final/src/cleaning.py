import re

def extrair_id_e_andar(nome_bruto):
    match = re.search(r'\b([1-4]\d{2})\b', str(nome_bruto))
    if match:
        id_sala = str(match.group(1))
        return id_sala, int(id_sala[0])
    return "ALT", -1

def limpar_nome_sala(nome_bruto):
    nome = re.sub(r'-?\s*\d+\s*lugares', '', str(nome_bruto), flags=re.IGNORECASE)
    nome = re.sub(r'-?\s*\d+º\s*andar', '', nome, flags=re.IGNORECASE)
    nome = re.sub(r'(lab\.?|sala)\s*\d+', '', nome, flags=re.IGNORECASE)
    return nome.strip(" -:").title() or "Sala Teórica"

def mapear_recursos(row):
    """Analisa colunas de equipamentos e retorna lista de tags."""
    tags = []
    
    # Mapeamento de colunas para tags amigáveis
    mapeamento = {
        'Quantidade de computadores': 'computadores',
        'Quantidade de projetores': 'projetor',
        'Televisores': 'tv',
        'Microondas': 'microondas',
        'Geladeiras': 'geladeira'
    }
    
    for coluna, tag in mapeamento.items():
        valor = str(row.get(coluna, '---')).strip()
        # Se houver número > 0 ou não for o marcador de vazio '---'
        if valor != '---' and valor != '0':
            tags.append(tag)
            
    return ",".join(tags) if tags else "nenhum"