"""
Motor de Simulated Annealing (SA) para o CVRP.

Implementa vizinhança estocástica O(1) com avaliação de delta baseada
exclusivamente nas arestas modificadas, função objetivo com penalidade
para permitir exploração infeasível e esquema de resfriamento geométrico
com cadeia de Markov proporcional à dimensão do problema.

Moves implementados
-------------------
* ``random_shift``    — move um cliente entre rotas (inter-rota).
* ``random_swap``     — troca dois clientes entre rotas (inter-rota).
* ``random_2opt``     — inverte um segmento dentro de uma rota (intra-rota).
* ``random_2opt_star``— troca sufixos entre duas rotas (inter-rota).

Função objetivo penalizada
--------------------------
``f(s) = Custo_Total + α · Σ max(0, demand_r - Q) + β · max(0, |rotas| - k)``

Onde ``k`` é o número máximo de veículos (extraído de ``problem.min_vehicles``).
"""
from __future__ import annotations

import math
import random
import time
from typing import List, Optional, Tuple

import numpy as np

from core.objective import get_total_cost
from core.parser import ProblemInstance
from operators.perturbation import double_bridge
from core.solution import Solution

# ---------------------------------------------------------------------------
# Tipos auxiliares
# ---------------------------------------------------------------------------
Routes = List[List[int]]   # lista de rotas; cada rota é lista de índices de clientes
Demands = List[int]        # demanda acumulada por rota, na mesma ordem de Routes


# ---------------------------------------------------------------------------
# Constantes do seletor de movimentos  (definidas aqui para visibilidade imediata)
# ---------------------------------------------------------------------------
_MOVE_SHIFT     = 0
_MOVE_SWAP      = 1
_MOVE_2OPT      = 2
_MOVE_OR_OPT_2  = 3
_MOVE_2OPT_STAR = 4
_MOVE_OR_OPT_3  = 5

# Pesos: 2-OPT 35 %, SHIFT 30 %, SWAP 15 %, 2-OPT* 10 %, OR-OPT-2 5 %, OR-OPT-3 5 %
# (20 slots totais: 7 + 6 + 3 + 2 + 1 + 1)
# SHIFT mantém 30 % (igual ao baseline) — crítico para redução de veículos.
# 2-OPT cede 1 slot (40 %→35 %) para acomodar Or-opt-3.
_MOVE_WEIGHTS: List[int] = (
    [_MOVE_2OPT]       * 7
    + [_MOVE_SHIFT]    * 6
    + [_MOVE_SWAP]     * 3
    + [_MOVE_2OPT_STAR]* 2
    + [_MOVE_OR_OPT_2] * 1
    + [_MOVE_OR_OPT_3] * 1
)


# ---------------------------------------------------------------------------
# Utilitários de penalidade
# ---------------------------------------------------------------------------

def _compute_overload(route_demands: Demands, capacity: int) -> int:
    """Retorna a soma total de capacidade extrapolada em todas as rotas."""
    return sum(max(0, d - capacity) for d in route_demands)


def _compute_extra_vehicles(n_routes: int, k: int) -> int:
    """Retorna o número de veículos além do limite ``k``."""
    return max(0, n_routes - k)


def _pick_two_routes(n_routes: int) -> Tuple[int, int]:
    """
    Sorteia dois índices de rota distintos em O(1).

    Usa o truque de renumeração para garantir r1 ≠ r2 sem rejeição:
    sorteia r2 em [0, n-2] e desloca se r2 >= r1.
    """
    r1 = random.randrange(n_routes)
    r2 = random.randrange(n_routes - 1)
    if r2 >= r1:
        r2 += 1
    return r1, r2


# ---------------------------------------------------------------------------
# Move 1 – random_shift (inter-rota)
# ---------------------------------------------------------------------------

def _delta_shift(
    routes: Routes,
    route_demands: Demands,
    problem: ProblemInstance,
    k: int,
) -> Optional[Tuple[int, int, int, int, int, int, int]]:
    """
    Amostra aleatoriamente um movimento Shift e calcula seu delta penalizado.

    Remove um cliente ``c`` da posição ``i`` da rota ``r1`` e o insere na
    posição ``j`` da rota ``r2 ≠ r1``.  O custo é avaliado em O(1)
    considerando apenas as arestas que mudam.

    Parameters
    ----------
    routes : Routes
        Estado atual das rotas (não modificado).
    route_demands : Demands
        Demandas acumuladas por rota (não modificado).
    problem : ProblemInstance
        Instância do problema.
    k : int
        Número máximo de veículos (para delta de penalidade de veículos).

    Returns
    -------
    Tuple[int, int, int, int, int, int, int]
        ``(delta_cost, delta_overload_raw, delta_extra, r1_idx, i, r2_idx, j)``
        ou ``None`` se o move não for aplicável (menos de 2 rotas).
    """
    n_routes = len(routes)
    if n_routes < 2:
        return None

    r1_idx, r2_idx = _pick_two_routes(n_routes)
    route1 = routes[r1_idx]
    n1 = len(route1)
    if n1 == 0:
        return None

    route2 = routes[r2_idx]
    n2 = len(route2)

    dist = problem.dist_matrix
    cap = problem.capacity

    i = random.randrange(n1)
    c = route1[i]
    j = random.randrange(n2 + 1)  # posição de inserção em route2
    prev_c = route1[i - 1] if i > 0 else 0
    next_c = route1[i + 1] if i < n1 - 1 else 0

    # ── Delta de custo: remoção de c de route1 ──────────────────────────────
    if n1 == 1:
        # Rota fica vazia: remove os dois arcos depósito↔c
        delta_cost_remove = -(dist[0][c] + dist[c][0])
    else:
        # Remove arcos (prev→c) e (c→next); adiciona (prev→next)
        delta_cost_remove = dist[prev_c][next_c] - dist[prev_c][c] - dist[c][next_c]

    # ── Delta de custo: inserção de c em route2 na posição j ────────────────
    before_j = route2[j - 1] if j > 0 else 0
    after_j  = route2[j]     if j < n2 else 0
    delta_cost_insert = dist[before_j][c] + dist[c][after_j] - dist[before_j][after_j]

    delta_cost = delta_cost_remove + delta_cost_insert

    # ── Delta de penalidade de capacidade ──────────────────────────────────
    d_c = problem.demands[c]
    old_ol_r1 = max(0, route_demands[r1_idx] - cap)
    new_ol_r1 = max(0, route_demands[r1_idx] - d_c - cap)
    old_ol_r2 = max(0, route_demands[r2_idx] - cap)
    new_ol_r2 = max(0, route_demands[r2_idx] + d_c - cap)
    delta_overload = (new_ol_r1 - old_ol_r1) + (new_ol_r2 - old_ol_r2)

    # ── Delta de penalidade de veículos (rota fica vazia se n1 == 1) ────────
    # n_routes só diminui quando a rota de origem fica vazia (n1==1).
    # O delta é sempre 0 ou -1, nunca positivo.
    delta_extra = -1 if (n1 == 1 and n_routes > k) else 0

    return delta_cost, delta_overload, delta_extra, r1_idx, i, r2_idx, j


def _apply_shift(
    routes: Routes,
    route_demands: Demands,
    demands: List[int],
    r1_idx: int,
    i: int,
    r2_idx: int,
    j: int,
) -> None:
    """
    Aplica o movimento Shift in-place e remove a rota de origem se ficar vazia.

    A inserção em ``r2`` ocorre antes da eventual remoção de ``r1`` para que
    os índices permaneçam válidos independentemente da ordenação relativa de
    ``r1_idx`` e ``r2_idx``.
    """
    c   = routes[r1_idx][i]
    d_c = demands[c]

    # Remove c de route1
    del routes[r1_idx][i]
    route_demands[r1_idx] -= d_c

    # Insere c em route2 (índice ainda válido antes do pop)
    routes[r2_idx].insert(j, c)
    route_demands[r2_idx] += d_c

    # Remove route1 se ficou vazia
    if not routes[r1_idx]:
        routes.pop(r1_idx)
        route_demands.pop(r1_idx)


# ---------------------------------------------------------------------------
# Move 2 – random_swap (inter-rota)
# ---------------------------------------------------------------------------

def _delta_swap(
    routes: Routes,
    route_demands: Demands,
    problem: ProblemInstance,
) -> Optional[Tuple[int, int, int, int, int, int, int]]:
    """
    Amostra aleatoriamente um movimento Swap e calcula seu delta penalizado.

    Troca o cliente ``c1`` (posição ``i`` em ``r1``) com o cliente ``c2``
    (posição ``j`` em ``r2 ≠ r1``).  Delta de custo em O(1) via comparação
    de arestas.  O número de rotas não muda; ``delta_extra`` é sempre 0.

    Returns
    -------
    Tuple[int, int, int, int, int, int, int]
        ``(delta_cost, delta_overload_raw, 0, r1_idx, i, r2_idx, j)``
        ou ``None`` se não aplicável.
    """
    n_routes = len(routes)
    if n_routes < 2:
        return None

    r1_idx, r2_idx = _pick_two_routes(n_routes)
    route1 = routes[r1_idx]
    n1 = len(route1)
    if n1 == 0:
        return None

    route2 = routes[r2_idx]
    n2 = len(route2)
    if n2 == 0:
        return None

    dist = problem.dist_matrix
    cap  = problem.capacity

    i = random.randrange(n1)
    ci = route1[i]
    
    # FASE 2: Usar candidate lists se disponível — reduz busca aleatória
    if hasattr(problem, '_neighbor_lists') and problem._neighbor_lists:
        neighbors = problem._neighbor_lists[ci]
        # Encontrar clientes vizinhos de ci em route2
        candidates_j = [idx for idx, node in enumerate(route2) if node in neighbors]
        if candidates_j:
            j = random.choice(candidates_j)
        else:
            j = random.randrange(n2)
    else:
        j = random.randrange(n2)
    
    c1 = ci
    c2 = route2[j]

    prev1 = route1[i - 1] if i > 0       else 0
    next1 = route1[i + 1] if i < n1 - 1  else 0
    prev2 = route2[j - 1] if j > 0       else 0
    next2 = route2[j + 1] if j < n2 - 1  else 0

    # ── Delta de custo ───────────────────────────────────────────────────────
    # route1: substituir c1 por c2
    delta_r1 = (
        dist[prev1][c2] + dist[c2][next1]
        - dist[prev1][c1] - dist[c1][next1]
    )
    # route2: substituir c2 por c1
    delta_r2 = (
        dist[prev2][c1] + dist[c1][next2]
        - dist[prev2][c2] - dist[c2][next2]
    )
    delta_cost = delta_r1 + delta_r2

    # ── Delta de penalidade de capacidade ──────────────────────────────────
    d_c1, d_c2 = problem.demands[c1], problem.demands[c2]
    new_d_r1 = route_demands[r1_idx] - d_c1 + d_c2
    new_d_r2 = route_demands[r2_idx] - d_c2 + d_c1
    old_ol = max(0, route_demands[r1_idx] - cap) + max(0, route_demands[r2_idx] - cap)
    new_ol = max(0, new_d_r1 - cap) + max(0, new_d_r2 - cap)
    delta_overload = new_ol - old_ol

    # Swap não altera contagem de rotas: delta_extra = 0
    return delta_cost, delta_overload, 0, r1_idx, i, r2_idx, j


def _apply_swap(
    routes: Routes,
    route_demands: Demands,
    demands: List[int],
    r1_idx: int,
    i: int,
    r2_idx: int,
    j: int,
) -> None:
    """Aplica o movimento Swap in-place."""
    c1 = routes[r1_idx][i]
    c2 = routes[r2_idx][j]
    routes[r1_idx][i] = c2
    routes[r2_idx][j] = c1
    route_demands[r1_idx] += demands[c2] - demands[c1]
    route_demands[r2_idx] += demands[c1] - demands[c2]


# ---------------------------------------------------------------------------
# Move 3 – random_2opt (intra-rota)
# ---------------------------------------------------------------------------

def _delta_2opt(
    routes: Routes,
    problem: ProblemInstance,
    eligible: List[int],
) -> Optional[Tuple[float, int, int, int]]:
    """
    Amostra um movimento 2-Opt intra-rota e calcula seu delta em O(1).

    Inverte o segmento ``route[i:j+1]``.  Apenas os arcos
    ``(prev_i → route[i])`` e ``(route[j] → next_j)`` mudam.

    O movimento não afeta demandas nem contagem de rotas, portanto não há
    delta de penalidade.

    Returns
    -------
    Tuple[float, int, int, int]
        ``(delta_cost, r_idx, i, j)`` ou ``None`` se nenhuma rota tiver
        pelo menos 2 clientes.
    """
    # eligible é passado pelo loop principal (cacheado) para evitar recriar a lista a cada iteração
    if not eligible:
        return None

    r_idx = random.choice(eligible)
    route = routes[r_idx]
    n = len(route)
    dist = problem.dist_matrix

    i = random.randrange(n - 1)
    j = random.randrange(i + 1, n)

    a = route[i - 1] if i > 0      else 0
    b = route[i]
    c = route[j]
    d = route[j + 1] if j + 1 < n  else 0

    # Antes: dist[a→b] + dist[c→d]
    # Depois: dist[a→c] + dist[b→d]  (segmento i..j invertido)
    # 2-Opt não altera demandas nem contagem de rotas: delta_overload = delta_extra = 0
    delta_cost = (dist[a][c] + dist[b][d]) - (dist[a][b] + dist[c][d])
    return delta_cost, 0, 0, r_idx, i, j


def _apply_2opt(routes: Routes, r_idx: int, i: int, j: int) -> None:
    """Aplica o movimento 2-Opt in-place revertendo o segmento ``[i:j+1]``."""
    routes[r_idx][i:j + 1] = routes[r_idx][i:j + 1][::-1]


# ---------------------------------------------------------------------------
# Move 4 – random_2opt_star (inter-rota)
# ---------------------------------------------------------------------------

def _delta_2opt_star(
    routes: Routes,
    route_demands: Demands,
    problem: ProblemInstance,
) -> Optional[Tuple[int, int, int, int, int, int, int, int, int]]:
    """
    Amostra um movimento 2-Opt* inter-rota e calcula seu delta penalizado.

    Troca os sufixos de dois cortes escolhidos aleatoriamente::

        new_r1 = route1[:cut_i+1] + route2[cut_j+1:]
        new_r2 = route2[:cut_j+1] + route1[cut_i+1:]

    O delta de custo é O(1) via arestas de junção.  Prefixos nunca ficam
    vazios, portanto ``delta_extra = 0`` sempre.

    Returns
    -------
    Tuple[int, int, int, int, int, int, int, int, int]
        ``(delta_cost, delta_overload_raw, 0, r1_idx, cut_i, r2_idx, cut_j,
        suf_dem1, suf_dem2)`` ou ``None`` se não aplicável.
    """
    n_routes = len(routes)
    if n_routes < 2:
        return None

    r1_idx, r2_idx = _pick_two_routes(n_routes)
    route1 = routes[r1_idx]
    n1 = len(route1)
    if n1 == 0:
        return None

    route2 = routes[r2_idx]
    n2 = len(route2)
    if n2 == 0:
        return None

    dist = problem.dist_matrix
    cap  = problem.capacity

    cut_i = random.randrange(n1)
    cut_j = random.randrange(n2)

    a = route1[cut_i]
    b = route1[cut_i + 1] if cut_i + 1 < n1 else 0
    c = route2[cut_j]
    d = route2[cut_j + 1] if cut_j + 1 < n2 else 0

    # ── Delta de custo O(1) ─────────────────────────────────────────────────
    # Antes: dist[a→b] + dist[c→d]
    # Depois: dist[a→d] + dist[c→b]
    delta_cost = (dist[a][d] + dist[c][b]) - (dist[a][b] + dist[c][d])

    # ── Demanda dos sufixos via sum() direto ────────────────────────────────
    dem = problem.demands
    suf_dem1 = sum(dem[v] for v in route1[cut_i + 1:])
    suf_dem2 = sum(dem[v] for v in route2[cut_j + 1:])

    new_d_r1 = route_demands[r1_idx] - suf_dem1 + suf_dem2
    new_d_r2 = route_demands[r2_idx] - suf_dem2 + suf_dem1
    old_ol = max(0, route_demands[r1_idx] - cap) + max(0, route_demands[r2_idx] - cap)
    new_ol = max(0, new_d_r1 - cap) + max(0, new_d_r2 - cap)
    delta_overload = new_ol - old_ol

    # 2-Opt* nunca esvazia rotas (prefixos têm pelo menos 1 elemento): delta_extra = 0
    return delta_cost, delta_overload, 0, r1_idx, cut_i, r2_idx, cut_j, suf_dem1, suf_dem2


def _apply_2opt_star(
    routes: Routes,
    route_demands: Demands,
    r1_idx: int,
    cut_i: int,
    r2_idx: int,
    cut_j: int,
    suf_dem1: int,
    suf_dem2: int,
) -> None:
    """Aplica o movimento 2-Opt* in-place trocando os sufixos das rotas."""
    route1 = routes[r1_idx]
    route2 = routes[r2_idx]

    routes[r1_idx] = route1[:cut_i + 1] + route2[cut_j + 1:]
    routes[r2_idx] = route2[:cut_j + 1] + route1[cut_i + 1:]

    route_demands[r1_idx] += suf_dem2 - suf_dem1
    route_demands[r2_idx] += suf_dem1 - suf_dem2


# ---------------------------------------------------------------------------
# Move 5 – Or-Opt (relocate de segmento de 2 clientes, inter-rota)
# ---------------------------------------------------------------------------

def _delta_or_opt(
    routes: Routes,
    route_demands: Demands,
    problem: ProblemInstance,
    k: int,
    eligible: List[int],
    seg_size: int = 2,
) -> Optional[Tuple[int, int, int, int, int, int, int, int]]:
    """
    Amostra um movimento Or-Opt de segmento de ``seg_size`` clientes e calcula
    seu delta em O(1).  Suporta seg_size = 1, 2 ou 3 (inter-rota).

    Remove o segmento ``route1[i:i+seg_size]`` da rota r1 e o reinsere na
    posição j de r2 ≠ r1, preservando a ordem interna do segmento.  O arco
    interno do segmento é preservado; apenas 4 arestas externas mudam::

        delta_remove = dist[prev][next] − dist[prev][c_first] − dist[c_last][next]
        delta_insert = dist[before][c_first] + dist[c_last][after] − dist[before][after]
    """
    n_routes = len(routes)
    if n_routes < 2:
        return None
    if not eligible:
        return None

    r1_idx = random.choice(eligible)
    route1 = routes[r1_idx]
    n1     = len(route1)
    # Requer pelo menos seg_size clientes (rota pode ficar vazia se n1 == seg_size)
    if n1 < seg_size:
        return None

    r2_idx = random.randrange(n_routes - 1)
    if r2_idx >= r1_idx:
        r2_idx += 1

    route2 = routes[r2_idx]
    n2     = len(route2)

    dist = problem.dist_matrix
    cap  = problem.capacity

    i       = random.randrange(n1 - seg_size + 1)
    c_first = route1[i]
    c_last  = route1[i + seg_size - 1]

    # Vizinhos do segmento em route1
    prev_seg = route1[i - 1]            if i > 0                else 0
    next_seg = route1[i + seg_size]     if i + seg_size < n1    else 0

    delta_remove = dist[prev_seg][next_seg] - dist[prev_seg][c_first] - dist[c_last][next_seg]

    j        = random.randrange(n2 + 1)
    before_j = route2[j - 1] if j > 0  else 0
    after_j  = route2[j]     if j < n2 else 0

    delta_insert = dist[before_j][c_first] + dist[c_last][after_j] - dist[before_j][after_j]

    delta_cost = delta_remove + delta_insert

    dem_seg = sum(problem.demands[route1[x]] for x in range(i, i + seg_size))
    old_ol  = (max(0, route_demands[r1_idx] - cap)
               + max(0, route_demands[r2_idx] - cap))
    new_ol  = (max(0, route_demands[r1_idx] - dem_seg - cap)
               + max(0, route_demands[r2_idx] + dem_seg - cap))
    delta_overload = new_ol - old_ol

    # Se n1 == seg_size a rota ficará vazia → elimina veículo extra (se houver)
    delta_extra = -1 if (n1 == seg_size and n_routes > k) else 0

    return delta_cost, delta_overload, delta_extra, r1_idx, i, r2_idx, j, dem_seg


def _apply_or_opt(
    routes: Routes,
    route_demands: Demands,
    r1_idx: int,
    i: int,
    r2_idx: int,
    j: int,
    dem_seg: int,
    seg_size: int = 2,
) -> None:
    """
    Aplica o movimento Or-Opt in-place realocando o segmento de ``seg_size``
    clientes de route1[i:i+seg_size] para a posição j de route2.
    """
    seg = routes[r1_idx][i:i + seg_size]

    # Insere em r2 ANTES de apagar de r1 para preservar r2_idx válido
    routes[r2_idx][j:j] = seg
    route_demands[r2_idx] += dem_seg

    del routes[r1_idx][i:i + seg_size]
    route_demands[r1_idx] -= dem_seg

    # Remove rota se ficou vazia (n1 == seg_size)
    if not routes[r1_idx]:
        routes.pop(r1_idx)
        route_demands.pop(r1_idx)


# ---------------------------------------------------------------------------
# Motor principal do SA
# ---------------------------------------------------------------------------

def run_simulated_annealing(
    solution: Solution,
    T_initial: Optional[float] = None,
    T_final: float = 0.1,
    cooling_rate: float = 0.996,
    alpha_min: Optional[float] = None,
    alpha_max: Optional[float] = None,
    beta_min: Optional[float] = None,
    beta_max: Optional[float] = None,
    markov_factor: Optional[int] = None,
    time_limit: Optional[float] = None,
    seed: Optional[int] = None,
    auto_tune: bool = True,
) -> Solution:
    """
    Executa o Simulated Annealing para o CVRP a partir de uma solução inicial.

    Esquema de resfriamento geométrico
    -----------------------------------
    A temperatura decresce após cada cadeia de Markov completa::

        T ← T × cooling_rate

    O comprimento da cadeia de Markov (loop interno) escala com a dimensão
    do problema elevada a 1.5, garantindo exploração suficiente em instâncias
    grandes::

        markov_length = markov_factor × problem.dimension ** 1.5

    Função objetivo penalizada
    --------------------------
    Para permitir escapar de ótimos locais via exploração infeasível::

        f(s) = Custo_Total
               + α · Σ_r max(0, demand_r − Q)
               + β · max(0, |rotas| − k)

    Critério de aceitação de Metropolis
    ------------------------------------
    Um movimento com variação ``Δ`` é aceito se:

    * ``Δ ≤ 0``  (melhoria ou neutro), ou
    * com probabilidade ``exp(−Δ / T)``  (piora).

    Rastreamento da melhor solução viável
    --------------------------------------
    A melhor solução **viável** encontrada durante toda a busca é guardada
    e retornada.  Se nenhuma solução viável for encontrada (raro, pois a
    solução inicial de C&W é sempre viável), retorna o estado corrente.

    Performance
    -----------
    * Evita ``copy.deepcopy`` no laço interno: copia rotas com
      ``[r[:] for r in routes]`` apenas ao salvar a melhor solução.
    * Deltas de custo, overload e veículos são mantidos incrementalmente
      (aritmética inteira exata, sem deriva).
    * Movimentos inaplicáveis (ex.: 2-Opt em rota com 1 cliente) retornam
      ``None`` e a iteração é simplesmente descartada.

    Parameters
    ----------
    solution : Solution
        Solução inicial (tipicamente produzida por Clarke & Wright).
        **Não é modificada**; o SA trabalha sobre uma cópia interna.
    T_initial : float, optional
        Temperatura inicial.  Se ``None``, é calculada automaticamente como
        ``10 % do custo da solução inicial`` (heurística de escala).
    T_final : float, optional
        Temperatura de parada.  Por omissão ``0.1``.
    cooling_rate : float, optional
        Taxa de resfriamento geométrico ``0 < cooling_rate < 1``.
        Por omissão ``0.995``.
    alpha_min : float, optional
        Coeficiente de penalidade mínimo (início do resfriamento, T alta).
        Valor baixo permite exploração de regiões infeasíveis.  Por omissão ``10.0``.
    alpha_max : float, optional
        Coeficiente de penalidade máximo (fim do resfriamento, T baixa).
        Valor alto força convergência para soluções feasíveis.  Por omissão ``200.0``.
        ``alpha(T) = alpha_max*(1 - T/T_initial) + alpha_min*(T/T_initial)``
    beta_min : float, optional
        Penalidade por veículo extra na fase fria (T baixa).  Valor menor
        remove a barreira e deixa o SA refinar o custo de roteamento.
        Por omissão ``200.0``.
    beta_max : float, optional
        Penalidade por veículo extra na fase quente (T alta).  Valor alto
        força a eliminação de veículos enquanto a temperatura ainda permite
        aceitar pioras de custo.  Por omissão ``2000.0``.

        ``beta(T) = beta_max*(T/T_initial) + beta_min*(1 - T/T_initial)``
    markov_factor : int, optional
        Multiplicador para o comprimento da cadeia de Markov.
        ``markov_length = markov_factor × dimension ** 1.5``.
        Por omissão ``10``.
    time_limit : float, optional
        Limite de tempo em segundos.  Se ``None``, o SA roda até ``T < T_final``
        (comportamento legado).  Recomendado: ``problem.dimension`` segundos
        para alinhar com a métrica DIMACS (primal integral).
    seed : int, optional
        Semente para o gerador de números aleatórios (reprodutibilidade).

    Returns
    -------
    Solution
        Melhor solução viável encontrada durante a busca.  Se nenhuma
        solução viável for atingida, retorna o estado corrente (infeasível).
    """
    if seed is not None:
        random.seed(seed)

    problem = solution.problem
    k: int = (
        problem.min_vehicles
        if problem.min_vehicles is not None
        else len(solution.routes)
    )

    # ── Cópia de trabalho (não modifica a solução original) ─────────────────
    routes: Routes   = [r[:] for r in solution.routes]
    route_demands: Demands = solution.route_demands[:]

    # ── Estado incremental (todos inteiros → sem deriva) ─────────────────────
    current_cost:     int = get_total_cost(routes, problem)
    current_overload: int = _compute_overload(route_demands, problem.capacity)
    current_extra:    int = _compute_extra_vehicles(len(routes), k)

    # ── Temperatura inicial auto-calculada ───────────────────────────────────
    if T_initial is None:
        T_initial = max(1.0, current_cost * 0.10)

    # ── Auto-tuning: calibrar penalidades baseado na instância ────────────────
    # Sem amostragem cara — usa heurísticas baseadas em N e tamanho da instância
    if auto_tune:
        N = problem.dimension
        
        # alpha_min/max: controla transição exploração → intensificação
        # Heurística: instâncias maiores precisam de penalidades maiores (evita infeasibilidade)
        if alpha_min is None:
            alpha_min = max(30.0, 60.0 * (N / 100.0) ** 0.3)  # aumenta com N
        if alpha_max is None:
            alpha_max = max(100.0, 250.0 * (N / 100.0) ** 0.4)
        
        # beta_min/max: penalidade de veículos
        # Heurística: maiores para instâncias com k alto (múltiplos veículos crítico)
        if beta_min is None:
            beta_min = max(100.0, 250.0 * (k / 10.0) ** 0.5)
        if beta_max is None:
            beta_max = max(1000.0, 3000.0 * (k / 10.0) ** 0.6)
    else:
        # Usar defaults clássicos se auto_tune=False
        if alpha_min is None:
            alpha_min = 60.0
        if alpha_max is None:
            alpha_max = 200.0
        if beta_min is None:
            beta_min = 200.0
        if beta_max is None:
            beta_max = 2000.0

    # ── Melhor solução viável vista até agora ────────────────────────────────
    best_feasible_cost: float = float("inf")
    best_routes:   Optional[Routes]  = None
    best_demands:  Optional[Demands] = None

    if current_overload == 0 and current_extra == 0:
        best_feasible_cost = current_cost
        best_routes  = [r[:] for r in routes]
        best_demands = route_demands[:]

        # ── Early stop: solução inicial já é ótima ────────────────────────
        if problem.optimal_value is not None and best_feasible_cost <= problem.optimal_value:
            result_sol = Solution(problem)
            result_sol.routes        = best_routes
            result_sol.route_demands = best_demands
            return result_sol

    # ── Parâmetros do laço ───────────────────────────────────────────────────
    T: float = T_initial
    N: int = problem.dimension
    if markov_factor is not None:
        _mf = markov_factor
    else:
        # Fórmula calibrada pelo DIMACS budget (1 s/nó):
        #   budget = n_levels × mf × N^1.5 × t_move
        #   N s = 1900 × mf × N^1.5 × 3µs  →  mf ≈ 175/√N
        # Garante que o schedule completa dentro do budget para qualquer N,
        # permitindo que a fase fria (baixa T) seja sempre atingida.
        _mf = max(15, int(175 / N ** 0.5))
    markov_length: int = int(_mf * (N ** 1.5))

    # ── Estruturas auxiliares cacheadas (evitam recriação a cada iteração) ───
    # eligible: índices das rotas com >= 2 clientes (para 2-Opt e Or-Opt)
    eligible: List[int] = [idx for idx, r in enumerate(routes) if len(r) >= 2]

    # ── Cronômetro e orçamento de tempo (DIMACS: 1 s por nó) ────────────────
    t_start: float = time.time()
    if time_limit is None:
        time_limit = float(problem.dimension)

    # ── Laço principal (cadeia de Markov por nível de temperatura) ──────────────
    found_optimal: bool = False
    while T > T_final:
        if time.time() - t_start >= time_limit or found_optimal:
            break

        # ── Alpha adaptativo: baixo no início (exploração), alto no fim (intensificação)
        t_frac = T / T_initial          # 1.0 → 0.0 ao longo do resfriamento
        alpha  = alpha_max * (1.0 - t_frac) + alpha_min * t_frac
        # ── Beta adaptativo: alto no início (força elimin. de veículos), baixo no fim
        beta   = beta_max  * t_frac      + beta_min  * (1.0 - t_frac)
        inv_T  = 1.0 / T               # precomputado: evita divisão por T em cada iteração

        for _ in range(markov_length):

            move_id = random.choice(_MOVE_WEIGHTS)

            # ── Avaliação do delta — retorna (dc, do, de, ...args) ─────────
            # Ordem: mais frequente primeiro (2-OPT 40%, SHIFT 30%, SWAP 15%, ...)
            if move_id == _MOVE_2OPT:
                result = _delta_2opt(routes, problem, eligible)
                if result is None:
                    continue
                dc, do, de, r_idx, i, j = result

            elif move_id == _MOVE_SHIFT:
                result = _delta_shift(routes, route_demands, problem, k)
                if result is None:
                    continue
                dc, do, de, r1_idx, i, r2_idx, j = result

            elif move_id == _MOVE_SWAP:
                result = _delta_swap(routes, route_demands, problem)
                if result is None:
                    continue
                dc, do, de, r1_idx, i, r2_idx, j = result

            elif move_id == _MOVE_2OPT_STAR:
                result = _delta_2opt_star(routes, route_demands, problem)
                if result is None:
                    continue
                dc, do, de, r1_idx, cut_i, r2_idx, cut_j, suf_dem1, suf_dem2 = result

            elif move_id == _MOVE_OR_OPT_2:
                result = _delta_or_opt(routes, route_demands, problem, k, eligible, seg_size=2)
                if result is None:
                    continue
                dc, do, de, r1_idx, i, r2_idx, j, dem_seg = result

            else:  # _MOVE_OR_OPT_3
                result = _delta_or_opt(routes, route_demands, problem, k, eligible, seg_size=3)
                if result is None:
                    continue
                dc, do, de, r1_idx, i, r2_idx, j, dem_seg = result

            # ── Critério de Metropolis ────────────────────────────────────
            delta_total = dc + alpha * do + beta * de
            if delta_total > 0.0:
                if random.random() >= math.exp(-delta_total * inv_T):  # inv_T = 1/T
                    continue  # rejeita

            # ── Aplicação do movimento in-place ───────────────────────────
            n_routes_before = len(routes)
            if move_id == _MOVE_SHIFT:
                _apply_shift(routes, route_demands, problem.demands, r1_idx, i, r2_idx, j)
            elif move_id == _MOVE_SWAP:
                _apply_swap(routes, route_demands, problem.demands, r1_idx, i, r2_idx, j)
            elif move_id == _MOVE_2OPT:
                _apply_2opt(routes, r_idx, i, j)
            elif move_id == _MOVE_OR_OPT_2:
                _apply_or_opt(routes, route_demands, r1_idx, i, r2_idx, j, dem_seg, seg_size=2)
            elif move_id == _MOVE_OR_OPT_3:
                _apply_or_opt(routes, route_demands, r1_idx, i, r2_idx, j, dem_seg, seg_size=3)
            else:
                _apply_2opt_star(
                    routes, route_demands,
                    r1_idx, cut_i, r2_idx, cut_j, suf_dem1, suf_dem2,
                )

            # ── Atualização incremental O(1) — sem loops de soma ──────────
            current_cost     += dc
            current_overload += do
            current_extra    += de

            # ── Manutenção de eligible após move aceito ───────────────────
            if move_id in (_MOVE_SHIFT, _MOVE_OR_OPT_2, _MOVE_OR_OPT_3):
                if len(routes) < n_routes_before:  # rota removida → rebuild completo
                    eligible = [idx for idx, r in enumerate(routes) if len(r) >= 2]
                elif len(routes[r1_idx]) < 2 or len(routes[r2_idx]) < 2:
                    eligible = [idx for idx, r in enumerate(routes) if len(r) >= 2]
            elif move_id == _MOVE_2OPT_STAR:
                if len(routes[r1_idx]) < 2 or len(routes[r2_idx]) < 2:
                    eligible = [idx for idx, r in enumerate(routes) if len(r) >= 2]

            # ── Rastreamento atômico da melhor solução viável ─────────────
            if (
                current_overload == 0
                and current_extra == 0
                and current_cost < best_feasible_cost
            ):
                best_feasible_cost = current_cost
                best_routes  = [r[:] for r in routes]
                best_demands = route_demands[:]

                # ── Early stop atômico: ótimo global encontrado ───────────
                if (
                    problem.optimal_value is not None
                    and best_feasible_cost <= problem.optimal_value
                ):
                    found_optimal = True
                    break  # sai do for imediatamente

        # ── Resfriamento geométrico ────────────────────────────────────
        if found_optimal:
            break
        T *= cooling_rate

    # ── Construção da solução de retorno ─────────────────────────────────────
    result_sol = Solution(problem)
    if best_routes is not None:
        result_sol.routes        = best_routes
        result_sol.route_demands = best_demands
    else:
        # Fallback: retorna estado atual (infeasível)
        result_sol.routes        = [r[:] for r in routes]
        result_sol.route_demands = route_demands[:]

    # ── Garantir viabilidade: consolidar se necessário ───────────────────────
    if not result_sol.is_feasible() and problem.min_vehicles is not None:
        from algorithms.constructive.construction import ensure_feasible_routes
        result_sol = ensure_feasible_routes(result_sol, problem)

    return result_sol


