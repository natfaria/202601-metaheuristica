import csv
import os
from constraints import (
    validar_hc2, validar_hc3, validar_hc4, validar_hc5, validar_hc6
)

def gerar_linhas(decoder, evs, sls):
        l_pq, l_talim, l_nao = [], [], []
        mapa_nao = {item['id_evento']: item for item in getattr(decoder, 'nao_alocados_detalhes', [])}
        for e in evs:
            aloc = decoder.alocacao_atual.get(e.id_evento)
            if aloc is None:
                info = mapa_nao.get(e.id_evento, {})
                l_nao.append({
                    'id_evento': e.id_evento, 'id_agrupador': e.id_agrupador, 'disciplina': e.disciplina,
                    'professor': e.professor, 'turma': e.turma, 'vagas': e.vagas, 'dia': e.dia, 'horario': e.horario,
                    'codigo_hc': info.get('codigo_hc', '?'), 'motivo': info.get('motivo', 'desconhecido'),
                })
                continue
            id_sala, _ = aloc
            s = sls.get(id_sala)
            if s is None:
                # Sala não encontrada: registrar como não alocado/erro de integridade
                l_nao.append({
                    'id_evento': e.id_evento, 'id_agrupador': e.id_agrupador, 'disciplina': e.disciplina,
                    'professor': e.professor, 'turma': e.turma, 'vagas': e.vagas, 'dia': e.dia, 'horario': e.horario,
                    'codigo_hc': '?', 'motivo': f'ERRO: id_sala {id_sala} não encontrado em salas',
                })
                continue
            recurso = getattr(e, 'recurso_exigido', '')
            
            # Calcula violações usando as funções centralizadas de constraints
            # Mapeamento: HC2(sala_obrigatoria) HC3(tipo_sala) HC4(capacidade) HC5(recursos) HC6(TALIM)
            violacao_hc2 = validar_hc2(e, s)  # Sala obrigatória
            violacao_hc3 = validar_hc3(e, s)  # Tipo sala
            violacao_hc4 = validar_hc4(e, s)  # Capacidade
            violacao_hc5 = validar_hc5(e, s)  # Recursos
            violacao_hc6 = validar_hc6(e, s)  # TALIM pós

            # Determinar tipo de sala requisitado baseado no recurso exigido
            tipo_sala_req = 'Qualquer'
            if recurso == 'computadores':
                tipo_sala_req = 'Laboratório de Informática'
            elif recurso == 'bancada':
                tipo_sala_req = 'Laboratório'
            elif recurso == 'teorica':
                tipo_sala_req = 'Sala Teórica'
            
            linha = {
                'id_evento': e.id_evento, 'id_agrupador': e.id_agrupador, 'disciplina': e.disciplina,
                'professor': e.professor, 'turma': e.turma, 'vagas': e.vagas, 'dia': e.dia, 'horario': e.horario, 'periodo': e.periodo,
                'nivel_curso': getattr(e, 'nivel_curso', ''),
                'id_sala': id_sala, 'nome_sala': s.nome, 'tipo_sala': getattr(s, 'tipo', ''), 'tipo_sala_requisitado': tipo_sala_req, 'capacidade_sala': s.capacidade, 'andar': s.andar,
                'recurso_exigido': recurso, 'folga_cap': s.capacidade - e.vagas if s.capacidade > 0 else '',
                'violacao_hc2': violacao_hc2,
                'violacao_hc3': violacao_hc3,
                'violacao_hc4': violacao_hc4,
                'violacao_hc5': violacao_hc5,
                'violacao_hc6': violacao_hc6,
            }
            if getattr(s, 'unidade', '') == 'TALIM': l_talim.append(linha)
            else: l_pq.append(linha)
        
        ordem_dia = {'seg': 0, 'ter': 1, 'qua': 2, 'qui': 3, 'sex': 4, 'sab': 5}
        l_pq.sort(key=lambda l: (ordem_dia.get(l['dia'], 9), l['horario'], str(l['id_sala'])))
        l_talim.sort(key=lambda l: (ordem_dia.get(l['dia'], 9), l['horario'], str(l['id_sala'])))
        return l_pq, l_talim, l_nao

def salvar(path, linhas, cabecalho):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', newline='', encoding='utf-8-sig') as f:
            writer = csv.DictWriter(f, fieldnames=cabecalho, delimiter=';', lineterminator='\n')
            writer.writeheader()
            writer.writerows(linhas)



def relatorio_final(
    solucao, custo, tempo_total, eventos, salas,
    l_pq_init=None, l_talim_init=None, l_nao_init=None,
    l_pq_opt=None, l_talim_opt=None, l_nao_opt=None,
    conflitos_sala_obr=None,
    temp_inicial=None, fitness_val=None, alpha=None, max_iter=None, temp_final=None, seed=None,
    BASE_DIR=None, OUT_DIR_OPT=None
):
    print("\nRelatório Final:")
    print(f"Melhor solução encontrada: {solucao}")
    print(f"Custo da melhor solução: {custo}")
    print(f"Tempo total de execução: {tempo_total:.2f} segundos")
    
    # Geração do relatório TXT detalhado
    def _contar_alocacao_parque(linhas, nivel):
        return sum(
            1 for l in linhas
            if (
                'id_sala' in l and l['id_sala'] in salas and getattr(salas[l['id_sala']], 'unidade', '') != 'TALIM'
                and l.get('nivel_curso', '').lower() == nivel
            )
        )

    def _contar_alocacao_talim(linhas, nivel):
        # TALIM só deve ter pós-graduação, então se nivel == 'pos', conta
        # Se nivel == 'grad', sempre retorna 0 (não deve haver grad em TALIM)
        if nivel.lower() == 'grad':
            return 0
        return sum(
            1 for l in linhas
            if (
                'id_sala' in l and l['id_sala'] in salas and getattr(salas[l['id_sala']], 'unidade', '') == 'TALIM'
                and l.get('nivel_curso', '').lower() == 'pos'
            )
        )

    def _violacoes(linhas):
        violacoes = []
        for l in linhas:
            v = []
            sala_pinada = ''
            for e in eventos:
                if e.id_evento == l['id_evento'] and getattr(e, 'sala_pinada', None):
                    sala_pinada = str(e.sala_pinada)
                    break
            # Mapeamento: HC2(sala_obrigatoria) HC3(tipo_sala) HC4(capacidade) HC5(recursos) HC6(TALIM)
            if l.get('violacao_hc2'):
                v.append('HC2 (sala obrigatória)')
            if l.get('violacao_hc3'):
                v.append('HC3 (tipo de sala)')
            if l.get('violacao_hc4'):
                v.append(f"HC4 (capacidade) {l.get('vagas')}/{l.get('capacidade_sala')}")
            if l.get('violacao_hc5'):
                v.append(f"HC5 (recursos: exigido {l.get('recurso_exigido', 'nenhum')})")
            if l.get('violacao_hc6'):
                v.append('HC6 (TALIM pós)')
            if v:
                # MODIFICAÇÃO: Pegar o recurso exigido (se vazio, coloca 'nenhum')
                recurso = l.get('recurso_exigido')
                if not recurso or recurso in ('nan', '---'):
                    recurso = 'nenhum'
                    
                violacoes.append((l['id_evento'], l['disciplina'], v, l.get('id_sala'), l.get('nome_sala'), recurso))
        return violacoes
    
    
    # Contagem de alocação
    # Se não forem passadas as linhas iniciais, gera a partir da solução (backwards compatibility)
    if l_pq_init is None or l_talim_init is None or l_nao_init is None:
        l_pq_init, l_talim_init, l_nao_init = gerar_linhas(solucao, eventos, salas)
        print(f"[DEBUG relatorio_final] Regenerated l_pq_init from solucao: {len(l_pq_init)}")
    
    # Se não forem passadas as linhas otimizadas, usa as iniciais como padrão
    if l_pq_opt is None or l_talim_opt is None or l_nao_opt is None:
        l_pq_opt, l_talim_opt, l_nao_opt = l_pq_init, l_talim_init, l_nao_init
        print(f"[DEBUG relatorio_final] Using l_pq_init as l_pq_opt: {len(l_pq_opt)}")
    
    print(f"[DEBUG relatorio_final] l_pq_init: {len(l_pq_init)}, l_talim_init: {len(l_talim_init)}, l_nao_init: {len(l_nao_init)} (total: {len(l_pq_init)+len(l_talim_init)+len(l_nao_init)})")
    print(f"[DEBUG relatorio_final] l_pq_opt: {len(l_pq_opt)}, l_talim_opt: {len(l_talim_opt)}, l_nao_opt: {len(l_nao_opt)} (total: {len(l_pq_opt)+len(l_talim_opt)+len(l_nao_opt)})")
    
    # Debug: Print qual é o nivel_curso dos eventos em l_talim
    if l_talim_opt and len(l_talim_opt) > 0:
        print(f"[DEBUG relatorio_final] Eventos em l_talim_opt: {len(l_talim_opt)}")
        for i, linha in enumerate(l_talim_opt[:5]):  # Primeiras 5
            print(f"  [{i}] ev={linha['id_evento']} nivel={linha.get('nivel_curso', 'N/A')} disc={linha['disciplina'][:30]}")
    
    parque_grad_init = _contar_alocacao_parque(l_pq_init, 'grad')
    parque_pos_init = _contar_alocacao_parque(l_pq_init, 'pos')
    parque_grad_opt = _contar_alocacao_parque(l_pq_opt, 'grad')
    parque_pos_opt = _contar_alocacao_parque(l_pq_opt, 'pos')
    talim_grad_init = _contar_alocacao_talim(l_talim_init, 'grad')
    talim_pos_init = _contar_alocacao_talim(l_talim_init, 'pos')
    talim_grad_opt = _contar_alocacao_talim(l_talim_opt, 'grad')
    talim_pos_opt = _contar_alocacao_talim(l_talim_opt, 'pos')

    # Não alocados
    nao_alocados_init = len(l_nao_init)
    nao_alocados_opt = len(l_nao_opt)

    # Violacoes de restricao
    violacoes_opt = _violacoes(l_pq_opt + l_talim_opt)
    violacoes_txt = ''
    # Cabeçalho explicativo
    violacoes_header = (
        '\nViolacoes de restricao (solucao otimizada):\n'
        '  Ev <id> - <disciplina> | Sala <id_sala>| Viol.: <lista> | Recurso: <recurso> | Sala Obrigatória: <sala_obrigatoria>\n'
        '    HC2 (sala obrigatoria): Evento com sala_obrigatoria alocado em sala diferente.\n'
        '    HC3 (tipo de sala): Tipo de sala incompatível com o recurso exigido.\n'
        '    HC4 (capacidade): Capacidade da sala menor que o número de vagas.\n'
        '    HC5 (recursos): Sala não possui os recursos exigidos pelo evento.\n'
        '    HC6 (TALIM pos): Sala TALIM recebeu evento de graduação.\n'
        '    Recurso: Recurso/equipamento que a disciplina solicitava.\n'
        '    Sala Obrigatória: Sala obrigatória para este evento (se definida); caso contrário, será vazio.\n'
    )
    if violacoes_opt:
        linhas_texto = []
        for id_ev, disc, vs, id_sala, nome_sala, recurso in violacoes_opt:
            # Busca o evento uma única vez para pegar a turma e a sala obrigatória
            ev = next((e for e in eventos if e.id_evento == id_ev), None)
            turma = ev.turma if ev else 'N/A'
            
            sala_obr = getattr(ev, 'sala_obrigatoria', '') if ev else ''
            if sala_obr in ('nan', '---', None): 
                sala_obr = ''
            
            # 1. Monta a base da linha (que sempre aparece)
            linha = f"  Ev {id_ev} - {disc} | {turma} | Sala {id_sala} | Viol.: {', '.join(vs)}"
            
            # 2. Adiciona o Recurso APENAS se violou HC3 (Tipo) ou HC5 (Recursos)
            if any('HC3' in v or 'HC5' in v for v in vs):
                linha += f" | Pediu: {recurso}"
                
            # 3. Adiciona a Sala Obrigatória APENAS se violou HC2
            if any('HC2' in v for v in vs) and sala_obr:
                linha += f" | Sala Obrigatória: {sala_obr}"
                
            linhas_texto.append(linha)
            
        violacoes_txt = violacoes_header + '\n'.join(linhas_texto)
    else:
        violacoes_txt = '\nNenhuma violacao de restricao detectada na solucao otimizada.'

    # Conflitos de sala obrigatória (DEBUG)
    conflitos_txt = ''
    if conflitos_sala_obr and len(conflitos_sala_obr) > 0:
        conflitos_header = (
            '\nConflitos de Sala Obrigatória (DEBUG):\n'
            '  Eventos que precisaram desalocar outros para alocar na sala obrigatória:\n'
        )
        conflitos_linhas = []
        for i, conflito in enumerate(conflitos_sala_obr, 1):
            ev_novo = conflito['evento_novo']
            ev_desaloc = conflito['evento_desalocado']
            conflitos_linhas.append(
                f"  [{i}] ALOCADO: {ev_novo['disciplina']} ({ev_novo['turma']}) | Prof: {ev_novo['professor']} | Timeslot: {ev_novo['dia']} {ev_novo['horario']}\n"
                f"       DESALOCADO: {ev_desaloc['disciplina']} ({ev_desaloc['turma']}) | Prof: {ev_desaloc['professor']} | Sala obrigatória conflito: {ev_novo['sala_obr']}"
            )
        conflitos_txt = conflitos_header + '\n'.join(conflitos_linhas)
    else:
        conflitos_txt = '\nNenhum conflito de sala obrigatória detectado na construção inicial.'

    # Parâmetros do SA
    def _safe(val, fmt=None):
        if val is None:
            return '?'
        if fmt:
            try:
                return format(val, fmt)
            except Exception:
                return str(val)
        return str(val)

    # Tabela alinhada para facilitar leitura
    log_txt = (
        "Relatório de Execução - Simulated Annealing\n"
        "===========================================\n"
        f"T inicial:   {_safe(temp_inicial):>10}\n"
        f"T final:     {_safe(temp_final):>10}\n"
        f"alpha:       {_safe(alpha):>10}\n"
        f"max iter:    {_safe(max_iter):>10}\n"
        f"seed:        {_safe(seed):>10}\n"
        "\n"
        "Custo (Fitness)\n"
        "----------------\n"
        f"{'':<22} | {'Inicial':^12} | {'Otimizada':^12}\n"
        f"{'Custo':<22} | {str(_safe(fitness_val, ',.2f')):^12} | {str(_safe(custo, ',.2f')):^12}\n"
        "\n"
        "Alocação Parque Tecnológico\n"
        "--------------------------\n"
        f"{'':<22} | {'Inicial':^12} | {'Otimizada':^12}\n"
        f"Graduação{'':<13} | {str(_safe(parque_grad_init)):^12} | {str(_safe(parque_grad_opt)):^12}\n"
        f"Pós-graduação{'':<9} | {str(_safe(parque_pos_init)):^12} | {str(_safe(parque_pos_opt)):^12}\n"
        "\n"
        "Alocação TALIM\n"
        "--------------\n"
        f"{'':<22} | {'Inicial':^12} | {'Otimizada':^12}\n"
        f"Graduação{'':<13} | {str(_safe(talim_grad_init)):^12} | {str(_safe(talim_grad_opt)):^12}\n"
        f"Pós-graduação{'':<9} | {str(_safe(talim_pos_init)):^12} | {str(_safe(talim_pos_opt)):^12}\n"
        "\n"
        "Não alocados\n"
        "------------\n"
        f"{'':<22} | {'Inicial':^12} | {'Otimizada':^12}\n"
        f"Eventos não alocados | {str(_safe(nao_alocados_init)):^12} | {str(_safe(nao_alocados_opt)):^12}\n"
        f"{violacoes_txt}\n"
        f"{conflitos_txt}\n"
    )

    # Diagnóstico de eventos pinados (sala_pinada)
    eventos_pinados = [e for e in eventos if getattr(e, 'sala_pinada', None)]
    movidos = []
    for e in eventos_pinados:
        aloc = solucao.alocacao_atual.get(e.id_evento)
        if aloc is None:
            movidos.append((e.id_evento, e.disciplina, e.sala_pinada, None, 'NÃO ALOCADO'))
        else:
            id_sala, _ = aloc
            if str(id_sala) != str(e.sala_pinada):
                movidos.append((e.id_evento, e.disciplina, e.sala_pinada, id_sala, 'MOVIDO'))
    if eventos_pinados:
        pinning_txt = '\nEventos com sala_pinada (fixos):\n'
        for e in eventos_pinados:
            aloc = solucao.alocacao_atual.get(e.id_evento)
            id_sala = aloc[0] if aloc else None
            status = 'OK' if str(id_sala) == str(e.sala_pinada) else ('NÃO ALOCADO' if aloc is None else f'MOVIDO para {id_sala}')
            pinning_txt += f"  Evento {e.id_evento} - {e.disciplina} | Pinada: {e.sala_pinada} | Alocada: {id_sala} | Status: {status}\n"
    else:
        pinning_txt = '\nNenhum evento com sala_pinada detectado.'
    log_txt += pinning_txt

    # Imprime no terminal
    print(log_txt)
    # Garante que o diretório de saída existe antes de gravar o relatório
    os.makedirs(OUT_DIR_OPT or os.getcwd(), exist_ok=True)
    log_path = os.path.join(OUT_DIR_OPT, 'relatorio_SA.txt')
    try:
        with open(log_path, 'w', encoding='utf-8') as f:
            f.write(log_txt)
        print(f"\nRelatório detalhado salvo em: {os.path.relpath(log_path, BASE_DIR)}\n")
    except Exception as e:
        print(f"[ERRO] Falha ao salvar relatório em {log_path}: {e}")
        return