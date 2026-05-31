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

import pandas as pd
import os
from cleaning import (
    extrair_id_e_andar,
    limpar_nome_sala,
    mapear_recursos,
    inferir_recurso,
    decompor_disciplina,
    classificar_periodo,
    normalizar_nivel_curso,
)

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
    - Andar 4: sempre ``Laboratorio de Informatica`` (todos os 4XX sao labs de TI).
    - Andares 2 e 3: numero de sala com sufixo <= 10 e ``Teorica``;
      sufixo > 10 e ``Laboratorio`` (ex: 212, 313, 317).
    - Demais casos (id_sala == 'ALT', andar desconhecido): fallback pelo nome bruto.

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
        Um de: ``'Teorica'``, ``'Laboratorio'`` ou ``'Laboratorio de Informatica'``.
    """
    if id_sala != 'ALT':
        try:
            sufixo = int(id_sala) % 100  # Ultimos dois digitos do codigo de sala
            if andar == 4:
                return 'Laboratorio de Informatica'
            if andar in (2, 3):
                return 'Teorica' if sufixo <= 10 else 'Laboratorio'
        except (ValueError, TypeError):
            pass
    # Fallback para salas sem numeracao padrao (ALT, auditorios, etc.)
    return 'Laboratorio' if 'lab' in nome_bruto.lower() else 'Teorica'


def _detectar_salas_pinadas(df: pd.DataFrame, salas_tipo: dict) -> dict:
    """Detecta pares (disciplina, professor) que devem ser fixados em uma sala.

    Um par e considerado pinado quando todos os eventos com anotacao de sala
    historica nao-nula apontam consistentemente para a mesma sala, e essa sala
    e do tipo 'Laboratorio' ou 'Laboratorio de Informatica' (nao Teorica).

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
        Mapeamento {(disciplina, professor): id_sala} para pares pinados.
    """
    def _sala_hist(hist):
        id_sala, _ = extrair_id_e_andar(str(hist))
        return id_sala if id_sala != 'ALT' else None

    df_work = df[['UNIDADE CURRICULAR', 'DOCENTE', 'ALOCACAO_HISTORICA']].copy()
    df_work['sala_hist'] = df_work['ALOCACAO_HISTORICA'].apply(_sala_hist)

    pinning_map = {}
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

    # Forçar pinning de Bioquímica para LAB 317 e Circuitos Elétricos para LAB 312
    for idx, row in df.iterrows():
        disc = row['UNIDADE CURRICULAR']
        prof = row['DOCENTE']
        sala_hist = str(row['ALOCACAO_HISTORICA'])
        # Bioquímica: pinar apenas para LAB 317 (fixo), nunca para sala teórica
        if 'Bioquímica' in disc and '317' in sala_hist:
            pinning_map[(disc, prof, sala_hist)] = '317'
        # Circuitos Elétricos: só pinamos se for LAB 312
        if 'Circuitos Elétricos' in disc and '312' in sala_hist:
            pinning_map[(disc, prof, sala_hist)] = '312'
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
        processados.append({
            'id_sala': id_sala,
            'nome': limpar_nome_sala(nome_bruto),
            'capacidade': row['Quantidade de carteiras de alunos 2026'],
            'andar': andar,
            'unidade': 'PQ' if 'Parque' in str(row['Unidade (Talim ou Parque Tecnológico)']) else 'TALIM',
            'tipo': _classificar_tipo_sala(id_sala, andar, nome_bruto),
            'recursos': mapear_recursos(row)
        })
        
    df_final = pd.DataFrame(processados)
    df_final.to_csv(path_processed, sep=';', index=False, encoding='utf-8')
    return len(df_final)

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
    
    for idx, row in df.iterrows():
        disciplina_full = row['UNIDADE CURRICULAR']
        aloc_hist = row['ALOCACAO_HISTORICA']
        nivel_curso = normalizar_nivel_curso(row.get('NIVEL_CURSO', ''), disciplina_full)
        recurso_base = inferir_recurso(disciplina_full, aloc_hist)
        
        # Para disciplinas com partes prática + teórica (ex: Laboratório de Bioquímica),
        # os dados brutos já contêm dois eventos separados: um teórico (SL305, SL308, etc)
        # e outro prático (LAB 317, etc). Preciso ajustar o evento teórico para garantir
        # alocação em sala teórica apenas, com capacidade reduzida à metade.
        # Sincronismo: ambos eventos têm mesmo id_agrupador e mesmo horário.
        # Rastreabilidade: mesmos dia/hora/professor permitem identificar pares.
        vagas_evento = int(row['VAGAS'])
        recurso_final = recurso_base
        
        # Detecta evento teórico de Bioquímica: tem recurso='bancada' mas alocacao histórica
        # é sala teórica (não LAB 317). Converte para recurso='teorica' e reduz vagas.
        if (recurso_base == 'bancada' and 
            'bioquímica' in disciplina_full.lower() and 
            '317' not in aloc_hist):
            # Este é o evento teórico: muda recurso e reduz capacidade
            recurso_final = 'teorica'
            vagas_evento = vagas_evento // 2  # Metade da capacidade
        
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
            'sala_pinada': pinning_map.get((disciplina_full, row['DOCENTE'], aloc_hist), ''),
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