"""Publica os carrosséis de Natal aprovados pelo Tulio (24/12/2026) no Instagram.

  python scripts/natal_publish.py check   # confere imagens e legendas, sem publicar
  python scripts/natal_publish.py loop    # espera cada horário e publica

Quem já saiu é descoberto lendo as legendas do próprio Instagram, então rodar de
novo (job reiniciado ou novo loop) não duplica post.
"""
import json
import os
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from publishers.instagram import GRAPH_URL, _clean_caption, _post, _publish_container  # noqa: E402

FILA = json.loads((ROOT / "data" / "natal_carrosseis.json").read_text())
RAW = (f"https://raw.githubusercontent.com/{os.environ.get('GITHUB_REPOSITORY', '')}/"
       f"{os.environ.get('GITHUB_SHA', '')}/media/natal")
MAX_LATE_S = 90 * 60
BUDGET_S = 300 * 60


def get(path: str) -> dict:
    sep = "&" if "?" in path else "?"
    url = f"{GRAPH_URL}/{path}{sep}access_token={os.environ['FB_ACCESS_TOKEN']}"
    with urllib.request.urlopen(url, timeout=30) as r:
        return json.loads(r.read())


def key(caption: str) -> str:
    return caption.strip().split("\n")[0].strip()


def published() -> dict:
    data = get(f"{os.environ['IG_USER_ID']}/media?fields=caption,permalink&limit=40")["data"]
    return {key(m.get("caption") or ""): m["permalink"] for m in data}


def slides(item: dict) -> list:
    return [f"{RAW}/{item['id']}/{p.name}"
            for p in sorted((ROOT / "media" / "natal" / item["id"]).glob("*.jpg"))]


def wait_ready(container: str) -> None:
    for _ in range(24):
        status = get(f"{container}?fields=status_code").get("status_code")
        if status == "FINISHED":
            return
        if status in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"container {container}: {status}")
        time.sleep(5)
    raise RuntimeError(f"container {container} não ficou pronto")


def publish(item: dict) -> None:
    ig, token = os.environ["IG_USER_ID"], os.environ["FB_ACCESS_TOKEN"]
    children = [_post(f"{GRAPH_URL}/{ig}/media", {
        "image_url": url, "is_carousel_item": "true", "access_token": token}, timeout=60)["id"]
        for url in slides(item)]
    for child in children:
        wait_ready(child)
    parent = _post(f"{GRAPH_URL}/{ig}/media", {
        "media_type": "CAROUSEL", "children": ",".join(children),
        "caption": _clean_caption(item["caption"]), "access_token": token}, timeout=60)["id"]
    wait_ready(parent)
    media_id = _publish_container(ig, token, parent)
    print(f"PUBLICADO {item['id']} {get(media_id + '?fields=permalink')['permalink']}", flush=True)


def check() -> None:
    done = published()
    for item in FILA:
        caption = _clean_caption(item["caption"])
        assert key(caption) == key(item["caption"]), f"{item['id']}: 1ª linha mudou"
        urls = slides(item)
        assert 2 <= len(urls) <= 10, item["id"]
        for url in urls:
            with urllib.request.urlopen(url, timeout=30) as r:
                assert r.headers["Content-Type"] == "image/jpeg", url
        print(f"OK {item['id']} {item['when']} {len(urls)} slides "
              f"{done.get(key(caption), 'a publicar')}", flush=True)


def loop() -> None:
    start = time.time()
    for item in FILA:
        due = datetime.fromisoformat(item["when"]).timestamp()
        if due - start > BUDGET_S:
            time.sleep(max(0, start + BUDGET_S - time.time()))
            with open(os.environ["GITHUB_OUTPUT"], "a") as f:
                f.write("again=true\n")
            return
        if time.time() - due > MAX_LATE_S:
            print(f"passou do horário ou já saiu: {item['id']}", flush=True)
            continue
        time.sleep(max(0, due - time.time()))
        for attempt in range(3):
            try:
                if key(item["caption"]) in published():
                    print(f"já está no ar: {item['id']}", flush=True)
                else:
                    publish(item)
                break
            except Exception as e:
                print(f"FALHOU {item['id']} tentativa {attempt + 1}: {e}", flush=True)
                time.sleep(90)


if __name__ == "__main__":
    print(datetime.now(timezone.utc).isoformat(), flush=True)
    check()
    if sys.argv[1:] == ["loop"]:
        loop()
