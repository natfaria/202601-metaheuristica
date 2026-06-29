"""Leitura dos artefatos processados da instancia de timetabling.

Este modulo converte os CSVs finais gerados pelo pipeline em objetos de dominio
que podem ser consumidos pelo decoder e, futuramente, pelos operadores da
meta-heuristica de Simulated Annealing.

Classes
-------
DataLoader
    Faixada de leitura para salas, eventos e horarios processados.
"""

import pandas as pd
import os
from models import Sala, Evento, Horario
from data_pipeline.cleaning import classificar_periodo

class DataLoader:
    """Carrega a instancia processada a partir de um diretorio de dados.

    Parameters
    ----------
    processed_dir : str
        Caminho para a pasta que contem os CSVs processados da instancia.

    Attributes
    ----------
    dir : str
        Diretorio-base usado para localizar os artefatos de entrada.
    """
    def __init__(self, processed_dir: str):
        self.dir = processed_dir

    def carregar_salas(self) -> dict:
        """Carrega o inventario de salas como dicionario indexado por ID.

        Returns
        -------
        dict[str, Sala]
            Mapeamento de identificador de sala para objeto ``Sala``.
        """
        df = pd.read_csv(os.path.join(self.dir, 'salas_processadas.csv'), sep=';')
        salas = {}
        for _, row in df.iterrows():
            try:
                cap = int(float(row['capacidade']))
            except ValueError:
                cap = 0  # Se for '---', 'nan' ou vazio, assume capacidade zero
                
            try:
                andar_val = int(float(row['andar']))
            except (ValueError, KeyError):
                andar_val = -1

            recursos_raw = str(row['recursos'])
            salas[str(row['id_sala'])] = Sala(
                id_sala=str(row['id_sala']),
                nome=row['nome'],
                capacidade=cap,
                unidade=row['unidade'],
                recursos=recursos_raw.split(',') if recursos_raw not in ('nenhum', 'nan', '', '---') else [],
                tipo=str(row.get('tipo', '')),
                andar=andar_val
            )
        return salas

    def carregar_eventos(self, eventos_path=None) -> list:
        """Carrega a lista de eventos atomicos da instancia.
        
        Parameters
        ----------
        eventos_path : str, optional
            Caminho customizado para eventos_processados.csv.
            Se None, usa o caminho padrão (self.dir/eventos_processados.csv).

        Returns
        -------
        list of Evento
            Eventos prontos para serem inseridos na matriz de alocacao.
        """
        if eventos_path is None:
            eventos_path = os.path.join(self.dir, 'eventos_processados.csv')
        
        df = pd.read_csv(eventos_path, sep=';', na_filter=False)
        eventos = []
        
        for _, row in df.iterrows():
            try:
                vagas_evento = int(float(row['vagas']))
            except (ValueError, KeyError):
                vagas_evento = 0  # Se for '---', 'nan', vazio ou coluna ausente, assume 0

            horario_val = str(row.get('horario', ''))
            
            # Carregar sala_obrigatoria (novo campo do CSV)
            sala_obrigatoria_raw = str(row.get('sala_obrigatoria', ''))
            if sala_obrigatoria_raw not in ('', 'nan', 'None', '---', '0', '0.0'):
                sala_obrigatoria = sala_obrigatoria_raw.split('.')[0]  # Remove '.0' residual
            else:
                sala_obrigatoria = None
            
            # Carregar grupo_especifico (novo campo do CSV)
            grupo_especifico = str(row.get('grupo_especifico', '')).strip()
            # Validar valores conhecidos
            valid_grupos = {'teorica', 'informatica', 'computacao', 'biologia', 'fisica', 'quimica', 'eletronica', 'materiais', ''}
            if grupo_especifico not in valid_grupos:
                grupo_especifico = ''  # Default se inválido
            
            # Compatibilidade retroativa: se sala_pinada existe mas sala_obrigatoria não foi definida
            if sala_obrigatoria is None:
                sala_pinada_raw = str(row.get('sala_pinada', ''))
                if sala_pinada_raw not in ('', 'nan', 'None', '---'):
                    sala_obrigatoria = sala_pinada_raw.split('.')[0]
            
            eventos.append(Evento(
                id_evento=int(row['id_evento']),
                id_agrupador=str(row['id_agrupador']),
                cod_uc=str(row['cod_uc']),
                disciplina=row['disciplina'],
                professor=row['professor'],
                turma=row['turma'],
                vagas=vagas_evento,
                nivel_curso=str(row.get('nivel_curso', 'grad')).strip().lower() or 'grad',
                recurso_exigido=row['recurso_exigido'],
                dia=str(row.get('dia', '')),
                horario=horario_val,
                periodo=classificar_periodo(horario_val),
                alocacao_historica=str(row.get('alocacao_historica', '')),
                sala_obrigatoria=sala_obrigatoria,
                grupo_especifico=grupo_especifico
            ))
        return eventos

    def carregar_horarios(self) -> list:
        """Carrega os timeslots disponiveis para alocacao.

        Returns
        -------
        list of Horario
            Sequencia de slots discretizados que definem o eixo temporal da
            matriz de alocacao.
        """
        df = pd.read_csv(os.path.join(self.dir, 'horarios_disponiveis.csv'), sep=';')
        return [Horario(row['dia'], row['horario'], row['periodo']) for _, row in df.iterrows()]

    def carregar_distancias(self) -> dict:
        """Carrega a matriz de distancias Manhattan entre pares de salas.

        Le ``distancias.csv`` (formato long: sala_a;sala_b;distancia), gerado
        a partir do mapa manual ``dist_matrix.csv`` pelo pipeline. O arquivo
        contem o triangulo superior (i <= j) mais os pares reflexivos (s,s)=0.
        Este metodo expande a simetria, garantindo que
        ``dist[(a, b)] == dist[(b, a)]``.

        Returns
        -------
        dict[tuple[str, str], int]
            Mapeamento ``{(id_sala_a, id_sala_b): distancia}`` para todos os
            pares ordenados, incluindo pares reflexivos ``(s, s) = 0``.
        """
        df = pd.read_csv(os.path.join(self.dir, 'distancias.csv'), sep=';')
        dist = {}
        for _, row in df.iterrows():
            a, b, d = str(row['sala_a']), str(row['sala_b']), int(row['distancia'])
            dist[(a, b)] = d
            dist[(b, a)] = d
        return dist

    def carregar_criterio_elevador(self) -> dict:
        """Carrega metadados de topologia de cada sala para o custo de inatividade.

        Le ``criterio_elevador_processed.csv`` e retorna um dicionario com as
        informacoes de pavimento, sala ancora (elevador) e distancia ao elevador
        para cada sala. Usado pela funcao objetivo para calcular o custo de
        deslocamento em periodos de inatividade docente.

        Returns
        -------
        dict[str, dict]
            ``{id_sala: {'pavimento': int, 'is_talim': bool,
                         'sala_ancora': str, 'dist_elev': int}}``
        """
        path = os.path.join(self.dir, 'criterio_elevador_processed.csv')
        df = pd.read_csv(path, sep=';', dtype={'id_sala': str})
        criterio = {}
        for _, row in df.iterrows():
            sid = str(row['id_sala']).strip()
            if not sid or sid == 'nan':
                continue
            try:
                pav = int(float(row['pavimento']))
            except (ValueError, TypeError):
                pav = -1
            try:
                dist_elev = int(float(row['dist_elev']))
            except (ValueError, TypeError):
                dist_elev = 0
            ancora_raw = str(row.get('sala_ancora', '')).strip()
            # Remove '.0' residual de float (ex: '210.0' → '210')
            if ancora_raw not in ('', 'nan') and ancora_raw.endswith('.0'):
                ancora_raw = ancora_raw[:-2]
            ancora = ancora_raw if ancora_raw not in ('', 'nan') else None
            criterio[sid] = {
                'pavimento': pav,
                'is_talim': bool(int(float(row.get('is_talim', 0)))),
                'sala_ancora': ancora,
                'dist_elev': dist_elev,
            }
        return criterio