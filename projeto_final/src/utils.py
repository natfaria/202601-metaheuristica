# ==========================================
# ARQUIVO: src/utils.py
# FUNÇÕES DE LIMPEZA E FORMATAÇÃO DE DADOS
# ==========================================
import re

def extrair_chave_e_andar(nome_bruto, unidade):
    """
    Busca o identificador único (número) dentro da string e infere o andar.
    Retorna:
        tuple: (id_sala: str, andar: int)
    """
    nome_lower = str(nome_bruto).lower()
    
    # Busca um padrão de 3 dígitos começando de 1 a 4 (ex: 201, 315)
    match = re.search(r'\b([1-4]\d{2})\b', nome_bruto)
    if match:
        id_sala = str(match.group(1))
        andar = int(id_sala[0])
        return id_sala, andar
    
    # Fallback para salas sem numeração padrão (ex: Talim)
    andar = 0 if 'térreo' in nome_lower else -1
    id_alternativo = "_".join(re.findall(r'\w+', nome_bruto)[:3]).upper()
    return id_alternativo, andar


def limpar_nome_exibicao(nome_bruto):
    """
    Remove as informações redundantes (lugares, número da sala, andar)
    para deixar apenas a descrição pura do espaço.
    Retorna:
        str: Nome limpo e formatado.
    """
    nome = str(nome_bruto)
    
    # 1. Apaga menções a lugares (ex: "- 100 lugares" ou "69 lugares")
    nome = re.sub(r'-?\s*\d+\s*lugares', '', nome, flags=re.IGNORECASE)
    
    # 2. Apaga menções ao andar (ex: "- 3º andar" ou "2º andar")
    nome = re.sub(r'-?\s*\d+º\s*andar', '', nome, flags=re.IGNORECASE)
    
    # 3. Apaga "Lab. XXX" ou "Sala XXX"
    nome = re.sub(r'(lab\.?|sala)\s*\d+', '', nome, flags=re.IGNORECASE)
    
    # 4. Limpa hifens soltos e espaços extras que sobraram
    nome = nome.strip(" -:")
    nome = re.sub(r'\s+', ' ', nome)
    
    # Se depois de apagar tudo não sobrar nada, é uma sala teórica comum
    if not nome:
        return "Sala Teórica"
        
    return nome.title()