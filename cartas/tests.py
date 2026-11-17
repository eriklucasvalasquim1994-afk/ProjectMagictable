import gzip
import io
import json
import tempfile
import uuid
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase

from partidas.models import Comandante, Deck

from . import analise, importacao, listas
from .models import Carta, chave_nome


def nova_carta(nome, custo="", mv=0, tipo="Creature", identidade="", produz="", legal="legal", texto=""):
    return Carta.objects.create(
        oracle_id=uuid.uuid4(),
        nome=nome,
        chave=chave_nome(nome),
        custo=custo,
        valor_mana=mv,
        tipo=tipo,
        identidade=identidade,
        produz=produz,
        legal_duel=legal,
        texto=texto,
    )


def scryfall(nome, **extra):
    """Uma carta no formato do arquivo da Scryfall."""
    dados = {
        "oracle_id": str(uuid.uuid4()),
        "name": nome,
        "layout": "normal",
        "mana_cost": "{1}",
        "cmc": 1.0,
        "type_line": "Artifact",
        "oracle_text": "",
        "color_identity": [],
        "legalities": {"duel": "legal", "vintage": "legal"},
        "image_uris": {"normal": "https://exemplo.com/carta.jpg"},
    }
    dados.update(extra)
    return dados


class ChaveNomeTests(TestCase):
    def test_normaliza(self):
        self.assertEqual(chave_nome("  Lim-Dûl’s   Vault "), "lim-dul's vault")
        self.assertEqual(chave_nome("Æther Vial"), "aether vial")
        self.assertEqual(
            chave_nome("Fable of the Mirror-Breaker // Reflection of Kiki-Jiki"),
            "fable of the mirror-breaker",
        )


class ImportacaoTests(TestCase):
    def test_carta_comum(self):
        campos = importacao.converter(
            scryfall("Sol Ring", produced_mana=["C"], legalities={"duel": "banned"})
        )
        self.assertEqual(campos["produz"], "C")
        self.assertEqual(campos["legal_duel"], "banned")
        self.assertEqual(campos["imagem"], "https://exemplo.com/carta.jpg")

    def test_carta_de_duas_faces_usa_a_frente(self):
        campos = importacao.converter(
            scryfall(
                "Fable of the Mirror-Breaker // Reflection of Kiki-Jiki",
                layout="transform",
                mana_cost=None,
                cmc=3.0,
                type_line="Enchantment — Saga // Enchantment Creature — Goblin Shaman",
                oracle_text=None,
                color_identity=["R"],
                image_uris=None,
                card_faces=[
                    {"name": "Fable", "mana_cost": "{2}{R}", "type_line": "Enchantment — Saga",
                     "oracle_text": "Capítulo I", "image_uris": {"normal": "https://exemplo.com/frente.jpg"}},
                    {"name": "Reflection", "mana_cost": "", "type_line": "Enchantment Creature",
                     "oracle_text": "Copia"},
                ],
            )
        )
        self.assertEqual(campos["custo"], "{2}{R}")
        self.assertEqual(campos["tipo"], "Enchantment — Saga")
        self.assertEqual(campos["chave"], "fable of the mirror-breaker")
        self.assertEqual(campos["imagem"], "https://exemplo.com/frente.jpg")
        self.assertIn("Copia", campos["texto"])

    def test_token_e_ignorado(self):
        self.assertIsNone(
            importacao.converter(scryfall("Goblin", legalities={"duel": "not_legal", "vintage": "not_legal"}))
        )

    def test_comando_grava_e_atualiza_sem_duplicar(self):
        anel = scryfall("Sol Ring", legalities={"duel": "legal"})
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        arquivo = Path(pasta.name) / "cartas.jsonl.gz"

        def escrever(*cartas):
            with gzip.open(arquivo, "wt", encoding="utf-8") as f:
                for carta in cartas:
                    f.write(json.dumps(carta) + "\n")

        escrever(anel, scryfall("Arcane Signet"), scryfall("Token", legalities={"duel": "not_legal"}))
        call_command("atualizar_cartas", arquivo=arquivo, stdout=io.StringIO())
        self.assertEqual(Carta.objects.count(), 2)

        anel["legalities"] = {"duel": "banned"}
        escrever(anel)
        call_command("atualizar_cartas", arquivo=arquivo, stdout=io.StringIO())
        self.assertEqual(Carta.objects.count(), 2)
        self.assertEqual(Carta.objects.get(nome="Sol Ring").legal_duel, "banned")


class LerListaTests(TestCase):
    def test_formatos_comuns(self):
        texto = """
        Commander
        1 Amalia Benavides Aguirre (LCI) 222

        Deck
        1x Sol Ring
        1 Arcane Signet (PLST) M20-1 *F*
        Swords to Plowshares
        12 Plains
        1 Fable of the Mirror-Breaker // Reflection of Kiki-Jiki #!Valor
        // comentário
        Sideboard
        1 Pyroblast
        """
        entradas = listas.ler(texto)
        self.assertEqual(
            [(e.quantidade, e.nome, e.secao) for e in entradas],
            [
                (1, "Amalia Benavides Aguirre", listas.COMANDANTE),
                (1, "Sol Ring", listas.PRINCIPAL),
                (1, "Arcane Signet", listas.PRINCIPAL),
                (1, "Swords to Plowshares", listas.PRINCIPAL),
                (12, "Plains", listas.PRINCIPAL),
                (1, "Fable of the Mirror-Breaker // Reflection of Kiki-Jiki", listas.PRINCIPAL),
                (1, "Pyroblast", listas.IGNORADA),
            ],
        )

    def test_marcador_cmdr_e_cabecalho_com_contagem(self):
        entradas = listas.ler("Commander (1)\nMainboard (2)\n1 Amalia *CMDR*\n1 Sol Ring")
        self.assertEqual([e.secao for e in entradas], [listas.COMANDANTE, listas.PRINCIPAL])


class ResolverTests(TestCase):
    def test_acha_soma_e_sugere(self):
        anel = nova_carta("Sol Ring", tipo="Artifact")
        fable = nova_carta("Fable of the Mirror-Breaker // Reflection of Kiki-Jiki")
        amalia = nova_carta("Amalia Benavides Aguirre")
        resolvida = listas.resolver(
            listas.ler("Commander\n1 amalia benavides aguirre\nDeck\n1 sol ring\n1 Sol Ring\n"
                       "1 Fable of the Mirror-Breaker\n1 Sol Rnig\n1 Carta Inventada\nSideboard\n1 Nada")
        )
        self.assertEqual(resolvida.comandantes_na_lista, [amalia])
        self.assertEqual(dict(resolvida.cartas), {anel: 2, fable: 1})
        self.assertEqual(
            resolvida.nao_encontradas,
            [{"nome": "Sol Rnig", "sugestao": "Sol Ring"}, {"nome": "Carta Inventada", "sugestao": ""}],
        )


class AnaliseTests(TestCase):
    def setUp(self):
        self.amalia = nova_carta("Amalia Benavides Aguirre", "{W}{B}", 2, "Legendary Creature", "WB")
        self.planicie = nova_carta("Plains", tipo="Basic Land — Plains", identidade="W", produz="W")
        self.pantano = nova_carta("Swamp", tipo="Basic Land — Swamp", identidade="B", produz="B")
        self.magicas = [
            nova_carta(f"Mágica {i}", f"{{{i % 6}}}{{W}}", i % 6 + 1, "Creature", "W") for i in range(61)
        ]

    def _deck_valido(self):
        return [(self.planicie, 19), (self.pantano, 19)] + [(m, 1) for m in self.magicas]

    def test_hipergeometrica(self):
        self.assertEqual(analise.chance_pelo_menos(1, 1, 1, 1), 1)
        self.assertEqual(analise.chance_pelo_menos(1, 1, 1, 2), 0.5)
        self.assertAlmostEqual(analise.chance_pelo_menos(2, 2, 2, 4), 1 / 6)
        self.assertEqual(analise.chance_pelo_menos(0, 5, 3, 10), 1)

    def test_deck_valido(self):
        resultado = analise.analisar([self.amalia], self._deck_valido(), simulacoes=500)
        self.assertEqual(resultado.problemas, [])
        self.assertEqual(resultado.total, 100)
        self.assertEqual(resultado.terrenos, 38)
        self.assertEqual(sum(n for _, n, _ in resultado.curva), 61)
        self.assertEqual([g[0] for g in resultado.grupos], ["Terrenos", "Criaturas"])

        cores = {c["cor"]: c for c in resultado.cores}
        self.assertEqual(cores["W"]["simbolos"], 61)
        self.assertEqual((cores["W"]["terrenos"], cores["B"]["terrenos"]), (19, 19))

        probabilidades = {p[0]: p for p in resultado.probabilidades}
        mao = probabilidades["Mão inicial com 2 a 4 terrenos"][1]
        self.assertTrue(50 < mao < 100)
        _, jogando, comprando = probabilidades[
            "Conjurar Amalia Benavides Aguirre no turno 2 (só com terrenos)"
        ]
        self.assertTrue(0 < jogando <= comprando <= 100)

    def test_problemas(self):
        vermelha = nova_carta("Raio", "{R}", 1, "Instant", "R")
        banida = nova_carta("Proibida", "{1}", 1, "Artifact", legal="banned")
        resultado = analise.analisar(
            [self.amalia], [(self.magicas[0], 2), (vermelha, 1), (banida, 1)], simulacoes=10
        )
        textos = " ".join(resultado.problemas)
        self.assertIn("O deck tem 5 cartas", textos)
        self.assertIn("2 cópias de Mágica 0", textos)
        self.assertIn("Raio está fora da identidade de cor", textos)
        self.assertIn("Proibida está banida", textos)

    def test_comandante_fora_da_base(self):
        resultado = analise.analisar([], self._deck_valido(), nomes_comandantes=["yuriko"], simulacoes=10)
        self.assertEqual(resultado.total, 100)
        self.assertIn("Não achei o comandante", resultado.problemas[0])

    def test_fetchlands_contam_para_as_cores_que_buscam(self):
        flats = nova_carta(
            "Marsh Flats", tipo="Land", texto="Search your library for a Plains or Swamp card"
        )
        wilds = nova_carta("Evolving Wilds", tipo="Land", texto="Search your library for a basic land card")
        strand = nova_carta(
            "Flooded Strand", tipo="Land", texto="Search your library for a Plains or Island card"
        )
        estrela = nova_carta("Fellwar Stone", tipo="Artifact", produz="WUBRG")
        self.assertEqual(analise.cores_que_gera(flats, {"W", "B"}), {"W", "B"})
        self.assertEqual(analise.cores_que_gera(wilds, {"W", "B"}), {"W", "B"})
        # Fora da identidade do deck não conta
        self.assertEqual(analise.cores_que_gera(strand, {"W", "B"}), {"W"})
        self.assertEqual(analise.cores_que_gera(estrela, {"W", "B"}), {"W", "B"})

    def test_simbolos_hibridos_e_phyrexianos(self):
        contagem = analise.simbolos_de_cor("{2}{W/B}{B/P}{B}")
        self.assertEqual((contagem["W"], contagem["B"]), (1, 3))


class TelaDeckTests(TestCase):
    def setUp(self):
        self.usuario = get_user_model().objects.create_user("jogador")
        self.client.force_login(self.usuario)
        nova_carta("Amalia Benavides Aguirre", "{W}{B}", 2, "Legendary Creature", "WB")
        nova_carta("Sol Ring", "{1}", 1, "Artifact", produz="C")
        nova_carta("Plains", tipo="Basic Land — Plains", identidade="W", produz="W")
        comandante = Comandante.objects.create(nome="Amalia Benavides Aguirre")
        self.deck = Deck.objects.create(dono=self.usuario, comandante=comandante)

    def test_salvar_lista_e_ver_analise(self):
        resposta = self.client.post(
            f"/decks/{self.deck.pk}/lista/",
            {"nome": "", "lista": "1 Amalia Benavides Aguirre\n1 Sol Ring\n30 Plains\n1 Carta Inventada"},
            follow=True,
        )
        self.assertRedirects(resposta, f"/decks/{self.deck.pk}/")
        self.assertContains(resposta, "31 cartas reconhecidas")
        self.assertContains(resposta, "Curva de mana")
        self.assertContains(resposta, "Carta Inventada")
        self.assertContains(resposta, "O deck tem 32 cartas")
        # O comandante na lista não vira carta do deck
        self.assertEqual(
            sorted((i.carta.nome, i.quantidade) for i in self.deck.itens.all()),
            [("Plains", 30), ("Sol Ring", 1)],
        )

    def test_deck_de_outro_jogador(self):
        outro = get_user_model().objects.create_user("outro")
        deck = Deck.objects.create(dono=outro, comandante=self.deck.comandante)
        self.assertEqual(self.client.get(f"/decks/{deck.pk}/").status_code, 404)
        self.assertEqual(self.client.post(f"/decks/{deck.pk}/lista/", {"lista": "1 Sol Ring"}).status_code, 404)

    def test_aviso_quando_a_base_esta_vazia(self):
        Carta.objects.all().delete()
        self.assertContains(self.client.get(f"/decks/{self.deck.pk}/lista/"), "atualizar_cartas")

    def test_lista_de_decks(self):
        self.assertContains(self.client.get("/decks/"), "Amalia Benavides Aguirre")


class EditorDeckTests(TestCase):
    def setUp(self):
        self.usuario = get_user_model().objects.create_user("jogador")
        self.client.force_login(self.usuario)
        nova_carta("Amalia Benavides Aguirre", "{W}{B}", 2, "Legendary Creature", "WB")
        self.anel = nova_carta("Sol Ring", "{1}", 1, "Artifact", produz="C", legal="banned")
        self.raio = nova_carta("Lightning Bolt", "{R}", 1, "Instant", "R")
        self.espadas = nova_carta("Swords to Plowshares", "{W}", 1, "Instant", "W")
        self.planicie = nova_carta("Plains", tipo="Basic Land — Plains", identidade="W", produz="W")
        self.deck = Deck.objects.create(
            dono=self.usuario, comandante=Comandante.objects.create(nome="Amalia Benavides Aguirre")
        )
        self.url = f"/decks/{self.deck.pk}/cartas/"

    def _op(self, op):
        return self.client.post(self.url, {"op": op}, HTTP_X_REQUESTED_WITH="fetch").json()

    def _quantidades(self):
        return {i.carta.nome: i.quantidade for i in self.deck.itens.select_related("carta")}

    def test_busca(self):
        url = f"/cartas/buscar/?deck={self.deck.pk}&q="
        nomes = [c["nome"] for c in self.client.get(url + "ning").json()["cartas"]]
        self.assertEqual(nomes, ["Lightning Bolt"])
        # Só cores do comandante: o Raio (vermelho) some
        self.assertEqual(self.client.get(url + "ning&identidade=1").json()["cartas"], [])
        self.assertEqual(self.client.get(url + "s").json()["cartas"], [])  # termo curto demais
        # Quem começa com o termo vem antes
        nomes = [c["nome"] for c in self.client.get(url + "so").json()["cartas"]]
        self.assertEqual(nomes[0], "Sol Ring")
        self.assertTrue(self.client.get(url + "sol").json()["cartas"][0]["banida"])

    def test_busca_em_deck_de_outro_jogador(self):
        outro = get_user_model().objects.create_user("outro")
        deck = Deck.objects.create(dono=outro, comandante=self.deck.comandante)
        self.assertEqual(self.client.get(f"/cartas/buscar/?deck={deck.pk}&q=sol").status_code, 404)

    def test_adicionar_e_remover(self):
        resposta = self._op(f"adicionar:{self.espadas.pk}")
        self.assertTrue(resposta["ok"])
        self.assertIn("Swords to Plowshares", resposta["html"]["cartas"])
        self.assertIn("2</strong>/100", resposta["html"]["cabecalho"])

        # Singleton: a segunda cópia é recusada
        resposta = self._op(f"adicionar:{self.espadas.pk}")
        self.assertFalse(resposta["ok"])
        self.assertEqual(self._quantidades(), {"Swords to Plowshares": 1})

        # Básicos aceitam várias cópias
        self._op(f"adicionar:{self.planicie.pk}")
        self._op(f"adicionar:{self.planicie.pk}")
        self._op(f"remover:{self.planicie.pk}")
        self.assertEqual(self._quantidades(), {"Swords to Plowshares": 1, "Plains": 1})

        self._op(f"excluir:{self.espadas.pk}")
        resposta = self._op(f"remover:{self.planicie.pk}")
        self.assertEqual(self._quantidades(), {})
        self.assertFalse(resposta["tem_cartas"])

    def test_cartas_com_problema_ficam_marcadas(self):
        self._op(f"adicionar:{self.anel.pk}")
        resposta = self._op(f"adicionar:{self.raio.pk}")
        self.assertIn("banida", resposta["html"]["cartas"])
        self.assertIn("fora das cores", resposta["html"]["cartas"])
        self.assertIn("pontos de atenção", resposta["html"]["cabecalho"])

    def test_sem_javascript_volta_para_a_pagina(self):
        resposta = self.client.post(self.url, {"op": f"adicionar:{self.espadas.pk}"})
        self.assertRedirects(resposta, f"/decks/{self.deck.pk}/")
        self.assertEqual(self._quantidades(), {"Swords to Plowshares": 1})

    def test_exportar(self):
        self._op(f"adicionar:{self.espadas.pk}")
        pagina = self.client.get(f"/decks/{self.deck.pk}/")
        self.assertContains(pagina, "Commander\n1 Amalia Benavides Aguirre\n\nDeck\n1 Swords to Plowshares")

    def test_editar_deck(self):
        resposta = self.client.post(
            f"/decks/{self.deck.pk}/editar/",
            {"nome": "Amalia Midrange", "comandante": "Amalia Benavides Aguirre", "parceiro": ""},
        )
        self.assertRedirects(resposta, f"/decks/{self.deck.pk}/")
        self.deck.refresh_from_db()
        self.assertEqual(self.deck.nome, "Amalia Midrange")

    def test_excluir_deck_sem_historico(self):
        self.assertRedirects(self.client.post(f"/decks/{self.deck.pk}/excluir/"), "/decks/")
        self.assertFalse(Deck.objects.exists())

    def test_nao_exclui_deck_com_partidas(self):
        from partidas.models import Partida

        Partida.objects.create(deck=self.deck, comandante_adversario=self.deck.comandante, resultado="V")
        self.client.post(f"/decks/{self.deck.pk}/excluir/")
        self.assertTrue(Deck.objects.exists())

    def test_erro_no_formulario_aparece_no_topo(self):
        resposta = self.client.post(f"/decks/{self.deck.pk}/editar/", {"nome": "", "comandante": ""})
        self.assertContains(resposta, "Não deu para salvar")
        self.assertContains(resposta, 'href="#campo-comandante"')
