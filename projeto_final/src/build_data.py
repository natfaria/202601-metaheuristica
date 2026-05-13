"""Script de orquestracao do pipeline de dados do timetabling.

O objetivo deste modulo e executar, em ordem, as etapas de leitura dos arquivos
brutos, geracao dos datasets intermediarios e construcao dos artefatos finais da
instancia de otimizacao. Ele tambem imprime verificacoes visuais uteis para
inspecionar casos de flattening e clonagem de eventos.

Functions
---------
main
    Coordena toda a geracao de dados em ``data/raw``, ``data/interim`` e
    ``data/processed``.
"""

import os
import sys
import pandas as pd

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from dataset import processar_salas_para_interim, processar_agendamentos_para_interim
from features import gerar_salas_processed, gerar_eventos_processed


def gerar_distancias(path_wide: str, path_criterio: str, path_out: str) -> None:
    """Converte a matriz de distancias de formato wide para long e grava em disco.

    Le ``dist_matrix.csv`` (formato pivot sala x sala), remove a sala excedente
    ``20`` e produz ``distancias.csv`` (formato long: sala_a;sala_b;distancia).
    A conversao e idempotente: se o arquivo de saida ja existir, nao faz nada,
    preservando o mapa manual curado.

    Tambem le ``criterio_elevador.csv`` e grava ``criterio_elevador_processed.csv``
    com as colunas ``id_sala;pavimento;is_talim;sala_ancora;dist_elev`` para
    consumo pelo loader.

    Parameters
    ----------
    path_wide : str
        Caminho para ``arquivos_entrada/dist_matrix.csv``.
    path_criterio : str
        Caminho para ``arquivos_entrada/criterio_elevador.csv``.
    path_out : str
        Diretorio ``data/processed/`` onde os artefatos serao gravados.
    """
    path_dist = os.path.join(path_out, 'distancias.csv')
    path_crit = os.path.join(path_out, 'criterio_elevador_processed.csv')

    if not os.path.exists(path_dist):
        df = pd.read_csv(path_wide, sep=';', encoding='utf-8-sig')
        # Renomeia colunas BOM-limpas
        cols = list(df.columns)
        cols[0], cols[1] = 'sala_id', 'descricao'
        df.columns = cols

        # Remove sala excedente
        df = df[df['sala_id'].astype(str) != '20']
        sala_cols = [c for c in df.columns if c not in ('sala_id', 'descricao') and c != '20']

        rows = []
        for _, row in df.iterrows():
            a = str(row['sala_id'])
            for b in sala_cols:
                val = row[b]
                if pd.notna(val) and str(val).strip() not in ('', 'nan'):
                    rows.append({'sala_a': a, 'sala_b': b, 'distancia': int(float(val))})

        pd.DataFrame(rows).to_csv(path_dist, sep=';', index=False)

    if not os.path.exists(path_crit):
        df_c = pd.read_csv(path_criterio, sep=';', encoding='utf-8-sig',
                           usecols=[0, 1, 2, 3, 4, 5])
        df_c.columns = ['id_sala', 'descricao', 'pavimento', 'is_talim',
                        'sala_ancora', 'dist_elev']
        # Remove linhas sem id_sala valido
        df_c = df_c[df_c['id_sala'].notna() & (df_c['id_sala'].astype(str).str.strip() != '')]
        df_c = df_c[df_c['id_sala'].astype(str) != '20']
        df_c[['id_sala', 'pavimento', 'is_talim', 'sala_ancora', 'dist_elev']].to_csv(
            path_crit, sep=';', index=False
        )

def main():
    """Executa o pipeline completo de preparacao de dados.

    Returns
    -------
    None
        A funcao produz arquivos em disco e logs de acompanhamento no terminal.

    Notes
    -----
    O fluxo gera o inventario final de salas, a instancia de eventos e tabelas
    auxiliares consumidas pelo loader e pelo decoder da meta-heuristica.
    """
    BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    
    RAW_DIR = os.path.join(BASE_DIR, 'data', 'raw')
    INT_DIR = os.path.join(BASE_DIR, 'data', 'interim')
    PRO_DIR = os.path.join(BASE_DIR, 'data', 'processed')

    os.makedirs(INT_DIR, exist_ok=True)
    os.makedirs(PRO_DIR, exist_ok=True)

    print("\n" + "="*80)
    print("EXECUTANDO PIPELINE DE DADOS: ENTREGA FINAL DE INVENTÁRIO E INSTÂNCIA")
    print("="*80)

    try:
        # Etapa de Salas
        file_raw_s = os.path.join(RAW_DIR, 'salas_labs_raw.csv')
        file_int_s = os.path.join(INT_DIR, 'salas_e_laboratorios.csv')
        file_pro_s = os.path.join(PRO_DIR, 'salas_processadas.csv')
        
        processar_salas_para_interim(file_raw_s, file_int_s)
        gerar_salas_processed(file_int_s, file_pro_s)
        print("✔ Inventário de Salas Processado.")

        # Etapa de Agendamentos
        file_raw_a = os.path.join(RAW_DIR, 'agendamento_1_2026.csv')
        file_int_a = os.path.join(INT_DIR, 'agendamentos_limpos.csv')
        
        processar_agendamentos_para_interim(file_raw_a, file_int_a)
        ev, disc, prof = gerar_eventos_processed(file_int_a, PRO_DIR, file_pro_s)
        
        print(f"✔ Instância de Eventos: {ev} registros.")
        print(f"✔ Lista de Disciplinas: {disc} registros.")
        print(f"✔ Lista de Professores: {prof} registros.")

        # Etapa de Distâncias (idempotente — preserva arquivo manual se já existir)
        ENT_DIR = os.path.join(BASE_DIR, 'arquivos_entrada')
        file_wide  = os.path.join(ENT_DIR, 'dist_matrix.csv')
        file_crit  = os.path.join(ENT_DIR, 'criterio_elevador.csv')
        gerar_distancias(file_wide, file_crit, PRO_DIR)
        print("✔ Matriz de Distâncias e Critério de Elevador Processados.")

        # Inspeciona no terminal casos que costumam gerar eventos clonados.
        print("\n" + "-"*80)
        print("🔍 VERIFICAÇÃO DE CASOS COMPLEXOS NO TERMINAL")
        print("-" * 80)
        
        df_ev = pd.read_csv(os.path.join(PRO_DIR, 'eventos_processados.csv'), sep=';')
        
        # Busca um caso conhecido com mais de uma alocacao historica simultanea.
        tcc_ec = df_ev[df_ev['disciplina'].str.contains('TCC I - EC', na=False, case=False)]
        
        print("\nCASO 1: SALAS SIMULTÂNEAS (Clonagem de Evento)")
        print("Note que o 'id_agrupador' e o 'horario' são IGUAIS, mas a linha foi dividida em duas:")
        if not tcc_ec.empty:
            colunas_visuais = ['id_evento', 'id_agrupador', 'disciplina', 'dia', 'horario', 'alocacao_historica', 'recurso_exigido']
            print(tcc_ec[colunas_visuais].to_string(index=False))
        else:
            print("Disciplina 'TCC I - EC' não encontrada no filtro.")

        # Exibe uma amostra curta para validar o flattening da instancia gerada.
        print("\nCASO 2: AMOSTRA GERAL DE EVENTOS ACHATADOS")
        print(df_ev[['id_evento', 'id_agrupador', 'disciplina', 'dia', 'horario', 'alocacao_historica', 'recurso_exigido']].head(10).to_string(index=False))

        print("\n" + "="*80)
        print(f"EXECUÇÃO CONCLUÍDA. Arquivos em: {PRO_DIR}")
        print("="*80 + "\n")

    except Exception as e:
        print(f"❌ Erro durante a execução: {e}")

if __name__ == "__main__":
    main()