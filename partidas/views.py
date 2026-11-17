from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Case, IntegerField, Max, Sum, When
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme, urlencode
from django.views.decorators.http import require_POST

from cartas.models import Carta, chave_nome

from . import estatisticas as calculo
from .decklist import alterar_carta, analisar_deck, comandantes_do_deck, salvar_lista, texto_exportacao
from .forms import DeckEditarForm, DeckForm, DeckListaForm, GameFormSet, PartidaForm, TorneioForm
from .models import Comandante, Deck, Partida, Torneio, resultado_pelos_games


def _partidas_do_usuario(usuario):
    return (
        Partida.objects.filter(deck__dono=usuario)
        .select_related(
            "deck__comandante", "deck__parceiro", "comandante_adversario", "parceiro_adversario", "torneio"
        )
        .prefetch_related("games")
    )


def _cadastrar_deck_e_voltar(rota):
    return redirect(f"{reverse('deck_novo')}?{urlencode({'proximo': reverse(rota)})}")


def _proxima_rodada(torneio):
    ultima = torneio.partidas.aggregate(ultima=Max("rodada"))["ultima"]
    return (ultima or 0) + 1


@login_required
def dashboard(request):
    partidas = _partidas_do_usuario(request.user)
    ultimo_torneio = (
        Torneio.objects.filter(deck__dono=request.user)
        .select_related("deck__comandante", "deck__parceiro")
        .prefetch_related("partidas")
        .first()
    )
    contexto = {
        "tem_deck": Deck.objects.filter(dono=request.user).exists(),
        "resumo": calculo.Placar.de(partidas.values_list("resultado", flat=True)),
        "ultimas_partidas": partidas[:8],
        "ultimo_torneio": ultimo_torneio,
        "proxima_rodada": _proxima_rodada(ultimo_torneio) if ultimo_torneio else None,
        "torneios": Torneio.objects.filter(deck__dono=request.user).prefetch_related("partidas")[:5],
    }
    return render(request, "partidas/dashboard.html", contexto)


def _avisar_lista(request, resumo):
    texto = f"{resumo['reconhecidas']} cartas reconhecidas."
    if resumo["nao_encontradas"]:
        texto += f" {resumo['nao_encontradas']} linha(s) não encontrada(s): veja abaixo."
    messages.success(request, texto)
    for aviso in resumo["avisos"]:
        messages.warning(request, aviso)


@login_required
def decks(request):
    lista = list(
        Deck.objects.filter(dono=request.user)
        .select_related("comandante", "parceiro")
        .annotate(cartas=Sum("itens__quantidade"))
    )
    for deck in lista:
        _, comandantes = comandantes_do_deck(deck)
        deck.carta_comandante = comandantes[0] if comandantes else None
        deck.total = (deck.cartas or 0) + (2 if deck.parceiro_id else 1)
    return render(request, "partidas/decks.html", {"decks": lista})


def _deck_do_usuario(request, pk):
    return get_object_or_404(
        Deck.objects.select_related("comandante", "parceiro"), pk=pk, dono=request.user
    )


def _contexto_deck(deck):
    analise = analisar_deck(deck)
    return {
        "deck": deck,
        "analise": analise,
        "tem_cartas": bool(analise.cartas),
        "comandantes": analise.comandantes,
        "arte": analise.comandantes[0].arte if analise.comandantes and analise.comandantes[0].imagem else "",
    }


@login_required
def deck_detalhe(request, pk):
    deck = _deck_do_usuario(request, pk)
    contexto = _contexto_deck(deck)
    contexto.update(
        {"base_vazia": not Carta.objects.exists(), "exportacao": texto_exportacao(deck)}
    )
    return render(request, "partidas/deck_detalhe.html", contexto)


@login_required
@require_POST
def deck_cartas(request, pk):
    """Adiciona ou remove cartas. Responde JSON para a tela, ou volta para a página sem JavaScript."""
    deck = _deck_do_usuario(request, pk)
    # O botão manda "acao:id", ex.: "adicionar:123"
    acao, _, carta_id = request.POST.get("op", "").partition(":")
    carta = Carta.objects.filter(pk=carta_id or request.POST.get("carta") or None).first()
    acao = acao or request.POST.get("acao", "")
    if carta is None or acao not in {"adicionar", "remover", "excluir"}:
        ok, mensagem = False, "Carta não encontrada."
    else:
        ok, mensagem = alterar_carta(deck, carta, acao)

    if request.headers.get("X-Requested-With") != "fetch":
        (messages.success if ok else messages.warning)(request, mensagem)
        return redirect("deck_detalhe", pk=deck.pk)

    contexto = _contexto_deck(deck)
    partes = {
        nome: render_to_string(f"partidas/_deck_{nome}.html", contexto, request=request)
        for nome in ("cabecalho", "cartas", "analise")
    }
    return JsonResponse(
        {
            "ok": ok,
            "mensagem": mensagem,
            "html": partes,
            "exportacao": texto_exportacao(deck),
            "tem_cartas": contexto["tem_cartas"],
            "no_deck": {item.carta_id: item.quantidade for item in deck.itens.all()},
        }
    )


@login_required
def buscar_cartas(request):
    termo = chave_nome(request.GET.get("q", ""))
    if len(termo) < 2:
        return JsonResponse({"cartas": []})

    cartas = Carta.objects.filter(chave__contains=termo).exclude(legal_duel="not_legal")
    no_deck = {}
    deck = None
    if request.GET.get("deck"):
        deck = _deck_do_usuario(request, request.GET["deck"])
        no_deck = dict(deck.itens.values_list("carta_id", "quantidade"))
        _, comandantes = comandantes_do_deck(deck)
        identidade = {c for comandante in comandantes for c in comandante.identidade}
        if comandantes and request.GET.get("identidade") == "1":
            for cor in set("WUBRG") - identidade:
                cartas = cartas.exclude(identidade__contains=cor)

    cartas = cartas.annotate(
        comeca=Case(When(chave__startswith=termo, then=0), default=1, output_field=IntegerField())
    ).order_by("comeca", "nome")[:20]
    return JsonResponse(
        {
            "cartas": [
                {
                    "id": c.pk,
                    "nome": c.nome,
                    "custo": c.custo,
                    "tipo": c.tipo,
                    "imagem": c.imagem_pequena,
                    "banida": c.legal_duel == "banned",
                    "no_deck": no_deck.get(c.pk, 0),
                }
                for c in cartas
            ]
        }
    )


@login_required
def deck_editar(request, pk):
    deck = _deck_do_usuario(request, pk)
    form = DeckEditarForm(request.POST or None, instance=deck)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Deck atualizado.")
        return redirect("deck_detalhe", pk=deck.pk)
    return render(
        request,
        "partidas/deck_editar.html",
        {"form": form, "deck": deck, "comandantes": Comandante.objects.values_list("nome", flat=True)},
    )


@login_required
@require_POST
def deck_excluir(request, pk):
    deck = _deck_do_usuario(request, pk)
    if deck.partidas.exists() or deck.torneios.exists():
        messages.warning(
            request,
            "Esse deck tem partidas ou torneios registrados. Excluir apagaria esse histórico, então ele foi mantido.",
        )
        return redirect("deck_editar", pk=deck.pk)
    nome = str(deck)
    deck.delete()
    messages.success(request, f"Deck {nome} excluído.")
    return redirect("decks")


@login_required
def deck_lista(request, pk):
    deck = get_object_or_404(Deck, pk=pk, dono=request.user)
    form = DeckListaForm(request.POST or None, instance=deck)
    if request.method == "POST" and form.is_valid():
        deck = form.save()
        _avisar_lista(request, salvar_lista(deck, form.cleaned_data["lista"]))
        return redirect("deck_detalhe", pk=deck.pk)
    return render(
        request,
        "partidas/deck_lista_form.html",
        {"form": form, "deck": deck, "base_vazia": not Carta.objects.exists()},
    )


@login_required
def deck_novo(request):
    form = DeckForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        deck = form.save(commit=False)
        deck.dono = request.user
        deck.save()
        messages.success(request, f"Deck {deck} cadastrado.")
        if deck.lista.strip():
            _avisar_lista(request, salvar_lista(deck, deck.lista))
        proximo = request.GET.get("proximo", "")
        if url_has_allowed_host_and_scheme(proximo, allowed_hosts={request.get_host()}):
            return redirect(proximo)
        return redirect("deck_detalhe", pk=deck.pk)
    return render(
        request,
        "partidas/deck_form.html",
        {"form": form, "comandantes": Comandante.objects.values_list("nome", flat=True)},
    )


@login_required
def torneio_form(request, pk=None):
    torneio = get_object_or_404(Torneio, pk=pk, deck__dono=request.user) if pk else None
    if torneio is None and not Deck.objects.filter(dono=request.user).exists():
        messages.warning(request, "Cadastre seu deck antes de criar um torneio.")
        return _cadastrar_deck_e_voltar("torneio_novo")

    form = TorneioForm(request.POST or None, instance=torneio, usuario=request.user)
    if request.method == "POST" and form.is_valid():
        torneio = form.save()
        messages.success(request, "Torneio salvo.")
        return redirect("torneio_detalhe", pk=torneio.pk)
    return render(request, "partidas/torneio_form.html", {"form": form, "torneio": torneio})


@login_required
def torneio_detalhe(request, pk):
    torneio = get_object_or_404(
        Torneio.objects.select_related("deck__comandante", "deck__parceiro"),
        pk=pk,
        deck__dono=request.user,
    )
    partidas = _partidas_do_usuario(request.user).filter(torneio=torneio).order_by("rodada", "data")
    return render(
        request,
        "partidas/torneio_detalhe.html",
        {"torneio": torneio, "partidas": partidas, "proxima_rodada": _proxima_rodada(torneio)},
    )


@login_required
def partida_form(request, pk=None):
    partida = get_object_or_404(Partida, pk=pk, deck__dono=request.user) if pk else None

    initial = {}
    if partida is None:
        if not Deck.objects.filter(dono=request.user).exists():
            messages.warning(request, "Cadastre seu deck antes de registrar partidas.")
            return _cadastrar_deck_e_voltar("partida_nova")
        torneio = Torneio.objects.filter(
            pk=request.GET.get("torneio") or None, deck__dono=request.user
        ).first()
        if torneio:
            initial = {"torneio": torneio, "deck": torneio.deck, "rodada": _proxima_rodada(torneio)}
        else:
            ultima = Partida.objects.filter(deck__dono=request.user).first()
            deck = ultima.deck if ultima else Deck.objects.filter(dono=request.user).first()
            initial = {"deck": deck}

    form = PartidaForm(request.POST or None, instance=partida, initial=initial, usuario=request.user)
    formset = GameFormSet(request.POST or None, instance=partida or Partida(), prefix="games")

    if request.method == "POST" and form.is_valid() and formset.is_valid():
        jogados = [
            f
            for f in formset.forms
            if f not in formset.deleted_forms and (f.instance.pk or f.has_changed())
        ]
        resultado = form.cleaned_data["resultado"] or resultado_pelos_games(
            [f.cleaned_data["resultado"] for f in jogados]
        )
        if not resultado:
            form.add_error("resultado", "Escolha o resultado ou preencha pelo menos um game.")
        else:
            with transaction.atomic():
                partida = form.save(commit=False)
                partida.resultado = resultado
                partida.save()
                for f in formset.deleted_forms:
                    if f.instance.pk:
                        f.instance.delete()
                # Renumera na ordem da tela: game 1, 2, 3
                for numero, f in enumerate(jogados, start=1):
                    game = f.save(commit=False)
                    game.partida = partida
                    game.numero = numero
                    game.save()
            messages.success(request, f"Partida salva: {partida.get_resultado_display()} {partida.placar}")
            if partida.torneio_id:
                return redirect("torneio_detalhe", pk=partida.torneio_id)
            return redirect("dashboard")

    return render(
        request,
        "partidas/partida_form.html",
        {
            "form": form,
            "formset": formset,
            "partida": partida,
            "comandantes": Comandante.objects.values_list("nome", flat=True),
        },
    )


@login_required
@require_POST
def partida_excluir(request, pk):
    partida = get_object_or_404(Partida, pk=pk, deck__dono=request.user)
    torneio_id = partida.torneio_id
    partida.delete()
    messages.success(request, "Partida excluída.")
    if torneio_id:
        return redirect("torneio_detalhe", pk=torneio_id)
    return redirect("dashboard")


@login_required
def estatisticas(request):
    decks = Deck.objects.filter(dono=request.user).select_related("comandante", "parceiro")
    partidas = _partidas_do_usuario(request.user)
    deck = decks.filter(pk=request.GET.get("deck") or None).first()
    if deck:
        partidas = partidas.filter(deck=deck)
    contexto = calculo.calcular(partidas)
    contexto.update({"decks": decks, "deck_escolhido": deck})
    return render(request, "partidas/estatisticas.html", contexto)
