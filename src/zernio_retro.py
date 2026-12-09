"""
Acervo do Morsa no YouTube Shorts e no TikTok (pedido do Tulio em 29/11/2026: "programa tudo
lá, retroativo também, mais de um por dia se precisar, bora bombar o YouTube").

Fonte: os reels do próprio Morsa em 2025, no formato cartão (frase nossa + cena), que somaram
15,9 mi de views no Instagram. Do maior para o menor. A Meta entrega o arquivo em até 360p;
aqui ele é ampliado para 1080x1920 e sobe na Release `zernio-retro`, de onde a Zernio busca na
hora de postar. Fica sempre `DAYS_AHEAD` dias agendados; o resto entra na rotina noturna.

  python3 src/zernio_retro.py build ARQUIVO.json   # monta data/zernio_retro.json
  python3 src/zernio_retro.py schedule              # agenda os horários livres
  python3 src/zernio_retro.py status
"""
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

ROOT = Path(__file__).parent.parent
BACKLOG = ROOT / "data" / "zernio_retro.json"
REPO = "tuliogama/morsa-digital-autoposter"
RELEASE_TAG = "zernio-retro"
BRT = timezone(timedelta(hours=-3))
DAYS_AHEAD = int(os.environ.get("RETRO_DAYS_AHEAD", "14"))
# Fora do reel das 11h (Instagram) e do horário em que o cartão do dia chega ao YouTube/TikTok.
# 30/11/2026: de 2 para 3 por dia nas duas redes. No 1º dia o acervo fez 1.358 e 1.148 views
# no YouTube e mediana de 1.973 no TikTok, contra 386 das fotos. No TikTok o 3º vídeo entra
# no lugar de 2 fotos do acervo (tiktok_photos.py), porque em out/2026 volume alto derrubou a
# mediana por post. Revisão marcada para 07/12 (tarefa "revisar-volume-morsa").
# 07/12/2026 (estudo das redes): no YouTube o acervo repostado fez mediana de 9 views e saiu;
# o canal recebe só os vídeos do Tulio (2 por dia, pelo repasse). No TikTok fica em 2 por dia,
# nos horários que renderam (14h e 20h30; o das 17h30 tinha mediana de 213 contra 7.115).
# 09/12/2026 (Tulio, sem vídeo novo gravado): "religa e coloca só o que deu certo lá". O YouTube
# volta com 1 por dia, às 19h30, e só recebe vídeo do acervo que já provou no TikTok: 1.000+ views
# depois de 48 h lá. No 1º lote (29/11 a 03/12) só 3 de 14 passaram de mil views no YouTube.
SLOTS = {"youtube": ["19:30"], "tiktok": ["14:00", "20:30"]}
YT_MIN_TIKTOK_VIEWS = int(os.environ.get("RETRO_YT_MIN_VIEWS", "1000"))
YT_MIN_HOURS = 48
# 04/12/2026: acervo pausado durante a CCXP26 para a cobertura ao vivo (ccxp_live.py) caber
# no limite de ~15 vídeos/24h do TikTok.
PAUSA = ("2026-12-04", "2026-12-06")

logger = logging.getLogger(__name__)

# Legenda de 2025 que fala de data ("estreia amanhã", "já nos cinemas") ficou velha. 30/11/2026:
# entrou o hype de lançamento ("tá chegando", "primeiro trailer", "chegará"), que escapava
_MES = r"(janeiro|fevereiro|março|abril|maio|junho|julho|agosto|setembro|outubro|novembro|dezembro)"
_DATED_RE = re.compile(r"(?<!até )(?<!de )\bhoje\b(?! em dia)|\bamanh[ãa]\b|\bontem\b|\bnesta (semana|sexta|quinta)|"
                       r"\bsemana que vem\b|\bestreia (hoje|amanh|nest|dia|em \d|no dia|na pr[óo]xima|semana)|"
                       r"\bestreou (hoje|ontem|nest)|\bnos cinemas\b|\bem cartaz\b|\bjá disponível\b|"
                       r"\bchega (aos|às) (cinemas|telas)|\bingressos?\b|\bpré-venda\b|"
                       r"\bt[áa] chegando|\bvem a[íi]\b|\bretorna\w* (às|aos) (telonas|cinemas)|"
                       r"\bj[áa] t[áa] dispon[íi]vel|\bser[áa] lan[çc]ad|\bchegar[áa]\b|\bvai estrear|"
                       r"\bganhou (mais um|um novo|novo|seu primeiro) trailer|\bprimeiro trailer|\bteaser\b|"
                       r"\bconseguir[áa]\b|\bnovo epis[óo]dio|\bacabou de ser (confirmad|anunciad|lan[çc]ad)|"
                       r"\bfeliz ano novo\b|\bsem data pra estreia|"
                       r"(estreia|chega|lança\w*|disponível|volta)[^.!?]{0,50}\b\d{1,2} de " + _MES,
                       re.IGNORECASE)


def _load() -> list[dict]:
    return json.loads(BACKLOG.read_text(encoding="utf-8")) if BACKLOG.exists() else []


def _save(items: list[dict]):
    BACKLOG.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")


def _clean(caption: str) -> str:
    from pt_names import fix_names
    from publishers.instagram import cap_hashtags
    text = re.sub(r"\s*[—–]\s*", ", ", caption or "")
    return cap_hashtags(fix_names(text)).strip()


def _title(caption: str) -> str | None:
    """Título do Short: a obra no começo e o gancho da legenda, sem inventar nada."""
    from reel_queue import JUDGE_MODEL, _groq_json
    try:
        out = _groq_json(
            JUDGE_MODEL,
            "Você dá título a um YouTube Short de um perfil brasileiro de cultura pop. Devolva JSON "
            "{\"titulo\": ...}: português do Brasil, de 30 a 90 caracteres, com o nome da obra ou do "
            "personagem que a legenda cita e o gancho da 1ª linha. Sem emoji, hashtag, aspas nem "
            "travessão. Só o que a legenda diz; não invente nada.",
            f"Legenda:\n{caption[:900]}", max_tokens=300)
    except Exception as e:
        logger.warning(f"sem título: {str(e)[:100]}")
        return None
    t = str(out.get("titulo", "")).strip().strip('"“”')
    return t if 20 <= len(t) <= 100 and not re.search(r"[#—–]", t) else None


def build(src: str) -> int:
    """Monta o acervo a partir da exportação de posts (id, caption, media_type, timestamp, views)."""
    from editorial_guard import hard_block
    posts = json.loads(Path(src).read_text(encoding="utf-8"))
    have = {i["ig_id"] for i in _load()}
    items = _load()
    reels = sorted((p for p in posts if p.get("media_type") == "VIDEO" and p.get("timestamp", "")[:4] == "2025"),
                   key=lambda p: -(p.get("views") or 0))
    for p in reels:
        if p["id"] in have:
            continue
        cap = p.get("caption") or ""
        reason = hard_block(cap) or ("datado" if _DATED_RE.search(cap.split("#")[0]) else None)
        items.append({"ig_id": p["id"], "views_ig": p.get("views") or 0, "posted_ig": p["timestamp"][:10],
                      "caption": _clean(cap), "skip": reason})
    _save(items)
    return sum(1 for i in items if not i.get("skip"))


def _media_url(ig_id: str) -> str | None:
    tok = os.environ["FB_ACCESS_TOKEN"]
    try:
        with urllib.request.urlopen(f"https://graph.facebook.com/v22.0/{ig_id}?fields=media_url"
                                    f"&access_token={tok}", timeout=20) as r:
            return json.loads(r.read()).get("media_url")
    except Exception:
        return None


def _host(item: dict) -> str:
    """Baixa da Meta, amplia para 1080x1920 e sobe na Release. Devolve a URL pública."""
    url = _media_url(item["ig_id"])
    if not url:
        raise ValueError("a Meta não entrega o arquivo (música licenciada)")
    if subprocess.run(["gh", "release", "view", RELEASE_TAG, "--repo", REPO], capture_output=True).returncode:
        subprocess.run(["gh", "release", "create", RELEASE_TAG, "--repo", REPO, "--title",
                        "Acervo para YouTube e TikTok", "--notes", "Reels de 2025 do Morsa (zernio_retro.py)"],
                       capture_output=True)
    with tempfile.TemporaryDirectory(prefix="morsa_retro_") as tmp:
        src, out = os.path.join(tmp, "src.mp4"), os.path.join(tmp, f"retro_{item['ig_id']}.mp4")
        subprocess.run(["curl", "-sfL", "-o", src, url], check=True, timeout=300)
        probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                "stream=width,height:format=duration", "-of", "csv=p=0", src],
                               capture_output=True, text=True).stdout.split()
        w, h = (int(x) for x in probe[0].split(",")[:2])
        dur = float(probe[1])
        if h <= w or dur > 179:
            raise ValueError(f"não serve para Short ({w}x{h}, {dur:.0f}s)")
        r = subprocess.run((["nice", "-n", "15"] if shutil.which("nice") else []) + ["ffmpeg", "-y", "-i", src, "-vf",
                            "scale=1080:1920:force_original_aspect_ratio=decrease:flags=lanczos,"
                            "pad=1080:1920:(ow-iw)/2:(oh-ih)/2:black,unsharp=5:5:0.6,setsar=1",
                            "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
                            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out],
                           capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError(r.stderr[-200:])
        r = subprocess.run(["gh", "release", "upload", RELEASE_TAG, out, "--repo", REPO, "--clobber"],
                           capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError(r.stderr[-200:])
    return f"https://github.com/{REPO}/releases/download/{RELEASE_TAG}/retro_{item['ig_id']}.mp4"


def _tiktok_views() -> dict:
    """Views no TikTok de cada post feito pela Zernio, pelo id do post (analytics, todas as páginas)."""
    views, page, pages = {}, 1, 1
    while page <= pages and page <= 10:
        req = urllib.request.Request(f"https://zernio.com/api/v1/analytics?platform=tiktok&limit=100&page={page}",
                                     headers={"Authorization": f"Bearer {os.environ['ZERNIO_API_KEY']}"})
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.loads(r.read())
        for p in data.get("posts", []):
            views[p.get("latePostId") or p["_id"]] = (p.get("analytics") or {}).get("views", 0)
        pages = (data.get("pagination") or {}).get("pages", 1)
        page += 1
    return views


def _provou_no_tiktok(item: dict, views: dict, now: datetime) -> bool:
    tt = item.get("tiktok")
    if not tt:
        return False
    if datetime.fromisoformat(tt["when"]).replace(tzinfo=BRT) > now - timedelta(hours=YT_MIN_HOURS):
        return False
    return views.get(tt["id"], 0) >= YT_MIN_TIKTOK_VIEWS


def schedule(days: int = DAYS_AHEAD) -> dict:
    from publishers import tiktok, youtube
    items = _load()
    now = datetime.now(BRT)
    taken = {pl: {i[pl]["when"] for i in items if i.get(pl)} for pl in SLOTS}
    stats = {"youtube": 0, "tiktok": 0, "pulados": 0}
    live = {"youtube": youtube.enabled(), "tiktok": tiktok.enabled()}
    tt_views = {}
    if live["youtube"] and SLOTS["youtube"]:
        try:
            tt_views = _tiktok_views()
        except Exception as e:  # sem dados do TikTok, o YouTube não recebe nada nesta rodada
            logger.warning(f"views do TikTok indisponíveis, YouTube fica para a próxima: {e}")
    for offset in range(days + 1):
        day = (now + timedelta(days=offset)).date()
        if PAUSA[0] <= str(day) <= PAUSA[1]:
            continue
        for pl, slots in SLOTS.items():
            if not live[pl]:
                continue
            for hhmm in slots:
                when = f"{day}T{hhmm}:00"
                if when in taken[pl] or datetime.fromisoformat(when).replace(tzinfo=BRT) < now + timedelta(minutes=30):
                    continue
                for item in items:
                    if item.get("skip") or item.get(pl):
                        continue
                    if pl == "youtube" and not _provou_no_tiktok(item, tt_views, now):
                        continue
                    try:
                        if not item.get("asset_url"):
                            item["asset_url"] = _host(item)
                        if pl == "youtube" and not item.get("title"):
                            item["title"] = _title(item["caption"]) or item["caption"].split("\n")[0][:95]
                        if pl == "youtube":
                            res = youtube.post_short(item["asset_url"], item["caption"], item["title"],
                                                     scheduled_for=when)
                        else:
                            res = tiktok.post_video(item["asset_url"], item["caption"], scheduled_for=when)
                    except Exception as e:
                        item["skip"] = str(e)[:150]
                        stats["pulados"] += 1
                        logger.warning(f"{item['ig_id']} pulado: {item['skip']}")
                        _save(items)
                        continue
                    item[pl] = {"id": res["id"], "status": res["status"], "when": when}
                    taken[pl].add(when)
                    stats[pl] += 1
                    _save(items)
                    logger.info(f"{pl} {when}: {item.get('title') or item['caption'][:60]}")
                    time.sleep(3)
                    break
    return stats


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "build":
        print(f"{build(sys.argv[2])} reels prontos para entrar")
    elif cmd == "schedule":
        print(schedule())
    else:
        items = _load()
        for pl in SLOTS:
            done = sorted(i[pl]["when"] for i in items if i.get(pl))
            print(f"{pl}: {len(done)} agendados/publicados, até {done[-1] if done else '-'}")
        print(f"restam {sum(1 for i in items if not i.get('skip') and not all(i.get(p) for p in SLOTS))} "
              f"| fora: {sum(1 for i in items if i.get('skip'))}")


if __name__ == "__main__":
    main()
