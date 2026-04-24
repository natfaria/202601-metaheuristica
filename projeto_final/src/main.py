import os
import sys
import pandas as pd

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from dataset import processar_salas_para_interim, processar_agendamentos_para_interim

def main():
    BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    
    RAW_DIR = os.path.join(BASE_DIR, 'data', 'raw')
    INT_DIR = os.path.join(BASE_DIR, 'data', 'interim')

    os.makedirs(INT_DIR, exist_ok=True)

    print("\n" + "="*80)
    print("TESTE DO PIPELINE: RAW -> INTERIM")
    print("="*80)

    try:
        # --- ETAPA 1: TESTE DAS SALAS ---
        print("\n[SALAS] Processando...")
        file_raw_salas = os.path.join(RAW_DIR, 'salas_labs_raw.csv')
        file_int_salas = os.path.join(INT_DIR, 'salas_e_laboratorios.csv')
        
        total_salas = processar_salas_para_interim(file_raw_salas, file_int_salas)
        print(f"✔ Salas: {total_salas} registros salvos.")
        
        print("\n--- AMOSTRA: SALAS (INTERIM) ---")
        df_salas = pd.read_csv(file_int_salas, sep=';')
        
        pd.set_option('display.max_columns', None)
        pd.set_option('display.width', 1000)
        print(df_salas[['Sala/Laboratório', 'Quantidade de carteiras de alunos 2026', 'Quantidade de computadores']].head(5).to_string(index=False))

        # --- ETAPA 2: TESTE DOS AGENDAMENTOS ---
        print("\n[AGENDAMENTOS] Processando (Flattening)...")
        file_raw_agen = os.path.join(RAW_DIR, 'agendamento_1_2026.csv')
        file_int_agen = os.path.join(INT_DIR, 'agendamentos_limpos.csv')
        
        total_agen = processar_agendamentos_para_interim(file_raw_agen, file_int_agen)
        print(f"✔ Agendamentos: {total_agen} registros achatados salvos.")

        print("\n--- AMOSTRA: AGENDAMENTOS ACHATADOS (INTERIM) ---")
        df_agen = pd.read_csv(file_int_agen, sep=';')
        print(df_agen.head(15).to_string(index=False))

        print("\n" + "="*80)
        print("TESTE INTERIM CONCLUÍDO COM SUCESSO")
        print("="*80 + "\n")

    except FileNotFoundError as e:
        print(f"❌ Erro de arquivo não encontrado. Verifique se os arquivos estão na pasta data/raw: {e}")
    except Exception as e:
        print(f"❌ Erro durante o teste: {e}")

if __name__ == "__main__":
    main()