import os
from parser import processar_salas, processar_demandas

def main():
    dir_atual = os.path.dirname(os.path.abspath(__file__))
    caminho_salas = os.path.join(dir_atual, '../data/raw/salas_e_laboratorios.csv')
    caminho_agendamento = os.path.join(dir_atual, '../data/raw/agendamento_1_2026.csv')

    try:
        # --- CARGA DOS DADOS ---
        salas_dict = processar_salas(caminho_salas)
        instancia, profs, disc, transicoes = processar_demandas(caminho_agendamento)

        print("\n" + "="*90)
        print("EXEMPLOS DE SALAS E LABORATÓRIOS")
        print("="*90)
        
        # Filtrando para mostrar exatamente 3 de cada
        apenas_salas = [s for s in salas_dict.values() if s.tipo == 'Teórica'][:3]
        apenas_labs = [s for s in salas_dict.values() if s.tipo == 'Laboratório'][:3]

        print("--- 3 EXEMPLOS DE SALAS TEÓRICAS ---")
        for s in apenas_salas: print(s)
        
        print("\n--- 3 EXEMPLOS DE LABORATÓRIOS ---")
        for l in apenas_labs: print(l)

        print("\n" + "="*90)
        print("ENTENDENDO OS AGENDAMENTOS (EVENTOS)")
        print("="*90)
        print(f"Total de eventos criados: {len(instancia)}")
        print("Cada linha do CSV que tinha 'Dia 1' e 'Dia 2' virou dois eventos distintos:")
        
        # Vamos pegar um exemplo de uma UC que costuma ter dois dias (ex: Cálculo ou CTS)
        exemplos_evento = list(instancia.values())[:6]
        for ev in exemplos_evento:
            print(f"ID: {ev.id_evento:<25} | UC: {ev.disciplina[:20]:<20} | Horário: {ev.dia} {ev.horario}")

        print("\n" + "="*90)
        print("EXEMPLO DE TRANSIÇÃO (O QUE O PROFESSOR VAI FAZER)")
        print("="*90)
        if transicoes:
            # Pegamos a primeira transição encontrada
            t = transicoes[0]
            ev_origem = instancia[t['de_evento']]
            ev_destino = instancia[t['para_evento']]
            
            print(f"Professor(a): {t['professor']}")
            print(f"1ª Aula: {ev_origem.disciplina} às {ev_origem.horario} (ID: {ev_origem.id_evento})")
            print(f"2ª Aula: {ev_destino.disciplina} às {ev_destino.horario} (ID: {ev_destino.id_evento})")
            print(f"\nO ALGORITMO VAI CALCULAR: Distância( Sala_Alocada_na_Aula1 , Sala_Alocada_na_Aula2 )")
        else:
            print("Nenhuma transição de professor encontrada. Verifique se os nomes dos docentes estão consistentes.")

    except Exception as e:
        print(f"Erro ao processar: {e}")

if __name__ == "__main__":
    main()