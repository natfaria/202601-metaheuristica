"""Experimento estatístico do Simulated Annealing (SA) para o CAP.

Roda N vezes (padrão: 30) cada instância de entrada localizada em
``data/processed/01`` e ``data/processed/02`` (semestre 1 e semestre 2, que
compartilham os arquivos comuns de salas/horários/distâncias em
``data/processed/``), em paralelo (um processo por rodada), medindo:

- Tempo de execução APENAS do laço do SA (``simulated_annealing``), sem
  contar a solução inicial (heurística construtiva) nem a inserção forçada,
  por serem etapas determinísticas e simples.
- Valor final da função objetivo (fitness = violações hard ponderadas + custo soft).
- Quais restrições hard (HC0-HC6) ficaram violadas ao final de cada rodada.
- Os parâmetros de entrada usados, especialmente a seed.

IMPORTANTE: este script NÃO altera main.py/sa.py/objective.py/etc. Ele apenas
importa e reaproveita as funções já existentes lá (inclusive os mesmos
SA_PARAMS de main.py), replicando somente os passos de preparação
(construção + inserção forçada) que em main.py estão escritos inline dentro
de main().

Uso
---
    python run_sa_experiments.py [--runs 30] [--workers N] [--seed-base 42]
                                  [--instancias 01 02]

Saídas (em ``projeto_final/reports/experimentos/``)
----------------------------------------------------
- resultados_brutos.csv   : uma linha por rodada (instancia, seed, tempo, custo, ...)
- estatisticas_resumo.csv : média, mediana, desvio padrão, quartis por instância
- parametros_execucao.json: metadados da rodada de experimentos
"""

import os
import sys
import time
import json
import argparse
import csv
import io
from contextlib import redirect_stdout, redirect_stderr
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from decoder import TimetableDecoder
from construction import construir_solucao_inicial
from objective import calcular_custo
from constraints import (
    eh_sala_compativel,
    validar_hc1, validar_hc2, validar_hc3, validar_hc4, validar_hc5, validar_hc6,
)
from sa import simulated_annealing, calcular_temperatura_inicial_ben_ameur

# Reaproveita a preparação de dados e os parâmetros oficiais de main.py
# (mesma fonte de verdade usada pelo motor principal; nada é alterado aqui).
from main import preparar_ambiente, SA_PARAMS
from loader_secretaria import carregar_solucao_secretaria

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
OUT_DIR = os.path.join(BASE_DIR, 'reports', 'experimentos')
OUT_DIR_SECRETARIA = os.path.join(BASE_DIR, 'reports', 'experimentos', 'secretaria')

INSTANCIAS_PADRAO = ['01', '02']
N_EXECUCOES_PADRAO = 30
SEED_BASE_PADRAO = 42


def preparar_solucao_base(dados):
    """Replica os passos [1] Construção e [4] Inserção Forçada de main.py.

    Determinístico (não usa RNG), portanto pode ser refeito livremente em
    cada rodada sem afetar a reprodutibilidade dos resultados do SA.
    """
    eventos, salas = dados['eventos'], dados['salas']
    solucao = TimetableDecoder(salas, dados['horarios'], eventos)
    construir_solucao_inicial(solucao, eventos, salas)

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

    return solucao


def preparar_solucao_secretaria(dados):
    """Replica os passos [1]+[3] de main_secretaria(): carrega a solução da
    secretaria e resolve os conflitos HC1 por inserção forçada.

    Apenas válido para instância '01' (semestre 1), única com solução manual.
    """
    eventos, salas = dados['eventos'], dados['salas']

    solucao = carregar_solucao_secretaria(eventos, salas, dados['horarios'], verbose=False)

    # Marca os eventos do segundo parceiro de cada conflito HC1 como não-alocados
    conflitos_hc1 = getattr(solucao, 'conflitos_secretaria', [])
    for _, ev_novo, _, _ in conflitos_hc1:
        solucao.alocacao_atual[ev_novo] = None

    # Inserção forçada dos não-alocados (mesmo bloco de main_secretaria)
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
            solucao.alocar_evento(ev.id_evento, salas_compat[0].id_sala, id_temporal, ev.professor, str(ev.id_agrupador))

    return solucao


def contar_violacoes_hc(decoder, eventos, salas):
    """Retorna dict {codigo_restricao: contagem} apenas para HCs violadas (>0)."""
    violacoes = {}

    n_hc0 = sum(1 for v in decoder.alocacao_atual.values() if v is None)
    if n_hc0:
        violacoes['HC0_evento_nao_alocado'] = n_hc0

    n_hc1 = validar_hc1(decoder)
    if n_hc1:
        violacoes['HC1_sala_dupla_ocupacao'] = n_hc1

    contadores = {
        'HC2_sala_obrigatoria': 0,
        'HC3_tipo_sala': 0,
        'HC4_capacidade': 0,
        'HC5_recursos': 0,
        'HC6_talim_pos': 0,
    }
    ev_por_id = {e.id_evento: e for e in eventos}
    for id_evento, alocacao in decoder.alocacao_atual.items():
        if alocacao is None:
            continue
        id_sala, _ = alocacao
        sala = salas.get(id_sala)
        ev = ev_por_id.get(id_evento)
        if sala is None or ev is None:
            continue
        contadores['HC2_sala_obrigatoria'] += validar_hc2(ev, sala)
        contadores['HC3_tipo_sala'] += validar_hc3(ev, sala)
        contadores['HC4_capacidade'] += validar_hc4(ev, sala)
        contadores['HC5_recursos'] += validar_hc5(ev, sala)
        contadores['HC6_talim_pos'] += validar_hc6(ev, sala)

    for codigo, qtd in contadores.items():
        if qtd:
            violacoes[codigo] = qtd

    return violacoes


def executar_uma_rodada(instancia, seed, run_idx, quiet_worker_logs=True, usar_secretaria=False):
    """Executa uma rodada completa (prep + T0 + SA) para uma instância/seed.

    Retorna um dict com os resultados da rodada. O tempo medido
    (``tempo_sa_segundos``) cobre SOMENTE a chamada de ``simulated_annealing``.

    Parameters
    ----------
    usar_secretaria : bool
        Se ``True``, usa ``preparar_solucao_secretaria()`` como ponto de partida
        em vez da heurística construtiva. Apenas válido para instância ``'01'``.
    """
    _preparar = preparar_solucao_secretaria if usar_secretaria else preparar_solucao_base

    if quiet_worker_logs:
        log_stream = io.StringIO()
        with redirect_stdout(log_stream), redirect_stderr(log_stream):
            dados, slots_por_dia, periodo_por_slot = preparar_ambiente(semestre_num=str(int(instancia)))
            eventos, salas = dados['eventos'], dados['salas']
            dist, criterio = dados['dist'], dados['criterio']

            solucao_base = _preparar(dados)

            temp_inicial = calcular_temperatura_inicial_ben_ameur(
                solucao_base, eventos, salas, dist, criterio, slots_por_dia, periodo_por_slot,
                n_perturbacoes=SA_PARAMS['n_perturbacoes'], p0=SA_PARAMS['p0'], seed=seed,
            )

            # ---- Trecho medido: SOMENTE o laço do Simulated Annealing ----
            t_inicio = time.perf_counter()
            solucao_otimizada, custo_otimizado, historico, _ = simulated_annealing(
                decoder=solucao_base, eventos=eventos, salas=salas, dist=dist, criterio=criterio,
                slots_por_dia=slots_por_dia, periodo_por_slot=periodo_por_slot,
                max_iter=SA_PARAMS['max_iter'],
                temp_inicial=temp_inicial,
                temp_final=SA_PARAMS['temp_final'],
                alpha=SA_PARAMS['alpha'],
                seed=seed,
                verbose=False,
            )
            tempo_sa_segundos = time.perf_counter() - t_inicio
            # ----------------------------------------------------------------
    else:
        dados, slots_por_dia, periodo_por_slot = preparar_ambiente(semestre_num=str(int(instancia)))
        eventos, salas = dados['eventos'], dados['salas']
        dist, criterio = dados['dist'], dados['criterio']

        solucao_base = _preparar(dados)

        temp_inicial = calcular_temperatura_inicial_ben_ameur(
            solucao_base, eventos, salas, dist, criterio, slots_por_dia, periodo_por_slot,
            n_perturbacoes=SA_PARAMS['n_perturbacoes'], p0=SA_PARAMS['p0'], seed=seed,
        )

        # ---- Trecho medido: SOMENTE o laço do Simulated Annealing ----
        t_inicio = time.perf_counter()
        solucao_otimizada, custo_otimizado, historico, _ = simulated_annealing(
            decoder=solucao_base, eventos=eventos, salas=salas, dist=dist, criterio=criterio,
            slots_por_dia=slots_por_dia, periodo_por_slot=periodo_por_slot,
            max_iter=SA_PARAMS['max_iter'],
            temp_inicial=temp_inicial,
            temp_final=SA_PARAMS['temp_final'],
            alpha=SA_PARAMS['alpha'],
            seed=seed,
            verbose=False,
        )
        tempo_sa_segundos = time.perf_counter() - t_inicio
        # ----------------------------------------------------------------

    vh, cs = calcular_custo(solucao_otimizada, eventos, salas, dist, criterio, slots_por_dia, periodo_por_slot)
    fitness_final = vh + cs
    violacoes = contar_violacoes_hc(solucao_otimizada, eventos, salas)

    return {
        'instancia': instancia,
        'run': run_idx,
        'seed': seed,
        'tempo_sa_segundos': tempo_sa_segundos,
        'n_iteracoes_sa': historico['iteracoes'][-1] if historico.get('iteracoes') else None,
        'fitness_final': fitness_final,
        'violacoes_hard_ponderado': vh,
        'custo_soft': cs,
        'tem_violacao_hard': bool(violacoes),
        'restricoes_violadas': ';'.join(sorted(violacoes.keys())) if violacoes else '',
        'detalhe_violacoes_json': json.dumps(violacoes, ensure_ascii=False),
        'temp_inicial': temp_inicial,
        'max_iter': SA_PARAMS['max_iter'],
        'alpha': SA_PARAMS['alpha'],
        'temp_final': SA_PARAMS['temp_final'],
        'n_perturbacoes': SA_PARAMS['n_perturbacoes'],
        'p0': SA_PARAMS['p0'],
    }


CAMPOS_BRUTOS = [
    'instancia', 'run', 'seed', 'tempo_sa_segundos', 'n_iteracoes_sa',
    'fitness_final', 'violacoes_hard_ponderado', 'custo_soft',
    'tem_violacao_hard', 'restricoes_violadas', 'detalhe_violacoes_json',
    'temp_inicial', 'max_iter', 'alpha', 'temp_final', 'n_perturbacoes', 'p0',
]

CAMPOS_RESUMO = [
    'instancia', 'n_execucoes',
    'custo_media', 'custo_mediana', 'custo_desvio_padrao', 'custo_q1', 'custo_q3', 'custo_min', 'custo_max',
    'tempo_sa_media_s', 'tempo_sa_mediana_s', 'tempo_sa_desvio_padrao_s',
    'tempo_sa_q1_s', 'tempo_sa_q3_s', 'tempo_sa_min_s', 'tempo_sa_max_s',
    'execucoes_com_violacao_hard', 'tipos_restricoes_violadas',
]


def salvar_csv(path, rows, fieldnames):
    with open(path, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def calcular_estatisticas(resultados):
    import numpy as np

    por_instancia = {}
    for r in resultados:
        por_instancia.setdefault(r['instancia'], []).append(r)

    resumo = []
    for instancia, rs in sorted(por_instancia.items()):
        custos = np.array([r['fitness_final'] for r in rs], dtype=float)
        tempos = np.array([r['tempo_sa_segundos'] for r in rs], dtype=float)

        todas_restricoes = set()
        execucoes_com_violacao = 0
        for r in rs:
            if r['restricoes_violadas']:
                execucoes_com_violacao += 1
                todas_restricoes.update(r['restricoes_violadas'].split(';'))

        resumo.append({
            'instancia': instancia,
            'n_execucoes': len(rs),
            'custo_media': float(custos.mean()),
            'custo_mediana': float(np.median(custos)),
            'custo_desvio_padrao': float(custos.std(ddof=1)) if len(custos) > 1 else 0.0,
            'custo_q1': float(np.percentile(custos, 25)),
            'custo_q3': float(np.percentile(custos, 75)),
            'custo_min': float(custos.min()),
            'custo_max': float(custos.max()),
            'tempo_sa_media_s': float(tempos.mean()),
            'tempo_sa_mediana_s': float(np.median(tempos)),
            'tempo_sa_desvio_padrao_s': float(tempos.std(ddof=1)) if len(tempos) > 1 else 0.0,
            'tempo_sa_q1_s': float(np.percentile(tempos, 25)),
            'tempo_sa_q3_s': float(np.percentile(tempos, 75)),
            'tempo_sa_min_s': float(tempos.min()),
            'tempo_sa_max_s': float(tempos.max()),
            'execucoes_com_violacao_hard': execucoes_com_violacao,
            'tipos_restricoes_violadas': ';'.join(sorted(todas_restricoes)) if todas_restricoes else 'nenhuma',
        })
    return resumo


def parse_args():
    parser = argparse.ArgumentParser(description="Experimento estatístico do SA (múltiplas rodadas em paralelo).")
    parser.add_argument('--runs', type=int, default=N_EXECUCOES_PADRAO, help='Número de execuções por instância (padrão: 30).')
    parser.add_argument('--workers', type=int, default=os.cpu_count(), help='Número de processos paralelos (padrão: nº de CPUs).')
    parser.add_argument('--seed-base', type=int, default=SEED_BASE_PADRAO, help='Seed inicial; seeds usadas serão seed_base+1..seed_base+runs.')
    parser.add_argument('--instancias', nargs='+', default=INSTANCIAS_PADRAO, help="Pastas de instância em data/processed (padrão: 01 02).")
    parser.add_argument('--quiet-worker-logs', action='store_true', default=True,
                        help='Silencia prints internos da construção/SA dentro dos workers (padrão: ligado).')
    parser.add_argument('--verbose-worker-logs', action='store_false', dest='quiet_worker_logs',
                        help='Exibe logs internos dos workers (construction/SA/debug).')
    parser.add_argument('--secretaria', action='store_true', default=False,
                        help='Usa a solução manual da secretaria como ponto de partida (somente instância 01). '
                             'Salva em reports/experimentos/secretaria/ sem sobrescrever experimentos anteriores.')
    return parser.parse_args()


def main():
    args = parse_args()

    # Modo secretaria: força instância 01 apenas (sem. 2 não tem solução manual)
    if args.secretaria:
        if args.instancias != INSTANCIAS_PADRAO:
            instancias = args.instancias
        else:
            instancias = ['01']
        out_dir = OUT_DIR_SECRETARIA
        label_modo = 'SA+SECRETARIA'
    else:
        instancias = args.instancias
        out_dir = OUT_DIR
        label_modo = 'SA+CONSTRUTIVO'

    os.makedirs(out_dir, exist_ok=True)

    seeds = [args.seed_base + i for i in range(1, args.runs + 1)]
    tarefas = [
        (instancia, seed, run_idx)
        for instancia in instancias
        for run_idx, seed in enumerate(seeds, start=1)
    ]

    print("=" * 80)
    print(f"🧪 EXPERIMENTO {label_modo} — {args.runs} execuções x {len(instancias)} instância(s) "
          f"= {len(tarefas)} rodadas totais (workers={args.workers})")
    print(f"   Instâncias: {instancias}  |  Seeds: {seeds[0]}..{seeds[-1]}")
    if args.secretaria:
        print(f"   Modo: solução inicial = SECRETARIA  |  Saída: reports/experimentos/secretaria/")
    print("=" * 80)

    resultados = []
    t0_total = time.perf_counter()
    with ProcessPoolExecutor(max_workers=args.workers) as executor:
        futuros = {
            executor.submit(executar_uma_rodada, instancia, seed, run_idx,
                            args.quiet_worker_logs, args.secretaria): (instancia, run_idx, seed)
            for instancia, seed, run_idx in tarefas
        }
        for futuro in as_completed(futuros):
            instancia, run_idx, seed = futuros[futuro]
            try:
                r = futuro.result()
                resultados.append(r)
                marca = "⚠️ " if r['tem_violacao_hard'] else "✔ "
                print(f"{marca}instancia={instancia} run={run_idx:02d}/{args.runs} seed={seed:<6} "
                      f"tempo_sa={r['tempo_sa_segundos']:.3f}s  fitness={r['fitness_final']:,}")
            except Exception as exc:
                print(f"❌ instancia={instancia} run={run_idx:02d} seed={seed} FALHOU: {exc}")

    tempo_total = time.perf_counter() - t0_total
    resultados.sort(key=lambda r: (r['instancia'], r['run']))

    path_brutos = os.path.join(out_dir, 'resultados_brutos.csv')
    salvar_csv(path_brutos, resultados, CAMPOS_BRUTOS)

    resumo = calcular_estatisticas(resultados)
    path_resumo = os.path.join(out_dir, 'estatisticas_resumo.csv')
    salvar_csv(path_resumo, resumo, CAMPOS_RESUMO)

    path_params = os.path.join(out_dir, 'parametros_execucao.json')
    with open(path_params, 'w', encoding='utf-8') as f:
        json.dump({
            'data_execucao': datetime.now().isoformat(timespec='seconds'),
            'modo_solucao_inicial': 'secretaria' if args.secretaria else 'construtivo',
            'n_execucoes_por_instancia': args.runs,
            'instancias': instancias,
            'seeds_utilizadas': seeds,
            'workers_paralelos': args.workers,
            'sa_params': SA_PARAMS,
            'tempo_total_experimento_segundos': tempo_total,
        }, f, indent=2, ensure_ascii=False)

    print("\n" + "=" * 80)
    print("📊 RESUMO ESTATÍSTICO (fitness = violações hard ponderadas + custo soft)")
    print("=" * 80)
    for r in resumo:
        print(f"\nInstância {r['instancia']}  ({r['n_execucoes']} execuções)")
        print(f"  Custo   — média={r['custo_media']:.1f}  mediana={r['custo_mediana']:.1f}  "
              f"desvio={r['custo_desvio_padrao']:.1f}  Q1={r['custo_q1']:.1f}  Q3={r['custo_q3']:.1f}  "
              f"min={r['custo_min']:.1f}  max={r['custo_max']:.1f}")
        print(f"  Tempo SA — média={r['tempo_sa_media_s']:.3f}s  mediana={r['tempo_sa_mediana_s']:.3f}s  "
              f"desvio={r['tempo_sa_desvio_padrao_s']:.3f}s  Q1={r['tempo_sa_q1_s']:.3f}s  Q3={r['tempo_sa_q3_s']:.3f}s")
        print(f"  Execuções com violação hard: {r['execucoes_com_violacao_hard']}/{r['n_execucoes']} "
              f"— restrições vistas: {r['tipos_restricoes_violadas']}")

    print("\n" + "=" * 80)
    print(f"✅ Concluído em {tempo_total:.1f}s (wall clock). Resultados salvos em:")
    print(f"   {os.path.relpath(path_brutos, BASE_DIR)}")
    print(f"   {os.path.relpath(path_resumo, BASE_DIR)}")
    print(f"   {os.path.relpath(path_params, BASE_DIR)}")
    print("=" * 80)


if __name__ == "__main__":
    main()
