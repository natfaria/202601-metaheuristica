"""Geracao de atributos finais da instancia de timetabling.

Este modulo converte os dados intermediarios em artefatos processados usados
pela meta-heuristica. As saidas incluem o inventario final de salas, a lista de
eventos da instancia de otimizacao e catalogos auxiliares de disciplinas e
professores.

Functions
---------
gerar_salas_processed
    Construi o cadastro final de salas com atributos operacionais.
gerar_eventos_processed
    Materializa eventos, disciplinas e professores da instancia.
"""

import pandas as pd
import os
from cleaning import (
    extrair_id_e_andar, 
    limpar_nome_sala, 
    mapear_recursos, 
    inferir_recurso,
    decompor_disciplina
)

def gerar_salas_processed(path_interim, path_processed):
    """Produz o cadastro final de salas para o motor de alocacao.

    Parameters
    ----------
    path_interim : str
        Caminho do arquivo intermediario de salas filtradas.
    path_processed : str
        Caminho do CSV final com as salas processadas.

    Returns
    -------
    int
        Quantidade de salas exportadas para a instancia de otimizacao.
    """
    df = pd.read_csv(path_interim, sep=';', dtype=str, na_filter=False)
    processados = []
    
    for _, row in df.iterrows():
        nome_bruto = row['Sala/Laboratório']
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
    """Gera os arquivos processados que representam a instancia academica.

    Parameters
    ----------
    path_interim : str
        Caminho do CSV intermediario de agendamentos achatados.
    path_processed_dir : str
        Diretorio em que os artefatos processados serao gravados.

    Returns
    -------
    tuple[int, int, int]
        Quantidades de eventos, disciplinas unicas e professores unicos
        materializados pelo pipeline.
    """
    df = pd.read_csv(path_interim, sep=';', dtype=str, na_filter=False)
    
    eventos_processados = []
    for idx, row in df.iterrows():
        disciplina_full = row['UNIDADE CURRICULAR']
        aloc_hist = row['ALOCACAO_HISTORICA']
        
        eventos_processados.append({
            'id_evento': idx,
            # Preserva o vinculo entre clones do mesmo evento academico.
            'id_agrupador': row['ID_AGRUPADOR'], # Chave fundamental para a meta-heurística
            'cod_uc': row['CÓD. UC'],
            'disciplina': disciplina_full,
            'turma': row['TURMA'],
            'vagas': row['VAGAS'],
            'professor': row['DOCENTE'],
            'dia': row['DIA'],
            'horario': row['HORARIO'],
            'recurso_exigido': inferir_recurso(disciplina_full, aloc_hist),
            'alocacao_historica': aloc_hist
        })
    
    df_ev = pd.DataFrame(eventos_processados)
    df_ev.to_csv(os.path.join(path_processed_dir, 'eventos_processados.csv'), sep=';', index=False, encoding='utf-8')

    # Construi um catalogo sintetico de disciplinas a partir das chaves de eventos.
    ucs_unicas = df_ev['cod_uc'].astype(str) + " - " + df_ev['disciplina']
    dados_disciplinas = [{'id_disciplina': d[0], 'nome': d[1], 'creditos': d[2]} for d in [decompor_disciplina(uc) for uc in sorted(ucs_unicas.unique())]]
    pd.DataFrame(dados_disciplinas).to_csv(os.path.join(path_processed_dir, 'lista_disciplinas.csv'), index=False, sep=';', encoding='utf-8')

    # Filtra placeholders antes de montar o conjunto de professores da instancia.
    professores = df_ev[~df_ev['professor'].isin(['A Definir', '', 'nan', '---'])]['professor'].unique()
    pd.Series(sorted(professores)).to_csv(os.path.join(path_processed_dir, 'lista_professores.csv'), index=False, header=['professor'], encoding='utf-8')

    return len(df_ev), len(dados_disciplinas), len(professores)