"""
Utilitários de suporte para persistência de soluções e resultados do CVRP.
"""
import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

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


def format_result_line(
    instance_name: str,
    dimension: int,
    capacity: int,
    initial_cost: int,
    final_cost: int,
    elapsed_time: float,
    is_feasible: bool,
    optimal_value: int = None,
    num_vehicles: int = None,
) -> tuple:
    """
    Formata uma linha de resultado para impressão em terminal e CSV.

    Centraliza a lógica de cálculo de gap e formatação de resultados,
    unificando o padrão de saída entre todos os algoritmos. Similar a
    ``is_optimal_reached()`` e ``Solution.is_feasible()``, é um utilitário
    global que garante consistência.

    Parameters
    ----------
    instance_name : str
        Nome da instância (ex: "A-n32-k5").
    dimension : int
        Dimensão do problema (N).
    capacity : int
        Capacidade dos veículos.
    initial_cost : int
        Custo da solução inicial (ex: C&W).
    final_cost : int
        Custo da solução final (após algoritmo).
    elapsed_time : float
        Tempo decorrido em segundos.
    is_feasible : bool
        Se a solução final é viável (respeita capacidade e max_vehicles).
    optimal_value : int, optional
        Valor ótimo conhecido da instância (do .vrp COMMENT / BKS).
        Se None, gap será "N/A".
    num_vehicles : int, optional
        Número de veículos utilizados na solução (len(solution.routes)).
        Se None, exibe "N/A".

    Returns
    -------
    tuple
        (linha_terminal, linha_csv) formatadas e prontas para impressão.

    Notes
    -----
    **Exibição de BKS (Coluna Ótimo):**
    - Se optimal_value é None: "NA"
    - Se optimal_value é conhecido: Mostra o valor (ex: "784", "1034")
    - **Importante**: BKS é mostrado MESMO para soluções inviáveis, ajudando
      diagnóstico (permite comparar custo encontrado vs ótimo)
    
    **Cálculo de Gap:**
    - Se optimal_value é None: "N/A"
    - Se não viável: "N/A" (não calcula gap para inviável)
    - Se viável e optimal_value conhecido:
      - gap = (final_cost - optimal_value) / optimal_value * 100
      - Formato: "X.XX%"

    **Linhas geradas:**
    - Terminal: Alinhada em colunas fixas, formatação legível
    - CSV: Separada por ponto-e-vírgula (;), fácil importação em Excel

    Uso
    ---
    ::

        linha_term, linha_csv = format_result_line(
            instance_name="A-n32-k5",
            dimension=32,
            capacity=100,
            initial_cost=1200,
            final_cost=784,
            elapsed_time=15.25,
            is_feasible=True,
            optimal_value=784,
            num_vehicles=5
        )
        print(linha_term)
        writer.write_row(linha_csv)
    """
    # ── BKS: sempre exibir se disponível (mesmo para inviáveis) ────────────
    if optimal_value is None:
        optimal_str = "NA"
    else:
        optimal_str = str(optimal_value)

    # ── Cálculo de Gap: N/A se inviável, mesmo que BKS seja conhecido ──────
    if optimal_value is None or not is_feasible:
        gap = "N/A"
    else:
        if optimal_value > 0:
            gap_percent = ((final_cost - optimal_value) / optimal_value) * 100
            gap = f"{gap_percent:.2f}%"
        else:
            gap = "N/A"

    # ── String para número de veículos ─────────────────────────────────────
    vehicles_str = "NA" if num_vehicles is None else str(num_vehicles)

    # ── Formatação para Terminal (colunas fixas) ──────────────────────────
    linha_terminal = (
        f"{instance_name:<15} | {dimension:<3} | {capacity:<4} | "
        f"{initial_cost:<7} | {final_cost:<7} | {elapsed_time:<8.2f} | "
        f"{'S' if is_feasible else 'N':<1} | {vehicles_str:<3} | {optimal_str:<6} | {gap}"
    )

    # ── Formatação para CSV (valores separados por ;) ────────────────────
    linha_csv = (
        f"{instance_name};{dimension};{capacity};"
        f"{initial_cost};{final_cost};{elapsed_time:.4f};"
        f"{'S' if is_feasible else 'N'};{vehicles_str};{optimal_str};{gap}"
    )

    return linha_terminal, linha_csv


def get_result_headers(algorithm_name: str) -> tuple:
    """
    Retorna headers centralizados (CSV, terminal, separador) para cada algoritmo.

    Centraliza a lógica de cabeçalhos, evitando duplicação nos main_*.py.
    Similar a format_result_line(), é um utilitário global.

    Parameters
    ----------
    algorithm_name : str
        Nome do algoritmo. Opções:
        - "ACO", "ALNS", "SA", "Tabu", "ILS", "GRASP", "VNS", "BRKGA" (padrão com Veículos)
        - "GA" (com coluna Restarts)
        - "Heuristics" (com coluna Best_Lambda)

    Returns
    -------
    tuple
        (csv_header, terminal_header, separator_line)
        Prontos para uso em CSVReportWriter e print().

    Examples
    --------
    ::

        csv_header, cabecalho, sep = get_result_headers("ACO")
        with CSVReportWriter(..., csv_header) as writer:
            print(cabecalho)
            print(sep)
            # ... processar instâncias ...
    """
    # Algoritmos padrão (ACO, ALNS, SA, Tabu, ILS, GRASP, VNS, BRKGA)
    if algorithm_name in ["ACO", "ALNS", "SA", "Tabu", "ILS", "GRASP", "VNS", "BRKGA"]:
        csv_header = f"Instancia;Dim;Cap;Custo_Inicial;Custo_{algorithm_name};Tempo;Viavel;Veiculos;BKS;Gap"
        terminal_header = (
            f"{'Instância':<15} | {'Dim':<3} | {'Cap':<4} | "
            f"{'Inicial':<7} | {algorithm_name:<7} | {'Tempo(s)':<8} | "
            f"{'V':<1} | {'Veic':<3} | {'BKS':<6} | {'Gap'}"
        )
    elif algorithm_name == "GA":
        # Genetic Algorithm (com Restarts)
        csv_header = "Instancia;Dim;Cap;Custo_Inicial;Restarts;Custo_GA;Tempo;Viavel;Veiculos;BKS;Gap"
        terminal_header = (
            f"{'Instância':<15} | {'Dim':<3} | {'Cap':<4} | "
            f"{'Inicial':<7} | {'Restarts':<8} | {'GA':<7} | {'Tempo(s)':<8} | "
            f"{'V':<1} | {'Veic':<3} | {'BKS':<6} | {'Gap'}"
        )
    elif algorithm_name == "Heuristics":
        # Heurísticas construtivas (com Best_Lambda)
        csv_header = "Instancia;Dim;Cap;Best_Lambda;Custo_Final;Tempo;Viavel;Veiculos;BKS;Gap"
        terminal_header = (
            f"{'Instância':<15} | {'Dim':<3} | {'Cap':<3} | "
            f"{'Best_λ':<6} | {'Final':<7} | {'Tempo(s)':<7} | "
            f"{'V':<1} | {'Veic':<3} | {'BKS':<6} | {'Gap'}"
        )
    else:
        raise ValueError(f"algorithm_name inválido: {algorithm_name}")

    separator = "-" * len(terminal_header)
    return csv_header, terminal_header, separator