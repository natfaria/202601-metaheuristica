import pandas as pd
import re
import os
from models import Sala, Evento
from utils import extrair_chave_e_andar, limpar_nome_exibicao

# ==========================================
# 1. PARSER DE SALAS
# ==========================================
def processar_salas(caminho_csv):
    # Lendo o inventário. 
    df = pd.read_csv(caminho_csv, sep=';', on_bad_lines='skip')
    
    # Limpa nomes de colunas (remove espaços e caracteres invisíveis)
    df.columns = [str(c).strip() for c in df.columns]
    df = df.fillna(0) 
    
    dicionario_de_salas = {}

    for index, row in df.iterrows():
        # Busca a coluna da sala (tenta variações comuns)
        nome_bruto = str(row.get('Sala/Laboratório', row.get('SALA/LABORATÓRIO', '0'))).strip()
        if nome_bruto in ['0', '', 'nan']: continue
            
        unidade_bruta = str(row.get('Unidade (Talim ou Parque Tecnológico)', 'PQ')).strip()
        unidade = 'TALIM' if 'Talim' in unidade_bruta else 'PQ'
            
        # Busca a coluna de capacidade
        cap_col = 'Quantidade de carteiras de alunos 2026'
        try:
            capacidade = int(float(row.get(cap_col, 0)))
        except:
            capacidade = 0
            
        if capacidade == 0: continue

        id_unico, andar = extrair_chave_e_andar(nome_bruto, unidade)
        nome_limpo = limpar_nome_exibicao(nome_bruto)
        
        nome_lower = nome_bruto.lower()
        tipo = 'Teórica'
        recursos = []

        if 'lab' not in nome_lower:
            recursos.append('lousa')
        else:
            tipo = 'Laboratório'
            # Regras para tags de recursos
            if any(x in nome_lower for x in ['401', '402', '406', 'computação', 'ecomp', 'eletrônica', 'inf']):
                recursos.append('computadores')
            elif 'química' in nome_lower or 'quimica' in nome_lower:
                recursos.append('bancada')
            elif 'física' in nome_lower or 'fisica' in nome_lower:
                recursos.append('equipamentos_fisica')

        dicionario_de_salas[id_unico] = Sala(id_unico, nome_limpo, capacidade, andar, unidade, tipo, recursos)

    return dicionario_de_salas


# ==========================================
# 2. PARSER DE DEMANDAS
# ==========================================
def processar_demandas(caminho_csv):
    # No arquivo enviado, o cabeçalho está na linha 0 (header=0)
    df = pd.read_csv(caminho_csv, sep=';', header=0, on_bad_lines='skip')
    
    # Normaliza colunas para MAIÚSCULO para evitar erros de digitação e espaços
    df.columns = [str(c).strip().upper() for c in df.columns]
    df = df.fillna('')
    
    instancia_entrada = {}        
    lista_professores = set()     
    lista_disciplinas = set()     
    agenda_professores = {}       
    
    for index, row in df.iterrows():
        cod_uc = str(row.get('CÓD. UC', row.get('COD. UC', ''))).strip()
        disciplina = str(row.get('UNIDADE CURRICULAR', '')).strip()
        turma = str(row.get('TURMA', '')).strip()
        professor = str(row.get('DOCENTE', '')).strip()
        
        # Ignora linhas vazias ou repetidas de cabeçalho
        if not disciplina or disciplina.upper() == 'UNIDADE CURRICULAR':
            continue
            
        try: 
            # Busca a coluna de vagas (independente de maiúscula/minúscula)
            vagas_val = row.get('VAGAS', 0)
            vagas = int(float(vagas_val)) if vagas_val != '' else 0
        except: 
            vagas = 0
            
        if professor and professor.lower() not in ['a definir', '', '-', 'nan']:
            lista_professores.add(professor)
            
        if cod_uc and disciplina:
            lista_disciplinas.add(f"{cod_uc} - {disciplina}")
            
        # Tags de recursos necessários
        disc_lower = disciplina.lower()
        recurso = 'nenhum'
        if any(x in disc_lower for x in ['computação', 'algoritmos', 'sistemas', 'programação', 'software']):
            recurso = 'computadores'
        elif 'química' in disc_lower or 'quimica' in disc_lower:
            recurso = 'bancada'

        # Mapeamento de Horários (Desmembramento)
        # Varre as colunas Dia 1/Hor.1, Dia 2/Hor.2, etc.
        for i in range(1, 4):
            col_dia = f'DIA {i}'
            col_hora = f'HOR.{i}'
            
            dia = str(row.get(col_dia, '')).strip()
            horario = str(row.get(col_hora, '')).strip()
            
            if dia and horario and dia.lower() not in ['nan', '']:
                # Gera o ID único do evento para alocação
                id_unico = f"{cod_uc}_{turma}_{dia}_{horario}".replace(" ", "").replace(":", "")
                
                instancia_entrada[id_unico] = Evento(
                    id_unico, cod_uc, disciplina, turma, vagas, professor, dia.lower(), horario, recurso
                )
                
                # Registra para o motor de transições de professores
                if professor and professor.lower() not in ['a definir', '', '-', 'nan']:
                    if professor not in agenda_professores:
                        agenda_professores[professor] = {}
                    if dia not in agenda_professores[professor]:
                        agenda_professores[professor][dia] = []
                    agenda_professores[professor][dia].append((horario, id_unico))
                    
    # Construção da lista de transições (sequência de aulas do mesmo professor no mesmo dia)
    transicoes_professores = []
    for prof, dias in agenda_professores.items():
        for dia, aulas in dias.items():
            # Ordena por horário (ex: 08:00 antes de 10:00)
            aulas_ordenadas = sorted(aulas, key=lambda x: x[0])
            for i in range(len(aulas_ordenadas) - 1):
                transicoes_professores.append({
                    'professor': prof, 
                    'dia': dia,
                    'de_evento': aulas_ordenadas[i][1], 
                    'para_evento': aulas_ordenadas[i+1][1]
                })
                
    return instancia_entrada, sorted(list(lista_professores)), sorted(list(lista_disciplinas)), transicoes_professores