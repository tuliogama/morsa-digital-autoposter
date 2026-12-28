"""Troca a capa da Página do Facebook do Morsa por media/capas/facebook.png.

Guarda a capa anterior em /tmp/capa (artefato do workflow) para poder voltar.
"""
import json
import os
import sys
from pathlib import Path

import requests

G = "https://graph.facebook.com/v21.0"
PAGE = os.environ["FB_PAGE_ID"]
TOKEN = os.environ["FB_ACCESS_TOKEN"]
ARTE = Path("media/capas/facebook.png")
SAIDA = Path("/tmp/capa")


def chamar(metodo: str, caminho: str, **kw) -> dict:
    r = requests.request(metodo, f"{G}/{caminho}", timeout=120,
                         headers={"Authorization": f"Bearer {TOKEN}"}, **kw)
    if not r.ok:
        sys.exit(f"Meta recusou {metodo} {caminho}: HTTP {r.status_code} {r.text[:600]}")
    return r.json()


def main() -> None:
    SAIDA.mkdir(parents=True, exist_ok=True)
    antes = chamar("GET", PAGE, params={"fields": "name,link,cover"})
    print("Página:", antes.get("name"), antes.get("link"))
    capa = antes.get("cover") or {}
    (SAIDA / "anterior.json").write_text(json.dumps(capa, indent=2))
    if capa.get("source"):
        (SAIDA / "anterior.jpg").write_bytes(requests.get(capa["source"], timeout=60).content)

    with ARTE.open("rb") as f:
        foto = chamar("POST", f"{PAGE}/photos", files={"source": f},
                      data={"published": "false", "no_story": "true"})
    chamar("POST", PAGE, data={"cover": foto["id"], "no_feed_story": "true"})

    nova = chamar("GET", PAGE, params={"fields": "cover"}).get("cover") or {}
    if nova.get("source"):
        (SAIDA / "nova.jpg").write_bytes(requests.get(nova["source"], timeout=60).content)
    print("Capa anterior:", capa.get("id"), "| nova:", nova.get("id"), "| enviada:", foto["id"])
    if not nova.get("id") or nova.get("id") == capa.get("id"):
        sys.exit("A capa não mudou.")


if __name__ == "__main__":
    main()
