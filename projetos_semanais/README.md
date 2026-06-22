# Projetos Semanais: Benchmark de Metaheurísticas para CVRP

Implementação completa de **9 metaheurísticas** para o *Capacitated Vehicle Routing Problem* (CVRP), com testes de robustez e análise estatística.

## Algoritmos Implementados

| Algoritmo | Tipo | Status |
|-----------|------|--------|
| **GA** | Algoritmo Genético | ✅ |
| **BRKGA** | Biased Random-Key GA | ✅ |
| **SA** | Simulated Annealing | ✅ |
| **VNS** | Variable Neighborhood Search | ✅ |
| **ILS** | Iterated Local Search | ✅ |
| **ALNS** | Adaptive Large Neighborhood Search | ✅ |
| **ACO** | Ant Colony Optimization | ✅ |
| **GRASP** | Greedy Randomized Adaptive Search | ✅ |
| **Tabu** | Tabu Search | ✅ |

## Instâncias de Teste

- **Grupo A** (Augerat): 27 instâncias (n: 32 a 80 clientes)
- **Grupo B** (Augerat): 23 instâncias (n: 31 a 78 clientes)
- **Total**: 50 instâncias com valor ótimo (BKS) conhecido

## Estrutura do Diretório

```text
projetos_semanais/
├── instances/              # Instâncias CVRP (50 totais)
│   ├── A/                  # Grupo A: 27 instâncias + BKS (.vrp, .sol)
│   └── B/                  # Grupo B: 23 instâncias + BKS (.vrp, .sol)
├── reports/                # Resultados de execuções
│   ├── <num>_runs/         # Ex: 25_runs/, 50_runs/ (CSVs com resultados)
│   └── *.csv               # Análises consolidadas (legado)
├── solutions/              # Soluções geradas por algoritmo
│   ├── ga/
│   ├── brkga/
│   ├── sa/
│   ├── vns/
│   ├── ils/
│   ├── alns/
│   ├── aco/
│   ├── grasp/
│   └── tabu_search/
├── src/                    # Código-fonte
│   ├── ga.py              # Algoritmo Genético
│   ├── brkga.py           # BRKGA
│   ├── sa.py              # Simulated Annealing
│   ├── vns.py             # VNS
│   ├── ils.py             # Iterated Local Search
│   ├── alns.py            # ALNS
│   ├── aco.py             # Ant Colony Optimization
│   ├── grasp.py           # GRASP
│   ├── tabu_search.py     # Tabu Search
│   ├── construction.py    # Métodos construtivos
│   ├── parser.py          # Parser de instâncias
│   ├── solution.py        # Classe de solução
│   ├── objective.py       # Funções objetivo
│   ├── local_search.py    # Operadores de vizinhança
│   ├── main_*.py          # Runners individuais
│   ├── cli/               # Interface de linha de comando
│   ├── algorithms/        # Modelos de algoritmos
│   └── utils.py           # Utilitários
├── robustness_test.py     # ⭐ TESTE DE ROBUSTEZ (executa todos os algoritmos)
├── robustness_config.py   # ⭐ CONFIGURADOR interativo de testes
├── compare_results.py     # Análise comparativa de resultados
├── deep_analysis.py       # Análise estatística profunda
├── requirements.txt       # Dependências Python
└── README.md             # Este arquivo
```

## Arquitetura de Código (Resumo)

O projeto segue uma arquitetura em camadas, com separacao entre modelo de dados, operadores e motores de algoritmo:

- Camada de dados e custo:
  - `src/parser.py`: classe `ProblemInstance` e leitura de `.vrp/.sol`
  - `src/solution.py`: classe `Solution` (rotas, demandas, viabilidade)
  - `src/objective.py`: custo de rota e custo total
- Camada de operadores:
  - `src/construction.py`: construcao inicial (Clarke & Wright e variantes)
  - `src/local_search.py`: `run_2opt`, `run_shift`, `run_or_opt`, `run_swap`, `run_2opt_star`
  - `src/perturbation.py`: `double_bridge`
  - `src/decoders.py`: conversoes giant-tour e split
- Camada de metaheuristicas:
  - `src/ga.py`, `src/brkga.py`, `src/sa.py`, `src/vns.py`, `src/ils.py`, `src/alns.py`, `src/aco.py`, `src/grasp.py`, `src/tabu_search.py`
  - Em geral, cada modulo expoe uma classe com metodo `solve(problem, time_limit, **kwargs)` para interface uniforme de benchmark.
- Camada de execucao e relatorios:
  - `src/main_*.py`: runners por algoritmo
  - `robustness_test.py` e `robustness_config.py`: execucao em larga escala e cenarios de robustez
  - `src/utils.py`: escrita de CSV e formatacao de resultados

Documento tecnico completo da estrutura:
- `docs/ESTRUTURA_PROJETO_ARQUIVOS_CLASSES_METODOS.md`

## 🚀 Como Executar

### Setup Inicial

```bash
# Ativar ambiente virtual da raiz do repositório
source 2026mh/bin/activate

# Instalar dependências (se necessário)
pip install -r projetos_semanais/requirements.txt
```

### 1️⃣ Teste de Robustez Completo (⭐ Recomendado)

**Modo Interativo com Menu:**
```bash
cd projetos_semanais
python robustness_config.py
```

Escolha uma estratégia:
- `[1]` **BALANCEADA** (padrão): 25 instâncias × 30 rodadas = 6.750 tarefas (~7-9h)
- `[2]` **MÁXIMA**: 50 instâncias × 30 rodadas = 13.500 tarefas (~12-16h)
- `[3]` **OTIMIZADA**: 50 instâncias × 20 rodadas = 9.000 tarefas (~8-11h)
- `[4]` **RÁPIDA**: 15 instâncias × 20 rodadas = 2.700 tarefas (~3-4h)
- `[5]` **CUSTOMIZADA**: Escolha números específicos

**Modo Direto (usa configuração padrão: 25 inst, 30 rodadas):**
```bash
python robustness_test.py
```

**Saída:**
- CSVs em `reports/25_runs/` (ou outro número de instâncias)
- Cada arquivo: `GA.csv`, `BRKGA.csv`, ..., `Tabu.csv`
- Formato: `run | algorithm | instance | n | k | bks | fo | time_s | feasible`
- Resumo consolidado: `RESUMO.csv`

### 2️⃣ Executar Algoritmo Individual

```bash
# Algoritmo Genético
python src/main_ga.py

# BRKGA
python src/main_brkga.py

# Simulated Annealing
python src/main_sa.py

# Variable Neighborhood Search
python src/main_vns.py

# E assim por diante... (main_ils.py, main_alns.py, main_aco.py, main_grasp.py, main_tabu_search.py)
```

### 3️⃣ Análise de Resultados

```bash
# Comparação detalhada de resultados
python compare_results.py

# Análise estatística profunda
python deep_analysis.py

# Análise abrangente de todas as instâncias
python analyze_all_instances.py
```

## 📊 Sobre BKS (Best Known Solution)

Cada instância possui dois arquivos:
- **`.vrp`**: Definição da instância + BKS no COMMENT
  ```
  COMMENT : (Augerat et al, No of trucks: 5, Optimal value: 822)
  ```
- **`.sol`**: Solução ótima com rotas
  ```
  Route #1: 17 24 35 37 34 26 11 8
  Cost 822
  ```

Os testes de robustez extraem automaticamente o BKS de ambas as fontes (prioriza `.sol`).

## 🎯 Formato dos Resultados

### CSV Individual por Algoritmo
```csv
run,algorithm,instance,n,k,bks,fo,time_s,feasible
0,GA,A-n32-k5,32,5,822.0,850.2,5.23,1
1,GA,A-n32-k5,32,5,822.0,851.1,5.18,1
...
```

### RESUMO.csv Consolidado
```csv
algoritmo,viáveis,média,std,mín,máx,tempo_médio
ACO,750/750,1050.3,45.2,900.0,1200.5,4.32
ALNS,750/750,890.2,12.1,850.0,950.3,6.12
...
```

## 🔍 Observações

- ✅ **Early Stopping**: Algoritmos interrompem ao encontrar BKS (configurável)
- ✅ **Paralelização**: Teste de robustez usa `ProcessPoolExecutor` (máxima utilização de CPU)
- ✅ **Salvamento Incremental**: CSVs atualizados em tempo real
- ✅ **Validação**: Cada solução verifica viabilidade (capacidade + demandas)
- ⚠️ **Time Limit**: Padrão N por instância (adaptável por tamanho)

## 💡 Dicas de Uso

### Para Teste Rápido 
```bash
cd projetos_semanais
python robustness_config.py  # Escolha [4] RÁPIDA (~3-4h)
```

### Para Análise Acadêmica (Dissertação)
```bash
python robustness_config.py  # Escolha [1] BALANCEADA (padrão: 25 inst, 30 rodadas)
```

### Para Máxima Robustez
```bash
python robustness_config.py  # Escolha [2] MÁXIMA (50 inst, 30 rodadas, ~12-16h)
# Ou rodar overnight com [3] OTIMIZADA (50 inst, 20 rodadas, ~8-11h)
```

### Visualizar Resultados (Python)
```python
import pandas as pd

# Carregar resultados de um algoritmo
df = pd.read_csv("reports/25_runs/GA.csv")

# Agrupar por instância
by_instance = df.groupby("instance")["fo"].agg(["mean", "std", "min", "max"])

# Calcular gap relativo
df["gap"] = (df["fo"] - df["bks"]) / df["bks"] * 100
```

## 📚 Referências

- **CVRPLIB**: http://cvrplib.ucc.ie/
- **Augerat Instances**: Benchmark clássico de CVRP
- **Algoritmos**: Baseados em literatura canônica (Lin-Kernighan, Christofides, Pulido et al.)

## 📝 Logs e Verificação

Para debug de execução:
```bash
# Ver logs detalhados de um teste
tail -f reports/25_runs/RESUMO.csv

# Listar CSVs gerados
ls -lh reports/25_runs/
```

---

**Última atualização**: Junho 2026  
**Autora**: Natalia  
**Status**: Funcional com 9 metaheurísticas implementadas
