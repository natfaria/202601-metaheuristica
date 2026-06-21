"""Motor de Iterated Local Search (ILS) para o CVRP."""

# ─── Análise de Perturbação ───────────────────────────────────────────────────
#
# Candidatos avaliados:
#   (a) 1 Double-Bridge fixo
#   (b) k Double-Bridges consecutivos (como o shaking do VNS)
#   (c) Alternância de DB com trocas aleatórias de clientes entre rotas
#
# Raciocínio:
#   O run_vnd tem custo O(N²·R) por convergência. Com budget = N segundos,
#   cada chamada ao VND custa aprox. 0.05–0.2 s para N=32 e 0.5–2 s para N=100.
#   A perturbação precisa ser forte o suficiente para escapar do ótimo local atual,
#   mas fraca o suficiente para que o VND consiga reconstruir uma boa solução
#   sem desperdiçar o budget inteiro na recuperação.
#
#   - k ≥ 3 Double-Bridges sequenciais reambolam o Giant Tour tão profundamente
#     que o VND passa a maior parte do tempo apenas tentando recuperar a viabilidade
#     estrutural — custo inaceitável em tempo estrito.
#   - DECISÃO: perturbação adaptativa com k ∈ {1, 2}.
#       * k=1 (padrão): perturbação mínima, VND recupera rápido — mais iterações/s.
#       * k=2 (após estagnação): tenta escapar de bacias de atração mais profundas.
#       * k reseta para 1 após qualquer melhoria no best_global.
#   Esta escala cobre os dois extremos de perturbação sem os parâmetros extras do VNS.
#
# ─── Análise de Critério de Aceitação ────────────────────────────────────────
#
# Candidatos avaliados:
#   (a) Guloso (Better-Walk): aceita apenas se new_cost < incumbent_cost
#   (b) Threshold Accepting (TA): aceita se new_cost ≤ incumbent_cost × (1 + θ)
#   (c) Metropolis/SA embutido: aceita pioras com prob. exp(−Δ/T)
#
# Raciocínio:
#   - Guloso + k=1 DB = essencialmente o VNS em modo diferente.
#     Estagna muito cedo: perturbação mínima não produz soluções melhores
#     diretamente, desperdiçando o budget restante em perturbações inúteis.
#
#   - SA embutido: poderoso, mas exige calibração de T0 e α dentro do loop do ILS.
#     T0 depende da escala do custo da instância, que varia de 104 (N=32) a 10⁶
#     (N=200). Sem calibração automática bem feita, o SA ou aceita tudo (T0 alto
#     demais) ou se comporta como guloso (T0 baixo demais). Complexidade injustificada.
#
#   - Threshold Accepting (TA): aceita se new_cost ≤ incumbent.cost × (1 + θ(t)).
#     * θ é expresso como fração do custo incumbente, tornando-o auto-escalado.
#     * θ_max = 2% → empírico em benchmarks CVRPLIB A/B; aceita pioras moderadas.
#     * θ decai linearmente até 0% no último CONVERGENCE_FRAC do budget:
#       fase final é puramente gulosa, garantindo convergência antes do timeout.
#     * Parâmetro único, intuitivo, sem dependência da escala do custo.
#   - DECISÃO: Threshold Accepting com θ adaptativo ao tempo restante.
#
# ─── Mecanismo de Restart ─────────────────────────────────────────────────────
#
# O TA com θ > 0 permite que o incumbent se afaste do best_global (passeio
# aleatório no espaço de ótimos locais). Se o incumbent piorar demais, o VND
# não consegue mais recuperar soluções de qualidade, desperdiçando iterações.
#
# Mecanismo: se o incumbent não melhorar o best_global por `stagnation_limit`
# iterações consecutivas, resetamos o incumbent para best_global e subimos k para 2.
# Isso reinicia a busca a partir da melhor região conhecida com perturbação
# ligeiramente mais forte, sem perder o histórico do best_global.
#
# stagnation_limit = max(10, N // 5) — escala linearmente com a dimensão;
# instâncias maiores têm vizinhança mais rica e precisam de mais iterações antes
# de declarar estagnação.

from __future__ import annotations

import copy
import time
from typing import Optional

import numpy as np

from local_search.local_search import run_2opt, run_shift, run_or_opt, run_2opt_star, run_swap
from core.parser import ProblemInstance
from operators.perturbation import double_bridge
from core.solution import Solution


# ─── Constantes de projeto ────────────────────────────────────────────────────

_THETA_MAX        = 0.02   # Threshold máximo: aceita até 2% de piora relativa
_CONVERGENCE_FRAC = 0.20   # Último 20% do budget: θ → 0 (fase gulosa final)


# ---------------------------------------------------------------------------
# VND — Variable Neighborhood Descent (replicado localmente para encapsulamento)
# ---------------------------------------------------------------------------

def _vnd(sol: Solution) -> Solution:
    """
    Aplica VND à solução até convergência total entre todas as vizinhanças.

    Sequência N1→N2→N3→N4; melhoria em Nl reinicia imediatamente para N1.
    Early stopping caso o ótimo conhecido seja atingido.

    Parameters
    ----------
    sol : Solution
        Solução a refinar. Os operadores modificam in-place.

    Returns
    -------
    Solution
        Mesma instância após convergência completa.
    """
    operators = [run_2opt, run_shift, run_or_opt, run_2opt_star]
    optimal   = sol.problem.optimal_value
    l = 0
    while l < len(operators):
        cost_before = sol.total_cost
        sol = operators[l](sol)
        if optimal is not None and sol.total_cost <= optimal:
            return sol
        if sol.total_cost < cost_before:
            l = 0
        else:
            l += 1
    return sol


def _penalized_cost(sol: Solution) -> float:
    """
    Retorna custo total com penalidade por rotas extras.

    Isso garante que o critério de aceitação do ILS penalize soluções com
    ``len(routes) > problem.min_vehicles`` de forma consistente.
    """
    extra = sol.extra_vehicles()
    if extra == 0:
        return float(sol.total_cost)
    avg = sol.total_cost / len(sol.routes)
    return sol.total_cost + 2.0 * avg * extra


# ---------------------------------------------------------------------------
# Perturbação — k Double-Bridges consecutivos
# ---------------------------------------------------------------------------

def _perturb(sol: Solution, k: int, rng: np.random.Generator) -> Solution:
    """
    Aplica k perturbações Double-Bridge consecutivas sobre ``sol``.

    Parameters
    ----------
    sol : Solution
        Solução base (não modificada).
    k : int
        Número de Double-Bridges a aplicar (tipicamente 1 ou 2).
    rng : np.random.Generator
        Gerador de números aleatórios.

    Returns
    -------
    Solution
        Nova solução perturbada, ainda não refinada.
    """
    current = sol
    problem = sol.problem
    for _ in range(k):
        current = double_bridge(current, problem, rng)
    return current


# ---------------------------------------------------------------------------
# Motor principal — run_ils
# ---------------------------------------------------------------------------

def run_ils(
    sol_inicial: Solution,
    time_limit:  Optional[float] = None,
    seed:        Optional[int]   = None,
) -> Solution:
    """
    Executa o Iterated Local Search (ILS) com Threshold Accepting sobre ``sol_inicial``.

    O ILS difere do VNS na forma como explora o espaço de ótimos locais:
    em vez de sempre reiniciar a perturbação a partir do best_global, mantém
    um ``incumbent`` que pode aceitar pioras controladas (θ ≤ 2%), permitindo
    cruzar barreiras entre bacias de atração sem a necessidade de perturbações
    cada vez maiores.

    Parameters
    ----------
    sol_inicial : Solution
        Solução de partida (tipicamente Clarke & Wright). Não é modificada.
    time_limit : float, optional
        Budget em segundos. Padrão: ``problem.dimension`` (DIMACS: 1 s/nó).
    seed : int, optional
        Semente para reprodutibilidade. ``None`` → não-determinístico.

    Returns
    -------
    Solution
        Melhor solução encontrada dentro do budget.

    Algoritmo
    ---------
    1. VND(sol_inicial) → ``incumbent = best_global``.
    2. Loop temporal (enquanto elapsed < time_limit):
       a. Perturbação: k Double-Bridges sobre ``incumbent`` → ``candidate_raw``.
       b. VND(candidate_raw) → ``candidate``.
       c. Threshold Accepting:
          - θ(t) = θ_max × fração_linear_do_tempo_restante (0 no último 20%).
          - Aceitar se candidate.cost ≤ incumbent.cost × (1 + θ(t)).
          - Se aceito: incumbent = candidate; stagnation_count = 0.
          - Se candidate melhora best_global: best_global = candidate; k = 1.
       d. Se não aceito: stagnation_count += 1.
       e. Restart: se stagnation_count ≥ stagnation_limit:
          - incumbent = best_global; k = 2; stagnation_count = 0.
    3. Retorna ``best_global``.

    Parâmetros internos
    -------------------
    * θ_max = 2% → controla abertura do critério de aceitação.
    * Fase gulosa final = 20% do budget → garante convergência.
    * stagnation_limit = max(10, N // 5) → escala com a dimensão.
    * k adaptativo ∈ {1, 2} → perturbação mínima por padrão,
      levemente mais forte após estagnação completa.
    """
    problem = sol_inicial.problem
    rng     = np.random.default_rng(seed)

    if time_limit is None:
        time_limit = float(problem.dimension)   # DIMACS: 1 s/nó

    # Número de iterações sem melhoria no incumbent antes de reiniciar
    stagnation_limit = max(10, problem.dimension // 5)

    # ── Fase 1: polir solução inicial ────────────────────────────────────────
    incumbent   = _vnd(copy.deepcopy(sol_inicial))
    best_global = incumbent
    best_feasible_global: Optional[Solution] = (
        incumbent if incumbent.is_feasible() else None
    )

    # Early stopping: ótimo já atingido
    optimal = problem.optimal_value
    if best_feasible_global is not None and optimal is not None and best_feasible_global.total_cost <= optimal:
        return best_feasible_global

    t_start         = time.time()
    stagnation_count = 0
    k               = 1     # força de perturbação: 1 ou 2 Double-Bridges

    # ── Fase 2: loop principal ILS ───────────────────────────────────────────
    while True:
        elapsed   = time.time() - t_start
        remaining = time_limit - elapsed
        if remaining <= 0:
            break

        # ── θ adaptativo ─────────────────────────────────────────────────────
        # Nos últimos CONVERGENCE_FRAC do budget, θ → 0 (fase gulosa final).
        # No restante, θ varia linearmente entre θ_max e 0.
        convergence_window = _CONVERGENCE_FRAC * time_limit
        if remaining <= convergence_window:
            theta = 0.0
        else:
            # Fração do tempo ainda "aberto" (antes da janela gulosa final)
            open_remaining = remaining - convergence_window
            open_total     = time_limit - convergence_window
            theta = _THETA_MAX * (open_remaining / open_total)

        # ── Perturbação ───────────────────────────────────────────────────────
        candidate_raw = _perturb(incumbent, k, rng)

        # ── Polimento Pós-Perturbação com Filtro ──────────────────────────────
        # Fase 1: Polimento "leve" (2-Opt + Shift apenas)
        candidate = copy.deepcopy(candidate_raw)
        candidate = run_2opt(candidate, max_passes=1)
        candidate = run_shift(candidate)
        
        # Fase 2: Filtro de decisão
        # Se o polimento leve ficou dentro de 5% do best_global, aplica VND completo
        light_polish_cost = candidate.total_cost
        threshold_vnd = best_global.total_cost * 1.05
        
        if light_polish_cost <= threshold_vnd:
            # Polimento completo: adiciona Swap + Or-Opt
            candidate = run_swap(candidate)
            candidate = run_or_opt(candidate)
        
        # else: mantém apenas o polimento leve (candidate já está 2-Opt + Shift)

        if candidate.is_feasible():
            if best_feasible_global is None or candidate.total_cost < best_feasible_global.total_cost:
                best_feasible_global = candidate
                if optimal is not None and best_feasible_global.total_cost <= optimal:
                    break

        # ── Critério de Aceitação (Threshold Accepting) ───────────────────────
        threshold_cost = _penalized_cost(incumbent) * (1.0 + theta)
        accepted = _penalized_cost(candidate) <= threshold_cost

        if accepted:
            incumbent        = candidate
            stagnation_count = 0

            # Atualiza best_global se houve melhoria real
            if candidate.total_cost < best_global.total_cost:
                best_global = candidate
                k = 1   # melhoria global: volta à perturbação mínima

                # Early stopping: ótimo conhecido atingido
                if optimal is not None and best_global.total_cost <= optimal:
                    break
        else:
            stagnation_count += 1

        # ── Restart por estagnação ─────────────────────────────────────────────
        # O incumbent percorreu stagnation_limit passos sem melhora.
        # Reseta para best_global com perturbação ligeiramente mais forte (k=2).
        if stagnation_count >= stagnation_limit:
            incumbent        = best_global
            k                = 2
            stagnation_count = 0

    # ── Garantir viabilidade: consolidar se necessário ───────────────────────
    result_sol = best_feasible_global if best_feasible_global is not None else best_global
    if not result_sol.is_feasible() and problem.min_vehicles is not None:
        from algorithms.constructive.construction import ensure_feasible_routes
        result_sol = ensure_feasible_routes(result_sol, problem)

    return result_sol
