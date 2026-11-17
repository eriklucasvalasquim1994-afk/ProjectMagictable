import csv
from datetime import datetime
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from partidas.models import Comandante, Deck, Game, Partida, Resultado

RESULTADOS = {
    "vitória": Resultado.VITORIA,
    "vitoria": Resultado.VITORIA,
    "derrota": Resultado.DERROTA,
    "empate": Resultado.EMPATE,
}


def _inteiro(valor):
    try:
        return int(str(valor).strip())
    except ValueError:
        return None


class Command(BaseCommand):
    help = "Importa para o banco as partidas salvas em CSV pelo ghyrson_tracker.py."

    def add_arguments(self, parser):
        parser.add_argument("arquivo", type=Path, help="Ex.: Partidas_amalia.csv")
        parser.add_argument("--usuario", required=True, help="Usuário dono das partidas")
        parser.add_argument(
            "--comandante",
            help="Seu comandante. Se omitido, usa o nome do arquivo (Partidas_<comandante>.csv).",
        )
        parser.add_argument(
            "--sem-scryfall", action="store_true", help="Não consulta a Scryfall para corrigir nomes."
        )

    def handle(self, *args, **opcoes):
        arquivo = opcoes["arquivo"]
        if not arquivo.exists():
            raise CommandError(f"Arquivo não encontrado: {arquivo}")

        try:
            dono = get_user_model().objects.get(username=opcoes["usuario"])
        except get_user_model().DoesNotExist:
            raise CommandError(
                f'O usuário "{opcoes["usuario"]}" não existe. Crie com: python manage.py createsuperuser'
            )

        consultar = not opcoes["sem_scryfall"]
        nome_comandante = opcoes["comandante"] or arquivo.stem.removeprefix("Partidas_")

        criadas = puladas = 0
        with transaction.atomic(), arquivo.open(encoding="utf-8-sig", newline="") as f:
            meu = Comandante.objects.obter_ou_criar(nome_comandante, consultar)
            deck = Deck.objects.filter(dono=dono, comandante=meu, parceiro=None).first()
            if deck is None:
                deck = Deck.objects.create(dono=dono, comandante=meu)

            for numero_linha, linha in enumerate(csv.DictReader(f), start=2):
                try:
                    data = timezone.make_aware(
                        datetime.strptime(linha["data"].strip(), "%d/%m/%Y %H:%M")
                    )
                except ValueError:
                    raise CommandError(f'Linha {numero_linha}: data inválida "{linha["data"]}"')

                resultado = RESULTADOS.get(linha["resultado"].strip().lower())
                if resultado is None:
                    raise CommandError(
                        f'Linha {numero_linha}: resultado desconhecido "{linha["resultado"]}"'
                    )

                adversario = Comandante.objects.obter_ou_criar(linha["adversario"], consultar)

                if Partida.objects.filter(
                    deck=deck, data=data, comandante_adversario=adversario
                ).exists():
                    puladas += 1
                    continue

                mulligans = _inteiro(linha["mulligan"])
                if mulligans is None:
                    self.stderr.write(
                        f'Linha {numero_linha}: mulligan "{linha["mulligan"]}" não é número, gravei 0.'
                    )
                    mulligans = 0

                # O script antigo chama a coluna de turno_<comandante>
                coluna_turno = next((c for c in linha if c.startswith("turno_")), None)

                partida = Partida.objects.create(
                    deck=deck,
                    data=data,
                    comandante_adversario=adversario,
                    resultado=resultado,
                    melhor_decisao=linha.get("melhor_decisao", "").strip(),
                    pior_decisao=linha.get("pior_decisao", "").strip(),
                    motivo_resultado=linha.get("motivo", "").strip(),
                )
                # O CSV guarda um game por linha
                Game.objects.create(
                    partida=partida,
                    numero=1,
                    mulligans=mulligans,
                    resultado=resultado,
                    turno_meu_comandante=_inteiro(linha[coluna_turno]) if coluna_turno else None,
                )
                criadas += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Deck: {deck}. {criadas} partida(s) importada(s), {puladas} já existia(m)."
            )
        )
        sem_scryfall = Comandante.objects.filter(scryfall_id__isnull=True)
        if sem_scryfall.exists():
            nomes = ", ".join(c.nome for c in sem_scryfall)
            self.stdout.write(
                f"Comandantes sem nome oficial (corrija no admin se quiser): {nomes}"
            )
