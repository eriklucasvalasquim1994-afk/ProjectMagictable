from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower
from django.utils import timezone

from . import scryfall


class Resultado(models.TextChoices):
    VITORIA = "V", "Vitória"
    DERROTA = "D", "Derrota"
    EMPATE = "E", "Empate"


def contar_resultados(resultados):
    """Recebe uma lista de resultados ("V", "D", "E") e devolve o placar, ex.: "2-1" ou "1-1-1"."""
    v = resultados.count(Resultado.VITORIA)
    d = resultados.count(Resultado.DERROTA)
    e = resultados.count(Resultado.EMPATE)
    return f"{v}-{d}-{e}" if e else f"{v}-{d}"


def resultado_pelos_games(resultados):
    """Resultado da partida a partir dos games: quem venceu mais games leva."""
    if not resultados:
        return ""
    v = resultados.count(Resultado.VITORIA)
    d = resultados.count(Resultado.DERROTA)
    if v > d:
        return Resultado.VITORIA
    if d > v:
        return Resultado.DERROTA
    return Resultado.EMPATE


class ComandanteManager(models.Manager):
    def obter_ou_criar(self, nome, consultar_scryfall=True):
        """Acha o comandante pelo nome (sem diferenciar maiúsculas).

        Se não existir, tenta o nome oficial na Scryfall ("krenko mob" vira
        "Krenko, Mob Boss"). Se a Scryfall não achar ou estiver fora do ar,
        cria com o nome digitado mesmo.
        """
        nome = nome.strip()
        existente = self.filter(nome__iexact=nome).first()
        if existente:
            return existente

        carta = scryfall.buscar_comandante(nome) if consultar_scryfall else None
        if carta:
            existente = self.filter(
                Q(scryfall_id=carta["scryfall_id"]) | Q(nome__iexact=carta["nome"])
            ).first()
            return existente or self.create(**carta)

        return self.create(nome=nome)


class Comandante(models.Model):
    nome = models.CharField("nome", max_length=150)
    scryfall_id = models.UUIDField("ID na Scryfall", null=True, blank=True, unique=True)
    cores = models.CharField(
        "identidade de cor", max_length=5, blank=True, help_text="Em ordem WUBRG, ex.: WB"
    )

    objects = ComandanteManager()

    class Meta:
        ordering = ["nome"]
        constraints = [
            # "krenko" e "Krenko" não podem virar dois comandantes diferentes
            models.UniqueConstraint(Lower("nome"), name="comandante_nome_unico"),
        ]

    def __str__(self):
        return self.nome


class Deck(models.Model):
    dono = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="decks"
    )
    nome = models.CharField("nome", max_length=100, blank=True)
    comandante = models.ForeignKey(
        Comandante, on_delete=models.PROTECT, related_name="+", verbose_name="comandante"
    )
    parceiro = models.ForeignKey(
        Comandante,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="parceiro / background",
    )
    lista = models.TextField("lista do deck", blank=True, help_text="Cole a lista no formato MTGO/Arena")
    cartas_nao_encontradas = models.JSONField(default=list, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["nome"]

    def __str__(self):
        if self.nome:
            return self.nome
        if self.parceiro_id:
            return f"{self.comandante} + {self.parceiro}"
        return str(self.comandante)

    def clean(self):
        if self.parceiro_id and self.parceiro_id == self.comandante_id:
            raise ValidationError({"parceiro": "O parceiro não pode ser o próprio comandante."})


class ItemDeck(models.Model):
    """Uma carta da lista do deck (o comandante fica no próprio Deck)."""

    deck = models.ForeignKey(Deck, on_delete=models.CASCADE, related_name="itens")
    carta = models.ForeignKey("cartas.Carta", on_delete=models.PROTECT, related_name="+")
    quantidade = models.PositiveSmallIntegerField(default=1)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["deck", "carta"], name="item_deck_unico")]

    def __str__(self):
        return f"{self.quantidade} {self.carta}"


class Torneio(models.Model):
    deck = models.ForeignKey(
        Deck, on_delete=models.PROTECT, related_name="torneios", verbose_name="deck usado"
    )
    nome = models.CharField("nome", max_length=100)
    data = models.DateField("data", default=timezone.localdate)
    local = models.CharField("local / loja", max_length=100, blank=True)
    rodadas = models.PositiveSmallIntegerField("rodadas do suíço", null=True, blank=True)
    jogadores = models.PositiveSmallIntegerField("número de jogadores", null=True, blank=True)
    colocacao = models.PositiveSmallIntegerField("colocação final", null=True, blank=True)
    notas = models.TextField("notas", blank=True)

    class Meta:
        ordering = ["-data", "-id"]

    def __str__(self):
        return f"{self.nome} ({self.data:%d/%m/%Y})"

    @property
    def campanha(self):
        """Resultado das partidas do torneio, ex.: "3-1"."""
        return contar_resultados([p.resultado for p in self.partidas.all()])


class Partida(models.Model):
    """Uma partida (match) de Duel Commander, normalmente melhor de 3 games."""

    deck = models.ForeignKey(
        Deck,
        on_delete=models.PROTECT,
        blank=True,
        related_name="partidas",
        verbose_name="meu deck",
        help_text="Se a partida for de um torneio, pode deixar vazio: usa o deck do torneio.",
    )
    torneio = models.ForeignKey(
        Torneio,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="partidas",
        help_text="Deixe vazio para partidas de treino.",
    )
    rodada = models.PositiveSmallIntegerField("rodada", null=True, blank=True)
    data = models.DateTimeField("data", default=timezone.now)

    adversario = models.CharField("nome do adversário", max_length=100, blank=True)
    comandante_adversario = models.ForeignKey(
        Comandante,
        on_delete=models.PROTECT,
        related_name="+",
        verbose_name="comandante do adversário",
    )
    parceiro_adversario = models.ForeignKey(
        Comandante,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name="parceiro do adversário",
    )

    resultado = models.CharField("resultado", max_length=1, choices=Resultado.choices)

    melhor_decisao = models.TextField("melhor decisão", blank=True)
    pior_decisao = models.TextField("pior decisão", blank=True)
    motivo_resultado = models.TextField("o que mais influenciou o resultado", blank=True)

    class Meta:
        ordering = ["-data"]

    def __str__(self):
        return f"{self.deck} vs {self.comandante_adversario} - {self.get_resultado_display()}"

    @property
    def placar(self):
        """Placar em games, ex.: "2-1". Vazio se nenhum game foi registrado."""
        games = [g.resultado for g in self.games.all()]
        return contar_resultados(games) if games else ""

    def clean(self):
        if self.torneio_id:
            if not self.deck_id:
                self.deck_id = self.torneio.deck_id
            elif self.deck_id != self.torneio.deck_id:
                raise ValidationError({"deck": "O deck tem que ser o mesmo usado no torneio."})
        if not self.deck_id:
            raise ValidationError({"deck": "Escolha o deck (ou um torneio)."})


class Game(models.Model):
    class ComoTerminou(models.TextChoices):
        COMBATE = "combate", "Dano de combate"
        DANO_COMANDANTE = "comandante", "Dano de comandante"
        COMBO = "combo", "Combo"
        GRIMORIO = "grimorio", "Grimório acabou"
        CONCESSAO = "concessao", "Concessão"
        TEMPO = "tempo", "Tempo da rodada"
        OUTRO = "outro", "Outro"

    partida = models.ForeignKey(Partida, on_delete=models.CASCADE, related_name="games")
    numero = models.PositiveSmallIntegerField("game nº")
    comecei_jogando = models.BooleanField(
        "comecei jogando?", null=True, blank=True, help_text="Sim = on the play, Não = on the draw"
    )
    mulligans = models.PositiveSmallIntegerField("mulligans", default=0)
    resultado = models.CharField("resultado", max_length=1, choices=Resultado.choices)
    turno_meu_comandante = models.PositiveSmallIntegerField(
        "turno do meu comandante", null=True, blank=True, help_text="Vazio se ele não entrou"
    )
    turno_comandante_adversario = models.PositiveSmallIntegerField(
        "turno do comandante adversário", null=True, blank=True
    )
    turno_final = models.PositiveSmallIntegerField("turno em que acabou", null=True, blank=True)
    como_terminou = models.CharField(
        "como terminou", max_length=12, choices=ComoTerminou.choices, blank=True
    )
    notas = models.TextField("notas", blank=True)

    class Meta:
        ordering = ["numero"]
        constraints = [
            models.UniqueConstraint(fields=["partida", "numero"], name="game_numero_unico"),
            models.CheckConstraint(
                condition=Q(numero__gte=1, numero__lte=3), name="game_numero_1_a_3"
            ),
        ]

    def __str__(self):
        return f"Game {self.numero} - {self.get_resultado_display()}"
