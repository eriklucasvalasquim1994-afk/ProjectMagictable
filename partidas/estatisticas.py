"""Cálculo das estatísticas a partir das partidas registradas."""

from collections import defaultdict
from dataclasses import dataclass

from .models import Game, Resultado, contar_resultados

# Abaixo disso a porcentagem ainda diz pouco (um jogo a mais muda tudo)
POUCOS_JOGOS = 10


@dataclass
class Placar:
    v: int = 0
    d: int = 0
    e: int = 0

    @classmethod
    def de(cls, resultados):
        placar = cls()
        for resultado in resultados:
            placar.adicionar(resultado)
        return placar

    def adicionar(self, resultado):
        if resultado == Resultado.VITORIA:
            self.v += 1
        elif resultado == Resultado.DERROTA:
            self.d += 1
        elif resultado == Resultado.EMPATE:
            self.e += 1

    @property
    def total(self):
        return self.v + self.d + self.e

    @property
    def winrate(self):
        """Porcentagem de vitórias (empates contam no total). None se não houver jogos."""
        return round(self.v / self.total * 100) if self.total else None

    @property
    def texto(self):
        return contar_resultados(["V"] * self.v + ["D"] * self.d + ["E"] * self.e)

    @property
    def poucos(self):
        return self.total < POUCOS_JOGOS


def _media(valores):
    valores = [v for v in valores if v]
    return round(sum(valores) / len(valores), 1) if valores else None


def _nome_adversario(partida):
    if partida.parceiro_adversario_id:
        return f"{partida.comandante_adversario} + {partida.parceiro_adversario}"
    return str(partida.comandante_adversario)


def calcular(partidas):
    """Recebe as partidas (com games já carregados) e devolve um dicionário para a tela."""
    partidas = list(partidas)
    games = [g for p in partidas for g in p.games.all()]

    por_adversario = defaultdict(Placar)
    for partida in partidas:
        por_adversario[_nome_adversario(partida)].adicionar(partida.resultado)

    mulligans = {"Nenhum": Placar(), "1": Placar(), "2 ou mais": Placar()}
    como_terminou = defaultdict(Placar)
    rotulos = dict(Game.ComoTerminou.choices)
    for game in games:
        faixa = "Nenhum" if game.mulligans == 0 else "1" if game.mulligans == 1 else "2 ou mais"
        mulligans[faixa].adicionar(game.resultado)
        if game.como_terminou:
            como_terminou[rotulos[game.como_terminou]].adicionar(game.resultado)

    return {
        "partidas": Placar.de(p.resultado for p in partidas),
        "games": Placar.de(g.resultado for g in games),
        "por_adversario": sorted(
            por_adversario.items(), key=lambda item: (-item[1].total, item[0].lower())
        ),
        "play": Placar.de(g.resultado for g in games if g.comecei_jogando is True),
        "draw": Placar.de(g.resultado for g in games if g.comecei_jogando is False),
        "game1": Placar.de(g.resultado for g in games if g.numero == 1),
        "games23": Placar.de(g.resultado for g in games if g.numero > 1),
        "mulligans": [(faixa, placar) for faixa, placar in mulligans.items() if placar.total],
        "como_terminou": sorted(como_terminou.items(), key=lambda item: -item[1].total),
        "turno_meu_comandante": _media(g.turno_meu_comandante for g in games),
        "turno_comandante_adversario": _media(g.turno_comandante_adversario for g in games),
        "turno_final": _media(g.turno_final for g in games),
        "poucos_jogos": POUCOS_JOGOS,
    }
