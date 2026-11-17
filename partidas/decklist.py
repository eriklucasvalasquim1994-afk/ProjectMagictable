"""Liga a lista colada pelo jogador às cartas da base e à análise."""

from django.db import transaction

from cartas import listas
from cartas.analise import analisar
from cartas.models import Carta, chave_nome

from .models import ItemDeck


def comandantes_do_deck(deck):
    """Devolve (nomes cadastrados, cartas encontradas na base)."""
    nomes = [deck.comandante.nome] + ([deck.parceiro.nome] if deck.parceiro_id else [])
    chaves = [chave_nome(nome) for nome in nomes]
    por_chave = {}
    for carta in Carta.objects.filter(chave__in=chaves):
        atual = por_chave.get(carta.chave)
        # Nome repetido (ex.: versão digital "A-"): fica com a jogável no papel
        if atual is None or (atual.legal_duel == "not_legal" and carta.legal_duel != "not_legal"):
            por_chave[carta.chave] = carta
    return nomes, [por_chave[chave] for chave in chaves if chave in por_chave]


@transaction.atomic
def salvar_lista(deck, texto):
    """Lê o texto, troca as cartas do deck e devolve um resumo para mostrar ao jogador."""
    nomes, comandantes = comandantes_do_deck(deck)
    chaves_comandantes = {chave_nome(nome) for nome in nomes} | {c.chave for c in comandantes}
    resolvida = listas.resolver(listas.ler(texto))

    avisos = [
        f"A lista indica {carta.nome} como comandante, mas o deck está cadastrado com {deck}."
        for carta in resolvida.comandantes_na_lista
        if carta.chave not in chaves_comandantes
    ]
    # Se o comandante aparecer no meio da lista, não conta duas vezes
    itens = [(carta, qtd) for carta, qtd in resolvida.cartas if carta.chave not in chaves_comandantes]

    deck.lista = texto
    deck.cartas_nao_encontradas = resolvida.nao_encontradas
    deck.save(update_fields=["lista", "cartas_nao_encontradas"])
    deck.itens.all().delete()
    ItemDeck.objects.bulk_create(ItemDeck(deck=deck, carta=c, quantidade=q) for c, q in itens)

    return {
        "reconhecidas": sum(q for _, q in itens),
        "nao_encontradas": len(resolvida.nao_encontradas),
        "avisos": avisos,
    }


def analisar_deck(deck, simulacoes=4000):
    nomes, comandantes = comandantes_do_deck(deck)
    cartas = [(item.carta, item.quantidade) for item in deck.itens.select_related("carta")]
    return analisar(comandantes, cartas, nomes_comandantes=nomes, simulacoes=simulacoes)


def alterar_carta(deck, carta, acao):
    """Adiciona, tira uma cópia ou remove uma carta. Devolve (deu certo, mensagem)."""
    item = deck.itens.filter(carta=carta).first()
    if acao == "adicionar":
        if item is None:
            ItemDeck.objects.create(deck=deck, carta=carta, quantidade=1)
            return True, f"{carta.nome} adicionada."
        if not carta.varias_copias:
            return False, f"{carta.nome} já está no deck (o formato só permite uma cópia)."
        item.quantidade += 1
        item.save(update_fields=["quantidade"])
        return True, f"{item.quantidade} cópias de {carta.nome}."
    if item is None:
        return False, f"{carta.nome} não está no deck."
    if acao == "remover" and item.quantidade > 1:
        item.quantidade -= 1
        item.save(update_fields=["quantidade"])
        return True, f"{item.quantidade} cópias de {carta.nome}."
    item.delete()
    return True, f"{carta.nome} removida."


def texto_exportacao(deck):
    """Lista no formato que Moxfield, Arena e MTGO importam."""
    linhas = ["Commander", f"1 {deck.comandante.nome}"]
    if deck.parceiro_id:
        linhas.append(f"1 {deck.parceiro.nome}")
    linhas += ["", "Deck"]
    linhas += [
        f"{item.quantidade} {item.carta.nome}"
        for item in deck.itens.select_related("carta").order_by("carta__nome")
    ]
    return "\n".join(linhas)
