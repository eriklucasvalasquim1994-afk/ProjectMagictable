from django.urls import path

from . import views

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("estatisticas/", views.estatisticas, name="estatisticas"),
    path("decks/", views.decks, name="decks"),
    path("decks/novo/", views.deck_novo, name="deck_novo"),
    path("decks/<int:pk>/", views.deck_detalhe, name="deck_detalhe"),
    path("decks/<int:pk>/lista/", views.deck_lista, name="deck_lista"),
    path("decks/<int:pk>/cartas/", views.deck_cartas, name="deck_cartas"),
    path("decks/<int:pk>/editar/", views.deck_editar, name="deck_editar"),
    path("decks/<int:pk>/excluir/", views.deck_excluir, name="deck_excluir"),
    path("cartas/buscar/", views.buscar_cartas, name="buscar_cartas"),
    path("torneios/novo/", views.torneio_form, name="torneio_novo"),
    path("torneios/<int:pk>/", views.torneio_detalhe, name="torneio_detalhe"),
    path("torneios/<int:pk>/editar/", views.torneio_form, name="torneio_editar"),
    path("partidas/nova/", views.partida_form, name="partida_nova"),
    path("partidas/<int:pk>/", views.partida_form, name="partida_editar"),
    path("partidas/<int:pk>/excluir/", views.partida_excluir, name="partida_excluir"),
]
