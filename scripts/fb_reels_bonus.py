"""
Reels agendados na Página do Facebook do Morsa a partir da fila parada do TikTok.
Criado em 10/12/2026 para o bônus do Facebook (30 reels de 10 s ou mais de 6 a 12/12).
Uso: python3 scripts/fb_reels_bonus.py "2026-12-10 12:00" ["2026-12-10 14:00" ...]  [--dry]
Cada horário (Brasília) recebe um vídeo; a Meta publica sozinha (video_state=SCHEDULED).
"""
import json, os, sys, time, urllib.request, urllib.parse, urllib.error
from datetime import datetime, timezone, timedelta
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import reel_queue as rq
from editorial_guard import hard_block   # linha editorial: nada de sexo, crime, ódio

BRT = timezone(timedelta(hours=-3))
G = "https://graph.facebook.com/v21.0"
TOKEN, PAGE = os.environ["FB_ACCESS_TOKEN"], os.environ["FB_PAGE_ID"]
LOG = os.path.join(os.path.dirname(__file__), "..", "data", "fb_reels_bonus.json")


def post(url, params=None, headers=None):
    data = urllib.parse.urlencode(params or {}).encode()
    req = urllib.request.Request(url, data=data, method="POST", headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(e.read().decode()[:400])


def pick(n, used):
    rq.use_stream("tiktok")
    q = rq.load_queue()
    free = [i for i in q if not i.get("posted") and not i.get("tiktok_id") and i.get("asset_url")
            and i.get("theme") not in ("halloween",) and i["video_id"] not in used
            and not hard_block(i["title"], i.get("description", "")[:300])]
    free.sort(key=lambda i: (not i.get("caption"), i.get("plan_order", 0)))
    ok = []
    for i in free:                      # arquivo apagado da Release (404) fica de fora
        try:
            urllib.request.urlopen(urllib.request.Request(i["asset_url"], method="HEAD"), timeout=30)
            ok.append(i)
        except Exception:
            continue
        if len(ok) == n:
            break
    return q, ok


def main():
    dry = "--dry" in sys.argv
    slots = [a for a in sys.argv[1:] if not a.startswith("--")]
    log = json.load(open(LOG)) if os.path.exists(LOG) else []
    used = {x["video_id"] for x in log}
    q, items = pick(len(slots), used)
    for when, item in zip(slots, items):
        ts = int(datetime.strptime(when, "%Y-%m-%d %H:%M").replace(tzinfo=BRT).timestamp())
        caption = item.get("caption") or rq._caption(item)
        print(f"{when} | {item['channel']}: {item['title'][:60]}")
        if dry:
            print("   ", caption[:160].replace("\n", " "))
            continue
        start = post(f"{G}/{PAGE}/video_reels", {"upload_phase": "start", "access_token": TOKEN})
        vid = start["video_id"]
        post(start["upload_url"], headers={"Authorization": f"OAuth {TOKEN}", "file_url": item["asset_url"]})
        fin = post(f"{G}/{PAGE}/video_reels", {"upload_phase": "finish", "video_id": vid, "access_token": TOKEN,
                                               "video_state": "SCHEDULED", "scheduled_publish_time": ts,
                                               "description": caption})
        log.append({"video_id": item["video_id"], "fb_video_id": vid, "agendado": when, "ok": fin.get("success")})
        item["fb_reel_id"] = vid
        json.dump(log, open(LOG, "w"), indent=1, ensure_ascii=False)
        rq.save_queue(q)
        print("    agendado:", vid, fin)
        time.sleep(3)


if __name__ == "__main__":
    main()
