import pandas as pd
import re
import os

# ==========================================
# 1. A CLASSE DE ESTRUTURA DE DADOS
# ==========================================
class Sala:
    def __init__(self, id_sala, nome_exibicao, capacidade, andar, unidade, tipo, recursos):
        self.id_sala = id_sala                
        self.nome_exibicao = nome_exibicao
        self.capacidade = capacidade
        self.andar = andar
        self.unidade = unidade
        self.tipo = tipo
        self.recursos = recursos

    def __repr__(self):
        # Formatado para não quebrar a tela no console
        nome_curto = (self.nome_exibicao[:32] + '...') if len(self.nome_exibicao) > 35 else self.nome_exibicao
        return f"[{self.unidade:^5}] ID: {self.id_sala:<5} | {nome_curto:<35} | Andar: {self.andar:>2} | Cap: {self.capacidade:>3} | Tipo: {self.tipo:<12}"

# ==========================================
# 2. FUNÇÕES AUXILIARES
# ==========================================
def extrair_chave_e_andar(nome_bruto, unidade):
    """Busca o identificador único (número) dentro da string."""
    nome_lower = str(nome_bruto).lower()
    
    match = re.search(r'\b([1-4]\d{2})\b', nome_bruto)
    if match:
        id_sala = str(match.group(1))
        andar = int(id_sala[0])
        return id_sala, andar
    
    andar = 0 if 'térreo' in nome_lower else -1
    id_alternativo = "_".join(re.findall(r'\w+', nome_bruto)[:3]).upper()
    return id_alternativo, andar

def limpar_nome_exibicao(nome_bruto):
    """
    Remove as informações redundantes (lugares, número da sala, andar)
    para deixar apenas a descrição pura do espaço.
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
        
    return nome.title() # Deixa as primeiras letras maiúsculas

# ==========================================
# 3. O PARSER PRINCIPAL
# ==========================================
def processar_salas(caminho_csv):
    df = pd.read_csv(caminho_csv, sep=';', on_bad_lines='skip')
    df = df.fillna(0) 
    
    dicionario_de_salas = {}

    for index, row in df.iterrows():
        nome_bruto = str(row.get('Sala/Laboratório', '0')).strip()
        if nome_bruto == '0' or nome_bruto == '':
            continue
            
        unidade_bruta = str(row.get('Unidade (Talim ou Parque Tecnológico)', 'PQ')).strip()
        unidade = 'TALIM' if 'Talim' in unidade_bruta else 'PQ'
            
        capacidade_bruta = row.get('Quantidade de carteiras de alunos 2026', 0)
        try: capacidade = int(float(capacidade_bruta))
        except ValueError: capacidade = 0
            
        if capacidade == 0: continue

        id_unico, andar = extrair_chave_e_andar(nome_bruto, unidade)
        
        nome_limpo = limpar_nome_exibicao(nome_bruto)
        
        nome_lower = nome_bruto.lower()
        tipo = 'Teórica'
        recursos = []

        if 'lab' not in nome_lower:
            tipo = 'Teórica'
            recursos.append('lousa')
        else:
            tipo = 'Laboratório'
            if any(x in nome_lower for x in ['401', '402', '406', 'computação', 'ecomp', 'eletrônica', 'inf']):
                recursos.append('computadores')
            elif 'química' in nome_lower or 'quimica' in nome_lower:
                recursos.append('bancada')
            elif 'física' in nome_lower or 'fisica' in nome_lower:
                recursos.append('equipamentos_fisica')

        nova_sala = Sala(
            id_sala=id_unico, 
            nome_exibicao=nome_limpo, 
            capacidade=capacidade, 
            andar=andar, 
            unidade=unidade, 
            tipo=tipo, 
            recursos=recursos
        )
        
        dicionario_de_salas[id_unico] = nova_sala

    return dicionario_de_salas

# ==========================================
# ÁREA DE TESTE
# ==========================================
if __name__ == "__main__":
    diretorio_atual = os.path.dirname(os.path.abspath(__file__))
    arquivo_csv = os.path.join(diretorio_atual, '../data/raw/salas_e_laboratorios.csv')
    arquivo_csv = os.path.abspath(arquivo_csv)
    
    try:
        inventario_dict = processar_salas(arquivo_csv)
        print("INVENTÁRIO DE SALAS (Visualização Limpa):\n")
        print("-" * 105)
        
        for chave, sala in inventario_dict.items():
            print(sala)
            
        print("-" * 105)
        
    except FileNotFoundError:
        print(f"❌ Erro: O arquivo não foi encontrado.")