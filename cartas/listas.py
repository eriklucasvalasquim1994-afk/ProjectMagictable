"""Leitura de listas de deck coladas como texto.

Aceita os formatos exportados por Moxfield, MTGGoldfish, Arena, MTGO e
Archidekt, por exemplo:

    Commander
    1 Amalia Benavides Aguirre (LCI) 222

    Deck
    1x Sol Ring
    1 Fable of the Mirror-Breaker // Reflection of Kiki-Jiki *F*
"""

import difflib
import re
from dataclasses import dataclass, field

from .models import Carta, chave_nome

PRINCIPAL = "principal"
COMANDANTE = "comandante"
IGNORADA = "ignorada"

SECOES = {
    "commander": COMANDANTE,
    "commanders": COMANDANTE,
    "comandante": COMANDANTE,
    "comandantes": COMANDANTE,
    "deck": PRINCIPAL,
    "main": PRINCIPAL,
    "mainboard": PRINCIPAL,
    "maindeck": PRINCIPAL,
    "sideboard": IGNORADA,
    "side": IGNORADA,
    "maybeboard": IGNORADA,
    "maybe": IGNORADA,
    "considering": IGNORADA,
    "companion": IGNORADA,
    "tokens": IGNORADA,
}

CABECALHO = re.compile(r"^(?://\s*)?([a-z ]+?)\s*(?:\(\d+\))?:?$", re.IGNORECASE)
LINHA = re.compile(r"^(?:(\d+)\s*x?\s+)?(.+)$", re.IGNORECASE)
# " (LCI) 222", " (PLST) M20-1", " [LCI]", " *F*", " *CMDR*", " #!Ramp"
LIXO_NO_FIM = [
    re.compile(r"\s+#.*$"),
    re.compile(r"(\s+\*[A-Za-z]+\*)+$"),
    re.compile(r"\s+\([A-Za-z0-9]{2,6}\)(\s+\S+)?$"),
    re.compile(r"\s+\[[^\]]*\]$"),
]


@dataclass
class Entrada:
    quantidade: int
    nome: str
    secao: str


def ler(texto):
    """Transforma o texto colado numa lista de Entrada."""
    entradas = []
    secao = PRINCIPAL
    for linha_original in texto.splitlines():
        linha = linha_original.strip()
        if not linha:
            continue

        cabecalho = CABECALHO.match(linha)
        if cabecalho and cabecalho.group(1).strip().lower() in SECOES:
            secao = SECOES[cabecalho.group(1).strip().lower()]
            continue
        if linha.startswith(("//", "#")):
            continue

        comandante_marcado = "*CMDR*" in linha.upper()
        partes = LINHA.match(linha)
        quantidade = int(partes.group(1) or 1)
        nome = partes.group(2)
        for padrao in LIXO_NO_FIM:
            nome = padrao.sub("", nome)
        nome = nome.strip()
        if nome:
            entradas.append(
                Entrada(quantidade, nome, COMANDANTE if comandante_marcado else secao)
            )
    return entradas


@dataclass
class ListaResolvida:
    cartas: list = field(default_factory=list)  # [(Carta, quantidade)]
    comandantes_na_lista: list = field(default_factory=list)  # [Carta]
    nao_encontradas: list = field(default_factory=list)  # [{"nome", "sugestao"}]


def _escolher(candidatas):
    # Se houver mais de uma carta com o mesmo nome (ex.: versão digital "A-"),
    # prefere a que é jogável no Duel Commander.
    return sorted(candidatas, key=lambda c: c.legal_duel == "not_legal")[0]


def resolver(entradas):
    """Acha cada entrada na base de cartas. Soma quantidades repetidas."""
    chaves = {chave_nome(e.nome) for e in entradas if e.secao != IGNORADA}
    por_chave = {}
    for carta in Carta.objects.filter(chave__in=chaves):
        por_chave.setdefault(carta.chave, []).append(carta)

    resultado = ListaResolvida()
    quantidades = {}
    todas_as_chaves = None
    for entrada in entradas:
        if entrada.secao == IGNORADA:
            continue
        chave = chave_nome(entrada.nome)
        if chave not in por_chave:
            if todas_as_chaves is None:
                todas_as_chaves = list(Carta.objects.values_list("chave", flat=True))
            parecida = difflib.get_close_matches(chave, todas_as_chaves, n=1, cutoff=0.8)
            sugestao = Carta.objects.filter(chave=parecida[0]).first().nome if parecida else ""
            resultado.nao_encontradas.append({"nome": entrada.nome, "sugestao": sugestao})
            continue
        carta = _escolher(por_chave[chave])
        if entrada.secao == COMANDANTE:
            resultado.comandantes_na_lista.append(carta)
        else:
            quantidades[carta] = quantidades.get(carta, 0) + entrada.quantidade

    resultado.cartas = list(quantidades.items())
    return resultado
