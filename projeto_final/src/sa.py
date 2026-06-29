def calcular_temperatura_inicial_ben_ameur(
    decoder,
    eventos,
    salas,
    dist,
    criterio,
    slots_por_dia,
    periodo_por_slot,
    n_perturbacoes=100,
    p0=0.8,
    seed=None
):
    """
    Calcula a temperatura inicial para o SA pelo método de Ben Ameur (2004).
    Gera n_perturbacoes vizinhos piores e calcula a média dos deltas positivos.
    """
    import random
    import math
    rng = random.Random(seed)

    # Estado inicial
    base_decoder = copy.deepcopy(decoder)
    vh, cs = calcular_custo(
        base_decoder, eventos, salas, dist, criterio, slots_por_dia, periodo_por_slot
    )
    # vh já é ponderado com pesos individuais (HC0=100K, HC1=50K, etc)
    custo_inicial = vh + cs

    deltas = []
    ev_ids = [e.id_evento for e in eventos]

    for _ in range(n_perturbacoes):
        vizinho = copy.deepcopy(base_decoder)
        op = rng.choices(['shift', 'swap', 'insert'], weights=[0.50, 0.25, 0.25])[0]
        movimento_realizado = False

        if op == 'shift':
            evento_id = rng.choice(ev_ids)
            movimento_realizado = room_shift(vizinho, eventos, salas, evento_id, rng)
        elif op == 'swap' and len(ev_ids) >= 2:
            evento_id1, evento_id2 = rng.sample(ev_ids, 2)
            movimento_realizado = room_swap(vizinho, eventos, salas, evento_id1, evento_id2)
        elif op == 'insert':
            nao_alocados = [e.id_evento for e in eventos if base_decoder.alocacao_atual.get(e.id_evento) is None]
            if nao_alocados:
                evento_id = rng.choice(nao_alocados)
                movimento_realizado = force_insert(vizinho, eventos, salas, evento_id, rng)

        if movimento_realizado:
            vh_novo, cs_novo = calcular_custo(
                vizinho, eventos, salas, dist, criterio, slots_por_dia, periodo_por_slot
            )
            novo_custo = vh_novo + cs_novo
            delta = novo_custo - custo_inicial
            if delta > 0:
                deltas.append(delta)

    if not deltas:
        # Não encontrou vizinhos piores, retorna fallback
        return 1.0

    media_delta = sum(deltas) / len(deltas)
    T0 = -media_delta / math.log(p0)
    return min(T0, 10_000)
"""
Movimentos de vizinhança para Simulated Annealing no UCTP (alocação de salas).

Inclui:
- Room Shift: move um evento para outra sala no mesmo timeslot.
- Room Swap: troca as salas de dois eventos no mesmo timeslot.
- Suporte a eventos experimentais/laboratoriais que exigem dupla alocação (lab fixo + sala teórica).
"""

import random
import copy
from objective import calcular_custo
from moves import room_shift, room_swap, force_insert, mixed_group_swap, alns_repair_hc, resource_swap, intra_group_swap

def simulated_annealing(
    decoder,
    eventos,
    salas,
    dist,
    criterio,
    slots_por_dia,
    periodo_por_slot,
    max_iter=1000000,
    temp_inicial=1000.0,
    temp_final=0.1,
    alpha=0.99995,
    seed=None,
    verbose=False
):
    """
    Loop principal do Simulated Annealing para CAP (Cassroom Assignment Problem).
    Aplica movimentos Room Shift e Room Swap, respeitando dupla alocação para laboratórios.
    """
    rng = random.Random(seed)
    # Estado inicial
    melhor_decoder = copy.deepcopy(decoder)
    # PASSO 2: Printar quantos eventos estão alocados em melhor_decoder após deepcopy
    total_alocados_deepcopy = sum(1 for e in eventos if melhor_decoder.alocacao_atual.get(e.id_evento) is not None)
    print(f"[DEBUG] Eventos alocados em 'melhor_decoder' após deepcopy: {total_alocados_deepcopy} / {len(eventos)}")
    vh, cs = calcular_custo(
        melhor_decoder, eventos, salas, dist, criterio, slots_por_dia, periodo_por_slot
    )
    melhor_custo = vh + cs
    atual_decoder = copy.deepcopy(decoder)
    atual_custo = melhor_custo
    temp = temp_inicial
    iteracao = 0
    
    # Filtro: não permitir mover eventos pinados
    # Pinados são eventos com sala_pinada não-vazia/não-None
    pinados = set(
        e.id_evento for e in eventos 
        if getattr(e, 'sala_pinada', None) not in (None, '', 'nan', '---')
    )
    ev_ids = [e.id_evento for e in eventos if e.id_evento not in pinados]
    
    
    # Counters para debug
    movimentos_realizados = 0
    movimentos_aceitos = 0
    tentativas_movimento = 0
    
    # Contadores por tipo de movimento (tentativas, sucessos, falhas)
    stats_movimento = {
        'shift': {'tentativas': 0, 'sucesso': 0, 'falha': 0},
        'insert': {'tentativas': 0, 'sucesso': 0, 'falha': 0},
        'swap': {'tentativas': 0, 'sucesso': 0, 'falha': 0},
        'mixed_group_swap': {'tentativas': 0, 'sucesso': 0, 'falha': 0},
        'alns_repair': {'tentativas': 0, 'sucesso': 0, 'falha': 0},
        'resource_swap': {'tentativas': 0, 'sucesso': 0, 'falha': 0},
        'intra_group_swap': {'tentativas': 0, 'sucesso': 0, 'falha': 0},
    }
    
    # Histórico de convergência (para análise posterior)
    historico_convergencia = {
        'iteracoes': [0],  # Adicionar iteração 0 (início)
        'temperaturas': [temp_inicial],
        'custos': [atual_custo],  # IMPORTANTE: Custo inicial!
        'melhor_custo': [melhor_custo],  # Melhor inicial
        'aceitacoes': [0],
    }
    
    # Histórico de movimentos por período
    historico_movimentos_periodo = {
        'inicio': {k: {'tentativas': 0, 'sucesso': 0, 'aceitacoes': 0} for k in stats_movimento.keys()},
        'meio': {k: {'tentativas': 0, 'sucesso': 0, 'aceitacoes': 0} for k in stats_movimento.keys()},
        'fim': {k: {'tentativas': 0, 'sucesso': 0, 'aceitacoes': 0} for k in stats_movimento.keys()},
    }
    
    if verbose:
        print(f"[SA] Total eventos: {len(eventos)}, Salas Fixas: {len(pinados)}, Movíveis: {len(ev_ids)}")
        if len(ev_ids) == 0:
            print("⚠️ AVISO: NENHUM EVENTO MOVÍVEL ENCONTRADO!")
            print(f"  → Todos os {len(eventos)} eventos estão com sala_pinada definida")
            print(f"  → O SA não conseguirá fazer nenhum movimento!")
    
    if verbose:
        print("\n" + "="*60)
        print("[SA] SIMULATED ANNEALING")
        print("="*60)
        print(f"  T inicial : {temp_inicial:,.2f}")
        print(f"  T final   : {temp_final}")
        print(f"  alpha     : {alpha}")
        print(f"  iterações : {max_iter:,}")
        print(f"  custo inicial: {atual_custo:,}")  # IMPORTANTE: Mostrar custo inicial explícito
        print(f"  melhor inicial: {melhor_custo:,}")  # NOVO: Mostrar melhor inicial
        print(f"  seed      : {seed}")
        print("="*60)
    
    
    # Debug: contar melhorias potenciais
    melhorias_encontradas = 0
    iteracoes_com_melhoria = 0
    custo_minimo_visitado = float('inf')  # Track minimum cost encountered
    
    # Calcular quantas iterações o SA realmente vai rodar
    import math
    try:
        total_iters_reais = math.log(temp_final / temp_inicial) / math.log(alpha)
    except:
        total_iters_reais = max_iter
    
    while temp > temp_final and iteracao < max_iter:
        # 1. Copia o estado atual UMA ÚNICA VEZ por iteração
        vizinho = copy.deepcopy(atual_decoder)
        movimento_realizado = False
        
        # Determinar período (início, meio, fim) com base em QUANTAS ITERAÇÕES REAIS vão rodar
        progresso = min(iteracao / total_iters_reais, 1.0)
        
        if progresso < 0.33:
            periodo = 'inicio'
        elif progresso < 0.67:
            periodo = 'meio'
        else:
            periodo = 'fim'
        
        # 2. Sorteia a operação (30% Shift, 20% Insert, 15% Swap, 15% Mixed, 20% ALNS)
        op = rng.choices(
            ['shift', 'insert', 'swap', 'mixed_group_swap', 'intra_group_swap', 'alns_repair', 'resource_swap'], 
            weights=[0.20, 0.05, 0.10, 0.10, 0.15, 0.15, 0.25]
        )[0]
        
        stats_movimento[op]['tentativas'] += 1
        historico_movimentos_periodo[periodo][op]['tentativas'] += 1
        
        # 3. Tenta aplicar o movimento escolhido
        if op == 'shift':
            evento_id = rng.choice(ev_ids)
            movimento_realizado = room_shift(vizinho, eventos, salas, evento_id, rng)
            
        elif op == 'insert':
            nao_alocados = [e.id_evento for e in eventos if atual_decoder.alocacao_atual.get(e.id_evento) is None]
            if nao_alocados:
                evento_id = rng.choice(nao_alocados)
                movimento_realizado = force_insert(vizinho, eventos, salas, evento_id, rng)
        
        elif op == 'swap':
            evento_id1 = rng.choice(ev_ids)
            evento_id2 = rng.choice(ev_ids)
            movimento_realizado = room_swap(vizinho, eventos, salas, evento_id1, evento_id2)
        
        elif op == 'mixed_group_swap':
            movimento_realizado = mixed_group_swap(vizinho, eventos, salas, rng)
        
        elif op == 'alns_repair':
            # ALNS: detecta violações de HC e tenta resolvê-las
            movimento_realizado = alns_repair_hc(vizinho, eventos, salas, rng)
        
        elif op == 'resource_swap':
            movimento_realizado = resource_swap(vizinho, eventos, salas, rng)
        
        elif op == 'intra_group_swap':
            movimento_realizado = intra_group_swap(vizinho, eventos, salas, rng)
        
        if movimento_realizado:
            stats_movimento[op]['sucesso'] += 1
            historico_movimentos_periodo[periodo][op]['sucesso'] += 1
        else:
            stats_movimento[op]['falha'] += 1
        
        tentativas_movimento += 1

        # 4. Avalia e aplica o Critério de Metropolis APENAS SE o movimento foi válido
        if movimento_realizado:
            movimentos_realizados += 1
            vh_novo, cs_novo = calcular_custo(
                vizinho, eventos, salas, dist, criterio, slots_por_dia, periodo_por_slot
            )
            novo_custo = vh_novo + cs_novo
            custo_minimo_visitado = min(custo_minimo_visitado, novo_custo)  # Track minimum
            delta = novo_custo - atual_custo
            
            # Aceitação: Melhorou (delta < 0) OU Probabilidade Térmica
            aceito = False
            if delta < 0 or rng.random() < math.exp(-delta / temp):
                movimentos_aceitos += 1
                aceito = True
                historico_movimentos_periodo[periodo][op]['aceitacoes'] += 1
                atual_decoder = vizinho
                atual_custo = novo_custo
                
                # Salva o ótimo global
                if novo_custo < melhor_custo:
                    melhorias_encontradas += 1
                    iteracoes_com_melhoria = iteracao
                    # if verbose and iteracao < 1000:
                    #     print(f"    ✓ MELHORIA ENCONTRADA em it {iteracao}: {melhor_custo:,} → {novo_custo:,}")
                    melhor_decoder = copy.deepcopy(vizinho)
                    melhor_custo = novo_custo
        
        # 5. Resfriamento e avanço
        temp *= alpha
        iteracao += 1
        
        # Gravar histórico de convergência (a cada 100 iterações)
        if iteracao % 100 == 0:
            historico_convergencia['iteracoes'].append(iteracao)
            historico_convergencia['temperaturas'].append(temp)
            historico_convergencia['custos'].append(atual_custo)
            historico_convergencia['melhor_custo'].append(melhor_custo)
            historico_convergencia['aceitacoes'].append(movimentos_aceitos)
        
        if verbose and iteracao % 100 == 0:
            taxa_aceitacao = (movimentos_aceitos / movimentos_realizados * 100) if movimentos_realizados > 0 else 0
            print(f"[SA] it={iteracao:,} temp={temp:.5f} custo={atual_custo:,} melhor={melhor_custo:,} movs={movimentos_realizados:,} aceit={taxa_aceitacao:.2f}%")
    
    if verbose:
        print(f"\n[SA] Finalizado após {iteracao:,} iterações")
        print(f"\n[SA] RESUMO DE MOVIMENTOS")
        print(f"  Tentativas totais     : {tentativas_movimento:,}")
        print(f"  Movimentos realizados : {movimentos_realizados:,} ({movimentos_realizados/tentativas_movimento*100:.1f}% sucesso)")
        print(f"  Movimentos aceitos    : {movimentos_aceitos:,} ({movimentos_aceitos/movimentos_realizados*100 if movimentos_realizados > 0 else 0:.1f}% de aceitação)")
        
        print(f"\n[SA] DETALHES POR TIPO DE MOVIMENTO")
        print(f"  {'Movimento':<20} {'Tentativas':>12} {'Sucesso':>12} {'Taxa Sucesso':>15} {'Falhas':>10}")
        print(f"  {'-'*70}")
        for op, stats in stats_movimento.items():
            taxa = stats['sucesso'] / stats['tentativas'] * 100 if stats['tentativas'] > 0 else 0
            print(f"  {op:<20} {stats['tentativas']:>12,} {stats['sucesso']:>12,} {taxa:>14.1f}% {stats['falha']:>10,}")
        
        print(f"\n[SA] VIZINHANÇAS POR PERÍODO (Início/Meio/Fim)")
        for periodo in ['inicio', 'meio', 'fim']:
            print(f"\n  {periodo.upper()}:")
            for op, dados in historico_movimentos_periodo[periodo].items():
                taxa = dados['sucesso'] / dados['tentativas'] * 100 if dados['tentativas'] > 0 else 0
                taxa_aceit = dados['aceitacoes'] / dados['sucesso'] * 100 if dados['sucesso'] > 0 else 0
                print(f"    {op:<18} Tent:{dados['tentativas']:>4} Suc:{dados['sucesso']:>4} ({taxa:>5.1f}%) Aceit:{taxa_aceit:>5.1f}%")
        
        print(f"\n[SA] RESUMO DE MELHORIAS")
        print(f"  Melhorias encontradas: {melhorias_encontradas}")
        if melhorias_encontradas > 0:
            print(f"  Última melhoria em iteração: {iteracoes_com_melhoria}")
        print(f"  Custo mínimo VISITADO em qualquer movimento: {custo_minimo_visitado:,}")
        print(f"  Custo melhor_custo (global best): {melhor_custo:,}")
        
        print(f"\n[SA] SOLUÇÃO FINAL")
        print(f"  Custo inicial : {historico_convergencia['custos'][0] if historico_convergencia['custos'] else melhor_custo:,}")
        print(f"  Custo final   : {melhor_custo:,}")
        print(f"  Temperatura   : {temp:.6f}")
    
    # Retornar decoder, custo, histórico de convergência e histórico de movimentos por período
    return melhor_decoder, melhor_custo, historico_convergencia, historico_movimentos_periodo
