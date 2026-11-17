import unicodedata

from django.db import models

CORES = "WUBRG"
NOMES_CORES = {"W": "Branco", "U": "Azul", "B": "Preto", "R": "Vermelho", "G": "Verde", "C": "Incolor"}


def chave_nome(nome):
    """Normaliza um nome de carta para busca.

    "Fable of the Mirror-Breaker // Reflection of Kiki-Jiki" e
    "fable of the mirror-breaker" viram a mesma chave; acentos e
    apóstrofos curvos também são ignorados.
    """
    nome = nome.split("//")[0]
    nome = nome.replace("’", "'").replace("Æ", "Ae").replace("æ", "ae")
    nome = unicodedata.normalize("NFKD", nome)
    nome = "".join(c for c in nome if not unicodedata.combining(c))
    return " ".join(nome.lower().split())


class Carta(models.Model):
    """Uma carta (um Oracle ID da Scryfall), independente da edição."""

    oracle_id = models.UUIDField(unique=True)
    nome = models.CharField(max_length=200)
    chave = models.CharField(max_length=200, db_index=True, help_text="Nome normalizado da face da frente")
    custo = models.CharField("custo de mana", max_length=80, blank=True, help_text="Ex.: {2}{W}{B}")
    valor_mana = models.FloatField("valor de mana", default=0)
    tipo = models.CharField("tipo", max_length=200, help_text="Linha de tipo da face da frente")
    texto = models.TextField("texto", blank=True)
    identidade = models.CharField("identidade de cor", max_length=5, blank=True)
    produz = models.CharField("mana que produz", max_length=6, blank=True)
    legal_duel = models.CharField("Duel Commander", max_length=12)
    imagem = models.URLField(blank=True)

    class Meta:
        ordering = ["nome"]

    def __str__(self):
        return self.nome

    @property
    def imagem_pequena(self):
        return self.imagem.replace("/normal/", "/small/")

    @property
    def arte(self):
        """Só a ilustração, sem moldura (bom para fundo de cabeçalho)."""
        return self.imagem.replace("/normal/", "/art_crop/")

    @property
    def varias_copias(self):
        """Terrenos básicos e cartas como Relentless Rats podem ter várias cópias."""
        return self.basica or self.sem_limite_de_copias

    @property
    def terreno(self):
        return "Land" in self.tipo

    @property
    def basica(self):
        return self.tipo.startswith("Basic")

    @property
    def sem_limite_de_copias(self):
        # Relentless Rats, Persistent Petitioners, Seven Dwarves...
        return "A deck can have" in self.texto
