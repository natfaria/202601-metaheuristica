"""
tune_sa_optuna.py — Otimização Bayesiana de hiperparâmetros do SA via Optuna

Uso (a partir de projetos_semanais/src/):
    python tune_sa_optuna.py

Minimiza a média do GAP (%) nas três instâncias-alvo ao longo de 50 trials.
"""

import optuna
import time

from construction import clarke_wright
from parser import read_vrp_instance
from sa import run_simulated_annealing

# ---------------------------------------------------------------------------
# Configuração
# ---------------------------------------------------------------------------
INSTANCE_PATHS = [
    "projetos_semanais/instances/A/A-n45-k6.vrp",
    "projetos_semanais/instances/A/A-n61-k9.vrp",
    "projetos_semanais/instances/A/A-n80-k10.vrp",
]

N_TRIALS = 50
SEED = 42

# ---------------------------------------------------------------------------
# Pré-carregamento — feito uma única vez, fora da função objetivo
# ---------------------------------------------------------------------------
print("Carregando instâncias e construindo soluções iniciais C&W…")
_instances: list[tuple] = []
for _path in INSTANCE_PATHS:
    _problem = read_vrp_instance(_path)
    _sol_cw = clarke_wright(_problem)
    _instances.append((_problem, _sol_cw))
    print(f"  {_problem.name:<20}  CW={_sol_cw.total_cost}  opt={_problem.optimal_value}")

print()

# ---------------------------------------------------------------------------
# Função objetivo
# ---------------------------------------------------------------------------
def objective(trial: optuna.Trial) -> float:
    cooling_rate = trial.suggest_float("cooling_rate", 0.995, 0.999)
    t_mult       = trial.suggest_float("t_mult",       0.05,  0.20)
    markov_factor = trial.suggest_int("markov_factor", 10, 80)

    gaps: list[float] = []
    for problem, sol_cw in _instances:
        t_initial = sol_cw.total_cost * t_mult
        sa_sol = run_simulated_annealing(
            sol_cw,
            T_initial=t_initial,
            cooling_rate=cooling_rate,
            markov_factor=markov_factor,
            seed=SEED,
        )
        opt = problem.optimal_value
        gap = (sa_sol.total_cost - opt) / opt * 100.0 if opt else 0.0
        gaps.append(gap)

    avg_gap = sum(gaps) / len(gaps)

    # Print customizado por trial
    gap_str = "  ".join(f"{g:.2f}%" for g in gaps)
    print(
        f"Trial {trial.number:>3} | "
        f"cr={cooling_rate:.4f}  tm={t_mult:.3f}  mf={markov_factor:>3} | "
        f"GAPs: [{gap_str}] | "
        f"avg={avg_gap:.2f}%"
    )

    return avg_gap


# ---------------------------------------------------------------------------
# Estudo Optuna
# ---------------------------------------------------------------------------
optuna.logging.set_verbosity(optuna.logging.WARNING)

print(f"Iniciando otimização bayesiana — {N_TRIALS} trials\n")
print(f"{'Trial':>5} | {'Parâmetros':<42} | {'GAPs por instância':<36} | avg")
print("-" * 100)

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
