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
import csv

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from loader import DataLoader
from decoder import TimetableDecoder
from construction import construir_solucao_inicial
from objective import (preparar_slots, calcular_custo,
                       PESO_SC1, PESO_SC2, PESO_SC3, PESO_SC4, PESO_SC5)
from sa import simulated_annealing, calcular_temperatura_inicial_ben_ameur

def main():
    BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    OUT_DIR_INIT = os.path.join(BASE_DIR, 'reports', 'schedules', 'init')
    OUT_DIR_OPT = os.path.join(BASE_DIR, 'reports', 'schedules', 'optimized')
    os.makedirs(OUT_DIR_INIT, exist_ok=True)
    os.makedirs(OUT_DIR_OPT, exist_ok=True)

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
    
    # ==================================================================
    # FUNÇÕES AUXILIARES DE ESCRITA DE CSV (Definidas antes de salvar)
    # ==================================================================
    
    def _gerar_linhas(decoder, evs, sls):
        l_pq, l_talim, l_nao = [], [], []
        mapa_nao = {item['id_evento']: item for item in getattr(decoder, 'nao_alocados_detalhes', [])}
        for e in evs:
            aloc = decoder.alocacao_atual.get(e.id_evento)
            if aloc is None:
                info = mapa_nao.get(e.id_evento, {})
                l_nao.append({
                    'id_evento': e.id_evento, 'id_agrupador': e.id_agrupador, 'disciplina': e.disciplina,
                    'professor': e.professor, 'turma': e.turma, 'vagas': e.vagas, 'dia': e.dia, 'horario': e.horario,
                    'codigo_hc': info.get('codigo_hc', '?'), 'motivo': info.get('motivo', 'desconhecido'),
                })
                continue
            id_sala, _ = aloc
            s = sls[id_sala]
            linha = {
                'id_evento': e.id_evento, 'id_agrupador': e.id_agrupador, 'disciplina': e.disciplina,
                'professor': e.professor, 'turma': e.turma, 'vagas': e.vagas, 'dia': e.dia, 'horario': e.horario, 'periodo': e.periodo,
                'id_sala': id_sala, 'nome_sala': s.nome, 'tipo_sala': s.tipo, 'capacidade_sala': s.capacidade, 'andar': s.andar,
                'recurso_exigido': e.recurso_exigido, 'folga_cap': s.capacidade - e.vagas if s.capacidade > 0 else '',
                'violacao_hc3': 1 if (s.capacidade == 0 or s.capacidade < e.vagas) else 0,
                'violacao_hc5': 1 if (e.recurso_exigido == 'computadores' and s.tipo != 'Laboratorio de Informatica') or (e.recurso_exigido == 'bancada' and s.tipo != 'Laboratorio') else 0,
            }
            if getattr(s, 'unidade', '') == 'TALIM': l_talim.append(linha)
            else: l_pq.append(linha)
        
        ordem_dia = {'seg': 0, 'ter': 1, 'qua': 2, 'qui': 3, 'sex': 4, 'sab': 5}
        l_pq.sort(key=lambda l: (ordem_dia.get(l['dia'], 9), l['horario'], str(l['id_sala'])))
        l_talim.sort(key=lambda l: (ordem_dia.get(l['dia'], 9), l['horario'], str(l['id_sala'])))
        return l_pq, l_talim, l_nao

    def _salvar(path, linhas, cabecalho):
        with open(path, 'w', newline='', encoding='utf-8-sig') as f:
            writer = csv.DictWriter(f, fieldnames=cabecalho, delimiter=';', lineterminator='\n')
            writer.writeheader()
            writer.writerows(linhas)

    CABECALHO = ['id_evento', 'id_agrupador', 'disciplina', 'professor', 'turma', 'vagas', 'dia', 'horario', 'periodo', 'id_sala', 'nome_sala', 'tipo_sala', 'capacidade_sala', 'andar', 'recurso_exigido', 'folga_cap', 'violacao_hc3', 'violacao_hc5']
    CABECALHO_NAO = ['id_evento', 'id_agrupador', 'disciplina', 'professor', 'turma', 'vagas', 'dia', 'horario', 'codigo_hc', 'motivo']

    # ------------------------------------------------------------------
    # [1] SOLUÇÃO INICIAL
    # ------------------------------------------------------------------
    
    solucao = TimetableDecoder(salas, horarios, eventos)
    
    print("\n" + "="*60)
    print("[1] GERANDO SOLUÇÃO INICIAL (Heurística Construtiva)")
    print("="*60)

    relatorio = construir_solucao_inicial(solucao, eventos, salas)
    solucao.nao_alocados_detalhes = relatorio['nao_alocados']

    print(f"\n    ▶ Eventos alocados   : {relatorio['alocados']} / {len(eventos)}")
    print(f"    ▶ Não alocados       : {len(relatorio['nao_alocados'])}")
    print(f"    ▶ Grupos parciais    : {len(relatorio['grupos_parciais'])}")
    
    input("\nPressione Enter para avaliar a função objetivo da solução inicial...")
    # ------------------------------------------------------------------
    # [2] AVALIAÇÃO DA SOLUÇÃO INICIAL
    # ------------------------------------------------------------------
    print("\n" + "="*60)
    print("[2] AVALIAÇÃO DA FUNÇÃO OBJETIVO (INICIAL)")
    print("="*60)
    vh, cs = calcular_custo(solucao, eventos, salas, dist, criterio, slots_por_dia, periodo_por_slot)
    fitness_val = vh * 10_000 + cs
    print(f"    Custo inicial (HC)   : {vh:>6} (penalidade = {vh*10_000})")
    print(f"    Custo soft total     : {cs:>6}")
    print(f"    Fitness Total        : {fitness_val:>6}")

    CABECALHO = ['id_evento', 'id_agrupador', 'disciplina', 'professor', 'turma', 'vagas', 'dia', 'horario', 'periodo', 'id_sala', 'nome_sala', 'tipo_sala', 'capacidade_sala', 'andar', 'recurso_exigido', 'folga_cap', 'violacao_hc3', 'violacao_hc5']
    CABECALHO_NAO = ['id_evento', 'id_agrupador', 'disciplina', 'professor', 'turma', 'vagas', 'dia', 'horario', 'codigo_hc', 'motivo']

    print("\n[3] SALVANDO GRADE INICIAL PURA (apenas alocados)...")
    l_pq, l_talim, l_nao = _gerar_linhas(solucao, eventos, salas)
    path_pq    = os.path.join(OUT_DIR_INIT, 'solucao_inicial_pq.csv')
    path_talim = os.path.join(OUT_DIR_INIT, 'solucao_inicial_talim.csv')
    _salvar(path_pq, l_pq, CABECALHO)
    _salvar(path_talim, l_talim, CABECALHO)
    print(f"\n    ✔ Parque Tecnológico : {len(l_pq):>3} eventos  →  {os.path.relpath(path_pq, BASE_DIR)}")
    print(f"    ✔ TALIM              : {len(l_talim):>3} eventos  →  {os.path.relpath(path_talim, BASE_DIR)}")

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

        # Procura TODAS as salas que estão VAZIAS neste exato horário
        salas_vazias = [s for s in salas.values() if solucao.matriz_alocacao[s.id_sala][id_temporal] is None]

        if salas_vazias:
            # Ordena para tentar fazer o menor estrago possível (pega a capacidade mais próxima)
            salas_vazias.sort(key=lambda s: abs(s.capacidade - ev.vagas))
            sala_escolhida = salas_vazias[0]

            # Força a alocação DENTRO da matriz, ignorando as restrições da sala
            solucao.alocar_evento(ev.id_evento, sala_escolhida.id_sala, id_temporal, ev.professor, str(ev.id_agrupador))
            
            forcados.append({
                'id_evento': ev.id_evento, 'disciplina': ev.disciplina,
                'professor': ev.professor, 'turma': ev.turma, 'vagas': ev.vagas, 
                'dia': ev.dia, 'horario': ev.horario, 'id_sala': sala_escolhida.id_sala, 
                'nome_sala': sala_escolhida.nome, 'tipo_sala': sala_escolhida.tipo, 
                'capacidade_sala': sala_escolhida.capacidade, 
                'motivo': f'Forçado em sala menor/diferente (Vagas: {ev.vagas} > Cap: {sala_escolhida.capacidade})'
            })
        else:
            # Só cai aqui se o Campus estiver 100% LOTADO naquele horário (Zero salas físicas disponíveis)
            print(f"    ❌ IMPOSSÍVEL FORÇAR: Nenhuma sala fisicamente vazia para {ev.disciplina} ({id_temporal})")
            
    # Salva CSV dos forçados
    if forcados:
        path_forcados = os.path.join(OUT_DIR_INIT, 'solucao_inicial_forcados.csv')
        campos_forcados = ['id_evento', 'disciplina', 'professor', 'turma', 'vagas', 'dia', 'horario', 'id_sala', 'nome_sala', 'tipo_sala', 'capacidade_sala', 'motivo']
        _salvar(path_forcados, forcados, campos_forcados)
        print(f"\n    ✔ Disciplinas forçadas salvas em: {os.path.relpath(path_forcados, BASE_DIR)}")
    else:
        print("    Nenhuma disciplina precisou ser forçada.")

    # Salva CSV dos não alocados restantes reais (após a força)
    _, _, l_nao2 = _gerar_linhas(solucao, eventos, salas)
    path_nao2 = os.path.join(OUT_DIR_INIT, 'solucao_inicial_nao_alocados_pos_forca.csv')
    _salvar(path_nao2, l_nao2, CABECALHO_NAO)
    
    if l_nao2:
        print(f"    ⚠ Não alocados após inserção forçada : {len(l_nao2):>3} eventos  →  {os.path.relpath(path_nao2, BASE_DIR)}")
    else:
        print("    ✔ 100% dos eventos estão alocados após a inserção forçada!")
        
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
    
    silencio = "s" # Para pular mensagens de parâmetros sugeridos
    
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
    
    
    input("\nPressione Enter para iniciar o processo de otimização (SA)...")
    # ------------------------------------------------------------------
    # [6] OTIMIZAÇÃO COM SIMULATED ANNEALING
    # ------------------------------------------------------------------
    print("\n" + "="*60)
    print("[6] OTIMIZANDO COM SIMULATED ANNEALING")
    print("="*60)

    solucao_otimizada, custo_otimizado = simulated_annealing(
        decoder=solucao, eventos=eventos, salas=salas, dist=dist, criterio=criterio,
        slots_por_dia=slots_por_dia, periodo_por_slot=periodo_por_slot,
        max_iter=1_000_000, temp_inicial=temp_inicial, temp_final=0.0001, alpha=0.9995, seed=42, verbose=True
    )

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
    l_pq_opt, l_talim_opt, l_nao_opt = _gerar_linhas(solucao_otimizada, eventos, salas)
    path_pq_opt    = os.path.join(OUT_DIR_OPT, 'solucao_SA_pq.csv')
    path_talim_opt = os.path.join(OUT_DIR_OPT, 'solucao_SA_talim.csv')
    path_nao_opt   = os.path.join(OUT_DIR_OPT, 'solucao_SA_nao_alocados.csv')
    _salvar(path_pq_opt, l_pq_opt, CABECALHO)
    _salvar(path_talim_opt, l_talim_opt, CABECALHO)
    _salvar(path_nao_opt, l_nao_opt, CABECALHO_NAO)
    print(f"\n    ✔ Parque Tecnológico : {len(l_pq_opt):>3} eventos  →  {os.path.relpath(path_pq_opt, BASE_DIR)}")
    print(f"    ✔ TALIM              : {len(l_talim_opt):>3} eventos  →  {os.path.relpath(path_talim_opt, BASE_DIR)}")
    if l_nao_opt:
        print(f"    ⚠ Não alocados       : {len(l_nao_opt):>3} eventos  →  {os.path.relpath(path_nao_opt, BASE_DIR)}")

    print("\n" + "="*60)
    print("MOTOR CONCLUÍDO — Soluções inicial e otimizada guardadas com sucesso.")
    print("="*60)

    print("\nExecução finalizada. Saindo do programa...\n")
    try:    
        pass
    except Exception as e:
        print(f"Erro inesperado durante a execução: {e}")
        sys.exit(0)
        
    sys.exit(0)

if __name__ == "__main__":
    main()