import os
import sys
import pandas as pd

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from dataset import processar_salas_para_interim
from features import gerar_dados_processed

def main():
    BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    
    # Caminhos
    RAW = os.path.join(BASE_DIR, 'data', 'raw', 'salas_labs_raw.csv')
    INTERIM = os.path.join(BASE_DIR, 'data', 'interim', 'salas_e_laboratorios.csv')
    PROCESSED = os.path.join(BASE_DIR, 'data', 'processed', 'salas_processadas.csv')

    print("\n" + "="*80)
    print("PIPELINE DE DADOS: RAW -> INTERIM -> PROCESSED")
    print("="*80)

    try:
        # ETAPA 1: Gerar Interim
        total_interim = processar_salas_para_interim(RAW, INTERIM)
        print(f"✔ ETAPA INTERIM: {total_interim} registros padronizados.")

        # ETAPA 2: Gerar Processed
        total_processed = gerar_dados_processed(INTERIM, PROCESSED)
        print(f"✔ ETAPA PROCESSED: {total_processed} registros estruturados com tags.")
        
        print(f"\n📍 Arquivo Final: {PROCESSED}")
        
        # Visualização final
        df_view = pd.read_csv(PROCESSED, sep=';')
        print("\n--- AMOSTRA DA ESTRUTURA FINAL (PROCESSED) ---")
        print(df_view.head(15).to_string(index=False))
        
        print("\n" + "="*80)

    except Exception as e:
        print(f"❌ Erro no Pipeline: {e}")

if __name__ == "__main__":
    main()