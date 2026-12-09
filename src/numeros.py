"""
Boletim de números do Morsa (pedido do Tulio em 30/11/2026: "vai me avisando de números").

Junta YouTube Shorts e TikTok (analytics da Zernio) e Instagram (Graph API), compara com o
boletim anterior guardado em data/numeros_hist.json e imprime um resumo em markdown.

  python3 src/numeros.py          # imprime e guarda o retrato de agora
  python3 src/numeros.py --dry    # só imprime
"""
import json
import os
import statistics
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).parent.parent
HIST = ROOT / "data" / "numeros_hist.json"
RETRO = ROOT / "data" / "zernio_retro.json"
BRT = timezone(timedelta(hours=-3))
ZERNIO = "https://zernio.com/api/v1"
GRAPH = "https://graph.facebook.com/v22.0"


def _get(url: str, headers: dict = None) -> dict:
    req = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def _zernio(path: str) -> dict:
    return _get(ZERNIO + path, {"Authorization": f"Bearer {os.environ['ZERNIO_API_KEY']}"})


def _brt(iso: str) -> str:
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(BRT).strftime("%d/%m %Hh%M")


def _n(x: int) -> str:
    return f"{x:,}".replace(",", ".")


def coletar() -> dict:
    retro_ids = set()
    if RETRO.exists():
        for i in json.loads(RETRO.read_text(encoding="utf-8")):
            retro_ids.update(i[p]["id"] for p in ("youtube", "tiktok") if i.get(p))
    snap = {"quando": datetime.now(BRT).isoformat(timespec="minutes"), "seguidores": {}, "posts": {}}
    for a in _zernio("/accounts").get("accounts", []):
        snap["seguidores"][a["platform"]] = a.get("followersCount")
    since = (datetime.now(BRT) - timedelta(days=7)).isoformat()
    for pl in ("youtube", "tiktok"):
        posts = []
        for p in _zernio(f"/analytics?platform={pl}&limit=100").get("posts", []):
            if (p.get("publishedAt") or "") < since:
                continue
            a = p.get("analytics") or {}
            posts.append({"id": p.get("latePostId") or p["_id"], "quando": p["publishedAt"],
                          "titulo": (p.get("content") or "").split("\n")[0][:70],
                          "views": a.get("views") or 0, "curtidas": a.get("likes") or 0,
                          "comentarios": a.get("comments") or 0, "envios": a.get("shares") or 0,
                          "acervo": (p.get("latePostId") or p["_id"]) in retro_ids})
        snap["posts"][pl] = posts
    tok, ig = os.environ["FB_ACCESS_TOKEN"], os.environ["IG_USER_ID"]
    snap["seguidores"]["instagram"] = _get(f"{GRAPH}/{ig}?fields=followers_count&access_token={tok}").get("followers_count")
    reels = []
    for m in _get(f"{GRAPH}/{ig}/media?fields=id,caption,media_product_type,timestamp&limit=25&access_token={tok}").get("data", []):
        if m.get("media_product_type") != "REELS" or m["timestamp"] < since:
            continue
        try:
            ins = _get(f"{GRAPH}/{m['id']}/insights?metric=views,reach,shares,reels_skip_rate,ig_reels_avg_watch_time&access_token={tok}")["data"]
            v = {x["name"]: x["values"][0]["value"] for x in ins}
        except Exception:
            v = {}
        reels.append({"id": m["id"], "quando": m["timestamp"].replace("+0000", "Z"),
                      "titulo": (m.get("caption") or "").split("\n")[0][:70],
                      "views": v.get("views", 0), "alcance": v.get("reach", 0), "envios": v.get("shares", 0),
                      "pulo": v.get("reels_skip_rate"), "assistido": (v.get("ig_reels_avg_watch_time") or 0) / 1000})
    snap["posts"]["instagram"] = reels
    return snap


def boletim(snap: dict, antes: dict | None) -> str:
    seg0 = (antes or {}).get("seguidores", {})
    views0 = {p["id"]: p["views"] for pl in (antes or {}).get("posts", {}).values() for p in pl}
    out = [f"## Números do Morsa · {datetime.fromisoformat(snap['quando']).strftime('%d/%m %Hh%M')}"]
    if antes:
        out.append(f"(comparando com {datetime.fromisoformat(antes['quando']).strftime('%d/%m %Hh%M')})")
    out.append("\n| Rede | Seguidores | Variação |\n|---|---|---|")
    for pl, nome in (("instagram", "Instagram"), ("youtube", "YouTube"), ("tiktok", "TikTok")):
        s, s0 = snap["seguidores"].get(pl), seg0.get(pl)
        d = f"{s - s0:+d}" if isinstance(s, int) and isinstance(s0, int) else "-"
        out.append(f"| {nome} | {s if s is not None else '-'} | {d} |")
    for pl, nome in (("youtube", "YouTube Shorts"), ("tiktok", "TikTok"), ("instagram", "Reels do Instagram")):
        posts = sorted(snap["posts"].get(pl, []), key=lambda p: -p["views"])
        if not posts:
            continue
        total = sum(p["views"] for p in posts)
        novos = sum(p["views"] - views0.get(p["id"], 0) for p in posts) if antes else None
        cab = f"\n**{nome}** · {len(posts)} posts em 7 dias, {_n(total)} views"
        if novos is not None:
            cab += f" (+{_n(novos)} desde o último boletim)"
        out.append(cab)
        for p in posts[:5]:
            tag = " · acervo" if p.get("acervo") else ""
            extra = f", {p['envios']} envios" if p.get("envios") else ""
            # 02/12/2026: a Meta apontou a retenção do início como o freio do alcance. Hits de
            # 2025: 30% de pulo e 25 s assistidos; out-nov/2026: ~60% e 8 s.
            if p.get("pulo") is not None:
                extra += f", {p['pulo']:.0f}% pularam, {p['assistido']:.1f} s assistidos"
            out.append(f"- {_n(p['views'])} views{extra} · {_brt(p['quando'])}{tag} · {p['titulo']}")
    # 01/12/2026: o TikTok derrubou o Ted 2 por direito autoral e a Zernio seguiu dizendo
    # "published"; o sinal é o post sumir do analytics. Avisa no topo do boletim.
    if RETRO.exists():
        vistos = {p["id"] for p in snap["posts"].get("tiktok", [])}
        limite = (datetime.now(BRT) - timedelta(hours=6)).strftime("%Y-%m-%dT%H:%M")
        hoje = (datetime.now(BRT) - timedelta(days=3)).strftime("%Y-%m-%dT%H:%M")
        sumidos = [i.get("title") or i["caption"][:50] for i in json.loads(RETRO.read_text(encoding="utf-8"))
                   if i.get("tiktok") and hoje <= i["tiktok"]["when"] <= limite and i["tiktok"]["id"] not in vistos]
        if sumidos:
            out.insert(1, "**ALERTA TikTok:** sem dados há mais de 6 h (pode ter sido derrubado por direito autoral): "
                       + "; ".join(sumidos))
    if pl_acervo := [p for p in snap["posts"].get("tiktok", []) if p.get("acervo")]:
        outros = [p for p in snap["posts"]["tiktok"] if not p.get("acervo")]
        if outros:
            out.append(f"\nTikTok, mediana de views: acervo em vídeo {statistics.median(p['views'] for p in pl_acervo):.0f} "
                       f"x posts de foto {statistics.median(p['views'] for p in outros):.0f}")
    try:
        from trial_reels import report as trial_report, _load as trial_load
        if trial_load():
            out.append("\n**Reels de teste no Instagram** (só para quem não segue)\n" + trial_report())
    except Exception as e:
        out.append(f"\nReels de teste: sem dados ({str(e)[:80]})")
    if RETRO.exists():
        from zernio_retro import SLOTS
        itens = json.loads(RETRO.read_text(encoding="utf-8"))
        hoje = datetime.now(BRT).strftime("%Y-%m-%d")
        for pl in SLOTS:
            if not SLOTS[pl]:  # rede sem acervo (ex.: YouTube desde 07/12/2026)
                out.append(f"Acervo {pl}: desligado")
                continue
            agendados = sorted(i[pl]["when"] for i in itens if i.get(pl) and i[pl]["when"] >= hoje)
            if pl == "youtube":  # desde 09/12/2026: só entra o que passou de 1.000 views no TikTok
                out.append(f"Acervo youtube: {len(agendados)} agendados (só vídeo com 1.000+ views no TikTok, 1 por dia)")
                continue
            resta = sum(1 for i in itens if not i.get("skip") and not i.get(pl))
            # último dia com todos os horários cheios, contando de hoje (avulso de data especial não conta)
            por_dia = {}
            for w in agendados:
                por_dia[w[:10]] = por_dia.get(w[:10], 0) + 1
            dia = datetime.now(BRT).date() + timedelta(days=1)
            while por_dia.get(str(dia), 0) >= len(SLOTS[pl]):
                dia += timedelta(days=1)
            fim = dia - timedelta(days=1) + timedelta(days=resta / len(SLOTS[pl]))
            aviso = " · ACABANDO" if (fim - datetime.now(BRT).date()).days < 10 else ""
            out.append(f"Acervo {pl}: {len(agendados)} agendados, {resta} na fila, dias cheios até {fim:%d/%m}{aviso}")
    return "\n".join(out)


def main():
    snap = coletar()
    hist = json.loads(HIST.read_text(encoding="utf-8")) if HIST.exists() else []
    print(boletim(snap, hist[-1] if hist else None))
    if "--dry" not in sys.argv:
        HIST.write_text(json.dumps((hist + [snap])[-60:], ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
