"""
Utilitários de suporte para persistência de soluções do CVRP.
"""
import os

def salvar_solucao(solucao, nome_base, pasta_destino):
    """
    Persiste uma solução no formato oficial de entrega (.sol).

    Cria a pasta de destino caso ela não exista, grava cada rota no
    formato ``Route #<idx>: <c1> <c2> ...`` e, na última linha, registra
    o custo total no formato ``Cost <valor>``.

    Parameters
    ----------
    solucao : Solution
        Objeto solução com ``routes`` (lista de listas de inteiros) e
        ``total_cost`` (propriedade calculada automaticamente).
    nome_base : str
        Nome do arquivo de saída sem extensão (ex.: ``"A-n32-k5"``).
    pasta_destino : str
        Caminho do diretório onde o arquivo ``.sol`` será gravado.
        Criado automaticamente se não existir.
    """
    os.makedirs(pasta_destino, exist_ok=True)
    caminho_arquivo = os.path.join(pasta_destino, f"{nome_base}.sol")
    
    with open(caminho_arquivo, 'w') as f:
        for idx, rota in enumerate(solucao.routes, start=1):
            rota_str = " ".join(str(cliente) for cliente in rota)
            f.write(f"Route #{idx}: {rota_str}\n")
        f.write(f"Cost {solucao.total_cost}\n")