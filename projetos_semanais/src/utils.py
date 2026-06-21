"""
Utilitários de suporte para persistência de soluções e resultados do CVRP.
"""
import os
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from parser import ProblemInstance


class CSVReportWriter:
    """
    Gerenciador de contexto para gravação de relatórios em CSV.

    Encapsula a lógica repetida em todos os orquestradores main_*.py:
    - Criar/abrir arquivo CSV
    - Escrever cabeçalho
    - Escrever linhas de resultado linha por linha
    - Fechar arquivo automaticamente

    Uso
    ---
    ::

        with CSVReportWriter(output_dir, "resultados_vns.csv", header) as writer:
            writer.write_row(f"{instancia};{dim};{cap};...")
            writer.write_row(f"{instancia2};{dim2};{cap2};...")

    O arquivo é criado no diretório especificado e o caminho completo
    pode ser recuperado via ``writer.get_filepath()``.
    """

    def __init__(self, output_dir: str, filename: str, header_row: str) -> None:
        """
        Inicializa o gerenciador de CSV.

        Parameters
        ----------
        output_dir : str
            Diretório onde o CSV será salvo. Criado automaticamente.
        filename : str
            Nome do arquivo (ex: ``"resultados_vns.csv"``).
        header_row : str
            String com o cabeçalho do CSV (ex: ``"Instancia;Dim;Cap;...``").
            Não incluir quebra de linha — é adicionada automaticamente.
        """
        self.output_dir = output_dir
        self.filename = filename
        self.header_row = header_row
        self.filepath = None
        self.file = None

    def __enter__(self):
        """Abre o arquivo CSV e escreve o cabeçalho."""
        os.makedirs(self.output_dir, exist_ok=True)
        self.filepath = os.path.join(self.output_dir, self.filename)
        self.file = open(self.filepath, 'w', encoding='utf-8')
        self.file.write(self.header_row + '\n')
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Fecha o arquivo."""
        if self.file:
            self.file.close()

    def write_row(self, row_str: str) -> None:
        """
        Escreve uma linha no CSV.

        Parameters
        ----------
        row_str : str
            String com os dados da linha, separados por ponto-e-vírgula.
            Não incluir quebra de linha — é adicionada automaticamente.
        """
        if not self.file or self.file.closed:
            raise RuntimeError("CSVReportWriter não está em contexto ativo (use 'with')")
        self.file.write(row_str + '\n')

    def get_filepath(self) -> str:
        """
        Retorna o caminho completo do arquivo CSV.

        Returns
        -------
        str
            Caminho absoluto do arquivo.
        """
        return self.filepath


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


def is_optimal_reached(cost: int, problem: 'ProblemInstance') -> bool:
    """
    Condicional global para early stopping — verifica se o ótimo foi atingido.

    Funciona como um critério unificado similar a ``Solution.is_feasible()``,
    permitindo que todos os algoritmos (SA, VNS, ILS, ACO, GRASP, Tabu,
    ALNS, GA, BRKGA) interrupam a busca quando uma solução ótima for
    encontrada.

    Parameters
    ----------
    cost : int
        Custo total da solução encontrada.
    problem : ProblemInstance
        Instância do problema com ``optimal_value`` (pode ser None).

    Returns
    -------
    bool
        ``True`` se o custo atingiu o valor ótimo conhecido;
        ``False`` se o ótimo é desconhecido ou ainda não foi atingido.

    Notes
    -----
    Uso recomendado:
    ::

        from utils import is_optimal_reached

        while time.time() - t_start < time_limit:
            # ... lógica do algoritmo ...
            if is_optimal_reached(best_cost, problem):
                break  # Early stop: ótimo encontrado

    Esta função garante que **todos os algoritmos respeitam o mesmo
    critério de parada**, independentemente de implementação interna.
    """
    if problem.optimal_value is None:
        return False
    return cost <= problem.optimal_value