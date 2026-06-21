"""
Motor de Variable Neighborhood Search (VNS) para o CVRP.

Implementa o GVNS (General VNS) onde a Busca Local é o VND
(Variable Neighborhood Descent) — a combinação mais eficaz para CVRP
dentro do budget DIMACS de 1 s/nó.

Arquitetura
-----------
* **VND** — busca local composta por 4 vizinhanças em ordem crescente de custo:
    N1: 2-Opt intra-rota          → O(R²) por rota; detecta cruzamentos de arestas.
    N2: Shift inter-rota          → O(N·k) com Candidate Lists; move 1 cliente.
    N3: Or-Opt inter-rota (seg≤3) → O(N·k·3) com Candidate Lists; move blocos.
    N4: 2-Opt* inter-rota         → O(N²); troca sufixos entre rotas.

  Regra de reinício: melhoria em Nl → volta imediatamente para N1.
  Operador N5 (Swap) intencionalmente omitido: 2-Opt* é mais geral
  (cobre toda troca de sufixos incluindo pares individuais) sem custo extra.

* **Shaking** — k cortes Double-Bridge no Giant Tour (k = 1 … k_max):
  - Reutiliza ``double_bridge()`` de ``perturbation.py`` (O(N) + Split).
  - k_max ≈ 5% da dimensão, limitado a [1, 5].
  - Estruturalmente superior a múltiplos Swaps aleatórios: não desfaz a si
    mesmo e mantém a coerência geométrica via DP de Split de Prins.

* **Loop principal VNS** (variante com reinício clássico):
    1. Aplica VND sobre a solução inicial → best.
    2. Loop temporal: k ← 1
       a. k Double-Bridges sobre best → candidate_shaken
       b. VND(candidate_shaken) → candidate
       c. candidate melhor que best? → best = candidate, k ← 1
          senão → k += 1
       d. k > k_max? → k ← 1 (reinicia perturbação sem mudar best)
    3. Retorna best ao esgotar o budget.

Comparação com SA / BRKGA
--------------------------
| Aspecto          | SA                    | BRKGA               | GVNS (este)       |
|------------------|-----------------------|---------------------|-------------------|
| Parâmetros       | Muitos (T0, α, Markov)| Médios (pop, ρ, ...)| Apenas k_max      |
| Escape de ótimos | Estocástico (aceita ↑)| Cruzamento de pop   | Perturbação dupla |
| Determinismo     | Baixo                 | Baixo               | Alto (VND puro)   |
| Tempo por iter.  | O(1) por move         | O(N·pop) por gen    | O(N²) por VND     |

Notas
-----
* ``double_bridge()`` retorna NOVA Solution; ``best`` nunca é modificada in-place.
* Candidate Lists (k=7 vizinhos) já estão cacheadas no objeto ``problem`` após
  o primeiro VND — chamadas subsequentes são O(1) para a pré-computação.
"""
from __future__ import annotations

import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

import copy
import time
from typing import Optional

import numpy as np

from local_search import run_2opt, run_shift, run_or_opt, run_2opt_star
from parser import ProblemInstance
from perturbation import double_bridge
from solution import Solution


# ---------------------------------------------------------------------------
# VND — Variable Neighborhood Descent
# ---------------------------------------------------------------------------

def _vnd(sol: Solution) -> Solution:
    """
    Aplica VND à solução até convergência completa entre todas as vizinhanças.

    Percorre a sequência N1 → N2 → N3 → N4. Quando Nl melhora a solução,
    reinicia imediatamente a partir de N1 — este reinício é o que diferencia
    o VND da simples aplicação sequencial de operadores.

    Cada operador Nl já converge internamente (loop até sem melhoria) antes
    de retornar, garantindo ótimo local na sua vizinhança.

    Parameters
    ----------
    sol : Solution
        Solução a ser refinada. Modificada in-place pelos operadores.

    Returns
    -------
    Solution
        Mesma instância após convergência total no VND.
    """
    operators = [run_2opt, run_shift, run_or_opt, run_2opt_star]
    optimal = sol.problem.optimal_value
    l = 0
    while l < len(operators):
        cost_before = sol.total_cost
        sol = operators[l](sol)
        # Early stopping: ótimo conhecido atingido — não vale chamar o próximo operador
        if optimal is not None and sol.total_cost <= optimal:
            return sol
        if sol.total_cost < cost_before:
            l = 0       # melhoria → reinicia do N1
        else:
            l += 1      # sem melhoria → avança para próxima vizinhança
    return sol


def _is_better_solution(candidate: Solution, current: Solution) -> bool:
    """Retorna True se candidate for preferível a current.

    A preferência é:
    1. soluções viáveis > soluções inviáveis
    2. menor custo entre soluções viáveis
    3. menor excesso de veículos entre soluções inviáveis
    4. menor custo entre soluções inviáveis com mesmo excesso
    """
    candidate_feas = candidate.is_feasible()
    current_feas = current.is_feasible()

    if candidate_feas != current_feas:
        return candidate_feas
    if candidate_feas:
        return candidate.total_cost < current.total_cost
    candidate_extra = candidate.extra_vehicles()
    current_extra = current.extra_vehicles()
    if candidate_extra != current_extra:
        return candidate_extra < current_extra
    return candidate.total_cost < current.total_cost


# ---------------------------------------------------------------------------
# Shaking — k Double-Bridge moves
# ---------------------------------------------------------------------------

def _shake(sol: Solution, k: int, rng: np.random.Generator) -> Solution:
    """
    Aplica k perturbações Double-Bridge consecutivas sobre ``sol``.

    Cada Double-Bridge corta o Giant Tour em 4 segmentos e os religa na
    ordem A+C+B+D — movimento 4-opt não-sequencial irredutível a qualquer
    2-opt ou 3-opt, garantindo escape de ótimos locais profundos.

    ``double_bridge()`` retorna NOVA Solution a cada chamada; ``sol``
    original nunca é modificada.

    Parameters
    ----------
    sol : Solution
        Solução base (não modificada).
    k : int
        Número de perturbações Double-Bridge a aplicar (k ≥ 1).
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
# Motor principal — run_vns
# ---------------------------------------------------------------------------

def run_vns(
    sol_inicial: Solution,
    time_limit: Optional[float] = None,
    seed: Optional[int] = None,
) -> Solution:
    """
    Executa o GVNS (General Variable Neighborhood Search) sobre ``sol_inicial``.

    Parâmetros
    ----------
    sol_inicial : Solution
        Solução de partida (tipicamente Clarke & Wright).  Não é modificada.
    time_limit : float, optional
        Budget em segundos. Padrão: ``problem.dimension`` (DIMACS: 1 s/nó).
    seed : int, optional
        Semente para reprodutibilidade. ``None`` → não-determinístico.

    Retorna
    -------
    Solution
        Melhor solução encontrada dentro do budget.

    Algoritmo
    ---------
    1. VND sobre a solução inicial → ``best``.
    2. Loop temporal:
       a. Shaking: k Double-Bridges sobre ``best`` → candidata perturbada.
       b. VND(candidata) → candidata refinada.
       c. candidata < best? → best = candidata, k ← 1 (reinício).
          senão          → k += 1.
       d. k > k_max?    → k ← 1 (reinício sem mudar best).
    3. Retorna ``best``.

    k_max
    -----
    ``k_max = max(1, min(5, problem.dimension // 20))``

    Exemplos: N=32 → k_max=1; N=60 → k_max=3; N=100 → k_max=5; N=200 → k_max=5.
    Manter k_max pequeno evita que o shaking destrua por completo a estrutura
    geométrica da solução antes que o VND possa recuperá-la.
    """
    problem = sol_inicial.problem
    rng = np.random.default_rng(seed)

    if time_limit is None:
        time_limit = float(problem.dimension *3)  # DIMACS: 1 s/nó

    k_max = max(1, min(5, problem.dimension // 20))

    # ── Fase 1: polir solução inicial ────────────────────────────────────────
    # deepcopy protege sol_inicial; os operadores do VND modificam in-place.
    best = _vnd(copy.deepcopy(sol_inicial))
    best_feasible: Optional[Solution] = best if best.is_feasible() else None

    # Early stopping após VND inicial
    optimal = problem.optimal_value
    if optimal is not None and best.is_feasible() and best.total_cost <= optimal:
        return best

    t_start = time.time()
    k = 1

    # ── Fase 2: loop principal VNS ───────────────────────────────────────────
    while time.time() - t_start < time_limit:
        # Shaking: k perturbações Double-Bridge sobre a melhor solução atual
        candidate = _shake(best, k, rng)

        # VND: refina até ótimo local VND
        candidate = _vnd(candidate)

        if _is_better_solution(candidate, best):
            best = candidate
            if candidate.is_feasible():
                best_feasible = candidate
            k = 1                   # melhoria: reinicia perturbação mínima
            # Early stopping: ótimo atingido — encerra o loop imediatamente
            if optimal is not None and candidate.is_feasible() and candidate.total_cost <= optimal:
                return candidate
        else:
            k += 1
            if k > k_max:
                k = 1               # exauriu k_max: reinicia sem mudar best

    return best_feasible if best_feasible is not None else best



class VNS:
    """Wrapper de classe para interface uniforme."""
    
    def solve(self, problem, time_limit=None, **kwargs):
        """Resolve o problema usando run_vns."""
        if time_limit is None:
            time_limit = float(problem.dimension *3)
        from construction import clarke_wright
        sol_inicial = clarke_wright(problem)
        return run_vns(sol_inicial, time_limit=time_limit, **kwargs)

