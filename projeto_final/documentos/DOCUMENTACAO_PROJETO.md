# Documentação Técnica — Otimização de Timetabling Acadêmico (UNIFESP)

**Disciplina:** Metaheurística — 2026/1  
**Problema:** University Course Timetabling Problem (UCTP) — Instância Real UNIFESP  
**Data de elaboração:** Maio de 2026

---

## 1. Referências Bibliográficas

A seguir estão listadas as referências disponíveis na pasta `referencias/`, que fundamentam as escolhas de modelagem, representação e algoritmos do projeto.

### 1.1 Artigos de Base (Pasta `referencias/`)

| # | Referência |
|---|---|
| 1 | **The Classroom Assignment Problem: Complexity, Size Reduction and Heuristics** — Estudo seminal sobre a complexidade do problema de atribuição de salas de aula, proposta de reduções de instância e heurísticas de resolução. |
| 2 | **Optimization of University Course Scheduling Problem using Particle Swarm Optimization** — Aplicação de PSO (Particle Swarm Optimization) ao UCTP, demonstrando eficácia em instâncias universitárias reais. |
| 3 | **A Hybrid Particle Swarm Optimization for a University Course Scheduling Problem with Flexible Preferences** — PSO híbrido com tratamento de preferências flexíveis, relevante para modelagem de soft constraints. |
| 4 | **A Survey of the State-of-the-Art of Optimisation Methodologies in School Timetabling Problems** — Revisão sistemática abrangente da literatura de timetabling escolar e universitário. Oferece taxonomia de restrições e comparação de metaheurísticas. |
| 5 | **A Survey of Approaches for University Course Timetabling Problem** — Levantamento focado exclusivamente no UCTP, cobrindo formulações matemáticas, benchmarks (ITC) e resultados comparativos de algoritmos. |
| 6 | **Uma Aplicação de Simulated Annealing para o Problema de Alocação de Salas** — Trabalho em português com aplicação de SA ao mesmo domínio-alvo deste projeto. Referência direta para calibração dos parâmetros de temperatura e vizinhança. |
| 7 | **Classroom Assignment for Exam Timetabling** — Variante do problema de alocação para provas; fornece modelos de restrição de capacidade e precedência aplicáveis ao caso de aulas. |

### 1.2 Trabalhos Aplicados (Casos Nacionais)

| Título | Relevância |
|---|---|
| **Aplicação da Metaheurística AGC para o Problema de Alocação de Aulas a Salas** | Estudo nacional com abordagem de AGC (Algoritmo Genético Combinatório) em instâncias de universidades brasileiras. |
| **Otimizando a Programação de Horários Escolares — Aplicação em Escolas Estaduais da Paraíba** | Experiência com instâncias reais nacionais, tratamento de professores por turnos e restrições de deslocamento. |
| **Otimização da Alocação de Salas de Aula — Estudo de Caso na Universidade Federal de São Carlos (UFSCar)** | Estudo de caso em universidade federal brasileira com perfil próximo à UNIFESP. Metodologia de coleta de dados e modelagem de restrições diretamente aplicáveis. |

### 1.3 Referências Adicionais Recomendadas (Estado da Arte)

As referências abaixo complementam o embasamento teórico e são amplamente citadas na literatura de UCTP:

- **Burke, E. K., & Petrovic, S. (2002).** Recent research directions in automated timetabling. *European Journal of Operational Research*, 140(2), 266–280.
- **Bonutti, A., De Cesco, F., Di Gaspero, L., & Schaerf, A. (2012).** Benchmarking curriculum-based course timetabling: formulations, data formats, instances, validation, visualization, and results. *Annals of Operations Research*, 194(1), 59–70. — Define o benchmark ITC 2007 (Curriculum-Based Course Timetabling), formato de instância padrão da literatura.
- **Di Gaspero, L., McCollum, B., & Schaerf, A. (2007).** The second international timetabling competition (ITC-2007): Curriculum-based course timetabling track. *Technical Report*, Queens University Belfast.
- **Lü, Z., & Hao, J.-K. (2010).** Adaptive tabu search for course timetabling. *European Journal of Operational Research*, 200(1), 235–244.
- **Kirkpatrick, S., Gelatt Jr., C. D., & Vecchi, M. P. (1983).** Optimization by Simulated Annealing. *Science*, 220(4598), 671–680. — Artigo original do SA, base do algoritmo a ser implementado.

---

## 2. Estrutura de Entradas de Dados

O pipeline de dados segue três camadas: **raw → interim → processed**.

### 2.1 Dados Brutos (`data/raw/`)

| Arquivo | Origem | Descrição |
|---|---|---|
| `salas_labs_raw.csv` | Inventário da secretaria | Planilha bruta de salas e laboratórios com múltiplos atributos administrativos. Separador `;`, cabeçalho na linha 2. |
| `agendamento_1_2026.csv` | Grade acadêmica da secretaria | Planilha bruta de agendamentos do 1º semestre de 2026 com até 3 dias/horários por linha e informações de reserva histórica. Separador `;`, cabeçalho na linha 2. |

**Estrutura do `agendamento_1_2026.csv` (colunas relevantes):**

| Coluna | Tipo | Descrição |
|---|---|---|
| `CÓD. UC` | str | Código da unidade curricular |
| `UNIDADE CURRICULAR` | str | Nome completo da disciplina (pode incluir tipo de atividade) |
| `TURMA` | str | Identificador de turma/oferta |
| `Vagas` | int | Número de estudantes matriculados |
| `DOCENTE` | str | Nome do professor |
| `Dia 1`, `Dia 2`, `Dia 3` | str | Dias da semana de cada slot (seg, ter, qua, qui, sex) |
| `Hor.1`, `Hor.2`, `Hor.3` | str | Horários correspondentes (ex: `13:30`, `19:00`) |
| `RESERVADO SECRETARIA` | str | Sala(s) históricas em formato livre (ex: `SL 210 / SL 204 (qua)`) |

### 2.2 Dados Intermediários (`data/interim/`)

| Arquivo | Gerado por | Descrição |
|---|---|---|
| `salas_e_laboratorios.csv` | `dataset.processar_salas_para_interim()` | Inventário de salas filtrado (sem espaços não-alocáveis como biblioteca, cantina, etc.), padronizado com colunas operacionais. |
| `agendamentos_limpos.csv` | `dataset.processar_agendamentos_para_interim()` | Grade **achatada**: cada linha representa um único slot atômico `(disciplina, turma, dia, horário, sala_histórica)`. Uma linha bruta pode gerar múltiplas linhas intermediárias quando possui múltiplos dias ou múltiplas salas históricas. |

**Chave de flattening:** O campo `ID_AGRUPADOR` preserva o índice da linha original bruta, permitindo reconstruir grupos de eventos que devem ser alocados em conjunto (ex: disciplina de 4h dividida em dois dias).

### 2.3 Dados Processados (`data/processed/`)

Estes são os artefatos de entrada do motor de otimização.

#### `salas_processadas.csv` — **42 salas**

| Coluna | Tipo | Descrição |
|---|---|---|
| `id_sala` | str | Identificador numérico extraído do nome (ex: `"201"`, `"ALT"` para casos sem padrão) |
| `nome` | str | Nome normalizado da sala (título-case, sem detalhes operacionais) |
| `capacidade` | int | Máximo de estudantes suportados (0 quando dado ausente `---`) |
| `andar` | int | Andar inferido do id_sala (ex: `id_sala=201` → `andar=2`) |
| `unidade` | str | Campus: `"PQ"` (Parque Tecnológico) ou `"TALIM"` |
| `tipo` | str | `"Teorica"`, `"Laboratorio"` ou `"Laboratorio de Informatica"` — ver regra de classificação abaixo |
| `recursos` | str | Tags separadas por vírgula: `"computadores,projetor"` ou `"nenhum"` |

**Regra de classificação de `tipo` (implementada em `features._classificar_tipo_sala`):**

| Condição | `tipo` atribuído |
|---|---|
| `andar == 4` (salas 401–407) | `Laboratorio de Informatica` |
| `andar ∈ {2, 3}` e sufixo do id ≤ 10 (ex: 201–210, 301–310) | `Teorica` |
| `andar ∈ {2, 3}` e sufixo do id > 10 (ex: 212–218, 312–318) | `Laboratorio` |
| `id_sala == 'ALT'` ou andar desconhecido | Fallback: `Laboratorio` se `"lab"` no nome bruto, senão `Teorica` |

**Exemplo de registro:**
```
201;Sala Teórica;100;2;PQ;Teorica;computadores,projetor
402;Engenharia De Computação Ii: Sistemas Embarcados;29;4;PQ;Laboratorio de Informatica;computadores,projetor
213;Processamento De Materiais Metálicos E Polímericos;12;2;PQ;Laboratorio;nenhum
```

#### `eventos_processados.csv` — **485 eventos**

| Coluna | Tipo | Descrição |
|---|---|---|
| `id_evento` | int | Identificador único sequencial da linha |
| `id_agrupador` | str | Chave de agrupamento (link para a linha bruta original) |
| `cod_uc` | str | Código da unidade curricular normalizado |
| `disciplina` | str | Nome completo da disciplina |
| `professor` | str | Nome do docente responsável |
| `turma` | str | Identificador da turma/oferta |
| `vagas` | int | Número de estudantes (0 quando ausente) |
| `dia` | str | Dia da semana do slot (ex: `seg`, `qua`) |
| `horario` | str | Horário do slot (ex: `13:30`, `19:00`) |
| `recurso_exigido` | str | Recurso mínimo necessário: `computadores`, `bancada`, `equipamentos_fisica`, `nenhum` |
| `alocacao_historica` | str | Referência histórica da sala usada pela secretaria |

**Exemplo de registro:**
```
0;0;2672;Ciência, Tecnologia e Sociedade (2);Pereira;IA;65;seg;15:30;nenhum;SL 210
```

**Observação sobre `recurso_exigido`:** Inferido por heurística léxica combinando nome da disciplina e anotação histórica:
- `computadores`: disciplinas de computação, algoritmos, sistemas, programação, software, embarcados; ou sala histórica com "lab"
- `bancada`: disciplinas de química e biologia
- `equipamentos_fisica`: disciplinas de física e materiais
- `nenhum`: demais casos

#### `horarios_disponiveis.csv` — **36 timeslots**

| Coluna | Tipo | Descrição |
|---|---|---|
| `dia` | str | Dia da semana canonizado: `seg`, `ter`, `qua`, `qui`, `sex`, `sab` |
| `horario` | str | Faixa horária no formato `HH:MM`. Grade institucional válida: `08:00`, `10:00`, `13:30`, `15:30`, `19:00`, `21:00` |
| `periodo` | str | Período acadêmico: `Manha`, `Tarde` ou `Noite` (ver tabela abaixo) |

**Mapeamento horário → período institucional UNIFESP:**

| Horário | Período | Regime de turmas compatível |
|---|---|---|
| `08:00`, `10:00` | `Manha` | Integral (prefixo `I`) |
| `13:30`, `15:30` | `Tarde` | Integral (prefixo `I`) |
| `19:00`, `21:00` | `Noite` | Noturno (prefixo `N`) |

O `id_temporal` (chave da matriz de alocação) é derivado automaticamente no construtor da dataclass `Horario` como `f"{dia}_{horario}"` (ex: `"seg_13:30"`). Slots fora da grade acima são **descartados** no pipeline com aviso no terminal.

#### Arquivos Auxiliares

| Arquivo | Descrição |
|---|---|
| `lista_professores.csv` | Catálogo de professores com `id_professor` e `nome` |
| `lista_disciplinas.csv` | Catálogo de UCs com `id_disciplina`, `nome` e `creditos` |
| `lista_turmas.csv` | Catálogo de turmas com `id_turma`, `nome_turma` e `regime` (`Integral` ou `Noturno`) |

---

## 3. Saídas Atuais (Estado do Motor)

Nesta fase de infraestrutura, o motor (`src/main.py`) produz exclusivamente **estruturas em memória e logs de diagnóstico**. Não há arquivo de saída de solução ainda.

### 3.1 Estruturas em Memória (Decoder)

**Índice de grupos — `grupos`**
```python
grupos = {
    id_agrupador: [id_evento, ...]  # eventos do mesmo grupo
}
# Garante movimentação atômica de grupos multi-sala em O(1)
```

**Localização corrente — `alocacao_atual`**
```python
alocacao_atual = {
    id_evento: (id_sala, id_temporal) | None
}
# Permite desalocar sem varrer a matriz_alocacao
```

**Matriz de Alocação Principal — `S × T`**
```python
matriz_alocacao = {
    id_sala: {
        id_temporal: None  # None = vazio; int = id_evento alocado
    }
}
# Dimensões: 42 salas × 36 timeslots = 1.512 posições sala-tempo
```

**Matriz de Ocupação Docente — `P × T`**
```python
matriz_professores = {
    nome_professor: {
        id_temporal: None  # None = livre; str = id_agrupador alocado
    }
}
# Armazena id_agrupador (não id_sala): múltiplos eventos do mesmo grupo
# escrevem o mesmo valor, eliminando falsos positivos de HC2.
# Monitora todos os professores únicos extraídos dos 485 eventos.
```

**Operação de alocação:**
```python
decoder.alocar_evento(id_evento, id_sala, id_temporal, professor, id_agrupador)
# Atualiza simultaneamente matriz_alocacao, alocacao_atual e matriz_professores
```

**Operação de desalocação:**
```python
decoder.desalocar_evento(id_evento, professor, id_agrupador)
# Remove o evento; só libera o slot docente quando nenhum irmão do grupo
# ainda ocupa o mesmo timeslot.
```

### 3.2 Logs de Diagnóstico (Terminal)

```
============================================================
INICIALIZANDO MOTOR DE OTIMIZAÇÃO (META-HEURÍSTICA)
============================================================
[1] Carregando instâncias da pasta processed...
    ✔ 42 Salas instanciadas.
    ✔ 485 Eventos instanciados.
    ✔ 36 Timeslots mapeados.

[2] Construindo estruturas de dados (Decoder)...

[3] INSPEÇÃO TÉCNICA DAS MATRIZES:
    ▶ Espaço de Busca: 1512 posições sala-tempo.
    ▶ Conflitos Docentes: Monitorando 115 professores em 36 horários.

    AMOSTRA DA MATRIZ S x T (Conteúdo inicial):
      Sala  201 | Horários: ['None', 'None', 'None']
      ...

    AMOSTRA DO VETOR P x T (Ocupação docente):
      Prof. ...            | Slots: 43 inicializados.

[✔] Estruturas validadas com sucesso. Pronto para a meta-heurística.
```

---

### 3.3 Modelo Matemático da Representação de Solução

Esta seção formaliza a representação de solução implementada pelo `TimetableDecoder` como um modelo matemático abstrato, independente da linguagem de programação.

#### Conjuntos da Instância

| Símbolo | Descrição | Cardinalidade |
|---|---|---|
| $S$ | Conjunto de salas disponíveis | $\|S\| = 42$ |
| $T$ | Conjunto de timeslots discretos | $\|T\| = 36$ |
| $E$ | Conjunto de eventos a alocar | $\|E\| = 485$ |
| $P$ | Conjunto de professores | $\|P\| = 115$ |
| $G$ | Conjunto de agrupadores (grupos de eventos) | $\|G\| \leq \|E\|$ |
| $R$ | Conjunto de recursos físicos | $R = \{\text{computadores, bancada, equipamentos\_fisica, nenhum}\}$ |

#### Funções de Suporte (dados fixos da instância)

$$\text{prof}: E \to P \quad \text{professor de cada evento}$$

$$\text{grupo}: E \to G \quad \text{agrupador de cada evento}$$

$$\Gamma: G \to 2^E \quad \text{eventos pertencentes a cada grupo (multi-sala)}$$

$$\text{cap}: S \to \mathbb{N} \quad \text{capacidade de cada sala}$$

$$\text{rec}: S \to 2^R \quad \text{recursos disponíveis na sala}$$

$$\text{req}: E \to R \quad \text{recurso mínimo exigido pelo evento}$$

$$\text{vagas}: E \to \mathbb{N} \quad \text{demanda de estudantes de cada evento}$$

$$\text{periodo}: T \to \{\text{Manhã, Tarde, Noite}\} \quad \text{período institucional do timeslot}$$

$$\text{unidade}: S \to \{\text{PQ, TALIM}\} \quad \text{campus da sala}$$

#### Variável de Decisão Fundamental

> **Apenas a sala é decidida pelo otimizador.** O timeslot de cada evento é **fixo**, determinado pelos campos `evento.dia` e `evento.horario` carregados do pipeline. O algoritmo nunca move um evento para outro dia ou horário — somente troca a sala.

A variável de decisão real é a função de atribuição de sala:

$$\sigma: E \to S \cup \{\emptyset\}$$

onde $\sigma(e) = s$ indica que o evento $e$ foi alocado na sala $s$, e $\sigma(e) = \emptyset$ indica evento ainda não alocado. O `id_temporal` de cada evento é um dado de entrada fixo:

$$t_e = \texttt{f"\{evento.dia\}\_\{evento.horario\}"} \quad \forall\, e \in E$$

As três estruturas abaixo são representações auxiliares de $\sigma$ mantidas pelo decoder para verificação de HC em $O(1)$:

#### Estruturas Auxiliares (representação interna de $\sigma$)

Internamente, o decoder mantém **três estruturas interdependentes**, todas deriváveis de $\sigma$, projetadas para acesso e verificação de HC em $O(1)$:

**1. Matriz de alocação principal** $X: S \times T \to E \cup \{\emptyset\}$

$$X[s][t] = \begin{cases} e & \text{se o evento } e \text{ está alocado na sala } s \text{ no timeslot } t \\ \emptyset & \text{se a célula está vazia} \end{cases}$$

Implementado como `matriz_alocacao: dict{id_sala → dict{id_temporal → id_evento | None}}`.

**2. Localização corrente** $L: E \to (S \times T) \cup \{\emptyset\}$

$$L[e] = \begin{cases} (s, t) & \text{se o evento } e \text{ está alocado em } (s, t) \\ \emptyset & \text{se o evento não está alocado} \end{cases}$$

Implementado como `alocacao_atual: dict{id_evento → (id_sala, id_temporal) | None}`. Permite desalocação em $O(1)$ sem varrer $X$.

**3. Matriz auxiliar de ocupação docente** $Y: P \times T \to G \cup \{\emptyset\}$

$$Y[p][t] = \begin{cases} g & \text{se o professor } p \text{ está ocupado com o grupo } g \text{ no timeslot } t \\ \emptyset & \text{se o professor está livre} \end{cases}$$

Armazena o **agrupador** (não a sala), o que é essencial para grupos multi-sala: quando um professor ministra uma disciplina que ocupa duas salas simultaneamente (teoria + laboratório), ambos os eventos escrevem o mesmo valor $g$ em $Y[p][t]$, sem sobrescrita indevida.

Implementado como `matriz_professores: dict{professor → dict{id_temporal → id_agrupador | None}}`.

#### Invariantes Mantidos pelo Decoder

As três estruturas são mantidas consistentes pelos métodos `alocar_evento` e `desalocar_evento`:

$$X[s][t] = e \iff L[e] = (s, t) \tag{I1}$$

$$X[s][t] = e \implies Y[\,\text{prof}(e)\,][t] = \text{grupo}(e) \tag{I2}$$

$$L[e] = \emptyset \implies \nexists\, (s, t) : X[s][t] = e \tag{I3}$$

$$e_1, e_2 \in \Gamma(g),\; L[e_1] = (s_1, t),\; L[e_2] = (s_2, t) \implies Y[\,\text{prof}(e_1)\,][t] = g \tag{I4}$$

O invariante (I4) garante que grupos multi-sala (35 agrupadores, 103 eventos na instância atual) não produzam falsos positivos em HC2: conflito real ocorre somente quando $Y[p][t] = g_1$ e tenta-se alocar $g_2 \neq g_1$ para o mesmo professor no mesmo slot.

#### Relação com a Função Objetivo

A função $f(s) = g(s) + h(s)$ opera diretamente sobre essas três estruturas:

- **$g(s)$** varre $X$ para HC1 (colisão de sala), $Y$ para HC2 (conflito docente) e $\sigma$ + dados da instância para HC3–HC5.
- **$h(s)$** compara $\sigma(e)$ com `alocacao_historica` para SC1/SC2 (fidelidade histórica), calcula `sala.capacidade - evento.vagas` para SC3 (desperdício), e usa `unidade(sala)` para SC4 (deslocamento PQ↔TALIM). Restrições dependentes apenas do timeslot fixo (janelas na agenda, períodos de turma, integridade de grupo) **não entram** na função objetivo.

---

## 4. Códigos Já Implementados

### 4.1 Visão Geral dos Módulos

```
projeto_final/src/
├── cleaning.py      [Pipeline — Camada 1: Parsing e normalização]
├── dataset.py       [Pipeline — Camada 2: Raw → Interim]
├── features.py      [Pipeline — Camada 3: Interim → Processed]
├── build_data.py    [Orquestrador do pipeline de dados]
├── models.py        [Domínio: dataclasses Sala, Evento, Horario]
├── loader.py        [Motor: fachada de carregamento dos processed]
├── decoder.py       [Motor: matriz de alocação e vetor docente]
└── main.py          [Motor: entry point + diagnóstico]
```

### 4.2 Detalhamento por Módulo

---

#### `cleaning.py` — Parsing e Normalização

Funções utilitárias aplicadas sobre strings brutas do inventário:

| Função | Entrada | Saída | Descrição |
|---|---|---|---|
| `extrair_id_e_andar(nome_bruto)` | str | `(str, int)` | Extrai código numérico da sala (regex `\b[1-4]\d{2}\b`) e infere andar; retorna `("ALT", -1)` se não encontrar. |
| `limpar_nome_sala(nome_bruto)` | str | str | Remove "N lugares", "Nº andar", "lab N" e "sala N" do texto; title-case. |
| `mapear_recursos(row)` | Series | str | Mapeia colunas de inventário (`Quantidade de computadores`, `Quantidade de projetores`, `Televisores`, etc.) em tags: `"computadores,projetor"` ou `"nenhum"`. |
| `normalizar_codigo_uc(valor)` | Any | str | Remove casas decimais residuais (ex: `"2672.0"` → `"2672"`). |
| `normalizar_timeslot(dia_raw, horario_raw)` | str, str | `(str,str)` ou `None` | Canonicaliza dia (remove acentos, abreviações) e horário (troca `;`/`h` por `:`). Retorna `None` se o slot não pertencer à grade válida. |
| `corrigir_turma(turma_raw, horario_canonico)` | str, str | str | Ajusta prefixo de turma (`I`→`N` ou `N`→`I`) para ser consistente com o período do horário. Atribui prefixo quando turma está vazia. |
| `classificar_periodo(horario_canonico)` | str | str | Converte horário canônico em período institucional: `Manha`, `Tarde` ou `Noite`. |
| `inferir_recurso(disciplina, alocacao_historica)` | str, str | str | Heurística léxica para inferir recurso exigido (ver seção 2.3). |
| `decompor_disciplina(texto_uc)` | str | dict | Separa código, nome e créditos de textos compostos de UC. |

---

#### `dataset.py` — Transformação Raw → Interim

| Função | Descrição |
|---|---|
| `processar_salas_para_interim(path_raw, path_interim)` | Filtra espaços não-alocáveis (`biblioteca`, `cantina`, `hall`, etc.), descarta `Videoconferência` do Parque, mantém apenas colunas operacionais relevantes. |
| `processar_agendamentos_para_interim(path_raw, path_interim)` | **Flattening**: expande cada linha bruta em múltiplos eventos atômicos por `(dia, horario, sala_histórica)`. Interpreta anotações compostas da secretaria no formato `"SL 210 / SL 204 (qua)"`. Preserva `ID_AGRUPADOR` para reconstrução. |

**Regras de flattening:**
- Itera sobre `Dia 1/2/3` + `Hor.1/2/3` da linha bruta
- Cada par `(dia, horario)` é normalizado via `cleaning.normalizar_timeslot()` antes de qualquer processamento
- Slots inválidos (fora da grade institucional ou com tipografia incorreta) são **descartados** com aviso no terminal
- O identificador de turma é corrigido via `cleaning.corrigir_turma()` para garantir consistência entre prefixo (I/N) e período do horário
- Para cada dia/horário válido, distribui as partes de `RESERVADO SECRETARIA` (separadas por `/`)
- Se a parte da anotação contém `(dia)` simples (ex: `SL 204 (qua)`), só replica naquele dia específico
- Se a parte contém `(dia HH:MM h)` ou `(dia HH h)` (ex: `SL305 (SEG 15:30 h)`, `SL304 (SEG 19 h)`), só replica quando **dia E horário** coincidem com o slot atual — evita artefatos de cruzamento entre slots distintos de uma mesma linha bruta
- Se nenhum padrão de dia for detectado, a sala replica em todos os slots da linha
- Se não há anotação de sala, usa `'---'` como placeholder

---

#### `features.py` — Transformação Interim → Processed

| Função | Descrição |
|---|---|
| `_classificar_tipo_sala(id_sala, andar, nome_bruto)` | **Classificação por regra numérica** (ver tabela na seção 2.3). Andar 4 → `Laboratorio de Informatica`; andares 2/3 com sufixo ≤ 10 → `Teorica`; sufixo > 10 → `Laboratorio`; fallback pelo nome bruto. |
| `_detectar_salas_pinadas(df, salas_tipo)` | **Detecção automática de salas fixas (HC6)**: agrupa eventos por `(disciplina, professor)` e retorna `{(disciplina, professor): id_sala}` para os pares em que todos os registros com anotação histórica apontam consistentemente para a mesma sala de laboratório. |
| `gerar_salas_processed(path_interim, path_processed)` | Aplica `extrair_id_e_andar`, `limpar_nome_sala`, `mapear_recursos` e `_classificar_tipo_sala`; grava `salas_processadas.csv`. |
| `gerar_eventos_processed(path_interim, path_processed_dir, path_salas_processed=None)` | Aplica `inferir_recurso` e `classificar_periodo`; chama `_detectar_salas_pinadas` se `path_salas_processed` for fornecido; grava `eventos_processados.csv` (com coluna `sala_pinada`), `lista_disciplinas.csv`, `lista_professores.csv`, `lista_turmas.csv` (com coluna `regime`), `horarios_disponiveis.csv` (com coluna `periodo`); retorna contagens `(n_eventos, n_disciplinas, n_professores)`. |

---

#### `build_data.py` — Orquestrador do Pipeline

Executa a sequência completa:
1. `processar_salas_para_interim()` → `data/interim/salas_e_laboratorios.csv`
2. `gerar_salas_processed()` → `data/processed/salas_processadas.csv`
3. `processar_agendamentos_para_interim()` → `data/interim/agendamentos_limpos.csv`
4. `gerar_eventos_processed()` → `data/processed/eventos_processados.csv` + auxiliares
5. `gerar_distancias()` → `data/processed/distancias.csv` + `criterio_elevador_processed.csv`

A etapa 5 converte `arquivos_entrada/dist_matrix.csv` (formato wide/pivot, curado manualmente a partir das plantas dos pavimentos) em formato long (`sala_a;sala_b;distancia`) e extrai metadados de topologia de `criterio_elevador.csv`. A função é **idempotente**: se os arquivos de saída já existirem, não os sobrescreve.

Inclui verificação visual de casos de clonagem (ex: TCC I - EC com salas simultâneas) e amostra dos primeiros 10 eventos achatados.

---

#### `models.py` — Entidades de Domínio

```python
@dataclass
class Sala:
    id_sala: str        # Ex: "201"
    nome: str           # Ex: "Sala Teórica"
    capacidade: int     # Ex: 100
    unidade: str        # "PQ" ou "TALIM"
    recursos: List[str] # Ex: ["computadores", "projetor"]
    tipo: str           # "Teorica" | "Laboratorio" | "Laboratorio de Informatica"
    andar: int          # Ex: 2 (-1 quando desconhecido)

@dataclass
class Evento:
    id_evento: int             # Ex: 0
    id_agrupador: str          # Ex: "0" (link para linha bruta)
    cod_uc: str                # Ex: "2672"
    disciplina: str            # Ex: "Ciência, Tecnologia e Sociedade (2)"
    professor: str             # Ex: "Pereira"
    turma: str                 # Ex: "IA"
    vagas: int                 # Ex: 65
    recurso_exigido: str       # Ex: "nenhum"
    dia: str                   # Ex: "seg" — dia histórico da secretaria
    horario: str               # Ex: "13:30" — horário histórico
    periodo: str               # Ex: "Tarde" — derivado por classificar_periodo()
    alocacao_historica: str    # Ex: "SL 210" — sala original da secretaria
    sala_pinada: str | None    # Ex: "406" — sala obrigatória (HC6), ou None

@dataclass
class Horario:
    dia: str        # Ex: "seg"
    horario: str    # Ex: "13:30"
    periodo: str    # Ex: "Tarde"  ('Manha' | 'Tarde' | 'Noite')
    id_temporal: str  # Derivado: "seg_13:30" (via __post_init__)
```

---

#### `loader.py` — Fachada de Persistência

Classe `DataLoader(processed_dir)` com cinco métodos:

| Método | Retorno | Observação |
|---|---|---|
| `carregar_salas()` | `dict[str, Sala]` | Indexado por `id_sala`; converte capacidade `'---'`/`nan` para `0`; carrega `tipo` e `andar` do CSV |
| `carregar_eventos()` | `list[Evento]` | Converte vagas inválidas para `0`; carrega `dia`, `horario`, `alocacao_historica`, `sala_pinada`; computa `periodo` via `cleaning.classificar_periodo()`; limpa `sala_pinada` vazia/`nan`/`'405.0'` → `None` ou ID limpo (`'405'`) |
| `carregar_horarios()` | `list[Horario]` | Dispara `__post_init__` que constrói `id_temporal` |
| `carregar_distancias()` | `dict[tuple[str,str], int]` | Lê `distancias.csv` (long format) e expande simetria: `dist[(a,b)] == dist[(b,a)]`; fallback implícito via `FALLBACK_DIST` no `objective.py` |
| `carregar_criterio_elevador()` | `dict[str, dict]` | Lê `criterio_elevador_processed.csv`; retorna `{id_sala: {pavimento, is_talim, sala_ancora, dist_elev}}`; usado pelo `objective.py` para custo de inatividade docente |

---

#### `decoder.py` — Estrutura de Solução

Classe `TimetableDecoder(salas, horarios, eventos)`:

| Atributo | Tipo | Descrição |
|---|---|---|
| `lista_ids_salas` | `list[str]` | Eixo S da matriz (42 salas) |
| `lista_ids_tempos` | `list[str]` | Eixo T da matriz (36 timeslots válidos como `"seg_13:30"`) |
| `professores` | `list[str]` | Professores únicos (excluindo `'---'`, `'A Definir'`, etc.) |
| `grupos` | `dict{str: list[int]}` | `{id_agrupador: [id_evento, ...]}` — movimentação atômica de grupos multi-sala |
| `alocacao_atual` | `dict{int: tuple\|None}` | `{id_evento: (id_sala, id_temporal) \| None}` — localização atual para desalocação O(1) |
| `pinados` | `dict{int: str}` | `{id_evento: id_sala}` — salas fixas detectadas pelo pipeline; verificado em HC6; subconjunto de eventos com `sala_pinada` não nula (48 na instância atual) |
| `matriz_alocacao` | `dict{str: dict{str: int\|None}}` | Grade `S×T`: `None` = vazio, `int` = `id_evento` |
| `matriz_professores` | `dict{str: dict{str: str\|None}}` | Grade `P×T`: `None` = livre, `str` = `id_agrupador` (não `id_sala`) — verifica HC2 em O(1) |
| `matriz_prof_sala` | `dict{str: dict{str: str\|None}}` | Grade `P×T`: `None` = livre, `str` = `id_sala` — permite que `objective.py` calcule custo de deslocamento docente em O(1) sem varrer `alocacao_atual` |

**Método `alocar_evento(id_evento, id_sala, id_temporal, professor, id_agrupador)`:** atualiza `matriz_alocacao`, `alocacao_atual`, `matriz_professores` e `matriz_prof_sala` atomicamente.

**Método `desalocar_evento(id_evento, professor, id_agrupador)`:** remove o evento; libera os slots docentes em `matriz_professores` e `matriz_prof_sala` apenas quando nenhum irmão do grupo ainda ocupa aquele timeslot — resolve falsos positivos de HC2 em grupos multi-sala.

---

#### `objective.py` — Função Objetivo

Módulo de avaliação de soluções candidatas. Implementa HC1–HC6 e SC1–SC5.

| Função | Descrição |
|---|---|
| `preparar_slots(horarios)` | Pré-computa `slots_por_dia` (dict ordenado cronologicamente) e `periodo_por_slot` (dict `id_temporal → periodo`). Deve ser chamada **uma única vez** antes do laço SA. |
| `calcular_custo(decoder, eventos, salas, dist, criterio, slots_por_dia, periodo_por_slot)` | Retorna `(violacoes_hard: int, custo_soft: int)`. Verifica HC2–HC6 por evento alocado + SC1–SC5. |
| `_custo_deslocamento(decoder, dist, criterio, slots_por_dia, periodo_por_slot)` | Função auxiliar (SC5): percorre a agenda de cada professor por dia; usa `decoder.matriz_prof_sala` para O(1); aplica `dist[(a,b)]` para pares de aulas no mesmo período e `2*dist_elev(a) + 2*dist_elev(b)` para gap entre períodos. |
| `fitness(decoder, ...)` | Função agregada para comparação: `violacoes_hard * PESO_HC + custo_soft`. Qualquer solução infactível tem valor maior que qualquer solução factível. |

**Constantes de peso:**

| Constante | Valor | Uso |
|---|---|---|
| `FALLBACK_DIST` | `1000` | Distância aplicada quando o par `(sala_a, sala_b)` não existe no dicionário |
| `PESO_HC` | `10 000` | Multiplicador por violação hard na função `fitness()` |
| `PESO_SC1` | `5` | Alocação histórica diferente da atual |
| `PESO_SC2` | `3` | Superlotação (`vagas > capacidade`) |
| `PESO_SC3` | `1` | Sala grande demais (`capacidade > 2 × vagas`) |
| `PESO_SC4` | `2` | Unidade diferente do histórico (PQ↔TALIM) |
| `PESO_SC5` | `1` | Multiplicador do custo total de deslocamento (metros) |

---

#### `main.py` — Entry Point do Motor

Orquestrador atual que:
1. Carrega a instância via `DataLoader`
2. Inicializa `TimetableDecoder`
3. Imprime diagnóstico de dimensões e amostras das matrizes
4. Valida que as estruturas estão prontas para receber um algoritmo de busca

---

## 5. Restrições do Problema (Constraints)

Esta seção cataloga todas as restrições identificadas no domínio, tanto as já tratadas pelo pipeline de dados quanto as que devem ser avaliadas pela função objetivo do motor de otimização.

### 5.1 Restrições de Dados e Pipeline (já implementadas)

Essas restrições são aplicadas durante a construção da instância (antes da otimização) e determinam o que entra ou não no espaço de busca.

#### Filtragem do Inventário de Salas (`dataset.processar_salas_para_interim`)

| ID | Regra | Implementação |
|---|---|---|
| DP1 | Espaços administrativos são excluídos do inventário | Termos proibidos: `biblioteca`, `hall`, `coordena`, `quadra`, `emergência`, `sesmt`, `bombeiro`, `cantina`, `lanchonete`, `docentes`, `recepção`, `restaurante`, `refeitório`, `servidores` |
| DP2 | Salas de Videoconferência do Parque Tecnológico são excluídas | `'Parque' in unidade AND 'Videoconferência' in nome` |

#### Filtragem de Eventos (`dataset.processar_agendamentos_para_interim`)

| ID | Regra | Implementação |
|---|---|---|
| DP3 | Linhas com `UNIDADE CURRICULAR` vazia ou igual ao cabeçalho são descartadas | Verificação de string vazia ou `== 'UNIDADE CURRICULAR'` |
| DP4 | Atividades de extensão são excluídas da instância | `'Atividades de extensão' in disciplina` |
| DP5 | Slots com tipografia incorreta são normalizados antes da validação | `cleaning.normalizar_timeslot()`: corrige `'sáb'`→`'sab'`, `'08;00'`→`'08:00'`, `'13h30'`→`'13:30'` |
| DP6 | Slots fora da grade institucional são descartados com aviso | Grade válida: `{08:00, 10:00, 13:30, 15:30, 19:00, 21:00}` — qualquer outro horário (ex: `18:00`) gera `[AVISO]` e não entra na instância |
| DP7 | Prefixo de turma inconsistente com o horário é corrigido automaticamente | `cleaning.corrigir_turma()`: turma `I*` em horário noturno → prefixo corrigido para `N`; turma `N*` em horário diurno → prefixo corrigido para `I`; turma vazia → prefixo inferido pelo período |

#### Classificação de Tipo de Sala (`features._classificar_tipo_sala`)

| ID | Regra | Implementação |
|---|---|---|
| DP8 | Andar 4: todas as salas são `Laboratorio de Informatica` | `andar == 4` → tipo fixo |
| DP9 | Andares 2 e 3, sufixo ≤ 10: sala teórica | `andar ∈ {2,3} AND int(id_sala) % 100 <= 10` |
| DP10 | Andares 2 e 3, sufixo > 10: laboratório especializado | `andar ∈ {2,3} AND int(id_sala) % 100 > 10` |
| DP11 | Salas sem código numérico padrão (`ALT`): classificação pelo nome bruto | `'lab' in nome_bruto.lower()` → Laboratorio; senão Teorica |

#### Convenção de Turmas (aplicada em `dataset.py` via `cleaning.corrigir_turma`)

| ID | Regra | Detalhe |
|---|---|---|
| DP12 | Prefixo `I` = regime Integral | Turmas `I`, `IA`, `IB`, `IC`, `ID`... — alocadas em perídos Manhã (08:00/10:00) ou Tarde (13:30/15:30) |
| DP13 | Prefixo `N` = regime Noturno | Turmas `N`, `NA`, `NB`, `NC`... — alocadas em período Noite (19:00/21:00) |
| DP14 | Sufixo alfabético identifica a subturma | `A`, `B`, `C`... indicam subturmas quando a demanda exige múltiplos professores/salas para a mesma disciplina |
| DP15 | Prefixo inconsistente com horário é corrigido | Ex: turma `I` em slot `19:00` → corrigida para `N`; gera `[CORREÇÃO]` no terminal |
| DP16 | Turma vazia/nula recebe prefixo inferido pelo horário | Ex: sem turma + `19:00` → turma atribuída `N` |

#### Inferência de Recurso Exigido (`cleaning.inferir_recurso`)

| ID | Regra | Palavras-chave detectadas |
|---|---|---|
| DP17 | Disciplina ou anotação histórica indica laboratório de informática | Disciplina: `computação, algoritmos, sistemas, programação, software, embarcados`; OU `'lab'` na anotação histórica (`is_lab_aloc`) |
| DP18 | Disciplina de laboratório com bancada | Somente quando `'lab'` está no **nome da disciplina** (`is_lab_disc`) OU na anotação histórica (`is_lab_aloc`), combinado com palavras-chave: `química, quimica, biologia, bio, microb, bioqu` |
| DP19 | Disciplina de laboratório de física/materiais | Mesma guarda `is_lab_disc OR is_lab_aloc` combinada com: `física, fisica, materiais` |
| DP20 | Nenhuma palavra-chave detectada, ou curso teórico sem marcador 'lab' | Padrão: `recurso_exigido = 'nenhum'`. Cursos teóricos de química, biologia, física (sem 'laboratório' no nome) caem aqui — não bloqueiam salas teóricas. |

---

### 5.2 Hard Constraints (HC) — Restrições Rígidas

Violações de hard constraints tornam a solução **infactível**. O objetivo da otimização é garantir zero violações de HC antes de minimizar soft constraints. Peso sugerido: **1000 por violação**.

| ID | Nome | Descrição | Verificação na Estrutura |
|---|---|---|---|
| HC1 | Unicidade de alocação | Cada célula `(sala, timeslot)` pode conter no máximo um evento | `matriz_alocacao[s][t]` deve ser `None` antes de alocar |
| HC2 | Conflito de professor | Nenhum professor pode estar em dois **grupos distintos** no mesmo timeslot | `matriz_professores[prof][t]` deve ser `None` antes de alocar, ou deve conter o mesmo `id_agrupador` (grupo multi-sala do mesmo evento) |
| HC3 | Capacidade de sala | O número de vagas do evento não pode exceder a capacidade da sala | `evento.vagas <= sala.capacidade`; salas com capacidade `---`/`nan` recebem `capacidade = 0` → qualquer evento com `vagas ≥ 1` viola a restrição e a sala é inelegível |
| HC4 | Compatibilidade de recurso | A sala deve possuir o recurso exigido pelo evento | `evento.recurso_exigido == 'nenhum'` OR `evento.recurso_exigido in sala.recursos`; aplicável somente para `computadores` (salas teóricas e labs de informática têm essa tag); `bancada`/`equipamentos_fisica` **não** constam em `sala.recursos` — verificados via HC5 |
| HC5 | Tipo de ambiente | A sala deve ser do tipo adequado ao recurso exigido | `recurso_exigido = 'computadores'` → `sala.tipo == 'Laboratorio de Informatica'`; `recurso_exigido ∈ {'bancada', 'equipamentos_fisica'}` → `sala.tipo == 'Laboratorio'`; `recurso_exigido = 'nenhum'` → sem restrição de tipo |
| HC6 | Sala fixa (pinning) | Eventos cujo histórico aponta exclusiva e consistentemente para um laboratório específico devem ser alocados nessa sala | `evento.sala_pinada is not None` → `σ(e) == evento.sala_pinada`; verificado via `decoder.pinados`; detectado automaticamente em `features._detectar_salas_pinadas` durante o pipeline |

**Observação sobre HC5:**  
A verificação por tipo de sala substitui a lógica genérica `sala.tipo != 'Teorica'`. A razão é que salas teóricas possuem `computadores` em `sala.recursos` (projetor + computador do professor), mas **não** disponibilizam estações para alunos — portanto não são elegíveis para eventos com `recurso_exigido = 'computadores'`. Eventos com `bancada` ou `equipamentos_fisica` só cabem em `Laboratorio` (andares 2–3, sufixo > 10), não em `Laboratorio de Informatica` (andar 4).

---

### 5.3 Soft Constraints (SC) — Restrições Flexíveis

Violações de soft constraints degradam a qualidade da solução mas não a tornam infactível. São minimizadas pelo SA após garantir factibilidade.

> **Princípio de filtragem:** como o timeslot de cada evento é fixo, apenas restrições que dependem da **escolha de sala** entram na função objetivo. Restrições que dependem apenas do timeslot (gaps na agenda, compatibilidade de período da turma) são invariantes à otimização e pertencem ao pipeline de dados.

| ID | Nome | Descrição | Verificação | Peso sugerido |
|---|---|---|---|---|
| SC1 | Fidelidade histórica de sala | Evento alocado em sala diferente da registrada no histórico da secretaria | Comparar `sala.id_sala` com número extraído de `evento.alocacao_historica` | 30 por divergência |
| SC2 | Fidelidade de andar | Evento alocado em andar diferente do histórico | Comparar `sala.andar` com andar inferido de `evento.alocacao_historica` | 10 por andar diferente |
| SC3 | Desperdício de capacidade | Sala muito maior que o necessário (`capacidade >> vagas`) | `sala.capacidade - evento.vagas > threshold` (ex: > 50 cadeiras sobrando) | 5 por unidade acima do threshold |
| SC4 | Deslocamento docente PQ↔TALIM | Professor com eventos em `unidade='PQ'` e `unidade='TALIM'` no mesmo dia — exige deslocamento entre campi | Para cada professor e dia, verificar se `{sigma(e).unidade}` intersecta `{'PQ', 'TALIM'}` simultaneamente; `sala.unidade` é lido diretamente do objeto `Sala` (origem: `salas_processadas.csv`, coluna `unidade`) | A calibrar |
| SC5 | Deslocamento docente entre salas | Minimizar a distância total caminhada pelos professores entre aulas consecutivas no mesmo dia | Para cada par de aulas `(t1, t2)` do mesmo professor no mesmo dia: se `periodo(t1)==periodo(t2)` → `dist[(sala_a, sala_b)]`; se períodos diferentes (gap) → `2*dist_elev(sala_a) + 2*dist_elev(sala_b)`. Distâncias Manhattan pré-calculadas com critério de elevador: `dist(i,j) = dist(i,elev) + 150*Δandar + dist(elev,j)`. Pq Tec↔Talim = 1000; dentro do Talim = 50. Usa `decoder.matriz_prof_sala` para O(1) por slot | A calibrar |

> **Restrições removidas da função objetivo (timeslot fixo — não controlável pelo otimizador):**
>
> - ~~SC — Janela na agenda do professor~~: gaps entre aulas são determinados pelos timeslots fixos dos eventos, não pela escolha de sala.
> - ~~SC — Concentração de períodos por turma~~: a compatibilidade período/regime é verificada e corrigida pelo pipeline (`cleaning.corrigir_turma`), antes de chegar ao otimizador.
> - ~~SC — Integridade de grupo~~: distribuição dos eventos de um grupo pelos dias da semana é invariante (timeslots fixos).

---

### 5.4 Restrições Implícitas (Não Explicitadas no Código Atual)

Restrições identificadas no domínio que ainda não estão codificadas e devem ser consideradas nas próximas fases:

| ID | Descrição | Origem |
|---|---|---|
| RI1 | Salas com capacidade marcada como `---` no inventário recebem `capacidade = 0` no pipeline. HC3 bloqueia todo evento com `vagas ≥ 1` — a sala torna-se inelegível para o otimizador. Deve ser revisada com a secretaria se for necessário alocar eventos nessas salas. | Dados de inventário |
| RI2 | Eventos com professor `'A Definir'`, `'---'`, `''` ou `'nan'` não têm conflito docente a verificar — são ignorados na construção da `matriz_professores`. | `loader.carregar_eventos` + `decoder` |
| RI3 | A sala `ALT` (código não reconhecido) é usada por múltiplas instalações diferentes (Auditório PQ, Auditório Talim, Térreo). Em uma solução real, cada uma deve ser tratada como entidade separada. | Pipeline de dados |
| RI4 | O campus TALIM possui um único laboratório de informática (`Lab. Inf. Anexo`, 6 lugares). Disciplinas de computação do TALIM não têm alternativa adequada de sala — restrição estrutural. | Inventário de salas |

---

## 6. Planejamento de Próximas Etapas

### 6.1 Visão Geral do Roadmap

```
[CONCLUÍDO] Fase 0 — Pipeline de Dados
           ↓
[CONCLUÍDO] Fase 1 — Estruturas de Solução (Decoder)
           ↓
[PRÓXIMO]  Fase 2 — Construção de Solução Inicial
           ↓
           Fase 3 — Função Objetivo (Fitness)
           ↓
           Fase 4 — Operadores de Vizinhança
           ↓
           Fase 5 — Simulated Annealing
           ↓
           Fase 6 — Saída e Visualização
```

---

### 6.2 Fase 2 — Função Objetivo (`objective.py`)

**Objetivo:** calcular o custo total de uma solução representada pelo `TimetableDecoder`.  
**Referência:** Ver Seção 5 (Restrições) para a especificação completa de HC e SC com pesos.

**Assinatura sugerida:**
```python
def calcular_custo(decoder: TimetableDecoder, salas: dict, eventos: list) -> dict:
    # Retorna: {'total': int, 'hard': int, 'soft': int, 'detalhes': list}
```

---

### 6.3 Fase 3 — Construção de Solução Inicial (`construction.py`)

**Objetivo:** gerar uma alocação inicial viável (ou semi-viável) para alimentar o SA.

#### Estratégia recomendada: Greedy Determinístico com Prioridade

> O timeslot de cada evento é **fixo** — `id_temporal = f"{evento.dia}_{evento.horario}"`. A construção só decide **qual sala** atribuir a cada evento.

1. **Ordenar eventos** por `vagas` decrescente (alocar os maiores primeiro — mais difíceis de encaixar)
2. Para cada evento, derivar `id_temporal = f"{evento.dia}_{evento.horario}"`
3. **Filtrar salas elegíveis**: `sala.capacidade >= evento.vagas` E `evento.recurso_exigido in sala.recursos` E `matriz_alocacao[sala][id_temporal] is None`
4. **Verificar disponibilidade docente**: `matriz_professores[prof][id_temporal] is None` OU `== evento.id_agrupador` (grupos multi-sala)
5. Selecionar a sala minimizando desperdício de capacidade (`sala.capacidade - evento.vagas`)
6. Chamar `decoder.alocar_evento(id_evento, id_sala, id_temporal, professor, id_agrupador)`

**Alternativa:** Construção aleatória (random feasible) como ponto de partida do SA para diversificação.

---

### 6.4 Fase 4 — Operadores de Vizinhança (`neighborhood.py`)

Dois operadores fundamentais para explorar o espaço de busca:

> O timeslot de cada evento é **fixo**. Os operadores manipulam apenas a **sala** atribuída — nunca o dia ou horário.

#### Operador 1: `mover_evento(decoder, id_evento) → nova_solucao`
- O `id_temporal` é fixo: `f"{evento.dia}_{evento.horario}"`
- Seleciona aleatoriamente uma **nova sala** elegível para o mesmo timeslot
- Verifica HC1 (sala livre no timeslot), HC2 (professor livre), HC3/HC4/HC5 (capacidade, recurso, tipo)
- Remove o evento da sala atual e insere na nova sala

#### Operador 2: `trocar_salas(decoder, id_evento_a, id_evento_b) → nova_solucao`
- Troca as **salas** de dois eventos; se compartilham o mesmo timeslot, HC1 e HC2 são automaticamente satisfeitos pela troca simétrica
- Eventos em timeslots diferentes também podem trocar salas com verificação completa de HC1/HC2/HC3/HC4/HC5 para ambos
- Deve verificar compatibilidade cruzada: sala de A acomoda as restrições de B e vice-versa

**Boas práticas:**
- Trabalhar sobre uma **cópia profunda** (`deepcopy`) do decoder para não destruir a solução corrente
- Para SA com penalidade estática, aceitar movimentos infactíveis com custo alto ($g(s) > 0$) — o SA converge naturalmente para a região factível

---

### 6.5 Fase 5 — Simulated Annealing (`sa.py`)

**Parâmetros a calibrar** (referência: Artigo 6 da pasta `referencias/`):

| Parâmetro | Descrição | Valor sugerido inicial |
|---|---|---|
| `T_inicial` | Temperatura inicial | `1000` (aceita ~98% dos piores movimentos) |
| `T_final` | Temperatura de parada | `0.1` |
| `alpha` | Taxa de resfriamento (geométrico) | `0.95` |
| `iter_por_temp` | Iterações por nível de temperatura | `100 × n_eventos` |
| `max_iter` | Limite total de iterações | `500.000` |

**Pseudocódigo:**
```
solucao_atual ← construir_solucao_inicial()
custo_atual ← calcular_custo(solucao_atual)
melhor_solucao ← solucao_atual
melhor_custo ← custo_atual
T ← T_inicial

enquanto T > T_final:
    para i em 1..iter_por_temp:
        vizinho ← aplicar_operador_aleatorio(solucao_atual)
        custo_vizinho ← calcular_custo(vizinho)
        delta ← custo_vizinho - custo_atual
        
        se delta < 0 ou random() < exp(-delta / T):
            solucao_atual ← vizinho
            custo_atual ← custo_vizinho
            
            se custo_atual < melhor_custo:
                melhor_solucao ← solucao_atual
                melhor_custo ← custo_atual
    
    T ← T × alpha

retornar melhor_solucao
```

---

### 6.6 Fase 6 — Saída e Visualização (`output.py`)

#### Saída CSV: Grade por Sala

```
sala;seg_13:30;seg_15:30;qua_13:30;...
201;Cálculo II - IA (Prof. Silva);—;Física I - IB (Prof. Gomes);...
```

#### Saída CSV: Grade por Professor

```
professor;seg_13:30;seg_15:30;qua_13:30;...
Silva;201 — Cálculo II;—;—;...
```

#### Saída CSV: Relatório de Violações

```
tipo;evento_id;disciplina;sala;timeslot;descricao
HC1;42;Física II;205;qua_13:30;Capacidade: 70 alunos > 56 cadeiras
SC1;15;Algoritmos;201;qui_13:30;Janela vaga para Prof. Adenauer
```

#### Dashboard (opcional, fase posterior)

- Heatmap da ocupação das salas por dia/horário
- Gráfico de convergência do custo ao longo das iterações do SA

---

### 6.7 Dependências entre Fases

```
models.py ──────────────────────────────────┐
loader.py ──────────────────────────────────┤
decoder.py ─────────────────────────────────┤
                                            ↓
                              objective.py (Fase 2)
                                            ↓
                            construction.py (Fase 3)
                                            ↓
                            neighborhood.py (Fase 4)
                                            ↓
                                  sa.py (Fase 5)
                                            ↓
                               output.py (Fase 6)
```

---

## 7. Métricas de Avaliação

| Métrica | Descrição |
|---|---|
| **Custo total** | Soma ponderada de todas as violações hard e soft |
| **Violações HC** | Número de hard constraints violadas (meta: 0) |
| **Violações SC** | Número de soft constraints violadas (minimizar) |
| **Taxa de ocupação** | % de eventos alocados / total de eventos |
| **Desperdício de capacidade** | Média de `(capacidade_sala - vagas_evento)` nas alocações |
| **Fidelidade histórica** | % de eventos mantidos na mesma sala do histórico da secretaria |

---

## 8. Resumo do Estado Atual

| Componente | Status |
|---|---|
| Pipeline de dados (raw → processed) | ✅ Implementado e validado |
| Modelos de domínio (Sala, Evento, Horario) | ✅ Implementado |
| DataLoader (carregamento de processed) | ✅ Implementado |
| TimetableDecoder (matriz S×T e P×T) | ✅ Implementado |
| Diagnóstico / prova de vida | ✅ Implementado |
| Função objetivo (custo / penalidades) | ⏳ Próxima etapa |
| Construção de solução inicial | ⏳ Pendente |
| Operadores de vizinhança | ⏳ Pendente |
| Simulated Annealing | ⏳ Pendente |
| Saída estruturada (CSV / relatório) | ⏳ Pendente |

---

*Documento gerado em: Maio de 2026 — Projeto Final UNIFESP — Metaheurística 2026/1*
