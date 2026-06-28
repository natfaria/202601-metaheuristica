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
    peso_hard = 10  # Para dar peso maior a violacoes hard
    custo_inicial = vh * peso_hard + cs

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
            novo_custo = vh_novo * peso_hard + cs_novo
            delta = novo_custo - custo_inicial
            if delta > 0:
                deltas.append(delta)

    if not deltas:
        # Não encontrou vizinhos piores, retorna fallback
        return 1.0

    media_delta = sum(deltas) / len(deltas)
    T0 = -media_delta / math.log(p0)
    return T0
"""
Movimentos de vizinhança para Simulated Annealing no UCTP (alocação de salas).

Inclui:
- Room Shift: move um evento para outra sala no mesmo timeslot.
- Room Swap: troca as salas de dois eventos no mesmo timeslot.
- Suporte a eventos experimentais/laboratoriais que exigem dupla alocação (lab fixo + sala teórica).
"""

import random
import copy
import math
from objective import calcular_custo
from moves import room_shift, room_swap, force_insert, desalocar_grad_from_talim, mixed_group_swap

def simulated_annealing(
    decoder,
    eventos,
    salas,
    dist,
    criterio,
    slots_por_dia,
    periodo_por_slot,
    max_iter=1000,
    temp_inicial=1000.0,
    temp_final=0.1,
    alpha=0.99995,
    seed=None,
    verbose=True
):
    """
    Loop principal do Simulated Annealing para UCTP.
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
    movimentos_falhados_shift = 0
    movimentos_falhados_swap = 0
    movimentos_falhados_insert = 0
    movimentos_falhados_desaloc = 0
    movimentos_falhados_mixed_group_swap = 0
    
    if verbose:
        print(f"[SA] Total eventos: {len(eventos)}, Pinados: {len(pinados)}, Movíveis: {len(ev_ids)}")
        if len(ev_ids) == 0:
            print("⚠️ AVISO: NENHUM EVENTO MOVÍVEL ENCONTRADO!")
            print(f"  → Todos os {len(eventos)} eventos estão com sala_pinada definida")
            print(f"  → O SA não conseguirá fazer nenhum movimento!")
    
    if verbose:
        print("\n" + "="*60)
        print("[SA] SIMULATED ANNEALING")
        print("="*60)
        print(f"  T inicial : {temp_inicial}")
        print(f"  T final   : {temp_final}")
        print(f"  alpha     : {alpha}")
        print(f"  iterações : {max_iter:,}")
        print(f"  custo inicial: {atual_custo:,}")
        print(f"  seed      : {seed}")
        print("="*60)
    
    
    while temp > temp_final and iteracao < max_iter:
        # 1. Copia o estado atual UMA ÚNICA VEZ por iteração
        vizinho = copy.deepcopy(atual_decoder)
        movimento_realizado = False
        
        # 2. Sorteia a operação (43% Shift, 22% Swap, 22% Insert, 3% Desaloc Grad-TALIM, 10% Mixed Group Swap)
        op = rng.choices(['shift', 'swap', 'insert', 'desaloc_grad', 'mixed_group_swap'], 
                         weights=[0.43, 0.22, 0.22, 0.03, 0.10])[0]
        
        # 3. Tenta aplicar o movimento escolhido
        if op == 'shift':
            evento_id = rng.choice(ev_ids)
            movimento_realizado = room_shift(vizinho, eventos, salas, evento_id, rng)
            if not movimento_realizado:
                movimentos_falhados_shift += 1
            
        elif op == 'swap':
            if len(ev_ids) >= 2:
                evento_id1, evento_id2 = rng.sample(ev_ids, 2)
                movimento_realizado = room_swap(vizinho, eventos, salas, evento_id1, evento_id2)
                if not movimento_realizado:
                    movimentos_falhados_swap += 1
            else:
                movimentos_falhados_swap += 1
            
        elif op == 'insert':
            # Identifica quem está de fora na grade atual
            nao_alocados = [e.id_evento for e in eventos if atual_decoder.alocacao_atual.get(e.id_evento) is None]
            if nao_alocados:
                evento_id = rng.choice(nao_alocados)
                movimento_realizado = force_insert(vizinho, eventos, salas, evento_id, rng)
                if not movimento_realizado:
                    movimentos_falhados_insert += 1
            else:
                movimentos_falhados_insert += 1
        
        elif op == 'desaloc_grad':
            # Desaloca eventos de graduação do TALIM (HC6 enforcement)
            movimento_realizado = desalocar_grad_from_talim(vizinho, eventos, salas, rng)
            if not movimento_realizado:
                movimentos_falhados_desaloc += 1
        
        elif op == 'mixed_group_swap':
            # Swap entre grupos especializados diferentes (causa perturbações maiores)
            movimento_realizado = mixed_group_swap(vizinho, eventos, salas, rng)
            if not movimento_realizado:
                movimentos_falhados_mixed_group_swap += 1
        
        tentativas_movimento += 1

        # 4. Avalia e aplica o Critério de Metropolis APENAS SE o movimento foi válido
        if movimento_realizado:
            movimentos_realizados += 1
            vh_novo, cs_novo = calcular_custo(
                vizinho, eventos, salas, dist, criterio, slots_por_dia, periodo_por_slot
            )
            novo_custo = vh_novo + cs_novo
            delta = novo_custo - atual_custo
            
            # Aceitação: Melhorou (delta < 0) OU Probabilidade Térmica
            if delta < 0 or rng.random() < math.exp(-delta / temp):
                movimentos_aceitos += 1
                atual_decoder = vizinho
                atual_custo = novo_custo
                
                # Salva o ótimo global
                if novo_custo < melhor_custo:
                    melhor_decoder = copy.deepcopy(vizinho)
                    melhor_custo = novo_custo
        
        # 5. Resfriamento e avanço
        temp *= alpha
        iteracao += 1
        
        if verbose and iteracao % 100 == 0:
            taxa_aceitacao = (movimentos_aceitos / movimentos_realizados * 100) if movimentos_realizados > 0 else 0
            print(f"[SA] it={iteracao:,} temp={temp:,.4f} custo={atual_custo:,} melhor={melhor_custo:,} movs={movimentos_realizados:,} aceit={taxa_aceitacao:.1f}%")
    
    if verbose:
        print(f"\n[SA] Finalizado após {iteracao:,} iterações")
        print(f"[SA] Tentativas de movimento   : {tentativas_movimento:,}")
        print(f"[SA] Movimentos realizados    : {movimentos_realizados:,}")
        print(f"[SA] Movimentos aceitos       : {movimentos_aceitos:,}")
        print(f"\n[SA] Falhas por tipo de movimento:")
        print(f"      - Shift falhados              : {movimentos_falhados_shift:,}")
        print(f"      - Swap falhados               : {movimentos_falhados_swap:,}")
        print(f"      - Insert falhados             : {movimentos_falhados_insert:,}")
        print(f"      - Desaloc falhados            : {movimentos_falhados_desaloc:,}")
        print(f"      - Mixed Group Swap falhados   : {movimentos_falhados_mixed_group_swap:,}")
        taxa_aceitacao_final = (movimentos_aceitos / movimentos_realizados * 100) if movimentos_realizados > 0 else 0
        print(f"[SA] Taxa de aceitação final: {taxa_aceitacao_final:.1f}%")
        print(f"[SA] Taxa de sucesso (realizados/tentativas): {(movimentos_realizados/tentativas_movimento*100):.1f}%")
        print(f"[SA] Custo final: {melhor_custo:,}")
    return melhor_decoder, melhor_custo
