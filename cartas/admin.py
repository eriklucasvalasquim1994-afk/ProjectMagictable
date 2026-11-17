from django.contrib import admin

from .models import Carta


@admin.register(Carta)
class CartaAdmin(admin.ModelAdmin):
    list_display = ("nome", "custo", "tipo", "identidade", "legal_duel")
    list_filter = ("legal_duel",)
    search_fields = ("nome", "chave")
