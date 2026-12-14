"""
Reels nativos na Página do Facebook, para o bônus semanal da Meta (14/12/2026).

O bônus pede 30 reels de 10 s ou mais por semana + 10 visualizações qualificadas em
1 deles. Em 6-12/12 os reels enviados direto à Página bateram a meta de views (81/10),
mas faltaram 4 reels. Este script mantém a agenda da Página cheia: 5 reels por dia
(FB_REEL_SLOTS_BRT, padrão 11,13,15,18,21), sempre agendados pela própria Meta
(video_state=SCHEDULED), 2 dias à frente.

Fontes, da mais segura para a monetização à menos segura:
  proprio  reels nossos da CCXP26 (Release ccxp26-ao-vivo, data/ccxp_live.json; story não)
  acervo   reels do Morsa de 2025 (Release zernio-retro, data/zernio_retro.json)
  short    Short oficial de estúdio da fila parada do TikTok (no máximo 1 por dia;
           repost demais de terceiros tira a Página da monetização)
Prefere 45 a 60 s (o painel mostrou 72% mais views), nunca abaixo de 10 s nem acima
de 90 s (limite de reel na Página). Nada se repete: o log é data/fb_reels_bonus.json.

Uso:
  python3 src/fb_reels.py fill [--days 2] [--dry]     completa a agenda
  python3 src/fb_reels.py slots "2026-12-14 18:00" ... [--dry]   horários avulsos
  python3 src/fb_reels.py status                       agenda e contagem da semana
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

BRT = timezone(timedelta(hours=-3))
G = "https://graph.facebook.com/v21.0"
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
LOG = os.path.join(ROOT, "data", "fb_reels_bonus.json")
CCXP = os.path.join(ROOT, "data", "ccxp_live.json")
RETRO = os.path.join(ROOT, "data", "zernio_retro.json")
REPO = os.environ.get("GITHUB_REPOSITORY", "tuliogama/morsa-digital-autoposter")
SLOTS = [int(h) for h in os.environ.get("FB_REEL_SLOTS_BRT", "11,13,15,18,21").split(",") if h.strip()]
# ordem das fontes em cada horário do dia; se a fonte acabar, vai a próxima da lista
PATTERN = ["proprio", "acervo", "short", "acervo", "proprio"]
FALLBACK = ["proprio", "acervo", "short"]
MAX_SHORT_DIA = 1
MIN_S, MAX_S = 10, 90


def _token():
    return os.environ["FB_ACCESS_TOKEN"], os.environ["FB_PAGE_ID"]


def _req(url, params=None, headers=None, method="POST", timeout=180):
    data = urllib.parse.urlencode(params or {}).encode() if method == "POST" else None
    if method == "GET" and params:
        url = f"{url}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(e.read().decode("utf-8", "ignore")[:400])


def _load(path, default):
    try:
        return json.load(open(path))
    except Exception:
        return default


def _alive(url):
    try:
        urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=30)
        return True
    except Exception:
        return False


def _ig_caption(ig_id):
    """Legenda do post original no Instagram (é nossa, já passou pela revisão)."""
    try:
        tok, _ = _token()
        return _req(f"{G}/{ig_id}", {"fields": "caption", "access_token": tok}, method="GET").get("caption", "")
    except Exception:
        return ""


def _dur_rank(d):
    """45-60 s primeiro, depois 30-90, depois o resto; sem duração conhecida no meio."""
    if d is None:
        return 1
    if 45 <= d <= 60:
        return 0
    if 30 <= d <= MAX_S:
        return 1
    return 2


# ---------- fontes ----------

def cands_proprio(used):
    out = []
    base = f"https://github.com/{REPO}/releases/download/ccxp26-ao-vivo"
    for ig_id, v in _load(CCXP, {}).items():
        # story não tem legenda e o título é datado ("quinta 19h47"): só reel
        if v.get("pulado") or v.get("tipo") != "reel" or f"ig:{ig_id}" in used:
            continue
        d = v.get("dur")
        if d is None or d < MIN_S or d > MAX_S:
            continue
        out.append({"key": f"ig:{ig_id}", "source": "proprio", "dur": d, "ig_id": ig_id,
                    "url": f"{base}/{v.get('tipo', 'reel')}_{ig_id}.mp4",
                    "title": v.get("titulo") or "CCXP26 ao vivo"})
    # outros reels nossos que estão na Release (Cartão Morsa e reels manuais da CCXP):
    # a legenda vem do post no Instagram; sem legenda, ficam de fora
    known = set(_load(CCXP, {}))
    for name in _release_assets("ccxp26-ao-vivo"):
        m = re.fullmatch(r"reel_(\d+)\.mp4", name)
        if not m or m.group(1) in known or f"ig:{m.group(1)}" in used:
            continue
        out.append({"key": f"ig:{m.group(1)}", "source": "proprio", "dur": None, "ig_id": m.group(1),
                    "url": f"{base}/{name}", "title": f"reel {m.group(1)}"})
    out.sort(key=lambda c: (_dur_rank(c["dur"]), c["key"]))
    return out


def _release_assets(tag):
    try:
        r = _req(f"https://api.github.com/repos/{REPO}/releases/tags/{tag}", method="GET", timeout=30)
        return [a["name"] for a in r.get("assets", [])]
    except Exception:
        return []


def cands_acervo(used):
    out = []
    for i in _load(RETRO, []):
        if i.get("skip") or not i.get("asset_url") or f"ig:{i.get('ig_id')}" in used:
            continue
        out.append({"key": f"ig:{i['ig_id']}", "source": "acervo", "dur": None, "ig_id": i["ig_id"],
                    "url": i["asset_url"], "caption": i.get("caption", ""),
                    "title": i.get("title", ""), "views": i.get("views_ig", 0)})
    out.sort(key=lambda c: -c["views"])
    return out


def cands_short(used):
    import reel_queue as rq
    rq.use_stream("tiktok")
    out = []
    for i in rq.load_queue():
        if i.get("posted") or i.get("tiktok_id") or not i.get("asset_url") or i.get("fb_reel_id"):
            continue
        if i.get("theme") in ("halloween",) or i["video_id"] in used:
            continue
        if not i.get("caption"):        # só Short com legenda já auditada (sem gastar cota da Groq)
            continue
        out.append({"key": i["video_id"], "source": "short", "dur": i.get("duration"),
                    "url": i["asset_url"], "item": i, "title": i.get("title", "")})
    out.sort(key=lambda c: (_dur_rank(c["dur"]), not c["item"].get("caption"), c["item"].get("plan_order", 0)))
    return out


def _caption(c):
    if c["source"] == "short":
        import reel_queue as rq
        try:
            return c["item"].get("caption") or rq._caption(c["item"])
        except Exception as e:      # sem modelo no ar: pula o Short, não trava a agenda
            print("      sem legenda:", str(e)[:80])
            return ""
    if c["source"] == "acervo" and c.get("caption"):
        return c["caption"]
    return _ig_caption(c["ig_id"]) or c["title"]


def _ok_caption(text):
    from editorial_guard import hard_block
    from pt_names import fix_names
    from publishers.instagram import cap_hashtags
    if not text or hard_block(text):
        return None
    return cap_hashtags(fix_names(text))


_DATED = re.compile(r"\b(hoje|amanhã|esta semana|nesta (sexta|quinta|semana)|ao vivo agora|estreou|estreia|"
                    r"já (tá|está) entre nós|acabou de|chegou (hoje|ao|na|no)|novo trailer|primeiro trailer|"
                    r"nos cinemas|episódio|tá chegando|em breve)\b", re.I)
# legenda de 2025 com @ ou nome apagado fica com buraco ("😡   estreou", ",  ,  e  estrela")
_BROKEN = re.compile(r"[^\S\n]{2,}|\s,\s*,|(^|\n)\s*[,.]")


# ---------- página ----------

def page_descriptions():
    """Começo das legendas dos reels que já estão na Página (inclusive cruzados do IG)."""
    tok, page = _token()
    seen, url, params = set(), f"{G}/{page}/video_reels", {"fields": "description", "limit": 100, "access_token": tok}
    for _ in range(5):
        try:
            r = _req(url, params, method="GET")
        except Exception:
            break
        for v in r.get("data", []):
            seen.add(_norm(v.get("description", ""))[:50])
        nxt = r.get("paging", {}).get("next")
        if not nxt:
            break
        url, params = nxt, None
    seen.discard("")
    return seen


def _norm(t):
    return re.sub(r"\W+", " ", (t or "").lower()).strip()


def upload(c, caption, when):
    tok, page = _token()
    ts = int(when.timestamp())
    start = _req(f"{G}/{page}/video_reels", {"upload_phase": "start", "access_token": tok})
    vid = start["video_id"]
    _req(start["upload_url"], headers={"Authorization": f"OAuth {tok}", "file_url": c["url"]})
    fin = _req(f"{G}/{page}/video_reels", {"upload_phase": "finish", "video_id": vid, "access_token": tok,
                                           "video_state": "SCHEDULED", "scheduled_publish_time": ts,
                                           "description": caption})
    return vid, fin.get("success")


# ---------- agenda ----------

def schedule(slots, dry=False):
    log = _load(LOG, [])
    used = {x.get("key") or x["video_id"] for x in log}
    taken = {x["agendado"] for x in log if x.get("ok")}
    on_page = set() if dry else page_descriptions()
    pools = {"proprio": cands_proprio(used), "acervo": cands_acervo(used), "short": cands_short(used)}
    shorts_dia = {}
    for x in log:
        if x.get("source") == "short" or (not x.get("source") and x.get("ok")):
            shorts_dia[x["agendado"][:10]] = shorts_dia.get(x["agendado"][:10], 0) + 1
    rq_queue = None
    done = 0
    for when in slots:
        label = when.strftime("%Y-%m-%d %H:%M")
        if label in taken:
            continue
        day = label[:10]
        idx = SLOTS.index(when.hour) if when.hour in SLOTS else 0
        order = [PATTERN[idx % len(PATTERN)]] + [s for s in FALLBACK if s != PATTERN[idx % len(PATTERN)]]
        for src in order:
            if src == "short" and shorts_dia.get(day, 0) >= MAX_SHORT_DIA:
                continue
            picked = None
            while pools[src]:
                c = pools[src].pop(0)
                if c["key"] in used or (not dry and not _alive(c["url"])):
                    continue
                cap = _ok_caption(_caption(c))
                if not cap or _DATED.search(cap) or _BROKEN.search(re.sub(r"[^\S\n]*#\w+", "", cap).strip()):
                    used.add(c["key"])
                    continue
                if _norm(cap)[:50] in on_page:
                    used.add(c["key"])
                    continue
                picked = (c, cap)
                break
            if not picked:
                continue
            c, cap = picked
            used.add(c["key"])
            print(f"{label} | {src:7} | {c['dur'] or '?'} s | {c['title'][:60]}")
            if dry:
                print("     ", cap[:140].replace("\n", " "))
                break
            try:
                vid, ok = upload(c, cap, when)
            except Exception as e:
                print("     falhou:", e)
                continue
            log.append({"video_id": c["key"], "key": c["key"], "source": src, "fb_video_id": vid,
                        "agendado": label, "ok": ok})
            json.dump(log, open(LOG, "w"), indent=1, ensure_ascii=False)
            if src == "short":
                shorts_dia[day] = shorts_dia.get(day, 0) + 1
                import reel_queue as rq
                rq.use_stream("tiktok")
                rq_queue = rq_queue or rq.load_queue()
                for i in rq_queue:
                    if i["video_id"] == c["key"]:
                        i["fb_reel_id"] = vid
                rq.save_queue(rq_queue)
            print("      agendado:", vid, ok)
            done += 1
            time.sleep(3)
            break
        else:
            print(f"{label} | sem vídeo disponível")
    return done


def future_slots(days):
    now = datetime.now(BRT)
    out = []
    for d in range(days + 1):
        base = (now + timedelta(days=d)).replace(minute=0, second=0, microsecond=0)
        for h in SLOTS:
            t = base.replace(hour=h)
            if t > now + timedelta(minutes=30):   # a Meta exige agendamento com folga
                out.append(t)
    return out


def status():
    log = _load(LOG, [])
    now = datetime.now(BRT)
    week = now - timedelta(days=7)
    rec = [x for x in log if x.get("ok") and datetime.strptime(x["agendado"], "%Y-%m-%d %H:%M").replace(tzinfo=BRT) > week]
    fut = [x for x in rec if datetime.strptime(x["agendado"], "%Y-%m-%d %H:%M").replace(tzinfo=BRT) > now]
    print(f"Últimos 7 dias + agenda: {len(rec)} reels ({len(fut)} ainda agendados)")
    for x in sorted(rec, key=lambda x: x["agendado"]):
        print(f"  {x['agendado']} {x.get('source', 'short'):7} {x['video_id']}")
    used = {x.get("key") or x["video_id"] for x in log}
    print(f"Estoque: próprio {len(cands_proprio(used))}, acervo {len(cands_acervo(used))}, short {len(cands_short(used))}")


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    dry = "--dry" in sys.argv
    cmd = args[0] if args else "status"
    if cmd == "status":
        return status()
    if cmd == "fill":
        if os.environ.get("FB_REELS", "on") == "off" and not dry:
            print("FB_REELS=off, nada a fazer")
            return
        days = int(sys.argv[sys.argv.index("--days") + 1]) if "--days" in sys.argv else 2
        n = schedule(future_slots(days), dry)
    elif cmd == "slots":
        n = schedule([datetime.strptime(s, "%Y-%m-%d %H:%M").replace(tzinfo=BRT) for s in args[1:]], dry)
    else:
        print(__doc__)
        return
    print(f"{n} reel(s) agendado(s)")


if __name__ == "__main__":
    main()
