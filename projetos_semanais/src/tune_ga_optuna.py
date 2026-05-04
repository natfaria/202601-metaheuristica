"""
tune_ga_optuna.py — Otimização bayesiana de hiperparâmetros do GA via Optuna

Uso (a partir de projetos_semanais/src/):
    python tune_ga_optuna.py

Minimiza a média do GAP (%) nas instâncias representativas.
"""

import time

import optuna

from construction import clarke_wright
from parser import read_vrp_instance
from ga import run_genetic_algorithm

# ---------------------------------------------------------------------------
# Configuração
# ---------------------------------------------------------------------------
INSTANCE_PATHS = [
    "projetos_semanais/instances/A/A-n32-k5.vrp",
    "projetos_semanais/instances/A/A-n45-k6.vrp",
    "projetos_semanais/instances/A/A-n61-k9.vrp",
]

N_TRIALS = 30
SEED = 42

# ---------------------------------------------------------------------------
# Pré-carregamento — feito uma única vez, fora da função objetivo
# ---------------------------------------------------------------------------
print("Carregando instâncias e construindo soluções iniciais C&W…")
_instances = []
for path in INSTANCE_PATHS:
    problem = read_vrp_instance(path)
    sol_cw = clarke_wright(problem)
    _instances.append((problem, sol_cw))
    print(f"  {problem.name:<22} CW={sol_cw.total_cost} opt={problem.optimal_value}")

print()

# ---------------------------------------------------------------------------
# Função objetivo
# ---------------------------------------------------------------------------

def objective(trial: optuna.Trial) -> float:
    pop_factor = trial.suggest_float("pop_factor", 0.8, 2.0)
    gen_factor = trial.suggest_float("gen_factor", 1.0, 5.0)
    stagn_factor = trial.suggest_float("stagn_factor", 0.5, 2.0)
    mutation_rate = trial.suggest_float("mutation_rate", 0.04, 0.14)

    gaps = []
    for problem, sol_cw in _instances:
        N = problem.dimension - 1
        pop_size = max(4, min(120, int(pop_factor * N)))
        generations = max(5, int(gen_factor * N))
        stagnation_limit = max(2, int(stagn_factor * N))

        sol_ga, _, _, _ = run_genetic_algorithm(
            problem,
            sol_inicial=sol_cw,
            pop_size=pop_size,
            generations=generations,
            mutation_rate=mutation_rate,
            stagnation_limit=stagnation_limit,
            tournament_size=3,
            seed=SEED,
        )

        opt = problem.optimal_value
        gap = (sol_ga.total_cost - opt) / opt * 100.0 if opt else 0.0
        gaps.append(gap)

    avg_gap = sum(gaps) / len(gaps)
    gap_str = "  ".join(f"{g:.2f}%" for g in gaps)
    print(
        f"Trial {trial.number:>7} | "
        f"pop_factor={pop_factor:.2f} gen_factor={gen_factor:.2f} "
        f"stagn_factor={stagn_factor:.2f} mut={mutation_rate:.3f} | "
        f"GAPs: [{gap_str}] | avg={avg_gap:.2f}%"
    )
    return avg_gap


# ---------------------------------------------------------------------------
# Estudo Optuna
# ---------------------------------------------------------------------------
optuna.logging.set_verbosity(optuna.logging.WARNING)

print(f"Iniciando otimização bayesiana — {N_TRIALS} trials\n")
print(f"{'Trial':>7} | {'Parâmetros':<56} | avg_gap")
print("-" * 90)

t0_total = time.time()

study = optuna.create_study(direction="minimize")
study.optimize(objective, n_trials=N_TRIALS)

elapsed_total = time.time() - t0_total

# ---------------------------------------------------------------------------
# Resultado final
# ---------------------------------------------------------------------------
sep = "=" * 60
print(f"\n{sep}")
print("  MELHOR COMBINAÇÃO ENCONTRADA")
print(sep)
for param, value in study.best_params.items():
    if isinstance(value, float):
        print(f"  {param:<20}: {value:.5f}")
    else:
        print(f"  {param:<20}: {value}")
print(f"  {'avg_gap':<20}: {study.best_value:.4f}%")
print(f"  {'tempo total':<20}: {elapsed_total:.1f}s")
print(sep)
