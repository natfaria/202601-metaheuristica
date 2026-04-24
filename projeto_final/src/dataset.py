import pandas as pd
import os
import re
from cleaning import normalizar_codigo_uc

def processar_salas_para_interim(path_raw, path_interim):
    df = pd.read_csv(path_raw, sep=';', header=1)
    
    colunas_desejadas = [
        'Data da informação', 'Unidade (Talim ou Parque Tecnológico)', 'Sala/Laboratório',
        'Quantidade de carteiras de alunos 2026', 'Quantidade de cadeiras (diversos modelos e alturas)',
        'Mesas de computadores individuais', 'Mesas diversas', 'Quantidade de computadores',
        'Quantidade de projetores', 'Televisores', 'Microondas', 'Geladeiras'
    ]

    termos_proibidos = ['biblioteca', 'hall', 'coordena', 'quadra', 'emergência', 'sesmt', 'bombeiro', 'cantina', 'lanchonete', 'docentes', 'recepção', 'restaurante', 'refeitório', 'servidores']
    
    registros = []
    for _, row in df.iterrows():
        nb = str(row.get('Sala/Laboratório', '')).strip()
        if not nb or nb.lower() == 'nan': continue
        if any(t in nb.lower() for t in termos_proibidos): continue
        if 'Parque' in str(row.get('Unidade (Talim ou Parque Tecnológico)')) and 'Videoconferência' in nb: continue
        registros.append({col: (row.get(col, '---') if pd.notna(row.get(col)) else '---') for col in colunas_desejadas})

    pd.DataFrame(registros, columns=colunas_desejadas).to_csv(path_interim, sep=';', index=False, encoding='utf-8')
    return len(registros)

def processar_agendamentos_para_interim(path_raw, path_interim):
    df = pd.read_csv(path_raw, sep=';', header=1, dtype=str, na_filter=False)
    df.columns = [str(c).strip() for c in df.columns]
    
    registros_achatados = []

    for idx_row, row in df.iterrows():
        disciplina = str(row.get('UNIDADE CURRICULAR', '')).strip()
        if not disciplina or disciplina.upper() == 'UNIDADE CURRICULAR' or 'Atividades de extensão' in disciplina:
            continue

        cod_uc = normalizar_codigo_uc(row.get('CÓD. UC', ''))
        turma = str(row.get('TURMA', '')).strip()
        vagas_str = str(row.get('Vagas', '0')).strip()
        vagas = int(float(vagas_str)) if vagas_str else 0
        docente = str(row.get('DOCENTE', '')).strip()
        
        # Coleta a anotação da secretaria e separa por barras
        alocacao_raw = str(row.get('RESERVADO SECRETARIA', '')).strip()
        partes_alocacao = [p.strip() for p in alocacao_raw.split('/') if p.strip()]

        for i in range(1, 4):
            dia = str(row.get(f'Dia {i}', '')).strip().lower()
            hor = str(row.get(f'Hor.{i}', '')).strip()
            
            if dia and hor and dia != 'nan':
                salas_para_o_dia = []
                
                # Lógica de direcionamento genérico
                if not partes_alocacao:
                    salas_para_o_dia.append('---')
                else:
                    for p in partes_alocacao:
                        # Verifica se a string possui um dia entre parênteses (ex: (QUA))
                        match_dia = re.search(r'\((seg|ter|qua|qui|sex|sab)\)', p, re.IGNORECASE)
                        if match_dia:
                            if match_dia.group(1).lower() == dia:
                                salas_para_o_dia.append(p)
                        else:
                            # Sem dia especificado, aplica-se a todos os dias desta linha (Clonagem)
                            salas_para_o_dia.append(p)

                # Garantia de criação do evento caso nenhuma regra corresponda
                if not salas_para_o_dia:
                    salas_para_o_dia.append('---')

                # Cada sala necessária gera uma linha no interim
                for sala_hist in salas_para_o_dia:
                    registros_achatados.append({
                        'ID_AGRUPADOR': idx_row, # Link para reconstrução de eventos múltiplos
                        'CÓD. UC': cod_uc,
                        'UNIDADE CURRICULAR': disciplina,
                        'TURMA': turma,
                        'VAGAS': vagas,
                        'DOCENTE': docente,
                        'DIA': dia,
                        'HORARIO': hor,
                        'ALOCACAO_HISTORICA': sala_hist
                    })

    df_interim = pd.DataFrame(registros_achatados)
    df_interim.to_csv(path_interim, sep=';', index=False, encoding='utf-8')
    return len(df_interim)