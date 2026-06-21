"""
Motor de Algoritmo Genético Simples para o CVRP.

Representação Giant Tour + decodificador Split + busca local leve (2-Opt).
A população é evoluída via seleção por torneio, crossover (OX ou PMX),
mutação (swap e inversão), elitismo absoluto e early stopping básico.
"""
from __future__ import annotations

import os
import random
from typing import List, Tuple

import time as _time
from operators.decoders import giant_tour_to_solution, solution_to_tour
from operators.genetic_ops import (
    order_crossover,
    generalized_precedence_crossover,
    iterative_partial_crossover,
    edge_assembly_crossover,
    mutate_swap,
    mutate_inversion,
    tournament_select,
)
import numpy as np
from local_search.local_search import run_2opt, run_shift, run_2opt_star, run_or_opt, run_swap
from operators.perturbation import double_bridge
from core.objective import get_route_cost, get_total_cost
from core.parser import ProblemInstance

# Flag de teste A/B: quando GA_LEGACY_LS=1, usa o sorteio cego light/deep antigo
# em vez da Busca Local Hierárquica. Apenas para benchmarking; padrão = hierárquico.
_GA_LEGACY_LS = os.environ.get("GA_LEGACY_LS", "0") == "1"
from core.solution import Solution

# ---------------------------------------------------------------------------
# Tipos auxiliares
# ---------------------------------------------------------------------------
Chromosome = List[int]    # Giant Tour: lista de clientes sem depósito
Population = List[Chromosome]


# ---------------------------------------------------------------------------
# Aliases locais — mantidos para compatibilidade com código externo que
# importa decode_chromosome / solution_to_chromosome diretamente de ga.py
# ---------------------------------------------------------------------------

def decode_chromosome(chrom: Chromosome, problem: ProblemInstance) -> Solution:
    """Alias de decoders.giant_tour_to_solution. Use decoders diretamente em código novo."""
    return giant_tour_to_solution(chrom, problem)


def solution_to_chromosome(solution: Solution) -> Chromosome:
    """Alias de decoders.solution_to_tour. Use decoders diretamente em código novo."""
    return solution_to_tour(solution)


# ---------------------------------------------------------------------------
# Fitness (avaliação penalizada)
# ---------------------------------------------------------------------------

def compute_fitness(solution: Solution, precomputed_cost: int = None) -> float:
    """
    Calcula o fitness de uma solução decodificada.

    ``fitness = custo_total + 5000 * max(0, n_rotas - k)``

    onde ``k = problem.min_vehicles``. Valores menores são melhores.

    Estratégia de avaliação de custo
    ---------------------------------
    No GA, cada cromossomo é completamente decodificado em novas rotas a cada
    geração; não há estado anterior para calcular um delta de arestas (como no
    SA).  A avaliação opera no nível de rota: quando ``precomputed_cost`` é
    fornecido pelos pipelines de avaliação (que já somaram ``get_route_cost``
    rota a rota durante a busca local), o custo é reutilizado diretamente,
    evitando uma segunda iteração completa sobre todas as rotas.

    Parameters
    ----------
    solution : Solution
        Solução já decodificada (e opcionalmente refinada).
    precomputed_cost : int, optional
        Custo total já calculado externamente (soma de ``get_route_cost`` por
        rota). Quando fornecido, evita a reiteração sobre todas as rotas.
        Se ``None``, o custo é calculado com ``get_total_cost``.

    Returns
    -------
    float
        Valor de fitness penalizado.
    """
    k = solution.problem.min_vehicles or 0
    if precomputed_cost is None:
        cost = get_total_cost(solution.routes, solution.problem)
    else:
        cost = precomputed_cost
    n_extra = max(0, len(solution.routes) - k)
    if n_extra > 0:
        # Penalidade adaptativa proporcional ao custo médio de rota.
        # penalty = α × avg_route_cost × n_extra_routes,  α = 2.0
        #
        # Motivação topológica:
        #   - Penalidade flat (5000) cria um abismo: QUALQUER solução com k rotas
        #     bate qualquer solução com k+1 rotas, mesmo que seja muito pior em custo.
        #     O GA foge imediatamente para soluções com k rotas de baixa qualidade.
        #   - Penalidade adaptativa cria um threshold: uma solução com k rotas só
        #     vence se custo_k < custo_{k+1} + α × avg_route_cost_{k+1}.
        #     Soluções ruins com k rotas continuam perdendo para boas soluções com
        #     k+1 rotas, mantendo diversidade genética útil na população.
        #   - α = 2.0: calibrado para que uma solução k+1-rota de boa qualidade
        #     (ex: C&W) seja competitiva contra soluções k-rota medianas.
        #     Margens empíricas: 237–402 acima do ótimo, suficiente para guiar
        #     a busca sem criar abismo. Alinhado com custo marginal real de uma
        #     rota (≈ 2 × arestas do depósito ≈ 1–2 × avg_route_cost).
        avg_route_cost = cost / len(solution.routes)
        penalty = 2.0 * avg_route_cost * n_extra
    else:
        penalty = 0
    return cost + penalty


# Operadores genéticos e seleção são providos por genetic_ops.py (importados acima).
# Aliases locais para compatibilidade com código externo que chama ga.mutate etc.
mutate = mutate_swap
_tournament_select = lambda population, fitnesses, k=3: tournament_select(fitnesses, k)


# ---------------------------------------------------------------------------
# Avaliações meméticas
# ---------------------------------------------------------------------------

def _evaluate_light(chrom: Chromosome, problem: ProblemInstance) -> Tuple[Chromosome, Solution, float]:
    """
    Avaliação leve: decode → 2-Opt → fitness.

    Parameters
    ----------
    chrom : Chromosome
        Cromossomo a avaliar.
    problem : ProblemInstance
        Instância do problema.

    Returns
    -------
    Tuple[Chromosome, Solution, float]
        (cromossomo, solução refinada, fitness).
    """
    # MODIFICADO: Evolução Baldwiana - mantém o cromossomo original, avalia o potencial
    sol = decode_chromosome(chrom, problem)
    sol = run_2opt(sol)
    fit = compute_fitness(sol)
    return chrom, sol, fit


def _evaluate_deep(chrom: Chromosome, problem: ProblemInstance) -> Tuple[Chromosome, Solution, float]:
    """
    Avaliação profunda: decode → shift → 2-Opt → fitness.

    Parameters
    ----------
    chrom : Chromosome
        Cromossomo a avaliar.
    problem : ProblemInstance
        Instância do problema.

    Returns
    -------
    Tuple[Chromosome, Solution, float]
        (cromossomo, solução refinada, fitness).
    """
    # Lamarckiana: shift + 2-opt (1 passe); sobrescreve cromossomo.
    # max_passes=1 reduz ~50% do tempo de 2-opt no loop preservando convergência;
    # or_opt e demais operadores pesados ficam reservados para o polimento da Fase 2.
    sol = decode_chromosome(chrom, problem)
    sol = run_shift(sol)
    sol = run_2opt(sol, max_passes=1)
    new_chrom = solution_to_chromosome(sol)
    fit = compute_fitness(sol)
    return new_chrom, sol, fit


def _evaluate_intensive(chrom: Chromosome, problem: ProblemInstance) -> Tuple[Chromosome, Solution, float]:
    """
    Avaliação intensiva: decode → shift → or-opt → 2-opt → fitness.

    Reservada para os indivíduos mais promissores na Busca Local Hierárquica.
    Aplica a sequência completa de operadores leves+médios (shift, or-opt,
    2-opt) com convergência total, extraindo o máximo de qualidade dos poucos
    candidatos que justificam o custo computacional extra.

    Parameters
    ----------
    chrom : Chromosome
        Cromossomo a avaliar.
    problem : ProblemInstance
        Instância do problema.

    Returns
    -------
    Tuple[Chromosome, Solution, float]
        (cromossomo refinado, solução refinada, fitness).
    """
    # Lamarckiana profunda: shift + or-opt + 2-opt até convergência.
    # Aplicada apenas no top-percentil por fitness (Busca Local Hierárquica),
    # então o custo extra do or-opt é amortizado pelo ganho de qualidade nos
    # candidatos que efetivamente têm chance de melhorar o best.
    sol = decode_chromosome(chrom, problem)
    sol = run_shift(sol)
    sol = run_or_opt(sol)
    sol = run_2opt(sol)
    new_chrom = solution_to_chromosome(sol)
    fit = compute_fitness(sol)
    return new_chrom, sol, fit


# ---------------------------------------------------------------------------
# Algoritmo Genético Principal
# ---------------------------------------------------------------------------

def run_genetic_algorithm(
    problem: ProblemInstance,
    sol_inicial: Solution,
    pop_size: int,
    generations: int,
    mutation_rate: float,
    stagnation_limit: int,
    tournament_size: int = 3,
    seed: int = None,
    max_time: float = 60.0,
    crossover_type: str = "OX",
) -> Tuple[Solution, float, int, int]:
    """
    Executa o Algoritmo Genético com Restart Automático para o CVRP.

    Inicializa população com seeding da solução inicial, evolui via
    seleção por torneio, crossover Order Crossover (OX), mutação (swap + inversão)
    com taxa adaptativa, elitismo absoluto e restart automático em estagnação.

    **Estratégia de Adaptação:**
    - Mutação aumenta conforme estagnação cresce (mutação_efetiva = base * (1 + 0.5 * fração_estagnação))
    - Restart automático: Ao atingir 75% do stagnation_limit, reinicia população mantendo elite
    - Contabiliza número de restarts realizados

    Parameters
    ----------
    problem : ProblemInstance
        Instância do problema.
    sol_inicial : Solution
        Solução inicial para seeding (Clarke & Wright).
    pop_size : int
        Tamanho da população base.
    generations : int
        Número máximo de gerações.
    mutation_rate : float
        Taxa de mutação base (0.0 a 1.0).
    stagnation_limit : int
        Limite de gerações sem melhoria para restart.
    tournament_size : int, optional
        Tamanho do torneio (default: 3).
    seed : int, optional
        Semente para reprodutibilidade.

    Returns
    -------
    Tuple[Solution, float, int, int]
        (melhor solução, fitness, geração encontrada, número de restarts).
    """
    if seed is not None:
        random.seed(seed)

    _t_start = _time.monotonic()

    # Divide o budget de tempo: 25% reservado para a Fase 2 (ILS), 75% para evolução.
    # Instâncias pequenas terminam muito antes de budget_evol pelo early-stop ótimo.
    budget_ils  = max(5.0, max_time * 0.25)
    budget_evol = max_time - budget_ils

    # Ajustar pop_size para instâncias muito pequenas (N < 40):
    # pouca diversidade no espaço de busca, população grande é desperdício.
    # Para N≥40, mantém pop_size completo — diversidade é crítica nessa faixa.
    n_clientes = problem.dimension - 1
    if n_clientes < 40:
        pop_size = max(20, min(pop_size // 2, int(2.0 * n_clientes)))

    restart_count = 0
    restart_threshold = int(0.90 * stagnation_limit)

    # Inicialização: C&W + shuffles aleatórios para diversidade de bacias
    chrom_inicial = solution_to_chromosome(sol_inicial)
    population: Population = [chrom_inicial.copy()]
    for i in range(1, pop_size):
        mutant = chrom_inicial.copy()
        random.shuffle(mutant)
        population.append(mutant)

    # Avaliação inicial.
    # FIX 2: semeia best_sol com C&W polido por shift+2opt em vez do C&W cru.
    # Motivação: quando o C&W gera min_vehicles+1 rotas, seu fitness inclui 5000
    # de penalidade. Qualquer solução com min_vehicles rotas — mesmo cara — vence
    # na fitness, causando regressão. O shift pode naturalmente mesclar a rota
    # extra, levando best_sol para um estado sem penalidade antes do loop GA.
    # Indivíduo 0 (C&W): bypass do Split — injeta sol_inicial polida com shift+2opt
    # diretamente, evitando degradação pela re-decodificação.  Sincroniza o
    # cromossomo com a solução polida para consistência Lamarckiana.
    _sol_seed = sol_inicial.clone()
    _sol_seed = run_shift(_sol_seed)
    _sol_seed = run_2opt(_sol_seed)
    best_fit = compute_fitness(_sol_seed)
    best_sol = _sol_seed
    best_feasible_sol = _sol_seed if _sol_seed.is_feasible() else None
    best_feasible_cost = (
        get_total_cost(_sol_seed.routes, problem)
        if best_feasible_sol is not None
        else float('inf')
    )
    solutions = []
    fitnesses = []

    for idx, chrom in enumerate(population):
        if idx == 0:
            # Bypass: reutiliza _sol_seed (C&W + shift + 2opt) já calculado acima
            sol = _sol_seed
            fit = best_fit
            population[0] = solution_to_chromosome(sol)  # sincroniza cromossomo
        else:
            _, sol, fit = _evaluate_light(chrom, problem)
        solutions.append(sol)
        fitnesses.append(fit)
        if fit < best_fit:
            best_fit = fit
            best_sol = sol
        if sol.is_feasible():
            sol_cost = get_total_cost(sol.routes, problem)
            if sol_cost < best_feasible_cost:
                best_feasible_cost = sol_cost
                best_feasible_sol = sol

    stagnation_counter = 0
    gen = 0
    current_mutation_rate = mutation_rate

    for gen in range(generations):
        # Limite de tempo: interrompe sem descartar best_sol encontrado até aqui
        if _time.monotonic() - _t_start >= budget_evol:
            break

        # Termômetro de diversidade
        unique_fitness_count = len(set(fitnesses))
        unique_ratio = unique_fitness_count / pop_size

        # Hipermutação se população muito clonada (< 20% únicos)
        if unique_ratio < 0.20:
            current_mutation_rate = 0.30
        else:
            current_mutation_rate = mutation_rate

        # Mutação adaptativa por estagnação
        stag_fraction = stagnation_counter / max(1, stagnation_limit)
        adaptive_mut_rate = min(0.50, current_mutation_rate * (1.0 + 0.8 * stag_fraction))
        
        # RESTART automático ao atingir 90% de estagnação (sem limite de restarts)
        if stagnation_counter >= restart_threshold:
            restart_count += 1
            stagnation_counter = 0
            
            # Mantém elite, reconstrói resto com máxima diversidade
            elite_size = min(4, pop_size)
            elite_indices = sorted(range(pop_size), key=lambda i: fitnesses[i])[:elite_size]
            
            new_population = [population[idx].copy() for idx in elite_indices]
            new_solutions = [solutions[idx] for idx in elite_indices]
            new_fitnesses = [fitnesses[idx] for idx in elite_indices]
            
            # Preencher resto com tours aleatórios (diversidade de bacias)
            for _ in range(elite_size, pop_size):
                mutant = chrom_inicial.copy()
                random.shuffle(mutant)
                _, sol, fit = _evaluate_light(mutant, problem)
                new_population.append(mutant)
                new_solutions.append(sol)
                new_fitnesses.append(fit)
            
            population = new_population
            solutions = new_solutions
            fitnesses = new_fitnesses
            continue  # Pula geração normal e começa novo ciclo
        
        # Elitismo: 4 melhores passam direto
        elite_size = min(4, pop_size)
        elite_indices = sorted(range(pop_size), key=lambda i: fitnesses[i])[:elite_size]
        
        new_population: Population = []
        new_fitnesses = []
        new_solutions = []
        
        for idx in elite_indices:
            new_population.append(population[idx].copy())
            new_fitnesses.append(fitnesses[idx])
            new_solutions.append(solutions[idx])

        # Gerar filhos com mutação adaptativa
        while len(new_population) < pop_size:
            p1_idx = _tournament_select(population, fitnesses, tournament_size)
            p2_idx = _tournament_select(population, fitnesses, tournament_size)

            # Selecionar crossover: OX (padrão), GPX, IPX, EAX
            if crossover_type.upper() == "GPX":
                child = generalized_precedence_crossover(population[p1_idx], population[p2_idx])
            elif crossover_type.upper() == "IPX":
                child = iterative_partial_crossover(population[p1_idx], population[p2_idx], iterations=3)
            elif crossover_type.upper() == "EAX":
                child = edge_assembly_crossover(population[p1_idx], population[p2_idx])
            else:  # OX é padrão
                child = order_crossover(population[p1_idx], population[p2_idx])
            
            # Swap: 1/N por gene (canônico). Inversão: adaptativa (evento único).
            child = mutate(child, 1.0 / n_clientes)
            child = mutate_inversion(child, adaptive_mut_rate)

            if _GA_LEGACY_LS:
                # Modo legado (apenas para teste A/B): sorteio cego light/deep.
                if random.random() < 0.20:
                    new_chrom, sol, fit = _evaluate_deep(child, problem)
                else:
                    new_chrom, sol, fit = _evaluate_light(child, problem)
            else:
                # Busca Local Hierárquica — Fase 1: todos os filhos recebem refino
                # leve (2-Opt). O refino intensivo (shift + or-opt) é adiado para
                # após a geração completa, aplicado só no top-percentil por fitness.
                new_chrom, sol, fit = _evaluate_light(child, problem)

            new_population.append(new_chrom)
            new_fitnesses.append(fit)
            new_solutions.append(sol)
            if sol.is_feasible():
                sol_cost = get_total_cost(sol.routes, problem)
                if sol_cost < best_feasible_cost:
                    best_feasible_cost = sol_cost
                    best_feasible_sol = sol

        # Busca Local Hierárquica — Fase 2: refino intensivo no top-percentil.
        # Em vez de sortear light/deep por filho (decisão cega à qualidade),
        # ordena os filhos não-elite por fitness e aplica _evaluate_intensive
        # apenas aos ~20% melhores. Isso direciona o custo do or-opt para as
        # soluções com real chance de baterem o best, em vez de desperdiçá-lo
        # em indivíduos medianos. Ganho típico: +5-10% em qualidade final.
        if not _GA_LEGACY_LS:
            child_start = len(elite_indices)
            n_children  = pop_size - child_start
            if n_children > 0:
                n_intensive = max(1, int(0.20 * n_children))
                # Índices (na nova população) dos filhos, ordenados por fitness
                child_indices = sorted(
                    range(child_start, pop_size),
                    key=lambda i: new_fitnesses[i],
                )[:n_intensive]
                for ci in child_indices:
                    ref_chrom, ref_sol, ref_fit = _evaluate_intensive(
                        new_population[ci], problem
                    )
                    # Só aceita o refino se de fato melhorou (Lamarckiano monotônico)
                    if ref_fit < new_fitnesses[ci]:
                        new_population[ci] = ref_chrom
                        new_solutions[ci] = ref_sol
                        new_fitnesses[ci] = ref_fit
                        if ref_sol.is_feasible():
                            ref_cost = get_total_cost(ref_sol.routes, problem)
                            if ref_cost < best_feasible_cost:
                                best_feasible_cost = ref_cost
                                best_feasible_sol = ref_sol

        population = new_population
        fitnesses = new_fitnesses
        solutions = new_solutions
        
        # Atualizar melhor
        gen_best_idx = min(range(pop_size), key=lambda i: fitnesses[i])
        gen_best_fit = fitnesses[gen_best_idx]

        if gen_best_fit < best_fit:
            best_fit = gen_best_fit
            best_sol = solutions[gen_best_idx]
            stagnation_counter = 0
        else:
            stagnation_counter += 1

        # MODIFICADO: Micro-Cataclismo - Se população muito clonada (< 10%), substitui piores
        unique_fitness_count = len(set(fitnesses))
        unique_ratio_final = unique_fitness_count / pop_size
        
        if unique_ratio_final < 0.10:
            # Catastrophic diversity reset: substitui 10% piores por aleatórios
            num_to_replace = max(1, pop_size // 10)
            worst_indices = sorted(range(pop_size), key=lambda i: fitnesses[i], reverse=True)[:num_to_replace]
            
            for idx in worst_indices:
                # Criar Giant Tour 100% aleatório
                random_tour = chrom_inicial.copy()
                random.shuffle(random_tour)
                _, sol, fit = _evaluate_light(random_tour, problem)
                
                population[idx] = random_tour
                solutions[idx] = sol
                fitnesses[idx] = fit

        # Early stopping: ótimo encontrado
        if best_fit == problem.optimal_value:
            break

    # ---------------------------------------------------------------------------
    # Escolhe a melhor solução viável encontrada antes do ILS, se houver.
    if best_feasible_sol is not None:
        best_sol = best_feasible_sol
        best_fit = compute_fitness(best_sol)

    # Fase 2: ILS com Double-Bridge (análogo ao BRKGA Phase 2)
    # ---------------------------------------------------------------------------
    if best_fit != problem.optimal_value:
        rng_ils = np.random.default_rng(seed)

        # Polimento completo antes do ILS — como o BRKGA semeia os candidatos elite.
        # Garante que o ILS parte do melhor mínimo local alcançável com todos os operadores.
        best_sol = run_shift(best_sol)
        best_sol = run_or_opt(best_sol)
        best_sol = run_swap(best_sol)
        best_sol = run_2opt(best_sol)
        best_sol = run_2opt_star(best_sol)

        ils_best      = best_sol
        ils_best_cost = get_total_cost(best_sol.routes, problem)

        # Loop usa o budget inteiro — saída apenas por tempo ou ótimo encontrado
        while _time.monotonic() - _t_start < max_time:
            if ils_best_cost == problem.optimal_value:
                break
            s = double_bridge(ils_best, problem, rng_ils)
            s = run_shift(s)
            s = run_or_opt(s)
            s = run_swap(s)
            s = run_2opt(s)
            s = run_2opt_star(s)
            if s.is_feasible():
                c = get_total_cost(s.routes, problem)
                if c < ils_best_cost:
                    ils_best_cost  = c
                    ils_best       = s

        best_sol = ils_best
        best_fit = compute_fitness(best_sol)

    # ── Garantir viabilidade: consolidar se necessário ───────────────────────
    if not best_sol.is_feasible() and problem.min_vehicles is not None:
        from algorithms.constructive.construction import ensure_feasible_routes
        best_sol = ensure_feasible_routes(best_sol, problem)

    return best_sol, best_fit, gen + 1, restart_count