"""Ponto de entrada do motor de meta-heuristica para timetabling.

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

# Constantes globais (DRY - não repetir)
CABECALHO_ALOCADOS = ['id_evento', 'id_agrupador', 'disciplina', 'professor', 'turma', 'vagas', 'dia', 'horario', 'periodo', 'nivel_curso', 'id_sala', 'nome_sala', 'tipo_sala', 'tipo_sala_requisitado', 'capacidade_sala', 'andar', 'recurso_exigido', 'folga_cap', 'violacao_hc2', 'violacao_hc3', 'violacao_hc4', 'violacao_hc5', 'violacao_hc6']
CABECALHO_NAO_ALOCADOS = ['id_evento', 'id_agrupador', 'disciplina', 'professor', 'turma', 'vagas', 'dia', 'horario', 'codigo_hc', 'motivo']

# Parâmetros padrão do SA
SA_PARAMS = {
    'max_iter': 1_000_000,
    'temp_final': 0.005,
    'alpha': 0.995,
    'n_perturbacoes': 300,
    'p0': 0.85,
    'seed': 42,
}


def carregar_dados_base(processed_dir):
    """Carrega dados base (DRY - centralizado)."""
    loader = DataLoader(processed_dir)
    return {
        'eventos': loader.carregar_eventos(),
        'salas': loader.carregar_salas(),
        'horarios': loader.carregar_horarios(),
        'dist': loader.carregar_distancias(),
        'criterio': loader.carregar_criterio_elevador(),
    }


def preparar_ambiente():
    """Prepara slots e retorna estruturas (DRY)."""
    processed_dir = os.path.join(os.path.dirname(__file__), '..', 'data', 'processed')
    dados = carregar_dados_base(processed_dir)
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


def test_construction():
    """Testa apenas a solução inicial sem rodar SA."""
    BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    OUT_DIR_INIT = os.path.join(BASE_DIR, 'solutions', 'init')
    os.makedirs(OUT_DIR_INIT, exist_ok=True)

    processed_dir = os.path.join(os.path.dirname(__file__), '..', 'data', 'processed')
    loader = DataLoader(processed_dir)
    eventos = loader.carregar_eventos()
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
    print(f"    Fitness total           : {(vh_puro * 10_000 + cs_puro):>6}")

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


def test_visualization():
    """Exporta visualizações de grade horária por sala e professor."""
    BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    processed_dir = os.path.join(os.path.dirname(__file__), '..', 'data', 'processed')
    loader = DataLoader(processed_dir)
    eventos = loader.carregar_eventos()
    salas = loader.carregar_salas()
    if not isinstance(salas, dict):
        raise TypeError(f"O objeto 'salas' deve ser um dicionário, mas veio {type(salas)}.")
    horarios = loader.carregar_horarios()
    slots_por_dia, periodo_por_slot = preparar_slots(horarios)
    
    OUT_DIR_OPT = os.path.join(BASE_DIR, 'solutions', 'optimized')
    OUT_DIR_INIT = os.path.join(BASE_DIR, 'solutions', 'init')
    OUT_DIR_VIS = os.path.join(BASE_DIR, 'solutions', 'visualizations')
    os.makedirs(OUT_DIR_OPT, exist_ok=True)
    os.makedirs(OUT_DIR_VIS, exist_ok=True)
    
    print("\n" + "="*80)
    print("📊 GERADOR DE VISUALIZAÇÕES DE GRADE HORÁRIA")
    print("="*80)
    print("[1] Visualizar solução otimizada (SA)")
    print("[2] Visualizar solução inicial (construção)")
    print("[0] Voltar ao menu principal")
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


def menu_principal():
    """Menu interativo para escolher entre testes e motor completo."""
    while True:
        print("\n" + "="*80)
        print("🎯 MENU PRINCIPAL - MOTOR DE TIMETABLING")
        print("="*80)
        print("[1] 🧪 Testar construção inicial (sem meta-heurística)")
        print("[2] 🚀 Rodar motor completo (Construção + Simulated Annealing)")
        print("[3] 📊 Gerar visualizações de grade horária")
        print("[V] 🔙 Voltar")
        print("[Q] 🚪 Sair")
        print("="*80)
        
        opcao = input("Escolha uma opção: ").strip()
        
        if opcao == "1":
            test_construction()
        elif opcao == "2":
            main()
        elif opcao == "3":
            test_visualization()
        elif opcao.upper() == "Q":
            print("\n👋 Encerrando...")
            break
        elif opcao.upper() == "V":
            return
        else:
            print("❌ Opção inválida. Tente novamente.\n")


def main():
    BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    OUT_DIR_INIT = os.path.join(BASE_DIR, 'solutions', 'init')
    OUT_DIR_OPT = os.path.join(BASE_DIR, 'solutions', 'optimized')
    os.makedirs(OUT_DIR_INIT, exist_ok=True)
    os.makedirs(OUT_DIR_OPT, exist_ok=True)

    # Carregar dados uma única vez (DRY)
    dados, slots_por_dia, periodo_por_slot = preparar_ambiente()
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
            else:
                salas_com_suavizacao = [s for s in salas_vazias if s.capacidade > 0 and
                    (s.unidade != 'TALIM' or getattr(ev, 'nivel_curso', '') == 'pos')]
                if salas_com_suavizacao:
                    salas_com_suavizacao.sort(key=lambda s: abs(s.capacidade - ev.vagas))
                    sala_escolhida = salas_com_suavizacao[0]
                    solucao.alocar_evento(ev.id_evento, sala_escolhida.id_sala, id_temporal, ev.professor, str(ev.id_agrupador))
                    forcados.append({'id_evento': ev.id_evento, 'disciplina': ev.disciplina,
                        'professor': ev.professor, 'turma': ev.turma, 'vagas': ev.vagas, 
                        'dia': ev.dia, 'horario': ev.horario, 'id_sala': sala_escolhida.id_sala, 
                        'nome_sala': sala_escolhida.nome, 'tipo_sala': sala_escolhida.tipo, 
                        'capacidade_sala': sala_escolhida.capacidade, 
                        'motivo': f'Forçado (suavizadas HC3/HC4) - Vagas:{ev.vagas} > Cap:{sala_escolhida.capacidade}'})
    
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
    
    # ------------------------------------------------------------------
    # [5] TEMPERATURA INICIAL
    # ------------------------------------------------------------------
    print("\n[5] CALCULANDO TEMPERATURA INICIAL (Ben Ameur)...")
    temp_inicial = calcular_temperatura_inicial_ben_ameur(
        solucao, eventos, salas, dist, criterio, slots_por_dia, periodo_por_slot,
        n_perturbacoes=SA_PARAMS['n_perturbacoes'], p0=SA_PARAMS['p0'], seed=SA_PARAMS['seed']
    ) 
    print(f"    Temperatura inicial: {temp_inicial:.2f}")

    total_alocados = sum(1 for e in eventos if solucao.alocacao_atual.get(e.id_evento) is not None)
    print(f"\n[DEBUG] Eventos alocados antes do SA: {total_alocados} / {len(eventos)}")

    # ------------------------------------------------------------------
    # [6] OTIMIZAÇÃO COM SA
    # ------------------------------------------------------------------
    print("\n" + "="*60)
    print("[6] OTIMIZANDO COM SIMULATED ANNEALING")
    print("="*60)

    solucao_otimizada, custo_otimizado, historico = simulated_annealing(
        decoder=solucao, eventos=eventos, salas=salas, dist=dist, criterio=criterio,
        slots_por_dia=slots_por_dia, periodo_por_slot=periodo_por_slot,
        max_iter=SA_PARAMS['max_iter'], 
        temp_inicial=temp_inicial, 
        temp_final=SA_PARAMS['temp_final'], 
        alpha=SA_PARAMS['alpha'],  # Usar param centralizado, não hardcodar!
        seed=SA_PARAMS['seed'], 
        verbose=True
    )
    
    total_alocados_otim = sum(1 for e in eventos if solucao_otimizada.alocacao_atual.get(e.id_evento) is not None)
    print(f"[DEBUG] Eventos alocados após SA: {total_alocados_otim} / {len(eventos)}")

    print(f"\n    Fitness inicial     : {fitness_pos_forca:>8,}")
    print(f"    Fitness final       : {custo_otimizado:>8,}")
    melhoria = fitness_pos_forca - custo_otimizado
    perc = 100 * melhoria / fitness_pos_forca if fitness_pos_forca > 0 else 0
    print(f"    Melhoria            : {melhoria:>8,} (Δ {perc:.2f}%)")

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

    # Relatório final
    relatorio_final(
        solucao_otimizada, custo_otimizado, 0, eventos, salas, 
        grades_init['pq'][0], grades_init['talim'][0], grades_init['nao'][0],
        grades_opt['pq'][0], grades_opt['talim'][0], grades_opt['nao'][0],
        conflitos_sala_obr=conflitos_sala_obr,
        temp_inicial=temp_inicial,
        fitness_val=fitness_pos_forca,
        alpha=SA_PARAMS['alpha'],
        max_iter=SA_PARAMS['max_iter'],
        temp_final=SA_PARAMS['temp_final'],
        seed=SA_PARAMS['seed'],
        BASE_DIR=BASE_DIR,
        OUT_DIR_OPT=OUT_DIR_OPT
    )


if __name__ == "__main__":
    menu_principal()
    
    print("\n" + "="*60)
    print("[1] GERANDO SOLUÇÃO INICIAL (Heurística Construtiva)")
    print("="*60)

    relatorio = construir_solucao_inicial(solucao, eventos, salas)
    solucao.nao_alocados_detalhes = relatorio['nao_alocados']
    
    # Guarda conflitos para relatório final
    conflitos_sala_obr = relatorio.get('conflitos_sala_obrigatoria', [])

    print(f"\n    ▶ Eventos alocados   : {relatorio['alocados']} / {len(eventos)}")
    print(f"    ▶ Não alocados       : {len(relatorio['nao_alocados'])}")
    print(f"    ▶ Grupos parciais    : {len(relatorio['grupos_parciais'])}")
    
    if conflitos_sala_obr:
        print(f"\n    ⚠ CONFLITOS DE SALA OBRIGATÓRIA: {len(conflitos_sala_obr)}")
        for i, conflito in enumerate(conflitos_sala_obr, 1):
            ev_novo = conflito['evento_novo']
            ev_desaloc = conflito['evento_desalocado']
            print(f"      [{i}] {ev_novo['disciplina']} ({ev_novo['turma']}) | Prof: {ev_novo['professor']}")
            print(f"          Desalocou: {ev_desaloc['disciplina']} ({ev_desaloc['turma']}) | Prof: {ev_desaloc['professor']}")
            print(f"          Timeslot: {ev_novo['dia']} {ev_novo['horario']} | Sala obrigatória: {ev_novo['sala_obr']}")
    
    input("\nPressione Enter para avaliar a função objetivo da solução inicial...") if silencio != 's' else None
    # ------------------------------------------------------------------
    # [2] AVALIAÇÃO DA SOLUÇÃO INICIAL
    # ------------------------------------------------------------------
    print("\n" + "="*60)
    print("[2] AVALIAÇÃO DA FUNÇÃO OBJETIVO (INICIAL - SOLUÇÃO PURA)")
    print("="*60)
    vh_puro, cs_puro = calcular_custo(solucao, eventos, salas, dist, criterio, slots_por_dia, periodo_por_slot)
    print(f"    Custo inicial puro (HC)   : {vh_puro:>6}")
    print(f"    Custo soft total puro     : {cs_puro:>6}")
    print(f"    Fitness total puro        : {(vh_puro * 10_000 + cs_puro):>6}")

    CABECALHO = ['id_evento', 'id_agrupador', 'disciplina', 'professor', 'turma', 'vagas', 'dia', 'horario', 'periodo', 'nivel_curso', 'id_sala', 'nome_sala', 'tipo_sala', 'tipo_sala_requisitado', 'capacidade_sala', 'andar', 'recurso_exigido', 'folga_cap', 'violacao_hc2', 'violacao_hc3', 'violacao_hc4', 'violacao_hc5', 'violacao_hc6']
    CABECALHO_NAO = ['id_evento', 'id_agrupador', 'disciplina', 'professor', 'turma', 'vagas', 'dia', 'horario', 'codigo_hc', 'motivo']

    print("\n[3] SALVANDO GRADE INICIAL PURA (apenas alocados)...")
    l_pq_init, l_talim_init, l_nao_init = gerar_linhas(solucao, eventos, salas)
    path_pq    = os.path.join(OUT_DIR_INIT, 'solucao_inicial_pq.csv')
    path_talim = os.path.join(OUT_DIR_INIT, 'solucao_inicial_talim.csv')
    salvar(path_pq, l_pq_init, CABECALHO)
    salvar(path_talim, l_talim_init, CABECALHO)
    print(f"\n    ✔ Parque Tecnológico : {len(l_pq_init):>3} eventos  →  {os.path.relpath(path_pq, BASE_DIR)}")
    print(f"    ✔ TALIM              : {len(l_talim_init):>3} eventos  →  {os.path.relpath(path_talim, BASE_DIR)}")
    
    # Salva decoder inicial para visualização
    import pickle
    path_decoder_inicial = os.path.join(OUT_DIR_INIT, 'decoder_inicial.pkl')
    with open(path_decoder_inicial, 'wb') as f:
        pickle.dump(solucao, f)

    # ------------------------------------------------------------------
    # [4] INSERÇÃO FORÇADA DE NÃO ALOCADOS (RELAXANDO CAPACIDADE)
    # ------------------------------------------------------------------
    print("\n[4] INSERÇÃO FORÇADA (ALOCAÇÃO DE TURMAS NÃO INSERIDAS)...")
    
    forcados = []
    nao_alocados_ids = [e.id_evento for e in eventos if solucao.alocacao_atual.get(e.id_evento) is None]

    for ev_id in nao_alocados_ids:
        # Pega o objeto evento
        ev = next(e for e in eventos if e.id_evento == ev_id)
        id_temporal = f"{ev.dia}_{ev.horario}"

        # Se o evento tem sala pinada, só tenta alocar na sala pinada
        if getattr(ev, 'sala_pinada', None) not in (None, '', 'nan', '---'):
            sala_pinada = salas.get(ev.sala_pinada)
            if sala_pinada is None:
                # Sala pinada não existe no inventário
                print(f"    ⚠ Evento {ev.disciplina} tem sala_pinada={ev.sala_pinada}, mas sala não encontrada. Deixando não alocado.")
                continue
            
            # Verifica se a sala pinada está vazia no horário
            if solucao.matriz_alocacao[sala_pinada.id_sala][id_temporal] is None:
                solucao.alocar_evento(ev.id_evento, sala_pinada.id_sala, id_temporal, ev.professor, str(ev.id_agrupador))
            else:
                # Sala pinada está ocupada, deixar não alocado
                print(f"    ⚠ Evento {ev.disciplina} com sala_pinada={ev.sala_pinada} não pode ser alocado (sala ocupada em {id_temporal}). Deixando não alocado.")
            continue

        # Procura TODAS as salas que estão VAZIAS neste exato horário
        salas_vazias = [s for s in salas.values() if solucao.matriz_alocacao[s.id_sala][id_temporal] is None]

        if salas_vazias:
            # FILTRA apenas salas COMPATÍVEIS com o evento (HC0-HC2, HC6 - restrições críticas)
            salas_compatibles = [s for s in salas_vazias if eh_sala_compativel(ev, s)]
            
            if salas_compatibles:
                # Ordena para tentar fazer o menor estrago possível (pega a capacidade mais próxima)
                salas_compatibles.sort(key=lambda s: abs(s.capacidade - ev.vagas))
                sala_escolhida = salas_compatibles[0]

                # Força a alocação DENTRO da matriz, respeitando restrições hard
                solucao.alocar_evento(ev.id_evento, sala_escolhida.id_sala, id_temporal, ev.professor, str(ev.id_agrupador))
                
                forcados.append({
                    'id_evento': ev.id_evento, 'disciplina': ev.disciplina,
                    'professor': ev.professor, 'turma': ev.turma, 'vagas': ev.vagas, 
                    'dia': ev.dia, 'horario': ev.horario, 'id_sala': sala_escolhida.id_sala, 
                    'nome_sala': sala_escolhida.nome, 'tipo_sala': sala_escolhida.tipo, 
                    'capacidade_sala': sala_escolhida.capacidade, 
                    'motivo': f'Forçado em sala compatível'
                })
            else:
                # FALLBACK: Suavizar HC3 (tipo) e HC4 (capacidade), mas respeitar HC0-HC2 e HC6
                salas_com_suavizacao = [
                    s for s in salas_vazias 
                    if s.capacidade > 0 and  # HC4: tem alguma capacidade
                    (s.unidade != 'TALIM' or getattr(ev, 'nivel_curso', '') == 'pos')  # HC6: TALIM pós-only
                ]
                
                if salas_com_suavizacao:
                    # Ordena por capacidade (preferindo mais próxima das vagas)
                    salas_com_suavizacao.sort(key=lambda s: abs(s.capacidade - ev.vagas))
                    sala_escolhida = salas_com_suavizacao[0]
                    
                    solucao.alocar_evento(ev.id_evento, sala_escolhida.id_sala, id_temporal, ev.professor, str(ev.id_agrupador))
                    
                    forcados.append({
                        'id_evento': ev.id_evento, 'disciplina': ev.disciplina,
                        'professor': ev.professor, 'turma': ev.turma, 'vagas': ev.vagas, 
                        'dia': ev.dia, 'horario': ev.horario, 'id_sala': sala_escolhida.id_sala, 
                        'nome_sala': sala_escolhida.nome, 'tipo_sala': sala_escolhida.tipo, 
                        'capacidade_sala': sala_escolhida.capacidade, 
                        'motivo': f'Forçado (suavizadas HC3/HC4) - Vagas:{ev.vagas} > Cap:{sala_escolhida.capacidade}'
                    })
                else:
                    # Nenhuma sala compatível vazia (ex: grad sem sala de PQ, pos sem TALIM)
                    print(f"    ⚠ Nenhuma sala compatível vazia para {ev.disciplina} ({id_temporal}). Deixando não alocado.")
        else:
            # Só cai aqui se o Campus estiver 100% LOTADO naquele horário (Zero salas físicas disponíveis)
            print(f"    ❌ IMPOSSÍVEL FORÇAR: Nenhuma sala fisicamente vazia para {ev.disciplina} ({id_temporal})")
            
    # Salva CSV dos forçados
    if forcados:
        path_forcados = os.path.join(OUT_DIR_INIT, 'solucao_inicial_forcados.csv')
        campos_forcados = ['id_evento', 'disciplina', 'professor', 'turma', 'vagas', 'dia', 'horario', 'id_sala', 'nome_sala', 'tipo_sala', 'capacidade_sala', 'motivo']
        salvar(path_forcados, forcados, campos_forcados)
        print(f"\n    ✔ Disciplinas forçadas salvas em: {os.path.relpath(path_forcados, BASE_DIR)}")
    else:
        print("    Nenhuma disciplina precisou ser forçada.")

    # Salva CSV dos não alocados restantes reais (após a força)
    _, _, l_nao2 = gerar_linhas(solucao, eventos, salas)
    path_nao2 = os.path.join(OUT_DIR_INIT, 'solucao_inicial_nao_alocados_pos_forca.csv')
    salvar(path_nao2, l_nao2, CABECALHO_NAO)
    
    if l_nao2:
        print(f"    ⚠ Não alocados após inserção forçada : {len(l_nao2):>3} eventos  →  {os.path.relpath(path_nao2, BASE_DIR)}")
    else:
        print("    ✔ 100% dos eventos estão alocados após a inserção forçada!")

    # Reavalia a solução após a inserção forçada e atualiza o fitness inicial
    vh, cs = calcular_custo(solucao, eventos, salas, dist, criterio, slots_por_dia, periodo_por_slot)
    fitness_val = vh + cs
    print(f"\n    Custo inicial pós-força (HC)   : {vh:>6}")
    print(f"    Custo soft total pós-força   : {cs:>6}")
    print(f"    Fitness total pós-força      : {fitness_val:>6}")

    # ------------------------------------------------------------------
    # [5] CÁLCULO AUTOMÁTICO DA TEMPERATURA INICIAL (BEN AMEUR)
    # ------------------------------------------------------------------
    print("\n[5] CALCULANDO TEMPERATURA INICIAL (Ben Ameur)...")
    alpha_s = 0.95  # Valor sugerido para o fator de resfriamento
    p0 = 0.85  # Taxa de aceitação desejada para soluções piores no início
    n_perturbacoes = 300  # Número de vizinhos piores a amostrar
    temp_inicial = calcular_temperatura_inicial_ben_ameur(
        solucao, eventos, salas, dist, criterio, slots_por_dia, periodo_por_slot,
        n_perturbacoes=n_perturbacoes, p0=p0, seed=42
    ) 
    print(f"\n    Temperatura inicial sugerida (Ben Ameur): {temp_inicial:.2f}\n")
    if silencio != 's':
        print("Deseja alterar os parametros alpha, p0 ou n_perturbacoes para o SA? (s/N)")
        alterar = input("→ ").strip().lower()
        if alterar == 's' and silencio != 's'  :
            print(f"    α (fator de resfriamento) sugerido: {alpha_s}")
            alpha_s = input("Insira o alpha desejado ou pressione Enter para usar o valor sugerido:")
            if alpha_s:
                alpha_s = float(alpha_s)
            print("-----------------------------------------------------")
            print(f"Taxa de aceitaçao em : {p0}")
            p0 = input("→ Insira outro valor ou pressione Enter para usar o valor sugerido:")
            if p0:
                p0 = float(p0)
            print(f"    número de perturbações para amostragem : {n_perturbacoes}")
            n_perturbacoes = input("→ Digite outro valor ou pressione Enter para usar o valor sugerido:")
            if n_perturbacoes:
                n_perturbacoes = int(n_perturbacoes)
            temp_inicial = calcular_temperatura_inicial_ben_ameur(
                solucao, eventos, salas, dist, criterio, slots_por_dia, periodo_por_slot,
                n_perturbacoes=n_perturbacoes, p0=p0, seed=42
            )
            print(f"\n    Temperatura inicial recalculada (Ben Ameur): {temp_inicial:.2f}\n")
    else:
        print("    Parâmetros do SA mantidos com os valores sugeridos.")

    # PASSO 1: Printar quantos eventos estão alocados em 'solucao' antes do SA
    total_alocados = sum(1 for e in eventos if solucao.alocacao_atual.get(e.id_evento) is not None)
    print(f"[DEBUG] Eventos alocados em 'solucao' antes do SA: {total_alocados} / {len(eventos)}")

    input("\nPressione Enter para iniciar o processo de otimização (SA)...") if silencio != 's' else None
    # ------------------------------------------------------------------
    # [6] OTIMIZAÇÃO COM SIMULATED ANNEALING
    # ------------------------------------------------------------------
    print("\n" + "="*60)
    print("[6] OTIMIZANDO COM SIMULATED ANNEALING")
    print("="*60)

    solucao_otimizada, custo_otimizado = simulated_annealing(
        decoder=solucao, eventos=eventos, salas=salas, dist=dist, criterio=criterio,
        slots_por_dia=slots_por_dia, periodo_por_slot=periodo_por_slot,
        max_iter=1_000_000, temp_inicial=temp_inicial, temp_final=0.005, alpha=0.995, seed=None, verbose=True
    )
    # PASSO 3: Printar quantos eventos estão alocados em 'solucao_otimizada' após o SA
    total_alocados_otimizada = sum(1 for e in eventos if solucao_otimizada.alocacao_atual.get(e.id_evento) is not None)
    print(f"[DEBUG] Eventos alocados em 'solucao_otimizada' após SA: {total_alocados_otimizada} / {len(eventos)}")

    print(f"\n    Custo inicial (Fitness) : {fitness_val:>6}")
    print(f"    Custo final (Fitness)   : {custo_otimizado:>6}")
    melhoria = fitness_val - custo_otimizado
    perc = 100 * melhoria / fitness_val if fitness_val > 0 else 0
    print(f"    Melhoria                : {melhoria:>6} (Δ {perc:.1f}%)")

    # ------------------------------------------------------------------
    # [7] SALVAR GRADE OTIMIZADA
    # ------------------------------------------------------------------
    print("\n[7] SALVANDO GRADE OTIMIZADA (SA)...")

    # Gerar linhas da solução otimizada
    l_pq_opt, l_talim_opt, l_nao_opt = gerar_linhas(solucao_otimizada, eventos, salas)
    path_pq_opt    = os.path.join(OUT_DIR_OPT, 'solucao_SA_pq.csv')
    path_talim_opt = os.path.join(OUT_DIR_OPT, 'solucao_SA_talim.csv')
    path_nao_opt   = os.path.join(OUT_DIR_OPT, 'solucao_SA_nao_alocados.csv')
    salvar(path_pq_opt, l_pq_opt, CABECALHO)
    salvar(path_talim_opt, l_talim_opt, CABECALHO)
    salvar(path_nao_opt, l_nao_opt, CABECALHO_NAO)
    print(f"\n    ✔ Parque Tecnológico : {len(l_pq_opt):>3} eventos  →  {os.path.relpath(path_pq_opt, BASE_DIR)}")
    print(f"    ✔ TALIM              : {len(l_talim_opt):>3} eventos  →  {os.path.relpath(path_talim_opt, BASE_DIR)}")
    if l_nao_opt:
        print(f"    ⚠ Não alocados       : {len(l_nao_opt):>3} eventos  →  {os.path.relpath(path_nao_opt, BASE_DIR)}")
    
    # Salva decoder otimizado para visualização
    path_decoder_otimizado = os.path.join(OUT_DIR_OPT, 'decoder_otimizado.pkl')
    with open(path_decoder_otimizado, 'wb') as f:
        pickle.dump(solucao_otimizada, f)

    print("\n" + "="*60)
    print("MOTOR CONCLUÍDO — Soluções inicial e otimizada guardadas com sucesso.")
    print("="*60)

    print("\nExecução finalizada. Saindo do programa...\n")

    # Calcule o tempo_total real se aplicável (exemplo: usando time.time() no início/fim)
    tempo_total = 0  # Substitua pelo tempo real se disponível
    relatorio_final(
        solucao_otimizada, custo_otimizado, tempo_total, eventos, salas, 
        l_pq_init, l_talim_init, l_nao_init,
        l_pq_opt, l_talim_opt, l_nao_opt,
        conflitos_sala_obr=conflitos_sala_obr,
        temp_inicial=temp_inicial,
        fitness_val=fitness_val,
        alpha=0.95,  # ou alpha_s se variável
        max_iter=1_000_000,
        temp_final=0.001,
        seed=42,
        BASE_DIR=BASE_DIR,
        OUT_DIR_OPT=OUT_DIR_OPT
    )


if __name__ == "__main__":
    menu_principal()