import re

from django import template
from django.utils.html import format_html_join

register = template.Library()
SIMBOLO = re.compile(r"\{([^}]+)\}")


def _classe(simbolo):
    cores = [c for c in "WUBRG" if c in simbolo]
    if len(cores) == 1:
        return cores[0]
    if len(cores) > 1:
        return "hibrido"
    return "C" if simbolo == "C" else "generico"


@register.filter
def mana(custo):
    """Transforma "{2}{W}{B}" em bolinhas de mana."""
    simbolos = SIMBOLO.findall(custo or "")
    return format_html_join(
        "",
        '<span class="mana mana-{}" title="{{{}}}">{}</span>',
        ((_classe(s), s, s.replace("/P", "").replace("/", "")) for s in simbolos),
    )
