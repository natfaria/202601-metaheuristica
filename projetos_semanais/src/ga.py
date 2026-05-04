"""
Motor de Algoritmo Genético Simples para o CVRP.

Representação Giant Tour + decodificador Split + busca local leve (2-Opt).
A população é evoluída via seleção por torneio, crossover (OX ou PMX),
mutação (swap e inversão), elitismo absoluto e early stopping básico.
"""
from __future__ import annotations

import math
import random
from typing import List, Tuple

import time as _time
from local_search import run_2opt, run_shift, run_2opt_star
from objective import get_route_cost, get_total_cost
from parser import ProblemInstance
from solution import Solution

# ---------------------------------------------------------------------------
# Tipos auxiliares
# ---------------------------------------------------------------------------
Chromosome = List[int]    # Giant Tour: lista de clientes sem depósito
Population = List[Chromosome]


# ---------------------------------------------------------------------------
# Decodificador Split
# ---------------------------------------------------------------------------

def _route_toll(problem: ProblemInstance) -> float:
    """
    Pedágio por nova rota no Split: desencoraja fragmentação excessiva.

    Valor = 50% da distância média depósito→cliente, calibrado por instância.
    Pequeno o suficiente para não distorcer a DP, grande o suficiente para
    quebrar empates a favor de usar menos veículos (consistente com a
    penalidade de 5000/veículo extra da função de fitness).
    Cacheado no objeto problem para evitar recálculo.
    """
    if hasattr(problem, '_cached_route_toll'):
        return problem._cached_route_toll
    n = problem.dimension
    avg = sum(problem.dist_matrix[0][c] for c in range(1, n)) / (n - 1)
    problem._cached_route_toll = avg * 0.5
    return problem._cached_route_toll


def decode_chromosome(chrom: Chromosome, problem: ProblemInstance) -> Solution:
    """
    Converte um Giant Tour em Solution via Split de Prins (2004) + pedágio por rota.

    O pedágio τ é adicionado ao custo da primeira aresta de cada nova rota (j==i)
    para desincentivar o Split de fragmentar em mais veículos do que o necessário,
    alinhando-o com a função de fitness que penaliza veículos extras.
    """
    n = len(chrom)
    V = [math.inf] * (n + 1)
    V[0] = 0
    P = [-1] * (n + 1)
    toll = _route_toll(problem)

    for i in range(n):
        demand = 0
        cost = 0
        for j in range(i, n):
            c = chrom[j]
            demand += problem.demands[c]
            if demand > problem.capacity:
                break
            if j == i:
                # Nova rota: pedágio aplicado uma única vez ao iniciar
                cost = problem.dist_matrix[0][c] + problem.dist_matrix[c][0] + toll
            else:
                prev_c = chrom[j - 1]
                cost = cost - problem.dist_matrix[prev_c][0] + problem.dist_matrix[prev_c][c] + problem.dist_matrix[c][0]
            if V[i] + cost < V[j + 1]:
                V[j + 1] = V[i] + cost
                P[j + 1] = i

    # MODIFICADO: Reconstrução com correção de loop infinito
    routes = []
    route_demands = []
    curr = n
    while curr > 0:
        prev = P[curr]
        if prev == -1:
            raise ValueError("Giant Tour infactível - Partição falhou.")
        route = chrom[prev:curr]
        routes.append(route)
        route_demands.append(sum(problem.demands[c] for c in route))
        curr = prev

    routes.reverse()
    route_demands.reverse()

    sol = Solution(problem)
    sol.routes = routes
    sol.route_demands = route_demands
    return sol


# ---------------------------------------------------------------------------
# Extração do Giant Tour a partir de uma Solution
# ---------------------------------------------------------------------------

def solution_to_chromosome(solution: Solution) -> Chromosome:
    """
    Extrai o Giant Tour de uma Solution, concatenando todas as rotas
    na ordem em que aparecem (sem o depósito).

    Parameters
    ----------
    solution : Solution
        Solução cujas rotas serão linearizadas.

    Returns
    -------
    Chromosome
        Lista de clientes na ordem de visita do Giant Tour.
    """
    chrom: Chromosome = []
    for route in solution.routes:
        chrom.extend(route)
    return chrom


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


# ---------------------------------------------------------------------------
# Operadores genéticos
# ---------------------------------------------------------------------------

def order_crossover(p1: Chromosome, p2: Chromosome) -> Chromosome:
    """
    Order Crossover (OX) entre dois pais.

    Sorteia dois pontos de corte ``a`` e ``b``. O segmento interno
    ``p1[a:b+1]`` é copiado para o filho nas mesmas posições. Os genes
    restantes são preenchidos em ordem a partir de ``p2``, ignorando
    os genes já presentes no filho.

    Parameters
    ----------
    p1 : Chromosome
        Primeiro pai.
    p2 : Chromosome
        Segundo pai.

    Returns
    -------
    Chromosome
        Filho resultante do cruzamento.
    """
    size = len(p1)
    a, b = sorted(random.sample(range(size), 2))

    child: List[int] = [-1] * size
    in_child: set = set()

    # Copia o segmento interno de p1
    for i in range(a, b + 1):
        child[i] = p1[i]
        in_child.add(p1[i])

    # Preenche os espaços restantes com a ordem de p2
    fill_pos = [i for i in range(size) if child[i] == -1]
    fill_genes = [g for g in p2 if g not in in_child]

    for pos, gene in zip(fill_pos, fill_genes):
        child[pos] = gene

    return child


def mutate(chrom: Chromosome, mutation_rate: float) -> Chromosome:
    """
    Mutação por troca (swap) com probabilidade ``mutation_rate`` por gene.

    Para cada posição ``i``, com probabilidade ``mutation_rate``, troca o
    gene ``chrom[i]`` com o gene em um índice aleatório ``j``.

    Aplicada em conjunto com ``mutate_inversion`` no pipeline de mutação:
    enquanto o swap reordena clientes entre blocos de rota distintos,
    a inversão desfaz cruzamentos de arestas dentro de um sub-trecho.

    Parameters
    ----------
    chrom : Chromosome
        Cromossomo a ser mutado (modificado in-place).
    mutation_rate : float
        Probabilidade de mutação por gene (0.0 a 1.0).

    Returns
    -------
    Chromosome
        O mesmo cromossomo, possivelmente com trocas aplicadas.
    """
    size = len(chrom)
    for i in range(size):
        if random.random() < mutation_rate:
            j = random.randrange(size)
            chrom[i], chrom[j] = chrom[j], chrom[i]
    return chrom


def mutate_inversion(chrom: Chromosome, mutation_rate: float) -> Chromosome:
    """
    Mutação por inversão in-place OTIMIZADA (sem alocação de listas temporárias).

    Inverte um segmento usando swaps in-place. Equivalente a 2-Opt no Giant Tour.

    Parameters
    ----------
    chrom : Chromosome
        Cromossomo a ser mutado. Modificado in-place.
    mutation_rate : float
        Probabilidade de aplicar a inversão (0.0 a 1.0).

    Returns
    -------
    Chromosome
        O mesmo cromossomo, possivelmente invertido.
    """
    if random.random() < mutation_rate:
        size = len(chrom)
        a, b = sorted(random.sample(range(size), 2))
        # OTIMIZADO: In-place reversal, sem criar 3 listas temporárias
        while a < b:
            chrom[a], chrom[b] = chrom[b], chrom[a]
            a += 1
            b -= 1
    return chrom


# ---------------------------------------------------------------------------
# Seleção por torneio
# ---------------------------------------------------------------------------

def _tournament_select(population: Population, fitnesses: List[float], k: int = 3) -> int:
    """
    Seleciona um indivíduo via torneio de tamanho ``k``.

    Escolhe ``k`` indivíduos aleatoriamente da população e retorna o índice
    do com melhor fitness (menor valor).

    Parameters
    ----------
    population : Population
        População atual.
    fitnesses : List[float]
        Lista de fitnesses correspondentes.
    k : int, optional
        Tamanho do torneio (default: 3).

    Returns
    -------
    int
        Índice do indivíduo selecionado.
    """
    candidates = random.sample(range(len(population)), k)
    best_idx = min(candidates, key=lambda idx: fitnesses[idx])
    return best_idx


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
    # polimento_final usa passes ilimitados para qualidade máxima.
    # (2opt_star reservado para polimento_final em main_proj5.py — muito pesado no loop)
    sol = decode_chromosome(chrom, problem)
    sol = run_shift(sol)
    sol = run_2opt(sol, max_passes=1)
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

    # Ajustar pop_size para instâncias pequenas/médias (N < 50)
    n_clientes = problem.dimension - 1
    if n_clientes < 50:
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

    stagnation_counter = 0
    gen = 0
    current_mutation_rate = mutation_rate

    for gen in range(generations):
        # Limite de tempo: interrompe sem descartar best_sol encontrado até aqui
        if _time.monotonic() - _t_start >= max_time:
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

            child = order_crossover(population[p1_idx], population[p2_idx])
            # Swap: 1/N por gene (canônico). Inversão: adaptativa (evento único).
            child = mutate(child, 1.0 / n_clientes)
            child = mutate_inversion(child, adaptive_mut_rate)

            # Todos os filhos passam por busca local (sem indivíduos sem refino)
            if random.random() < 0.20:
                new_chrom, sol, fit = _evaluate_deep(child, problem)
            else:
                new_chrom, sol, fit = _evaluate_light(child, problem)

            new_population.append(new_chrom)
            new_fitnesses.append(fit)
            new_solutions.append(sol)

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

    return best_sol, best_fit, gen + 1, restart_count