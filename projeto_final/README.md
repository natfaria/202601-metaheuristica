# Projeto Final CAP UNIFESP

Este diretório contém o projeto final da disciplina, com pipeline de dados e preparação de instâncias para o problema de alocação de salas / eventos para a UNIFESP.

O trabalho está organizado como um pipeline de processamento de dados, incluindo limpeza, transformação e construção de instâncias processadas.

## Estrutura

```text
projeto_final/
├── arquivos_entrada/    # arquivos de entrada originais fornecidos
├── data/                # dados brutos, interim e processados
│   ├── interim/         # dados limpos e normalizados
│   ├── interim_ok/      # versão final dos dados intermediários
│   ├── processed/       # dados prontos para modelagem
│   └── raw/             # dados brutos originais
├── referencias/         # documentação do projeto final
├── src/                 # código do pipeline e construção de instâncias
│   ├── build_data.py    # geração de dados interim a partir do raw
│   ├── cleaning.py      # limpeza e transformação de dados
│   ├── dataset.py       # geração de datasets e objetos de instância
│   ├── decoder.py       # decodificação de formatos específicos
│   ├── features.py      # construção de atributos e features
│   ├── loader.py        # leitura e carregamento de dados
│   ├── main.py          # orquestrador do pipeline
│   └── models.py        # definição de modelos e estruturas
```

## Como executar

1. Ative o ambiente virtual:

```bash
source metaheuristica2026/bin/activate
```

2. Execute o pipeline do projeto final:

```bash
python projeto_final/main.py
```

3. O `main.py` realiza:
   - geração de dados interim a partir dos arquivos raw
   - construção de instancia processada
   - exibição de exemplos carregados

## Observações

- O pipeline usa caminhos relativos para `data/raw`, `data/interim` e `data/processed`.
- A saída principal é o objeto de instância processada no `projeto_final/src/features.py`.
