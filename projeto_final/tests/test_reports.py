import os
import tempfile
import shutil
import pytest
from types import SimpleNamespace
from utils.reports import gerar_linhas, salvar, relatorio_final

def make_evento(id_evento, sala=None, unidade=None, nivel_curso='grad', **kwargs):
    # Simula um evento e uma sala
    e = SimpleNamespace(
        id_evento=id_evento,
        id_agrupador=kwargs.get('id_agrupador', 1),
        disciplina=kwargs.get('disciplina', 'Disciplina'),
        professor=kwargs.get('professor', 'Prof'),
        turma=kwargs.get('turma', 'A'),
        vagas=kwargs.get('vagas', 10),
        dia=kwargs.get('dia', 'seg'),
        horario=kwargs.get('horario', '08:00'),
        periodo=kwargs.get('periodo', 'M'),
        nivel_curso=nivel_curso,
        recurso_exigido=kwargs.get('recurso_exigido', ''),
    )
    return e

def make_sala(id_sala, unidade='PQ', tipo='Sala', capacidade=20, andar=1):
    return SimpleNamespace(
        id_sala=id_sala,
        nome=f'Sala {id_sala}',
        tipo=tipo,
        capacidade=capacidade,
        andar=andar,
        unidade=unidade,
    )

def test_gerar_linhas_alocados_nao_alocados():
    # Evento 1 alocado, evento 2 não alocado
    eventos = [make_evento(1), make_evento(2)]
    salas = {10: make_sala(10)}
    class DummyDecoder:
        alocacao_atual = {1: (10, None)}
        nao_alocados_detalhes = [{'id_evento': 2, 'motivo': 'Sem sala'}]
    l_pq, l_talim, l_nao = gerar_linhas(DummyDecoder(), eventos, salas)
    assert len(l_pq) == 1
    assert l_pq[0]['id_evento'] == 1
    assert len(l_nao) == 1
    assert l_nao[0]['id_evento'] == 2
    assert l_nao[0]['motivo'] == 'Sem sala'

def test_gerar_linhas_talim_vs_parque():
    eventos = [make_evento(1), make_evento(2)]
    salas = {
        10: make_sala(10, unidade='TALIM'),
        20: make_sala(20, unidade='PQ'),
    }
    class DummyDecoder:
        alocacao_atual = {1: (10, None), 2: (20, None)}
        nao_alocados_detalhes = []
    l_pq, l_talim, l_nao = gerar_linhas(DummyDecoder(), eventos, salas)
    assert len(l_talim) == 1 and l_talim[0]['id_sala'] == 10
    assert len(l_pq) == 1 and l_pq[0]['id_sala'] == 20

def test_gerar_linhas_violacoes_folga():
    eventos = [make_evento(1, vagas=30, recurso_exigido='computadores')]
    salas = {10: make_sala(10, tipo='Laboratorio', capacidade=20)}
    class DummyDecoder:
        alocacao_atual = {1: (10, None)}
        nao_alocados_detalhes = []
    l_pq, l_talim, l_nao = gerar_linhas(DummyDecoder(), eventos, salas)
    linha = l_pq[0]
    assert linha['folga_cap'] == -10
    assert linha['violacao_hc3'] == 1
    assert linha['violacao_hc5'] == 1

def test_salvar_e_relatorio_final(tmp_path):
    eventos = [make_evento(1), make_evento(2, nivel_curso='pos')]
    salas = {10: make_sala(10, unidade='PQ'), 20: make_sala(20, unidade='TALIM')}
    class DummyDecoder:
        alocacao_atual = {1: (10, None), 2: (20, None)}
        nao_alocados_detalhes = []
    l_pq, l_talim, l_nao = gerar_linhas(DummyDecoder(), eventos, salas)
    csv_path = tmp_path / 'saida.csv'
    salvar(str(csv_path), l_pq + l_talim, list(l_pq[0].keys()))
    assert csv_path.exists()
    # Testa relatorio_final gera TXT
    relatorio_final(
        DummyDecoder(), 123, 1.23, eventos, salas,
        l_pq_opt=l_pq, l_talim_opt=l_talim, l_nao_opt=l_nao,
        temp_inicial=10, fitness_val=200, alpha=0.9, max_iter=10, temp_final=0.1, seed=42,
        BASE_DIR=str(tmp_path), OUT_DIR_OPT=str(tmp_path)
    )
    txt_path = tmp_path / 'relatorio_SA.txt'
    assert txt_path.exists()
    with open(txt_path) as f:
        content = f.read()
        assert 'Relatório de Execução' in content
        assert 'Custo (Fitness)' in content
        assert 'Graduação' in content
        assert 'Pós-graduação' in content

if __name__ == '__main__':
    pytest.main()
