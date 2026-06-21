#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
🦴 TESTE RÁPIDO LAZY CACHE 🦴
Roda teste sem todo o benchmark pesado
"""

import sys
sys.path.insert(0, 'src')

from parser import read_vrp_instance
from construction import clarke_wright_lambda
from alns import BestFitRepair, RandomDestruction
import numpy as np
import time

print("\n" + "="*70)
print("🦴 TESTE RÁPIDO - LAZY EVALUATION CACHE 🦴")
print("="*70)

# Carrega instância
print("\n1️⃣  Carregando instância...")
instance = read_vrp_instance('instances/A/A-n32-k5.vrp')
sol_inicial = clarke_wright_lambda(instance)
print(f"   ✓ {instance.name}, N={instance.dimension}, K={instance.num_vehicles}")

# Setup
destrutor = RandomDestruction()
rng = np.random.default_rng(42)
k_destruir = 15

print(f"\n2️⃣  Destruindo {k_destruir} clientes...")
sol_destruida, clientes = destrutor.destroy(sol_inicial, rng, k=k_destruir)
print(f"   ✓ {len(clientes)} clientes removidos")

# Test 1: Standard
print(f"\n3️⃣  Repair STANDARD (sem cache)...")
repair_std = BestFitRepair(use_lazy_cache=False)
t0 = time.perf_counter()
sol_std = repair_std.repair(sol_destruida.clone(), clientes)
t_std = time.perf_counter() - t0
print(f"   Tempo: {t_std*1000:.2f}ms")
print(f"   Custo: {sol_std.total_cost:.2f}")

# Test 2: Com cache
print(f"\n4️⃣  Repair COM CACHE (lazy)...")
repair_cache = BestFitRepair(use_lazy_cache=True)
t0 = time.perf_counter()
sol_cache = repair_cache.repair(sol_destruida.clone(), clientes)
t_cache = time.perf_counter() - t0
print(f"   Tempo: {t_cache*1000:.2f}ms")
print(f"   Custo: {sol_cache.total_cost:.2f}")

# Validação
print(f"\n5️⃣  VALIDAÇÃO:")
diff = abs(sol_std.total_cost - sol_cache.total_cost)
if diff < 0.01:
    print(f"   ✅ CORRETO! Diferença de custo: {diff:.6f} (aceitável)")
else:
    print(f"   ❌ ERRO! Diferença: {diff:.2f}")
    sys.exit(1)

# Speedup
speedup = t_std / t_cache if t_cache > 0 else float('inf')
reducao = 100 * (1 - t_cache / t_std)
print(f"   ⚡ Speedup: {speedup:.2f}x")
print(f"   📉 Redução: {reducao:.1f}%")

print("\n" + "="*70)
print("✅ TESTE PASSOU! Cache está funcionando corretamente.")
print("="*70 + "\n")
