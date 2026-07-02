"""Ponto de entrada do motor de meta-heuristica para CAP .

Este script inicializa a instancia processada, carrega os objetos de dominio,
monta as estruturas de decodificacao, gera a solucao inicial pela heuristica
construtiva e avalia a funcao objetivo antes de salvar a grade em CSV.

Functions
---------
main
    Carrega a instancia, gera solucao inicial, avalia e salva a grade.
"""

import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from loader import DataLoader
from decoder import TimetableDecoder
from construction import construir_solucao_inicial
from objective import preparar_slots, calcular_custo
from constraints import PESO_SC1, PESO_SC2, PESO_SC3, PESO_SC4, PESO_SC5, eh_sala_compativel
from sa import simulated_annealing, calcular_temperatura_inicial_ben_ameur
from visual_exporter import exportar_visualizacao_por_sala, exportar_visualizacao_por_professor

# Chamada do relatório final
from utils.reports import relatorio_final, gerar_linhas, salvar
from loader_secretaria import carregar_solucao_secretaria

# Constantes globais (DRY - não repetir)
CABECALHO_ALOCADOS = ['id_evento', 'id_agrupador', 'disciplina', 'professor', 'turma', 'vagas', 'dia', 'horario', 'periodo', 'nivel_curso', 'id_sala', 'nome_sala', 'tipo_sala', 'tipo_sala_requisitado', 'capacidade_sala', 'andar', 'recurso_exigido', 'folga_cap', 'violacao_hc2', 'violacao_hc3', 'violacao_hc4', 'violacao_hc5', 'violacao_hc6']
CABECALHO_NAO_ALOCADOS = ['id_evento', 'id_agrupador', 'disciplina', 'professor', 'turma', 'vagas', 'dia', 'horario', 'codigo_hc', 'motivo']

# Parâmetros padrão do SA (centralizados - usados em todas as etapas)
SA_PARAMS = {
    'max_iter': 5_000_000,
    'temp_final': 0.001,
    'alpha': 0.9985,                # Resfriamento lento
    'n_perturbacoes': 300,         # Amostra para T0
    'p0': 0.10,                    # Taxa de aceitação inicial desejada
    'seed': None,
}


def carregar_dados_base(processed_dir, semestre_dir):
    """Carrega dados base (DRY - centralizado).
    
    Parameters
    ----------
    processed_dir : str
        Diretório base de dados processados (contém arquivos compartilhados).
    semestre_dir : str
        Diretório específico do semestre (contém eventos_processados.csv).
    """
    loader = DataLoader(processed_dir)
    eventos_path = os.path.join(semestre_dir, 'eventos_processados.csv')
    
    return {
        'eventos': loader.carregar_eventos(eventos_path=eventos_path),
        'salas': loader.carregar_salas(),
        'horarios': loader.carregar_horarios(),
        'dist': loader.carregar_distancias(),
        'criterio': loader.carregar_criterio_elevador(),
    }


def preparar_ambiente(semestre_num='1'):
    """Prepara slots e retorna estruturas (DRY).
    
    Parameters
    ----------
    semestre_num : str
        Número do semestre ('1' ou '2').
    """
    base_dir = os.path.dirname(__file__)
    processed_dir = os.path.join(base_dir, '..', 'data', 'processed')
    
    # Mapear número para pasta (1 → 01, 2 → 02)
    semestre_folder = f'{int(semestre_num):02d}'
    semestre_dir = os.path.join(processed_dir, semestre_folder)
    
    dados = carregar_dados_base(processed_dir, semestre_dir)
    slots_por_dia, periodo_por_slot = preparar_slots(dados['horarios'])
    return dados, slots_por_dia, periodo_por_slot


def salvar_grades(decoder, eventos, salas, saida, nome_prefix, cabecalhos):
    """Salva grades (alocados e não-alocados) de forma centralizada (DRY)."""
    l_pq, l_talim, l_nao = gerar_linhas(decoder, eventos, salas)
    
    path_pq = os.path.join(saida, f'{nome_prefix}_pq.csv')
    path_talim = os.path.join(saida, f'{nome_prefix}_talim.csv')
    path_nao = os.path.join(saida, f'{nome_prefix}_nao_alocados.csv')
    
    salvar(path_pq, l_pq, cabecalhos['alocados'])
    salvar(path_talim, l_talim, cabecalhos['alocados'])
    salvar(path_nao, l_nao, cabecalhos['nao_alocados'])
    
    return {
        'pq': (l_pq, path_pq),
        'talim': (l_talim, path_talim),
        'nao': (l_nao, path_nao),
    }
    
def reprocessar_csvs():
    """Reprocessa os CSVs de entrada (DRY)."""
    from build_data import main as executar_pipeline_dados
    print("\n[0] Reprocessando CSVs de entrada...")
    executar_pipeline_dados()
    print("    ✔ CSVs reprocessados com sucesso!\n")


def avaliar_e_relatar_custo(decoder, eventos, salas, dist, criterio, slots_por_dia, periodo_por_slot, label=""):
    """Avalia custo e retorna valores (DRY)."""
    vh, cs = calcular_custo(decoder, eventos, salas, dist, criterio, slots_por_dia, periodo_por_slot)
    fitness = vh + cs
    if label:
        print(f"\n{label}")
        print(f"  HC violadas : {vh:>8,}")
        print(f"  SC penalidades : {cs:>8,}")
        print(f"  Fitness     : {fitness:>8,}")
    return vh, cs, fitness


def test_construction(semestre_num='1'):
    """Testa apenas a solução inicial sem rodar SA.
    
    Parameters
    ----------
    semestre_num : str
        Número do semestre ('1' ou '2').
    """
    BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    semestre_folder = f'{int(semestre_num):02d}'
    OUT_DIR_INIT = os.path.join(BASE_DIR, 'solutions', 'init', semestre_folder)
    os.makedirs(OUT_DIR_INIT, exist_ok=True)

    processed_dir = os.path.join(os.path.dirname(__file__), '..', 'data', 'processed')
    semestre_dir = os.path.join(processed_dir, semestre_folder)
    loader = DataLoader(processed_dir)
    eventos_path = os.path.join(semestre_dir, 'eventos_processados.csv')
    eventos = loader.carregar_eventos(eventos_path=eventos_path)
    salas = loader.carregar_salas()
    if not isinstance(salas, dict):
        raise TypeError(f"O objeto 'salas' deve ser um dicionário, mas veio {type(salas)}. Verifique a origem dos dados.")
    dist = loader.carregar_distancias()
    criterio = loader.carregar_criterio_elevador()
    horarios = loader.carregar_horarios()
    slots_por_dia, periodo_por_slot = preparar_slots(horarios)
    
    CABECALHO = ['id_evento', 'id_agrupador', 'disciplina', 'professor', 'turma', 'vagas', 'dia', 'horario', 'periodo', 'nivel_curso', 'id_sala', 'nome_sala', 'tipo_sala', 'tipo_sala_requisitado', 'capacidade_sala', 'andar', 'recurso_exigido', 'folga_cap', 'violacao_hc2', 'violacao_hc3', 'violacao_hc4', 'violacao_hc5', 'violacao_hc6']
    CABECALHO_NAO = ['id_evento', 'id_agrupador', 'disciplina', 'professor', 'turma', 'vagas', 'dia', 'horario', 'codigo_hc', 'motivo']

    # ==================================================================
    # CONSTRUÇÃO INICIAL
    # ==================================================================
    
    solucao = TimetableDecoder(salas, horarios, eventos)
    
    print("\n" + "="*80)
    print("[TESTE] GERANDO SOLUÇÃO INICIAL (Heurística Construtiva)")
    print("="*80)

    relatorio = construir_solucao_inicial(solucao, eventos, salas)
    solucao.nao_alocados_detalhes = relatorio['nao_alocados']

    print(f"\n    ▶ Eventos alocados   : {relatorio['alocados']} / {len(eventos)}")
    print(f"    ▶ Não alocados       : {len(relatorio['nao_alocados'])}")
    print(f"    ▶ Grupos parciais    : {len(relatorio['grupos_parciais'])}")
    
    # AVALIAÇÃO DA SOLUÇÃO
    print("\n" + "="*80)
    print("[TESTE] AVALIAÇÃO DA FUNÇÃO OBJETIVO (Solução Inicial)")
    print("="*80)
    vh_puro, cs_puro = calcular_custo(solucao, eventos, salas, dist, criterio, slots_por_dia, periodo_por_slot)
    print(f"    Custo hard constraints  : {vh_puro:>6}")
    print(f"    Custo soft constraints  : {cs_puro:>6}")
    print(f"    Fitness total           : {(vh_puro + cs_puro):>6}")

    # SALVANDO GRADES
    print("\n[TESTE] SALVANDO GRADES...")
    l_pq, l_talim, l_nao = gerar_linhas(solucao, eventos, salas)
    path_pq    = os.path.join(OUT_DIR_INIT, 'solucao_teste_pq.csv')
    path_talim = os.path.join(OUT_DIR_INIT, 'solucao_teste_talim.csv')
    salvar(path_pq, l_pq, CABECALHO)
    salvar(path_talim, l_talim, CABECALHO)
    print(f"    ✔ Parque Tecnológico : {len(l_pq):>3} eventos  →  {os.path.relpath(path_pq, BASE_DIR)}")
    print(f"    ✔ TALIM              : {len(l_talim):>3} eventos  →  {os.path.relpath(path_talim, BASE_DIR)}")

    if l_nao:
        path_nao = os.path.join(OUT_DIR_INIT, 'solucao_teste_nao_alocados.csv')
        salvar(path_nao, l_nao, CABECALHO_NAO)
        print(f"    ⚠ Não alocados       : {len(l_nao):>3} eventos  →  {os.path.relpath(path_nao, BASE_DIR)}")
    else:
        print(f"    ✔ Não alocados       : 0 eventos (100% alocação!)")
    
    print("\n" + "="*80)
    print("✅ TESTE DE CONSTRUÇÃO CONCLUÍDO")
    print("="*80 + "\n")


def test_visualization(semestre_num='1'):
    """Exporta visualizações de grade horária por sala e professor.
    
    Parameters
    ----------
    semestre_num : str
        Número do semestre para visualizar ('1' ou '2').
    """
    BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    semestre_folder = f'{int(semestre_num):02d}'
    processed_dir = os.path.join(os.path.dirname(__file__), '..', 'data', 'processed')
    semestre_dir = os.path.join(processed_dir, semestre_folder)
    loader = DataLoader(processed_dir)
    eventos_path = os.path.join(semestre_dir, 'eventos_processados.csv')
    eventos = loader.carregar_eventos(eventos_path=eventos_path)
    salas = loader.carregar_salas()
    if not isinstance(salas, dict):
        raise TypeError(f"O objeto 'salas' deve ser um dicionário, mas veio {type(salas)}.")
    horarios = loader.carregar_horarios()
    slots_por_dia, periodo_por_slot = preparar_slots(horarios)
    
    OUT_DIR_OPT = os.path.join(BASE_DIR, 'solutions', 'optimized', semestre_folder)
    OUT_DIR_INIT = os.path.join(BASE_DIR, 'solutions', 'init', semestre_folder)
    OUT_DIR_VIS = os.path.join(BASE_DIR, 'solutions', 'visualizations', semestre_folder)
    os.makedirs(OUT_DIR_OPT, exist_ok=True)
    os.makedirs(OUT_DIR_VIS, exist_ok=True)
    
    print("\n" + "="*80)
    print("📊 GERADOR DE **VISUALIZAÇÕES** DE GRADE HORÁRIA")
    print("="*80)
    print("[1] Visualizar solução otimizada (SA)")
    print("[2] Visualizar solução inicial (construção)")
    print("[V] Voltar ao menu principal")
    print("[Q] Sair")
    print("="*80)
    
    opcao = input("Escolha uma opção: ").strip()
    
    if opcao == "0":
        return
    
    if opcao not in ["1", "2"]:
        print("❌ Opção inválida.")
        return
    
    # Carregar solução
    if opcao == "1":
        # Solução otimizada
        try:
            import pickle
            path_decoder = os.path.join(OUT_DIR_OPT, 'decoder_otimizado.pkl')
            if not os.path.exists(path_decoder):
                print("⚠ Solução otimizada não encontrada. Execute primeiro a opção 2 do menu principal.")
                return
            with open(path_decoder, 'rb') as f:
                decoder = pickle.load(f)
            tipo_sol = "Otimizada (SA)"
            prefix = "visualizacao_SA"
        except Exception as e:
            print(f"❌ Erro ao carregar solução otimizada: {e}")
            return
    else:
        # Solução inicial
        try:
            import pickle
            path_decoder = os.path.join(OUT_DIR_INIT, 'decoder_inicial.pkl')
            if not os.path.exists(path_decoder):
                print("⚠ Solução inicial não encontrada. Execute primeiro a opção 1 do menu principal.")
                return
            with open(path_decoder, 'rb') as f:
                decoder = pickle.load(f)
            tipo_sol = "Inicial (Construção)"
            prefix = "visualizacao_inicial"
        except Exception as e:
            print(f"❌ Erro ao carregar solução inicial: {e}")
            return
    
    print(f"\n📈 Gerando visualizações para solução {tipo_sol}...")
    
    # Exportar por sala
    print("  ◾ Gerando visualização por sala...")
    path_sala_pq = os.path.join(OUT_DIR_VIS, f'{prefix}_por_sala_PQ.txt')
    path_sala_talim = os.path.join(OUT_DIR_VIS, f'{prefix}_por_sala_TALIM.txt')
    exportar_visualizacao_por_sala(decoder, eventos, salas, slots_por_dia, periodo_por_slot, path_sala_pq, path_sala_talim)
    print(f"     ✔ Parque Tecnológico: {os.path.relpath(path_sala_pq, BASE_DIR)}")
    print(f"     ✔ TALIM: {os.path.relpath(path_sala_talim, BASE_DIR)}")
    
    # Exportar por professor
    print("  ◾ Gerando visualização por professor...")
    path_prof = os.path.join(OUT_DIR_VIS, f'{prefix}_por_professor.txt')
    exportar_visualizacao_por_professor(decoder, eventos, salas, slots_por_dia, periodo_por_slot, path_prof)
    print(f"     ✔ {os.path.relpath(path_prof, BASE_DIR)}")
    
    print("\n✅ Visualizações geradas com sucesso!\n")


def main_secretaria(semestre_num='1'):
    """Roda o SA completo usando a solução manual da secretaria como ponto de partida.

    Difere de ``main()`` apenas no passo [1]: a solução inicial vem de
    ``carregar_solucao_secretaria()`` em vez da heurística construtiva.
    Eventos que ficaram em conflito HC1 no planejamento da secretaria
    (dois eventos atribuídos à mesma sala/slot) são tratados como
    não-alocados e passam pelo mesmo bloco de inserção forçada.

    Saídas são gravadas em ``solutions/secretaria_sa/{semestre}/`` para não
    sobrescrever as soluções geradas pelo fluxo normal.

    Parameters
    ----------
    semestre_num : str
        Número do semestre (``'1'`` ou ``'2'``).
    """
    BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    semestre_folder = f'{int(semestre_num):02d}'
    OUT_DIR_INIT = os.path.join(BASE_DIR, 'solutions', 'secretaria_sa', semestre_folder, 'init')
    OUT_DIR_OPT  = os.path.join(BASE_DIR, 'solutions', 'secretaria_sa', semestre_folder, 'optimized')
    os.makedirs(OUT_DIR_INIT, exist_ok=True)
    os.makedirs(OUT_DIR_OPT,  exist_ok=True)

    print(f"\n{'='*80}")
    print(f"🔄 SA PARTIR DA SOLUÇÃO DA SECRETARIA — SEMESTRE {semestre_num}")
    print(f"  Saídas: solutions/secretaria_sa/{semestre_folder}/")
    print(f"{'='*80}")

    dados, slots_por_dia, periodo_por_slot = preparar_ambiente(semestre_num=semestre_num)
    eventos, salas, dist, criterio = dados['eventos'], dados['salas'], dados['dist'], dados['criterio']
    cabecalhos = {'alocados': CABECALHO_ALOCADOS, 'nao_alocados': CABECALHO_NAO_ALOCADOS}

    # ------------------------------------------------------------------
    # [1] SOLUÇÃO INICIAL: planejamento da secretaria
    # ------------------------------------------------------------------
    print("\n" + "="*60)
    print("[1] CARREGANDO SOLUÇÃO DA SECRETARIA")
    print("="*60)
    solucao = carregar_solucao_secretaria(eventos, salas, dados['horarios'], verbose=True)

    # Eventos do segundo parceiro de cada conflito HC1 estão em alocacao_atual
    # mas não em matriz_alocacao (ver _alocar_permissivo). Para que o SA os
    # trate como movíveis, marcamos esses como não-alocados agora.
    conflitos_hc1 = getattr(solucao, 'conflitos_secretaria', [])
    nao_alocados_conflito = set(ev_novo for _, ev_novo, _, _ in conflitos_hc1)
    for ev_id in nao_alocados_conflito:
        solucao.alocacao_atual[ev_id] = None

    if nao_alocados_conflito:
        print(f"    ⚠ {len(nao_alocados_conflito)} evento(s) do conflito HC1 marcados como não-alocados para reinserção.")

    # ------------------------------------------------------------------
    # [2] AVALIAÇÃO DA SOLUÇÃO INICIAL DA SECRETARIA
    # ------------------------------------------------------------------
    print("\n" + "="*60)
    print("[2] AVALIAÇÃO INICIAL (solução secretaria)")
    print("="*60)
    vh, cs, fitness_init = avaliar_e_relatar_custo(
        solucao, eventos, salas, dist, criterio, slots_por_dia, periodo_por_slot,
        label="Solução Secretaria (antes de qualquer ajuste)"
    )

    grades_init = salvar_grades(solucao, eventos, salas, OUT_DIR_INIT, 'secretaria_inicial', cabecalhos)
    for tipo, (linhas, path) in grades_init.items():
        label = '✔' if linhas or tipo == 'nao' else '⚠'
        print(f"    {label} {tipo.upper():<5} : {len(linhas):>3} eventos  →  {os.path.relpath(path, BASE_DIR)}")

    # ------------------------------------------------------------------
    # [3] INSERÇÃO FORÇADA dos eventos não-alocados (conflitos HC1)
    # ------------------------------------------------------------------
    print("\n[3] INSERÇÃO FORÇADA DE NÃO ALOCADOS (conflitos HC1)...")
    forcados = []
    nao_alocados_ids = [e.id_evento for e in eventos if solucao.alocacao_atual.get(e.id_evento) is None]

    for ev_id in nao_alocados_ids:
        ev = next(e for e in eventos if e.id_evento == ev_id)
        id_temporal = f"{ev.dia}_{ev.horario}"

        if getattr(ev, 'sala_pinada', None) not in (None, '', 'nan', '---'):
            sala_pinada = salas.get(ev.sala_pinada)
            if sala_pinada and solucao.matriz_alocacao[sala_pinada.id_sala][id_temporal] is None:
                solucao.alocar_evento(ev.id_evento, sala_pinada.id_sala, id_temporal, ev.professor, str(ev.id_agrupador))
            continue

        salas_vazias = [s for s in salas.values() if solucao.matriz_alocacao[s.id_sala][id_temporal] is None]
        salas_compat = [s for s in salas_vazias if eh_sala_compativel(ev, s)]
        if salas_compat:
            salas_compat.sort(key=lambda s: abs(s.capacidade - ev.vagas))
            sala_escolhida = salas_compat[0]
            solucao.alocar_evento(ev.id_evento, sala_escolhida.id_sala, id_temporal, ev.professor, str(ev.id_agrupador))
            forcados.append(ev.id_evento)

    if forcados:
        print(f"    ✔ {len(forcados)} evento(s) reinserido(s) em salas compatíveis.")
    else:
        print("    ✔ Nenhuma reinserção necessária.")

    vh, cs, fitness_pos_forca = avaliar_e_relatar_custo(
        solucao, eventos, salas, dist, criterio, slots_por_dia, periodo_por_slot,
        label="Após reinserção forçada"
    )

    # ------------------------------------------------------------------
    # [4] TEMPERATURA INICIAL
    # ------------------------------------------------------------------
    print("\n[4] CALCULANDO TEMPERATURA INICIAL (Ben Ameur)...")
    temp_inicial = calcular_temperatura_inicial_ben_ameur(
        solucao, eventos, salas, dist, criterio, slots_por_dia, periodo_por_slot,
        n_perturbacoes=SA_PARAMS['n_perturbacoes'], p0=SA_PARAMS['p0'], seed=SA_PARAMS['seed']
    )
    print(f"    Temperatura inicial: {temp_inicial:.2f}")

    # ------------------------------------------------------------------
    # [5] OTIMIZAÇÃO COM SA
    # ------------------------------------------------------------------
    print("\n" + "="*60)
    print("[5] OTIMIZANDO COM SIMULATED ANNEALING")
    print("="*60)
    solucao_otimizada, custo_otimizado, historico, historico_movimentos = simulated_annealing(
        decoder=solucao, eventos=eventos, salas=salas, dist=dist, criterio=criterio,
        slots_por_dia=slots_por_dia, periodo_por_slot=periodo_por_slot,
        max_iter=SA_PARAMS['max_iter'],
        temp_inicial=temp_inicial,
        temp_final=SA_PARAMS['temp_final'],
        alpha=SA_PARAMS['alpha'],
        seed=SA_PARAMS['seed'],
        verbose=True
    )

    melhoria = fitness_pos_forca - custo_otimizado
    perc = 100 * melhoria / fitness_pos_forca if fitness_pos_forca > 0 else 0
    print(f"\n" + "="*60)
    print("[RESUMO]")
    print("="*60)
    print(f"    Fitness secretaria (baseline)   : {fitness_init:>10,}")
    print(f"    Fitness antes SA (pós-força)   : {fitness_pos_forca:>10,}")
    print(f"    Fitness depois SA               : {custo_otimizado:>10,}")
    print(f"    Melhoria SA                     : {melhoria:>10,}  (Δ {perc:.2f}%)")
    print("="*60)

    # ------------------------------------------------------------------
    # [6] SALVAR GRADES OTIMIZADAS
    # ------------------------------------------------------------------
    print("\n[6] SALVANDO GRADES OTIMIZADAS...")
    grades_opt = salvar_grades(solucao_otimizada, eventos, salas, OUT_DIR_OPT, 'secretaria_SA', cabecalhos)
    for tipo, (linhas, path) in grades_opt.items():
        label = '✔' if linhas or tipo == 'nao' else '⚠'
        print(f"    {label} {tipo.upper():<5} : {len(linhas):>3} eventos  →  {os.path.relpath(path, BASE_DIR)}")

    import pickle, json
    with open(os.path.join(OUT_DIR_OPT, 'decoder_otimizado.pkl'), 'wb') as f:
        pickle.dump(solucao_otimizada, f)
    with open(os.path.join(OUT_DIR_OPT, 'historico_convergencia.json'), 'w') as f:
        json.dump(historico, f)

    print("\n" + "="*60)
    print("✅ CONCLUÍDO — soluções salvas em solutions/secretaria_sa/")
    print("="*60 + "\n")


def avaliar_solucao_secretaria(semestre_num='1'):
    """Carrega e avalia a solução manual da secretaria usando a função objetivo.

    Não roda nenhuma metaheurística. Serve como linha de base (baseline) para
    comparar com as soluções geradas pelo SA.

    Parameters
    ----------
    semestre_num : str
        Número do semestre ('1' ou '2').
    """
    BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    semestre_folder = f'{int(semestre_num):02d}'
    OUT_DIR = os.path.join(BASE_DIR, 'solutions', 'secretaria', semestre_folder)
    os.makedirs(OUT_DIR, exist_ok=True)

    print(f"\n{'='*80}")
    print(f"📋 AVALIANDO SOLUÇÃO DA SECRETARIA — SEMESTRE {semestre_num}")
    print(f"{'='*80}")

    dados, slots_por_dia, periodo_por_slot = preparar_ambiente(semestre_num=semestre_num)
    eventos, salas, dist, criterio = dados['eventos'], dados['salas'], dados['dist'], dados['criterio']

    # Carrega decoder fiel à alocação da secretaria (permissivo, sem correções)
    decoder = carregar_solucao_secretaria(eventos, salas, dados['horarios'], verbose=True)

    # Avalia pela função objetivo
    vh, cs, fitness = avaliar_e_relatar_custo(
        decoder, eventos, salas, dist, criterio, slots_por_dia, periodo_por_slot,
        label="Solução Manual da Secretaria"
    )

    # Salva grades no mesmo formato das soluções do SA
    cabecalhos = {'alocados': CABECALHO_ALOCADOS, 'nao_alocados': CABECALHO_NAO_ALOCADOS}
    grades = salvar_grades(decoder, eventos, salas, OUT_DIR, 'solucao_secretaria', cabecalhos)
    print(f"\n[SECRETARIA] Grades salvas em: solutions/secretaria/{semestre_folder}/")
    for tipo, (linhas, path) in grades.items():
        print(f"    {tipo.upper():<5} : {len(linhas):>3} eventos  →  {os.path.relpath(path, BASE_DIR)}")

    # Relatório de conflitos HC1 detectados
    conflitos = getattr(decoder, 'conflitos_secretaria', [])
    if conflitos:
        import csv
        path_conflitos = os.path.join(OUT_DIR, 'conflitos_hc1.csv')
        with open(path_conflitos, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f, delimiter=';')
            writer.writerow(['ev_ocupante', 'ev_novo', 'id_sala', 'id_temporal'])
            writer.writerows(conflitos)
        print(f"    ⚠ Conflitos HC1: {len(conflitos)} registros → {os.path.relpath(path_conflitos, BASE_DIR)}")

    print(f"\n{'='*80}")
    print(f"✅ Avaliação da secretaria concluída — fitness={fitness:,}  (HC={vh:,} + SC={cs:,})")
    print(f"{'='*80}\n")


def menu_semestre():
    """Menu para escolher qual semestre processar."""
    while True:
        print("\n" + "="*80)
        print("📚 ESCOLHA O SEMESTRE")
        print("="*80)
        print("[1] Semestre 1")
        print("[2] Semestre 2")
        print("[V] Voltar")
        print("="*80)
        
        opcao = input("Escolha o semestre: ").strip()
        
        if opcao in ["1", "2"]:
            return opcao
        elif opcao.upper() == "V":
            return None
        else:
            print("❌ Opção inválida. Tente novamente.\n")


def menu_principal():
    """Menu interativo para escolher entre testes e motor completo."""
    while True:
        print("\n" + "="*80)
        print("🎯 MENU PRINCIPAL - MOTOR DE CAP ")
        print("="*80)
        print("[0] ⚙️ Reprocessar CSVs de entrada (salas, agendamentos, etc.)")
        print("[1] 🧪 Testar construção inicial (sem meta-heurística)")
        print("[2] 🚀 Rodar motor completo (Construção + Simulated Annealing)")
        print("[3] 📊 Gerar visualizações de grade horária")
        print("[4] 📋 Avaliar solução manual da secretaria")
        print("[5] 🔄 Rodar SA a partir da solução da secretaria")
        print("[V] 🔙 Voltar")
        print("[Q] 🚪 Sair")
        print("="*80)
        
        opcao = input("Escolha uma opção: ").strip()
        
        if opcao == "0":
            reprocessar_csvs()
        elif opcao == "1":
            semestre_num = menu_semestre()
            if semestre_num:
                test_construction(semestre_num=semestre_num)
        elif opcao == "2":
            semestre_num = menu_semestre()
            if semestre_num:
                main(semestre_num=semestre_num)
        elif opcao == "3":
            semestre_num = menu_semestre()
            if semestre_num:
                test_visualization(semestre_num=semestre_num)
        elif opcao == "4":
            semestre_num = menu_semestre()
            if semestre_num:
                avaliar_solucao_secretaria(semestre_num=semestre_num)
        elif opcao == "5":
            semestre_num = menu_semestre()
            if semestre_num:
                main_secretaria(semestre_num=semestre_num)
        elif opcao.upper() == "Q":
            print("\n👋 Encerrando...")
            break
        elif opcao.upper() == "V":
            return
        else:
            print("❌ Opção inválida. Tente novamente.\n")


def main(semestre_num='1'):
    """Executa o motor completo para um semestre específico.
    
    Parameters
    ----------
    semestre_num : str
        Número do semestre a processar ('1' ou '2').
    """
    BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    semestre_folder = f'{int(semestre_num):02d}'
    OUT_DIR_INIT = os.path.join(BASE_DIR, 'solutions', 'init', semestre_folder)
    OUT_DIR_OPT = os.path.join(BASE_DIR, 'solutions', 'optimized', semestre_folder)
    os.makedirs(OUT_DIR_INIT, exist_ok=True)
    os.makedirs(OUT_DIR_OPT, exist_ok=True)

    print(f"\n{'='*80}")
    print(f"📅 PROCESSANDO SEMESTRE {semestre_num}")
    print(f"  Dados: data/processed/{semestre_folder}")
    print(f"  Saídas: solutions/init/{semestre_folder} e solutions/optimized/{semestre_folder}")
    print(f"{'='*80}")

    # Carregar dados uma única vez (DRY)
    dados, slots_por_dia, periodo_por_slot = preparar_ambiente(semestre_num=semestre_num)
    eventos, salas, dist, criterio = dados['eventos'], dados['salas'], dados['dist'], dados['criterio']
    
    if not isinstance(salas, dict):
        raise TypeError(f"O objeto 'salas' deve ser um dicionário, mas veio {type(salas)}. Verifique a origem dos dados.")
    
    silencio = "s"  # Para pular mensagens interativas
    cabecalhos = {
        'alocados': CABECALHO_ALOCADOS,
        'nao_alocados': CABECALHO_NAO_ALOCADOS,
    }
    
    # ------------------------------------------------------------------
    # [1] SOLUÇÃO INICIAL
    # ------------------------------------------------------------------
    solucao = TimetableDecoder(salas, dados['horarios'], eventos)
    
    print("\n" + "="*60)
    print("[1] GERANDO SOLUÇÃO INICIAL (Heurística Construtiva)")
    print("="*60)

    relatorio = construir_solucao_inicial(solucao, eventos, salas)
    solucao.nao_alocados_detalhes = relatorio['nao_alocados']
    conflitos_sala_obr = relatorio.get('conflitos_sala_obrigatoria', [])

    print(f"\n    ▶ Eventos alocados   : {relatorio['alocados']} / {len(eventos)}")
    print(f"    ▶ Não alocados       : {len(relatorio['nao_alocados'])}")
    print(f"    ▶ Grupos parciais    : {len(relatorio['grupos_parciais'])}")
    
    # ------------------------------------------------------------------
    # [2] AVALIAÇÃO INICIAL
    # ------------------------------------------------------------------
    print("\n" + "="*60)
    print("[2] AVALIAÇÃO INICIAL")
    print("="*60)
    vh, cs, fitness_init = avaliar_e_relatar_custo(
        solucao, eventos, salas, dist, criterio, slots_por_dia, periodo_por_slot,
        label="Solução Inicial (HC Pura)"
    )
    print(f"    [DEBUG] fitness_init SALVO: {fitness_init:,}")  # DEBUG
    
    # Salvar grades iniciais
    print("\n[3] SALVANDO GRADES INICIAIS...")
    grades_init = salvar_grades(solucao, eventos, salas, OUT_DIR_INIT, 'solucao_inicial', cabecalhos)
    for tipo, (linhas, path) in grades_init.items():
        label = '✔' if linhas or tipo == 'nao' else '⚠'
        print(f"    {label} {tipo.upper():<5} : {len(linhas):>3} eventos  →  {os.path.relpath(path, BASE_DIR)}")
    
    # Salvar decoder inicial
    import pickle
    path_decoder_inicial = os.path.join(OUT_DIR_INIT, 'decoder_inicial.pkl')
    with open(path_decoder_inicial, 'wb') as f:
        pickle.dump(solucao, f)
    
    # ------------------------------------------------------------------
    # [4] INSERÇÃO FORÇADA
    # ------------------------------------------------------------------
    print("\n[4] INSERÇÃO FORÇADA DE NÃO ALOCADOS...")
    
    forcados = []
    nao_alocados_ids = [e.id_evento for e in eventos if solucao.alocacao_atual.get(e.id_evento) is None]

    for ev_id in nao_alocados_ids:
        ev = next(e for e in eventos if e.id_evento == ev_id)
        id_temporal = f"{ev.dia}_{ev.horario}"

        if getattr(ev, 'sala_pinada', None) not in (None, '', 'nan', '---'):
            sala_pinada = salas.get(ev.sala_pinada)
            if sala_pinada is None:
                continue
            if solucao.matriz_alocacao[sala_pinada.id_sala][id_temporal] is None:
                solucao.alocar_evento(ev.id_evento, sala_pinada.id_sala, id_temporal, ev.professor, str(ev.id_agrupador))
            continue

        salas_vazias = [s for s in salas.values() if solucao.matriz_alocacao[s.id_sala][id_temporal] is None]
        if salas_vazias:
            salas_compatibles = [s for s in salas_vazias if eh_sala_compativel(ev, s)]
            if salas_compatibles:
                salas_compatibles.sort(key=lambda s: abs(s.capacidade - ev.vagas))
                sala_escolhida = salas_compatibles[0]
                solucao.alocar_evento(ev.id_evento, sala_escolhida.id_sala, id_temporal, ev.professor, str(ev.id_agrupador))
                forcados.append({'id_evento': ev.id_evento, 'disciplina': ev.disciplina,
                    'professor': ev.professor, 'turma': ev.turma, 'vagas': ev.vagas, 
                    'dia': ev.dia, 'horario': ev.horario, 'id_sala': sala_escolhida.id_sala, 
                    'nome_sala': sala_escolhida.nome, 'tipo_sala': sala_escolhida.tipo, 
                    'capacidade_sala': sala_escolhida.capacidade, 'motivo': 'Forçado em sala compatível'})
            # Se não houver sala compatível, deixa não alocado (sem suavização)
    
    if forcados:
        path_forcados = os.path.join(OUT_DIR_INIT, 'solucao_inicial_forcados.csv')
        campos_forcados = ['id_evento', 'disciplina', 'professor', 'turma', 'vagas', 'dia', 'horario', 'id_sala', 'nome_sala', 'tipo_sala', 'capacidade_sala', 'motivo']
        salvar(path_forcados, forcados, campos_forcados)
        print(f"    ✔ Disciplinas forçadas salvas em: {os.path.relpath(path_forcados, BASE_DIR)}")

    _, _, l_nao2 = gerar_linhas(solucao, eventos, salas)
    path_nao2 = os.path.join(OUT_DIR_INIT, 'solucao_inicial_nao_alocados_pos_forca.csv')
    salvar(path_nao2, l_nao2, cabecalhos['nao_alocados'])
    
    if l_nao2:
        print(f"    ⚠ Não alocados após força : {len(l_nao2):>3} eventos  →  {os.path.relpath(path_nao2, BASE_DIR)}")
    else:
        print("    ✔ 100% alocados após inserção forçada!")

    # Reavalia após força
    vh, cs, fitness_pos_forca = avaliar_e_relatar_custo(
        solucao, eventos, salas, dist, criterio, slots_por_dia, periodo_por_slot,
        label="Após Inserção Forçada"
    )
    print(f"    [DEBUG] fitness_init (ANTES força): {fitness_init:,}")  # DEBUG
    print(f"    [DEBUG] fitness_pos_forca (DEPOIS força): {fitness_pos_forca:,}")  # DEBUG
    print(f"    [DEBUG] DIFERENÇA FORÇA: {fitness_init - fitness_pos_forca:,}")  # DEBUG
    
    # ------------------------------------------------------------------
    # [5] TEMPERATURA INICIAL
    # ------------------------------------------------------------------
    print("\n[5] CALCULANDO TEMPERATURA INICIAL (Ben Ameur)...")
    temp_inicial = calcular_temperatura_inicial_ben_ameur(
        solucao, eventos, salas, dist, criterio, slots_por_dia, periodo_por_slot,
        n_perturbacoes=SA_PARAMS['n_perturbacoes'], p0=SA_PARAMS['p0'], seed=SA_PARAMS['seed']
    ) 
    print(f"    Temperatura inicial: {temp_inicial:.2f}")
    print(f"    [DEBUG] Parâmetros SA: α={SA_PARAMS['alpha']}, T0={temp_inicial:.2f}, Tf={SA_PARAMS['temp_final']}, max_iter={SA_PARAMS['max_iter']}")

    total_alocados = sum(1 for e in eventos if solucao.alocacao_atual.get(e.id_evento) is not None)
    print(f"\n[DEBUG] Eventos alocados antes do SA: {total_alocados} / {len(eventos)}")

    # ------------------------------------------------------------------
    # [6] OTIMIZAÇÃO COM SA
    # ------------------------------------------------------------------
    print("\n" + "="*60)
    print("[6] OTIMIZANDO COM SIMULATED ANNEALING")
    print("="*60)

    solucao_otimizada, custo_otimizado, historico, historico_movimentos = simulated_annealing(
        decoder=solucao, eventos=eventos, salas=salas, dist=dist, criterio=criterio,
        slots_por_dia=slots_por_dia, periodo_por_slot=periodo_por_slot,
        max_iter=SA_PARAMS['max_iter'], 
        temp_inicial=temp_inicial, 
        temp_final=SA_PARAMS['temp_final'], 
        alpha=SA_PARAMS['alpha'],
        seed=SA_PARAMS['seed'], 
        verbose=True
    )
    
    total_alocados_otim = sum(1 for e in eventos if solucao_otimizada.alocacao_atual.get(e.id_evento) is not None)
    print(f"[DEBUG] Eventos alocados após SA: {total_alocados_otim} / {len(eventos)}")

    print(f"\n" + "="*60)
    print("[RESUMO - FORÇA + SA]")
    print("="*60)
    print(f"    Fitness ANTES SA (pós-força)  : {fitness_pos_forca:>8,}")
    print(f"    Fitness DEPOIS SA             : {custo_otimizado:>8,}")
    melhoria = fitness_pos_forca - custo_otimizado
    perc = 100 * melhoria / fitness_pos_forca if fitness_pos_forca > 0 else 0
    print(f"    Melhoria (SA apenas)          : {melhoria:>8,} (Δ {perc:.2f}%)")
    print("="*60)

    # ------------------------------------------------------------------
    # [7] SALVAR GRADES OTIMIZADAS
    # ------------------------------------------------------------------
    print("\n[7] SALVANDO GRADES OTIMIZADAS...")
    grades_opt = salvar_grades(solucao_otimizada, eventos, salas, OUT_DIR_OPT, 'solucao_SA', cabecalhos)
    for tipo, (linhas, path) in grades_opt.items():
        label = '✔' if linhas or tipo == 'nao' else '⚠'
        print(f"    {label} {tipo.upper():<5} : {len(linhas):>3} eventos  →  {os.path.relpath(path, BASE_DIR)}")
    
    path_decoder_opt = os.path.join(OUT_DIR_OPT, 'decoder_otimizado.pkl')
    with open(path_decoder_opt, 'wb') as f:
        pickle.dump(solucao_otimizada, f)

    print("\n" + "="*60)
    print("✅ MOTOR CONCLUÍDO - Soluções salvas com sucesso")
    print("="*60)
    
    # Salvar histórico de convergência para análise posterior
    import json
    path_historico = os.path.join(OUT_DIR_OPT, 'historico_convergencia.json')
    with open(path_historico, 'w') as f:
        json.dump(historico, f)
    print(f"\n📊 Histórico de convergência salvo: {os.path.relpath(path_historico, BASE_DIR)}")
    print("   Use para plotar: custo, melhor_custo, temperatura, aceitacoes por iteração")

    # Salvar histórico de movimentos por período (vizinhanças)
    path_historico_movimentos = os.path.join(OUT_DIR_OPT, 'historico_movimentos_periodo.json')
    with open(path_historico_movimentos, 'w') as f:
        json.dump(historico_movimentos, f, indent=2)
    print(f"\n🔄 Histórico de movimentos por período salvo: {os.path.relpath(path_historico_movimentos, BASE_DIR)}")
    print("   Use para plotar: distribuição de tentativas de vizinhanças por fase")

    # Relatório final (usando parâmetros centralizados)
    # IMPORTANTE: usar fitness_pos_forca (APÓS inserção forçada, ANTES do SA)
    # para que a "Melhoria" no relatório reflita apenas o impacto do SA, não da força
    relatorio_final(
        solucao_otimizada, custo_otimizado, 0, eventos, salas, 
        grades_init['pq'][0], grades_init['talim'][0], grades_init['nao'][0],
        grades_opt['pq'][0], grades_opt['talim'][0], grades_opt['nao'][0],
        conflitos_sala_obr=conflitos_sala_obr,
        temp_inicial=temp_inicial,
        fitness_val=fitness_pos_forca,  # Custo ANTES do SA (já com todos alocados)
        alpha=SA_PARAMS['alpha'],
        max_iter=SA_PARAMS['max_iter'],
        temp_final=SA_PARAMS['temp_final'],
        seed=SA_PARAMS['seed'],
        BASE_DIR=BASE_DIR,
        OUT_DIR_OPT=OUT_DIR_OPT
    )


if __name__ == "__main__":
    menu_principal()
