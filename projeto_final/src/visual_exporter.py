"""
Visual exporter para timetabling — Gera visualizações de grade horária por sala e por professor.

Utiliza pandas para transformar alocações em DataFrames e tabulate para formatação.
"""

import pandas as pd
from tabulate import tabulate
from pathlib import Path
from datetime import datetime


def _extrair_dados_alocacao(decoder, eventos, salas, periodo_por_slot, slots_por_dia):
    """
    Extrai dados de alocação em formato tabular.
    
    Returns
    -------
    list[dict]
        Lista com dicionários contendo: id_evento, evento_nome, professor, sala_id, 
        sala_nome, dia, horario, vagas, tipo_sala, capacidade_sala, unidade
    """
    dados = []
    
    for evento in eventos:
        alocacao = decoder.alocacao_atual.get(evento.id_evento)
        if alocacao is None:
            continue  # Evento não alocado
        
        id_sala, id_temporal = alocacao
        sala = salas.get(id_sala)
        if sala is None:
            continue
        
        # Calcula dia e horário a partir do id_temporal
        dia_num = id_temporal // slots_por_dia  # 0=seg, 1=ter, ..., 5=sab
        slot_num = id_temporal % slots_por_dia
        horario = periodo_por_slot.get(slot_num, "??:??")
        
        dias_nomes = ["SEG", "TER", "QUA", "QUI", "SEX", "SAB"]
        dia_nome = dias_nomes[dia_num] if 0 <= dia_num < 6 else f"DIA_{dia_num}"
        
        dados.append({
            'id_evento': evento.id_evento,
            'disciplina': evento.disciplina[:30],  # Truncar para não ficar muito longo
            'professor': evento.professor[:20] if evento.professor else "",
            'id_sala': id_sala,
            'sala_nome': sala.nome[:40],
            'dia': dia_nome,
            'dia_num': dia_num,
            'horario': horario,
            'slot': slot_num,
            'vagas': evento.vagas,
            'tipo_sala': sala.tipo,
            'capacidade_sala': sala.capacidade,
            'unidade': sala.unidade,
        })
    
    return dados


def _criar_tabela_sala(dados_sala, horarios_unicos):
    """
    Cria tabela formatada para uma sala específica.
    
    Parameters
    ----------
    dados_sala : list[dict]
        Dados de alocação filtrando por sala
    horarios_unicos : list[str]
        Lista de horários em ordem
    
    Returns
    -------
    str
        Tabela formatada com dias como colunas
    """
    # Pivot: índice = horário, colunas = dia
    df = pd.DataFrame(dados_sala)
    
    # Criar string de evento para cada linha
    df['evento_str'] = df['disciplina'] + ' (' + df['professor'] + ')'
    
    # Agrupar por horário e dia
    pivot = df.groupby(['horario', 'dia']).apply(
        lambda x: ' | '.join(x['evento_str'].tolist()),
        include_groups=False
    ).unstack(fill_value='[Livre]')
    
    # Reordenar colunas por ordem de dia
    dias_ordem = ['SEG', 'TER', 'QUA', 'QUI', 'SEX', 'SAB']
    colunas_existentes = [d for d in dias_ordem if d in pivot.columns]
    pivot = pivot[colunas_existentes]
    
    # Reordenar linhas por horário
    if 'horario' not in pivot.index.names:
        pivot = pivot.sort_index(key=lambda x: pd.Categorical(x, categories=horarios_unicos, ordered=True))
    
    return pivot


def exportar_visualizacao_por_sala(decoder, eventos, salas, periodo_por_slot, 
                                   slots_por_dia, output_file_pq, output_file_talim):
    """
    Exporta visualização de grade horária por sala (visão matriz).
    
    Cria dois arquivos: um para Parque Tecnológico e outro para TALIM.
    Cada sala é exibida como uma matriz com dias (colunas) e horários (linhas).
    
    Parameters
    ----------
    decoder : TimetableDecoder
        Solução a visualizar
    eventos : list[Evento]
        Lista de eventos
    salas : dict[str, Sala]
        Dicionário de salas
    periodo_por_slot : dict[int, str]
        Mapa {slot_id: "HH:MM"}
    slots_por_dia : int
        Número de slots por dia
    output_file_pq : str
        Caminho arquivo saída Parque Tecnológico
    output_file_talim : str
        Caminho arquivo saída TALIM
    """
    
    # Extrai dados
    dados_brutos = _extrair_dados_alocacao(decoder, eventos, salas, periodo_por_slot, slots_por_dia)
    
    if not dados_brutos:
        print("⚠ Nenhuma alocação encontrada para visualização")
        return
    
    # Horários únicos em ordem
    df_temp = pd.DataFrame(dados_brutos)
    horarios_unicos = sorted(df_temp['horario'].unique())
    
    # Separar por unidade
    dados_pq = [d for d in dados_brutos if d['unidade'] == 'Parque Tecnológico']
    dados_talim = [d for d in dados_brutos if d['unidade'] == 'TALIM']
    
    # Exportar Parque Tecnológico
    _exportar_por_unidade(dados_pq, output_file_pq, "Parque Tecnológico", horarios_unicos)
    
    # Exportar TALIM
    _exportar_por_unidade(dados_talim, output_file_talim, "TALIM", horarios_unicos)


def _exportar_por_unidade(dados, output_file, nome_unidade, horarios_unicos):
    """
    Exporta visualização para uma unidade (Parque ou TALIM).
    
    Parameters
    ----------
    dados : list[dict]
        Dados de alocação já filtrados por unidade
    output_file : str
        Caminho do arquivo de saída
    nome_unidade : str
        Nome da unidade (para exibição)
    horarios_unicos : list[str]
        Horários em ordem
    """
    
    if not dados:
        with open(output_file, 'w', encoding='utf-8') as f:
            f.write(f"\n{'='*80}\n")
            f.write(f"VISUALIZAÇÃO DE GRADE HORÁRIA — {nome_unidade}\n")
            f.write(f"{'='*80}\n\n")
            f.write(f"Nenhuma alocação encontrada em {nome_unidade}\n")
        return
    
    # Agrupar por sala
    df_dados = pd.DataFrame(dados)
    salas_ids = sorted(df_dados['id_sala'].unique())
    
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write(f"\n{'='*80}\n")
        f.write(f"VISUALIZAÇÃO DE GRADE HORÁRIA — {nome_unidade}\n")
        f.write(f"Gerado em: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}\n")
        f.write(f"{'='*80}\n\n")
        
        for id_sala in salas_ids:
            dados_sala = [d for d in dados if d['id_sala'] == id_sala]
            if not dados_sala:
                continue
            
            # Info da sala
            primeira_linha = dados_sala[0]
            sala_nome = primeira_linha['sala_nome']
            capacidade = primeira_linha['capacidade_sala']
            tipo_sala = primeira_linha['tipo_sala']
            
            # Cabeçalho da sala
            f.write(f"\n{'='*80}\n")
            f.write(f"SALA: {id_sala} - {sala_nome} ")
            f.write(f"(Capacidade: {capacidade} | Tipo: {tipo_sala})\n")
            f.write(f"{'='*80}\n\n")
            
            # Criar tabela
            try:
                df_sala = pd.DataFrame(dados_sala)
                
                # Criar matriz: índice=horário, colunas=dia
                matriz_dados = []
                for horario in horarios_unicos:
                    linha = {'HORÁRIO': horario}
                    
                    dias_ordem = ['SEG', 'TER', 'QUA', 'QUI', 'SEX', 'SAB']
                    for dia in dias_ordem:
                        evento_dia = df_sala[(df_sala['horario'] == horario) & (df_sala['dia'] == dia)]
                        
                        if evento_dia.empty:
                            linha[dia] = '[Livre]'
                        else:
                            # Juntar múltiplos eventos se houver conflito
                            eventos_str = []
                            for _, row in evento_dia.iterrows():
                                evt_info = f"{row['disciplina']}\n({row['professor']})"
                                eventos_str.append(evt_info)
                            linha[dia] = '\n---\n'.join(eventos_str)
                    
                    matriz_dados.append(linha)
                
                # Exibir tabela com tabulate
                tabela_str = tabulate(
                    matriz_dados,
                    headers='keys',
                    tablefmt='grid',
                    maxcolwidths=[15, 20, 20, 20, 20, 20, 20]
                )
                f.write(tabela_str)
                f.write("\n\n")
                
            except Exception as e:
                f.write(f"⚠ Erro ao processar sala {id_sala}: {e}\n\n")


def exportar_visualizacao_por_professor(decoder, eventos, salas, periodo_por_slot,
                                        slots_por_dia, output_file):
    """
    Exporta visualização de grade horária por professor.
    
    Cria arquivo com visão de cada professor em uma matriz com dias (colunas)
    e horários (linhas).
    
    Parameters
    ----------
    decoder : TimetableDecoder
        Solução a visualizar
    eventos : list[Evento]
        Lista de eventos
    salas : dict[str, Sala]
        Dicionário de salas
    periodo_por_slot : dict[int, str]
        Mapa {slot_id: "HH:MM"}
    slots_por_dia : int
        Número de slots por dia
    output_file : str
        Caminho arquivo saída
    """
    
    # Extrai dados
    dados_brutos = _extrair_dados_alocacao(decoder, eventos, salas, periodo_por_slot, slots_por_dia)
    
    if not dados_brutos:
        print("⚠ Nenhuma alocação encontrada para visualização")
        return
    
    # Horários únicos em ordem
    df_temp = pd.DataFrame(dados_brutos)
    horarios_unicos = sorted(df_temp['horario'].unique())
    
    # Agrupar por professor
    df_dados = pd.DataFrame(dados_brutos)
    professores = sorted([p for p in df_dados['professor'].unique() if p.strip()])
    
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write(f"\n{'='*80}\n")
        f.write(f"VISUALIZAÇÃO DE GRADE HORÁRIA — POR PROFESSOR\n")
        f.write(f"Gerado em: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}\n")
        f.write(f"{'='*80}\n\n")
        
        for professor in professores:
            dados_prof = [d for d in dados_brutos if d['professor'] == professor]
            if not dados_prof:
                continue
            
            f.write(f"\n{'='*80}\n")
            f.write(f"PROFESSOR: {professor}\n")
            f.write(f"{'='*80}\n\n")
            
            try:
                df_prof = pd.DataFrame(dados_prof)
                
                # Criar matriz: índice=horário, colunas=dia
                matriz_dados = []
                for horario in horarios_unicos:
                    linha = {'HORÁRIO': horario}
                    
                    dias_ordem = ['SEG', 'TER', 'QUA', 'QUI', 'SEX', 'SAB']
                    for dia in dias_ordem:
                        evento_dia = df_prof[(df_prof['horario'] == horario) & (df_prof['dia'] == dia)]
                        
                        if evento_dia.empty:
                            linha[dia] = '[Livre]'
                        else:
                            # Juntar múltiplos eventos se houver
                            eventos_str = []
                            for _, row in evento_dia.iterrows():
                                evt_info = f"{row['disciplina']}\nSala: {row['sala_nome']}"
                                eventos_str.append(evt_info)
                            linha[dia] = '\n---\n'.join(eventos_str)
                    
                    matriz_dados.append(linha)
                
                # Exibir tabela
                tabela_str = tabulate(
                    matriz_dados,
                    headers='keys',
                    tablefmt='grid',
                    maxcolwidths=[15, 20, 20, 20, 20, 20, 20]
                )
                f.write(tabela_str)
                f.write("\n\n")
                
            except Exception as e:
                f.write(f"⚠ Erro ao processar professor {professor}: {e}\n\n")
