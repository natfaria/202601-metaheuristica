"""Wrapper for features data-preparation functions."""
import pandas as pd
import os
import re

from data_pipeline.cleaning import (
    extrair_id_e_andar,
    limpar_nome_sala,
    mapear_recursos,
    normalizar_nivel_curso,
    classificar_periodo,
    decompor_disciplina,
    inferir_recurso,
    inferir_grupo_especifico,
    extrair_sala_lab_do_historico,
    buscar_lab_por_keyword,
    extrair_teor_e_lab_do_historico,
)

__all__ = []

def validar_pares_pratico_teorico(eventos_processados):
    """
    Valida e imprime todos os agrupadores que possuem eventos sincronizados prático/teórico
    (mesmo id_agrupador, turma, dia, horario, com recursos 'bancada' e 'teorica').
    """
    df = pd.DataFrame(eventos_processados)
    # Agrupa por id_agrupador, turma, dia, horario
    grupos = df.groupby(['id_agrupador', 'turma', 'dia', 'horario'])
    encontrados = []
    for keys, grupo in grupos:
        recursos = set(grupo['recurso_exigido'])
        if 'bancada' in recursos and 'teorica' in recursos:
            encontrados.append(grupo)
    if encontrados:
        print("\n==== Pares prático/teórico sincronizados encontrados ====")
        for grupo in encontrados:
            print(grupo[['id_agrupador','disciplina','turma','dia','horario','professor','vagas','recurso_exigido','alocacao_historica']].to_string(index=False))
            print("-"*60)
    else:
        print("Nenhum par prático/teórico sincronizado encontrado.")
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
gerar_matriz_distancias
    Calcula a matriz de distancias Manhattan entre todos os pares de salas.
"""



# ---------------------------------------------------------------------------
# Constantes de topologia do campus para a matriz de distâncias Manhattan
# ---------------------------------------------------------------------------
# Custo em unidades de corredor equivalentes por mudança de andar (escada/rampa)
CUSTO_ANDAR: int = 10
# Distância entre os campi PQ e TALIM (travessia externa)
DIST_CAMPUS: int = 100
# Distância padrão para salas sem posição definida (ALT, auditórios)
DIST_ALT: int = 30

def _classificar_tipo_sala(id_sala: str, andar: int, nome_bruto: str) -> str:
    """Classifica o tipo de uma sala pelas regras numericas do campus PQ.

    Regras institucionais aplicadas:
    - Salas teóricas: 201-210 e 301-310
    - Laboratórios: 211+, 311+ e 4xx (andar 4)
    - Labs informatica: 4xx (andar 4) sempre são labs de TI
    - Labs ECOMP (preferenciais): 401, 402, 406

    Parameters
    ----------
    id_sala : str
        Identificador numerico extraido do nome da sala.
    andar : int
        Andar inferido do identificador (primeiro digito do codigo de tres digitos).
    nome_bruto : str
        Nome original da linha de inventario, usado como fallback.

    Returns
    -------
    str
        Um de: ``'Sala Teórica'``, ``'Laboratorio'`` ou ``'Laboratorio de Informatica'``.
    """
    if id_sala != 'ALT':
        try:
            num = int(id_sala)
            
            # Salas teóricas: 201-210 e 301-310
            if (201 <= num <= 210) or (301 <= num <= 310):
                return 'Sala Teórica'
            
            # Labs informatica (andar 4)
            if andar == 4 or (400 <= num <= 499):
                return 'Laboratorio de Informatica'
            
            # Demais labs (211+, 311+)
            if num >= 211:
                return 'Laboratorio'
                
        except (ValueError, TypeError):
            pass
    
    # Fallback para salas sem numeracao padrao (ALT, auditorios, etc.)
    return 'Laboratorio' if 'lab' in nome_bruto.lower() else 'Sala Teórica'


def _detectar_salas_pinadas(df: pd.DataFrame, salas_tipo: dict) -> dict:
    """Detecta pares (disciplina, professor) que devem ser fixados em uma sala.

    Um par e considerado pinado quando todos os eventos com anotacao de sala
    historica nao-nula apontam consistentemente para a mesma sala, e essa sala
    e do tipo 'Laboratorio' ou 'Laboratorio de Informatica' (nao Teorica).

    A deteccao expandida tambem procura por labs especificos e genéricos usando:
    1. Extracao de 'LAB XXX' do campo alocacao_historica (todos os labs 212-407)
    2. Busca por keywords de disciplina (DISCIPLINA_PARA_LAB_ESPECIFICO)
    
    Labs podem ser:
    - Especializados: 312-318, 214, 216 (exigem recurso específico: bancada, nenhum)
    - ECOMP: 401, 402, 406 (prioridade de Engenharia de Computação)
    - Genéricos: 403, 404, 405, 407 (informatica, qualquer disciplina com 'computadores')

    Parameters
    ----------
    df : pd.DataFrame
        DataFrame intermediario com colunas 'UNIDADE CURRICULAR', 'DOCENTE'
        e 'ALOCACAO_HISTORICA'.
    salas_tipo : dict
        Mapeamento {id_sala: tipo} carregado de salas_processadas.csv.

    Returns
    -------
    dict
        Mapeamento {(disciplina, professor, alocacao_historica): id_sala} para pares pinados.
    """
    def _sala_hist(hist):
        id_sala, _ = extrair_id_e_andar(str(hist))
        return id_sala if id_sala != 'ALT' else None

    df_work = df[['UNIDADE CURRICULAR', 'DOCENTE', 'ALOCACAO_HISTORICA']].copy()
    df_work['sala_hist'] = df_work['ALOCACAO_HISTORICA'].apply(_sala_hist)

    pinning_map = {}
    
    # Método 1: Pinagem por consistência histórica
    for (disc, prof), grupo in df_work.groupby(['UNIDADE CURRICULAR', 'DOCENTE']):
        salas_nao_nulas = [s for s in grupo['sala_hist'] if s is not None]
        if not salas_nao_nulas:
            continue
        salas_unicas = set(salas_nao_nulas)
        if len(salas_unicas) == 1:
            sala = list(salas_unicas)[0]
            tipo = salas_tipo.get(str(sala), '')
            if tipo in ('Laboratorio', 'Laboratorio de Informatica'):
                pinning_map[(disc, prof)] = sala

    # Método 2: Pinagem expandida por extração de LAB e keywords
    # Labs que podem ser pinados (especializados apenas):
    # - Labs especializados OBRIGATÓRIOS: 312-318 (eletronica, biologia, quimica - andar 3)
    # - Labs ECOMP preferenciais: 401, 402, 406 (SC6 soft, não hard)
    # Nota: 403-407, 214-216 são labs genéricos, não devem ser pinados (HC5 já os restringe)
    LABS_PINAVEIS = ['312', '313', '314', '315', '316', '317', '318',  # Especializados obrigatórios (andar 3)
                     '401', '402', '406']   # ECOMP preferenciais (andar 4)
    
    for idx, row in df.iterrows():
        disc = row['UNIDADE CURRICULAR']
        prof = row['DOCENTE']
        sala_hist = str(row['ALOCACAO_HISTORICA'])
        
        lab_pinado = None
        
        # Estratégia 1: Extrair 'LAB XXX' do campo histórico
        # Todos os labs 312-318, 214, 216, 401-407 podem ser pinados
        lab_extraido = extrair_sala_lab_do_historico(sala_hist)
        if lab_extraido and lab_extraido in LABS_PINAVEIS:
            lab_pinado = lab_extraido
        
        # Estratégia 2: Buscar por keywords de disciplina (fallback ou confirmação)
        # Principalmente para labs especializados com keywords associadas
        if not lab_pinado:
            lab_por_keyword = buscar_lab_por_keyword(disc)
            if lab_por_keyword:
                lab_pinado = lab_por_keyword
        
        # Registrar pinagem se encontrada
        if lab_pinado:
            pinning_map[(disc, prof, sala_hist)] = lab_pinado
    
    return pinning_map


def gerar_matriz_distancias(path_salas_processed: str, path_processed_dir: str) -> int:
    """Calcula e persiste a matriz de distancias Manhattan entre todos os pares de salas.

    A distancia e estimada pela posicao fisica das salas no edificio do Campus PQ
    e do campus TALIM, usando a formula Manhattan:

        D(a, b) = |sufixo_a - sufixo_b| + |andar_a - andar_b| * CUSTO_ANDAR

    onde ``sufixo = int(id_sala) % 100`` representa a posicao ao longo do corredor
    e ``andar`` e o primeiro digito do codigo de tres digitos.

    Casos especiais:
    - Mesma sala: 0.
    - Campi distintos (PQ x TALIM): ``DIST_CAMPUS``.
    - Sala sem codigo padrao (ALT): ``DIST_ALT``.

    A matriz e simetrica; o CSV armazena apenas os pares ``i <= j`` (903 pares
    para 42 salas). O loader expande para os dois sentidos ao carregar.

    Parameters
    ----------
    path_salas_processed : str
        Caminho de ``salas_processadas.csv``.
    path_processed_dir : str
        Diretorio de saida onde ``distancias.csv`` sera gravado.

    Returns
    -------
    int
        Numero de pares unicos calculados (triangulo superior inclusive diagonal).
    """
    df = pd.read_csv(path_salas_processed, sep=';', dtype=str)
    ids = df['id_sala'].tolist()

    andar_map = {}
    for _, row in df.iterrows():
        try:
            andar_map[row['id_sala']] = int(float(row['andar']))
        except (ValueError, TypeError):
            andar_map[row['id_sala']] = -1

    unidade_map = dict(zip(df['id_sala'], df['unidade']))

    pares = []
    n = len(ids)
    for i in range(n):
        for j in range(i, n):  # triangulo superior + diagonal
            s1, s2 = ids[i], ids[j]

            if s1 == s2:
                d = 0
            elif unidade_map.get(s1, '') != unidade_map.get(s2, ''):
                d = DIST_CAMPUS
            elif s1 == 'ALT' or s2 == 'ALT':
                d = DIST_ALT
            else:
                try:
                    suf1 = int(s1) % 100
                    suf2 = int(s2) % 100
                    an1 = andar_map.get(s1, -1)
                    an2 = andar_map.get(s2, -1)
                    if an1 < 0 or an2 < 0:
                        d = DIST_ALT
                    else:
                        d = abs(suf1 - suf2) + abs(an1 - an2) * CUSTO_ANDAR
                except (ValueError, TypeError):
                    d = DIST_ALT

            pares.append({'sala_a': s1, 'sala_b': s2, 'distancia': d})

    df_dist = pd.DataFrame(pares)
    df_dist.to_csv(
        os.path.join(path_processed_dir, 'distancias.csv'),
        sep=';', index=False, encoding='utf-8'
    )
    return len(pares)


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
        
        # Simplifica nome da sala (remove redundâncias como "- 69 lugares")
        nome_limpo = limpar_nome_sala(nome_bruto)
        nome_limpo = re.sub(r'\s*-\s*\d+\s*lugares?', '', nome_limpo, flags=re.IGNORECASE).strip()
        
        processados.append({
            'id_sala': id_sala,
            'nome': nome_limpo,
            'capacidade': row.get('capacidade', '0'),
            'andar': andar,
            'unidade': 'PQ' if 'Parque' in str(row['Unidade (Talim ou Parque Tecnológico)']) else 'TALIM',
            'tipo': _classificar_tipo_sala(id_sala, andar, nome_bruto),
            'recursos': mapear_recursos(row)
        })
        
    df_final = pd.DataFrame(processados)
    df_final.to_csv(path_processed, sep=';', index=False, encoding='utf-8')
    return len(df_final)

def validar_e_ajustar_sala_pinada(sala_pinada: str, recurso_exigido: str) -> str:
    """Aplica regras de validação para sala_pinada.
    
    Regras:
    1. Disciplinas teóricas NUNCA devem ter sala pinada
    2. Labs genéricos informatica (403, 404, 405, 407) NÃO devem ser pinados
       (apenas exigem recurso='computadores', sem sala específica)
    
    Parameters
    ----------
    sala_pinada : str
        Código da sala pinada (ou '' se sem pinagem)
    recurso_exigido : str
        Tipo de recurso exigido (bancada, computadores, teorica, etc)
    
    Returns
    -------
    str
        Sala pinada ajustada conforme regras
    """
    # Regra 1: Teóricos nunca têm sala pinada
    if recurso_exigido == 'teorica':
        return ''
    
    # Regra 2: Labs genéricos informatica não devem ser pinados
    if sala_pinada and sala_pinada in ['403', '404', '405', '407']:
        return ''
    
    return sala_pinada


def gerar_eventos_processed(path_interim, path_processed_dir, path_salas_processed=None):
    """Gera os arquivos processados que representam a instancia academica.

    Parameters
    ----------
    path_interim : str
        Caminho do CSV intermediario de agendamentos achatados.
    path_processed_dir : str
        Diretorio em que os artefatos processados serao gravados.
    path_salas_processed : str, optional
        Caminho de salas_processadas.csv. Quando fornecido, habilita a
        deteccao automatica de salas fixas (HC6) via
        ``_detectar_salas_pinadas``.

    Returns
    -------
    tuple[int, int, int]
        Quantidades de eventos, disciplinas unicas e professores unicos
        materializados pelo pipeline.
    """
    
    # Mapa de salas obrigatórias para grupos específicos
    SALAS_OBRIGATORIAS_MAP = {
        '313': 'biologia', '317': 'biologia', '318': 'biologia',
        '214': 'fisica', '216': 'fisica',
        '314': 'quimica', '315': 'quimica', '316': 'quimica',
        '212': 'materiais', '213': 'materiais', '215': 'materiais', '217': 'materiais', '218': 'materiais',
        '312': 'eletronica',
        '401': 'computacao', '402': 'computacao', '406': 'computacao',
    }
    
    # Mapa reverso: recurso → salas obrigatórias (para quando não há sala_pinada)
    RECURSO_SALAS_OBRIGATORIAS = {
        'biologia': ['313', '317', '318'],
        'fisica': ['214', '216'],
        'quimica': ['314', '315', '316'],
        'materiais': ['212', '213', '215', '217', '218'],
        'eletronica': ['312'],
        'computacao': ['401', '402', '406'],
    }
    
    def determinar_sala_obrigatoria(recurso_exigido, sala_pinada, disciplina_full):
        """Determina a sala obrigatória e o grupo específico baseado no recurso e sala pinada."""
        # CORREÇÃO PRIORITÁRIA: Se sala_pinada é 317 e é Bioquímica, devolver como química
        # (Esta verificação DEVE ser antes do mapa genérico, pois 317 é genéricamente 'biologia')
        if sala_pinada == '317':
            disc_lower = str(disciplina_full).lower()
            if 'bioquí' in disc_lower or 'bioqu' in disc_lower or 'engenharia bioquímica' in disc_lower:
                return '317', 'quimica'
        
        # Se tem sala_pinada válida em salas obrigatórias
        if sala_pinada and sala_pinada in SALAS_OBRIGATORIAS_MAP:
            grupo = SALAS_OBRIGATORIAS_MAP[sala_pinada]
            return sala_pinada, grupo
        
        # Mapeamento direto por recurso
        if recurso_exigido == 'biologia':
            return '317', 'biologia'  # Padrão: 317 para biologia
        elif recurso_exigido == 'fisica':
            return '214', 'fisica'  # Padrão: 214 para física
        elif recurso_exigido == 'quimica':
            return '314', 'quimica'  # Padrão: 314 para química
        elif recurso_exigido == 'materiais':
            return '212', 'materiais'  # Padrão: 212 para materiais
        elif recurso_exigido == 'eletronica':
            return '312', 'eletronica'  # Padrão: 312 para eletrônica
        elif recurso_exigido == 'informatica':
            # Informática: priorizar 403, 404, 405, 407 (genérico)
            if sala_pinada and sala_pinada in ['403', '404', '405', '407']:
                return sala_pinada, 'informatica'
            return '403', 'informatica'  # Default para informática
        elif recurso_exigido == 'computacao':
            # Computação: priorizar 401, 402, 406 (preferencial)
            if sala_pinada and sala_pinada in ['401', '402', '406']:
                return sala_pinada, 'computacao'
            return '401', 'computacao'  # Default para computação
        elif recurso_exigido == 'bancada':
            # Eventos com bancada genérica
            if sala_pinada and sala_pinada in SALAS_OBRIGATORIAS_MAP:
                return sala_pinada, SALAS_OBRIGATORIAS_MAP[sala_pinada]
            # Default: 317 para biologia (casos que não são bioquímica/microbiologia)
            return '317', 'biologia'
        elif recurso_exigido == 'computadores':
            # Computadores sem sala específica = informática genérica (403-407)
            if sala_pinada and sala_pinada in ['401', '402', '406']:
                return sala_pinada, 'computacao'  # Se pinado em lab ECOMP, retornar como computacao
            return '', 'informatica'  # Caso genérico
        elif recurso_exigido in ['nenhum', 'teorica']:
            # Teóricos e genéricos
            return '', 'teorica'
        
        # Outros casos genéricos
        return '', 'teorica'
    
    df = pd.read_csv(path_interim, sep=';', dtype=str, na_filter=False)

    # Exclui atividades sem sala obrigatoria: TCC de apresentacao (exceto TCC I-EC),
    # ECOS, Estagios e Projetos Extensionistas que nao recebem sala fisica.
    # Criterio: alocacao_historica == '-' significa que a secretaria nao atribuiu
    # sala alguma na solucao de referencia — esses eventos estao fora do escopo
    # da otimizacao de alocacao de salas.
    df = df[df['ALOCACAO_HISTORICA'] != '-'].reset_index(drop=True)

    # Detecta salas fixas (HC6) a partir do historico, se o inventario ja foi gerado
    salas_tipo = {}
    if path_salas_processed and os.path.exists(path_salas_processed):
        df_salas = pd.read_csv(path_salas_processed, sep=';', dtype=str)
        salas_tipo = dict(zip(df_salas['id_sala'].astype(str), df_salas['tipo']))
    pinning_map = _detectar_salas_pinadas(df, salas_tipo)

    eventos_processados = []
    id_evento_counter = 0  # Contador para atribuir IDs únicos e sequenciais aos eventos

    # Pré-processa para encontrar pares prático/teórico sincronizados
    df['recurso_base'] = df.apply(lambda row: inferir_recurso(row['UNIDADE CURRICULAR'], row['ALOCACAO_HISTORICA']), axis=1)
    # Agrupa por disciplina, turma, dia, horario, agrupador
    grouped = df.groupby(['UNIDADE CURRICULAR', 'TURMA', 'DIA', 'HORARIO', 'ID_AGRUPADOR'])
    # Mapeia para lookup rápido
    idx_map = {(row['UNIDADE CURRICULAR'], row['TURMA'], row['DIA'], row['HORARIO'], row['ID_AGRUPADOR'], row['recurso_base']): idx for idx, row in df.iterrows()}
    # Marca quais linhas já foram ajustadas
    ajustados = set()

    for group_keys, grupo in grouped:
        recursos = set(grupo['recurso_base'])
        # Critério: tem prático (bancada) e teórico (nenhum ou similar) no mesmo slot
        disc_name = str(group_keys[0])  # UNIDADE CURRICULAR
        
        # Detectar se deve fazer split teórico/prático:
        # 1. Disciplinas "Laboratório de..." devem sempre splittar (têm lab dedicado)
        # 2. Disciplinas com "/" no histórico devem splittar (teórico + lab em salas diferentes)
        # 3. Outras disciplinas: processar conforme recursos detectados
        is_laboratorio = 'Laboratório de' in disc_name
        tem_barra_no_historico = any('/' in str(row['ALOCACAO_HISTORICA']) for _, row in grupo.iterrows())
        is_disciplina_com_split_forcado = is_laboratorio or tem_barra_no_historico
        
        # Bioquímica: apenas "Laboratório de Bioquímica" deve ser splitado
        is_bioquimica = is_disciplina_com_split_forcado and 'Bioquímica' in disc_name
        
        # Se Bioquímica JÁ vem com múltiplas linhas no grupo, os dados originais
        # já representam a alocação dupla (lab+teorica). Não forçar split nesses casos.
        if is_bioquimica and len(grupo) > 1:
            # Processa cada linha normalmente, ajustando recurso e sala_pinada baseado na alocação histórica
            for idx in grupo.index:
                if idx in ajustados:
                    continue
                row = df.loc[idx]
                disciplina_full = row['UNIDADE CURRICULAR']
                # Padronizar: "Engenharia De Computação" → "EComp"
                if 'Engenharia De Computação' in disciplina_full:
                    disciplina_full = disciplina_full.replace('Engenharia De Computação', 'EComp')
                aloc_hist = row['ALOCACAO_HISTORICA']
                nivel_curso = normalizar_nivel_curso(row.get('NIVEL_CURSO', ''), disciplina_full)
                vagas_evento = int(row['VAGAS'])
                
                # Detecta se a linha aponta para LAB (prático) ou sala TEÓRICA
                is_lab_allocation = 'LAB' in str(aloc_hist).upper() or '317' in str(aloc_hist)
                
                if is_lab_allocation:
                    # Evento prático - bancada pinado em 317
                    recurso_final = 'bancada'
                    sala_pinada_final = '317'
                else:
                    # Evento teórico - sala teórica sem pinagem
                    recurso_final = 'teorica'
                    sala_pinada_final = ''
                
                # Aplicar validação de regras de pinagem
                sala_pinada_final = validar_e_ajustar_sala_pinada(sala_pinada_final, recurso_final)
                # Determinar sala obrigatória e grupo específico
                sala_obrigatoria_final, grupo_especifico_final = determinar_sala_obrigatoria(recurso_final, sala_pinada_final, disciplina_full)
                    
                eventos_processados.append({
                    'id_evento': id_evento_counter,
                    'id_agrupador': row['ID_AGRUPADOR'],
                    'cod_uc': row['CÓD. UC'],
                    'disciplina': disciplina_full,
                    'professor': row['DOCENTE'],
                    'turma': row['TURMA'],
                    'vagas': vagas_evento,
                    'nivel_curso': nivel_curso,
                    'dia': row['DIA'],
                    'horario': row['HORARIO'],
                    'recurso_exigido': recurso_final,
                    'alocacao_historica': aloc_hist,
                    'sala_pinada': sala_pinada_final,
                    'sala_obrigatoria': sala_obrigatoria_final,
                    'grupo_especifico': grupo_especifico_final,
                })
                id_evento_counter += 1
                ajustados.add(idx)
        
        elif is_bioquimica and len(grupo) == 1:
            # Se Bioquímica vem com apenas 1 linha, força divisão prático/teórico
            for idx in grupo.index:
                if idx in ajustados:
                    continue
                row = df.loc[idx]
                disciplina_full = row['UNIDADE CURRICULAR']
                # Padronizar: "Engenharia De Computação" → "EComp"
                if 'Engenharia De Computação' in disciplina_full:
                    disciplina_full = disciplina_full.replace('Engenharia De Computação', 'EComp')
                aloc_hist = row['ALOCACAO_HISTORICA']
                nivel_curso = normalizar_nivel_curso(row.get('NIVEL_CURSO', ''), disciplina_full)
                vagas_evento = int(row['VAGAS'])
                
                # Evento prático (bancada) - pinado em 317
                sala_obrigatoria_final, grupo_especifico_final = determinar_sala_obrigatoria('bancada', '317', disciplina_full)
                eventos_processados.append({
                    'id_evento': id_evento_counter,
                    'id_agrupador': row['ID_AGRUPADOR'],
                    'cod_uc': row['CÓD. UC'],
                    'disciplina': disciplina_full,
                    'professor': row['DOCENTE'],
                    'turma': row['TURMA'],
                    'vagas': vagas_evento,
                    'nivel_curso': nivel_curso,
                    'dia': row['DIA'],
                    'horario': row['HORARIO'],
                    'recurso_exigido': 'bancada',
                    'alocacao_historica': aloc_hist,
                    'sala_pinada': '317',
                    'sala_obrigatoria': sala_obrigatoria_final,
                    'grupo_especifico': grupo_especifico_final,
                })
                id_evento_counter += 1
                
                # Evento teórico - sem pinagem
                sala_obrigatoria_final, grupo_especifico_final = determinar_sala_obrigatoria('teorica', '', disciplina_full)
                eventos_processados.append({
                    'id_evento': id_evento_counter,
                    'id_agrupador': row['ID_AGRUPADOR'],
                    'cod_uc': row['CÓD. UC'],
                    'disciplina': disciplina_full,
                    'professor': row['DOCENTE'],
                    'turma': row['TURMA'],
                    'vagas': vagas_evento // 2,
                    'nivel_curso': nivel_curso,
                    'dia': row['DIA'],
                    'horario': row['HORARIO'],
                    'recurso_exigido': 'teorica',
                    'alocacao_historica': aloc_hist,
                    'sala_pinada': '',
                    'sala_obrigatoria': sala_obrigatoria_final,
                    'grupo_especifico': grupo_especifico_final,
                })
                id_evento_counter += 1
                ajustados.add(idx)
        
        elif any(r in recursos for r in ['fisica', 'quimica', 'biologia', 'eletronica']) and any(r in recursos for r in ['nenhum', 'teorica']):
            # Detecção automática de pares prático/teórico com recursos especializados
            # Ex: Fenômenos Mecânicos (física), Fenômenos Eletromagnéticos (física), etc.
            recursos_especializados = [r for r in recursos if r in ['fisica', 'quimica', 'biologia', 'eletronica']]
            idx_pratico = grupo[grupo['recurso_base'].isin(recursos_especializados)].index.tolist()
            idx_teorico = grupo[grupo['recurso_base'].isin(['nenhum', 'teorica'])].index.tolist()
            
            for idx in idx_teorico:
                row = df.loc[idx]
                disciplina_full = row['UNIDADE CURRICULAR']
                # Padronizar: "Engenharia De Computação" → "EComp"
                if 'Engenharia De Computação' in disciplina_full:
                    disciplina_full = disciplina_full.replace('Engenharia De Computação', 'EComp')
                aloc_hist = row['ALOCACAO_HISTORICA']
                nivel_curso = normalizar_nivel_curso(row.get('NIVEL_CURSO', ''), disciplina_full)
                vagas_evento = int(row['VAGAS'])
                
                # Teórico sem pinagem - será alocado em sala teórica comum
                sala_pinada_geral = ''
                # Determinar sala obrigatória e grupo específico
                sala_obrigatoria_final, grupo_especifico_final = determinar_sala_obrigatoria('teorica', sala_pinada_geral, disciplina_full)
                
                eventos_processados.append({
                    'id_evento': id_evento_counter,
                    'id_agrupador': row['ID_AGRUPADOR'],
                    'cod_uc': row['CÓD. UC'],
                    'disciplina': disciplina_full,
                    'professor': row['DOCENTE'],
                    'turma': row['TURMA'],
                    'vagas': vagas_evento,
                    'nivel_curso': nivel_curso,
                    'dia': row['DIA'],
                    'horario': row['HORARIO'],
                    'recurso_exigido': 'teorica',
                    'alocacao_historica': aloc_hist,
                    'sala_pinada': sala_pinada_geral,
                    'sala_obrigatoria': sala_obrigatoria_final,
                    'grupo_especifico': grupo_especifico_final,
                })
                id_evento_counter += 1
                ajustados.add(idx)
            
            for idx in idx_pratico:
                row = df.loc[idx]
                disciplina_full = row['UNIDADE CURRICULAR']
                # Padronizar: "Engenharia De Computação" → "EComp"
                if 'Engenharia De Computação' in disciplina_full:
                    disciplina_full = disciplina_full.replace('Engenharia De Computação', 'EComp')
                aloc_hist = row['ALOCACAO_HISTORICA']
                nivel_curso = normalizar_nivel_curso(row.get('NIVEL_CURSO', ''), disciplina_full)
                vagas_evento = int(row['VAGAS'])
                
                # Extrai número de sala do histórico para pinagem
                import re as _re
                match_sala = _re.search(r'\b(\d{3})\b', str(aloc_hist).lower())
                sala_pinada_geral = match_sala.group(1) if match_sala else ''
                
                # Aplicar validação de regras de pinagem
                sala_pinada_geral = validar_e_ajustar_sala_pinada(sala_pinada_geral, 'bancada')
                # Determinar sala obrigatória baseada no recurso detectado
                recurso_pratico = row['recurso_base'] if row['recurso_base'] in ['fisica', 'quimica', 'biologia', 'eletronica'] else 'bancada'
                sala_obrigatoria_final, grupo_especifico_final = determinar_sala_obrigatoria(recurso_pratico, sala_pinada_geral, disciplina_full)
                
                eventos_processados.append({
                    'id_evento': id_evento_counter,
                    'id_agrupador': row['ID_AGRUPADOR'],
                    'cod_uc': row['CÓD. UC'],
                    'disciplina': disciplina_full,
                    'professor': row['DOCENTE'],
                    'turma': row['TURMA'],
                    'vagas': vagas_evento,
                    'nivel_curso': nivel_curso,
                    'dia': row['DIA'],
                    'horario': row['HORARIO'],
                    'recurso_exigido': 'bancada',
                    'alocacao_historica': aloc_hist,
                    'sala_pinada': sala_pinada_geral,
                    'sala_obrigatoria': sala_obrigatoria_final,
                    'grupo_especifico': grupo_especifico_final,
                })
                id_evento_counter += 1
                ajustados.add(idx)
        
        elif 'bancada' in recursos and any(r in recursos for r in ['nenhum', 'teorica']):
            # Detecção automática de pares prático/teórico
            idx_pratico = grupo[grupo['recurso_base'] == 'bancada'].index.tolist()
            idx_teorico = grupo[grupo['recurso_base'].isin(['nenhum', 'teorica'])].index.tolist()
            for idx in idx_teorico:
                row = df.loc[idx]
                disciplina_full = row['UNIDADE CURRICULAR']
                # Padronizar: "Engenharia De Computação" → "EComp"
                if 'Engenharia De Computação' in disciplina_full:
                    disciplina_full = disciplina_full.replace('Engenharia De Computação', 'EComp')
                aloc_hist = row['ALOCACAO_HISTORICA']
                nivel_curso = normalizar_nivel_curso(row.get('NIVEL_CURSO', ''), disciplina_full)
                vagas_evento = int(row['VAGAS']) // 2  # Metade da capacidade
                
                # Determina sala pinada: consulta mapa geral
                sala_pinada_geral = pinning_map.get((disciplina_full, row['DOCENTE'], aloc_hist), '')
                
                # Para disciplinas de laboratório, o teórico deve ficar sem pinagem
                # pois será alocado em sala teórica (não laboratorial).
                # Não forçamos pinagem para teóricos.
                
                # Aplicar validação de regras de pinagem
                sala_pinada_geral = validar_e_ajustar_sala_pinada(sala_pinada_geral, 'teorica')
                # Teóricos não têm obrigatoriedade de sala
                sala_obrigatoria_final, grupo_especifico_final = determinar_sala_obrigatoria('teorica', sala_pinada_geral, disciplina_full)
                
                eventos_processados.append({
                    'id_evento': id_evento_counter,
                    'id_agrupador': row['ID_AGRUPADOR'],
                    'cod_uc': row['CÓD. UC'],
                    'disciplina': disciplina_full,
                    'professor': row['DOCENTE'],
                    'turma': row['TURMA'],
                    'vagas': vagas_evento,
                    'nivel_curso': nivel_curso,
                    'dia': row['DIA'],
                    'horario': row['HORARIO'],
                    'recurso_exigido': 'teorica',
                    'alocacao_historica': aloc_hist,
                    'sala_pinada': sala_pinada_geral,
                    'sala_obrigatoria': sala_obrigatoria_final,
                    'grupo_especifico': grupo_especifico_final,
                })
                id_evento_counter += 1
                ajustados.add(idx)
            for idx in idx_pratico:
                row = df.loc[idx]
                disciplina_full = row['UNIDADE CURRICULAR']
                # Padronizar: "Engenharia De Computação" → "EComp"
                if 'Engenharia De Computação' in disciplina_full:
                    disciplina_full = disciplina_full.replace('Engenharia De Computação', 'EComp')
                aloc_hist = row['ALOCACAO_HISTORICA']
                nivel_curso = normalizar_nivel_curso(row.get('NIVEL_CURSO', ''), disciplina_full)
                vagas_evento = int(row['VAGAS'])
                
                # Determina sala pinada: consulta mapa geral ou aplica regras específicas
                sala_pinada_geral = pinning_map.get((disciplina_full, row['DOCENTE'], aloc_hist), '')
                
                # Forçar sala pinada para disciplinas de laboratório específicas
                if not sala_pinada_geral:
                    if 'Bioquímica' in disciplina_full:
                        sala_pinada_geral = '317'
                    elif 'Circuitos Elétricos' in disciplina_full:
                        sala_pinada_geral = '312'
                
                # Aplicar validação de regras de pinagem
                sala_pinada_geral = validar_e_ajustar_sala_pinada(sala_pinada_geral, 'bancada')
                # Determinar sala obrigatória baseada no recurso detectado
                sala_obrigatoria_final, grupo_especifico_final = determinar_sala_obrigatoria('bancada', sala_pinada_geral, disciplina_full)
                
                eventos_processados.append({
                    'id_evento': id_evento_counter,
                    'id_agrupador': row['ID_AGRUPADOR'],
                    'cod_uc': row['CÓD. UC'],
                    'disciplina': disciplina_full,
                    'professor': row['DOCENTE'],
                    'turma': row['TURMA'],
                    'vagas': vagas_evento,
                    'nivel_curso': nivel_curso,
                    'dia': row['DIA'],
                    'horario': row['HORARIO'],
                    'recurso_exigido': 'bancada',
                    'alocacao_historica': aloc_hist,
                    'sala_pinada': sala_pinada_geral,
                    'sala_obrigatoria': sala_obrigatoria_final,
                    'grupo_especifico': grupo_especifico_final,
                })
                id_evento_counter += 1
                ajustados.add(idx)
        else:
            # Para todos os outros eventos, mantém o recurso original
            for idx in grupo.index:
                if idx in ajustados:
                    continue
                row = df.loc[idx]
                disciplina_full = row['UNIDADE CURRICULAR']
                # Padronizar: "Engenharia De Computação" → "EComp"
                if 'Engenharia De Computação' in disciplina_full:
                    disciplina_full = disciplina_full.replace('Engenharia De Computação', 'EComp')
                aloc_hist = row['ALOCACAO_HISTORICA']
                nivel_curso = normalizar_nivel_curso(row.get('NIVEL_CURSO', ''), disciplina_full)
                recurso_final = row['recurso_base']
                vagas_evento = int(row['VAGAS'])
                
                # Aplicar validação de regras de pinagem
                # IMPORTANTE: Teóricos (recurso='nenhum' ou 'teorica') NUNCA são pinados
                sala_pinada_ajustada = ''
                
                if recurso_final not in ['nenhum', 'teorica']:
                    sala_pinada_ajustada = pinning_map.get((disciplina_full, row['DOCENTE'], aloc_hist), '')
                sala_pinada_ajustada = validar_e_ajustar_sala_pinada(sala_pinada_ajustada, recurso_final)
                # Determinar sala obrigatória e grupo específico
                sala_obrigatoria_final, grupo_especifico_final = determinar_sala_obrigatoria(recurso_final, sala_pinada_ajustada, disciplina_full)
                
                eventos_processados.append({
                    'id_evento': id_evento_counter,
                    'id_agrupador': row['ID_AGRUPADOR'],
                    'cod_uc': row['CÓD. UC'],
                    'disciplina': disciplina_full,
                    'professor': row['DOCENTE'],
                    'turma': row['TURMA'],
                    'vagas': vagas_evento,
                    'nivel_curso': nivel_curso,
                    'dia': row['DIA'],
                    'horario': row['HORARIO'],
                    'recurso_exigido': recurso_final,
                    'alocacao_historica': aloc_hist,
                    'sala_pinada': sala_pinada_ajustada,
                    'sala_obrigatoria': sala_obrigatoria_final,
                    'grupo_especifico': grupo_especifico_final,
                })
                id_evento_counter += 1
    
    df_ev = pd.DataFrame(eventos_processados)
    df_ev.to_csv(os.path.join(path_processed_dir, 'eventos_processados.csv'), sep=';', index=False, encoding='utf-8')

    ucs_unicas = df_ev['cod_uc'].astype(str) + " - " + df_ev['disciplina']
    dados_disciplinas = [{'id_disciplina': d[0], 'nome': d[1], 'creditos': d[2]} for d in [decompor_disciplina(uc) for uc in sorted(ucs_unicas.unique())]]
    pd.DataFrame(dados_disciplinas).to_csv(os.path.join(path_processed_dir, 'lista_disciplinas.csv'), index=False, sep=';', encoding='utf-8')

    professores_limpos = df_ev[~df_ev['professor'].isin(['A Definir', '', 'nan', '---'])]['professor'].unique()
    dados_prof = [{'id_professor': i, 'nome': prof} for i, prof in enumerate(sorted(professores_limpos), 1)]
    pd.DataFrame(dados_prof).to_csv(os.path.join(path_processed_dir, 'lista_professores.csv'), index=False, sep=';', encoding='utf-8')

    turmas_limpas = df_ev[~df_ev['turma'].isin(['', 'nan', '---', 'NaN'])]['turma'].unique()
    dados_turma = []
    for i, turma in enumerate(sorted(turmas_limpas), 1):
        t = str(turma).upper()
        # Regime: Noturno se prefixo N, Integral se prefixo I, desconhecido otherwise
        if t.startswith('N'):
            regime = 'Noturno'
        elif t.startswith('I'):
            regime = 'Integral'
        else:
            regime = 'Desconhecido'
        dados_turma.append({'id_turma': i, 'nome_turma': turma, 'regime': regime})
    pd.DataFrame(dados_turma).to_csv(os.path.join(path_processed_dir, 'lista_turmas.csv'), index=False, sep=';', encoding='utf-8')

    horarios_unicos = df_ev[['dia', 'horario']].drop_duplicates()
    horarios_unicos = horarios_unicos[horarios_unicos['dia'] != 'nan'].dropna()
    dados_horarios = []
    for _, row in horarios_unicos.iterrows():
        h = str(row['horario'])
        periodo = classificar_periodo(h)
        dados_horarios.append({'dia': row['dia'], 'horario': h, 'periodo': periodo})
        
    pd.DataFrame(dados_horarios).sort_values(by=['dia', 'horario']).to_csv(os.path.join(path_processed_dir, 'horarios_disponiveis.csv'), index=False, sep=';', encoding='utf-8')

    return len(df_ev), len(dados_disciplinas), len(dados_prof)
    # Validação automática dos pares prático/teórico
    # (executa após salvar todos os arquivos)
    validar_pares_pratico_teorico(eventos_processados)