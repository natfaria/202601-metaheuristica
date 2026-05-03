import os
import sys

# Adiciona o diretório src ao path para garantir que os imports funcionem
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from dataset import gerar_dados_interim
from features import construir_instancia_processada

def main():
    # Definição de caminhos relativos à raiz do projeto
    BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    PATH_RAW = os.path.join(BASE_DIR, 'data', 'raw')
    PATH_INTERIM = os.path.join(BASE_DIR, 'data', 'interim')

    print("Iniciando Pipeline de Dados...")
    
    # Etapa 1: Raw -> Interim
    gerar_dados_interim(PATH_RAW, PATH_INTERIM)
    print("✔ Dados Interim gerados com sucesso.")

    # Etapa 2: Interim -> Processed (Objetos em memória)
    salas, eventos = construir_instancia_processada(PATH_INTERIM)
    print(f"✔ Instância carregada: {len(salas)} salas e {len(eventos)} eventos.")

    # Teste de Visualização
    print("\nExemplo de Evento Carregado:")
    print(list(eventos.values())[0])

if __name__ == "__main__":
    main()