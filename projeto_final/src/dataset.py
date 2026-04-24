"""Etapas de ingestao e flattening para gerar dados intermediarios.

O modulo transforma planilhas brutas de inventario e agendamento em tabelas
intermediarias mais regulares, adequadas para a construcao da instancia de
otimizacao de horarios universitarios. O foco aqui e remover ruido de entrada e
achatar eventos compostos em registros atomicos por dia, horario e alocacao
historica.

Functions
---------
processar_salas_para_interim
    Filtra e padroniza o inventario bruto de salas e laboratorios.
processar_agendamentos_para_interim
    Converte a grade bruta em eventos achatados para o pipeline.
"""

import pandas as pd
import os
import re
from cleaning import normalizar_codigo_uc

def processar_salas_para_interim(path_raw, path_interim):
    """Gera o dataset intermediario de salas a partir do CSV bruto.

    Parameters
    ----------
    path_raw : str
        Caminho para o arquivo bruto de inventario de salas.
    path_interim : str
        Caminho de saida do arquivo intermediario padronizado.

    Returns
    -------
    int
        Quantidade de registros de salas mantidos apos limpeza e filtragem.
    """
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
        # Descarta espacos nao alocaveis que aparecem no inventario administrativo.
        if any(t in nb.lower() for t in termos_proibidos): continue
        if 'Parque' in str(row.get('Unidade (Talim ou Parque Tecnológico)')) and 'Videoconferência' in nb: continue
        registros.append({col: (row.get(col, '---') if pd.notna(row.get(col)) else '---') for col in colunas_desejadas})

    pd.DataFrame(registros, columns=colunas_desejadas).to_csv(path_interim, sep=';', index=False, encoding='utf-8')
    return len(registros)

def processar_agendamentos_para_interim(path_raw, path_interim):
    """Achata o agendamento bruto em eventos elementares da instancia.

    Parameters
    ----------
    path_raw : str
        Caminho para a planilha bruta de agendamentos academicos.
    path_interim : str
        Caminho de saida do CSV intermediario com eventos achatados.

    Returns
    -------
    int
        Numero de registros produzidos apos a expansao por dia, horario e sala.

    Notes
    -----
    Esta etapa realiza o flattening da grade original. Uma unica linha pode
    gerar varios eventos quando possui multiplos dias, horarios ou salas
    historicas associadas.
    """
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
        
        # Separa anotacoes compostas da secretaria para redistribuir por dia.
        alocacao_raw = str(row.get('RESERVADO SECRETARIA', '')).strip()
        partes_alocacao = [p.strip() for p in alocacao_raw.split('/') if p.strip()]

        for i in range(1, 4):
            dia = str(row.get(f'Dia {i}', '')).strip().lower()
            hor = str(row.get(f'Hor.{i}', '')).strip()
            
            if dia and hor and dia != 'nan':
                salas_para_o_dia = []
                
                # Replica a alocacao historica quando nao ha um dia explicito.
                if not partes_alocacao:
                    salas_para_o_dia.append('---')
                else:
                    for p in partes_alocacao:
                        # Respeita anotacoes no formato "sala (dia)" sem perder casos genericos.
                        match_dia = re.search(r'\((seg|ter|qua|qui|sex|sab)\)', p, re.IGNORECASE)
                        if match_dia:
                            if match_dia.group(1).lower() == dia:
                                salas_para_o_dia.append(p)
                        else:
                            # Sem dia especificado, a mesma sala alimenta todos os slots da linha.
                            salas_para_o_dia.append(p)

                # Mantem o evento na instancia mesmo sem correspondencia explicita de sala.
                if not salas_para_o_dia:
                    salas_para_o_dia.append('---')

                # O flattening final gera um registro por combinacao dia-horario-sala.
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