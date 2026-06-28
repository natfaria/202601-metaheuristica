"""Etapas de ingestao e flattening para gerar dados intermediarios.

O modulo transforma planilhas brutas de inventario e agendamento em tabelas
intermediarias mais regulares, adequadas para a construcao da instancia de
otimizacao de horarios universitarios. O foco aqui e remover ruido de entrada e
achatar eventos compostos em registros atomicos por dia, horario e alocacao
historica.

Functions
processar_salas_para_interim
    Filtra e padroniza o inventario bruto de salas e laboratorios.
processar_agendamentos_para_interim
    Converte a grade bruta em eventos achatados para o pipeline.
"""

import pandas as pd
import re

from data_pipeline.cleaning import (
    normalizar_codigo_uc,
    normalizar_timeslot,
    corrigir_turma,
    inferir_recurso,
    detectar_lab_especifico,
    extrair_capacidade_sala,
)

# Mapa de dias para índices (para comparação de ranges)
DIAS_INDEX = {
    'seg': 0,
    'ter': 1,
    'qua': 2,
    'qui': 3,
    'sex': 4,
    'sab': 5
}

def dia_esta_no_range(dia_atual, pattern):
    """Verifica se um dia está dentro de um padrão de range como (SEG-QUA).
    
    Parameters
    ----------
    dia_atual : str
        Dia atual (seg, ter, qua, qui, sex, sab)
    pattern : str
        String com potencial padrão de range, ex: "(SEG-QUA)"
        
    Returns
    -------
    bool
        True se o dia_atual está dentro do range especificado no pattern
    """
    # Tenta extrair range pattern como (DIA-DIA)
    match = re.search(r'\((\w{3})-(\w{3})\)', pattern, re.IGNORECASE)
    if not match:
        return False
    
    dia1 = match.group(1).lower()
    dia2 = match.group(2).lower()
    
    if dia1 not in DIAS_INDEX or dia2 not in DIAS_INDEX:
        return False
    
    idx1 = DIAS_INDEX[dia1]
    idx2 = DIAS_INDEX[dia2]
    dia_idx = DIAS_INDEX.get(dia_atual.lower())
    
    if dia_idx is None:
        return False
    
    # Verifica se está dentro do range (inclusive)
    return idx1 <= dia_idx <= idx2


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
        'capacidade', 'Quantidade de cadeiras (diversos modelos e alturas)',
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
        
        # Aplica a cascata de extração de capacidade
        capacidade_final = extrair_capacidade_sala(row)
        
        registro = {}
        for col in colunas_desejadas:
            if col == 'capacidade':
                registro[col] = capacidade_final
            else:
                registro[col] = (row.get(col, '---') if pd.notna(row.get(col)) else '---')
        registros.append(registro)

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
        disciplina_raw = str(row.get('UNIDADE CURRICULAR', '')).strip()
        if not disciplina_raw or disciplina_raw.upper() == 'UNIDADE CURRICULAR' or 'Atividades de extensão' in disciplina_raw:
            continue

        # Extrai créditos entre parênteses e remove do nome da disciplina
        import re as _re
        match_creditos = _re.search(r'\((\d+)\)\s*$', disciplina_raw)
        if match_creditos:
            creditos = int(match_creditos.group(1))
            disciplina = disciplina_raw[:match_creditos.start()].strip()
        else:
            creditos = 0
            disciplina = disciplina_raw
        
        # Extrai número do termo (ex: "TERMO 1" -> 1)
        termo_raw = str(row.get('TERMO', '')).strip().upper()
        match_termo = _re.search(r'\d+', termo_raw)
        termo = int(match_termo.group(0)) if match_termo else 0

        cod_uc = normalizar_codigo_uc(row.get('CÓD. UC', ''))
        turma = str(row.get('TURMA', '')).strip()
        vagas_str = str(row.get('Vagas', '0')).strip()
        vagas = int(float(vagas_str)) if vagas_str else 0
        docente = str(row.get('DOCENTE', '')).strip()
        nivel_curso = str(
            row.get('NIVEL_CURSO', '')
            or row.get('NÍVEL_CURSO', '')
            or row.get('NIVEL', '')
            or row.get('NÍVEL', '')
            or row.get('TIPO_CURSO', '')
        ).strip()
        
        # Separa anotacoes compostas da secretaria para redistribuir por dia.
        alocacao_raw = str(row.get('RESERVADO SECRETARIA', '')).strip()
        partes_alocacao = [p.strip() for p in alocacao_raw.split('/') if p.strip()]

        for i in range(1, 4):
            dia_raw = str(row.get(f'Dia {i}', '')).strip().lower()
            hor_raw = str(row.get(f'Hor.{i}', '')).strip()

            slot = normalizar_timeslot(dia_raw, hor_raw, turma)
            if slot is None:
                # Slot inválido ou fora da grade institucional: descarta com aviso
                if dia_raw and dia_raw not in ('nan', '') and hor_raw and hor_raw not in ('nan', ''):
                    print(f"[AVISO] Slot fora da grade ignorado: {disciplina} | {docente} | {dia_raw} {hor_raw}")
                continue

            dia, hor = slot
            turma_corrigida = corrigir_turma(turma, hor)

            if turma_corrigida != turma and turma not in ('nan', '', '---'):
                print(f"[CORREÇÃO] Turma ajustada: '{turma}' -> '{turma_corrigida}' | {disciplina} | {dia} {hor}")

            salas_para_o_dia = []

            # Replica a alocacao historica quando nao ha um dia explicito.
            if not partes_alocacao:
                salas_para_o_dia.append('---')
            else:
                for p in partes_alocacao:
                    # Padrão composto "(dia HH:MM h)" ou "(dia HH h)" — dia E hora especificados.
                    # Cobre "SL305 (SEG 15:30 h)" e "SL304 (SEG 19 h)": hora pode ser
                    # "HH:MM" ou apenas "HH", seguida opcionalmente de " h".
                    match_dia_hora = re.search(
                        r'\((seg|ter|qua|qui|sex|sab)\s+(\d{1,2})(?::(\d{2}))?\s*h?\)',
                        p, re.IGNORECASE
                    )
                    match_dia_only = re.search(r'\((seg|ter|qua|qui|sex|sab)\)', p, re.IGNORECASE)
                    match_range = re.search(r'\((\w{3})-(\w{3})\)', p, re.IGNORECASE)

                    if match_dia_hora:
                        part_dia = match_dia_hora.group(1).lower()
                        hh = match_dia_hora.group(2).zfill(2)
                        mm = (match_dia_hora.group(3) or '00').zfill(2)
                        part_hor = f"{hh}:{mm}"
                        if part_dia == dia and part_hor == hor:
                            salas_para_o_dia.append(p)
                    elif match_range:
                        # Padrão de range "(DIA-DIA)" — sala disponível nesse intervalo de dias.
                        if dia_esta_no_range(dia, p):
                            salas_para_o_dia.append(p)
                    elif match_dia_only:
                        # Padrão simples "(dia)" — apenas o dia especificado.
                        if match_dia_only.group(1).lower() == dia:
                            salas_para_o_dia.append(p)
                    else:
                        # Sem restrição de dia/hora — a sala vale para todos os slots da linha.
                        salas_para_o_dia.append(p)

            # Mantem o evento na instancia mesmo sem correspondencia explicita de sala.
            if not salas_para_o_dia:
                salas_para_o_dia.append('---')

            # O flattening final gera um registro por combinacao dia-horario-sala.
            for sala_hist in salas_para_o_dia:
                # Detecta recurso exigido e lab especifico ja no interim
                recurso_exigido = inferir_recurso(disciplina, sala_hist)
                lab_especifico = detectar_lab_especifico(disciplina, sala_hist)
                
                registros_achatados.append({
                    'ID_AGRUPADOR': idx_row,
                    'TERMO': termo,
                    'CÓD. UC': cod_uc,
                    'UNIDADE CURRICULAR': disciplina,
                    'CREDITOS': creditos,
                    'TURMA': turma_corrigida,
                    'NIVEL_CURSO': nivel_curso,
                    'VAGAS': vagas,
                    'DOCENTE': docente,
                    'DIA': dia,
                    'HORARIO': hor,
                    'ALOCACAO_HISTORICA': sala_hist,
                    'RECURSO_EXIGIDO': recurso_exigido,
                    'LAB_ESPECIFICO': lab_especifico
                })

    df_interim = pd.DataFrame(registros_achatados)
    df_interim.to_csv(path_interim, sep=';', index=False, encoding='utf-8')
    return len(df_interim)