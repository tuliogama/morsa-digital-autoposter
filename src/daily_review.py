"""
Revisão noturna: lê o engajamento real do Instagram, aprende o que funcionou e
ajusta a curadoria do dia seguinte.

Gera três arquivos:
  data/learned_weights.json   — ajuste de prioridade por categoria (lido por _tier)
  logs/day_brief.json         — orientação editorial de amanhã (lida pelo main.py)
  data/daily_review/AAAA-MM-DD.md — relatório legível

Nota de cada post = curtidas + comentários + salvamentos + compartilhamentos.
Alcance entra no relatório. Sem instagram_manage_insights no token, cai para
curtidas + comentários.
"""
import json
import logging
import os
import statistics
import sys
import urllib.request
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

logger = logging.getLogger("morsa.review")

BRT = timezone(timedelta(hours=-3))
ROOT = Path(__file__).parent.parent
WEIGHTS_PATH = ROOT / "data" / "learned_weights.json"
BRIEF_PATH = ROOT / "logs" / "day_brief.json"
REPORT_DIR = ROOT / "data" / "daily_review"

WINDOW_DAYS = 30      # janela de aprendizado
MATURE_HOURS = 20     # post mais novo que isso ainda está ganhando curtida
MIN_SAMPLE = 5        # abaixo disso a categoria não muda de prioridade
BOOST_RATIO = 1.4     # mediana ≥ 1,4× a geral → sobe um degrau
DEMOTE_RATIO = 0.6    # mediana ≤ 0,6× a geral → desce um degrau


def fetch_media(max_posts: int = 150) -> list[dict]:
    token = os.environ["FB_ACCESS_TOKEN"]
    ig_user_id = os.environ["IG_USER_ID"]
    url = (f"https://graph.facebook.com/v19.0/{ig_user_id}/media"
           f"?fields=id,timestamp,media_type,like_count,comments_count,caption"
           f"&limit=50&access_token={token}")
    posts = []
    while url and len(posts) < max_posts:
        with urllib.request.urlopen(url, timeout=20) as r:
            data = json.loads(r.read())
        posts.extend(data.get("data", []))
        url = data.get("paging", {}).get("next")
    return posts


def fetch_insights(media_id: str) -> dict:
    """Alcance, salvamentos e compartilhamentos de um post ({} se indisponível)."""
    token = os.environ["FB_ACCESS_TOKEN"]
    url = (f"https://graph.facebook.com/v19.0/{media_id}/insights"
           f"?metric=reach,saved,shares&access_token={token}")
    try:
        with urllib.request.urlopen(url, timeout=15) as r:
            data = json.loads(r.read()).get("data", [])
    except Exception:
        return {}
    return {m["name"]: m["values"][0]["value"] for m in data if m.get("values")}


def _normalize(posts: list[dict], now: datetime) -> list[dict]:
    from content_generator import _categorize
    rows = []
    for p in posts:
        ts = datetime.strptime(p["timestamp"], "%Y-%m-%dT%H:%M:%S%z").astimezone(BRT)
        first_line = (p.get("caption") or "").split("\n")[0]
        likes, comments = p.get("like_count", 0), p.get("comments_count", 0)
        age_h = (now - ts).total_seconds() / 3600
        ins = fetch_insights(p["id"]) if age_h <= WINDOW_DAYS * 24 else {}
        saved, shares = ins.get("saved", 0), ins.get("shares", 0)
        rows.append({
            "id": p["id"],
            "ts": ts,
            "age_h": (now - ts).total_seconds() / 3600,
            "is_video": p.get("media_type") == "VIDEO",
            "cat": _categorize({"title": first_line}),
            "title": first_line[:90],
            "likes": likes,
            "comments": comments,
            "reach": ins.get("reach"),
            "saved": saved,
            "shares": shares,
            "score": likes + comments + saved + shares,
        })
    return rows


def learn_weights(rows: list[dict]) -> dict:
    """Ajuste de prioridade por categoria, só com posts de feed já maduros."""
    mature = [r for r in rows if not r["is_video"]
              and MATURE_HOURS <= r["age_h"] <= WINDOW_DAYS * 24]
    if len(mature) < 20:
        return {"baseline_median": None, "sample": len(mature), "categories": {}}

    baseline = statistics.median(r["score"] for r in mature)
    by_cat = defaultdict(list)
    for r in mature:
        by_cat[r["cat"]].append(r["score"])

    cats = {}
    for cat, scores in sorted(by_cat.items()):
        med = statistics.median(scores)
        adjust = 0
        if len(scores) >= MIN_SAMPLE and baseline > 0:
            if med >= BOOST_RATIO * baseline:
                adjust = -1
            elif med <= DEMOTE_RATIO * baseline:
                adjust = 1
        cats[cat] = {"n": len(scores), "median": med, "adjust": adjust}
    return {"baseline_median": baseline, "sample": len(mature), "categories": cats}


def _fallback_note(weights: dict) -> str:
    cats = weights.get("categories", {})
    up = [c for c, v in cats.items() if v["adjust"] < 0]
    down = [c for c, v in cats.items() if v["adjust"] > 0 and c != "gta"]
    parts = []
    if up:
        parts.append(f"Priorizar {', '.join(up)} (acima da mediana nos últimos {WINDOW_DAYS} dias).")
    if down:
        parts.append(f"Segurar {', '.join(down)} (abaixo da mediana).")
    return " ".join(parts) or "Sem desvio claro por categoria: seguir a prioridade padrão."


def _review_day(now: datetime):
    """O dia revisado. O cron das 22h às vezes só roda de madrugada: aí vale o dia anterior."""
    return now.date() if now.hour >= 9 else now.date() - timedelta(days=1)


def build_brief(rows: list[dict], weights: dict, for_date) -> dict:
    """Orientação de amanhã. O Groq redige; os números vêm prontos, ele não calcula."""
    # 7 dias e só post maduro: com 48h a orientação virava de lado a cada noite
    # (poucos posts, e o mais novo sempre parecia o pior porque ainda estava subindo)
    week = [r for r in rows if MATURE_HOURS <= r["age_h"] <= 7 * 24 and not r["is_video"]]
    best = sorted(week, key=lambda r: -r["score"])[:3]
    worst = sorted(week, key=lambda r: r["score"])[:3]
    note = _fallback_note(weights)
    try:
        from content_generator import _call_groq
        # Quem decide o que está acima ou abaixo da mediana é a conta, não o modelo: em
        # 21/10/2026 a orientação da Ordem mandou priorizar games e saga, que estavam
        # abaixo da mediana geral, e evitar séries, que tinham só 2 posts.
        base = weights.get("baseline_median") or 0
        cats = weights.get("categories", {})
        above = [c for c, v in cats.items() if v["n"] >= MIN_SAMPLE and base and v["median"] >= 1.15 * base]
        below = [c for c, v in cats.items() if v["n"] >= MIN_SAMPLE and base and v["median"] <= 0.85 * base]
        facts = (
            f"Categorias ACIMA da mediana geral (com {MIN_SAMPLE}+ posts): {', '.join(above) or 'nenhuma'}\n"
            f"Categorias ABAIXO da mediana geral (com {MIN_SAMPLE}+ posts): {', '.join(below) or 'nenhuma'}\n"
            f"Mediana geral (feed, {WINDOW_DAYS} dias): {weights.get('baseline_median')}\n"
            "Por categoria (n, mediana): "
            + "; ".join(f"{c} n={v['n']} med={v['median']}"
                        for c, v in weights.get("categories", {}).items()) + "\n"
            f"Melhores dos últimos 7 dias ({len(week)} posts): "
            + " | ".join(f"{r['title']} ({r['score']})" for r in best) + "\n"
            "Piores dos últimos 7 dias: "
            + " | ".join(f"{r['title']} ({r['score']})" for r in worst)
        )
        text = _call_groq(
            "Você é o editor-chefe do @morsadigital (cultura pop/nerd, Brasil). "
            "Com base SÓ nos números fornecidos, escreva a orientação de pauta de amanhã "
            "em 2 frases diretas: o que priorizar e o que evitar. GTA tem cota fixa de "
            "1 post por dia por decisão editorial: nunca recomende cortar GTA; se for o "
            "caso, diga qual ângulo de GTA rendeu mais. Só recomende priorizar ou evitar um tema se o padrão "
            f"aparecer em mais de um post ou numa categoria com n de {MIN_SAMPLE} ou mais; "
            "um post isolado não é tendência. Só recomende PRIORIZAR categoria da lista ACIMA e só "
            "recomende EVITAR categoria da lista ABAIXO; categoria fora das duas listas não pode "
            "ser citada como prioridade nem como algo a evitar. Se a lista estiver vazia, oriente "
            "pelo tipo de pauta dos melhores posts (pessoa, bastidor, nostalgia), sem citar categoria. "
            "Não invente dados, "
            "não cite números que não estejam no texto. Sem travessão.",
            facts, max_tokens=160,
        ).strip()
        if 30 <= len(text) <= 500:
            note = text
    except Exception as e:
        logger.warning(f"Groq indisponível para o brief ({e}); usando texto padrão")
    return {
        "date": for_date.isoformat(),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "strategy_note": note,
    }


def fetch_reach_split(days: int = 7) -> dict:
    """Alcance da conta por seguidor / não seguidor. Não seguidor perto de zero é o
    sinal de que o Instagram tirou a conta das recomendações."""
    token, ig = os.environ["FB_ACCESS_TOKEN"], os.environ["IG_USER_ID"]
    now = int(datetime.now(timezone.utc).timestamp())
    url = (f"https://graph.facebook.com/v21.0/{ig}/insights?metric=reach&period=day"
           f"&metric_type=total_value&breakdown=follow_type&since={now - days * 86400}&until={now}"
           f"&access_token={token}")
    try:
        with urllib.request.urlopen(url, timeout=20) as r:
            results = json.loads(r.read())["data"][0]["total_value"]["breakdowns"][0]["results"]
        return {x["dimension_values"][0]: x["value"] for x in results}
    except Exception as e:
        logger.warning(f"Alcance por tipo de seguidor indisponível: {e}")
        return {}


def fetch_tiktok(days: int = 7) -> list[dict]:
    """Posts do TikTok com números, via Zernio (inclui os postados à mão no app)."""
    if not os.environ.get("ZERNIO_API_KEY"):
        return []
    since = (datetime.now(BRT) - timedelta(days=days)).date().isoformat()
    # Paginado: com ~23 posts por dia, a 1ª página (100) cobria só 4 dias e o teste do
    # texto na tela "parou de contar" em 21/10/2026.
    posts, page = [], 1
    try:
        while True:
            req = urllib.request.Request(
                f"https://zernio.com/api/v1/analytics?platform=tiktok&source=all&fromDate={since}"
                f"&limit=100&sortBy=date&page={page}",
                headers={"Authorization": f"Bearer {os.environ['ZERNIO_API_KEY']}", "User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=60) as r:
                data = json.loads(r.read())
            posts += data.get("posts", [])
            if page >= (data.get("pagination") or {}).get("pages", 1) or page >= 10:
                break
            page += 1
    except Exception as e:
        logger.warning(f"Números do TikTok indisponíveis: {e}")
        if not posts:
            return []
    rows = []
    for p in posts:
        a = p.get("analytics") or {}
        try:
            ts = datetime.fromisoformat(p["publishedAt"].replace("Z", "+00:00")).astimezone(BRT)
        except (KeyError, ValueError):
            continue
        rows.append({"ts": ts, "title": (p.get("content") or "").split("\n")[0][:80],
                     "views": a.get("views", 0), "likes": a.get("likes", 0),
                     "comments": a.get("comments", 0), "shares": a.get("shares", 0),
                     "ours": bool(p.get("latePostId") or not p.get("isExternal", False)),
                     "kind": "foto" if p.get("mediaType") in ("photo", "image", "carousel") else "vídeo",
                     "ids": {str(p.get(k)) for k in ("_id", "latePostId", "postId") if p.get(k)}})
    return sorted(rows, key=lambda r: r["ts"])


def _hook_ab(tk: list[dict]) -> list[str]:
    """Teste A/B do texto na tela: vídeos com pergunta nossa contra vídeos como vieram."""
    try:
        queue = json.loads((ROOT / "data" / "reel_queue_tiktok.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    hook_by_id = {q["tiktok_id"]: q["hook_text"] for q in queue if q.get("tiktok_id") and "hook_text" in q}
    cutoff = datetime.now(BRT) - timedelta(hours=12)
    groups = {"com texto": [], "sem texto": []}
    for r in tk:
        match = next((i for i in r.get("ids", ()) if i in hook_by_id), None)
        if match and r["ts"] < cutoff:
            groups["com texto" if hook_by_id[match] else "sem texto"].append(r["views"])
    if not any(groups.values()):
        return []
    return ["", "Teste do texto na tela (vídeos com +12h): " + " · ".join(
        f"{name}: mediana {statistics.median(v):.0f} em {len(v)} vídeos" if v else f"{name}: sem vídeos ainda"
        for name, v in groups.items())]


def _tiktok_section(tk: list[dict]) -> list[str]:
    if not tk:
        return ["", "## TikTok", "", "Sem dados (conta não ligada ou sem posts no período)."]
    views = [r["views"] for r in tk]
    lines = ["", "## TikTok — últimos 7 dias", "",
             f"- Vídeos: {len(tk)} | views no total: {sum(views)} | mediana por vídeo: {statistics.median(views)}",
             f"- Curtidas: {sum(r['likes'] for r in tk)} | comentários: {sum(r['comments'] for r in tk)}"
             f" | compartilhamentos: {sum(r['shares'] for r in tk)}", "",
             "| Quando | Views | Curtidas | Coment. | Compart. | Vídeo |", "|---|---|---|---|---|---|"]
    for r in sorted(tk, key=lambda r: -r["views"])[:15]:
        lines.append(f"| {r['ts']:%d/%m %H:%M} | {r['views']} | {r['likes']} | {r['comments']} | {r['shares']} | {r['title']} |")
    # Foto e vídeo separados: desde 14/10 os vídeos repostados não entram na recomendação
    # e as fotos saem em outros horários; misturados, o "melhor horário" era só o da foto.
    for kind in ("vídeo", "foto"):
        sel = [r for r in tk if r.get("kind") == kind]
        if not sel:
            continue
        lines += ["", f"**{kind.capitalize()}s:** {len(sel)} | mediana de views {statistics.median([r['views'] for r in sel]):.0f}"
                  f" | curtidas {sum(r['likes'] for r in sel)} | comentários {sum(r['comments'] for r in sel)}"]
        by_hour = defaultdict(list)
        for r in sel:
            by_hour[r["ts"].hour].append(r["views"])
        if len(sel) >= 8:
            lines.append("Mediana por horário: " + " · ".join(
                f"{h}h: {statistics.median(v):.0f} ({len(v)})" for h, v in sorted(by_hour.items())))
    lines += _hook_ab([r for r in tk if r.get("kind") == "vídeo"])
    lines += _community_lines(tk)
    return lines


def _community_lines(tk: list[dict]) -> list[str]:
    """
    Comunidade, não só alcance (meta do Tulio, 22/10/2026): curtidas e comentários por
    post e seguidores ganhos. O número de seguidores é guardado por dia em
    data/tiktok_followers.json para dar a variação.
    """
    out = []
    week = [r for r in tk if (datetime.now(BRT) - r["ts"]).days < 7]
    if week:
        lk = statistics.mean(r["likes"] for r in week)
        cm = sum(r["comments"] for r in week)
        rate = 100 * sum(r["likes"] + r["comments"] + r["shares"] for r in week) / max(1, sum(r["views"] for r in week))
        out += ["", f"**Comunidade (7 dias):** {lk:.1f} curtidas por post | {cm} comentários no total | "
                    f"engajamento {rate:.1f}% das views"]
    path = ROOT / "data" / "tiktok_followers.json"
    try:
        hist = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        hist = {}
    try:
        req = urllib.request.Request("https://zernio.com/api/v1/accounts",
                                     headers={"Authorization": f"Bearer {os.environ['ZERNIO_API_KEY']}",
                                              "User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=30) as r:
            acc = next(a for a in json.loads(r.read())["accounts"] if a.get("platform") == "tiktok")
        today = datetime.now(BRT).date().isoformat()
        hist[today] = acc.get("followersCount")
        path.write_text(json.dumps(hist, indent=1), encoding="utf-8")
        days = sorted(hist)
        prev = next((hist[d] for d in reversed(days[:-1]) if hist[d] is not None), None)
        week_ago = next((hist[d] for d in days if d >= (datetime.now(BRT) - timedelta(days=7)).date().isoformat()), None)
        out.append(f"**Seguidores no TikTok:** {hist[today]}"
                   + (f" ({hist[today] - prev:+d} desde a última revisão)" if prev is not None else "")
                   + (f" | {hist[today] - week_ago:+d} em 7 dias" if week_ago is not None and len(days) > 1 else "")
                   + " | metas: 1 mil (Marketplace), 10 mil e 100 mil views em 30 dias (Recompensas)")
    except Exception as e:
        logger.warning(f"Seguidores do TikTok indisponíveis: {e}")
    return out


def _trailer_ab(rows: list[dict]) -> list[str]:
    """Teste da legenda de trailer: linha 1 em primeira pessoa contra o padrão."""
    try:
        queue = json.loads((ROOT / "data" / "reel_queue.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    style = {q["media_id"]: q["caption_style"] for q in queue if q.get("media_id") and q.get("caption_style")}
    groups = {"primeira pessoa": [], "padrão": []}
    for r in rows:
        if r["id"] in style and r["age_h"] >= MATURE_HOURS and r["reach"] is not None:
            groups["primeira pessoa" if style[r["id"]] == "eu" else "padrão"].append(r["reach"])
    if not any(groups.values()):
        return []
    return ["", "Teste da legenda dos trailers (alcance mediano, reels com +20h): " + " · ".join(
        f"{name}: {statistics.median(v):.0f} em {len(v)} reels" if v else f"{name}: sem reels ainda"
        for name, v in groups.items())]


def _format_ab(now: datetime) -> list[str]:
    """
    Teste do Cartão Morsa (01 a 12/12/2026): reel das 11h com o cartão (ter a sex) contra a
    pergunta de 3 s (seg, e as da semana de 24/11). Views, alcance e envios por mil de alcance,
    só reels com +20h. Os 14 dias antes da quarentena (vídeo cru) ficam de referência.
    """
    try:
        queue = json.loads((ROOT / "data" / "reel_queue_cenas.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    token = os.environ["FB_ACCESS_TOKEN"]
    groups = {"cartao": [], "pergunta": [], "cru (antes de 24/11)": []}
    for q in queue:
        if not q.get("media_id") or not q.get("posted_at"):
            continue
        ts = datetime.fromisoformat(q["posted_at"])
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=BRT)
        age_h = (now - ts).total_seconds() / 3600
        if age_h < MATURE_HOURS or age_h > 40 * 24:
            continue
        fmt = q.get("ig_format") or ("pergunta" if q.get("ig_hook") else "cru (antes de 24/11)")
        if fmt.startswith("cru") and ts.date() < date(2026, 11, 10):
            continue
        url = (f"https://graph.facebook.com/v19.0/{q['media_id']}/insights"
               f"?metric=views,reach,shares&access_token={token}")
        try:
            with urllib.request.urlopen(url, timeout=15) as r:
                m = {d["name"]: d["values"][0]["value"] for d in json.loads(r.read()).get("data", [])}
        except Exception:
            continue
        # o reel_queue também grava "proprio", "cru" e o sufixo "_teste" (reel de teste do
        # Instagram, que só aparece para quem não segue): cada um vira uma linha própria
        groups.setdefault(fmt, []).append(m)
    if not any(groups.values()):
        return []
    lines = ["", "## Teste do Cartão Morsa (reel das 11h, até 12/12/2026)", "",
             "| Formato | Reels | Views (mediana) | Alcance (mediana) | Envios por mil de alcance |",
             "|---|---|---|---|---|"]
    for fmt, ms in groups.items():
        name = fmt.replace("_teste", " (reel de teste)")
        if not ms:
            lines.append(f"| {name} | 0 | - | - | - |")
            continue
        pm = [1000 * m.get("shares", 0) / m["reach"] for m in ms if m.get("reach")]
        lines.append(f"| {name} | {len(ms)} | {statistics.median(m.get('views', 0) for m in ms):.0f} | "
                     f"{statistics.median(m.get('reach', 0) for m in ms):.0f} | "
                     f"{statistics.median(pm) if pm else 0:.1f} |")
    lines.append("Ganha o formato com mais envios por mil de alcance; com empate, o de mais views.")
    return lines


def _facebook_section(now: datetime) -> list[str]:
    """Página do Facebook (desde 23/10/2026): interações por post e seguidores do dia."""
    token, page = os.environ.get("FB_ACCESS_TOKEN"), os.environ.get("FB_PAGE_ID")
    if not token or not page:
        return []
    try:
        url = (f"https://graph.facebook.com/v21.0/{page}/posts?fields=created_time,message,"
               f"reactions.summary(true).limit(0),comments.summary(true).limit(0),shares&limit=40"
               f"&access_token={token}")
        with urllib.request.urlopen(url, timeout=30) as r:
            posts = json.loads(r.read()).get("data", [])
        with urllib.request.urlopen(f"https://graph.facebook.com/v21.0/{page}?fields=followers_count"
                                    f"&access_token={token}", timeout=30) as r:
            followers = json.loads(r.read()).get("followers_count")
    except Exception as e:
        logger.warning(f"Facebook indisponível: {e}")
        return []
    cutoff = (now - timedelta(days=7)).astimezone(timezone.utc).isoformat()
    week = [p for p in posts if p["created_time"] >= cutoff[:19]]
    def eng(p):
        return (p.get("reactions", {}).get("summary", {}).get("total_count", 0)
                + p.get("comments", {}).get("summary", {}).get("total_count", 0)
                + p.get("shares", {}).get("count", 0))
    path = ROOT / "data" / "facebook_followers.json"
    try:
        hist = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        hist = {}
    hist[now.date().isoformat()] = followers
    path.write_text(json.dumps(hist, indent=1), encoding="utf-8")
    days = sorted(hist)
    prev = hist[days[-2]] if len(days) > 1 else None
    lines = ["", "## Facebook (7 dias)", "",
             f"- Seguidores: {followers}" + (f" ({followers - prev:+d} desde a última revisão)" if prev is not None else ""),
             f"- Posts: {len(week)} | interações por post (mediana): "
             f"{statistics.median([eng(p) for p in week]) if week else 0} | comentários: "
             f"{sum(p.get('comments', {}).get('summary', {}).get('total_count', 0) for p in week)}"]
    for p in sorted(week, key=eng, reverse=True)[:5]:
        lines.append(f"  - {eng(p)} · {(p.get('message') or '').splitlines()[0][:80] if p.get('message') else '(sem texto)'}")
    return lines


def _stories_section(rows: list[dict], now: datetime) -> list[str]:
    """Stories das últimas 24h e dos 7 dias, a partir do registro do stories.py."""
    import stories
    log = stories._load_log()
    try:
        stories.refresh_insights(log, now)
        stories._save_log(log)
    except Exception as exc:
        logger.warning(f"Stories: não consegui atualizar os números: {exc}")
    title = {r["id"]: r for r in rows}
    age = lambda e: (now - datetime.fromisoformat(e["at"])).total_seconds() / 3600
    day = [e for e in log if age(e) <= 24]
    week = [e for e in log if age(e) <= 7 * 24 and e.get("insights")]
    lines = ["", "## Stories (últimas 24h)", "",
             "| Hora | Origem | Alcance | Views | Respostas | Saídas | Visitas ao perfil | Post |",
             "|---|---|---|---|---|---|---|---|"]
    for e in sorted(day, key=lambda e: e["at"]):
        src, ins = title.get(e["media_id"], {}), e.get("insights")
        kind = "reel" if src.get("is_video") else "feed"
        nums = (f"{ins.get('reach', '-')} | {ins.get('views', '-')} | {ins.get('replies', 0)} | "
                f"{ins.get('tap_exit', 0)} | {ins.get('profile_visits', 0)}") if ins else "- | - | - | - | -"
        lines.append(f"| {e['at'][11:16]} | {kind} | {nums} | {src.get('title', e['media_id'])} |")
    if not day:
        lines.append("| - | - | - | - | - | - | - | nenhum story nas últimas 24h |")
    lines.append("")
    if week:
        med = lambda sel: statistics.median([e["insights"].get("reach", 0) for e in sel]) if sel else 0
        reels = [e for e in week if title.get(e["media_id"], {}).get("is_video")]
        feed = [e for e in week if e not in reels]
        lines += [f"- 7 dias: {len(week)} stories com números | alcance mediano {med(week)}"
                  f" (de reel {med(reels)}, de feed {med(feed)})",
                  f"- Respostas: {sum(e['insights'].get('replies', 0) for e in week)}"
                  f" | visitas ao perfil: {sum(e['insights'].get('profile_visits', 0) for e in week)}"
                  f" | novos seguidores: {sum(e['insights'].get('follows', 0) for e in week)}"]
        for name in ("manhã", "tarde", "noite"):
            sel = [e for e in week if stories._period(datetime.fromisoformat(e["at"]).hour) == name]
            if sel:
                lines.append(f"- {name}: {len(sel)} stories | alcance mediano {med(sel)}")
    lines.append("- Sem número = story com menos de 5 espectadores ou lido tarde demais (a Meta só responde em 24h).")
    return lines


def _per_mille(rows: list[dict], key: str) -> float:
    vals = [1000 * r[key] / r["reach"] for r in rows if r.get("reach")]
    return round(statistics.median(vals), 1) if vals else 0


def write_report(rows: list[dict], weights: dict, brief: dict, now: datetime,
                 tiktok: list[dict] = None, split: dict = None) -> Path:
    day = _review_day(now)
    today = [r for r in rows if r["ts"].date() == day]
    last7 = [r for r in rows if r["age_h"] <= 7 * 24]
    lines = [f"# Revisão diária @morsadigital — {now:%d/%m/%Y %H:%M} BRT", ""]

    lines += [f"## Dia {day:%d/%m} (números ainda subindo)", "",
              "| Hora | Tipo | Categoria | Alcance | Curtidas | Coment. | Salvos | Compart. | Post |",
              "|---|---|---|---|---|---|---|---|---|"]
    for r in sorted(today, key=lambda r: r["ts"]):
        kind = "reel" if r["is_video"] else "feed"
        lines.append(f"| {r['ts']:%H:%M} | {kind} | {r['cat']} | {r['reach'] if r['reach'] is not None else '-'} | "
                     f"{r['likes']} | {r['comments']} | {r['saved']} | {r['shares']} | {r['title']} |")
    if not today:
        lines.append("| - | - | - | - | - | - | - | - | nenhum post no dia |")

    feed7 = [r for r in last7 if not r["is_video"]]
    reels7 = [r for r in last7 if r["is_video"]]
    lines += ["", "## Últimos 7 dias", "",
              f"- Posts de feed: {len(feed7)} | mediana {statistics.median([r['score'] for r in feed7]) if feed7 else 0}",
              f"- Reels: {len(reels7)} | mediana {statistics.median([r['score'] for r in reels7]) if reels7 else 0}",
              f"- Alcance mediano por post de feed: {statistics.median([r['reach'] for r in feed7 if r['reach'] is not None] or [0])}",
              f"- Alcance mediano por reel: {statistics.median([r['reach'] for r in reels7 if r['reach'] is not None] or [0])}",
              f"- Comentários: {sum(r['comments'] for r in last7)} | salvamentos: {sum(r['saved'] for r in last7)}"
              f" | compartilhamentos: {sum(r['shares'] for r in last7)}",
              # Metas do plano de 24/11/2026: envios por alcance é o sinal que o Instagram mais
              # usa para mostrar a quem não segue; comentários medianos partem de 0.
              f"- Envios por mil de alcance (mediana): {_per_mille(last7, 'shares')}"
              f" | comentários medianos por post: {statistics.median([r['comments'] for r in last7]) if last7 else 0}"
              f" | meta de 90 dias: 60 interações medianas e 60% do alcance vindo de não seguidores", ""]
    for label, sel in (("Melhores", sorted(last7, key=lambda r: -r["score"])[:5]),
                       ("Piores", sorted(feed7, key=lambda r: r["score"])[:5])):
        lines.append(f"**{label}:**")
        lines += [f"- {r['score']} (alcance {r['reach']}) · {r['cat']} · {r['title']}" for r in sel]
        lines.append("")

    lines += [f"## Aprendizado por categoria ({WINDOW_DAYS} dias, feed, posts com +{MATURE_HOURS}h)", "",
              f"Mediana geral: {weights.get('baseline_median')} em {weights.get('sample')} posts", "",
              "| Categoria | Posts | Mediana | Ajuste |", "|---|---|---|---|"]
    label = {-1: "sobe", 0: "mantém", 1: "desce"}
    for cat, v in sorted(weights.get("categories", {}).items(), key=lambda kv: -kv[1]["median"]):
        lines.append(f"| {cat} | {v['n']} | {v['median']} | {label[v['adjust']]} |")

    if split:
        total = sum(split.values()) or 1
        non = split.get("NON_FOLLOWER", 0)
        lines += ["", "## De onde vem o alcance (7 dias)", "",
                  f"- Seguidores alcançados: {split.get('FOLLOWER', 0)}",
                  f"- Não seguidores alcançados: {non} ({100 * non / total:.0f}% do alcance)",
                  "- Não seguidor perto de zero por vários dias = conta fora das recomendações "
                  "(conferir em Configurações > Status da conta)."]
    lines += _tiktok_section(tiktok or [])
    lines += _trailer_ab(rows)
    lines += _format_ab(now)
    lines += _stories_section(rows, now)
    lines += _facebook_section(now)
    lines += ["", f"## Orientação para {brief['date']}", "", brief["strategy_note"], ""]

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    path = REPORT_DIR / f"{day:%Y-%m-%d}.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    now = datetime.now(BRT)
    rows = _normalize(fetch_media(), now)

    weights = learn_weights(rows)
    weights["generated_at"] = now.isoformat()
    WEIGHTS_PATH.write_text(json.dumps(weights, indent=2, ensure_ascii=False), encoding="utf-8")

    # Rodando de madrugada (cron atrasado), a orientação vale para o próprio dia
    target = now.date() if now.hour < 9 else now.date() + timedelta(days=1)
    brief = build_brief(rows, weights, target)
    BRIEF_PATH.parent.mkdir(exist_ok=True)
    BRIEF_PATH.write_text(json.dumps(brief, indent=2, ensure_ascii=False), encoding="utf-8")

    report = write_report(rows, weights, brief, now, tiktok=fetch_tiktok(), split=fetch_reach_split())
    logger.info(f"Relatório: {report}")
    logger.info(f"Ajustes: { {c: v['adjust'] for c, v in weights['categories'].items() if v['adjust']} }")
    logger.info(f"Orientação {brief['date']}: {brief['strategy_note']}")
    print(report.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
