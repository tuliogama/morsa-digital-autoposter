"""
Reels de teste do Instagram com o acervo de 2025 (aprovado pelo Tulio em 01/12/2026:
"começa hoje... importante errar rápido e acertar rápido").

O reel de teste vai só para quem NÃO segue o Morsa, não aparece no perfil nem no feed de
quem segue. É a alavanca para o gargalo do diagnóstico de 01/12: em 28 dias só 5,3 mil
contas de fora viram a conta. Fonte: os vídeos do acervo já ampliados para 1080x1920 na
Release `zernio-retro` (data/zernio_retro.json), primeiro os que mais rendem agora no
TikTok/YouTube, depois pelas views no Instagram em 2025. Graduação MANUAL: nada vai para os
seguidores sem decisão nossa.

  python3 src/trial_reels.py due       # publica se há horário vencido (o tick do Mac chama)
  python3 src/trial_reels.py publish   # publica o próximo agora
  python3 src/trial_reels.py report    # alcance, envios e seguidores de cada teste
"""
import json
import logging
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

ROOT = Path(__file__).parent.parent
STATE = ROOT / "data" / "trial_reels.json"
RETRO = ROOT / "data" / "zernio_retro.json"
BRT = timezone(timedelta(hours=-3))
GRAPH = "https://graph.facebook.com/v22.0"
# 2 por dia para aprender rápido; fora do reel das 11h e do horário do feed.
SLOTS = os.environ.get("TRIAL_SLOTS", "08:00,20:00").split(",")

logger = logging.getLogger("trial_reels")


def _load() -> list[dict]:
    return json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else []


def _save(items: list[dict]):
    STATE.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")


def trial_ids() -> set[str]:
    """ids no Instagram dos reels de teste (o reel_queue ignora no intervalo entre reels)."""
    return {t["media_id"] for t in _load() if t.get("media_id")}


def _get(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=30) as r:
        return json.loads(r.read())


def _zernio_views() -> dict[str, int]:
    """Views somadas no TikTok e no YouTube por id do acervo, para escolher o próximo."""
    from publishers.tiktok import _api
    by_post = {}
    for pl in ("tiktok", "youtube"):
        try:
            for p in _api("GET", f"/analytics?platform={pl}&limit=100").get("posts", []):
                by_post[p.get("latePostId") or p["_id"]] = (p.get("analytics") or {}).get("views") or 0
        except Exception as e:
            logger.warning(f"sem analytics da Zernio ({pl}): {str(e)[:80]}")
    out = {}
    for i in json.loads(RETRO.read_text(encoding="utf-8")):
        out[i["ig_id"]] = sum(by_post.get((i.get(pl) or {}).get("id"), 0) for pl in ("tiktok", "youtube"))
    return out


def _next_item() -> dict | None:
    done = {t["ig_id"] for t in _load()}
    retro = [i for i in json.loads(RETRO.read_text(encoding="utf-8"))
             if i.get("asset_url") and i["ig_id"] not in done
             and (not i.get("skip") or str(i.get("skip")).startswith("reservado"))
             and "Natal" not in str(i.get("skip"))]
    if not retro:
        return None
    zv = _zernio_views()
    # o que já provou fora do Instagram esta semana vem primeiro; depois, o maior de 2025
    retro.sort(key=lambda i: (-zv.get(i["ig_id"], 0), -i.get("views_ig", 0)))
    return retro[0]


def publish() -> dict:
    from publishers.instagram import _clean_caption, _post, _publish_container
    item = _next_item()
    if not item:
        raise RuntimeError("acervo sem vídeo para reel de teste")
    ig, tok = os.environ["IG_USER_ID"], os.environ["FB_ACCESS_TOKEN"]
    cid = _post(f"{GRAPH}/{ig}/media", {
        "media_type": "REELS", "video_url": item["asset_url"],
        "caption": _clean_caption(item["caption"]),
        "trial_params": json.dumps({"graduation_strategy": "MANUAL"}),
        "access_token": tok,
    })["id"]
    for _ in range(30):
        time.sleep(10)
        code = _get(f"{GRAPH}/{cid}?fields=status_code,status&access_token={tok}").get("status_code")
        if code == "FINISHED":
            break
        if code == "ERROR":
            raise RuntimeError(f"Instagram recusou o vídeo {item['ig_id']}")
    media_id = _publish_container(ig, tok, cid)
    rec = {"ig_id": item["ig_id"], "media_id": media_id, "posted_at": datetime.now(BRT).isoformat(timespec="minutes"),
           "title": item.get("title") or item["caption"].split("\n")[0][:80], "views_ig_2025": item.get("views_ig")}
    items = _load()
    items.append(rec)
    _save(items)
    logger.info(f"reel de teste publicado: {media_id} · {rec['title']}")
    return rec


def is_due(now: datetime = None) -> bool:
    # 01/12/2026: o 1º teste ficou 10 h com zero view. Pausado até saber se a conta
    # está fora das recomendações (Status da conta) ou se o vídeo repetido foi barrado.
    if (ROOT / "data" / "trial_reels_off").exists():
        return False
    now = now or datetime.now(BRT)
    today = [t for t in _load() if t["posted_at"][:10] == now.date().isoformat()]
    passed = [s for s in SLOTS if now.strftime("%H:%M") >= s]
    return len(today) < len(passed)


def _commit():
    """A fila no GitHub precisa saber quais reels são de teste (intervalo entre reels)."""
    cmds = [["git", "add", "-f", str(STATE)],
            ["git", "commit", "-q", "-m", "chore: reel de teste publicado [skip ci]"],
            ["git", "-c", "credential.helper=", "-c", "credential.helper=!gh auth git-credential",
             "pull", "-q", "--rebase", "--autostash", "origin", "main"],
            ["git", "-c", "credential.helper=", "-c", "credential.helper=!gh auth git-credential",
             "push", "-q", "origin", "main"]]
    for c in cmds:
        subprocess.run(c, cwd=ROOT, capture_output=True)


def report() -> str:
    tok = os.environ["FB_ACCESS_TOKEN"]
    lines = ["| Publicado | Vídeo | Views | Alcance | Envios | Seguidores |", "|---|---|---|---|---|---|"]
    for t in _load():
        try:
            d = _get(f"{GRAPH}/{t['media_id']}/insights?metric=views,reach,shares,follows&access_token={tok}")
        except urllib.error.HTTPError:
            d = _get(f"{GRAPH}/{t['media_id']}/insights?metric=views,reach,shares&access_token={tok}")
        v = {x["name"]: x["values"][0]["value"] for x in d.get("data", [])}
        lines.append(f"| {t['posted_at'][5:16].replace('T', ' ')} | {t['title'][:50]} | {v.get('views', '-')} | "
                     f"{v.get('reach', '-')} | {v.get('shares', '-')} | {v.get('follows', '-')} |")
    return "\n".join(lines)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    cmd = sys.argv[1] if len(sys.argv) > 1 else "report"
    if cmd == "due":
        lock = Path(tempfile.gettempdir()) / "morsa_trial.lock"
        if (lock.exists() and time.time() - lock.stat().st_mtime < 900) or not is_due():
            return
        lock.touch()
        try:
            print(publish())
            _commit()
        finally:
            lock.unlink(missing_ok=True)
    elif cmd == "publish":
        print(publish())
        _commit()
    else:
        print(report())


if __name__ == "__main__":
    main()
