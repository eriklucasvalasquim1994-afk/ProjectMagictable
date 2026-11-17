from django import forms

from .models import Comandante, Deck, Game, Partida, Resultado, Torneio


class ComandanteField(forms.CharField):
    """Campo de texto que vira um Comandante.

    Nomes novos são conferidos na Scryfall: "krenko mob" é salvo como
    "Krenko, Mob Boss".
    """

    def __init__(self, **kwargs):
        kwargs.setdefault("max_length", 150)
        kwargs.setdefault(
            "widget",
            forms.TextInput(
                attrs={"list": "lista-comandantes", "autocomplete": "off", "data-scryfall": "1"}
            ),
        )
        super().__init__(**kwargs)

    def prepare_value(self, value):
        # Ao editar, o valor inicial é o id do comandante: mostra o nome
        if isinstance(value, int):
            comandante = Comandante.objects.filter(pk=value).first()
            return comandante.nome if comandante else ""
        if isinstance(value, Comandante):
            return value.nome
        return value

    def clean(self, value):
        nome = super().clean(value)
        if not nome:
            return None
        return Comandante.objects.obter_ou_criar(nome)


class FormBase(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault("label_suffix", "")
        super().__init__(*args, **kwargs)


class DeckForm(FormBase):
    comandante = ComandanteField(label="Comandante")
    parceiro = ComandanteField(
        label="Parceiro / background", required=False, help_text="Só se o deck tiver dois comandantes"
    )

    class Meta:
        model = Deck
        fields = ["comandante", "parceiro", "nome", "lista"]
        labels = {"nome": "Apelido do deck (opcional)", "lista": "Lista do deck (opcional)"}
        help_texts = {"lista": "Pode colar agora ou depois. Uma carta por linha, ex.: 1 Sol Ring"}
        widgets = {"lista": forms.Textarea(attrs={"rows": 6, "spellcheck": "false", "autocapitalize": "off"})}


class DeckEditarForm(DeckForm):
    class Meta(DeckForm.Meta):
        fields = ["nome", "comandante", "parceiro"]


class DeckListaForm(FormBase):
    class Meta:
        model = Deck
        fields = ["nome", "lista"]
        labels = {"nome": "Apelido do deck (opcional)", "lista": "Lista do deck"}
        help_texts = {
            "lista": "Cole a lista exportada do Moxfield, MTGGoldfish, Arena ou MTGO. "
            "Uma carta por linha, ex.: 1 Sol Ring"
        }
        widgets = {
            "lista": forms.Textarea(attrs={"rows": 16, "spellcheck": "false", "autocapitalize": "off"})
        }


class TorneioForm(FormBase):
    class Meta:
        model = Torneio
        fields = ["nome", "data", "local", "deck", "rodadas", "jogadores", "colocacao", "notas"]
        widgets = {
            "data": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "rodadas": forms.NumberInput(attrs={"inputmode": "numeric", "min": 1}),
            "jogadores": forms.NumberInput(attrs={"inputmode": "numeric", "min": 2}),
            "colocacao": forms.NumberInput(attrs={"inputmode": "numeric", "min": 1}),
            "notas": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, usuario, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["deck"].queryset = Deck.objects.filter(dono=usuario)
        self.fields["deck"].empty_label = None


class PartidaForm(FormBase):
    comandante_adversario = ComandanteField(label="Comandante do adversário")
    parceiro_adversario = ComandanteField(label="Parceiro do adversário", required=False)
    resultado = forms.ChoiceField(
        label="Resultado da partida",
        choices=Resultado.choices,
        required=False,
        widget=forms.RadioSelect,
        help_text="Se você preencher os games, pode deixar em branco: o app calcula.",
    )

    class Meta:
        model = Partida
        fields = [
            "torneio",
            "rodada",
            "deck",
            "data",
            "adversario",
            "comandante_adversario",
            "parceiro_adversario",
            "resultado",
            "melhor_decisao",
            "pior_decisao",
            "motivo_resultado",
        ]
        widgets = {
            "data": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
            "rodada": forms.NumberInput(attrs={"inputmode": "numeric", "min": 1}),
            "melhor_decisao": forms.Textarea(attrs={"rows": 2}),
            "pior_decisao": forms.Textarea(attrs={"rows": 2}),
            "motivo_resultado": forms.Textarea(attrs={"rows": 2}),
        }

    def __init__(self, *args, usuario, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["deck"].queryset = Deck.objects.filter(dono=usuario)
        self.fields["torneio"].queryset = Torneio.objects.filter(deck__dono=usuario)
        self.fields["torneio"].empty_label = "Nenhum (treino)"


class GameForm(FormBase):
    comecei_jogando = forms.TypedChoiceField(
        label="Comecei",
        choices=[("True", "Jogando (play)"), ("False", "Comprando (draw)")],
        coerce=lambda valor: valor == "True",
        empty_value=None,
        required=False,
        widget=forms.RadioSelect,
    )

    class Meta:
        model = Game
        fields = [
            "resultado",
            "comecei_jogando",
            "mulligans",
            "turno_meu_comandante",
            "turno_comandante_adversario",
            "turno_final",
            "como_terminou",
            "notas",
        ]
        labels = {
            "resultado": "Resultado do game",
            "turno_meu_comandante": "Turno do meu comandante",
            "turno_comandante_adversario": "Turno do comandante dele",
        }
        widgets = {
            "resultado": forms.RadioSelect,
            "mulligans": forms.NumberInput(attrs={"inputmode": "numeric", "min": 0}),
            "turno_meu_comandante": forms.NumberInput(attrs={"inputmode": "numeric", "min": 1}),
            "turno_comandante_adversario": forms.NumberInput(attrs={"inputmode": "numeric", "min": 1}),
            "turno_final": forms.NumberInput(attrs={"inputmode": "numeric", "min": 1}),
            "notas": forms.Textarea(attrs={"rows": 2}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["resultado"].choices = Resultado.choices
        self.fields["como_terminou"].choices = [("", "Não anotado")] + Game.ComoTerminou.choices
        self.fields["turno_meu_comandante"].help_text = ""

    def has_changed(self):
        # O play/draw dos games 2 e 3 é sugerido automaticamente pela tela.
        # Um game novo só conta se o jogador preencheu mais alguma coisa.
        if self.instance.pk:
            return super().has_changed()
        return bool(set(self.changed_data) - {"comecei_jogando"})


GameFormSet = forms.inlineformset_factory(
    Partida,
    Game,
    form=GameForm,
    extra=3,
    max_num=3,
    validate_max=True,
    can_delete=True,
    can_delete_extra=False,
)
