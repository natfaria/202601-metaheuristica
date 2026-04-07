# CVRP Solver - Metaheurística

Repositório dedicado ao desenvolvimento de métodos de otimização para a disciplina de Metaheurística (Prof. Antonio Chaves e Prof. Maurício Resende). 

O objetivo principal deste projeto é implementar heurísticas construtivas, buscas locais e, futuramente, metaheurísticas (como VNS/GRASP) para solucionar instâncias clássicas do *Capacitated Vehicle Routing Problem* (CVRP), com foco inicial nas instâncias do Grupo A (Augerat et al.) disponíveis na [CVRPLIB](https://galgos.inf.puc-rio.br/cvrplib/en/instances).

---

## 🏗️ Estrutura do Projeto

A arquitetura do código segue as melhores práticas de Engenharia de Software para *solvers* acadêmicos. Para manter a compatibilidade com a literatura da área, **arquivos, classes e variáveis estão em Inglês**, enquanto **comentários, docstrings e este README estão em Português**.

```text
202601-METAHEURISTICA/
├── instances/           # Arquivos brutos das instâncias (.vrp)
│   ├── A/               # Instâncias do Grupo A (Augerat et al.)
│   └── ...              # Outros grupos (B, P, etc.)
│
├── solutions/           # Logs e rotas das melhores soluções (.sol)
│
├── src/                 # Código-fonte
│   ├── parser.py        # Extração de dados físicos (ProblemInstance)
│   ├── objective.py     # Cálculo da Função Objetivo (Custo de rotas)
│   ├── solution.py      # Gerenciamento de estado (Classe Solution)
│   ├── construction.py  # Heurística de Clarke & Wright (Savings)
│   ├── local_search.py  # Operadores de vizinhança (2-Opt, Shift)
│   └── main.py          # Orquestrador e execução principal
│
├── .gitignore           # Filtro de arquivos para o Git
├── requirements.txt     # Dependências do projeto
└── README.md            # Documentação
```

## 🚀 Como Executar

1. **Configurar o ambiente:**
   ```bash
   python -m venv metaheuristica2026
   source metaheuristica2026/bin/activate
   pip install -r requirements.txt
   ````
2. **Executar o otimizador**
   ```bash
   python src/main.py
   ````