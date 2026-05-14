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
                       PESO_SC1, PESO_SC2, PESO_SC3, PESO_SC4, PESO_SC5,
                       _custo_deslocamento)

def main():
    """Inicializa a instancia, gera solucao inicial, avalia e salva a grade.

    Returns
    -------
    None
    """
    BASE_DIR  = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    PRO_DIR   = os.path.join(BASE_DIR, 'data', 'processed')
    OUT_DIR   = os.path.join(BASE_DIR, 'reports', 'schedules', 'init')
    os.makedirs(OUT_DIR, exist_ok=True)

    print("="*60)
    print("INICIALIZANDO MOTOR DE OTIMIZAÇÃO (META-HEURÍSTICA)")
    print("="*60)

    # 1. Carregar Dados
    print("[1] Carregando instâncias da pasta processed...")
    loader = DataLoader(PRO_DIR)
    salas = loader.carregar_salas()
    eventos = loader.carregar_eventos()
    horarios = loader.carregar_horarios()
    dist = loader.carregar_distancias()
    criterio = loader.carregar_criterio_elevador()

    print(f"    ✔ {len(salas)} Salas instanciadas.")
    print(f"    ✔ {len(eventos)} Eventos instanciados.")
    print(f"    ✔ {len(horarios)} Timeslots mapeados.")
    print(f"    ✔ {len(dist)} pares de distância carregados.")
    print(f"    ✔ {len(criterio)} salas com critério de elevador.")

    # 2. Inicializar o Decoder (A Estrutura de Solução)
    print("\n[2] Construindo estruturas de dados (Decoder)...")
    solucao = TimetableDecoder(salas, horarios, eventos)
    
    # --- PROVA DE VIDA DAS ESTRUTURAS ---
    print("\n[3] INSPEÇÃO TÉCNICA DAS MATRIZES:")
    
    # Exemplo 1: Dimensões Reais
    dim_s = len(solucao.lista_ids_salas)
    dim_t = len(solucao.lista_ids_tempos)
    dim_p = len(solucao.professores)
    print(f"    ▶ Espaço de Busca: {dim_s * dim_t} posições sala-tempo.")
    print(f"    ▶ Conflitos Docentes: Monitorando {dim_p} professores em {dim_t} horários.")

    # Exemplo 2: Amostra da Matriz de Alocação (Primeiras 3 salas e 3 horários)
    amostra_salas = solucao.lista_ids_salas[:3]
    amostra_tempos = solucao.lista_ids_tempos[:3]
    print(f"\n    AMOSTRA DA MATRIZ S x T (Conteúdo inicial):")
    for s in amostra_salas:
        linha = [str(solucao.matriz_alocacao[s][t]) for t in amostra_tempos]
        print(f"      Sala {s:4} | Horários: {linha}")

    # Exemplo 3: Amostra do Vetor de Professores (Primeiros 2 professores)
    amostra_prof = solucao.professores[:2]
    print(f"\n    AMOSTRA DO VETOR P x T (Ocupação docente):")
    for p in amostra_prof:
        nome_curto = (p[:20] + '..') if len(p) > 20 else p
        print(f"      Prof. {nome_curto:22} | Slots: {len(solucao.matriz_professores[p])} inicializados.")

    # 4. Verificação da Matriz de Distâncias
    print("\n[4] VERIFICAÇÃO DA MATRIZ DE DISTÂNCIAS:")
    ids_salas = set(salas.keys())
    ids_dist  = {a for a, _ in dist.keys()}

    ausentes = ids_salas - ids_dist
    extras   = ids_dist - ids_salas  # na dist mas não no inventário (ex: Talim)

    n_salas_dist = len(ids_dist)
    print(f"    ▶ Salas no inventário:       {len(ids_salas)}")
    print(f"    ▶ Salas cobertas pela dist:  {n_salas_dist}")

    if ausentes:
        print(f"    ⚠ Salas SEM distância ({len(ausentes)}): {sorted(ausentes)}")
    else:
        print(f"    ✔ Todas as salas do inventário têm distância mapeada.")

    if extras:
        print(f"    ℹ Salas na dist mas fora do inventário: {sorted(extras)}")

    # Amostra de valores representativos
    print(f"\n    AMOSTRA DE DISTÂNCIAS (sala_a → sala_b):")
    amostras = [
        ('210', '210'), ('201', '210'), ('201', '301'),
        ('310', '407'), ('201', '103'), ('103', '407'),
    ]
    for a, b in amostras:
        val = dist.get((a, b), 'N/A')
        print(f"      dist({a:6} → {b:8}) = {val}")

    # Amostra do critério de elevador
    print(f"\n    AMOSTRA DO CRITÉRIO DE ELEVADOR (dist até elevador do andar):")
    for sid in ['201', '310', '407', '103']:
        info = criterio.get(sid, {})
        ancora = info.get('sala_ancora') or '—'
        print(f"      Sala {sid:6} | pav={str(info.get('pavimento','?')):>2}  "
              f"ancora={str(ancora):>4}  "
              f"dist_elev={str(info.get('dist_elev','?')):>3}  "
              f"talim={info.get('is_talim','?')}")

    # 5. Pré-computa estruturas temporais
    slots_por_dia, periodo_por_slot = preparar_slots(horarios)
    print(f"\n[5] Estruturas temporais pré-computadas: {len(slots_por_dia)} dias, "
          f"{len(periodo_por_slot)} slots.")

    print("\n[✔] Estruturas validadas com sucesso. Pronto para a meta-heurística.")
    print("="*60)

    # ------------------------------------------------------------------
    # [6] SOLUÇÃO INICIAL — heurística construtiva (Pinning + LEF/Best-Fit)
    # ------------------------------------------------------------------
    print("\n" + "="*60)
    print("[6] GERANDO SOLUÇÃO INICIAL (Heurística Construtiva)")
    print("="*60)

    relatorio = construir_solucao_inicial(solucao, eventos, salas)

    n_total    = len(eventos)
    n_alocados = relatorio['alocados']
    n_nao_aloc = len(relatorio['nao_alocados'])
    n_parciais = len(relatorio['grupos_parciais'])

    # Armazenar detalhes dos eventos não alocados no decoder
    solucao.nao_alocados_detalhes = relatorio['nao_alocados']

    print(f"\n    ▶ Eventos alocados   : {n_alocados} / {n_total} ({100*n_alocados/n_total:.1f}%)")
    print(f"    ▶ Não alocados       : {n_nao_aloc}")
    print(f"    ▶ Grupos parciais    : {n_parciais}")

    # ------------------------------------------------------------------
    # [7] FUNÇÃO OBJETIVO — avaliação da solução inicial
    # ------------------------------------------------------------------
    print("\n" + "="*60)
    print("[7] AVALIAÇÃO DA FUNÇÃO OBJETIVO")
    print("="*60)

    vh, cs = calcular_custo(solucao, eventos, salas, dist, criterio,
                             slots_por_dia, periodo_por_slot)

    ev_por_id = {e.id_evento: e for e in eventos}

    # Breakdown por componente
    sc1 = sc2 = sc3 = sc4 = 0
    for id_ev, aloc in solucao.alocacao_atual.items():
        if aloc is None:
            continue
        id_sala, _ = aloc
        s = salas[id_sala]
        e = ev_por_id[id_ev]
        hist = str(e.alocacao_historica).strip()
        if hist not in ('', 'nan', '---', 'None', '-') and hist != id_sala:
            sc1 += PESO_SC1
        if s.capacidade > 0 and e.vagas > s.capacidade:
            sc2 += PESO_SC2 * (e.vagas - s.capacidade)
        if s.capacidade > 0 and s.capacidade > 2 * max(e.vagas, 1):
            sc3 += PESO_SC3
        hist_sala = salas.get(hist)
        if hist_sala and hist_sala.unidade != s.unidade:
            sc4 += PESO_SC4

    sc5_metros = _custo_deslocamento(solucao, dist, criterio,
                                     slots_por_dia, periodo_por_slot)
    sc5 = PESO_SC5 * sc5_metros

    fitness_val = vh * 10_000 + cs

    print(f"\n    Violações hard (HC)  : {vh:>6}  (penalidade = {vh * 10_000:>8})")
    print(f"    SC1 – histórico      : {sc1:>6}")
    print(f"    SC2 – superlotação   : {sc2:>6}")
    print(f"    SC3 – sala grande    : {sc3:>6}")
    print(f"    SC4 – unidade dif.   : {sc4:>6}")
    print(f"    SC5 – deslocamento   : {sc5_metros:>6} m  × {PESO_SC5} = {sc5:>6}")
    print(f"    ─────────────────────────────────────")
    print(f"    Custo soft total     : {cs:>6}")
    print(f"    Fitness (HC×10k+SC)  : {fitness_val:>6}")

    # ------------------------------------------------------------------
    # [8] SALVAR GRADE — separada por prédio
    # ------------------------------------------------------------------
    print("\n" + "="*60)
    print("[8] SALVANDO GRADE DA SOLUÇÃO INICIAL")
    print("="*60)

    CABECALHO = [
        'id_evento', 'id_agrupador', 'disciplina', 'professor', 'turma',
        'vagas', 'dia', 'horario', 'periodo',
        'id_sala', 'nome_sala', 'tipo_sala', 'capacidade_sala', 'andar',
        'recurso_exigido', 'folga_cap', 'violacao_hc3', 'violacao_hc5',
    ]

    CABECALHO_NAO_ALOCADOS = [
        'id_evento', 'id_agrupador', 'disciplina', 'professor', 'turma',
        'vagas', 'dia', 'horario', 'codigo_hc', 'motivo',
    ]

    linhas_pq    = []
    linhas_talim = []
    linhas_nao_alocados = []

    # Mapa {id_evento -> {codigo_hc, motivo}} para eventos não alocados
    mapa_nao_alocados = {}
    if hasattr(solucao, 'nao_alocados_detalhes') and solucao.nao_alocados_detalhes:
        for item in solucao.nao_alocados_detalhes:
            mapa_nao_alocados[item['id_evento']] = item

    for e in eventos:
        aloc = solucao.alocacao_atual.get(e.id_evento)

        if aloc is None:
            info = mapa_nao_alocados.get(e.id_evento, {})
            linhas_nao_alocados.append({
                'id_evento': e.id_evento, 'id_agrupador': e.id_agrupador,
                'disciplina': e.disciplina, 'professor': e.professor,
                'turma': e.turma, 'vagas': e.vagas,
                'dia': e.dia, 'horario': e.horario,
                'codigo_hc': info.get('codigo_hc', '?'),
                'motivo': info.get('motivo', 'desconhecido'),
            })
            continue

        id_sala, _ = aloc
        s = salas[id_sala]
        folga = s.capacidade - e.vagas if s.capacidade > 0 else ''
        v_hc3 = 1 if (s.capacidade == 0 or s.capacidade < e.vagas) else 0
        r = e.recurso_exigido
        v_hc5 = 0
        if r == 'computadores' and s.tipo != 'Laboratorio de Informatica':
            v_hc5 = 1
        elif r == 'bancada' and s.tipo != 'Laboratorio':
            v_hc5 = 1

        linha = {
            'id_evento': e.id_evento, 'id_agrupador': e.id_agrupador,
            'disciplina': e.disciplina, 'professor': e.professor,
            'turma': e.turma, 'vagas': e.vagas,
            'dia': e.dia, 'horario': e.horario, 'periodo': e.periodo,
            'id_sala': id_sala, 'nome_sala': s.nome,
            'tipo_sala': s.tipo, 'capacidade_sala': s.capacidade, 'andar': s.andar,
            'recurso_exigido': r, 'folga_cap': folga,
            'violacao_hc3': v_hc3, 'violacao_hc5': v_hc5,
        }

        if s.unidade == 'TALIM':
            linhas_talim.append(linha)
        else:
            linhas_pq.append(linha)

    # Ordena cada grade por dia → horario → sala
    _ordem_dia = {'seg': 0, 'ter': 1, 'qua': 2, 'qui': 3, 'sex': 4, 'sab': 5}
    def _chave_sort(l):
        return (_ordem_dia.get(l['dia'], 9), l['horario'], str(l['id_sala']))

    linhas_pq.sort(key=_chave_sort)
    linhas_talim.sort(key=_chave_sort)

    def _salvar(path, linhas, cabecalho):
        """Salva CSV com cabeçalho especificado."""
        with open(path, 'w', newline='', encoding='utf-8-sig') as f:
            writer = csv.DictWriter(f, fieldnames=cabecalho, delimiter=';',
                                    lineterminator='\n', quoting=csv.QUOTE_MINIMAL)
            writer.writeheader()
            writer.writerows(linhas)

    path_pq    = os.path.join(OUT_DIR, 'solucao_inicial_pq.csv')
    path_talim = os.path.join(OUT_DIR, 'solucao_inicial_talim.csv')
    path_nao   = os.path.join(OUT_DIR, 'solucao_inicial_nao_alocados.csv')

    _salvar(path_pq,    linhas_pq,              CABECALHO)
    _salvar(path_talim, linhas_talim,          CABECALHO)
    _salvar(path_nao,   linhas_nao_alocados,   CABECALHO_NAO_ALOCADOS)

    print(f"\n    ✔ Parque Tecnológico : {len(linhas_pq):>3} eventos  →  {os.path.relpath(path_pq, BASE_DIR)}")
    print(f"    ✔ TALIM              : {len(linhas_talim):>3} eventos  →  {os.path.relpath(path_talim, BASE_DIR)}")
    if linhas_nao_alocados:
        print(f"    ⚠ Não alocados       : {len(linhas_nao_alocados):>3} eventos  →  {os.path.relpath(path_nao, BASE_DIR)}")

    print("\n" + "="*60)
    print("MOTOR CONCLUÍDO — solução inicial salva.")
    print("="*60)


if __name__ == "__main__":
    main()