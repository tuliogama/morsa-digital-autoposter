"""
Reposta no Instagram um vídeo clássico do Morsa (data/classicos/pedido.json):
  {"id", "titulo", "video": caminho no repo, "legenda", "chave", "a_partir_de": ISO com fuso, "ate": ISO}
Roda no classicos.yml quando o pedido entra na branch. Não publica se um dos 30 últimos posts
já tiver a "chave" na legenda, nem depois de "ate" (vídeo de data fora do dia não sai).
Só Instagram: o registro no posts_log impede o repasse automático para TikTok, YouTube e Facebook.
"""
import json
import logging
import os
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")


def ler(url):
    with urllib.request.urlopen(url, timeout=30) as r:
        return json.loads(r.read())


def main():
    from posts_log import record_post
    from publishers.instagram import GRAPH_URL, publish_video_reel
    p = json.loads((ROOT / "data" / "classicos" / "pedido.json").read_text(encoding="utf-8"))
    token, ig = os.environ["FB_ACCESS_TOKEN"], os.environ["IG_USER_ID"]
    espera = (datetime.fromisoformat(p["a_partir_de"]) - datetime.now(timezone.utc)).total_seconds()
    if espera > 0:
        logging.info(f"esperando {espera / 60:.0f} min")
        time.sleep(espera)
    if datetime.now(timezone.utc) > datetime.fromisoformat(p["ate"]):
        raise SystemExit("passou da data do vídeo; nada publicado")
    for m in ler(f"{GRAPH_URL}/{ig}/media?fields=caption,permalink&limit=30&access_token={token}")["data"]:
        if p["chave"].lower() in (m.get("caption") or "").lower():
            raise SystemExit(f"já está no Instagram: {m['permalink']}")
    media_id = publish_video_reel(str(ROOT / p["video"]), p["legenda"])["id"]
    record_post(media_id, "instagram_reel", {"title": p["titulo"], "source": "clássico do Morsa", "url": ""}, p["legenda"])
    link = ler(f"{GRAPH_URL}/{media_id}?fields=permalink&access_token={token}")["permalink"]
    logging.info(f"publicado: {link}")


if __name__ == "__main__":
    main()
