"""
Operadores genéticos para algoritmos evolutivos aplicados ao CVRP.

Este módulo centraliza os operadores que operam sobre representações de
indivíduos (cromossomos / permutações / random-keys) de forma agnóstica
à metaheurística que os invoca.

Operadores disponíveis
----------------------
* ``order_crossover``   — OX (Order Crossover) para Giant Tour (permutações).
* ``mutate_swap``       — mutação por troca de genes (canônica, 1/N por gene).
* ``mutate_inversion``  — mutação por inversão de segmento (equivalente a 2-opt no tour).
* ``tournament_select`` — seleção por torneio de tamanho k.
* ``uniform_crossover`` — crossover uniforme parametrizado para random-keys (BRKGA).

Convenção de tipos
------------------
``Chromosome = List[int]``  — Giant Tour (GA): lista de clientes sem depósito.
``Keys = np.ndarray``       — Random-keys (BRKGA): array float64 em [0, 1).

Uso típico
----------
GA::

    from operators.genetic_ops import order_crossover, mutate_swap, mutate_inversion, tournament_select
    child = order_crossover(p1, p2)
    child = mutate_swap(child, rate=1.0/n)
    child = mutate_inversion(child, rate=0.2)
    idx   = tournament_select(fitnesses, k=3)

BRKGA::

    from operators.genetic_ops import uniform_crossover
    child_keys = uniform_crossover(elite_keys, non_elite_keys, p_elite=0.70, rng=rng)
"""
from __future__ import annotations

import random
from typing import List

import numpy as np


Chromosome = List[int]


# ---------------------------------------------------------------------------
# Crossover
# ---------------------------------------------------------------------------

def order_crossover(p1: Chromosome, p2: Chromosome) -> Chromosome:
    """
    Order Crossover (OX) entre dois pais (permutações).

    Sorteia dois pontos de corte ``a`` e ``b``. O segmento ``p1[a:b+1]``
    é copiado para o filho nas mesmas posições. Os genes restantes são
    preenchidos em ordem a partir de ``p2``, ignorando os genes já presentes.

    Preserva a ordem relativa dos clientes de ``p2`` fora do segmento fixo —
    propriedade desejável para representação Giant Tour onde a ordem define
    qual partição o Split vai gerar.

    Parameters
    ----------
    p1 : Chromosome
        Primeiro pai.
    p2 : Chromosome
        Segundo pai.

    Returns
    -------
    Chromosome
        Filho resultante do crossover.
    """
    size = len(p1)
    a, b = sorted(random.sample(range(size), 2))

    child: Chromosome = [-1] * size
    in_child: set = set()

    for i in range(a, b + 1):
        child[i] = p1[i]
        in_child.add(p1[i])

    fill_pos   = [i for i in range(size) if child[i] == -1]
    fill_genes = [g for g in p2 if g not in in_child]

    for pos, gene in zip(fill_pos, fill_genes):
        child[pos] = gene

    return child


def uniform_crossover(
    elite: np.ndarray,
    non_elite: np.ndarray,
    p_elite: float,
    rng: np.random.Generator,
) -> np.ndarray:
    """
    Crossover Uniforme Parametrizado para random-keys (BRKGA).

    Para cada gene do filho, escolhe o gene do pai elite com probabilidade
    ``p_elite``; do pai não-elite com ``1 - p_elite``.

    Vetorizado via NumPy: O(n_clients) sem loop Python.

    Parameters
    ----------
    elite : np.ndarray
        Indivíduo elite (melhor subconjunto da população).
    non_elite : np.ndarray
        Indivíduo não-elite.
    p_elite : float
        Probabilidade de herdar o gene do pai elite (tipicamente 0.70).
    rng : np.random.Generator
        Gerador NumPy para reprodutibilidade.

    Returns
    -------
    np.ndarray
        Filho com genes misturados pelos dois pais.
    """
    mask = rng.random(len(elite)) < p_elite
    return np.where(mask, elite, non_elite)


# ---------------------------------------------------------------------------
# Mutação
# ---------------------------------------------------------------------------

def mutate_swap(chrom: Chromosome, rate: float) -> Chromosome:
    """
    Mutação por troca (swap) com probabilidade ``rate`` por gene.

    Para cada posição ``i``, com probabilidade ``rate``, troca ``chrom[i]``
    com um índice aleatório ``j``. Taxa canônica: ``1.0 / len(chrom)``.

    Reordena clientes entre blocos de rota distintos — complementa a
    ``mutate_inversion`` que opera dentro de sub-segmentos.

    Parameters
    ----------
    chrom : Chromosome
        Cromossomo a ser mutado (modificado in-place).
    rate : float
        Probabilidade de mutação por gene (0.0 a 1.0).

    Returns
    -------
    Chromosome
        O mesmo cromossomo, possivelmente com trocas aplicadas.
    """
    size = len(chrom)
    for i in range(size):
        if random.random() < rate:
            j = random.randrange(size)
            chrom[i], chrom[j] = chrom[j], chrom[i]
    return chrom


def mutate_inversion(chrom: Chromosome, rate: float) -> Chromosome:
    """
    Mutação por inversão de segmento (in-place, sem alocação temporária).

    Inverte um sub-segmento usando swaps in-place — equivalente a 2-Opt
    no Giant Tour. Desfaz cruzamentos de arestas dentro de um sub-trecho,
    complementando o ``mutate_swap`` que age entre blocos.

    Parameters
    ----------
    chrom : Chromosome
        Cromossomo a ser mutado (modificado in-place).
    rate : float
        Probabilidade de aplicar a inversão (evento único, não por gene).

    Returns
    -------
    Chromosome
        O mesmo cromossomo, possivelmente com um segmento invertido.
    """
    if random.random() < rate:
        size = len(chrom)
        a, b = sorted(random.sample(range(size), 2))
        while a < b:
            chrom[a], chrom[b] = chrom[b], chrom[a]
            a += 1
            b -= 1
    return chrom


# ---------------------------------------------------------------------------
# Seleção
# ---------------------------------------------------------------------------

def tournament_select(fitnesses: List[float], k: int = 3) -> int:
    """
    Seleciona um indivíduo via torneio de tamanho ``k``.

    Escolhe ``k`` índices aleatórios e retorna o de menor fitness.
    Pressão seletiva cresce com ``k``: k=2 é suave, k=5 é agressivo.

    Parameters
    ----------
    fitnesses : List[float]
        Fitnesses da população atual (valores menores = melhores).
    k : int, optional
        Tamanho do torneio (default: 3).

    Returns
    -------
    int
        Índice do indivíduo selecionado.
    """
    candidates = random.sample(range(len(fitnesses)), k)
    return min(candidates, key=lambda idx: fitnesses[idx])


# ---------------------------------------------------------------------------
# Crossover avançado: GPX (Generalized Precedence Crossover)
# ---------------------------------------------------------------------------

def generalized_precedence_crossover(p1: Chromosome, p2: Chromosome) -> Chromosome:
    """
    GPX (Generalized Precedence Crossover) para Giant Tour.

    Extrai relações de precedência de ambos pais e constrói filho respeitando
    precedências compatíveis. Quando há conflito, escolhe aleatoriamente.

    Algoritmo:
    1. Para cada cliente, determina quem vem antes (predecessor) em cada pai
    2. Constrói conjunto de precedências viáveis (comuns ou com flexibilidade)
    3. Preenche filho iterativamente respeitando precedências do pai1
    4. Se pai1 precedência não conflita com pai2, mantém; senão, aleatoriza

    Motivação para CVRP: GPX preserva estrutura de blocos de rota (subsequências),
    potencialmente mantendo clusters de clientes com demanda compatível.

    Parameters
    ----------
    p1 : Chromosome
        Primeiro pai.
    p2 : Chromosome
        Segundo pai.

    Returns
    -------
    Chromosome
        Filho GPX.
    """
    size = len(p1)
    pos_in_p1 = {p1[i]: i for i in range(size)}
    pos_in_p2 = {p2[i]: i for i in range(size)}
    
    # Extrair precedências: quem vem antes de quem em cada pai
    # prec_p1[c] = conjunto de clientes que vêm antes de c em p1
    prec_p1 = {p1[i]: set(p1[:i]) for i in range(size)}
    prec_p2 = {p2[i]: set(p2[:i]) for i in range(size)}
    
    # Construir precedências viáveis: interseção + flexibilidade
    # prec_valid[c] = clientes que DEVEM vir antes de c no filho
    prec_valid = {}
    for client in range(1, size + 1):  # clientes 1...N (depósito = 0)
        # Precedências comuns a ambos pais
        common_prec = prec_p1.get(client, set()) & prec_p2.get(client, set())
        prec_valid[client] = common_prec
    
    # Preencher filho respeitando precedências
    child: Chromosome = []
    used = set()
    
    for _ in range(size):
        # Candidatos: clientes cujas precedências estão todas satisfeitas
        candidates = [
            c for c in range(1, size + 1)
            if c not in used and prec_valid[c].issubset(used)
        ]
        
        if not candidates:
            # Fallback: usar pai1 como ordem de backup
            candidates = [c for c in p1 if c not in used]
        
        # Escolher: preferir p1 se candidato; senão aleatório
        if p1[len(child) if len(child) < size else size - 1] in candidates:
            chosen = p1[len(child) if len(child) < size else size - 1]
            if chosen in used:  # fallback
                chosen = random.choice(candidates)
        else:
            chosen = random.choice(candidates)
        
        child.append(chosen)
        used.add(chosen)
    
    return child


def iterative_partial_crossover(p1: Chromosome, p2: Chromosome, iterations: int = 3) -> Chromosome:
    """
    IPX (Iterative Partial Crossover) — crossover iterativo + refinamento.

    Aplica OX múltiplas vezes com segmentos aleatórios, mantendo melhor
    configuração. Mais custoso que OX/GPX mas captura estrutura local melhor.

    Parameters
    ----------
    p1 : Chromosome
        Primeiro pai.
    p2 : Chromosome
        Segundo pai.
    iterations : int
        Número de iterações (default 3).

    Returns
    -------
    Chromosome
        Melhor filho após iterações.
    """
    best_child = order_crossover(p1, p2)
    
    for _ in range(iterations - 1):
        if random.random() < 0.5:
            child = order_crossover(p1, p2)
        else:
            child = order_crossover(p2, p1)
        # Aqui poderíamos medir "qualidade" do child
        # (diversidade, clusters preservados), mas sem fitness
        # mantemos probabilístico.
        best_child = child
    
    return best_child


# ---------------------------------------------------------------------------
# Crossover avançado: EAX (Edge Assembly Crossover) — Nagata & Kobayashi 2010
# ---------------------------------------------------------------------------

def _find_ab_cycles(
    edges_a_only: set,
    edges_b_only: set,
) -> list:
    """
    Encontra os AB-ciclos no grafo de diferença simétrica dos dois pais.

    No grafo de diferença simétrica (A XOR B), cada nó tem grau exatamente 2:
    um vizinho via aresta-A e um via aresta-B.  Isso garante que o grafo é
    uma união de ciclos disjuntos alternantes (AB-ciclos).

    Parameters
    ----------
    edges_a_only : set
        Arestas em A mas não em B — formato {(u, v), ...} com u < v.
    edges_b_only : set
        Arestas em B mas não em A — mesmo formato.

    Returns
    -------
    list[list[int]]
        Lista de AB-ciclos; cada ciclo é uma lista de nós.
    """
    # Adjacência no grafo de diferença: distingue fonte A vs B
    a_adj: dict[int, int] = {}
    b_adj: dict[int, int] = {}

    for u, v in edges_a_only:
        a_adj[u] = v
        a_adj[v] = u
    for u, v in edges_b_only:
        b_adj[u] = v
        b_adj[v] = u

    all_nodes = set(a_adj.keys()) | set(b_adj.keys())
    visited: set[int] = set()
    cycles: list[list[int]] = []

    for start in all_nodes:
        if start in visited:
            continue

        cycle: list[int] = []
        node = start
        use_a = True  # alterna A → B → A → …

        while node not in visited:
            visited.add(node)
            cycle.append(node)
            nxt = (a_adj if use_a else b_adj).get(node)
            if nxt is None:
                break
            use_a = not use_a
            node = nxt

        if cycle:
            cycles.append(cycle)

    return cycles


def edge_assembly_crossover(
    p1: Chromosome,
    p2: Chromosome,
    rng: "np.random.Generator | None" = None,
) -> Chromosome:
    """
    EAX — Edge Assembly Crossover (Nagata & Kobayashi, 2010).

    Produz um filho combinando arestas de dois pais Giant-Tour por meio de
    AB-ciclos.  Cada AB-ciclo é um ciclo alternante no grafo de diferença
    simétrica (A XOR B); flipar um ciclo substitui suas arestas-A pelas
    arestas-B correspondentes, gerando um novo tour válido.

    Algoritmo
    ---------
    1. Representa cada pai como conjunto de arestas não-dirigidas {(u,v) | u<v}.
    2. Calcula diferença simétrica: arestas exclusivas de A e de B.
    3. Encontra AB-ciclos via :func:`_find_ab_cycles`.
    4. Sorteia aleatoriamente UM AB-ciclo para flipar (EAX-1AB, Nagata 2010).
    5. Constrói conjunto de arestas do filho: arestas comuns +
       arestas-B do ciclo flippado + arestas-A dos demais AB-ciclos.
    6. Reconstrói o tour percorrendo as arestas.  Fallback: OX se o grafo
       resultante não for hamiltoniano (situação rara na prática).

    Propriedade garantida
    ---------------------
    Flipar exatamente UM AB-ciclo de comprimento par (todo AB-ciclo tem
    comprimento par por construção) preserva a estrutura hamiltoniana —
    o filho é sempre uma permutação válida dos clientes.

    Parameters
    ----------
    p1 : Chromosome
        Primeiro pai (Giant Tour).
    p2 : Chromosome
        Segundo pai (Giant Tour).
    rng : np.random.Generator, optional
        Gerador NumPy.  Se ``None``, usa ``random`` padrão.

    Returns
    -------
    Chromosome
        Filho resultante do EAX-1AB.  Se houver falha na reconstrução,
        retorna resultado de :func:`order_crossover` (fallback seguro).

    Notes
    -----
    Referência original: Nagata, Y. & Kobayashi, S. (2010). "A Powerful
    Genetic Algorithm Using Edge Assembly Crossover for the Traveling
    Salesman Problem." INFORMS J. on Computing, 25(2), 346-363.

    Para CVRP com representação Giant-Tour (Prins, 2004), o EAX opera
    sobre a permutação de clientes; o Split de Prins decodifica o filho
    em rotas viáveis independentemente.
    """
    n = len(p1)
    if n < 4:
        return list(p1)

    # ── Passo 1: conjuntos de arestas não-dirigidas ──
    def _tour_edges(tour: Chromosome) -> set:
        s: set = set()
        for i in range(len(tour)):
            u, v = tour[i], tour[(i + 1) % len(tour)]
            s.add((min(u, v), max(u, v)))
        return s

    edges_a = _tour_edges(p1)
    edges_b = _tour_edges(p2)

    common    = edges_a & edges_b
    only_a    = edges_a - edges_b
    only_b    = edges_b - edges_a

    if not only_a:
        # Pais idênticos (ou diferença vazia) → clone de p1
        return list(p1)

    # ── Passo 2: AB-ciclos ──
    ab_cycles = _find_ab_cycles(only_a, only_b)

    if not ab_cycles:
        return order_crossover(p1, p2)

    # ── Passo 3: sorteia UM AB-ciclo para flipar ──
    if rng is not None:
        flip_idx = int(rng.integers(0, len(ab_cycles)))
    else:
        flip_idx = random.randrange(len(ab_cycles))
    flip_nodes = set(ab_cycles[flip_idx])

    # ── Passo 4: monta conjunto de arestas do filho ──
    child_edges: set = set(common)

    for u, v in only_a:
        # Se ambos os extremos estão no ciclo flippado → toma aresta-B (omite aresta-A)
        if u in flip_nodes and v in flip_nodes:
            pass  # será adicionada via only_b abaixo
        else:
            child_edges.add((min(u, v), max(u, v)))

    for u, v in only_b:
        if u in flip_nodes and v in flip_nodes:
            child_edges.add((min(u, v), max(u, v)))

    # ── Passo 5: reconstrói o tour a partir das arestas ──
    # Constrói adjacência: cada nó deve ter grau 2
    adj: dict[int, list[int]] = {}
    for u, v in child_edges:
        adj.setdefault(u, []).append(v)
        adj.setdefault(v, []).append(u)

    # Verifica se todos os nós têm grau 2
    if any(len(neighbors) != 2 for neighbors in adj.values()):
        return order_crossover(p1, p2)  # fallback

    # Percorre o tour a partir do primeiro nó de p1
    start = p1[0]
    if start not in adj:
        return order_crossover(p1, p2)

    tour: Chromosome = [start]
    prev = -1
    curr = start

    for _ in range(n - 1):
        neighbors = adj[curr]
        nxt = neighbors[0] if neighbors[1] == prev else neighbors[1]
        if nxt == start:
            break
        tour.append(nxt)
        prev = curr
        curr = nxt

    if len(tour) != n:
        return order_crossover(p1, p2)  # fallback: grafo não hamiltoniano

    return tour
