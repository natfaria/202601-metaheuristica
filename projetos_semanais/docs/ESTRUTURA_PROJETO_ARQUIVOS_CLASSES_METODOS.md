# Estrutura do Projeto: Arquivos, Classes e Metodos

## 1. Visao geral
Este projeto implementa um benchmark de metaheuristicas para CVRP com uma arquitetura modular.

A organizacao principal e:
- entrada e leitura de instancias;
- representacao de solucao e funcao objetivo;
- operadores de construcao, busca local, perturbacao e decodificacao;
- motores de algoritmos (GA, BRKGA, SA, VNS, ILS, ALNS, ACO, GRASP, Tabu);
- runners por algoritmo e scripts de robustez/analise.

## 2. Estrutura de pastas (funcional)

```text
projetos_semanais/
├── src/                 # Nucleo do framework de metaheuristicas
├── instances/           # Instancias .vrp e .sol (A/B/X)
├── solutions/           # Solucoes geradas por algoritmo
├── reports/             # Saidas consolidadas (csv, notebooks)
├── docs/                # Documentacao tecnica
├── robustness_test.py   # Execucao massiva para robustez
├── robustness_config.py # Menu de configuracao dos cenarios de teste
└── README.md            # Visao geral e instrucoes
```

## 3. Mapa de modulos do src

### 3.1 Nucleo de dados e custo
- `parser.py`
  - Classe: `ProblemInstance` (dataclass da instancia CVRP).
  - Funcoes principais: `read_vrp_instance`, `read_sol_instance`, `read_vrp_with_sol`.
- `solution.py`
  - Classe: `Solution`.
  - Metodos/propriedades principais:
    - `total_cost` (property)
    - `is_feasible`
    - `extra_vehicles`
    - `get_unvisited_clients`
    - `get_penalized_cost`
    - `clone`
- `objective.py`
  - Funcoes: `get_route_cost`, `get_total_cost`.

### 3.2 Construcao, conversao e perturbacao
- `construction.py`
  - Funcoes: `calculate_savings`, `clarke_wright`, `clarke_wright_lambda`, `multi_start_clarke_wright`, `consolidate_routes_to_k`, `force_feasibility`.
- `decoders.py`
  - Funcoes: `split_prins`, `giant_tour_to_solution`, `solution_to_tour`, `random_keys_to_tour`, `solution_to_keys`, `route_toll`.
- `perturbation.py`
  - Funcao: `double_bridge`.

### 3.3 Busca local e operadores
- `local_search.py`
  - Operadores principais:
    - `run_2opt`
    - `run_shift`
    - `run_or_opt`
    - `run_swap`
    - `run_2opt_star`
  - Auxiliar de polimento temporal:
    - `polimento_final_timed`

### 3.4 Algoritmos (motores)
Cada algoritmo tem um motor com funcao `run_*` e, na maioria, uma classe wrapper com metodo `solve` para interface uniforme.

- `ga.py`
  - Classe: `GA` com metodo `solve`.
  - Motor: `run_genetic_algorithm`.
  - Apoio: `decode_chromosome`, `solution_to_chromosome`, `compute_fitness`.
- `brkga.py`
  - Classe: `BRKGA` com metodo `solve`.
  - Motor: `run_brkga`.
- `sa.py`
  - Classe: `SimulatedAnnealing` com metodo `solve`.
  - Motor: `run_simulated_annealing`.
- `vns.py`
  - Classe: `VNS` com metodo `solve`.
  - Motor: `run_vns`.
- `ils.py`
  - Classe: `ILS` com metodo `solve`.
  - Motor: `run_ils`.
- `alns.py`
  - Classe: `ALNS` com metodo `solve`.
  - Hierarquia de operadores:
    - `DestructionOperator` (base)
    - `RandomDestruction`, `WorstCostDestruction`, `ShawRuinDestruction`, `RouteRemovalDestruction`
    - `RepairOperator` (base)
    - `BestFitRepair`, `ForceInsertionRepair`, `GreedyRepair`
  - Motor: `run_alns`.
- `aco.py`
  - Classes: `PheromoneMat`, `ACO`.
  - Motor: `run_aco`.
- `grasp.py`
  - Classes: `_ElitePool`, `GRASP`.
  - Motor: `run_grasp`.
- `tabu_search.py`
  - Classes: `TabuMove`, `TabuSearch`.
  - Motor: `run_tabu_search`.

### 3.5 Operadores geneticos e utilitarios
- `genetic_ops.py`
  - `order_crossover`, `uniform_crossover`, `mutate_swap`, `mutate_inversion`, `tournament_select`.
- `utils.py`
  - Classe: `CSVReportWriter`.
  - Funcoes: `salvar_solucao`, `is_optimal_reached`, `format_result_line`, `get_result_headers`.

### 3.6 Runners por algoritmo
Arquivos `main_*.py`:
- `main_ga.py`, `main_brkga.py`, `main_sa.py`, `main_vns.py`, `main_ils.py`, `main_alns.py`, `main_aco.py`, `main_grasp.py`, `main_tabu_search.py`, `main_heuristics.py`.

Cada runner centraliza:
- leitura das instancias;
- construcao inicial quando aplicavel;
- chamada do motor;
- salvamento de `.sol` e resultados em csv.

## 4. Padrao de interface dos algoritmos
A maior parte dos algoritmos expoe o mesmo contrato:
- classe com metodo `solve(problem, time_limit=None, **kwargs)`.

Vantagens:
- permite trocar algoritmos mantendo o mesmo chamador;
- simplifica benchmark e robustez (`robustness_test.py`);
- facilita automacao de cenarios e analise comparativa.

## 5. Fluxo de execucao (robustez)

```mermaid
flowchart TD
    A[robustness_config.py] --> B[Define cenario: instancias x rodadas]
    B --> C[robustness_test.py]
    C --> D[Loop paralelo: algoritmo + instancia + run]
    D --> E[algo = ClasseAlgoritmo()]
    E --> F[solution = algo.solve(problem, time_limit)]
    F --> G[Extrai FO / viabilidade / tempo]
    G --> H[Salva CSV por algoritmo]
    H --> I[Consolida relatorios em reports/]
```

## 6. Relacao entre arquivos e responsabilidade
- scripts raiz (`robustness_*`, `compare_*`, `deep_analysis.py`) cuidam de orquestracao e analise.
- `src/` contem logica de negocio e algoritmos.
- `docs/` concentra analises tecnicas para defesa e manutencao.
- `reports/` e `solutions/` armazenam saida reproduzivel de experimentos.

## 7. Guia rapido de navegacao para manutencao
- Se quiser alterar representacao/custo: comece em `solution.py`, `objective.py`, `parser.py`.
- Se quiser alterar vizinhancas: `local_search.py`.
- Se quiser alterar diversificacao: `perturbation.py` e, conforme algoritmo, modulo especifico (`vns.py`, `ils.py`, `alns.py`).
- Se quiser alterar parametros de um algoritmo: arquivo do proprio algoritmo (`ga.py`, `ils.py`, etc.).
- Se quiser alterar formato de resultados: `utils.py` e runners `main_*.py`.
