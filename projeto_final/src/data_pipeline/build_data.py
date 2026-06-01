"""Wrapper for the build_data orchestration script.

This module proxies to the original `src.build_data` module. It attempts
to expose a `main()` function if available so callers can run the data
preparation pipeline as `data_pipeline.build_data.main()`.
"""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src')))
try:
    import projeto_final.src.data_pipeline.build_data as _orig
except Exception:
    import projeto_final.src.data_pipeline.build_data as _orig  # type: ignore

def main(*args, **kwargs):
    """Invoke the original build_data main if present."""
    if hasattr(_orig, 'main'):
        return _orig.main(*args, **kwargs)
    # fallback: if module defines run or similar, try common names
    for name in ('run', 'build', 'execute'):
        if hasattr(_orig, name):
            return getattr(_orig, name)(*args, **kwargs)
    raise RuntimeError('Original build_data module has no runnable entry point')

__all__ = ['main']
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
import importlib.util

# Dynamically load sibling modules to avoid package import issues
base_dir = os.path.abspath(os.path.dirname(__file__))
dp_dataset_path = os.path.join(base_dir, 'dataset.py')
spec = importlib.util.spec_from_file_location('dp_dataset', dp_dataset_path)
dp_dataset = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dp_dataset)
processar_salas_para_interim = dp_dataset.processar_salas_para_interim
processar_agendamentos_para_interim = dp_dataset.processar_agendamentos_para_interim

dp_features_path = os.path.join(base_dir, 'features.py')
spec_f = importlib.util.spec_from_file_location('dp_features', dp_features_path)
dp_features = importlib.util.module_from_spec(spec_f)
spec_f.loader.exec_module(dp_features)
gerar_salas_processed = dp_features.gerar_salas_processed
gerar_eventos_processed = dp_features.gerar_eventos_processed


def gerar_distancias(path_wide: str, path_criterio: str, path_out: str) -> None:
    """Converte a matriz de distancias de formato wide para long e grava em disco.

    Le ``dist_matrix.csv`` (formato pivot sala x sala) e filtra apenas as salas
    presentes em ``salas_processadas.csv`` (o inventario principal). Salas do
    mapa fisico que nao fazem parte da instancia de otimizacao (ex: 202, 211,
    311, Anexo, Auditorio) sao excluidas do produto final.

    Produz ``distancias.csv`` (formato long: sala_a;sala_b;distancia) e
    ``criterio_elevador_processed.csv``, ambos sempre regenerados a partir das
    fontes, garantindo consistencia com o inventario.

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

    # Carrega o inventario de salas para usar como filtro
    path_salas = os.path.join(path_out, 'salas_processadas.csv')
    ids_validos = set(
        pd.read_csv(path_salas, sep=';', dtype={'id_sala': str})['id_sala'].str.strip()
    ) if os.path.exists(path_salas) else None

    # --- distancias.csv ---
    df = pd.read_csv(path_wide, sep=';', encoding='utf-8-sig')
    cols = list(df.columns)
    cols[0], cols[1] = 'sala_id', 'descricao'
    df.columns = cols

    # Filtra linhas: apenas salas do inventario (exclui sala 20 e extras)
    if ids_validos:
        df = df[df['sala_id'].astype(str).isin(ids_validos)]
    else:
        df = df[df['sala_id'].astype(str) != '20']

    # Filtra colunas: apenas salas do inventario
    sala_cols = [
        c for c in df.columns
        if c not in ('sala_id', 'descricao')
        and (ids_validos is None or c in ids_validos)
    ]

    rows = []
    for _, row in df.iterrows():
        a = str(row['sala_id'])
        for b in sala_cols:
            val = row[b]
            if pd.notna(val) and str(val).strip() not in ('', 'nan'):
                rows.append({'sala_a': a, 'sala_b': b, 'distancia': int(float(val))})

    pd.DataFrame(rows).to_csv(path_dist, sep=';', index=False)
    n_salas = len(df['sala_id'].unique())
    print(f"    ✔ distancias.csv gerado: {len(rows)} pares, {n_salas} salas (inventário filtrado).")

    # --- criterio_elevador_processed.csv ---
    df_c = pd.read_csv(path_criterio, sep=';', encoding='utf-8-sig',
                       usecols=[0, 1, 2, 3, 4, 5])
    df_c.columns = ['id_sala', 'descricao', 'pavimento', 'is_talim',
                    'sala_ancora', 'dist_elev']
    df_c = df_c[df_c['id_sala'].notna() & (df_c['id_sala'].astype(str).str.strip() != '')]
    if ids_validos:
        df_c = df_c[df_c['id_sala'].astype(str).isin(ids_validos)]
    else:
        df_c = df_c[df_c['id_sala'].astype(str) != '20']
    df_c[['id_sala', 'pavimento', 'is_talim', 'sala_ancora', 'dist_elev']].to_csv(
        path_crit, sep=';', index=False
    )
    print(f"    ✔ criterio_elevador_processed.csv gerado: {len(df_c)} salas (inventário filtrado).")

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
        print("\n[Distâncias]")
        gerar_distancias(file_wide, file_crit, PRO_DIR)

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