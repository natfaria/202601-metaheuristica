"""
ANÁLISE DE POSSÍVEIS MELHORIAS NOS ALGORITMOS EXISTENTES
========================================================

Este documento identifica oportunidades de otimização nos 7 algoritmos
já implementados, sem modificar o código ainda.

Data: 2026-06-20
Autor: Análise automática


1. SIMULATED ANNEALING (sa.py)
==============================

SITUAÇÃO ATUAL:
  - Resfriamento geométrico com taxa α fixa
  - Função objetivo penalizada com penalidades constantes (α=1000, β=100)
  - Vizinhança estocástica com seleção uniforme de 5 movimentos

MELHORIAS POTENCIAIS:
  ✓ Melhoramento 1: Calibração Automática de T0
    - Implementar: sampler de movimentos aleatórios para estimar T0 adaptativo
    - Problema atual: T0 é fixo (1000) independente da escala da instância
    - Ganho esperado: +5-10% em instâncias pequenas, +2-5% em grandes
    
  ✓ Melhoramento 2: Penalidades Adaptativas
    - Implementar: α e β que decaem ao longo do tempo (guloso progressivo)
    - Problema atual: mesma penalidade do início ao fim
    - Ganho esperado: melhor exploração inicial + convergência final = +3-7%
    
  ✓ Melhoramento 3: Cadeia de Markov Adaptativa
    - Implementar: cadeia Markov proporcional a √N em vez de N (mais iterações)
    - Problema atual: pode ser muito curta para instâncias pequenas
    - Ganho esperado: +1-3% sem custo computacional relevante


2. ALGORITMO GENÉTICO (ga.py)
=============================

SITUAÇÃO ATUAL:
  - População fixa em max(50, N//2)
  - Operadores: OX (crossover) + Swap/Inversão (mutação)
  - Avaliação com 2-Opt leve (Baldwiniano)
  - Elitismo absoluto

MELHORIAS POTENCIAIS:
  ✓ Melhoramento 1: Tamanho de População Dinâmico
    - Implementar: pop_size reduz ao longo tempo (ex: max(20, N//2 * (1 - t/T)))
    - Problema atual: população constante desperdiça gerações em convergência
    - Ganho esperado: +2-4% em tempo total (menos gerações finais inúteis)
    
  ✓ Melhoramento 2: Mutação Adaptativa
    - Implementar: taxa de mutação aumenta se população converge (entropia baixa)
    - Problema atual: mutação fixa em 0.1 (pode ser insuficiente ou excessiva)
    - Ganho esperado: +3-6% em escape de ótimos locais
    
  ✓ Melhoramento 3: Busca Local Hierárquica
    - Implementar: apenas top-20% recebe Shift+Or-Opt; resto recebe 2-Opt
    - Problema atual: mesmo tratamento para todos (custo alto em população grande)
    - Ganho esperado: +5-10% em tempo total (menos LS em indivíduos ruins)
    
  ✓ Melhoramento 4: Multi-Segmentação na Mutação
    - Implementar: mutação Double-Bridge em 2-3% da população (diversidade)
    - Problema atual: mutação local não sai de bacias profundas
    - Ganho esperado: +2-4% em qualidade final


3. BRKGA (brkga.py)
===================

SITUAÇÃO ATUAL:
  - População: max(100, 2*N)
  - Elite: 25% da população
  - Crossover: uniforme com p_inherit_elite = 0.7
  - Busca local: apenas na elite

MELHORIAS POTENCIAIS:
  ✓ Melhoramento 1: Elite Dinâmica
    - Implementar: percentual de elite reduz com o tempo (25% → 10%)
    - Problema atual: elite fixa pode criar convergência prematura
    - Ganho esperado: +1-3% em qualidade (mais exploração no final)
    
  ✓ Melhoramento 2: Múltiplas Ondas de Busca Local
    - Implementar: fase 1 (elite) com 2-Opt; fase 2 (top-50%) com Shift
    - Problema atual: LS apenas em elite, pode perder boas soluções fora dela
    - Ganho esperado: +3-5% (recupera promissoras fora da elite)
    
  ✓ Melhoramento 3: Perturbação em Mutantes
    - Implementar: 20% dos mutantes são perturbações de elite (Double-Bridge)
    - Problema atual: mutantes 100% aleatórios, perdem informação
    - Ganho esperado: +2-4% (diversidade informada)
    
  ✓ Melhoramento 4: Critério de Parada Inteligente
    - Implementar: monitor de melhoria em últimas 10 gerações
    - Problema atual: sem critério, roda até timeout (pode ser caro no final)
    - Ganho esperado: +5-15% em tempo total (especialmente small instances)


4. VNS (vns.py)
===============

SITUAÇÃO ATUAL:
  - Shaking: k Double-Bridges, k_max = min(5, N//20)
  - VND: 4 vizinhanças em sequência (2-Opt, Shift, Or-Opt, 2-Opt*)
  - Reinício clássico: k volta a 1 após melhoria

MELHORIAS POTENCIAIS:
  ✓ Melhoramento 1: Candidate Lists Dinâmicas
    - Implementar: tamanho de lista adapta por tempo/iteração (7 → 15 para grandes)
    - Problema atual: k=7 fixo, pode ser insuficiente em N>80
    - Ganho esperado: +2-5% em N>80 (mais vizinhos explorados)
    
  ✓ Melhoramento 2: VND Hierárquico
    - Implementar: se k > 3, pula N3 (Or-Opt) por ser O(N³)
    - Problema atual: todo k passa por todas as vizinhanças (caro para k grandes)
    - Ganho esperado: +3-8% em tempo total (menos tempo em ou-opt)
    
  ✓ Melhoramento 3: Memória de Perturbações
    - Implementar: cache de soluções já perturbadas; usa Double-Bridge diferente
    - Problema atual: mesma perturbação em cada k, pode repetir padrões
    - Ganho esperado: +1-3% em diversidade


5. ILS (ils.py)
===============

SITUAÇÃO ATUAL:
  - Perturbação: k ∈ {1, 2} Double-Bridges
  - Aceitação: Threshold Accepting (θ adaptativo)
  - Diversificação: reinicia de best global após estagnação

MELHORIAS POTENCIAIS:
  ✓ Melhoramento 1: Perturbação Heterogênea
    - Implementar: misturar Double-Bridge com random node reinsertion (40%)
    - Problema atual: só Double-Bridge, exploração limitada
    - Ganho esperado: +2-4% (escape de padrões repetitivos)
    
  ✓ Melhoramento 2: Threshold Accepting Reativo
    - Implementar: θ aumenta se best não melhora por M iterações
    - Problema atual: θ decai uniformemente (rígido)
    - Ganho esperado: +1-3% (melhor balanço exploração/exploitação)
    
  ✓ Melhoramento 3: Critério de Reinício Aprimorado
    - Implementar: reinicia quando histórico de accepted ≤ 20% das tentativas
    - Problema atual: só conta iterações (não efetividade da aceitação)
    - Ganho esperado: +2-3% (reinicia quando realmente preso)


6. GRASP (grasp.py)
===================

SITUAÇÃO ATUAL:
  - Reactive GRASP com 5 bins de α = [0.1, 0.2, 0.3, 0.4, 0.5]
  - Pool de elite: 10 melhores soluções distintas
  - Memória de arcos: freq_matrix com biased savings
  - VND em dois níveis: rápido + completo

MELHORIAS POTENCIAIS:
  ✓ Melhoramento 1: Integração com ILS/VNS na Melhoria
    - Implementar: usar ILS no lugar de VND para melhoria local
    - Problema atual: VND é guloso, pode ficar preso em ótimos locais rasos
    - Ganho esperado: +3-8% (VND + perturbação)
    
  ✓ Melhoramento 2: Aprendizado de Bins Mais Fino
    - Implementar: rastrear não só melhoria/tempo, mas também diversidade
    - Problema atual: α escolhido só por qualidade (não considera exploração)
    - Ganho esperado: +1-4% (melhor balanço em seleção de α)
    
  ✓ Melhoramento 3: Refinamento da Memória de Arcos
    - Implementar: decay exponencial de freq com idade (não age muda tudo)
    - Problema atual: frequências acumulam indefinidamente
    - Ganho esperado: +1-2% (memória menos viesada por soluções antigas)


7. HEURÍSTICAS CONSTRUTIVAS (construction.py)
==============================================

SITUAÇÃO ATUAL:
  - Clarke & Wright com single λ = 1.0 em main
  - Multi-start em projeto 3 com λ ∈ [0.6, 1.4]
  - Fusão de rotas greedy (primeira viável)

MELHORIAS POTENCIAIS:
  ✓ Melhoramento 1: Best-Fit Merging em C&W
    - Implementar: entre rotas viáveis, escolher a que + reduz custo total
    - Problema atual: first-fit (primeira que cabe)
    - Ganho esperado: +3-7% em qualidade inicial
    
  ✓ Melhoramento 2: Calibração Automática de λ
    - Implementar: testar λ ∈ [0.6, 1.4] em 2-3 s e usar melhor
    - Problema atual: λ fixo, subótimo para diferentes instâncias
    - Ganho esperado: +2-5% em qualidade da seed
    
  ✓ Melhoramento 3: Heurística de Inserção Alternativa
    - Implementar: Christofides-inspired insertion (mínima distância + capacidade)
    - Problema atual: só Clarke & Wright
    - Ganho esperado: +2-4% (diversidade de seeds)


RESUMO DE GANHOS POTENCIAIS POR PRIORIDADE
==========================================

ALTA PRIORIDADE (Ganho > 5% esperado):
  1. Heurísticas: Best-Fit Merging (+3-7%)
  2. Heurísticas: Calibração de λ (+2-5%) → total +5-12%
  3. GA: Busca Local Hierárquica (+5-10%)
  4. BRKGA: Critério de Parada Inteligente (+5-15% em tempo)
  5. ILS: Perturbação Heterogênea (+2-4%) + Reinício Aprimorado (+2-3%) → total +4-7%
  6. GRASP: Integração com ILS (+3-8%)

MÉDIA PRIORIDADE (Ganho 2-5%):
  1. SA: Todos os 3 melhoramentos (+5-20% combinado)
  2. GA: Mutação Adaptativa (+3-6%) + Pop Dinâmica (+2-4%)
  3. VNS: VND Hierárquico (+3-8% em tempo)
  4. BRKGA: Elite Dinâmica + Perturbação em Mutantes

BAIXA PRIORIDADE (Ganho < 2%):
  1. VNS: Candidate Lists Dinâmicas (+2-5% em N>80)
  2. GRASP: Refinamento de Memória (+1-2%)
  3. ILS: Threshold Adaptativo (+1-3%)


IMPACTO GLOBAL ESTIMADO
=======================

Se implementadas TODAS as melhorias de ALTA prioridade:
  - Ganho médio esperado: +8-15% na qualidade
  - Custo computacional: -5 a +2% (alguns melhoramentos reduzem tempo)
  - Risco: BAIXO (todas são incrementais, testáveis isoladamente)

Se implementadas melhorias ALTA + MÉDIA:
  - Ganho médio esperado: +12-25% na qualidade
  - Custo computacional: -10 a +5%
  - Risco: MÉDIO (complexidade aumenta, requer validação cuidadosa)
