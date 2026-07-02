"""Carregamento fiel da solução manual da secretaria como TimetableDecoder.

Este módulo converte o campo ``alocacao_historica`` de cada Evento já
processado (derivado da coluna "RESERVADO SECRETARIA" do agendamento bruto)
num ``TimetableDecoder`` populado **sem nenhuma resolução de conflito**.

A filosofia é diferente da heurística construtiva: aqui não tentamos corrigir
nada — se a secretaria colocou dois eventos na mesma sala no mesmo slot, ambos
são registrados e o HC1 será contabilizado normalmente pela função objetivo.
Se um evento não tinha sala atribuída (texto vazio, '---'), ele fica ``None``
em ``alocacao_atual`` e o HC0 será contabilizado.

Isso permite usar ``calcular_custo()`` diretamente sobre esta solução e
comparar os números com as soluções geradas pelo SA.

Funções públicas
----------------
carregar_solucao_secretaria
    Ponto de entrada principal. Retorna um TimetableDecoder populado
    fielmente com a alocação manual.
resolver_sala_historica
    Extrai o ``id_sala`` (string numérica) do texto livre de
    ``alocacao_historica`` levando em conta o ``dia`` do evento.
"""

import re
import sys
import os

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from decoder import TimetableDecoder

# ---------------------------------------------------------------------------
# Mapa canônico de abreviações de dia → sufixo que aparece nos textos
# ---------------------------------------------------------------------------
# A secretaria usa abreviações em maiúsculo dentro de parênteses, ex: (TER), (SEG)
_DIA_ABREV = {
    'seg': 'SEG',
    'ter': 'TER',
    'qua': 'QUA',
    'qui': 'QUI',
    'sex': 'SEX',
    'sab': 'SAB',
    'sáb': 'SAB',
}


# ---------------------------------------------------------------------------
# Parsing de alocacao_historica → id_sala
# ---------------------------------------------------------------------------

def _extrair_numero_sala(texto: str) -> str | None:
    """Extrai o código numérico de 3 dígitos de um fragmento de texto de sala.

    Segue a convenção institucional: salas e labs têm identificadores de 3
    algarismos no formato NXX (ex: 201, 404, 314).

    Parameters
    ----------
    texto : str
        Fragmento de texto como "SL 210", "LAB 405", "SL304", "LAB407".

    Returns
    -------
    str or None
        Código numérico ("210", "405", …) ou None se não encontrar.
    """
    # Usa lookahead/lookbehind de dígito em vez de \b, porque formatos como
    # 'SL304' não têm separador entre as letras e o número (L e 3 são ambos \w,
    # então \b não encontra boundary ali).
    m = re.search(r'(?<!\d)([1-4]\d{2})(?!\d)', str(texto))
    return m.group(1) if m else None


def resolver_sala_historica(alocacao_historica: str, dia: str) -> str | None:
    """Resolve o id_sala a partir do campo ``alocacao_historica`` para um dado dia.

    O campo pode conter vários formatos produzidos pela secretaria:

    Formato                                 | Exemplo
    ----------------------------------------|-----------------------------------
    Sala simples sem qualificador           | ``"SL 210"``
    Lab simples sem qualificador            | ``"LAB 404"``
    Com qualificador de dia entre parênteses | ``"LAB 405 (TER)"``
    Multi-segmento separado por ``/``       | ``"LAB 405 (TER) / LAB 405 (QUI)"``
    Multi-sala com ``e ``                   | ``"SL 304 e LAB407 (SEG)"``
    Combinação complexa                     | ``"SL304 e LAB407 (SEG) / SL301(QUI)"``

    Prioridade de resolução para o ``dia`` fornecido:
    1. Se existir segmento com qualificador ``(DIA)`` compatível → usa esse segmento.
    2. Se nenhum qualificador de dia foi encontrado no texto inteiro → usa o
       primeiro número de 3 dígitos encontrado (sala única sem qualificador).
    3. Se texto vazio / inválido → retorna ``None``.

    Para o caso ``"SL 304 e LAB407 (SEG)"`` (sala teórica + lab no mesmo slot),
    retorna a **primeira** sala mencionada antes de ``" e "`` — que é a sala
    teórica. O evento de laboratório do mesmo agrupador terá seu próprio
    ``alocacao_historica`` apontando para o lab, pois o pipeline já separa os
    eventos por sala.

    Parameters
    ----------
    alocacao_historica : str
        Texto livre do campo de alocação histórica.
    dia : str
        Dia do evento no formato canônico minúsculo (``'seg'``, ``'ter'``, …).

    Returns
    -------
    str or None
        Código numérico da sala (``"210"``, ``"405"``, …) ou ``None``.
    """
    texto = str(alocacao_historica).strip()
    if not texto or texto.lower() in ('nan', '---', 'none', ''):
        return None

    abrev = _DIA_ABREV.get(dia.lower(), dia.upper())

    # ------------------------------------------------------------------ #
    # Passo 1: Divide em segmentos por " / " (multi-slot ou multi-sala)   #
    # ------------------------------------------------------------------ #
    segmentos = [s.strip() for s in texto.split('/')]

    # ------------------------------------------------------------------ #
    # Passo 2: Para cada segmento, verifica se tem qualificador de dia    #
    # ------------------------------------------------------------------ #
    # Um qualificador é algo entre parênteses contendo o código do dia,
    # possivelmente combinado: "(TER-QUI)", "(SEG-QUA)", "(TER)", etc.
    for seg in segmentos:
        # Extrair todos os blocos entre parênteses
        qualificadores = re.findall(r'\(([^)]+)\)', seg)
        for qual in qualificadores:
            if abrev in qual.upper():
                # Este segmento é o correto para este dia
                # Se o segmento tem " e " (sala + lab), pega o primeiro token
                parte = seg.split(' e ')[0].split(' E ')[0]
                id_sala = _extrair_numero_sala(parte)
                if id_sala:
                    return id_sala

    # ------------------------------------------------------------------ #
    # Passo 3: Nenhum qualificador de dia encontrado → texto sem dia      #
    # Usa o primeiro número de 3 dígitos do texto completo                #
    # ------------------------------------------------------------------ #
    # Remove qualificadores (tudo entre parênteses) e pega primeiro número
    texto_sem_qual = re.sub(r'\([^)]*\)', '', texto)
    # Pega o primeiro segmento se houver " / "
    primeiro_seg = texto_sem_qual.split('/')[0]
    # Se houver " e " pega a primeira parte
    primeiro_seg = primeiro_seg.split(' e ')[0].split(' E ')[0]
    id_sala = _extrair_numero_sala(primeiro_seg)
    return id_sala


# ---------------------------------------------------------------------------
# Alocação permissiva — NÃO resolve conflitos, NÃO desaloca ocupante anterior
# ---------------------------------------------------------------------------

def _alocar_permissivo(decoder: TimetableDecoder,
                       id_evento: int,
                       id_sala: str,
                       id_temporal: str,
                       professor: str,
                       id_agrupador: str) -> None:
    """Registra a alocação da secretaria nas matrizes sem nenhuma resolução.

    Diferença em relação a ``TimetableDecoder.alocar_evento()``:
    - Se a sala/slot já estiver ocupado por outro evento, **não desaloca o
      ocupante**. Ambos os eventos apontarão para ``alocacao_atual[ev] = (sala, slot)``
      mas a ``matriz_alocacao[sala][slot]`` registrará apenas o **último** evento
      inserido (limitação da estrutura de dados). A violação de HC1 será
      detectada pela função objetivo via ``validar_hc1()``, que verifica ocupação
      dupla de forma independente.

    Para representar fielmente a violação de HC1 na função objetivo, o decoder
    mantém um registro auxiliar ``conflitos_secretaria``: lista de tuplas
    ``(id_evento_1, id_evento_2, id_sala, id_temporal)`` onde dois eventos foram
    atribuídos ao mesmo slot pela secretaria.

    Parameters
    ----------
    decoder : TimetableDecoder
    id_evento : int
    id_sala : str
    id_temporal : str
    professor : str
    id_agrupador : str
    """
    # Inicializa estrutura auxiliar de conflitos se ainda não existir
    if not hasattr(decoder, 'conflitos_secretaria'):
        decoder.conflitos_secretaria = []

    ocupante = decoder.matriz_alocacao.get(id_sala, {}).get(id_temporal)
    if ocupante is not None and ocupante != id_evento:
        decoder.conflitos_secretaria.append((ocupante, id_evento, id_sala, id_temporal))
        # Registra o novo evento em alocacao_atual mas NÃO sobrescreve a matrix
        # principal → o ocupante original permanece em matriz_alocacao,
        # o novo evento fica em alocacao_atual mas sem posição na matriz_alocacao.
        # Para que calcular_custo() consiga contar ambos como alocados e
        # validar_hc1() conte a dupla ocupação, registramos o conflito de forma
        # que a função objetivo acione os pesos corretos.
        # Estratégia: marca na alocacao_atual como alocado (para HC0 não disparar),
        # mas mantém o ocupante original na matriz_alocacao (HC1 será contado
        # pelo loop de colisão abaixo).
        decoder.alocacao_atual[id_evento] = (id_sala, id_temporal)
    else:
        # Slot livre: alocação normal
        if id_sala in decoder.matriz_alocacao and id_temporal in decoder.matriz_alocacao[id_sala]:
            decoder.matriz_alocacao[id_sala][id_temporal] = id_evento
        decoder.alocacao_atual[id_evento] = (id_sala, id_temporal)

    # Atualiza matrizes de professor (sem verificação de conflito)
    if professor in decoder.matriz_professores:
        decoder.matriz_professores[professor][id_temporal] = str(id_agrupador)
        decoder.matriz_prof_sala[professor][id_temporal] = id_sala


# ---------------------------------------------------------------------------
# Ponto de entrada público
# ---------------------------------------------------------------------------

def carregar_solucao_secretaria(eventos: list,
                                 salas: dict,
                                 horarios: list,
                                 verbose: bool = True) -> TimetableDecoder:
    """Constrói um TimetableDecoder fiel à alocação manual da secretaria.

    Para cada Evento com ``alocacao_historica`` preenchido, tenta resolver a
    sala via ``resolver_sala_historica()`` e aloca no decoder sem nenhuma
    resolução de conflitos.

    Parameters
    ----------
    eventos : list of Evento
        Eventos já processados (carregados por ``DataLoader.carregar_eventos()``).
    salas : dict[str, Sala]
        Inventário de salas (carregado por ``DataLoader.carregar_salas()``).
    horarios : list of Horario
        Timeslots disponíveis (carregado por ``DataLoader.carregar_horarios()``).
    verbose : bool, optional
        Se ``True``, imprime um resumo de alocações bem-sucedidas, salas não
        reconhecidas e conflitos detectados. Default: ``True``.

    Returns
    -------
    TimetableDecoder
        Decoder populado com a solução da secretaria, pronto para ser passado
        a ``calcular_custo()``.
    """
    decoder = TimetableDecoder(salas, horarios, eventos)
    decoder.conflitos_secretaria = []

    alocados = 0
    sem_sala_no_historico = []
    sala_nao_reconhecida = []

    for ev in eventos:
        id_temporal = f"{ev.dia}_{ev.horario}"

        # Ignora eventos sem timeslot definido (sábado, TCC, etc.)
        if not ev.dia or not ev.horario or ev.dia.lower() in ('', 'nan', '---'):
            sem_sala_no_historico.append((ev.id_evento, ev.disciplina, 'sem_dia'))
            continue

        id_sala = resolver_sala_historica(ev.alocacao_historica, ev.dia)

        if id_sala is None:
            sem_sala_no_historico.append((ev.id_evento, ev.disciplina, 'historico_vazio'))
            continue

        if id_sala not in salas:
            sala_nao_reconhecida.append((ev.id_evento, ev.disciplina, id_sala))
            continue

        _alocar_permissivo(
            decoder, ev.id_evento, id_sala, id_temporal,
            ev.professor, str(ev.id_agrupador)
        )
        alocados += 1

    if verbose:
        total = len(eventos)
        nao_alocados = total - alocados
        print(f"\n{'='*60}")
        print(f"[SECRETARIA] Carregamento da solução manual")
        print(f"{'='*60}")
        print(f"  Total de eventos      : {total}")
        print(f"  Alocados com sucesso  : {alocados}")
        print(f"  Sem sala no histórico : {len(sem_sala_no_historico)}")
        print(f"  Sala não reconhecida  : {len(sala_nao_reconhecida)}")
        print(f"  Conflitos de slot HC1 : {len(decoder.conflitos_secretaria)}")

        if sala_nao_reconhecida:
            print(f"\n  Salas não reconhecidas (id não está no inventário):")
            for ev_id, disc, sid in sala_nao_reconhecida[:10]:
                print(f"    ev={ev_id:>4}  sala='{sid}'  [{disc}]")
            if len(sala_nao_reconhecida) > 10:
                print(f"    ... e mais {len(sala_nao_reconhecida) - 10}")

        if decoder.conflitos_secretaria:
            print(f"\n  Conflitos de sala/slot (HC1):")
            for ev1, ev2, sid, slot in decoder.conflitos_secretaria[:10]:
                print(f"    sala={sid}  slot={slot}  ev{ev1} x ev{ev2}")
            if len(decoder.conflitos_secretaria) > 10:
                print(f"    ... e mais {len(decoder.conflitos_secretaria) - 10}")

        print(f"{'='*60}\n")

    return decoder
