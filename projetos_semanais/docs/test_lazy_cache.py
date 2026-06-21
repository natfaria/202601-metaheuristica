#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
🦴 TESTE LAZY EVALUATION CACHE 🦴

Valida que o cache lazy evaluation:
1. Produz EXATAMENTE o mesmo resultado que versão padrão
2. Mede o speedup real em diferentes cenários

Execução: python test_lazy_cache.py
"""

import sys
import time
sys.path.insert(0, 'src')

from parser import read_vrp_instance
from construction import clarke_wright_lambda
from alns import BestFitRepair, RandomDestruction
import numpy as np


def teste_correcao():
    """Valida que cache produz EXATO mesmo resultado"""
    print("\n" + "="*80)
    print("1️⃣  TESTE DE CORREÇÃO - Cache vs Standard")
    print("="*80)
    
    instance = read_vrp_instance('instances/A/A-n32-k5.vrp')
    sol_inicial = clarke_wright_lambda(instance)
    
    repair_std = BestFitRepair(use_lazy_cache=False)
    repair_cache = BestFitRepair(use_lazy_cache=True)
    
    destrutor = RandomDestruction()
    rng = np.random.default_rng(42)
    
    # Faz destruição
    sol_destruida, clientes_removidos = destrutor.destroy(sol_inicial, rng, k=10)
    
    # Repair padrão
    sol_std = repair_std.repair(sol_destruida, clientes_removidos)
    custo_std = sol_std.total_cost
    
    # Repair com cache
    sol_cache = repair_cache.repair(sol_destruida, clientes_removidos)
    custo_cache = sol_cache.total_cost
    
    print(f"\n✓ Instância: {instance.name} (N={instance.dimension}, K={instance.num_vehicles})")
    print(f"✓ Clientes destruídos: {len(clientes_removidos)}")
    print(f"  Custo Standard:  {custo_std:.2f}")
    print(f"  Custo com Cache: {custo_cache:.2f}")
    
    if abs(custo_std - custo_cache) < 0.01:
        print("✅ CORRETO! Cache produz exatamente o mesmo resultado")
        return True
    else:
        print(f"❌ ERRO! Diferença: {abs(custo_std - custo_cache):.2f}")
        return False


def teste_performance():
    """Mede speedup do cache em diferentes cenários"""
    print("\n" + "="*80)
    print("2️⃣  TESTE DE PERFORMANCE - Speedup real")
    print("="*80)
    
    instancias = [
        ('instances/A/A-n32-k5.vrp', 'A-n32-k5'),
        ('instances/B/B-n64-k9.vrp', 'B-n64-k9'),
    ]
    
    resultados = []
    
    for vrp_file, nome in instancias:
        try:
            instance = read_vrp_instance(vrp_file)
            sol_inicial = clarke_wright_lambda(instance)
            
            print(f"\n📊 {nome} (N={instance.dimension}, K={instance.num_vehicles})")
            print("-" * 60)
            
            destrutor = RandomDestruction()
            rng = np.random.default_rng(42)
            
            # Testa diferentes tamanhos de K
            for k in [10, 20, 30]:
                if k >= instance.dimension - 1:
                    continue
                
                tempos_std = []
                tempos_cache = []
                
                # 3 rodadas para média
                for rodada in range(3):
                    sol_destruida, clientes_removidos = destrutor.destroy(sol_inicial.clone(), rng, k=k)
                    
                    # Standard
                    repair_std = BestFitRepair(use_lazy_cache=False)
                    t0 = time.perf_counter()
                    sol_std = repair_std.repair(sol_destruida.clone(), clientes_removidos)
                    t_std = time.perf_counter() - t0
                    tempos_std.append(t_std)
                    
                    # Com cache
                    repair_cache = BestFitRepair(use_lazy_cache=True)
                    t0 = time.perf_counter()
                    sol_cache = repair_cache.repair(sol_destruida.clone(), clientes_removidos)
                    t_cache = time.perf_counter() - t0
                    tempos_cache.append(t_cache)
                
                t_std_med = sum(tempos_std) / len(tempos_std)
                t_cache_med = sum(tempos_cache) / len(tempos_cache)
                
                speedup = t_std_med / t_cache_med if t_cache_med > 0 else float('inf')
                reducao = 100 * (1 - t_cache_med / t_std_med)
                
                print(f"  K={k:2d}: Standard={t_std_med*1000:6.2f}ms, Cache={t_cache_med*1000:6.2f}ms | "
                      f"Speedup={speedup:.2f}x, Redução={reducao:.1f}%")
                
                resultados.append({
                    'instancia': nome,
                    'N': instance.dimension,
                    'K': k,
                    'speedup': speedup,
                    'reducao_pct': reducao,
                })
        
        except FileNotFoundError:
            print(f"⚠️ Instância não encontrada: {vrp_file}")
            pass
    
    return resultados


def resumo_final(resultados):
    """Mostra resumo dos ganhos"""
    print("\n" + "="*80)
    print("3️⃣  RESUMO DE GANHOS")
    print("="*80)
    
    if not resultados:
        print("Nenhum resultado para resumir")
        return
    
    print(f"\n📈 Statistícas de Speedup:")
    speedups = [r['speedup'] for r in resultados]
    reducoes = [r['reducao_pct'] for r in resultados]
    
    print(f"  Speedup médio: {sum(speedups)/len(speedups):.2f}x")
    print(f"  Speedup mínimo: {min(speedups):.2f}x")
    print(f"  Speedup máximo: {max(speedups):.2f}x")
    print(f"  Redução tempo média: {sum(reducoes)/len(reducoes):.1f}%")
    
    print(f"\n💾 Breakdown por K (clientes destruídos):")
    for k_val in sorted(set(r['K'] for r in resultados)):
        resultados_k = [r for r in resultados if r['K'] == k_val]
        speedup_k = sum(r['speedup'] for r in resultados_k) / len(resultados_k)
        print(f"  K={k_val}: {speedup_k:.2f}x speedup")
    
    print("\n" + "="*80)


def main():
    print("\n🦴 VALIDAÇÃO E BENCHMARK - LAZY EVALUATION CACHE 🦴\n")
    
    # 1. Teste de correção
    correcao_ok = teste_correcao()
    
    if not correcao_ok:
        print("\n❌ Teste de correção falhou! Não continue com benchmark.")
        return
    
    # 2. Teste de performance
    resultados = teste_performance()
    
    # 3. Resumo
    resumo_final(resultados)
    
    print("\n✅ TESTES COMPLETADOS!\n")


if __name__ == '__main__':
    main()
