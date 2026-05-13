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