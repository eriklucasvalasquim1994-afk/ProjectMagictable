import io
import json
import tempfile
import urllib.error
from datetime import date
from pathlib import Path
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import CommandError, call_command
from django.db import IntegrityError, transaction
from django.test import TestCase

from . import scryfall
from .models import Comandante, Deck, Game, Partida, Resultado, Torneio

KRENKO_SCRYFALL = {
    "nome": "Krenko, Mob Boss",
    "scryfall_id": "a0b2c3d4-0000-0000-0000-000000000001",
    "cores": "R",
}


class ComandanteTests(TestCase):
    def test_nome_unico_sem_diferenciar_maiusculas(self):
        Comandante.objects.create(nome="Krenko")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Comandante.objects.create(nome="krenko")

    @mock.patch("partidas.scryfall.buscar_comandante")
    def test_obter_ou_criar_reaproveita_existente(self, buscar):
        krenko = Comandante.objects.create(nome="Krenko, Mob Boss")
        self.assertEqual(Comandante.objects.obter_ou_criar(" krenko, mob boss "), krenko)
        buscar.assert_not_called()

    @mock.patch("partidas.scryfall.buscar_comandante", return_value=KRENKO_SCRYFALL)
    def test_obter_ou_criar_usa_nome_oficial(self, buscar):
        krenko = Comandante.objects.obter_ou_criar("krenko mob")
        self.assertEqual(krenko.nome, "Krenko, Mob Boss")
        self.assertEqual(krenko.cores, "R")
        # Um segundo apelido para a mesma carta não cria outro comandante
        self.assertEqual(Comandante.objects.obter_ou_criar("krenko boss"), krenko)
        self.assertEqual(Comandante.objects.count(), 1)

    @mock.patch("partidas.scryfall.buscar_comandante", return_value=None)
    def test_obter_ou_criar_sem_resposta_usa_nome_digitado(self, buscar):
        self.assertEqual(Comandante.objects.obter_ou_criar("krenko").nome, "krenko")


class PartidaTests(TestCase):
    def setUp(self):
        self.usuario = get_user_model().objects.create_user("tester")
        self.amalia = Comandante.objects.create(nome="Amalia Benavides Aguirre")
        self.krenko = Comandante.objects.create(nome="Krenko, Mob Boss")
        self.deck = Deck.objects.create(dono=self.usuario, comandante=self.amalia)
        self.outro_deck = Deck.objects.create(dono=self.usuario, comandante=self.krenko)
        self.torneio = Torneio.objects.create(deck=self.deck, nome="Liga", data=date(2026, 11, 15))

    def _partida(self, **campos):
        dados = {"comandante_adversario": self.krenko, "resultado": Resultado.VITORIA}
        dados.update(campos)
        return Partida(**dados)

    def test_partida_de_torneio_usa_o_deck_do_torneio(self):
        partida = self._partida(torneio=self.torneio)
        partida.full_clean()
        self.assertEqual(partida.deck, self.deck)

    def test_deck_diferente_do_torneio_e_recusado(self):
        partida = self._partida(torneio=self.torneio, deck=self.outro_deck)
        with self.assertRaises(ValidationError):
            partida.full_clean()

    def test_partida_sem_torneio_exige_deck(self):
        with self.assertRaises(ValidationError):
            self._partida().full_clean()

    def test_placar_e_campanha(self):
        p1 = self._partida(deck=self.deck, torneio=self.torneio)
        p1.save()
        for numero, resultado in enumerate("VDV", start=1):
            Game.objects.create(partida=p1, numero=numero, resultado=resultado)
        self._partida(deck=self.deck, torneio=self.torneio, resultado=Resultado.DERROTA).save()

        self.assertEqual(p1.placar, "2-1")
        self.assertEqual(self.torneio.campanha, "1-1")

    def test_placar_com_empate(self):
        partida = self._partida(deck=self.deck)
        partida.save()
        for numero, resultado in enumerate("VDE", start=1):
            Game.objects.create(partida=partida, numero=numero, resultado=resultado)
        self.assertEqual(partida.placar, "1-1-1")

    def test_game_so_vai_de_1_a_3(self):
        partida = self._partida(deck=self.deck)
        partida.save()
        with self.assertRaises(IntegrityError), transaction.atomic():
            Game.objects.create(partida=partida, numero=4, resultado=Resultado.VITORIA)


@mock.patch("partidas.scryfall.time.sleep")
class ScryfallTests(TestCase):
    def _resposta(self, carta):
        return io.BytesIO(json.dumps(carta).encode())

    def test_carta_lendaria(self, _sleep):
        carta = {
            "name": "Amalia Benavides Aguirre",
            "id": "a0b2c3d4-0000-0000-0000-000000000002",
            "type_line": "Legendary Creature — Vampire Scout",
            "color_identity": ["B", "W"],
        }
        with mock.patch("urllib.request.urlopen", return_value=self._resposta(carta)):
            resultado = scryfall.buscar_comandante("amalia")
        self.assertEqual(resultado["nome"], "Amalia Benavides Aguirre")
        self.assertEqual(resultado["cores"], "WB")

    def test_carta_que_nao_e_lendaria(self, _sleep):
        carta = {"name": "Lightning Bolt", "id": "x", "type_line": "Instant", "color_identity": ["R"]}
        with mock.patch("urllib.request.urlopen", return_value=self._resposta(carta)):
            self.assertIsNone(scryfall.buscar_comandante("bolt"))

    def test_api_fora_do_ar(self, _sleep):
        with mock.patch("urllib.request.urlopen", side_effect=urllib.error.URLError("sem rede")):
            self.assertIsNone(scryfall.buscar_comandante("krenko"))


class AdminTests(TestCase):
    def setUp(self):
        self.usuario = get_user_model().objects.create_superuser("tester", password=None)
        self.client.force_login(self.usuario)
        self.krenko = Comandante.objects.create(nome="Krenko, Mob Boss")
        self.deck = Deck.objects.create(
            dono=self.usuario, comandante=Comandante.objects.create(nome="Amalia")
        )
        self.torneio = Torneio.objects.create(deck=self.deck, nome="Liga")

    def test_paginas_abrem(self):
        for url in [
            "/admin/partidas/partida/",
            "/admin/partidas/partida/add/",
            "/admin/partidas/torneio/",
            f"/admin/partidas/torneio/{self.torneio.pk}/change/",
            "/admin/partidas/deck/add/",
            "/admin/partidas/comandante/",
        ]:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_cadastrar_partida_de_torneio_com_games(self):
        resposta = self.client.post(
            "/admin/partidas/partida/add/",
            {
                "torneio": self.torneio.pk,
                "rodada": 1,
                "deck": "",
                "data_0": "15/11/2026",
                "data_1": "20:00:00",
                "comandante_adversario": self.krenko.pk,
                "resultado": "V",
                "games-TOTAL_FORMS": 3,
                "games-INITIAL_FORMS": 0,
                "games-MIN_NUM_FORMS": 0,
                "games-MAX_NUM_FORMS": 3,
                "games-0-numero": 1,
                "games-0-comecei_jogando": "true",
                "games-0-mulligans": 0,
                "games-0-resultado": "V",
                "games-1-numero": 2,
                "games-1-comecei_jogando": "false",
                "games-1-mulligans": 1,
                "games-1-resultado": "V",
                "games-2-mulligans": 0,
            },
        )
        self.assertEqual(resposta.status_code, 302, resposta.content.decode()[:2000])
        partida = Partida.objects.get()
        self.assertEqual(partida.deck, self.deck)
        self.assertEqual(partida.placar, "2-0")
        self.assertEqual(self.torneio.campanha, "1-0")


class ImportarCsvTests(TestCase):
    CSV = (
        "data,adversario,resultado,mulligan,turno_amalia,melhor_decisao,pior_decisao,motivo\n"
        "15/11/2026 22:00,krenko,Vitória,1,4,Fechei rápido,Podia ter ganho antes,vantagem\n"
        "15/11/2026 23:10,Krenko,Derrota,x,,,,\n"
    )

    def setUp(self):
        self.usuario = get_user_model().objects.create_user("tester")
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.arquivo = Path(pasta.name) / "Partidas_amalia.csv"
        self.arquivo.write_text(self.CSV, encoding="utf-8")

    def _importar(self, **opcoes):
        call_command(
            "importar_csv",
            str(self.arquivo),
            sem_scryfall=True,
            stdout=io.StringIO(),
            stderr=io.StringIO(),
            **opcoes,
        )

    def test_importa_partidas_e_games(self):
        self._importar(usuario="tester")

        deck = Deck.objects.get()
        self.assertEqual(deck.dono, self.usuario)
        self.assertEqual(deck.comandante.nome, "amalia")
        # "krenko" e "Krenko" viram o mesmo comandante
        self.assertEqual(Comandante.objects.filter(nome__iexact="krenko").count(), 1)

        vitoria, derrota = Partida.objects.order_by("data")
        self.assertEqual(vitoria.resultado, Resultado.VITORIA)
        self.assertEqual(vitoria.melhor_decisao, "Fechei rápido")
        game = vitoria.games.get()
        self.assertEqual((game.numero, game.mulligans, game.turno_meu_comandante), (1, 1, 4))

        self.assertEqual(derrota.resultado, Resultado.DERROTA)
        game = derrota.games.get()
        self.assertEqual((game.mulligans, game.turno_meu_comandante), (0, None))

    def test_importar_duas_vezes_nao_duplica(self):
        self._importar(usuario="tester")
        self._importar(usuario="tester")
        self.assertEqual(Partida.objects.count(), 2)

    def test_usuario_inexistente(self):
        with self.assertRaises(CommandError):
            self._importar(usuario="ninguem")


class TelasTests(TestCase):
    def setUp(self):
        sem_scryfall = mock.patch("partidas.scryfall.buscar_comandante", return_value=None)
        sem_scryfall.start()
        self.addCleanup(sem_scryfall.stop)
        self.usuario = get_user_model().objects.create_user("jogador")
        self.client.force_login(self.usuario)

    def _deck(self, dono=None):
        comandante = Comandante.objects.obter_ou_criar("Amalia")
        return Deck.objects.create(dono=dono or self.usuario, comandante=comandante)

    def _partida(self, deck, resultado="V"):
        return Partida.objects.create(
            deck=deck, comandante_adversario=Comandante.objects.obter_ou_criar("krenko"), resultado=resultado
        )

    def _dados(self, meu_deck, games=(), **campos):
        """Monta o POST do formulário de partida como o navegador enviaria."""
        dados = {
            "torneio": "",
            "rodada": "",
            "deck": meu_deck.pk,
            "data": "2026-11-15T20:00",
            "adversario": "",
            "comandante_adversario": "krenko",
            "parceiro_adversario": "",
            "resultado": "",
            "melhor_decisao": "",
            "pior_decisao": "",
            "motivo_resultado": "",
            "games-TOTAL_FORMS": 3,
            "games-INITIAL_FORMS": 0,
            "games-MIN_NUM_FORMS": 0,
            "games-MAX_NUM_FORMS": 3,
        }
        for i in range(3):
            dados[f"games-{i}-mulligans"] = 0
        for i, game in enumerate(games):
            for campo, valor in game.items():
                dados[f"games-{i}-{campo}"] = valor
        dados.update(campos)
        return dados

    def test_precisa_estar_logado(self):
        self.client.logout()
        self.assertRedirects(self.client.get("/"), "/login/?next=/")
        self.assertEqual(self.client.get("/login/").status_code, 200)

    def test_sem_deck_pede_para_cadastrar(self):
        self.assertContains(self.client.get("/"), "Cadastrar meu deck")
        self.assertRedirects(
            self.client.get("/partidas/nova/"), "/decks/novo/?proximo=%2Fpartidas%2Fnova%2F"
        )

    def test_cadastrar_deck_volta_para_onde_estava(self):
        resposta = self.client.post("/decks/novo/?proximo=/partidas/nova/", {"comandante": "amalia"})
        self.assertRedirects(resposta, "/partidas/nova/")
        self.assertEqual(Deck.objects.get().dono, self.usuario)

    def test_cadastrar_deck_ignora_endereco_externo(self):
        resposta = self.client.post(
            "/decks/novo/?proximo=https://exemplo.com/", {"comandante": "amalia"}
        )
        self.assertRedirects(resposta, f"/decks/{Deck.objects.get().pk}/")

    def test_resultado_calculado_pelos_games(self):
        deck = self._deck()
        resposta = self.client.post(
            "/partidas/nova/",
            self._dados(
                deck,
                games=[
                    {"resultado": "V", "comecei_jogando": "True"},
                    {"resultado": "D", "comecei_jogando": "False", "mulligans": 1},
                    {"resultado": "V", "comecei_jogando": "True", "turno_final": 7},
                ],
            ),
        )
        self.assertRedirects(resposta, "/")
        partida = Partida.objects.get()
        self.assertEqual(partida.resultado, Resultado.VITORIA)
        self.assertEqual(partida.placar, "2-1")
        self.assertEqual([g.numero for g in partida.games.all()], [1, 2, 3])
        self.assertEqual(partida.comandante_adversario.nome, "krenko")

    def test_game_so_com_play_draw_sugerido_e_ignorado(self):
        deck = self._deck()
        self.client.post(
            "/partidas/nova/",
            self._dados(deck, games=[{"resultado": "V"}, {"resultado": "V"}, {"comecei_jogando": "True"}]),
        )
        self.assertEqual(Partida.objects.get().games.count(), 2)

    def test_sem_games_e_sem_resultado_mostra_erro(self):
        deck = self._deck()
        resposta = self.client.post("/partidas/nova/", self._dados(deck))
        self.assertContains(resposta, "Escolha o resultado ou preencha pelo menos um game.")
        self.assertFalse(Partida.objects.exists())

    def test_empate_combinado_sem_games(self):
        deck = self._deck()
        self.client.post("/partidas/nova/", self._dados(deck, resultado="E"))
        self.assertEqual(Partida.objects.get().resultado, Resultado.EMPATE)

    def test_partida_de_torneio(self):
        deck = self._deck()
        torneio = Torneio.objects.create(deck=deck, nome="Liga")
        resposta = self.client.get(f"/partidas/nova/?torneio={torneio.pk}")
        self.assertEqual(resposta.context["form"].initial["rodada"], 1)

        resposta = self.client.post(
            "/partidas/nova/",
            self._dados(deck, torneio=torneio.pk, rodada=1, games=[{"resultado": "D"}], deck=""),
        )
        self.assertRedirects(resposta, f"/torneios/{torneio.pk}/")
        self.assertEqual(Partida.objects.get().deck, deck)
        resposta = self.client.get(f"/partidas/nova/?torneio={torneio.pk}")
        self.assertEqual(resposta.context["form"].initial["rodada"], 2)
        self.assertContains(self.client.get(f"/torneios/{torneio.pk}/"), "Registrar rodada 2")

    def test_editar_remove_game_e_renumera(self):
        deck = self._deck()
        partida = self._partida(deck)
        games = [
            Game.objects.create(partida=partida, numero=n, resultado=r)
            for n, r in [(1, "V"), (2, "D"), (3, "V")]
        ]
        dados = self._dados(deck, **{"games-INITIAL_FORMS": 3})
        for i, game in enumerate(games):
            dados[f"games-{i}-id"] = game.pk
            dados[f"games-{i}-partida"] = partida.pk
            dados[f"games-{i}-resultado"] = game.resultado
        dados["games-0-DELETE"] = "on"

        self.assertRedirects(self.client.post(f"/partidas/{partida.pk}/", dados), "/")
        partida.refresh_from_db()
        self.assertEqual([(g.numero, g.resultado) for g in partida.games.all()], [(1, "D"), (2, "V")])
        self.assertEqual(partida.resultado, Resultado.EMPATE)

    def test_nao_ve_nem_apaga_partida_de_outro_jogador(self):
        outro = get_user_model().objects.create_user("outro")
        partida = self._partida(self._deck(dono=outro))
        self.assertEqual(self.client.get(f"/partidas/{partida.pk}/").status_code, 404)
        self.assertEqual(self.client.post(f"/partidas/{partida.pk}/excluir/").status_code, 404)
        self.assertTrue(Partida.objects.filter(pk=partida.pk).exists())

    def test_excluir_partida(self):
        partida = self._partida(self._deck())
        self.assertRedirects(self.client.post(f"/partidas/{partida.pk}/excluir/"), "/")
        self.assertFalse(Partida.objects.exists())

    def test_criar_torneio(self):
        deck = self._deck()
        resposta = self.client.post(
            "/torneios/novo/", {"nome": "Liga de sábado", "data": "2026-11-21", "deck": deck.pk}
        )
        torneio = Torneio.objects.get()
        self.assertRedirects(resposta, f"/torneios/{torneio.pk}/")
        self.assertContains(self.client.get("/"), "Liga de sábado")

    def test_estatisticas(self):
        from .estatisticas import calcular

        deck = self._deck()
        for jogando, resultados in [(True, "VV"), (False, "DVD")]:
            partida = self._partida(deck, resultado=resultados[-1])
            for numero, resultado in enumerate(resultados, start=1):
                Game.objects.create(
                    partida=partida, numero=numero, resultado=resultado, comecei_jogando=jogando
                )

        dados = calcular(Partida.objects.prefetch_related("games"))
        self.assertEqual(dados["partidas"].texto, "1-1")
        self.assertEqual(dados["play"].texto, "2-0")
        self.assertEqual(dados["draw"].texto, "1-2")
        self.assertEqual(dados["game1"].texto, "1-1")
        self.assertEqual(dados["por_adversario"][0][0], "krenko")
        self.assertContains(self.client.get("/estatisticas/"), "krenko")
