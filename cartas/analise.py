"""Análise de um deck de Duel Commander: regras, curva, cores e probabilidades."""

import random
import re
from dataclasses import dataclass, field
from math import comb

from .models import CORES, NOMES_CORES

TAMANHO_DECK = 100
SIMULACOES = 10_000

TIPOS = [  # ordem de prioridade: "Artifact Land" é terreno, "Artifact Creature" é criatura
    ("Land", "Terrenos"),
    ("Creature", "Criaturas"),
    ("Planeswalker", "Planeswalkers"),
    ("Battle", "Batalhas"),
    ("Instant", "Mágicas instantâneas"),
    ("Sorcery", "Feitiços"),
    ("Artifact", "Artefatos"),
    ("Enchantment", "Encantamentos"),
]
TIPOS_BASICOS = {"W": "Plains", "U": "Island", "B": "Swamp", "R": "Mountain", "G": "Forest"}
SIMBOLO = re.compile(r"\{([^}]+)\}")


def chance_pelo_menos(minimo, sucessos, vistas, populacao):
    """Distribuição hipergeométrica: chance de ver pelo menos `minimo` cartas
    "boas" ao olhar `vistas` cartas de um monte com `populacao` cartas, das
    quais `sucessos` são boas."""
    if minimo <= 0:
        return 1.0
    vistas = min(vistas, populacao)
    casos = sum(
        comb(sucessos, i) * comb(populacao - sucessos, vistas - i)
        for i in range(minimo, min(sucessos, vistas) + 1)
    )
    return casos / comb(populacao, vistas)


def categoria(carta):
    for tipo, nome in TIPOS:
        if tipo in carta.tipo:
            return nome
    return "Outros"


def simbolos_de_cor(custo):
    """Conta os símbolos de cada cor num custo. Híbridos contam para as duas cores."""
    contagem = dict.fromkeys(CORES, 0)
    for simbolo in SIMBOLO.findall(custo):
        for cor in CORES:
            if cor in simbolo:
                contagem[cor] += 1
    return contagem


def cores_que_gera(carta, identidade_deck):
    """Cores de mana que a carta pode gerar.

    A Scryfall não marca mana para terrenos que buscam outros (fetchlands);
    nesse caso, olha o texto: "Search your library for a Plains or Island
    card" gera W e U, e "a basic land card" gera qualquer cor do deck.
    """
    cores = {c for c in carta.produz if c in CORES}
    if not cores and carta.terreno and "Search your library for" in carta.texto:
        cores = {cor for cor, tipo in TIPOS_BASICOS.items() if tipo in carta.texto}
        if not cores and "basic land card" in carta.texto:
            cores = set(identidade_deck)
    # "Qualquer cor" (Fellwar Stone, Flooded Strand num deck sem Ilhas...) só
    # vale para as cores que o deck pode ter
    if identidade_deck:
        cores &= set(identidade_deck)
    return cores


@dataclass
class Analise:
    comandantes: list
    cartas: list  # [(Carta, quantidade)]
    problemas: list = field(default_factory=list)
    marcas: dict = field(default_factory=dict)  # {id da carta: ["banida", ...]}
    quantidade_comandantes: int = 1
    total: int = 0
    terrenos: int = 0
    valor_medio: float = 0
    curva: list = field(default_factory=list)  # [(rótulo, quantidade, % da maior)]
    grupos: list = field(default_factory=list)  # [(categoria, quantidade, [(Carta, qtd)])]
    cores: list = field(default_factory=list)  # [dict]
    probabilidades: list = field(default_factory=list)  # [(descrição, % jogando, % comprando)]

    @property
    def valida(self):
        return not self.problemas


def analisar(comandantes, cartas, nomes_comandantes=(), simulacoes=SIMULACOES, semente=7):
    """`comandantes`: cartas dos comandantes encontrados na base (pode ser vazia).
    `nomes_comandantes`: nomes cadastrados no deck, para avisar quando um
    comandante não foi achado na base de cartas."""
    analise = Analise(comandantes=comandantes, cartas=sorted(cartas, key=lambda i: i[0].nome))
    analise.quantidade_comandantes = max(len(comandantes), len(nomes_comandantes), 1)
    analise.total = sum(q for _, q in cartas) + analise.quantidade_comandantes
    identidade = {c for comandante in comandantes for c in comandante.identidade}

    _verificar_regras(analise, comandantes, nomes_comandantes, identidade)
    _curva_e_grupos(analise)
    _cores(analise, identidade)
    _probabilidades(analise, identidade, simulacoes, semente)
    return analise


def _verificar_regras(analise, comandantes, nomes_comandantes, identidade):
    problemas = analise.problemas
    if analise.total != TAMANHO_DECK:
        problemas.append(
            f"O deck tem {analise.total} cartas contando o comandante; no Duel Commander são {TAMANHO_DECK}."
        )
    if len(comandantes) < len(nomes_comandantes):
        problemas.append(
            "Não achei o comandante na base de cartas, então a identidade de cor não foi conferida. "
            "Corrija o nome dele no cadastro do deck."
        )
    for comandante in comandantes:
        if comandante.legal_duel == "banned":
            problemas.append(f"{comandante.nome} está banido no Duel Commander.")

    for carta, quantidade in analise.cartas:
        marcas = analise.marcas.setdefault(carta.pk, [])
        if quantidade > 1 and not carta.varias_copias:
            problemas.append(f"{quantidade} cópias de {carta.nome}: o formato só permite uma.")
            marcas.append("cópias")
        if carta.legal_duel == "banned":
            problemas.append(f"{carta.nome} está banida no Duel Commander.")
            marcas.append("banida")
        elif carta.legal_duel != "legal":
            problemas.append(f"{carta.nome} não é legal no Duel Commander.")
            marcas.append("não legal")
        if comandantes and not set(carta.identidade) <= identidade:
            problemas.append(f"{carta.nome} está fora da identidade de cor do comandante.")
            marcas.append("fora das cores")


def _curva_e_grupos(analise):
    magicas = [(c, q) for c, q in analise.cartas if not c.terreno]
    analise.terrenos = sum(q for c, q in analise.cartas if c.terreno)

    quantidade_magicas = sum(q for _, q in magicas)
    if quantidade_magicas:
        analise.valor_medio = round(sum(c.valor_mana * q for c, q in magicas) / quantidade_magicas, 2)

    faixas = [0] * 8  # 0, 1, ..., 6, 7+
    for carta, quantidade in magicas:
        faixas[min(int(carta.valor_mana), 7)] += quantidade
    maior = max(faixas) or 1
    analise.curva = [
        ("7+" if i == 7 else str(i), n, round(n / maior * 100)) for i, n in enumerate(faixas)
    ]

    grupos = {}
    for carta, quantidade in analise.cartas:
        grupos.setdefault(categoria(carta), []).append(
            (carta, quantidade, analise.marcas.get(carta.pk, []))
        )
    ordem = [nome for _, nome in TIPOS] + ["Outros"]
    analise.grupos = [
        (nome, sum(i[1] for i in grupos[nome]), sorted(grupos[nome], key=lambda i: (i[0].valor_mana, i[0].nome)))
        for nome in ordem
        if nome in grupos
    ]


def _cores(analise, identidade):
    simbolos = dict.fromkeys(CORES, 0)
    terrenos = dict.fromkeys(CORES, 0)
    outras = dict.fromkeys(CORES, 0)
    for carta, quantidade in analise.cartas:
        if carta.terreno:
            for cor in cores_que_gera(carta, identidade):
                terrenos[cor] += quantidade
            continue
        for cor, n in simbolos_de_cor(carta.custo).items():
            simbolos[cor] += n * quantidade
        # Pedras de mana e criaturas que geram mana (mágicas instantâneas não contam)
        if not any(t in carta.tipo for t in ("Instant", "Sorcery")):
            for cor in cores_que_gera(carta, identidade):
                outras[cor] += quantidade

    total_simbolos = sum(simbolos.values()) or 1
    analise.cores = [
        {
            "cor": cor,
            "nome": NOMES_CORES[cor],
            "simbolos": simbolos[cor],
            "porcentagem": round(simbolos[cor] / total_simbolos * 100),
            "terrenos": terrenos[cor],
            "outras": outras[cor],
        }
        for cor in CORES
        if cor in identidade or simbolos[cor] or terrenos[cor]
    ]


def _probabilidades(analise, identidade, simulacoes, semente):
    grimorio = analise.total - analise.quantidade_comandantes
    terrenos = analise.terrenos
    if grimorio <= 7 or not terrenos:
        return

    def mao_entre(minimo, maximo):
        return chance_pelo_menos(minimo, terrenos, 7, grimorio) - chance_pelo_menos(
            maximo + 1, terrenos, 7, grimorio
        )

    probabilidades = [
        ("Mão inicial com 2 a 4 terrenos", mao_entre(2, 4), None),
        ("Mão inicial com 0 ou 1 terreno", mao_entre(0, 1), None),
        ("Mão inicial com 5 ou mais terrenos", chance_pelo_menos(5, terrenos, 7, grimorio), None),
    ]
    for turno in (2, 3, 4, 5):
        probabilidades.append(
            (
                f"{turno} terrenos até o turno {turno}",
                chance_pelo_menos(turno, terrenos, 7 + turno - 1, grimorio),
                chance_pelo_menos(turno, terrenos, 7 + turno, grimorio),
            )
        )

    for comandante in analise.comandantes:
        resultado = _simular_comandante(analise, comandante, identidade, grimorio, simulacoes, semente)
        if resultado:
            probabilidades.append(resultado)

    analise.probabilidades = [
        (descricao, round(jogando * 100), None if comprando is None else round(comprando * 100))
        for descricao, jogando, comprando in probabilidades
    ]


def _simular_comandante(analise, comandante, identidade, grimorio, simulacoes, semente):
    """Embaralha o deck várias vezes e conta em quantas o comandante pode ser
    conjurado no turno igual ao custo dele, contando só terrenos."""
    turno = max(int(comandante.valor_mana), 1)
    precisa = {cor: n for cor, n in simbolos_de_cor(comandante.custo).items() if n}

    baralho = []
    for carta, quantidade in analise.cartas:
        cores = frozenset(cores_que_gera(carta, identidade)) if carta.terreno else None
        baralho.extend([cores] * quantidade)
    baralho.extend([None] * (grimorio - len(baralho)))
    baralho = baralho[:grimorio]

    sorteio = random.Random(semente)
    resultados = []
    for vistas in (7 + turno - 1, 7 + turno):
        sucesso = 0
        for _ in range(simulacoes):
            mao = [c for c in sorteio.sample(baralho, min(vistas, grimorio)) if c is not None]
            if len(mao) >= turno and all(
                sum(1 for cores in mao if cor in cores) >= n for cor, n in precisa.items()
            ):
                sucesso += 1
        resultados.append(sucesso / simulacoes)
    return (
        f"Conjurar {comandante.nome} no turno {turno} (só com terrenos)",
        resultados[0],
        resultados[1],
    )
