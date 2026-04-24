import pandas as pd
import os
from cleaning import extrair_id_e_andar, limpar_nome_sala, mapear_recursos, inferir_recurso_por_nome

def gerar_salas_processed(path_interim, path_processed):
    """
    Transforma os dados intermediários de salas na estrutura final processada.
    Extrai ID, andar, limpa nomes e mapeia recursos em tags.
    """
    df = pd.read_csv(path_interim, sep=';')
    processados = []
    
    for _, row in df.iterrows():
        nome_bruto = str(row['Sala/Laboratório'])
        id_sala, andar = extrair_id_e_andar(nome_bruto)
        
        processados.append({
            'id_sala': id_sala,
            'nome_exibicao': limpar_nome_sala(nome_bruto),
            'capacidade': row['Quantidade de carteiras de alunos 2026'],
            'andar': andar,
            'unidade': 'PQ' if 'Parque' in str(row['Unidade (Talim ou Parque Tecnológico)']) else 'TALIM',
            'tipo': 'Laboratório' if 'lab' in nome_bruto.lower() else 'Teórica',
            'recursos': mapear_recursos(row)
        })
        
    df_final = pd.DataFrame(processados)
    df_final.to_csv(path_processed, sep=';', index=False, encoding='utf-8')
    return len(df_final)

def gerar_eventos_processed(path_interim, path_processed_dir):
    """
    Gera a instância de eventos e as listas únicas de disciplinas e professores.
    O resultado é salvo na pasta data/processed.
    """
    df = pd.read_csv(path_interim, sep=';')
    
    # 1. Geração da Instância de Eventos (eventos_processados.csv)
    eventos_processados = []
    for idx, row in df.iterrows():
        disciplina = str(row['UNIDADE CURRICULAR'])
        eventos_processados.append({
            'id_evento': idx,
            'cod_uc': row['CÓD. UC'],
            'disciplina': disciplina,
            'turma': row['TURMA'],
            'vagas': row['VAGAS'],
            'professor': row['DOCENTE'],
            'dia': row['DIA'],
            'horario': row['HORARIO'],
            'recurso_exigido': inferir_recurso_por_nome(disciplina)
        })
    
    df_ev = pd.DataFrame(eventos_processados)
    df_ev.to_csv(os.path.join(path_processed_dir, 'eventos_processados.csv'), sep=';', index=False, encoding='utf-8')

    # 2. Geração da Lista de Disciplinas (lista_disciplinas.csv)
    # Formato: "Código - Nome"
    df_ev['uc_identificador'] = df_ev['cod_uc'].astype(str) + " - " + df_ev['disciplina']
    lista_disciplinas = sorted(df_ev['uc_identificador'].unique())
    pd.Series(lista_disciplinas).to_csv(
        os.path.join(path_processed_dir, 'lista_disciplinas.csv'), 
        index=False, header=['disciplina'], encoding='utf-8'
    )

    # 3. Geração da Lista de Professores (lista_professores.csv)
    # Filtra nomes inválidos ou não definidos
    professores_validos = df_ev[~df_ev['professor'].isin(['A Definir', '', 'nan', '---'])]['professor'].unique()
    lista_professores = sorted(professores_validos)
    pd.Series(lista_professores).to_csv(
        os.path.join(path_processed_dir, 'lista_professores.csv'), 
        index=False, header=['professor'], encoding='utf-8'
    )

    return len(df_ev), len(lista_disciplinas), len(lista_professores)