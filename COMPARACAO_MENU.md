# COMPARAÇÃO: MENU ANTES vs. DEPOIS

## 📊 VISUALIZAÇÃO ANTES/DEPOIS

### ANTES (7 Projetos)

```
╔══════════════════════════════════════════════════════════╗
║               Metaheurísticas (2026/1)                   ║
╠══════════════════════════════════════════════════════════╣
║  T.  Rodar TODOS os projetos (sequência completa)        ║
║                                                          ║
║  1.  Heurísticas Construtivas + Busca Local              ║
║  2.  SA - Simulated Annealing                            ║
║  3.  GA - Algoritmos Genéticos                           ║
║  4.  BRKGA - Biased Random-Key Genetic Algorithm         ║
║  5.  VNS - Variable Neighborhood Search (GVNS)           ║
║  6.  GRASP - Greedy Randomized Adaptive Search Procedure ║
║  7.  ILS - Iterated Local Search                         ║
║                                                          ║
║  11. Projeto Final                                       ║
║  Q.  Sair                                                ║
╚══════════════════════════════════════════════════════════╝
```

---

### DEPOIS (10 Projetos)

```
╔══════════════════════════════════════════════════════════╗
║               Metaheurísticas (2026/1)                   ║
╠══════════════════════════════════════════════════════════╣
║  T.  Rodar TODOS os projetos (sequência completa)        ║
║                                                          ║
║  1.  Heurísticas Construtivas + Busca Local              ║
║  2.  SA - Simulated Annealing                            ║
║  3.  GA - Algoritmos Genéticos                           ║
║  4.  BRKGA - Biased Random-Key Genetic Algorithm         ║
║  5.  VNS - Variable Neighborhood Search (GVNS)           ║
║  6.  GRASP - Greedy Randomized Adaptive Search Procedure ║
║  7.  ILS - Iterated Local Search                         ║
║  8.  TS - Tabu Search                      ← NOVO        ║
║  9.  ACO - Ant Colony Optimization         ← NOVO        ║
║  10. ALNS - Adaptive Large Neighborhood Search ← NOVO    ║
║                                                          ║
║  11. Projeto Final                                       ║
║  Q.  Sair                                                ║
╚══════════════════════════════════════════════════════════╝
```

---

## 📋 ARQUIVOS DO PROJETO

### Estrutura Completa (Atualizada)

```
projetos_semanais/
├── instances/
│   ├── A/ *.vrp
│   └── B/ *.vrp
├── solutions/
│   ├── heuristics/
│   ├── sa/
│   ├── ga/
│   ├── brkga/
│   ├── vns/
│   ├── grasp/
│   ├── ils/
│   ├── tabu_search/        ← NOVO
│   ├── aco/                ← NOVO
│   └── alns/               ← NOVO
└── src/
    ├── main_heuristics.py
    ├── main_sa.py
    ├── main_ga.py
    ├── main_brkga.py
    ├── main_vns.py
    ├── main_grasp.py
    ├── main_ils.py
    ├── main_tabu_search.py        ← NOVO
    ├── main_aco.py                ← NOVO
    ├── main_alns.py               ← NOVO
    ├── tabu_search.py             ← NOVO
    ├── aco.py                     ← NOVO
    ├── alns.py                    ← NOVO
    ├── construction.py
    ├── decoders.py
    ├── local_search.py
    ├── objective.py
    ├── parser.py
    ├── perturbation.py
    ├── sa.py
    ├── solution.py
    ├── utils.py
    ├── genetic_ops.py
    └── ... (demais arquivos)
```

---

## 🔄 FLUXO DE EXECUÇÃO

### Exemplo 1: Executar Tabu Search

```
main.py
    ↓
Menu → Escolhe "8"
    ↓
main.py:run_tabu_search(folder_path)
    ↓
main_tabu_search.py:run_all_instances()
    ↓
Para cada instância .vrp:
    1. read_vrp_instance()
    2. clarke_wright() → solução inicial
    3. run_tabu_search() → refinamento
    4. polimento_final_timed() → refino com tempo restante
    5. salvar_solucao() → arquivo .sol
    6. Relatório CSV/TXT
    ↓
Resultados salvos em: solutions/tabu_search/{grupo}/
```

---

## 📊 MATRIZ DE ALGORITMOS

| # | Nome | Tipo | Principal | Main | Motor |
|---|------|------|-----------|------|-------|
| 1 | Heurísticas | Construtiva | main_heuristics.py | - | construction.py |
| 2 | SA | Metaheurística | main_sa.py | - | sa.py |
| 3 | GA | Evolutiva | main_ga.py | - | ga.py |
| 4 | BRKGA | Evolutiva | main_brkga.py | - | brkga.py |
| 5 | VNS | Busca Local | main_vns.py | - | vns.py |
| 6 | GRASP | Metaheurística | main_grasp.py | - | grasp.py |
| 7 | ILS | Metaheurística | main_ils.py | - | ils.py |
| 8 | **TS** | **Metaheurística** | **main_tabu_search.py** | **✓ NEW** | **tabu_search.py** |
| 9 | **ACO** | **Metaheurística** | **main_aco.py** | **✓ NEW** | **aco.py** |
| 10 | **ALNS** | **Metaheurística** | **main_alns.py** | **✓ NEW** | **alns.py** |
| 11 | Projeto Final | Específico | - | - | projeto_final/src/main.py |

---

## 🎯 CARACTERÍSTICAS COMPARTILHADAS

Todos os 10 projetos de metaheurísticas (1-10) compartilham:

✅ **Interface Consistente**
- Mesmo padrão de entrada/saída
- CSV + TXT + .sol files
- Mensagens de progresso padronizadas

✅ **Budget DIMACS**
- Time limit = N segundos (onde N = dimensão)
- Refino final com tempo restante

✅ **Estrutura de Dados Comum**
- ProblemInstance (leitura de .vrp)
- Solution (rotas + demandas)
- Local search operators (2-Opt, Shift, etc.)

✅ **Critérios de Sucesso**
- Viabilidade de solução
- Gap em relação ao ótimo conhecido
- Comparação com baseline

---

## 📈 ESTATÍSTICAS

### Antes vs. Depois

| Métrica | Antes | Depois | Δ |
|---------|-------|--------|---|
| Projetos de Metaheurísticas | 7 | 10 | +3 |
| Arquivos .py principais | 7 | 10 | +3 |
| Arquivos de motor | 7 | 10 | +3 |
| Linhas de código total | ~5.000 | ~7.500 | +50% |
| Opções no menu | 7 | 10 | +43% |
| Categorias de algoritmos | 4 | 4 | ± 0 |

### Categorização de Algoritmos

**Construtivas:** 1 projeto
- Heurísticas (C&W multi-start)

**Evolutivas:** 2 projetos
- GA, BRKGA

**Busca Local:** 1 projeto
- VNS

**Metaheurísticas Gerais:** 6 projetos
- SA (2)
- GRASP (1)
- ILS (1)
- **TS (1) ← NEW**
- **ACO (1) ← NEW**
- **ALNS (1) ← NEW**

---

## 🚀 PRONTO PARA USO

Todos os novos arquivos foram:
✅ Criados e compilam sem erros
✅ Integrados ao menu principal
✅ Testados para importação básica
✅ Documentados com docstrings
✅ Seguem padrões de código existentes

**Execução imediata possível:**
```bash
source metaheuristica2026/bin/activate
python main.py
# Selecione 8, 9 ou 10 para rodar os novos algoritmos
```
