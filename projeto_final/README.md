# 🎯 Projeto Final: Sistema de Alocação de Salas e Horários (CAP)

Sistema automático de alocação de salas e horários para a UNIFESP usando meta-heurística (Simulated Annealing).

---

## 📋 Visão Geral

Este projeto implementa uma solução para o **University Course Timetabling Problem (UCTP)** usando:
- **Pipeline de dados**: limpeza, transformação e normalização
- **Heurística construtiva**: geração de solução inicial com estratégia Two-Phase
- **Meta-heurística**: Simulated Annealing para otimização
- **Suporte multi-semestre**: processamento independente de semestres 1 e 2

### Características

✅ **Suporte a múltiplos semestres**: Dados separados para semestres 1 e 2  
✅ **Restrições flexíveis**: Hard constraints (HC) e soft constraints (SC)  
✅ **Otimização eficiente**: Simulated Annealing com estruturas O(1)  
✅ **Reportes detalhados**: Análise de violações e visualizações de alocação  
✅ **Classificação automática**: Resource type inference a partir de keywords

---

## 🚀 Execução Rápida

```bash
source metaheuristica2026/bin/activate
python projeto_final/src/main.py
```

Menu interativo oferece:
- **[0]** Reprocessar dados (raw → processed)
- **[1]** Testar construção inicial
- **[2]** Motor completo (construção + SA)
- **[3]** Gerar visualizações
- **[Q]** Sair

---

## 📁 Estrutura de Diretórios

```
projeto_final/
├── README.md
├── arquivos_entrada/            # Dados originais (UNIFESP)
├── data/
│   ├── raw/                     # Dados brutos
│   ├── interim/                 # Dados limpos
│   └── processed/               # Dados prontos
│       ├── 01/                  # Semestre 1 (445 eventos)
│       ├── 02/                  # Semestre 2 (409 eventos)
│       ├── salas_processadas.csv         (compartilhado)
│       ├── distancias.csv                (compartilhado)
│       └── horarios_disponiveis.csv      (compartilhado)
├── solutions/
│   ├── init/01/, init/02/               # Soluções iniciais
│   ├── optimized/01/, optimized/02/     # Soluções otimizadas (SA)
│   └── visualizations/01/, 02/          # Grades horárias
└── src/
    ├── main.py                  # Orquestrador
    ├── loader.py                # Carregamento de dados
    ├── decoder.py               # Representação da solução
    ├── construction.py          # Heurística construtiva
    ├── objective.py             # Função objetivo
    ├── constraints.py           # Restrições HC/SC
    ├── sa.py                    # Simulated Annealing
    ├── moves.py                 # Operadores de vizinhança
    └── ...
```

---

## 📊 Fluxo de Dados Completo

```
Raw Data (CSVs UNIFESP)
    ↓
[build_data.py] → Normalização, limpeza de texto
    ↓
Interim (limpo, datas normalizadas)
    ↓
[dataset.py] → Feature engineering, inferência de recurso
    ↓
Processed (pronto para otimização)
    ├── eventos_processados.csv (01/ ou 02/)
    ├── salas_processadas.csv
    ├── criterio_elevador_processed.csv
    └── distancias.csv
    ↓
[loader.py] → Objetos de domínio (Sala, Evento, Horario)
    ↓
[construction.py] → Solução Inicial
    • Fase 1: Pré-alocação (sala obrigatória)
    • Fase 2: LEF + Best Fit
    ↓
[TimetableDecoder] → Representação interna
    ├── matriz_alocacao: Sala × Tempo
    ├── alocacao_atual: {evento → (sala, time)}
    ├── grupos: {agrupador → [eventos]}
    └── pinados: {evento → sala_fixa}
    ↓
[objective.py] → Avaliação inicial
    • HC: Penalidades de violação
    • SC: Custo soft (preferências)
    • Fitness = HC + SC
    ↓
[Inserção Forçada] → Aloca não-alocados em salas compatíveis
    ↓
[sa.py] → Simulated Annealing (5M iterações)
    • Movimentos locais
    • Aceitação probabilística
    • Resfriamento gradual
    ↓
Solução Otimizada
    ↓
[Exportação]
    ├── CSVs: solucao_SA_pq.csv, solucao_SA_talim.csv
    ├── Decoder: decoder_otimizado.pkl
    ├── Relatórios: análise de violações
    └── Visualizações: grade horária por sala/professor
```

---

## 🔒 Restrições e Penalidades

### Hard Constraints (HC) — Penalidades em Violações

Cada violação gera uma penalidade. O objetivo minimiza a soma das violações ponderadas.

| HC | Nome | Penalidade | Descrição |
|----|------|-----------|-----------|
| **HC0** | Não-alocação | 100,000 | Evento sem sala atribuída |
| **HC1** | Sala dupla | 50,000 | Duas disciplinas na mesma sala/hora |
| **HC2** | Sala obrigatória | 25,000 | Evento não na sala designada (sala_obrigatoria) |
| **HC6** | TALIM pós-grad | 20,000 | TALIM com undergrad (apenas pós-grad permitido) |
| **HC3** | Tipo incompatível | 5,000 | Sala teórica para lab ou vice-versa |
| **HC4** | Capacidade | 1,000 | Sala muito pequena para turma |
| **HC5** | Recursos | 500 | Sala sem recursos exigidos (computadores, bancada) |

**Hierarquia**: Penalidades em ordem de severidade para guiar a busca.

### Soft Constraints (SC) — Preferências

Minimizadas quando possível (sem violar HC):

| SC | Descrição | Peso |
|----|-----------|-----:|
| **SC1** | Alocação histórica | 5 |
| **SC2** | Superlotação | 3 |
| **SC3** | Sala grande demais | 1 |
| **SC4** | Mesma unidade (PQ/TALIM) | 2 |
| **SC5** | Deslocamento docente | 1 |
| **SC6** | Salas especializadas | 2 |

---

## 📈 Representação da Solução (TimetableDecoder)

```python
decoder = TimetableDecoder(salas, horarios, eventos)

# Estrutura principal: Sala × Tempo × Evento
decoder.matriz_alocacao[id_sala][id_temporal] = id_evento
# Exemplo: decoder.matriz_alocacao['317']['SEG_0900'] = 42

# Índice rápido: Evento → (Sala, Tempo)
decoder.alocacao_atual[42] = ('317', 'SEG_0900')

# Grupos: todos os eventos de uma turma
decoder.grupos['AGR_001'] = [42, 43, ...]

# Matriz auxiliar: Professor × Tempo
decoder.matriz_professores['Prof A']['SEG_0900'] = 'AGR_001'

# Detecção de conflito HC2: O(1)
if decoder.matriz_professores[prof][slot] != None:
    # Professor ocupado

# Salas fixas (pinadas)
decoder.pinados[42] = '317'  # Evento 42 DEVE estar em 317
```

### Vantagens da Representação

| Operação | Complexidade | Justificativa |
|----------|-------------|--|
| Alocar evento | O(1) | Atualiza 4 estruturas com acesso direto |
| Validar HC1 | O(1) | Cheque direto na matriz |
| Validar HC2 | O(1) | Cheque na matriz_professores |
| Calcular distância profes or | O(1) | Acesso direto a matriz_prof_sala |
| Desalocar evento | O(1) | Remove entrada das estruturas |

---

## 📥 Entrada de Dados

### Arquivos Necessários

| Arquivo | Semestre | Função |
|---------|----------|--------|
| `agendamento_1_2026.csv` | 1 | Horários das disciplinas |
| `agendamento_2_2026.csv` | 2 | Horários das disciplinas |
| `criterio_elevador.csv` | Ambos | Critério de eleição para TALIM |
| `dist_matrix.csv` | Ambos | Matriz manual de distâncias |

### Estrutura dos CSVs Processados

**eventos_processados.csv** (por semestre):
```csv
id_evento,id_agrupador,cod_uc,disciplina,professor,turma,vagas,
nivel_curso,dia,horario,recurso_exigido,alocacao_historica,
sala_pinada,sala_obrigatoria,grupo_especifico
```

**salas_processadas.csv** (compartilhado):
```csv
id_sala,nome,capacidade,andar,unidade,tipo,recursos
```

### Tamanho das Instâncias

| Semestre | Eventos | Salas | Horários | Timeslots | Disciplinas |
|----------|--------:|------:|---------:|-----------:|-----------:|
| **01** | 445 | 42 | 30 | ~1,260 | 124 |
| **02** | 409 | 42 | 30 | ~1,260 | 120 |

---

## 📤 Saída de Dados

### Arquivos Gerados por Semestre

#### Solução Inicial (solutions/init/0X/)
```
solucao_inicial_pq.csv              # Eventos em Parque Tecnológico
solucao_inicial_talim.csv           # Eventos em TALIM
solucao_inicial_nao_alocados.csv    # Não alocados antes de força
solucao_inicial_forcados.csv        # Forçados em salas compatíveis
solucao_inicial_nao_alocados_pos_forca.csv  # Ainda não alocados após força
decoder_inicial.pkl                 # Objeto TimetableDecoder
```

#### Solução Otimizada (solutions/optimized/0X/)
```
solucao_SA_pq.csv                   # Eventos em PQ após SA
solucao_SA_talim.csv                # Eventos em TALIM após SA
solucao_SA_nao_alocados.csv         # Não alocados após SA
decoder_otimizado.pkl               # Decoder final
historico_convergencia.json         # Custo vs iteração (para plotar)
relatorio_final.txt                 # Resumo de violações
```

#### Visualizações (solutions/visualizations/0X/)
```
visualizacao_inicial_por_sala_PQ.txt
visualizacao_inicial_por_sala_TALIM.txt
visualizacao_inicial_por_professor.txt
visualizacao_SA_por_sala_PQ.txt
visualizacao_SA_por_sala_TALIM.txt
visualizacao_SA_por_professor.txt
```

### Formato de Saída

**Exemplo: solucao_SA_pq.csv**
```csv
id_evento,id_agrupador,disciplina,professor,turma,vagas,dia,horario,
periodo,nivel_curso,id_sala,nome_sala,tipo_sala,tipo_sala_requisitado,
capacidade_sala,andar,recurso_exigido,folga_cap,violacao_hc*,...
```

---

## ⚙️ Parâmetros e Configuração

### Simulated Annealing (centralizados em main.py)

```python
SA_PARAMS = {
    'max_iter': 5_000_000,          # Iterações totais
    'temp_final': 0.001,            # Temperatura final
    'alpha': 0.99985,               # Taxa de resfriamento (lenta)
    'n_perturbacoes': 300,          # Amostra para T0
    'p0': 0.10,                     # Taxa de aceitação inicial (10%)
    'seed': None,                   # Seed (None = aleatório)
}
```

### Cálculo da Temperatura Inicial (Ben Ameur)

1. Executa `n_perturbacoes` movimentos aleatórios
2. Calcula delta médio de custo: `E_avg`
3. Ajusta T0: `T0 = -E_avg / ln(p0)`
4. Garante aceitação de ~10% na iteração 0

### Resfriamento Geométrico

```
T(k) = T0 × alpha^k
```

Exemplo com T0 = 100:
- k=0: T = 100
- k=1M: T ≈ 0.006
- k=5M: T ≈ 0.0001

---

## 🔄 Fluxo de Execução (Motor Completo)

### [2] Rodar Motor Completo

```
┌─────────────────────────────────────────────────────────┐
│ 1. CONSTRUÇÃO INICIAL (Heurística Construtiva)          │
├─────────────────────────────────────────────────────────┤
│ • Fase 1: Pré-aloca eventos com sala obrigatória        │
│ • Fase 2: LEF + Best Fit para restantes                 │
│ • Valida HC1-HC6 durante construção                     │
│ • Relata eventos não-alocados                           │
└─────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────┐
│ 2. AVALIAÇÃO INICIAL                                    │
├─────────────────────────────────────────────────────────┤
│ • HC violations = soma de penalidades HC violadas       │
│ • SC cost = soma ponderada de soft violations           │
│ • Fitness = HC + SC                                     │
│ • Print: violações por tipo                             │
└─────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────┐
│ 3. INSERÇÃO FORÇADA                                     │
├─────────────────────────────────────────────────────────┤
│ • Aloca não-alocados em salas compatíveis               │
│ • Sem suavização (fica em espaço viável)                │
│ • Re-avalia após força                                  │
└─────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────┐
│ 4. TEMPERATURA INICIAL (Ben Ameur)                      │
├─────────────────────────────────────────────────────────┤
│ • 300 movimentos aleatórios                             │
│ • Delta médio calculado                                 │
│ • T0 ajustada para p0 = 10%                             │
└─────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────┐
│ 5. SIMULATED ANNEALING (5M iterações)                   │
├─────────────────────────────────────────────────────────┤
│ loop k = 1 to max_iter:                                 │
│   • Move aleatório (swap, desalocar+realocar)           │
│   • delta_E = nova_fitness - fitness_atual              │
│   • if delta_E < 0 or rand < exp(-delta_E/T):          │
│     └─ aceita move                                      │
│   • T = T0 * alpha^k                                    │
│   • Log: custo, melhor_custo, aceitacoes               │
│                                                         │
│ Vizinhanças implementadas em moves.py:                  │
│ • Swap de eventos                                       │
│ • Desalocar e realocar em outra sala/tempo              │
└─────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────┐
│ 6. EXPORTAÇÃO E RELATÓRIOS                              │
├─────────────────────────────────────────────────────────┤
│ • CSVs de alocação (PQ, TALIM, não-alocados)           │
│ • Histórico de convergência (JSON)                      │
│ • Relatório final de violações                          │
│ • Visualizações por sala e professor                    │
└─────────────────────────────────────────────────────────┘
```

---

## 🔍 Testes Disponíveis

### [1] Testar Construção
- Executa apenas heurística construtiva
- Sem Simulated Annealing
- Valida qualidade da solução inicial
- Útil para debug e benchmarking da HC

### [3] Gerar Visualizações
- Lê decoder salvo (inicial ou otimizado)
- Exporta grades horárias em texto
- Organized by sala e professor
- Facilita inspeção manual de conflitos

---

## 📋 Classificação Automática de Recursos

Infere `recurso_exigido` a partir de keywords na disciplina:

| Keywords | Recurso | Salas |
|----------|---------|-------|
| bioquí, bioqu | **quimica** | 314, 315, 316 |
| biologia, microbiologia | **biologia** | 313, 317, 318 |
| física, fenômenos | **fisica** | 214, 216 |
| eletrônica, circuitos | **eletronica** | 312 |
| computadores, informatica | **informatica** | 403-407 |
| computação, sistemas computacionais | **computacao** | 401, 402, 406 |
| materiais | **materiais** | 212, 213, 215, 217, 218 |

---

## 🛠️ Dependências

```
Python 3.13+
pandas      (manipulação de dados)
numpy       (operações numéricas)
numba       (JIT compilation, opcional)
```

---

## ⚠️ Notas Importantes

### Dados Compartilhados vs Específicos

- **Compartilhados** em `data/processed/`:
  - `salas_processadas.csv`
  - `criterio_elevador_processed.csv`
  - `distancias.csv`
  - `horarios_disponiveis.csv`

- **Específicos** em `data/processed/0X/`:
  - `eventos_processados.csv` (diferente por semestre)

### Mapeamento de Semestres

```
Usuário escolhe → Pasta interna
        1       →      01
        2       →      02
```

### Saída Organizada

- Solução sempre salva com nomenclatura **0X** (01 ou 02)
- Pastas `solutions/` automaticamente organizadas por semestre
- Permite comparação entre semestres sem conflito

---

## 📞 Documentação Adicional

- `documentos/DOCUMENTACAO_PROJETO.md` — Detalhes técnicos completos
- `documentos/FLUXO_PROJETO_SOLUCAO.md` — Fluxograma de execução
- `referencias/` — Artigos e papers

---

**Versão**: 2.0 (Multi-semestre + SA otimizado)  
**Última atualização**: 29/06/2026  
**Desenvolvido para**: UNIFESP CAP 2026
