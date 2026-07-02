# Plano Tecnico - Sala Preferencial e Fallback por Grupo

## 1. Objetivo
Evoluir a regra atual de sala obrigatoria unica para um modelo de sala preferencial com fallback controlado, preservando a qualidade da alocacao e as restricoes existentes.

## 2. Escopo Funcional Aprovado
1. O campo atual de sala obrigatoria passa a representar sala preferencial.
2. Na construcao inicial, a sala preferencial continua sendo tentada primeiro com prioridade maxima.
3. Se a sala preferencial estiver ocupada no slot, aplica fallback dentro da lista de salas do grupo especifico.
4. Fallback somente pode selecionar sala:
- livre no slot;
- com capacidade suficiente para a demanda de vagas;
- compativel com recurso exigido.
5. Excecao de informatica:
- prioridade para salas do grupo informatica;
- contingencia para salas de computacao apenas se informatica nao tiver opcao valida;
- sempre respeitando ocupacao e capacidade.
6. Demais grupos especificos:
- fallback exclusivamente dentro do proprio grupo;
- proibido uso de outros tipos de laboratorio.

## 3. Definicao de Regras de Negocio

### 3.1 Terminologia
- Sala preferencial: sala historica de primeira escolha para o evento.
- Grupo especifico: dominio de salas permitido para o evento.
- Fallback: busca alternativa quando a sala preferencial nao pode ser usada no slot.

### 3.2 Hierarquia de decisao por evento
1. Tentar sala preferencial.
2. Se indisponivel, tentar fallback no dominio permitido do grupo.
3. Para grupo informatica, expandir para computacao apenas se nenhuma opcao valida em informatica.
4. Se nao houver sala valida, evento permanece nao alocado.

### 3.3 Dominio permitido por grupo
- Grupos especializados (biologia, fisica, quimica, eletronica, materiais, computacao): somente salas do proprio grupo.
- Grupo informatica: primeiro informatica, depois computacao como contingencia.
- Grupo teorica: mantem dominio atual ja definido no projeto.

## 4. Impacto Tecnico por Modulo

### 4.1 data_pipeline/features.py
Objetivo: manter compatibilidade com dados atuais sem quebrar pipeline.

Mudancas planejadas:
1. Manter coluna existente sala_obrigatoria como entrada legada.
2. Introduzir conceito logico de sala_preferencial usando o valor atual de sala_obrigatoria.
3. Garantir que grupo_especifico seja sempre preenchido corretamente para controlar fallback.
4. Para eventos de informatica, garantir classificacao consistente para permitir contingencia em computacao.

Resultado esperado:
- Nenhuma quebra no formato atual de eventos_processados.
- Migracao funcional sem refazer base historica.

### 4.2 models.py e loader.py
Objetivo: refletir semanticamente o novo comportamento.

Mudancas planejadas:
1. Tratar sala_obrigatoria como preferencial no carregamento.
2. Opcionalmente adicionar alias interno sala_preferencial para clareza de codigo.
3. Manter retrocompatibilidade com datasets antigos.

Resultado esperado:
- Objetos Evento com semantica clara.
- Sem regressao de leitura de CSV.

### 4.3 constraints.py
Objetivo: separar pinagem rigida de preferencia com fallback.

Mudancas planejadas:
1. Atualizar regra central de compatibilidade para:
- aceitar sala preferencial se valida;
- aceitar salas de fallback no dominio do grupo quando preferencial nao puder ser usada.
2. Definir funcao de dominio permitido por grupo:
- grupos especializados: somente proprio grupo;
- informatica: informatica primeiro, computacao contingencia.
3. Revisar HC2 para nao punir fallback valido quando preferencial estiver ocupada.

Resultado esperado:
- Compatibilidade mais realista com laboratorios equivalentes.
- Restricoes de grupo continuam protegidas.

### 4.4 construction.py
Objetivo: manter vies forte da preferencial na solucao inicial, com fallback imediato quando necessario.

Mudancas planejadas:
1. Fase inicial continua tentando a sala preferencial primeiro.
2. Se sala preferencial ocupada no slot, executar busca fallback ordenada por grupo.
3. Aplicar filtros obrigatorios de ocupacao, capacidade e compatibilidade.
4. Registrar no relatorio quando houve uso de fallback.

Resultado esperado:
- Mais eventos alocados sem perder coerencia tecnica.
- Transparencia de quando a preferencial nao foi usada.

### 4.5 moves.py
Objetivo: permitir exploracao local sem tratar preferencial como bloqueio absoluto.

Mudancas planejadas:
1. Deixar de bloquear movimentos apenas por existir sala_obrigatoria.
2. Bloquear somente casos realmente rigidos (se houver regra explicitamente rigida no futuro).
3. Garantir que qualquer movimento respeite dominio permitido do grupo.
4. Preservar regra especial de informatica com contingencia para computacao.

Resultado esperado:
- SA com maior capacidade de escape e ajuste fino.
- Sem mistura indevida entre grupos especializados.

### 4.6 objective.py e utils/reports.py
Objetivo: ajustar metricas para refletir preferencia versus violacao real.

Mudancas planejadas:
1. HC2 deixa de representar obrigatoriedade absoluta para casos preferenciais.
2. Criar penalidade soft para nao uso da sala preferencial quando fallback foi necessario.
3. Atualizar relatorios com campos:
- usou_sala_preferencial;
- usou_fallback;
- fallback_dentro_do_grupo.

Resultado esperado:
- Custo mais aderente a realidade operacional.
- Relatorios explicativos para tomada de decisao.

## 5. Estrategia de Implementacao em Fases

### Fase 1 - Base de Dominio
1. Consolidar funcao de dominio permitido por grupo.
2. Formalizar excecao informatica -> computacao.
3. Cobrir capacidade e ocupacao no filtro de fallback.

### Fase 2 - Construcao Inicial
1. Aplicar tentativa preferencial primeiro.
2. Aplicar fallback por grupo quando necessario.
3. Registrar motivos de fallback e nao alocacao.

### Fase 3 - Movimentos e Funcao Objetivo
1. Atualizar operadores para novo modelo.
2. Ajustar penalidades hard e soft.
3. Ajustar relatorios e rastreabilidade.

### Fase 4 - Validacao e Comparacao
1. Rodar semestre 01 e 02 com baseline atual e novo fluxo.
2. Comparar:
- total de alocados;
- violacoes hard;
- uso de fallback;
- custo final;
- estabilidade por fase do SA.

## 6. Criterios de Aceitacao
1. Nenhum grupo especializado usa sala fora do proprio grupo.
2. Informatica somente usa computacao quando informatica nao tem opcao valida.
3. Toda sala usada em fallback esta livre e com capacidade suficiente.
4. Solucao inicial preserva prioridade da sala preferencial.
5. Relatorio final indica claramente quando houve fallback.
6. Nao ha regressao nas hard constraints existentes.

## 7. Riscos e Mitigacoes
1. Risco: aumento de complexidade em compatibilidade.
- Mitigacao: centralizar regra em uma unica funcao de dominio.
2. Risco: penalidade inadequada por troca da preferencial.
- Mitigacao: calibrar nova penalidade soft com experimento controlado.
3. Risco: regressao em operadores de movimento.
- Mitigacao: validacao incremental por operador com cenarios pequenos.

## 8. Plano de Testes Recomendado
1. Teste unitario de dominio por grupo:
- evento especializado aceitando apenas salas do proprio grupo.
2. Teste unitario de informatica:
- usa informatica quando existe opcao;
- usa computacao apenas quando informatica falha.
3. Teste de construcao inicial:
- preferencial livre deve ser usada;
- preferencial ocupada deve acionar fallback valido.
4. Teste de regressao de hard constraints:
- sem mistura indevida de grupos;
- sem alocacao em sala insuficiente.
5. Teste de relatorio:
- flags de preferencial e fallback preenchidas corretamente.

## 9. Entregaveis
1. Atualizacao das regras em constraints, construction, moves e objective.
2. Relatorio tecnico com comparativo antes versus depois.
3. Documentacao de operacao do novo fluxo para equipe.

## 10. Decisao de Projeto Registrada
A politica oficial passa a ser:
- sala preferencial com prioridade maxima na construcao;
- fallback controlado por grupo;
- excecao de contingencia informatica para computacao;
- proibicao de uso cruzado para os demais grupos especificos.
