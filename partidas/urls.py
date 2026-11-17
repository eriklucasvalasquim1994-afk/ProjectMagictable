from django.urls import path

from . import views

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("estatisticas/", views.estatisticas, name="estatisticas"),
    path("decks/novo/", views.deck_novo, name="deck_novo"),
    path("torneios/novo/", views.torneio_form, name="torneio_novo"),
    path("torneios/<int:pk>/", views.torneio_detalhe, name="torneio_detalhe"),
    path("torneios/<int:pk>/editar/", views.torneio_form, name="torneio_editar"),
    path("partidas/nova/", views.partida_form, name="partida_nova"),
    path("partidas/<int:pk>/", views.partida_form, name="partida_editar"),
    path("partidas/<int:pk>/excluir/", views.partida_excluir, name="partida_excluir"),
]
