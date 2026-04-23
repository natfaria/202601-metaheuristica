import os
import glob
import time
from parser import read_vrp_instance
from construction import clarke_wright
from local_search import run_2opt, run_shift

def salvar_solucao(solucao, nome_base, pasta_destino):
    """Cria a pasta de destino e salva a solução no formato oficial."""
    os.makedirs(pasta_destino, exist_ok=True)
    caminho_arquivo = os.path.join(pasta_destino, f"{nome_base}.sol")
    
    with open(caminho_arquivo, 'w') as f:
        for idx, rota in enumerate(solucao.routes, start=1):
            rota_str = " ".join(str(cliente) for cliente in rota)
            f.write(f"Route #{idx}: {rota_str}\n")
        f.write(f"Cost {solucao.total_cost}\n")

def run_all_instances(folder_path: str):
    """Roda os algoritmos, imprime uma tabela formatada e salva os resultados."""
    padrao = os.path.join(folder_path, "*.vrp")
    arquivos = glob.glob(padrao)
    arquivos.sort()

    if not arquivos:
        print(f"Nenhum arquivo .vrp encontrado na pasta: {folder_path}")
        return

    # Define onde as soluções e o CSV serão salvos
    grupo = os.path.basename(folder_path)
    pasta_solucoes = os.path.join("solutions", "projeto_3", grupo)
    os.makedirs(pasta_solucoes, exist_ok=True)
    
    arquivo_csv = os.path.join(pasta_solucoes, "resultados_finais.csv")

    # Abre o arquivo CSV para escrita
    with open(arquivo_csv, 'w') as csv_file:
        # Escreve o cabeçalho no CSV
        csv_file.write("Instancia;Dimensao;Capacidade;Custo_C&W;Custo_2Opt;Custo_Shift;Tempo_Segundos;Viavel\n")
        
        # Imprime o cabeçalho BONITO no terminal
        cabecalho_terminal = f"{'Instância':<15} | {'Dim':<4} | {'Cap':<4} | {'C&W':<6} | {'2-Opt':<6} | {'Shift':<6} | {'Tempo (s)':<9} | {'Viável'}"
        print(cabecalho_terminal)
        print("-" * len(cabecalho_terminal))

        for filepath in arquivos:
            nome_arquivo = os.path.basename(filepath)
            nome_base = os.path.splitext(nome_arquivo)[0]
            start_time = time.time()
            
            try:
                # 1. Executa Otimização
                problem = read_vrp_instance(filepath)
                sol = clarke_wright(problem)
                custo_cw = sol.total_cost
                
                sol = run_2opt(sol)
                custo_2opt = sol.total_cost
                
                sol = run_shift(sol)
                custo_shift = sol.total_cost
                
                viavel = sol.is_feasible()
                tempo_total = time.time() - start_time
                
                # 2. Salva o arquivo .sol
                salvar_solucao(sol, nome_base, pasta_solucoes)
                
                # 3. Escreve a linha no arquivo CSV (escondido do usuário)
                csv_file.write(f"{nome_arquivo};{problem.dimension};{problem.capacity};{custo_cw};{custo_2opt};{custo_shift};{tempo_total:.3f};{viavel}\n")
                
                # 4. Imprime a linha alinhada no terminal
                linha_terminal = f"{nome_arquivo:<15} | {problem.dimension:<4} | {problem.capacity:<4} | {custo_cw:<6} | {custo_2opt:<6} | {custo_shift:<6} | {tempo_total:<9.3f} | {viavel}"
                print(linha_terminal)
                
            except Exception as e:
                print(f"{nome_arquivo:<15} | ERRO: {e}")

    print("-" * len(cabecalho_terminal))
    print(f"✅ Execução concluída!")
    print(f"📂 Arquivos .sol e planilha salvos em: {pasta_solucoes}/")

if __name__ == "__main__":
    pasta_instancias = "instances/A"
    
    print("Iniciando bateria de testes...\n")
    run_all_instances(pasta_instancias)