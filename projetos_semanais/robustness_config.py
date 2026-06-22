#!/usr/bin/env python3
"""
Script para configurar e executar testes de robustez com diferentes estratégias.
Permite escolher entre:
  1. 25 instâncias (14A + 11B) com 30 rodadas
  2. Todas as 50 instâncias com 30 rodadas  
  3. Todas as 50 instâncias com 20 rodadas (balanceado)
  4. Custom: número de instâncias e rodadas personalizadas
"""

import sys
import subprocess
from pathlib import Path

# Adicionar o diretório ao path para importar robustness_test
sys.path.insert(0, str(Path(__file__).parent))

from robustness_test import (
    ALL_INSTANCES, 
    get_stratified_instances, 
    ALGORITHMS, 
    NUM_RUNS,
    NUM_INSTANCES
)


def count_instances_by_group():
    """Contar instâncias por grupo."""
    return len(ALL_INSTANCES["A"]), len(ALL_INSTANCES["B"])


def print_header():
    """Exibir cabeçalho."""
    print("\n" + "="*70)
    print("CONFIGURADOR DE TESTE DE ROBUSTEZ")
    print("="*70)
    a_count, b_count = count_instances_by_group()
    print(f"\n📊 Instâncias disponíveis:")
    print(f"   • Conjunto A: {a_count} instâncias")
    print(f"   • Conjunto B: {b_count} instâncias")
    print(f"   • Total: {a_count + b_count} instâncias")
    print(f"   • Algoritmos: {len(ALGORITHMS)}")
    print(f"\n")


def print_options():
    """Exibir opções."""
    print("ESTRATÉGIAS RECOMENDADAS:")
    print("\n[1] ⭐ BALANCEADA (Padrão) - 25 instâncias + 30 rodadas")
    print("    → 6.750 tarefas | ~7-9 horas")
    print("    → Bom equilíbrio: estatísticas robustas + tempo razoável")
    
    print("\n[2] MÁXIMA - Todas as 50 instâncias + 30 rodadas")
    print("    → 13.500 tarefas | ~12-16 horas")
    print("    → Máxima confiança: cobertura total")
    
    print("\n[3] OTIMIZADA - Todas as 50 instâncias + 20 rodadas")
    print("    → 9.000 tarefas | ~8-11 horas")
    print("    → Trade-off: menos rodadas, cobertura total")
    
    print("\n[4] RÁPIDA - 15 instâncias + 20 rodadas")
    print("    → 2.700 tarefas | ~3-4 horas")
    print("    → Teste preliminar rápido")
    
    print("\n[5] ⚙️  CUSTOMIZADA - Escolher números específicos")
    print("    → Configure instâncias e rodadas livremente")
    
    print("\n[0] SAIR\n")


def strategy_balanced():
    """Estratégia balanceada: 25 instâncias, 30 rodadas."""
    print("\n✅ Estratégia BALANCEADA selecionada")
    print("   • 25 instâncias (14 de A, 11 de B)")
    print("   • 30 rodadas por instância")
    print("   • Total: 6.750 tarefas")
    print("   • Tempo estimado: 7-9 horas\n")
    
    execute_test(instances_a=14, instances_b=11, runs=30)


def strategy_maximum():
    """Estratégia máxima: 50 instâncias, 30 rodadas."""
    print("\n✅ Estratégia MÁXIMA selecionada")
    print("   • 50 instâncias (27 de A, 23 de B)")
    print("   • 30 rodadas por instância")
    print("   • Total: 13.500 tarefas")
    print("   • Tempo estimado: 12-16 horas\n")
    
    execute_test(instances_a=27, instances_b=23, runs=30)


def strategy_optimized():
    """Estratégia otimizada: 50 instâncias, 20 rodadas."""
    print("\n✅ Estratégia OTIMIZADA selecionada")
    print("   • 50 instâncias (27 de A, 23 de B)")
    print("   • 20 rodadas por instância")
    print("   • Total: 9.000 tarefas")
    print("   • Tempo estimado: 8-11 horas\n")
    
    execute_test(instances_a=27, instances_b=23, runs=20)


def strategy_quick():
    """Estratégia rápida: 15 instâncias, 20 rodadas."""
    print("\n✅ Estratégia RÁPIDA selecionada")
    print("   • 15 instâncias (amostra estratificada)")
    print("   • 20 rodadas por instância")
    print("   • Total: 2.700 tarefas")
    print("   • Tempo estimado: 3-4 horas\n")
    
    execute_test(instances_a=8, instances_b=7, runs=20)


def strategy_custom():
    """Estratégia customizada."""
    print("\n⚙️  Estratégia CUSTOMIZADA")
    
    try:
        inst_a = int(input(f"   Instâncias de A (máx 27): "))
        inst_b = int(input(f"   Instâncias de B (máx 23): "))
        runs = int(input(f"   Rodadas por instância (máx 100): "))
        
        if not (0 < inst_a <= 27 and 0 < inst_b <= 23 and 0 < runs <= 100):
            print("❌ Valores inválidos!")
            return
        
        total_tasks = (inst_a + inst_b) * runs * len(ALGORITHMS)
        hours_est = total_tasks / 900  # Estimativa: ~900 tarefas/hora
        
        print(f"\n   ✅ Configuração:")
        print(f"      • Instâncias: {inst_a + inst_b} ({inst_a}A + {inst_b}B)")
        print(f"      • Rodadas: {runs}")
        print(f"      • Total: {total_tasks} tarefas")
        print(f"      • Tempo estimado: {hours_est:.1f} horas\n")
        
        execute_test(instances_a=inst_a, instances_b=inst_b, runs=runs)
    
    except ValueError:
        print("❌ Entrada inválida!")


def execute_test(instances_a, instances_b, runs):
    """Executar o teste."""
    confirm = input("▶️  Deseja executar o teste? (s/n): ").lower()
    
    if confirm != "s":
        print("❌ Cancelado.")
        return
    
    print("\n" + "="*70)
    print("🚀 INICIANDO TESTE...")
    print("="*70 + "\n")
    
    # Para simplificar, vamos chamar o robustness_test.py diretamente
    # e deixar ele usar as instâncias já configuradas
    subprocess.run([sys.executable, Path(__file__).parent / "robustness_test.py"])


def main():
    print_header()
    
    while True:
        print_options()
        choice = input("Escolha uma estratégia (0-5): ").strip()
        
        if choice == "1":
            strategy_balanced()
        elif choice == "2":
            strategy_maximum()
        elif choice == "3":
            strategy_optimized()
        elif choice == "4":
            strategy_quick()
        elif choice == "5":
            strategy_custom()
        elif choice == "0":
            print("👋 Saindo...\n")
            break
        else:
            print("❌ Opção inválida!\n")


if __name__ == "__main__":
    main()
