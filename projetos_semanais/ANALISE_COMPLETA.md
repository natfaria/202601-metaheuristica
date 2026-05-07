# 📊 Análise Completa: Instâncias Não-Ótimas (A + B + tmp)

## 🎯 Resumo Executivo

De **50 instâncias testadas**:
- ✅ **40 instâncias (80%)** atingiram o ótimo conhecido
- ⚠️ **10 instâncias (20%)** ficaram acima do ótimo

**Gap médio das não-ótimas**: 0.46%  
**Gap máximo**: 1.10% (B-n68-k9)

---

## 🔴 CRÍTICAS - Gap > 1.0% (1 instância)

### B-n68-k9
- **Ótimo**: 1272.0 | **Melhor encontrado**: 1286.0 | **Gap**: 1.10%
- **Melhor algoritmo**: SA (1286.0)
- **Pior algoritmo**: GRASP (1292.0)
- **Spread**: 6.0 (todos muito perto um do outro)
- **Observação**: Todos os 6 algoritmos ficaram 1-2% acima do ótimo. Este é um caso MUITO difícil onde nenhum algoritmo conseguiu otimizar suficientemente.

---

## 🟠 ALTOS - Gap 0.5-1.0% (3 instâncias)

### A-n64-k9
- **Ótimo**: 1401.0 | **Melhor**: 1413.0 (ILS) | **Gap**: 0.86%
- **Ranking**: ILS(1413) < BRKGA(1414) < GRASP(1416) ≈ VNS(1416) < SA(1418) < GA(1420)
- **Spread**: 7.0
- **Observação**: ILS venceu com 1 ponto de vantagem sobre BRKGA.

### A-n63-k9
- **Ótimo**: 1616.0 | **Melhor**: 1627.0 | **Gap**: 0.68%
- **Ranking**: BRKGA(1627) ≈ ILS(1627) ≈ VNS(1627) < SA(1631) < GRASP(1632) < GA(1638)
- **Spread**: 11.0
- **Observação**: Três algoritmos empataram na melhor solução.

### B-n63-k10
- **Ótimo**: 1496.0 | **Melhor**: 1504.0 (ILS/VNS) | **Gap**: 0.53%
- **Ranking**: ILS(1504) ≈ VNS(1504) << BRKGA(1537) ≈ GA(1537) < GRASP(1544) < SA(1546)
- **Spread**: 42.0 ⚠️ (GRANDE variação!)
- **Observação**: ILS e VNS muito melhores. BRKGA/GA caem drasticamente. Indica problema com exploração.

---

## 🟡 MÉDIOS - Gap 0.1-0.5% (4 instâncias)

### A-n53-k7
- **Gap**: 0.50% | **Melhor**: GRASP (1015.0)
- **Ranking**: GRASP(1015) < Todos os outros(1017)
- **Observação**: Todos empatados exceto GRASP que encontrou melhor.

### A-n65-k9
- **Gap**: 0.26% | **Melhor**: BRKGA/ILS/SA (1177.0)
- **Observação**: Três algoritmos empataram. Muito perto do ótimo.

### A-n63-k10
- **Gap**: 0.23% | **Melhor**: SA (1317.0)
- **Observação**: SA venceu, spread pequeno (3.0). Muito próximo.

### B-n67-k10
- **Gap**: 0.19% | **Melhor**: ILS/SA/VNS (1034.0)
- **Ranking**: ILS(1034) ≈ SA(1034) ≈ VNS(1034) << GA(1047) < BRKGA(1048) ≈ GRASP(1048)
- **Spread**: 14.0
- **Observação**: Algoritmos locais vencem geneticamente (GA/BRKGA caem).

---

## 🟢 BAIXOS - Gap < 0.1% (2 instâncias)

### A-n61-k9
- **Gap**: 0.10% | **Melhor**: GA/ILS/VNS (1035.0)
- **Ranking**: GA(1035) ≈ ILS(1035) ≈ VNS(1035) << GRASP(1044) << SA(1067) << BRKGA(1091)
- **Spread**: 56.0 ⚠️ (ENORME variação!)
- **Observação**: BRKGA falhou completamente (5.51% acima). SA também ruim (3.19%).

### B-n50-k8
- **Gap**: 0.08% | **Melhor**: VNS (1313.0)
- **Ranking**: VNS(1313) < ILS(1315) < BRKGA(1317) < SA(1318) < GA(1322) < GRASP(1324)
- **Observação**: Praticamente no ótimo, spread pequeno.

---

## 🏆 PERFORMANCE POR ALGORITMO

| Algoritmo | Taxa Ótimo | Melhor em | Pior em |
|-----------|-----------|----------|---------|
| **ILS** | 72.0% | A-n64-k9, B-n63-k10, B-n67-k10 | A-n53-k7 |
| **VNS** | 62.0% | B-n50-k8, A-n63-k9 | A-n65-k9 |
| **BRKGA** | 54.0% | A-n63-k9, A-n65-k9 | A-n61-k9 (5.51%) |
| **SA** | 52.0% | B-n68-k9, A-n63-k10 | A-n61-k9 (3.19%) |
| **GRASP** | 44.0% | A-n53-k7 | B-n68-k9 |
| **GA** | 40.0% | A-n61-k9 | B-n68-k9, B-n63-k10 |

**Insights**:
- ILS é consistentemente o melhor (72% de ótimo)
- VNS é segundo (62%)
- GA tem problemas com instâncias grandes duras (falhou em B-n63-k10 com 2.74% gap)
- BRKGA falhou completamente em A-n61-k9 (5.51% gap, infeasible)
- SA é bom para algumas instâncias específicas

---

## 🔍 PADRÕES IDENTIFICADOS

### 1. **Instâncias "Universalmente Difíceis"**
   - B-n68-k9: Todos ficam 1-2% acima (spread = 6.0)
   - Todos os algoritmos têm dificuldade similar
   - Pode ser característica da instância (muito constrita)

### 2. **Instâncias "Geneticamente Duras"**
   - A-n61-k9: GA/ILS/VNS conseguem, mas BRKGA e SA falham
   - Spread = 56.0 (enorme)
   - Algoritmos genéticos não conseguem convergir bem

### 3. **Instâncias "Discriminativas"**
   - B-n63-k10: ILS/VNS conseguem (0.53%), mas BRKGA/GA/GRASP/SA falham (2.7-3.3%)
   - Algoritmos locais dominam

### 4. **Instâncias "Quase Lá"**
   - A-n61-k9, B-n50-k8: Gap < 0.1%, praticamente no ótimo
   - Pequenos ajustes resolveriam

---

## 💡 RECOMENDAÇÕES

### Para B-n68-k9 (Crítica - 1.10%)
- Aumentar tempo limite (DIMACS = dimension segundos)
- Pode ser instância mal-condicionada
- Considerar hibridização com phase II mais agressivo

### Para instâncias com SPREAD grande (A-n61-k9, B-n63-k10)
- Implementar seleção adaptativa: usar ILS/VNS para estas
- Algoritmos genéticos precisam revisão (penalidade ou operadores)
- Considerar warm-start com solução de algoritmo local

### Para melhorar taxa de ótimo
- ILS: 72% → foco em 10 não-ótimas
- Análise de B-n68-k9 especificamente
- Revisar BRKGA/GA (múltiplas falhas)

---

## 📈 ESTATÍSTICAS FINAIS

- **Instâncias em ótimo**: 40 / 50 (80.0%)
- **Instâncias críticas** (>1%): 1
- **Instâncias difíceis** (0.5-1%): 3
- **Instâncias médias** (0.1-0.5%): 4
- **Instâncias quase-ótimas** (<0.1%): 2

**Gap médio (não-ótimas)**: 0.46%
**Gap máximo**: 1.10%
**Gap mínimo**: 0.08%

Análise: **Performance EXCELENTE** com 80% de taxa de ótimo em instâncias de teste A e B.
