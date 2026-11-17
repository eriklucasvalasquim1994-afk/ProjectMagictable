
import csv
from pathlib import Path
from datetime import datetime

comandante = input("Digite o seu comandante: ").strip()

ARQUIVO = Path(f"Partidas_{comandante}.csv")


def registrar_partidas():
    print("\n=== REGISTRAR PARTIDA ===")

    adversario = input("Qual comandante você estava enfrentando? ")

    print("\n1 - Vitória")
    print("2 - Derrota")

    while True:
        resultado = input("Resultado: ")

        if resultado == "1":
            resultado = "Vitória"
            break
        elif resultado == "2":
            resultado = "Derrota"
            break
        else:
            print("Escolha 1 ou 2.")

    mulligan = input("Quantos mulligans você fez? ")
    turno = input("Em qual turno seu comandante entrou? ")

    melhor = input("Qual foi sua melhor escolha? ")
    pior = input("Qual foi sua pior decisão? ")
    motivo = input("O que mais influenciou seu resultado? ")

    partida = {
        "data": datetime.now().strftime("%d/%m/%Y %H:%M"),
        "adversario": adversario,
        "resultado": resultado,
        "mulligan": mulligan,
        f"turno_{comandante}": turno,
        "melhor_decisao": melhor,
        "pior_decisao": pior,
        "motivo": motivo,
    }

    existe = ARQUIVO.exists()

    with open(ARQUIVO, "a", newline="", encoding="utf-8") as arquivo:
        campos = partida.keys()
        escritor = csv.DictWriter(arquivo, fieldnames=campos)

        if not existe:
            escritor.writeheader()

        escritor.writerow(partida)

    print("\nPartida registrada com sucesso!")


def mostrar_estatistica():
    print("\n=== ESTATÍSTICA ===")

    if not ARQUIVO.exists():
        print("Você ainda não registrou partidas.")
        return

    estatisticas = {}

    with open(ARQUIVO, "r", newline="", encoding="utf-8") as arquivo:
        leitor = csv.DictReader(arquivo)

        for partida in leitor:
            adversario = partida["adversario"]
            resultado = partida["resultado"]

            if adversario not in estatisticas:
                estatisticas[adversario] = {
                    "vitorias": 0,
                    "derrotas": 0
                }

            if resultado == "Vitória":
                estatisticas[adversario]["vitorias"] += 1
            else:
                estatisticas[adversario]["derrotas"] += 1

    if not estatisticas:
        print("Ainda não existem partidas registradas.")
        return

    total_vitorias = 0
    total_derrotas = 0

    for adversario, dados in estatisticas.items():
        vitorias = dados["vitorias"]
        derrotas = dados["derrotas"]
        total = vitorias + derrotas

        aproveitamento = (vitorias / total) * 100

        total_vitorias += vitorias
        total_derrotas += derrotas

        print(f"\nAdversário: {adversario}")
        print(f"Partidas: {total}")
        print(f"Vitórias: {vitorias}")
        print(f"Derrotas: {derrotas}")
        print(f"Aproveitamento: {aproveitamento:.1f}%")

    total = total_vitorias + total_derrotas

    if total > 0:
        aproveitamento_geral = (total_vitorias / total) * 100
        print(f"\nAproveitamento geral: {aproveitamento_geral:.1f}%")


def menu():
    while True:
        print("\n========================")
        print(f"{comandante} TRACKER")
        print("========================")
        print("1 - Registrar partida")
        print("2 - Ver estatísticas")
        print("3 - Sair")

        opcao = input("\nEscolha uma opção: ")

        if opcao == "1":
            registrar_partidas()
        elif opcao == "2":
            mostrar_estatistica()
        elif opcao == "3":
            print("Até a próxima partida, campeão!")
            break
        else:
            print("Opção inválida.")


menu()
