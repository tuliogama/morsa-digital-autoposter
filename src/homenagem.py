"""
Publica no Instagram um carrossel avulso já montado (data/homenagem/pedido.json):
  {"id", "chave", "legenda", "slides": [caminhos no repo], "a_partir_de": ISO com fuso}
Roda no GitHub Actions (homenagem.yml). Não publica se já houver registro em
data/homenagem/<id>.json ou se um dos 30 últimos posts já citar "chave".
"""
import json
import logging
import os
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).parent.parent
PASTA = ROOT / "data" / "homenagem"
logger = logging.getLogger("homenagem")


def publicar(p: dict) -> None:
    from publishers.instagram import GRAPH_URL, _clean_caption, _post, _publish_container
    registro = PASTA / f"{p['id']}.json"
    if registro.exists():
        logger.info("já publicada; nada a fazer")
        return
    legenda = _clean_caption(p["legenda"])
    token, ig = os.environ["FB_ACCESS_TOKEN"], os.environ["IG_USER_ID"]

    def ler(path: str) -> dict:
        with urllib.request.urlopen(f"{GRAPH_URL}/{path}&access_token={token}", timeout=30) as r:
            return json.loads(r.read())

    espera = (datetime.fromisoformat(p["a_partir_de"]) - datetime.now(timezone.utc)).total_seconds()
    if espera > 0:
        logger.info(f"esperando {espera / 60:.0f} min")
        time.sleep(espera)
    for m in ler(f"{ig}/media?fields=caption,permalink&limit=30")["data"]:
        if p["chave"].lower() in (m.get("caption") or "").lower():
            raise SystemExit(f"o Instagram já tem um post sobre {p['chave']}: {m['permalink']}")

    base = f"https://raw.githubusercontent.com/{os.environ['GITHUB_REPOSITORY']}/{os.environ['GITHUB_SHA']}/"

    def filho(s: str) -> str:
        # a Meta às vezes demora a baixar a imagem (erro 2207003); aqui nada foi publicado, pode repetir
        for i in range(4):
            try:
                return _post(f"{GRAPH_URL}/{ig}/media", {"image_url": base + s, "is_carousel_item": "true",
                                                         "access_token": token}, timeout=60)["id"]
            except OSError:
                if i == 3:
                    raise
                time.sleep(10)

    filhos = [filho(s) for s in p["slides"]]
    pai = _post(f"{GRAPH_URL}/{ig}/media", {"media_type": "CAROUSEL", "children": ",".join(filhos),
                                          "caption": legenda, "access_token": token}, timeout=60)["id"]
    for _ in range(24):
        if ler(f"{pai}?fields=status_code").get("status_code") == "FINISHED":
            break
        time.sleep(5)
    media_id = _publish_container(ig, token, pai)
    dados = {"media_id": media_id, "publicado_em": datetime.now(timezone.utc).isoformat(), "legenda": legenda}
    registro.write_text(json.dumps(dados, ensure_ascii=False, indent=1))
    dados["permalink"] = ler(f"{media_id}?fields=permalink")["permalink"]
    registro.write_text(json.dumps(dados, ensure_ascii=False, indent=1))
    logger.info(f"publicado: {dados['permalink']}")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    sys.path.insert(0, str(Path(__file__).parent))
    publicar(json.loads((PASTA / "pedido.json").read_text()))
