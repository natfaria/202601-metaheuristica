# Fluxo do Projeto Final e Funcionamento da Solução Inicial

Este documento descreve o funcionamento do projeto `projeto_final`, a arquitetura dos principais arquivos, todas as restrições aplicadas e o passo a passo da geração da solução inicial.

## Resumo Executivo

O projeto `projeto_final` transforma dados brutos de agendamento em uma instância de alocação de salas, gera uma solução inicial viável por heurística construtiva e, em seguida, otimiza essa solução usando Simulated Annealing. O fluxo principal inclui preparação de dados, construção de um decoder de horários, avaliação de custos, inserção forçada de eventos não alocados e execução de uma metaheurística.

## Índice

- [1. Arquitetura geral do projeto](#1-arquitetura-geral-do-projeto)
- [2. Fluxo principal](#2-fluxo-principal)
  - [2.1 Pipeline de dados](#21-pipeline-de-dados)
  - [2.2 Otimizador](#22-otimizador)
- [3. Arquivos e suas responsabilidades](#3-arquivos-e-suas-responsabilidades)
- [4. Todas as restrições do problema](#4-todas-as-restrições-do-problema)
- [5. Como a solução inicial funciona](#5-como-a-solução-inicial-funciona)
- [6. Como a solução inicial é salva](#6-como-a-solução-inicial-é-salva)
- [7. Pontos de integração](#7-pontos-de-integração)
- [8. Observações finais](#8-observações-finais)

## Arquitetura do projeto (diagrama)

```text
arquivos_entrada/         dados brutos e fontes
       |
       v
data/interim/   -> limpeza e normalização
       |
       v
data/processed/ -> artefatos finais
       |                 |
       v                 v
src/loader.py        src/main.py
       |                 |
       v                 v
   objetos de domínio   heurística + SA
       |                 |
       v                 v
    solução inicial   solução otimizada
       |                 |
       v                 v
 solutions/init/   solutions/optimized/
```

## 1. Arquitetura geral do projeto

O projeto está dividido em duas camadas principais:

- `arquivos_entrada/`: dados originais fornecidos pela secretaria e arquivos auxiliares.
- `data/`: dados de entrada e instâncias processadas.
  - `data/raw/`: dados brutos originais.
  - `data/interim/`: dados limpos e normalizados do pipeline de preparação.
  - `data/processed/`: artefatos finais usados pelo motor de alocação.
- `src/`: código da preparação de dados e do otimizador.
- `solutions/`: resultados gerados.
  - `solutions/init/`: solução inicial e arquivos de alocação pré-otimização.
  - `solutions/optimized/`: saída do Simulated Annealing.
- `documentos/`: documentação do projeto.

## 2. Fluxo principal

### 2.1 Pipeline de dados

O pipeline de dados gera a instância que será otimizada:

1. `src/build_data.py` é o orquestrador do pipeline.
2. `src/data_pipeline/dataset.py` achata e transforma os agendamentos brutos em eventos atomizados.
3. `src/data_pipeline/features.py` gera os artefatos processados finais:
   - `salas_processadas.csv`
   - `eventos_processados.csv`
   - `distancias.csv`
   - `criterio_elevador_processed.csv`
4. `src/loader.py` lê esses arquivos processados e constrói objetos de domínio (`Sala`, `Evento`, `Horario`).

### 2.2 Otimizador

O fluxo de otimização principal está em `src/main.py`:

1. Carrega dados processados com `DataLoader`.
2. Inicializa o `TimetableDecoder` com salas, horários e eventos.
3. Gera uma solução inicial com `construir_solucao_inicial` de `src/construction.py`.
4. Avalia o custo da solução inicial com `calcular_custo` de `src/objective.py`.
5. Executa inserção forçada de eventos não alocados (relaxando capacidade quando necessário).
6. Calcula a temperatura inicial do SA com `calcular_temperatura_inicial_ben_ameur` de `src/sa.py`.
7. Executa `simulated_annealing` para otimizar a solução.
8. Salva os resultados em CSV e gera relatórios.

## 3. Arquivos e suas responsabilidades

### Código de alto nível

- `src/main.py`
  - Ponto de entrada do motor de metaheurística.
  - Carrega dados, gera solução inicial, avalia, força alocação e executa SA.

- `src/build_data.py`
  - Orquestra a preparação dos dados raw → interim → processed.
  - Gera a matriz de distâncias e critérios de elevador.

### Representação de dados

- `src/models.py`
  - Define `Sala`, `Evento` e `Horario`.
  - Contém campos como `recursos`, `tipo`, `nivel_curso`, `sala_pinada` e `alocacao_historica`.

### Leitura e carregamento

- `src/loader.py`
  - Lê CSVs processados.
  - Constrói objetos do domínio usados pelo decoder.
  - Normaliza campos como `capacidade`, `andar`, `recursos`, `periodo`, `sala_pinada`.

### Construção da solução inicial

- `src/construction.py`
  - Implementa a heurística construtiva principal.
  - Trata `sala_pinada`, pares prático/teórico e alocação best-fit.
  - Retorna relatório de alocados, não alocados e grupos parciais.

### Representação de solução

- `src/decoder.py`
  - Contém `TimetableDecoder`.
  - Representa a solução com:
    - `matriz_alocacao` (sala × slot).
    - `matriz_professores` (professor × slot).
    - `matriz_prof_sala` (professor × slot para custo de deslocamento).
    - `alocacao_atual`.
    - `pinados`.
    - `grupos`.
  - Possui métodos `alocar_evento` e `desalocar_evento`.

### Função objetivo e penalidades

- `src/objective.py`
  - Avalia violação de restrições hard e soft.
  - Prepara estruturas temporais com `preparar_slots`.
  - Calcula `violacoes_hard` e `custo_soft`.
  - Inclui custo de deslocamento docente entre slots (`SC5`).

- `src/constraints.py`
  - Define as funções de validação das restrições.
  - Define pesos `PESO_SC1` a `PESO_SC5`.

### Simulated Annealing

- `src/sa.py`
  - Define o loop de SA (`simulated_annealing`).
  - Usa movimentos de vizinhança `shift`, `swap` e `insert`.
  - Calcula temperatura inicial pelo método de Ben Ameur.

### Relatórios e saída

- `src/utils/reports.py`
  - Gera e salva CSVs de solução.
  - Cria relatórios textuais com contagens e violações.

### Pipeline de preparação

- `src/data_pipeline/dataset.py`
  - `processar_salas_para_interim`: limpa inventário de salas.
  - `processar_agendamentos_para_interim`: achata linhas de agendamento em eventos atômicos.

- `src/data_pipeline/features.py`
  - Gera o CSV final de salas e eventos.
  - Detecta pinning de sala para pares disciplina/professor.
  - Constrói a matriz de distâncias e critérios de elevador.

- `src/data_pipeline/cleaning.py`
  - Contém funções de normalização de horários, recursos e turmas.

## 4. Todas as restrições do problema

### Restrições Hard (HC)

- `HC0` — Evento não alocado.
  - Penalidade tratada em `src/objective.py` como custo muito alto.
- `HC1` — Sala ocupada por no máximo um evento por timeslot.
- `HC2` — Professor não pode ter dois agrupadores diferentes no mesmo timeslot.
- `HC3` — Capacidade da sala deve ser suficiente para o evento.
- `HC4` — Recurso exigido pelo evento deve estar presente na sala.
- `HC5` — Tipo de sala deve ser compatível com o recurso exigido.
- `HC6` — Eventos com `sala_pinada` devem ser alocados na sala fixa obrigatória.
- `HC7` — Sala TALIM só pode receber eventos de pós-graduação.

### Restrições Soft (SC)

- `SC1` — Preferência por alocação histórica de sala.
- `SC2` — Penalidade por superlotação.
- `SC3` — Penalidade por sala muito grande para a turma.
- `SC4` — Preferência por alocação em unidade histórica / mesma unidade.
- `SC5` — Minimizar deslocamento docente entre aulas no mesmo dia.

### Pesos de penalidade

- `PESO_SC1 = 5`
- `PESO_SC2 = 3`
- `PESO_SC3 = 1`
- `PESO_SC4 = 2`
- `PESO_SC5 = 1`
- Penalidade hard usa multiplicador `PESO_HC = 10_000` em `src/objective.py`.
- `HC0` também recebe penalidade fixa `PESO_HC0 = 10` para eventos não alocados.

## 5. Como a solução inicial funciona

### Passo a passo da heurística de `src/construction.py`

1. Inicializa variáveis e verificações defensivas:
   - `eventos_alocados`
   - `nao_alocados`
   - `grupos_parciais`

2. Fase 1: pré-alocação de eventos com `sala_pinada` (HC6)
   - Para cada evento com `sala_pinada`, tenta alocar no slot fixo.
   - Verifica disponibilidade de sala (`HC1`) e conflito de professor (`HC2`).
   - Se a sala estiver ocupada por outro evento não pinado, desaloca o ocupante e aloca o pinado.
   - Se a sala pinada não existe, registra como não alocado.

3. Fase 2: agrupar eventos restantes por slot e alocar por slot.
   - Agrupa eventos restantes por `(dia, horario)`.
   - Ordena cada slot em ordem cronológica.
   - Identifica pares prático/teórico sincronizados (mesmo `id_agrupador`, `professor`, `turma`, `slot`).
   - Tenta alocar pares prático/teórico atomisticamente:
     - prático em laboratório compatível.
     - teórico em sala teórica compatível.
     - Ambos devem ser livres no mesmo slot.

4. Para eventos não pareados, aplica LEF + Best Fit:
   - Ordena por `vagas` decrescente (Largest Enrollment First).
   - Para cada evento:
     - Rejeita salas com capacidade insuficiente (`HC3`).
     - Rejeita salas TALIM para graduação (`HC7`).
     - Filtra salas compatíveis por recurso e tipo (`_sala_compativel` para `HC4` e `HC5`).
     - Verifica se a sala está livre no slot (`HC1`).
     - Verifica se o professor está livre no mesmo slot (`HC2`).
     - Escolhe a sala que minimiza `capacidade - vagas` (best fit).

5. Fallback de compatibilidade parcial:
   - Se não houver sala compatível completa, tenta novamente relaxando `HC5` com `_sala_compativel_sem_hc5`.
   - Essa fase permite aceitar violações de tipo de sala quando não há alternativa estritamente válida.

6. Registro de falhas:
   - Se não existe sala com capacidade suficiente, marca `HC3`.
   - Se o problema for conflito de sala/professor, registra `HC1`/`HC2` com detalhes.
   - Eventos com falha são adicionados a `nao_alocados` com `codigo_hc` e motivo.

7. Relatório final da construção:
   - Conta quantos eventos foram alocados.
   - Lista quais permaneceram não alocados.
   - Lista grupos parciais (`grupos_parciais`) em casos de alocações de salas simultâneas incompletas.

### Estratégias e regras especiais

- `sala_pinada` garante prioridade máxima para eventos fixos.
- O algoritmo tenta preservar o pinning mesmo quando a sala está ocupada, desalocando ocupantes não pinados.
- Pares prático/teórico sincronizados são tratados como alocação atômica.
- A heurística é fortemente orientada para minimizar desperdício de capacidade.

## 6. Como a solução inicial é salva

Os arquivos gerados pela etapa inicial em `solutions/init/` são:

- `solucao_inicial_pq.csv`
  - Eventos alocados em salas do Parque Tecnológico.
- `solucao_inicial_talim.csv`
  - Eventos alocados em salas da unidade TALIM.
- `solucao_inicial_forcados.csv`
  - Eventos forçados em salas vazias mesmo sem capacidade suficiente.
- `solucao_inicial_nao_alocados_pos_forca.csv`
  - Eventos que permaneceram não alocados após a inserção forçada.

O processo de inscrição forçada ocorre depois da primeira solução inicial:

- Tenta alocar eventos não alocados com `sala_pinada` em sua sala fixa.
- Para eventos sem sala fixa, busca qualquer sala vazia no mesmo `dia/horario`.
- Ordena salas vazias por diferença de capacidade.
- Aloca ignorando a capacidade quando necessário.

## 7. Pontos de integração

- `src/objective.py` é chamado imediatamente após a solução inicial para avaliar o custo.
- A penalidade de hard constraints é usada para que qualquer solução inviável seja pior que qualquer solução viável.
- O SA em `src/sa.py` só move eventos não pinados.
- `src/utils/reports.py` formata e salva resultados CSV e relatórios textuais.

## 8. Observações finais

- A alocação é baseada em slots fixos de `dia` e `horario` já presentes nos eventos processados.
- O problema não altera horários; a decisão é apenas de sala e manutenção de conflitos de professor.
- O projeto combina um pipeline de dados robusto com uma heurística construtiva inicial e uma otimização posterior de Simulated Annealing.
