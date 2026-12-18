"""
Fila de posts de releases das distribuidoras (pedido do Tulio, 18/12/2026).

Os releases de filmes e séries que chegam no e-mail viram post no feed, com o @ da
distribuidora na legenda e marcado na foto (user_tags), para gerar relacionamento.
Cada item de data/release_queue.json é aprovado pelo Tulio antes de entrar na fila.

Uso:
  python src/release_queue.py prepare   # monta a capa de quem ainda não tem e sobe a imagem
  python src/release_queue.py due       # só stdlib: release_due=true se algum venceu
  python src/release_queue.py publish   # publica o primeiro item vencido
  python src/release_queue.py next      # segundos até o próximo item (usado pelo loop)

O cron do GitHub atrasa horas (o watchdog de 15 min rodou 3 vezes em 18/12), então o
workflow tem o modo "loop": fica de pé esperando cada horário e publica na hora.
Antes de bater o limite de 6 h do job, dispara a si mesmo de novo se ainda houver item.

Esses posts não contam como post de feed no src/slot_gate.py (ele ignora os media_id
publicados daqui), para não tirar o lugar dos posts normais das 9h e 16h.
"""
import base64
import json
import logging
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).parent.parent
QUEUE = ROOT / "data" / "release_queue.json"
BRT = timezone(timedelta(hours=-3))
GRAPH_URL = "https://graph.facebook.com/v19.0"
# Passou disto do horário marcado e ainda não saiu: não publica mais (vira "late"),
# para nunca soltar post de release de madrugada por atraso do GitHub.
MAX_LATE_MIN = int(os.environ.get("RELEASE_MAX_LATE_MIN", "150"))

logger = logging.getLogger("morsa.release_queue")


def load() -> list:
    return json.loads(QUEUE.read_text()) if QUEUE.exists() else []


def save(items: list) -> None:
    QUEUE.write_text(json.dumps(items, ensure_ascii=False, indent=2) + "\n")


def published_ids() -> set:
    return {i["media_id"] for i in load() if i.get("media_id")}


def _when(item: dict) -> datetime:
    return datetime.fromisoformat(item["scheduled_at"].replace("Z", "+00:00"))


def due_items(items: list, now: datetime) -> list:
    out = []
    for it in items:
        if it.get("status") not in ("pending", "ready"):
            continue
        late = (now - _when(it)).total_seconds() / 60
        if 0 <= late <= MAX_LATE_MIN:
            out.append(it)
    return sorted(out, key=_when)


def cmd_due() -> int:
    now = datetime.now(timezone.utc)
    due = due_items(load(), now)
    print(f"{now.astimezone(BRT):%H:%M} BRT | releases vencidos: {[i['id'] for i in due]}")
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a") as f:
            f.write(f"release_due={'true' if due else 'false'}\n")
    return 0


def cmd_next() -> int:
    """Segundos até o próximo item pendente (0 se já venceu), ou 'none'."""
    now = datetime.now(timezone.utc)
    waits = [max(0, int((_when(i) - now).total_seconds())) for i in load()
             if i.get("status") in ("pending", "ready")
             and (now - _when(i)).total_seconds() / 60 <= MAX_LATE_MIN]
    print(min(waits) if waits else "none")
    return 0


# ── imagem ────────────────────────────────────────────────────────────────

def _upload(image_bytes: bytes, name: str) -> str:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN", "")
    repo = os.environ.get("GITHUB_REPOSITORY", "tuliogama/morsa-digital-autoposter")
    path = f"images/release_{name}_{int(time.time())}.jpg"
    body = json.dumps({"message": f"img: {path} [skip ci]",
                       "content": base64.b64encode(image_bytes).decode()}).encode()
    req = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/contents/{path}", data=body, method="PUT",
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                 "Content-Type": "application/json", "User-Agent": "morsa-bot"})
    with urllib.request.urlopen(req, timeout=60) as r:
        json.loads(r.read())
    return f"https://raw.githubusercontent.com/{repo}/main/{path}"


def _trim_bars(img):
    """Tira faixas pretas de letterbox (thumbnail de trailer costuma vir com elas)."""
    g = img.convert("L")
    w, h = g.size
    def dark(y):
        row = g.crop((0, y, w, y + 1)).resize((64, 1))
        return max(row.getdata()) < 24
    top, bot = 0, h - 1
    while top < h // 4 and dark(top):
        top += 1
    while bot > h * 3 // 4 and dark(bot):
        bot -= 1
    return img.crop((0, top, w, bot + 1)) if (top or bot < h - 1) else img


def build_image(item: dict) -> bytes:
    import io
    sys.path.insert(0, str(Path(__file__).parent))
    from image_generator import (POST_W, POST_H, _fetch_image_bytes, _load_image_from_bytes,
                                 _resize_crop_center, _cover_art)
    for url in item["image_sources"]:
        data = _fetch_image_bytes(url)
        img = _load_image_from_bytes(data) if data else None
        if img is None or img.width < 500:
            logger.info(f"{item['id']}: imagem descartada {url[:80]}")
            continue
        logger.info(f"{item['id']}: usando {url[:80]} ({img.width}x{img.height})")
        if os.environ.get("RELEASE_SAVE_SRC") == "1":
            raw = io.BytesIO()
            img.convert("RGB").save(raw, "JPEG", quality=90)
            logger.info(f"{item['id']}: fonte {_upload(raw.getvalue(), 'src_' + item['id'])}")
        img = _trim_bars(img)
        if item.get("crop"):  # recorte manual em frações [esq, topo, dir, base]
            l, t, r, b = item["crop"]
            img = img.crop((int(l * img.width), int(t * img.height),
                            int(r * img.width), int(b * img.height)))
        art = _cover_art(_resize_crop_center(img, POST_W, POST_H), item["cover_headline"],
                         kicker=item.get("kicker", "CINEMA"))
        buf = io.BytesIO()
        art.convert("RGB").save(buf, "JPEG", quality=92)
        return buf.getvalue()
    raise RuntimeError(f"{item['id']}: nenhuma imagem do release pôde ser baixada")


def cmd_prepare(force: bool = False, only: list = None) -> int:
    items = load()
    for it in items:
        if only and it["id"] not in only:
            continue
        if it.get("status") == "published" or (it.get("image_url") and not force):
            continue
        try:
            it["image_url"] = _upload(build_image(it), it["id"])
            it["status"] = "ready"
            logger.info(f"{it['id']}: capa pronta {it['image_url']}")
        except Exception as e:
            logger.error(f"{it['id']}: falhou ao montar capa: {e}")
    save(items)
    return 0


# ── publicação ────────────────────────────────────────────────────────────

def _graph_get(path: str, token: str) -> dict:
    sep = "&" if "?" in path else "?"
    with urllib.request.urlopen(f"{GRAPH_URL}/{path}{sep}access_token={token}", timeout=20) as r:
        return json.loads(r.read())


def publish_item(it: dict) -> None:
    sys.path.insert(0, str(Path(__file__).parent))
    from publishers.instagram import _post, _clean_caption, _publish_container
    token, ig = os.environ["FB_ACCESS_TOKEN"], os.environ["IG_USER_ID"]
    if not it.get("image_url"):
        it["image_url"] = _upload(build_image(it), it["id"])
    params = {"image_url": it["image_url"], "caption": _clean_caption(it["caption"]),
              "access_token": token}
    tags = [{"username": u.lstrip("@"), "x": 0.5, "y": 0.42} for u in it.get("tag_users", [])]
    container = None
    if tags:
        try:
            container = _post(f"{GRAPH_URL}/{ig}/media",
                              {**params, "user_tags": json.dumps(tags)})["id"]
        except Exception as e:
            # Conta inexistente ou que não aceita marcação: sai só com o @ na legenda.
            logger.warning(f"{it['id']}: Meta recusou a marcação na foto ({e}); vai sem ela")
            it["tag_error"] = str(e)[:200]
    if container is None:
        container = _post(f"{GRAPH_URL}/{ig}/media", params)["id"]
    for _ in range(10):
        st = _graph_get(f"{container}?fields=status_code", token).get("status_code")
        if st == "FINISHED":
            break
        time.sleep(5)
    media_id = _publish_container(ig, token, container)
    it["media_id"] = media_id
    it["status"] = "published"
    it["published_at"] = datetime.now(timezone.utc).isoformat()
    try:
        it["permalink"] = _graph_get(f"{media_id}?fields=permalink", token).get("permalink")
    except Exception:
        pass
    try:
        from posts_log import record_post
        record_post(media_id, "instagram", {"title": it["title"], "source": it.get("distributor", ""),
                                            "url": it.get("permalink", "")},
                    it["caption"], it["image_url"])
    except Exception as e:
        logger.warning(f"posts_log: {e}")
    logger.info(f"{it['id']}: publicado {it.get('permalink') or media_id}")


def cmd_publish() -> int:
    items = load()
    now = datetime.now(timezone.utc)
    for it in items:  # vencidos há demais: marca e não publica
        if it.get("status") in ("pending", "ready") and (now - _when(it)).total_seconds() / 60 > MAX_LATE_MIN:
            it["status"] = "late"
    due = due_items(items, now)
    if due:
        try:
            publish_item(due[0])
        except Exception as e:
            due[0]["status"] = "failed"
            due[0]["error"] = str(e)[:300]
            save(items)
            raise
    save(items)
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    cmd = sys.argv[1] if len(sys.argv) > 1 else "due"
    sys.exit({"due": cmd_due, "prepare": lambda: cmd_prepare("--force" in sys.argv,
                                             [a for a in sys.argv[2:] if not a.startswith("--")]),
              "publish": cmd_publish, "next": cmd_next}[cmd]())
