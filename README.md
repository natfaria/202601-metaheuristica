# CVRP Solver - Metaheurística

Repositório dedicado ao desenvolvimento de métodos de otimização para a disciplina de Metaheurística (Prof. Antonio Chaves e Prof. Maurício Resende). 

O objetivo principal deste projeto é implementar heurísticas construtivas, buscas locais e, futuramente, metaheurísticas (como VNS/GRASP) para solucionar instâncias clássicas do *Capacitated Vehicle Routing Problem* (CVRP), com foco inicial nas instâncias do Grupo A (Augerat et al.) disponíveis na [CVRPLIB](https://galgos.inf.puc-rio.br/cvrplib/en/instances).

---

## 🏗️ Estrutura do Projeto

A arquitetura do código segue as melhores práticas de Engenharia de Software para *solvers* acadêmicos. Para manter a compatibilidade com a literatura da área, **arquivos, classes e variáveis estão em Inglês**, enquanto **comentários, docstrings e este README estão em Português**.

```text
202601-METAHEURISTICA/
├── instances/              # Diretório contendo os arquivos brutos das instâncias (.vrp)
│   ├── A/                  # Instâncias do Grupo A (Augerat et al.)
│   └── ...                 # (Futuros grupos de instâncias)
│
├── solutions/              # Diretório para salvar os logs e rotas das melhores soluções (.sol)
│
├── src/                    # Código-fonte do otimizador
│   ├── parser.py           # Leitura do arquivo e extração dos dados físicos (ProblemInstance)
│   ├── solution.py         # Estrutura de dados do estado atual (Classe Solution)
│   ├── construction.py     # Heurísticas construtivas (ex: Clarke & Wright Savings)
│   ├── local_search.py     # Estruturas de vizinhança (2-Opt, Swap, Shift)
│   └── main.py             # Orquestrador principal e cronômetro da competição
│
└── README.md               # Documentação do projeto