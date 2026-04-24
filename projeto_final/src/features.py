import pandas as pd
import os
from cleaning import extrair_id_e_andar, limpar_nome_sala, mapear_recursos

def gerar_dados_processed(path_interim, path_processed):
    os.makedirs(os.path.dirname(path_processed), exist_ok=True)
    
    df = pd.read_csv(path_interim, sep=';')
    processados = []
    
    for _, row in df.iterrows():
        nome_bruto = str(row['Sala/Laboratório'])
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