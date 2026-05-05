# Repositório Metaheurística 2026

Este repositório abriga duas frentes distintas:

1. **`projetos_semanais/`** — solver de CVRP para as atividades semanais, com implementações de GA, SA, VNS e BRKGA.
2. **`projeto_final/`** — projeto final CAP/UNIFESP com pipeline de dados, limpeza e construção de instâncias.

Cada frente tem seu próprio README e seus próprios requisitos mínimos. Use os links abaixo para navegar diretamente ao conteúdo de cada projeto.

---

## 📁 Estrutura do Repositório

```text
202601-METAHEURISTICA/
├── metaheuristica2026/      # ambiente virtual Python
├── projeto_final/            # projeto final CAP/UNIFESP
│   ├── arquivos_entrada/
│   ├── data/
│   ├── referencias/
│   └── src/
├── projetos_semanais/        # solver CVRP das atividades semanais
│   ├── instances/
│   ├── referencias/
│   ├── solutions/
│   ├── src/
│   └── requirements.txt
├── README.md                 # este arquivo
└── main.py                   # possível ponto de entrada global
```

## 📘 Documentação por frente

- `projetos_semanais/README.md` — documentação do solver de CVRP, implementação de algoritmos e modo de uso.
- `projeto_final/README.md` — documentação do pipeline CAP, geração de dados e execução do projeto final.

## 🚀 Uso rápido

1. Ative o ambiente virtual:
   ```bash
   source metaheuristica2026/bin/activate
   ```
2. Leia o README do subprojeto correspondente:
   - `projetos_semanais/README.md`
   - `projeto_final/README.md`

> Recomenda-se instalar as dependências apenas para o subprojeto que será utilizado.
