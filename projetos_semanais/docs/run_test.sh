#!/bin/bash
# 🦴 Script para testar Lazy Cache
set -e

echo "🦴 COMPILANDO alns.py..."
python3 -m py_compile src/alns.py
echo "✅ Compilação OK"

echo ""
echo "🦴 RODANDO TESTE RÁPIDO..."
python3 teste_rapido.py

echo ""
echo "✅ TUDO FUNCIONANDO!"
