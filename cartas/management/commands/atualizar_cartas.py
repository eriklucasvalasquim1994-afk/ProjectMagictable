import os
import time
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from cartas import importacao
from cartas.models import Carta


class Command(BaseCommand):
    help = "Baixa da Scryfall a base de cartas (uma entrada por carta) e grava no banco."

    def add_arguments(self, parser):
        parser.add_argument(
            "--arquivo",
            type=Path,
            help="Usa um arquivo .jsonl.gz já baixado em vez de baixar de novo.",
        )

    def handle(self, *args, **opcoes):
        inicio = time.monotonic()
        caminho = opcoes["arquivo"]
        baixado = False
        if caminho is None:
            self.stdout.write("Baixando a base de cartas da Scryfall...")
            try:
                caminho = Path(importacao.baixar_oracle_cards())
            except OSError as erro:
                raise CommandError(f"Não consegui baixar da Scryfall: {erro}")
            baixado = True
        elif not caminho.exists():
            raise CommandError(f"Arquivo não encontrado: {caminho}")

        try:
            antes = Carta.objects.count()
            gravadas = importacao.gravar(importacao.ler_arquivo(caminho))
        finally:
            if baixado:
                os.remove(caminho)

        novas = Carta.objects.count() - antes
        self.stdout.write(
            self.style.SUCCESS(
                f"{gravadas} cartas gravadas ({novas} novas) em {time.monotonic() - inicio:.0f}s."
            )
        )
