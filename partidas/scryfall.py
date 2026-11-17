"""Consulta à API pública da Scryfall (https://scryfall.com/docs/api)."""

import json
import time
import urllib.error
import urllib.parse
import urllib.request

URL_BUSCA = "https://api.scryfall.com/cards/named"
# A Scryfall pede que todo cliente se identifique com User-Agent e Accept.
CABECALHOS = {"User-Agent": "CommanderTracker/0.1", "Accept": "application/json"}

ORDEM_CORES = "WUBRG"


def buscar_comandante(nome, timeout=5):
    """Busca uma carta lendária pelo nome aproximado.

    Devolve {"nome", "scryfall_id", "cores"} ou None se a carta não existir,
    o nome for ambíguo, a carta não for lendária ou a API não responder.
    """
    url = f"{URL_BUSCA}?{urllib.parse.urlencode({'fuzzy': nome})}"
    pedido = urllib.request.Request(url, headers=CABECALHOS)
    time.sleep(0.1)  # a Scryfall pede no máximo ~10 pedidos por segundo
    try:
        with urllib.request.urlopen(pedido, timeout=timeout) as resposta:
            carta = json.load(resposta)
    except (urllib.error.URLError, TimeoutError, ValueError):
        return None

    if "Legendary" not in carta.get("type_line", ""):
        return None

    identidade = carta.get("color_identity", [])
    return {
        "nome": carta["name"],
        "scryfall_id": carta["id"],
        "cores": "".join(c for c in ORDEM_CORES if c in identidade),
    }
