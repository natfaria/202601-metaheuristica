"""
BRKGA – Biased Random-Key Genetic Algorithm para o CVRP.

Referências
-----------
* Gonçalves & Resende (2011) – Biased random-key genetic algorithms for
  combinatorial optimization. J. Heuristics 17(5):487–525.
* Vidal et al. (2022) – Hybrid genetic search for the CVRP: Open-source
  implementation and SWAP* neighborhood. Computers & OR 140:105643.
* Nazari et al. práticas de implementação de BRKGA para roteamento:
  população ≥ 5·N, elite ≤ 25 %, mutantes ~10-15 %, p_elite ≈ 0.70.

Representação
-------------
Cada indivíduo é um array NumPy de floats em [0, 1) de tamanho (N-1),
onde N = problem.dimension. O índice i do array representa o cliente i+1.
O argsort do array define o Giant Tour (sequência de clientes por visita).

Decodificador
-------------
Giant Tour → Split de Prins (2004) com pedágio por rota.
Idêntico ao decode_chromosome do GA, mas aplicado em random keys.

Dinâmica
--------
Cada geração:
  1. Avalia toda a população (decode + Split).
  2. Ordena por fitness crescente.
  3. Elite (p_elite × pop_size) é mantida intacta.
  4. Local search leve (shift + 2-opt/1 passe) aplicada APENAS na elite.
  5. Mutantes (p_mutant × pop_size) = random keys puros.
  6. Filhos = crossover uniforme parametrizado entre (elite, não-elite):
     gene_filho[i] = elite[i] se rand < p_inherit_elite, senão não-elite[i].

Integração Memética
-------------------
Busca local aplicada apenas nos indivíduos que comporão a elite, evitando
o gargalo de aplicar LS em toda a população a cada geração.
"""
from __future__ import annotations

import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

import time
from typing import List, Optional, Tuple

import numpy as np

from decoders import (
    random_keys_to_tour,
    giant_tour_to_solution,
    solution_to_keys,
)
from genetic_ops import uniform_crossover
from local_search import run_2opt, run_shift, run_2opt_star, run_swap, run_or_opt
from objective import get_total_cost
from parser import ProblemInstance
from perturbation import double_bridge
from solution import Solution
from utils import is_optimal_reached

# ---------------------------------------------------------------------------
# Tipos auxiliares
# ---------------------------------------------------------------------------
Individual = np.ndarray   # shape (n_clients,), dtype float64, valores em [0, 1)
Population = List[Individual]


# ---------------------------------------------------------------------------
# Decodificador interno: random keys → Solution
# ---------------------------------------------------------------------------

def _decode(keys: Individual, problem: ProblemInstance) -> Solution:
    """Converte random-keys em Solution via Giant Tour + Split de Prins."""
    return giant_tour_to_solution(random_keys_to_tour(keys), problem)


# ---------------------------------------------------------------------------
# Fitness penalizado
# ---------------------------------------------------------------------------

def _fitness(sol: Solution) -> float:
    """
    fitness = custo_total + α·avg_route_cost·n_rotas_extras

    Penalidade adaptativa (α=2): permite que soluções com k+1 rotas de boa
    qualidade permaneçam competitivas, mantendo diversidade na população.
    """
    problem = sol.problem
    k = problem.max_vehicles or 0
    cost = get_total_cost(sol.routes, problem)
    n_extra = max(0, len(sol.routes) - k)
    if n_extra > 0:
        avg = cost / len(sol.routes)
        return cost + 2.0 * avg * n_extra
    return float(cost)


# ---------------------------------------------------------------------------
# Aliases — double_bridge vem de perturbation.py (importado acima)
# ---------------------------------------------------------------------------
_double_bridge = double_bridge


# ---------------------------------------------------------------------------
# Busca local leve (elites)
# ---------------------------------------------------------------------------

def _local_search_elite(sol: Solution) -> Tuple[Solution, float]:
    """
    Shift + 2-Opt com 1 passe aplicado à solução.
    Retorna (solução_refinada, fitness).
    """
    sol = run_shift(sol)
    sol = run_2opt(sol, max_passes=1)
    return sol, _fitness(sol)


# ---------------------------------------------------------------------------
# Motor principal
# ---------------------------------------------------------------------------

def run_brkga(
    problem: ProblemInstance,
    sol_inicial: Optional[Solution] = None,
    pop_size: Optional[int] = None,
    p_elite: float = 0.20,
    p_mutant: float = 0.15,
    p_inherit_elite: float = 0.70,
    time_limit: Optional[float] = None,
    seed: Optional[int] = None,
) -> Solution:
    """
    Executa o BRKGA para o CVRP em duas fases:

    **Fase 1 – Evolução pura (75% do budget):**
    Sem busca local no laço. Pop grande → muitas gerações → diversidade.
    Apenas decode + Split + fitness a cada geração. O crossover BRKGA
    acumula boas sub-sequências do Giant Tour ao longo das gerações.

    **Fase 2 – LS agressiva (25% do budget):**
    Aplica shift → swap → 2-opt → 2-opt* nos melhores indivíduos da
    população final. Múltiplos candidatos são polidos para escapar de
    diferentes ótimos locais.

    Esta divisão é alinhada com a literatura (Linfati et al. 2022; Vidal 2022):
    para CVRP em Python, LS domina o tempo de CPU, então é mais eficiente
    concentrá-la ao final sobre as melhores soluções encontradas pela evolução.

    Parameters
    ----------
    problem : ProblemInstance
        Instância do CVRP.
    sol_inicial : Solution, optional
        Solução de seeding (Clarke & Wright). Se None, usa permutação aleatória.
    pop_size : int, optional
        Tamanho da população. Se None, calibrado como min(150, max(40, 5·N)).
    p_elite : float
        Fração da população mantida como elite (default 0.20).
    p_mutant : float
        Fração da nova população composta por mutantes (default 0.15).
    p_inherit_elite : float
        Probabilidade de herdar gene do pai elite no crossover (default 0.70).
    seed : int, optional
        Semente RNG para reprodutibilidade.

    Returns
    -------
    Solution
        Melhor solução viável encontrada dentro do budget de tempo (N segundos).
    """
    t_start = time.time()
    if time_limit is None:
        time_limit = float(problem.dimension*3)  # DIMACS: 1 s por nó

    rng = np.random.default_rng(seed)
    n_clients = problem.dimension - 1

    # ── Divisão do budget: 75% evolução, 25% LS final ───────────────────────
    # Para N≤40, reserva pelo menos 8s para LS; para N grandes, 25% é suficiente.
    budget_ls   = max(8.0, time_limit * 0.25)
    budget_evol = time_limit - budget_ls

    # ── Calibração da população ──────────────────────────────────────────────
    # Sem LS no loop, decode é rápido (O(N²) Python ≈ 0.5ms para N=32).
    # Pop grande → mais diversidade → evolução mais eficaz.
    if pop_size is None:
        pop_size = min(150, max(40, 5 * n_clients))

    n_elite     = max(2, int(p_elite  * pop_size))
    n_mutant    = max(1, int(p_mutant * pop_size))
    n_crossover = pop_size - n_elite - n_mutant

    # Estagnação: reinicia não-elite após N//3 gerações sem melhoria
    stagnation_limit = max(8, n_clients // 3)
    stagnation_count = 0

    # ── Inicialização da população ──────────────────────────────────────────
    population: Population = []

    if sol_inicial is not None:
        # Indivíduo 0: seeding com C&W via codificação Lamarckiana
        population.append(solution_to_keys(sol_inicial, n_clients, rng))
    else:
        population.append(rng.random(n_clients))

    # Demais: random keys puros
    for _ in range(pop_size - 1):
        population.append(rng.random(n_clients))

    # ── Melhor solução global (inicializada com C&W se disponível) ───────────
    best_sol: Optional[Solution] = sol_inicial
    best_fit: float = _fitness(sol_inicial) if sol_inicial is not None else float("inf")
    best_feasible_sol: Optional[Solution] = (
        sol_inicial if sol_inicial is not None and sol_inicial.is_feasible() else None
    )
    best_feasible_cost: float = (
        get_total_cost(sol_inicial.routes, problem)
        if best_feasible_sol is not None
        else float("inf")
    )
    _prev_best_fit = best_fit

    # ── Fase 1: Evolução pura com saída antecipada ───────────────────────────
    # Saída antecipada baseada em tempo: sai quando `best_fit` não melhora por
    # `phase1_stagnation` segundos seguidos. Isso escala naturalmente com N:
    #   • N≤40 converge em ~2-4s → phase1_stagnation ≈ 5s → Phase 1 dura ~5-7s
    #   • N=60 → phase1_stagnation ≈ 7s → Phase 1 dura mais antes de convergir
    #   • N=80 → phase1_stagnation ≈ 10s → Phase 1 explora mais o espaço de keys
    # Instâncias que continuam melhorando renovam o relógio e usam mais do budget.
    phase1_stagnation = max(5.0, n_clients * 0.12)  # mínimo 5s, ~0.12s por cliente
    last_improve_t1   = time.time()

    while time.time() - t_start < budget_evol:

        # Decodifica e avalia toda a população (sem LS)
        fitnesses: List[float] = []
        for ind in population:
            sol = _decode(ind, problem)
            fitnesses.append(_fitness(sol))

        # Ordena por fitness crescente
        order = sorted(range(pop_size), key=lambda i: fitnesses[i])
        population = [population[i] for i in order]
        fitnesses  = [fitnesses[i]  for i in order]

        # Rastreia melhor solução (decodifica apenas o melhor indivíduo)
        if fitnesses[0] < best_fit:
            best_fit = fitnesses[0]
            best_sol = _decode(population[0], problem)
            if best_sol.is_feasible():
                sol_cost = get_total_cost(best_sol.routes, problem)
                if sol_cost < best_feasible_cost:
                    best_feasible_cost = sol_cost
                    best_feasible_sol = best_sol
            last_improve_t1 = time.time()   # renova o relógio de estagnação da Fase 1
        
        # Early stopping: ótimo atingido na Fase 1
        if best_feasible_sol is not None and is_optimal_reached(best_feasible_cost, problem):
            break

        # Saída antecipada: se best_fit não melhora por phase1_stagnation segundos,
        # a evolução convergiu → cede budget restante para ILS
        if time.time() - last_improve_t1 > phase1_stagnation:
            break

        # Detecção de estagnação → injeção de diversidade
        if best_fit < _prev_best_fit:
            _prev_best_fit  = best_fit
            stagnation_count = 0
        else:
            stagnation_count += 1

        if stagnation_count >= stagnation_limit:
            # Reinicia não-elite com keys aleatórios; mantém elite intacta
            for i in range(n_elite, pop_size):
                population[i] = rng.random(n_clients)
            stagnation_count = 0        # Construção da nova geração
        new_pop: Population = []

        # Elite intacta
        for i in range(n_elite):
            new_pop.append(population[i].copy())

        # Mutantes: diversidade pura
        for _ in range(n_mutant):
            new_pop.append(rng.random(n_clients))

        # Filhos: crossover uniforme parametrizado (vetorizado)
        elite_arr = population[:n_elite]
        non_elite = population[n_elite:]
        n_ne = len(non_elite)

        e_idxs  = rng.integers(0, n_elite, size=n_crossover)
        ne_idxs = rng.integers(0, n_ne,    size=n_crossover)
        masks   = rng.random((n_crossover, n_clients)) < p_inherit_elite

        for ci in range(n_crossover):
            child = np.where(masks[ci], elite_arr[e_idxs[ci]], non_elite[ne_idxs[ci]])
            new_pop.append(child)

        population = new_pop

    # ── Seleciona o melhor viável encontrado na fase de evolução, se houver ─
    if best_feasible_sol is not None:
        best_sol = best_feasible_sol
        best_fit = _fitness(best_sol)

    # ── Fase 2: ILS com Double-Bridge + LS completa e parada por estagnação ──
    # Estratégia:
    #   1. LS completa (todos os 5 operadores) nos n_elite melhores → seeding.
    #   2. ILS greedy: Double-Bridge → LS completa → aceita se melhor.
    #      Sempre reinicia do melhor global.
    #   3. Parada por estagnação temporal: encerra quando nenhuma melhoria
    #      ocorre por `no_improve_timeout` segundos seguidos — independente
    #      de quantas iterações foram executadas. Isso permite:
    #        • Instâncias fáceis (ótimo alcançado rápido): encerram em fração
    #          do budget_ls, economizando até 60% do tempo da Fase 2.
    #        • Instâncias difíceis (precisam explorar muito): usam o budget
    #          completo sem degradação de qualidade.
    #
    # Todos os 5 operadores são usados em cada LS (inclusive swap):
    #   swap troca 2 clientes individuais entre rotas — move distinto de
    #   shift (1 cliente) e or_opt (blocos 2-3), necessário para escapar
    #   de certos ótimos locais após Double-Bridge.

    n_clients = problem.dimension - 1
    # Timeout de estagnação baseado no tempo RESTANTE real (não no budget pré-calculado):
    # se a Fase 1 saiu cedo, a Fase 2 herda o tempo liberado e explora mais.
    remaining = time_limit - (time.time() - t_start)
    no_improve_timeout = max(2.0, remaining * 0.35)

    def _full_ls(s: Solution) -> Solution:
        s = run_shift(s)
        s = run_or_opt(s)
        s = run_swap(s)
        s = run_2opt(s)
        s = run_2opt_star(s)
        return s

    # Reordena a última geração por fitness e decodifica candidatos
    last_fits = []
    for ind in population:
        sol_tmp = _decode(ind, problem)
        last_fits.append((_fitness(sol_tmp), sol_tmp))
    last_fits.sort(key=lambda x: x[0])

    ils_best_cost = get_total_cost(best_sol.routes, problem) if best_sol else float("inf")
    ils_best_sol  = best_sol

    # Passo 1: seeding — LS completa nos n_elite melhores candidatos
    for _, cand_sol in last_fits[:n_elite]:
        if time.time() - t_start >= time_limit:
            break
        s = _full_ls(cand_sol)
        if s.is_feasible():
            c = get_total_cost(s.routes, problem)
            if c < ils_best_cost:
                ils_best_cost = c
                ils_best_sol  = s

    # Passo 2: ILS greedy — usa o budget inteiro (saída apenas por tempo ou ótimo)
    ils_current    = ils_best_sol
    while time.time() - t_start < time_limit:
        if ils_best_cost == problem.optimal_value:
            break
        s = _double_bridge(ils_current, problem, rng)
        s = _full_ls(s)
        if s.is_feasible():
            c = get_total_cost(s.routes, problem)
            if c < ils_best_cost:
                ils_best_cost  = c
                ils_best_sol   = s
        ils_current = ils_best_sol   # reinicia sempre do melhor global

    best_sol = ils_best_sol

    # ── Fallback: garante retorno de solução viável quando possível ───────
    if best_sol is None or not best_sol.is_feasible():
        for ind in population:
            candidate = _decode(ind, problem)
            if candidate.is_feasible():
                best_sol = candidate
                break
    if best_sol is None or not best_sol.is_feasible():
        best_sol = _decode(population[0], problem)

    return best_sol




class BRKGA:
    """Wrapper de classe para interface uniforme."""
    
    def solve(self, problem, time_limit=None, **kwargs):
        """Resolve o problema usando run_brkga."""
        if time_limit is None:
            time_limit = float(problem.dimension *3)
        return run_brkga(problem, time_limit=time_limit, **kwargs)

