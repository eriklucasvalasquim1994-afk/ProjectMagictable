"""Conversão das cartas do arquivo em massa (bulk data) da Scryfall."""

import gzip
import json
import shutil
import tempfile
import urllib.request

from .models import CORES, Carta, chave_nome

URL_BULK = "https://api.scryfall.com/bulk-data"
CABECALHOS = {"User-Agent": "CommanderTracker/0.1", "Accept": "application/json"}
CAMPOS_ATUALIZADOS = [
    "nome", "chave", "custo", "valor_mana", "tipo", "texto", "identidade", "produz", "legal_duel", "imagem",
]


def _cores(lista):
    return "".join(c for c in CORES if c in (lista or []))


def converter(dados):
    """Transforma uma carta da Scryfall nos campos do modelo Carta.

    Devolve None para o que não é carta jogável (tokens, cartas de arte,
    planos, emblemas...): tudo que não é legal em nenhum formato.
    """
    legalidades = dados.get("legalities", {})
    if all(valor == "not_legal" for valor in legalidades.values()):
        return None

    faces = dados.get("card_faces") or []
    frente = faces[0] if faces else dados
    custo = dados.get("mana_cost") or frente.get("mana_cost") or ""
    # Cartas de duas faces: o custo que vale é o da face da frente
    if faces and dados.get("layout") in {"transform", "modal_dfc", "flip", "adventure", "meld", "prepare"}:
        custo = frente.get("mana_cost") or ""

    imagens = dados.get("image_uris") or frente.get("image_uris") or {}
    texto = dados.get("oracle_text")
    if texto is None:
        texto = "\n//\n".join(face.get("oracle_text", "") for face in faces)

    produz = dados.get("produced_mana") or []
    return {
        "oracle_id": dados["oracle_id"],
        "nome": dados["name"],
        "chave": chave_nome(dados["name"]),
        "custo": custo,
        "valor_mana": dados.get("cmc") or 0,
        "tipo": frente.get("type_line") or dados.get("type_line", ""),
        "texto": texto,
        "identidade": _cores(dados.get("color_identity")),
        "produz": _cores(produz) + ("C" if "C" in produz else ""),
        "legal_duel": legalidades.get("duel", "not_legal"),
        "imagem": imagens.get("normal", ""),
    }


def ler_arquivo(caminho):
    """Lê o arquivo .jsonl.gz carta a carta, sem carregar tudo na memória."""
    with gzip.open(caminho, "rt", encoding="utf-8") as arquivo:
        for linha in arquivo:
            linha = linha.strip()
            if linha:
                yield json.loads(linha)


def gravar(cartas_scryfall, tamanho_lote=2000):
    """Insere ou atualiza as cartas. Devolve quantas foram gravadas."""
    total = 0
    lote = []
    for dados in cartas_scryfall:
        campos = converter(dados)
        if campos is None:
            continue
        lote.append(Carta(**campos))
        if len(lote) >= tamanho_lote:
            total += _gravar_lote(lote)
            lote = []
    if lote:
        total += _gravar_lote(lote)
    return total


def _gravar_lote(lote):
    Carta.objects.bulk_create(
        lote, update_conflicts=True, unique_fields=["oracle_id"], update_fields=CAMPOS_ATUALIZADOS
    )
    return len(lote)


def baixar_oracle_cards(destino_dir=None):
    """Baixa o arquivo "Oracle Cards" (uma entrada por carta) e devolve o caminho local."""
    pedido = urllib.request.Request(URL_BULK, headers=CABECALHOS)
    with urllib.request.urlopen(pedido, timeout=30) as resposta:
        arquivos = json.load(resposta)["data"]
    oracle = next(a for a in arquivos if a["type"] == "oracle_cards")

    destino = tempfile.NamedTemporaryFile(
        suffix=".jsonl.gz", dir=destino_dir, delete=False
    )
    pedido = urllib.request.Request(oracle["jsonl_download_uri"], headers=CABECALHOS)
    with urllib.request.urlopen(pedido, timeout=120) as resposta, destino:
        shutil.copyfileobj(resposta, destino)
    return destino.name
