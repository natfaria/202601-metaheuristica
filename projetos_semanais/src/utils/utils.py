"""
Utilitários de suporte para persistência de soluções e resultados do CVRP.
"""
import os
import re


def natural_sort(filenames: list) -> list:
    """
    Ordenação natural numérica (não lexicográfica).
    
    Ordena por números encontrados no filename, não por string.
    Ex: [A-n32, A-n101, A-n1001] em vez de [A-n1001, A-n101, A-n32]
    
    Parameters
    ----------
    filenames : list
        Lista de caminhos/nomes de arquivo.
    
    Returns
    -------
    list
        Lista ordenada numericamente.
    """
    def numeric_key(filename):
        # Extrai números do filename: A-n32-k5 → (1, 32, 5)
        numbers = tuple(map(int, re.findall(r'\d+', filename)))
        return numbers
    
    return sorted(filenames, key=numeric_key)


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


class SolutionFormatter:
    """
    Formata linhas de saída para terminal e CSV, centraliza cálculos comuns.

    Encapsula a lógica de formatação repetida em todos os CLIs (main_*.py):
    - Cálculo e formatação do gap
    - Inclusão do número de veículos
    - Construção de linhas para terminal e CSV com formato consistente

    Uso
    ---
    ::

        formatter = SolutionFormatter(algo_name="SA")
        header_terminal, header_csv = formatter.get_headers()
        
        linha_term, linha_csv = formatter.format_result(
            nome_arquivo="A-n32-k5",
            problema=problem,
            solucao=sol,
            custo_inicial=784,
            custo_final=800,
            tempo=10.5,
            viavel=True
        )
        print(linha_term)
        writer.write_row(linha_csv)
    """

    def __init__(self, algo_name: str = "ALGO"):
        """
        Inicializa o formatador.

        Parameters
        ----------
        algo_name : str
            Nome do algoritmo (ex: "SA", "ILS", "VNS") para o cabeçalho
            da tabela. Default: "ALGO".
        """
        self.algo_name = algo_name

    def get_headers(self) -> tuple[str, str]:
        """
        Retorna os cabeçalhos para terminal e CSV.

        Returns
        -------
        tuple[str, str]
            (header_terminal, header_csv) — ambos já formatados e prontos
            para impressão/gravação. O header_csv NÃO inclui quebra de linha.
        """
        header_csv = f"Instancia;Dim;Cap;Veiculos;Custo_Inicial;Custo_{self.algo_name};Tempo;Viavel;Otimo;Gap"
        
        header_terminal = (
            f"{'Instância':<15} | {'Dim':<3} | {'Cap':<4} | {'V':<3} | "
            f"{'Inicial':<7} | {self.algo_name:<7} | {'Tempo(s)':<8} | "
            f"{'Ok':<2} | {'Ótimo':<6} | {'Gap'}"
        )
        
        return header_terminal, header_csv

    def format_result(
        self,
        nome_arquivo: str,
        problema,
        solucao,
        custo_inicial: float,
        custo_final: float,
        tempo: float,
        viavel: bool
    ) -> tuple[str, str]:
        """
        Formata resultado de uma execução para terminal e CSV.

        Parameters
        ----------
        nome_arquivo : str
            Nome do arquivo (ex: "A-n32-k5.vrp").
        problema : ProblemInstance
            Objeto com dimension, capacity, optimal_value.
        solucao : Solution
            Objeto com routes (lista de rotas).
        custo_inicial : float
            Custo da solução inicial.
        custo_final : float
            Custo da solução final (após otimização).
        tempo : float
            Tempo de execução em segundos.
        viavel : bool
            Se a solução é viável (respeita capacidade).

        Returns
        -------
        tuple[str, str]
            (linha_terminal, linha_csv) — ambas sem quebra de linha no final.
            Prontas para print() ou writer.write_row().
        """
        nome_base = os.path.splitext(nome_arquivo)[0]
        n_veiculos = len(solucao.routes)
        otimo = problema.optimal_value
        
        # Cálculo do gap
        if otimo and viavel:
            gap_pct = ((custo_final - otimo) / otimo) * 100
            gap_str = f"{gap_pct:.2f}%"
            otimo_str = str(int(otimo))
        elif otimo:
            gap_str = "N/A(inf)"
            otimo_str = str(int(otimo))
        else:
            gap_str = "N/A"
            otimo_str = "N/A"
        
        # Status de viabilidade
        v_status_terminal = "S" if viavel else "N"
        v_status_csv = "S" if viavel else "N"
        
        # Linha para terminal
        linha_terminal = (
            f"{nome_base:<15} | {problema.dimension:<3} | {problema.capacity:<4} | "
            f"{n_veiculos:<3} | {custo_inicial:<7.0f} | {custo_final:<7.0f} | "
            f"{tempo:<8.3f} | {v_status_terminal:<2} | {otimo_str:<6} | {gap_str}"
        )
        
        # Linha para CSV
        linha_csv = (
            f"{nome_base};{problema.dimension};{problema.capacity};{n_veiculos};"
            f"{custo_inicial:.0f};{custo_final:.0f};{tempo:.4f};"
            f"{v_status_csv};{otimo_str};{gap_str}"
        )
        
        return linha_terminal, linha_csv