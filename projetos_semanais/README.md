# Projetos Semanais CVRP

Este diretório reúne a implementação do solucionador de *Capacitated Vehicle Routing Problem* (CVRP) utilizada nas atividades semanais.

O foco principal é em heurísticas e metaheurísticas clássicas para instâncias do Grupo A (Augerat) da CVRPLIB, incluindo:

- Algoritmo Genético simples (GA)
- Simulated Annealing (SA)
- Variable Neighborhood Search (VNS)
- Biased Random-Key Genetic Algorithm (BRKGA)
- Métodos construtivos e busca local leve

## Estrutura

```text
projetos_semanais/
├── instances/        # arquivos .vrp de instâncias CVRP
├── solutions/        # soluções geradas e logs de execução
├── referencias/      # documentação, análises e relatórios
├── src/              # código-fonte do solver
│   ├── ga.py         # algoritmo genético e pipeline de evolução
│   ├── sa.py         # simulated annealing
│   ├── vns.py        # VNS + VND para CVRP
│   ├── main_ga.py    # runner para GA
│   ├── main_sa.py    # runner para SA
│   ├── main_vns.py   # runner para VNS
│   ├── main_brkga.py # runner para BRKGA
│   └── ...           # demais utilitários do solver
└── requirements.txt  # dependências Python para este front
```

## Como executar

1. Ative o ambiente virtual à partir da raiz do repositório:

```bash
source metaheuristica2026/bin/activate
```

2. Instale dependências, se ainda não estiverem instaladas:

```bash
pip install -r projetos_semanais/requirements.txt
```

3. Execute o solver desejado:

```bash
python projetos_semanais/src/main_ga.py
python projetos_semanais/src/main_sa.py
python projetos_semanais/src/main_vns.py
python projetos_semanais/src/main_brkga.py
```

## Nota sobre early stopping

Os algoritmos do front semanal foram estruturados para interromper imediatamente quando o ótimo conhecido da instância é encontrado, evitando etapas adicionais de pipeline ou polimento desnecessárias.
