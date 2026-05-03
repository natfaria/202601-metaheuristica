"""
Motor de Algoritmo Genético Memético (MA) para o CVRP.

Representação Giant Tour + decodificador Split + busca local 2-Opt
(evolução Lamarckiana). A população é evoluída via seleção por torneio,
Order Crossover (OX), mutação por troca e elitismo.

Referências
-----------
* Prins (2004) — "A simple and effective evolutionary algorithm for
  the vehicle routing problem".
"""
from __future__ import annotations

import random
from typing import List, Tuple

from local_search import run_2opt
from objective import get_total_cost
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

def decode_chromosome(chrom: Chromosome, problem: ProblemInstance) -> Solution:
    """
    Converte um Giant Tour em uma Solution válida usando o decodificador Split.

    Percorre o cromossomo e aloca os clientes sequencialmente em uma rota.
    Quando a demanda acumulada excederia ``problem.capacity``, a rota atual
    é fechada e uma nova é aberta.

    Parameters
    ----------
    chrom : Chromosome
        Giant Tour com todos os clientes na ordem de visita.
    problem : ProblemInstance
        Instância do problema com dados de demanda e capacidade.

    Returns
    -------
    Solution
        Solução com rotas e ``route_demands`` calculados.
    """
    routes: List[List[int]] = []
    route_demands: List[int] = []
    current_route: List[int] = []
    current_demand: int = 0

    for client in chrom:
        client_demand = problem.demands[client]
        if current_route and current_demand + client_demand > problem.capacity:
            routes.append(current_route)
            route_demands.append(current_demand)
            current_route = []
            current_demand = 0
        current_route.append(client)
        current_demand += client_demand

    if current_route:
        routes.append(current_route)
        route_demands.append(current_demand)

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

def compute_fitness(solution: Solution) -> float:
    """
    Calcula o fitness de uma solução decodificada.

    ``fitness = custo_total + 5000 * max(0, n_rotas - k)``

    onde ``k = problem.min_vehicles``. Valores menores são melhores.

    Parameters
    ----------
    solution : Solution
        Solução já decodificada (e opcionalmente refinada).

    Returns
    -------
    float
        Valor de fitness penalizado.
    """
    k = solution.problem.min_vehicles or 0
    cost = get_total_cost(solution.routes, solution.problem)
    penalty = 5000 * max(0, len(solution.routes) - k)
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


# ---------------------------------------------------------------------------
# Seleção por torneio
# ---------------------------------------------------------------------------

def _tournament_select(
    population: Population,
    fitnesses: List[float],
    k: int = 3,
) -> Chromosome:
    """
    Seleção por torneio: escolhe ``k`` indivíduos aleatórios e retorna
    o de menor fitness (cópia rasa para evitar mutação acidental).
    """
    candidates = random.sample(range(len(population)), k)
    winner = min(candidates, key=lambda i: fitnesses[i])
    return population[winner][:]


# ---------------------------------------------------------------------------
# Avaliação memética: decode → 2-opt → extrai Giant Tour
# ---------------------------------------------------------------------------

def _evaluate_memetic(
    chrom: Chromosome,
    problem: ProblemInstance,
) -> Tuple[Chromosome, Solution, float]:
    """
    Pipeline memético completo para um cromossomo (evolução Lamarckiana):

    1. Decodifica o Giant Tour em uma Solution (Split).
    2. Refina a Solution com 2-Opt (busca local intra-rota).
    3. Extrai o novo Giant Tour da solução refinada.
    4. Calcula o fitness penalizado.

    Returns
    -------
    Tuple[Chromosome, Solution, float]
        ``(novo_cromossomo, solução_refinada, fitness)``
    """
    solution = decode_chromosome(chrom, problem)
    solution = run_2opt(solution)
    new_chrom = solution_to_chromosome(solution)
    fitness = compute_fitness(solution)
    return new_chrom, solution, fitness


# ---------------------------------------------------------------------------
# Algoritmo Memético principal
# ---------------------------------------------------------------------------

def run_genetic_algorithm(
    problem: ProblemInstance,
    pop_size: int = 100,
    generations: int = 150,
    mutation_rate: float = 0.05,
) -> Solution:
    """
    Executa o Algoritmo Genético Memético para o CVRP.

    Estratégia
    ----------
    * Representação Giant Tour + decodificador Split.
    * Avaliação memética Lamarckiana: cada indivíduo passa por 2-Opt
      e o cromossomo é atualizado com o Giant Tour resultante.
    * Seleção por torneio (tamanho 3).
    * Order Crossover (OX) com probabilidade 80 %; caso contrário, clona p1.
    * Mutação por troca com taxa ``mutation_rate`` por gene.
    * Elitismo: os 2 melhores indivíduos da geração anterior são
      preservados sem modificação.

    Parameters
    ----------
    problem : ProblemInstance
        Instância do CVRP a resolver.
    pop_size : int, optional
        Tamanho da população (padrão: 100).
    generations : int, optional
        Número de gerações (padrão: 150).
    mutation_rate : float, optional
        Probabilidade de mutação por gene (padrão: 0.05).

    Returns
    -------
    Solution
        Melhor solução encontrada ao longo de todas as gerações.
    """
    clients = list(range(1, problem.dimension))

    # ------------------------------------------------------------------
    # Inicialização: população aleatória
    # ------------------------------------------------------------------
    population: Population = []
    for _ in range(pop_size):
        chrom = clients[:]
        random.shuffle(chrom)
        population.append(chrom)

    # Avaliação inicial (memética — Lamarckiana)
    evaluated: List[Tuple[Chromosome, Solution, float]] = [
        _evaluate_memetic(chrom, problem) for chrom in population
    ]

    population = [e[0] for e in evaluated]
    solutions: List[Solution] = [e[1] for e in evaluated]
    fitnesses: List[float] = [e[2] for e in evaluated]

    best_idx = min(range(pop_size), key=lambda i: fitnesses[i])
    best_solution: Solution = solutions[best_idx]
    best_fitness: float = fitnesses[best_idx]

    # ------------------------------------------------------------------
    # Loop de gerações
    # ------------------------------------------------------------------
    for _gen in range(generations):

        # Elitismo: preserva os 2 melhores indivíduos sem alteração
        elite_indices = sorted(range(pop_size), key=lambda i: fitnesses[i])[:2]
        elites = [
            (population[i][:], solutions[i], fitnesses[i])
            for i in elite_indices
        ]

        new_population: Population = []
        new_solutions: List[Solution] = []
        new_fitnesses: List[float] = []

        # Copia os elites para os primeiros slots
        for chrom, sol, fit in elites:
            new_population.append(chrom)
            new_solutions.append(sol)
            new_fitnesses.append(fit)

        # Gera o restante da nova população
        while len(new_population) < pop_size:
            # Seleção por torneio (tamanho 3)
            parent1 = _tournament_select(population, fitnesses)
            parent2 = _tournament_select(population, fitnesses)

            # Crossover (80 %) ou clonagem do pai 1
            if random.random() < 0.8:
                child_chrom = order_crossover(parent1, parent2)
            else:
                child_chrom = parent1[:]

            # Mutação por troca
            child_chrom = mutate(child_chrom, mutation_rate)

            # Avaliação memética: decode + 2-opt + extrai giant tour
            new_chrom, sol, fit = _evaluate_memetic(child_chrom, problem)

            new_population.append(new_chrom)
            new_solutions.append(sol)
            new_fitnesses.append(fit)

        population = new_population
        solutions = new_solutions
        fitnesses = new_fitnesses

        # Atualiza o melhor global
        gen_best_idx = min(range(pop_size), key=lambda i: fitnesses[i])
        if fitnesses[gen_best_idx] < best_fitness:
            best_fitness = fitnesses[gen_best_idx]
            best_solution = solutions[gen_best_idx]

    return best_solution
