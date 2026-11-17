from django.contrib import admin, messages
from django.db.models import Q

from . import scryfall
from .models import Comandante, Deck, Game, Partida, Torneio


@admin.register(Comandante)
class ComandanteAdmin(admin.ModelAdmin):
    list_display = ("nome", "cores", "verificado")
    search_fields = ("nome",)

    @admin.display(boolean=True, description="Scryfall")
    def verificado(self, obj):
        return obj.scryfall_id is not None

    def save_model(self, request, obj, form, change):
        # Troca o nome digitado pelo nome oficial da carta, se a Scryfall achar.
        if not obj.scryfall_id:
            carta = scryfall.buscar_comandante(obj.nome)
            if carta:
                conflito = (
                    Comandante.objects.exclude(pk=obj.pk)
                    .filter(Q(scryfall_id=carta["scryfall_id"]) | Q(nome__iexact=carta["nome"]))
                    .first()
                )
                if conflito:
                    messages.warning(request, f'"{carta["nome"]}" já está cadastrado.')
                else:
                    obj.nome, obj.scryfall_id, obj.cores = (
                        carta["nome"],
                        carta["scryfall_id"],
                        carta["cores"],
                    )
            else:
                messages.warning(
                    request, f'A Scryfall não encontrou "{obj.nome}". O nome ficou como foi digitado.'
                )
        super().save_model(request, obj, form, change)


@admin.register(Deck)
class DeckAdmin(admin.ModelAdmin):
    list_display = ("__str__", "comandante", "parceiro", "dono")
    autocomplete_fields = ("comandante", "parceiro")
    exclude = ("dono",)

    def save_model(self, request, obj, form, change):
        if not change:
            obj.dono = request.user
        super().save_model(request, obj, form, change)


class PartidaDoTorneioInline(admin.TabularInline):
    model = Partida
    fields = ("rodada", "comandante_adversario", "resultado", "placar")
    readonly_fields = fields
    extra = 0
    can_delete = False
    show_change_link = True

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Torneio)
class TorneioAdmin(admin.ModelAdmin):
    list_display = ("nome", "data", "deck", "campanha", "colocacao", "jogadores")
    list_filter = ("deck",)
    search_fields = ("nome", "local")
    inlines = [PartidaDoTorneioInline]

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related("partidas")

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "deck":
            kwargs["queryset"] = Deck.objects.filter(dono=request.user)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


class GameInline(admin.TabularInline):
    model = Game
    extra = 3
    max_num = 3
    fields = (
        "numero",
        "comecei_jogando",
        "mulligans",
        "resultado",
        "turno_meu_comandante",
        "turno_comandante_adversario",
        "turno_final",
        "como_terminou",
        "notas",
    )


@admin.register(Partida)
class PartidaAdmin(admin.ModelAdmin):
    list_display = ("data", "deck", "comandante_adversario", "resultado", "placar", "torneio", "rodada")
    list_filter = ("resultado", "torneio", "deck")
    autocomplete_fields = ("comandante_adversario", "parceiro_adversario")
    inlines = [GameInline]
    fieldsets = (
        (None, {"fields": ("torneio", "rodada", "deck", "data")}),
        ("Adversário", {"fields": ("adversario", "comandante_adversario", "parceiro_adversario")}),
        ("Resultado", {"fields": ("resultado",)}),
        (
            "Reflexão",
            {"fields": ("melhor_decisao", "pior_decisao", "motivo_resultado")},
        ),
    )

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .select_related("deck__comandante", "deck__parceiro", "comandante_adversario", "torneio")
            .prefetch_related("games")
        )

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == "deck":
            kwargs["queryset"] = Deck.objects.filter(dono=request.user)
        elif db_field.name == "torneio":
            kwargs["queryset"] = Torneio.objects.filter(deck__dono=request.user)
        return super().formfield_for_foreignkey(db_field, request, **kwargs)
