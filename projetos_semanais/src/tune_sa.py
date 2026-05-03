"""
tune_sa.py — Grid Search de hiperparâmetros para o Simulated Annealing (CVRP)

Uso (a partir de projetos_semanais/src/):
    python tune_sa.py

Gera uma tabela em tempo real com os resultados de cada combinação e imprime
a "Combinação Vencedora" ao final.
"""

import itertools
import time

from construction import clarke_wright
from parser import read_vrp_instance
from sa import run_simulated_annealing

# ---------------------------------------------------------------------------
# Instâncias-alvo (problemáticas)
# ---------------------------------------------------------------------------
INSTANCE_PATHS = [
    "projetos_semanais/instances/A/A-n45-k6.vrp",
    "projetos_semanais/instances/A/A-n61-k9.vrp",
    "projetos_semanais/instances/A/A-n80-k10.vrp",
]

# ---------------------------------------------------------------------------
# Espaço de busca
# ---------------------------------------------------------------------------
COOLING_RATES = [0.995, 0.996, 0.997]
T_MULTIPLIERS = [0.05, 0.10, 0.15]   # multiplicador do custo inicial CW
MARKOV_FACTORS = [10, 15, 20, 25, 30, 35, 40]

SEED = 42

# ---------------------------------------------------------------------------
# Cabeçalho da tabela
# ---------------------------------------------------------------------------
_COL = "{:>6} | {:>6} | {:>6} | {:>9} | {:>9} | {:>8} | {:>10}"
_HEADER = _COL.format("cool", "T_mult", "mfact", "gap_n45", "gap_n80", "avgGAP", "time(s)")
_SEP = "-" * len(_HEADER)


def _gap(cost: float, optimal: float | None) -> float:
    if optimal is None or optimal <= 0:
        return float("nan")
    return (cost - optimal) / optimal * 100.0


def main() -> None:
    # Pré-carrega instâncias e soluções iniciais CW (fixas)
    print("Carregando instâncias e construindo soluções iniciais C&W…")
    instances = []
    for path in INSTANCE_PATHS:
        problem = read_vrp_instance(path)
        sol_cw = clarke_wright(problem)
        instances.append((problem, sol_cw))
        print(f"  {problem.name:<20} CW={sol_cw.total_cost}  opt={problem.optimal_value}")

    combos = list(itertools.product(COOLING_RATES, T_MULTIPLIERS, MARKOV_FACTORS))
    total = len(combos)

    print(f"\nGrid: {len(COOLING_RATES)} cooling × {len(T_MULTIPLIERS)} T_mult × "
          f"{len(MARKOV_FACTORS)} mfact = {total} combinações  (×{len(instances)} instâncias = "
          f"{total * len(instances)} execuções)\n")

    print(_HEADER)
    print(_SEP)

    results: list[dict] = []

    for idx, (cr, tm, mf) in enumerate(combos, start=1):
        gaps: list[float] = []
        t_start = time.time()

        for problem, sol_cw in instances:
            t_init = sol_cw.total_cost * tm
            sa_sol = run_simulated_annealing(
                sol_cw,
                T_initial=t_init,
                cooling_rate=cr,
                markov_factor=mf,
                seed=SEED,
            )
            gaps.append(_gap(sa_sol.total_cost, problem.optimal_value))

        elapsed = time.time() - t_start
        avg_gap = sum(gaps) / len(gaps)

        row = dict(cooling_rate=cr, t_mult=tm, markov_factor=mf,
                   gaps=gaps, avg_gap=avg_gap, elapsed=elapsed)
        results.append(row)

        # Impressão em tempo real
        gap_strs = [f"{g:>7.2f}%" for g in gaps]
        print(_COL.format(
            f"{cr:.3f}",
            f"{tm:.2f}",
            str(mf),
            gap_strs[0].strip(),
            gap_strs[1].strip(),
            f"{avg_gap:.2f}%",
            f"{elapsed:.2f}",
        ) + f"   [{idx}/{total}]")

    # -----------------------------------------------------------------------
    # Combinação vencedora: menor avgGAP; desempate por menor tempo
    # -----------------------------------------------------------------------
    best = min(results, key=lambda r: (r["avg_gap"], r["elapsed"]))

    print()
    print("=" * len(_SEP))
    print("  COMBINAÇÃO VENCEDORA")
    print("=" * len(_SEP))
    print(f"  cooling_rate  : {best['cooling_rate']}")
    print(f"  T_multiplier  : {best['t_mult']}")
    print(f"  markov_factor : {best['markov_factor']}")
    print(f"  GAP n45       : {best['gaps'][0]:.2f}%")
    print(f"  GAP n80       : {best['gaps'][1]:.2f}%")
    print(f"  AVG GAP       : {best['avg_gap']:.2f}%")
    print(f"  Tempo total   : {best['elapsed']:.2f}s")
    print("=" * len(_SEP))

    # Top-5 por avgGAP (desempate por tempo)
    top5 = sorted(results, key=lambda r: (r["avg_gap"], r["elapsed"]))[:5]
    print("\nTop-5 combinações:")
    print(_HEADER)
    print(_SEP)
    for r in top5:
        gap_strs = [f"{g:.2f}%" for g in r["gaps"]]
        print(_COL.format(
            f"{r['cooling_rate']:.3f}",
            f"{r['t_mult']:.2f}",
            str(r["markov_factor"]),
            gap_strs[0],
            gap_strs[1],
            f"{r['avg_gap']:.2f}%",
            f"{r['elapsed']:.2f}",
        ))


if __name__ == "__main__":
    main()
