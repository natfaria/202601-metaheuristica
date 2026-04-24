import pandas as pd
import os

def processar_salas_para_interim(path_raw, path_interim):
    # O raw tem o título na linha 0, os dados começam na linha 1 (header=1)
    df = pd.read_csv(path_raw, sep=';', header=1)
    
    # Lista exata das colunas solicitadas
    colunas_desejadas = [
        'Data da informação',
        'Unidade (Talim ou Parque Tecnológico)',
        'Sala/Laboratório',
        'Quantidade de carteiras de alunos 2026',
        'Quantidade de cadeiras (diversos modelos e alturas)',
        'Mesas de computadores individuais',
        'Mesas diversas',
        'Quantidade de computadores',
        'Quantidade de projetores',
        'Televisores',
        'Microondas',
        'Geladeiras'
    ]

    # Termos que indicam que o espaço NÃO deve ser incluído (Filtro)
    termos_proibidos = [
        'biblioteca', 'hall', 'coordena', 'quadra', 'emergência', 
        'sesmt', 'bombeiro', 'cantina', 'lanchonete', 'docentes', 
        'recepção', 'restaurante', 'refeitório', 'servidores'
    ]
    
    registros_filtrados = []

    # Iteração para aplicar o filtro de regras de negócio
    for _, row in df.iterrows():
        nome_bruto = str(row.get('Sala/Laboratório', '')).strip()
        
        # 1. Ignora se estiver vazio
        if not nome_bruto or nome_bruto.lower() == 'nan':
            continue
            
        # 2. FILTRO SOLID: Ignora se contiver termos proibidos
        # (Isso remove bibliotecas, cantinas, coordenações, etc.)
        if any(termo in nome_bruto.lower() for termo in termos_proibidos):
            continue
            
        # 3. Caso específico: No Pq Tec, ignoramos Videoconferência por padrão conforme o seu modelo
        if 'Parque Tecnológico' in str(row.get('Unidade (Talim ou Parque Tecnológico)')) and 'Videoconferência' in nome_bruto:
            continue

        # Seleciona apenas as colunas desejadas para esta linha
        linha_limpa = {}
        for col in colunas_desejadas:
            valor = row.get(col, '---')
            # Garante que valores nulos fiquem como '---'
            linha_limpa[col] = valor if pd.notna(valor) and str(valor).strip() != '' else '---'
        
        registros_filtrados.append(linha_limpa)

    # Cria o DataFrame final com a ordem correta das colunas
    df_interim = pd.DataFrame(registros_filtrados, columns=colunas_desejadas)
    
    # Grava o ficheiro interim
    df_interim.to_csv(path_interim, sep=';', index=False, encoding='utf-8')
    
    return len(df_interim)