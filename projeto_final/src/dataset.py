import pandas as pd
import os
from cleaning import normalizar_codigo_uc

def processar_salas_para_interim(path_raw, path_interim):
    # Lemos normalmente
    df = pd.read_csv(path_raw, sep=';', header=1)
    
    colunas_desejadas = [
        'Data da informação', 'Unidade (Talim ou Parque Tecnológico)', 'Sala/Laboratório',
        'Quantidade de carteiras de alunos 2026', 'Quantidade de cadeiras (diversos modelos e alturas)',
        'Mesas de computadores individuais', 'Mesas diversas', 'Quantidade de computadores',
        'Quantidade de projetores', 'Televisores', 'Microondas', 'Geladeiras'
    ]

    termos_proibidos = [
        'biblioteca', 'hall', 'coordena', 'quadra', 'emergência', 
        'sesmt', 'bombeiro', 'cantina', 'lanchonete', 'docentes', 
        'recepção', 'restaurante', 'refeitório', 'servidores'
    ]
    
    registros_filtrados = []
    for _, row in df.iterrows():
        nome_bruto = str(row.get('Sala/Laboratório', '')).strip()
        if not nome_bruto or nome_bruto.lower() == 'nan': continue
        if any(termo in nome_bruto.lower() for termo in termos_proibidos): continue
        if 'Parque Tecnológico' in str(row.get('Unidade (Talim ou Parque Tecnológico)')) and 'Videoconferência' in nome_bruto:
            continue

        linha_limpa = {col: (row.get(col, '---') if pd.notna(row.get(col)) else '---') for col in colunas_desejadas}
        registros_filtrados.append(linha_limpa)

    pd.DataFrame(registros_filtrados, columns=colunas_desejadas).to_csv(path_interim, sep=';', index=False, encoding='utf-8')
    return len(registros_filtrados)

def processar_agendamentos_para_interim(path_raw, path_interim):
    # O PULO DO GATO: na_filter=False impede que a Turma "NA" vire NaN e que inteiros virem float
    df = pd.read_csv(path_raw, sep=';', header=1, dtype=str, na_filter=False)
    
    df.columns = [str(c).strip() for c in df.columns]
    registros_achatados = []

    for _, row in df.iterrows():
        disciplina = str(row.get('UNIDADE CURRICULAR', '')).strip()
        
        if not disciplina or disciplina.upper() == 'UNIDADE CURRICULAR' or 'Atividades de extensão' in disciplina:
            continue

        cod_uc = normalizar_codigo_uc(row.get('CÓD. UC', ''))
        turma = str(row.get('TURMA', '')).strip()
        
        # Garante que vagas seja um inteiro limpo
        vagas_str = str(row.get('Vagas', '0')).strip()
        vagas = int(float(vagas_str)) if vagas_str else 0
        
        docente = str(row.get('DOCENTE', '')).strip()
        
        for i in range(1, 4):
            dia = str(row.get(f'Dia {i}', '')).strip()
            hor = str(row.get(f'Hor.{i}', '')).strip()
            
            if dia and hor:
                registros_achatados.append({
                    'CÓD. UC': cod_uc,
                    'UNIDADE CURRICULAR': disciplina,
                    'TURMA': turma,
                    'VAGAS': vagas,
                    'DOCENTE': docente,
                    'DIA': dia.lower(),
                    'HORARIO': hor
                })

    df_interim = pd.DataFrame(registros_achatados)
    df_interim.to_csv(path_interim, sep=';', index=False, encoding='utf-8')
    
    return len(df_interim)