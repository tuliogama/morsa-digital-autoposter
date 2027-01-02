"""
Fila de Reels: o Mac abastece, o GitHub publica.

O YouTube bloqueia o IP do GitHub, então o download só funciona em casa. Para o
Mac não precisar estar ligado todo dia, ele baixa vários vídeos de uma vez
(`fill`), sobe para uma Release do GitHub e registra em data/reel_queue.json.
O CI publica um por dia a partir das 11h BRT (`publish`).

Fonte: SÓ uploads recentes dos canais oficiais abaixo (ID conferido à mão).
Legenda sempre nossa + crédito do canal.

Três tipos de item na fila:
  - fixo   (`scheduled_for`): sai naquele dia (Halloween, Natal, lançamentos).
  - fresh  (`kind: fresh`): lançamento novo achado pelo `fill`; fura a fila do acervo.
  - acervo (`kind: acervo`): trailers e cenas clássicas pré-mapeados em
    data/reel_plan.json (`premap`), na ordem do plano, para os dias sem os outros.

Uso:  python src/reel_queue.py fill | premap | audit | publish | due | status
"""
import json
import logging
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

logger = logging.getLogger("morsa.reel_queue")

BRT = timezone(timedelta(hours=-3))
ROOT = Path(__file__).parent.parent
RELEASE_TAG = "reel-queue"
REPO = os.environ.get("GITHUB_REPOSITORY", "tuliogama/morsa-digital-autoposter")

# Dois fluxos, um reel por dia de cada:
#   cenas — cenas, clipes e bastidores com legenda de pergunta ao fã. É o formato
#           dos maiores reels da conta (436 mil a 1,2 milhão de alcance em 2025).
#   main  — trailers: fixos por data, lançamentos e acervo.
# Horários: em 184 reels de nov/24 a out/25, os das 11h às 13h tiveram alcance
# 1,2x a mediana do mês (27 dos 35 acima de 10 mil); os das 17h às 19h, 0,6x.
STREAMS = {
    "cenas": {"queue": "reel_queue_cenas.json", "plan": "reel_plan_cenas.json", "slot": 11},
    "main":  {"queue": "reel_queue.json",       "plan": "reel_plan.json",       "slot": 13},
    # Só TikTok: não passa pelo Instagram. Agendado na Zernio por horário exato
    # (`schedule_tiktok`), então não depende dos crons atrasados do GitHub.
    "tiktok": {"queue": "reel_queue_tiktok.json", "plan": "reel_plan_tiktok.json", "slot": None},
}
IG_STREAMS = [name for name, cfg in STREAMS.items() if cfg["slot"] is not None]
# Meta do Tulio (09/10/2026): 10 vídeos por dia no TikTok por um mês, para puxar
# view e seguidor do nicho. São os 2 reels do Instagram (11h e 13h) + estes 8.
# O TikTok aceita ~15 posts/dia por conta via API.
# 13/10/2026: os dois da manhã (8h e 9h30) foram para 13h30 e 17h15, por sugestão da
# rotina de análise. 13h30 e não 13h: às 13h já entra no TikTok o reel principal do Instagram.
# Vídeos repostados no TikTok PAUSADOS em 22/10/2026 (decisão do Tulio): o TikTok os
# marca como "não original" e não recomenda; em 7 dias tiveram mediana de 4 views
# contra 37 das fotos. Religar com TIKTOK_VIDEOS=on (ex.: vídeo próprio do Tulio).
TIKTOK_VIDEOS = os.environ.get("TIKTOK_VIDEOS", "off") == "on"
TIKTOK_SLOTS_BRT = ["13:30", "15:00", "16:30", "17:15", "18:00", "19:30", "21:00", "22:30"]
TIKTOK_THEME_WINDOWS = {"halloween": ("10-24", "10-31"), "natal": ("12-20", "12-25")}
MIN_GAP_MIN = 90             # intervalo mínimo entre dois reels
# Plano Morsa (caminho B, aprovado pelo Tulio em 24/11/2026): 30 dias sem repost cru para
# a conta sair do rótulo de agregador do Instagram (regra de 30/04/2026). Até essa data o
# fluxo de trailers fica parado e o de cenas só publica vídeo com a pergunta na tela
# (`ig_hook`). Reel só de segunda a sexta: no histórico, fim de semana rende metade.
QUARANTINE_UNTIL = os.environ.get("REPOST_QUARANTINE_UNTIL", "2026-12-25")
REEL_WEEKDAYS_ONLY = os.environ.get("REEL_WEEKDAYS_ONLY", "on") == "on"


def _in_quarantine(day=None) -> bool:
    day = day or datetime.now(BRT).date()
    return day.isoformat() <= QUARANTINE_UNTIL


def use_stream(name: str):
    """Aponta o módulo para a fila, o plano e o horário de um fluxo."""
    global STREAM, QUEUE_PATH, PLAN_PATH, REEL_SLOT_BRT
    cfg = STREAMS[name]
    STREAM = name
    QUEUE_PATH = ROOT / "data" / cfg["queue"]
    PLAN_PATH = ROOT / "data" / cfg["plan"]
    REEL_SLOT_BRT = cfg["slot"]


use_stream(os.environ.get("REEL_STREAM") or "main")

FRESH_TARGET = int(os.environ.get("REEL_FRESH_TARGET", "3"))   # lançamentos novos em espera
PIN_GRACE_DAYS = 2           # fixo que perdeu o dia ainda sai até 2 dias depois
MAX_PER_CHANNEL = 2          # variedade: no máximo 2 pendentes do mesmo canal
MAX_AGE_DAYS = 30            # vídeo mais velho que isso não é mais novidade
MIN_SECONDS, MAX_SECONDS = 20, 210
# Instagram recomenda Reels de até 3 min desde jan/2025. Com 90s o trailer dublado de
# Vingadores: Doutor Destino (3min15s) saiu cortado na metade em 24/11/2026.
TRIM_SECONDS = 179
PREMAP_MAX_PER_RUN = int(os.environ.get("PREMAP_MAX_PER_RUN", "10"))   # por fluxo, por execução
PREMAP_PAUSE_SECONDS = int(os.environ.get("PREMAP_PAUSE_SECONDS", "70"))

# Canais oficiais conferidos em 06/10/2026 (ID + inscritos + selo). Handles
# parecidos podem ser falsos: @dcbrasil tinha 3 inscritos. Só adicionar por ID.
OFFICIAL_CHANNELS = {
    "UCItRs-h8YU1wRRfP637614w": "Marvel Brasil",
    "UCEOVI4AmQE01FDKNFunkV2w": "Warner Bros. Pictures Brasil",
    "UCR7ZwQz60rW9dK59Dirdc8w": "HBO Max Brasil",
    "UCc1l5mTmAv2GC_PXrBpqyKQ": "Netflix Brasil",
    "UC9NXpIA01HVRhYgcEbs80Nw": "Sony Pictures Brasil",
    "UCApaSzvP6jM9rfs8UbcqD1g": "Disney+ Brasil",
    "UCuNjvqjTzw9LcD9PVpTVWRA": "Prime Video Brasil",
    "UCgqD3GdUEfupsdY1kmFLIrw": "Paramount Brasil",
    "UCVc-JLY3Db6-O48y7TS4N7Q": "Crunchyroll Brasil",
    "UC6i4mzH3OPrZV0p64zoz-Ww": "PlayStation Brasil",
    "UC6VcWc1rAoWdBCM0JxrRQ3A": "Rockstar Games",
}

# Canais oficiais usados só no fluxo de cenas (conferidos em 06/10/2026: selo de
# verificado e de 1,1 a 23,8 milhões de inscritos). Ficam fora do `fill` porque
# publicam trailers em inglês. Falsos descartados: @DisneyChannelBR (2,5 mil),
# @AdultSwimBrasil (5), @SonyPicturesAnimation (11).
SCENE_CHANNELS = {
    "UCvC4D8onUfXzvjTOM-dBfEA": "Marvel Entertainment",
    "UCZGYJFUizSax-yElQaFDp5Q": "Star Wars",
    "UC_IRYSp4auq7hKLvziWVH6w": "Pixar",
    "UCq7OHvWO6Z3u-LztFdrcU-g": "Illumination",
    "UCgKkNPU2Ib7_TcyAl8M2S-w": "Warner Bros. Entertainment",
    "UC9YHyj7QSkkSg2pjQ7M8Khg": "Paramount Movies",
    "UCz97F7dMxBNOfGYu3rx8aCw": "Sony Pictures Entertainment",
    "UC2-BeLxzUBSs0uSrmzWhJuQ": "20th Century Studios",
    "UCX2M7xn-jMmq4KfX25TCTCA": "HBO Brasil",
    "UCP6nJ-Elnfnpjv6HQRsv1Cw": "Walt Disney Studios BR",
    "UCAnCxJ1Weh2pUAKJW0bro0Q": "Paramount+ Brasil",
}
ALL_OFFICIAL = {**OFFICIAL_CHANNELS, **SCENE_CHANNELS}

_WANTED_RE = re.compile(r"trailer|teaser|clipe|cena|sneak peek|primeiro olhar|first look",
                        re.IGNORECASE)
_UNWANTED_RE = re.compile(r"#shorts|ao vivo|live|podcast|entrevista|bastidores|making of|"
                          r"react|libras|audiodescrição|legendado|\bleg\b|pré-venda|"
                          r"prévia|episódio|"  # promo de episódio vence em dias
                          r"avaliações da imprensa", re.IGNORECASE)
MIN_VIEWS_GENERIC = 100_000  # fora das franquias fortes, só entra o que já provou interesse
_STRONG_CATS = {"dc", "marvel", "starwars", "anime_big", "gta", "game_big"}
# Trailer horizontal só fica com o horário das 13h se for destas franquias. Em 90 reels
# (06/10 a 18/11/2026) os trailers tiveram mediana de 165 views e, em novembro, nenhum
# passou de 150; os Shorts verticais em português, mediana de 228 e todos os picos
# (6,5 mil, 2,9 mil, 2,1 mil). Fora destas, o horário vai para um Short.
TRAILER_CATS = {"dc", "marvel", "starwars", "gta"}


# ── Estado da fila ──────────────────────────────────────────────────────────

def load_queue() -> list[dict]:
    try:
        return json.loads(QUEUE_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def save_queue(queue: list[dict]):
    QUEUE_PATH.write_text(json.dumps(queue, indent=2, ensure_ascii=False), encoding="utf-8")


def pending(queue: list[dict]) -> list[dict]:
    # `skip` fica na fila (com o motivo) para o premap não baixar o vídeo de novo
    return [q for q in queue if not q.get("posted") and not q.get("skip")]


def _is_short(q: dict) -> bool:
    return q.get("kind") == "cena" and q.get("layout") == "vertical"


# ── Mac: abastecer ──────────────────────────────────────────────────────────

def _channel_uploads(channel_id: str) -> list[dict]:
    """Uploads recentes pelo RSS público do canal (não depende de yt-dlp)."""
    url = f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=15) as r:
        root = ET.fromstring(r.read())
    ns = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015",
          "m": "http://search.yahoo.com/mrss/"}
    out = []
    for e in root.findall("a:entry", ns):
        stats = e.find("m:group/m:community/m:statistics", ns)
        out.append({
            "video_id": e.findtext("yt:videoId", "", ns),
            "title": e.findtext("a:title", "", ns),
            "published": e.findtext("a:published", "", ns),
            "description": (e.findtext("m:group/m:description", "", ns) or "")[:700],
            "views": int(stats.get("views", 0)) if stats is not None else 0,
        })
    return out


def find_candidates(queue: list[dict]) -> list[dict]:
    from content_generator import _categorize, _CATEGORY_TIER
    known = {q["video_id"] for q in queue}
    cutoff = datetime.now(timezone.utc) - timedelta(days=MAX_AGE_DAYS)
    found, seen_titles = [], set()
    for channel_id, channel in OFFICIAL_CHANNELS.items():
        try:
            uploads = _channel_uploads(channel_id)
        except Exception as e:
            logger.warning(f"RSS de {channel} falhou: {e}")
            continue
        for v in uploads:
            if v["video_id"] in known or not _WANTED_RE.search(v["title"]) \
                    or _UNWANTED_RE.search(v["title"]):
                continue
            if datetime.fromisoformat(v["published"]) < cutoff:
                continue
            cat = _categorize({"title": f"{v['title']} {channel}"})
            # games são a categoria de menor retorno da conta: só GTA entra como lançamento
            if cat in ("game_niche", "game_big") or (cat not in _STRONG_CATS and v["views"] < MIN_VIEWS_GENERIC):
                continue
            key = re.sub(r"\W+", "", v["title"].lower().split("|")[0])
            if key in seen_titles:
                continue
            seen_titles.add(key)
            found.append({**v, "channel": channel, "channel_id": channel_id,
                          "category": cat, "tier": _CATEGORY_TIER.get(cat, 4)})
    # Público mais engajado primeiro; dentro do tier, o mais visto
    found.sort(key=lambda v: (v["tier"], -v["views"]))
    return found


def _duration(video_id: str) -> int:
    from reel_downloader import _ytdlp
    r = _ytdlp(f"https://www.youtube.com/watch?v={video_id}", "--skip-download",
               "--print", "%(duration)s")
    try:
        return int(float(r.stdout.strip().splitlines()[-1]))
    except (ValueError, IndexError):
        return 0


def _upload_asset(path: str) -> str:
    if subprocess.run(["gh", "release", "view", RELEASE_TAG, "--repo", REPO],
                      capture_output=True).returncode != 0:
        subprocess.run(["gh", "release", "create", RELEASE_TAG, "--repo", REPO,
                        "--title", "Fila de Reels", "--notes",
                        "Vídeos de canais oficiais aguardando publicação."],
                       capture_output=True, check=True)
    r = subprocess.run(["gh", "release", "upload", RELEASE_TAG, path, "--repo", REPO, "--clobber"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"upload falhou: {r.stderr[-200:]}")
    return f"https://github.com/{REPO}/releases/download/{RELEASE_TAG}/{os.path.basename(path)}"


def _is_br_channel(channel: str) -> bool:
    return "Brasil" in channel or channel.endswith(" BR")


def _download(video_id: str, out_path: str) -> bool:
    """Até 1080 de LARGURA: pega o vertical 1080x1920 inteiro e o horizontal em 1080x608."""
    from reel_downloader import _ytdlp
    for attempt in range(3):          # o YouTube devolve 403 esporádico; retomar resolve
        r = _ytdlp(f"https://www.youtube.com/watch?v={video_id}",
                   "-f", "bv*[ext=mp4][width<=1080]+ba[ext=m4a]/b[ext=mp4][width<=1080]/b",
                   "--merge-output-format", "mp4", "-o", out_path)
        if "not a bot" in r.stderr:
            raise YouTubeBlocked(r.stderr.strip()[-160:])
        if r.returncode == 0 and os.path.exists(out_path):
            return True
        time.sleep(10)
    return False


def _pt_subtitles(video_id: str, workdir: str) -> str | None:
    """Legenda OFICIAL em português (nunca a automática), em .srt."""
    from reel_downloader import _ytdlp
    _ytdlp(f"https://www.youtube.com/watch?v={video_id}", "--skip-download", "--write-subs",
           "--sub-langs", "pt-BR,pt", "--convert-subs", "srt",
           "-o", os.path.join(workdir, "sub.%(ext)s"))
    found = sorted(Path(workdir).glob("sub*.srt"))
    return str(found[0]) if found else None


_BOLD_FONTS = (
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",       # macOS
    "C:/Windows/Fonts/arialbd.ttf",                             # Windows
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",     # Linux (GitHub Actions)
    str(Path(__file__).resolve().parent.parent / "assets" / "fonts" / "Montserrat.ttf"),
)


def _bold_font(size: int):
    """Arial Bold no Mac e no Windows; nas outras máquinas, a primeira que existir."""
    from PIL import ImageFont
    for path in _BOLD_FONTS:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    raise OSError("nenhuma fonte bold encontrada: " + ", ".join(_BOLD_FONTS))


def _render_cues(srt_path: str, workdir: str) -> list[tuple[str, float, float]]:
    """Desenha cada fala num PNG (o ffmpeg do Homebrew não tem filtro de legenda)."""
    from PIL import Image, ImageDraw, ImageFont
    font = _bold_font(46)

    def secs(t: str) -> float:
        h, m, rest = t.strip().split(":")
        return int(h) * 3600 + int(m) * 60 + float(rest.replace(",", "."))

    cues = []
    for block in re.split(r"\n\s*\n", Path(srt_path).read_text(encoding="utf-8", errors="replace")):
        lines = [l for l in block.strip().splitlines() if l.strip()]
        timing = next((l for l in lines if "-->" in l), None)
        if not timing:
            continue
        start, end = (secs(x.split()[0]) for x in timing.split("-->"))
        text = re.sub(r"<[^>]+>", "", " ".join(lines[lines.index(timing) + 1:])).strip()
        if not text or start >= TRIM_SECONDS:
            continue
        words, rows, row = text.split(), [], ""
        for w in words:                                  # quebra em linhas de até 940px
            if font.getlength(f"{row} {w}".strip()) > 940 and row:
                rows.append(row)
                row = w
            else:
                row = f"{row} {w}".strip()
        rows.append(row)
        img = Image.new("RGBA", (1080, 62 * len(rows) + 24), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        for i, r in enumerate(rows):
            x = (1080 - font.getlength(r)) / 2
            draw.text((x, 10 + 62 * i), r, font=font, fill="white", stroke_width=4, stroke_fill="black")
        png = os.path.join(workdir, f"cue_{len(cues):03d}.png")
        img.save(png)
        cues.append((png, start, min(end, TRIM_SECONDS)))
    return cues


def _render_hook(text: str, workdir: str) -> str:
    """Faixa com a pergunta ao fã (branco sobre tarja preta translúcida), 1080 de largura."""
    from PIL import Image, ImageDraw, ImageFont
    font = _bold_font(62)
    rows, row = [], ""
    for w in text.split():
        if font.getlength(f"{row} {w}".strip()) > 900 and row:
            rows.append(row)
            row = w
        else:
            row = f"{row} {w}".strip()
    rows.append(row)
    height = 84 * len(rows) + 44
    img = Image.new("RGBA", (1080, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    width = max(font.getlength(r) for r in rows) + 80
    draw.rounded_rectangle([(1080 - width) / 2, 0, (1080 + width) / 2, height], radius=28, fill=(0, 0, 0, 170))
    for i, r in enumerate(rows):
        draw.text(((1080 - font.getlength(r)) / 2, 18 + 84 * i), r, font=font, fill="white")
    path = os.path.join(workdir, "hook.png")
    img.save(path)
    return path


def _hook_text(meta: dict) -> str | None:
    """
    Pergunta curta para pôr na tela. O modelo devolve a obra/personagem copiado do
    título e a pergunta; só vale se esse nome estiver mesmo no título (o modelo
    menor escrevia "Cersi" e inventava contexto). None se não sair algo utilizável.
    """
    from content_generator import has_template_echo
    try:
        out = _groq_json(
            JUDGE_MODEL,
            "Você escreve o texto que aparece NA TELA de um vídeo curto de cultura pop de um "
            "perfil brasileiro. Devolva JSON {\"nome\": ..., \"pergunta\": ...}.\n"
            "\"nome\": só o nome próprio da obra ou do personagem que está no título, de 1 a 3 "
            "palavras, sem emoji nem hashtag (ex.: título \"CERSEI VENDO UM DRAGÃO PELA PRIMEIRA "
            "VEZ EM #GOT\" → nome \"Cersei\"; título \"🍌 ESSES MINIONS APRONTAM 🍌\" → nome "
            "\"Minions\").\n"
            "\"pergunta\": pergunta ao fã em português do Brasil, no máximo 42 caracteres, que "
            "contenha o nome e divida opiniões ou puxe memória (ex.: \"Cersei mereceu esse "
            "susto?\", \"Minions ou Gru: quem é melhor?\", \"Rock Lee ou Gaara, quem ganha?\"). "
            "Sem emoji, aspas, hashtag ou travessão. Não acrescente detalhes que não estão no título.",
            f"Título do vídeo: {meta['title']}\nCanal: {meta['channel']}", max_tokens=300)
    except Exception as e:
        logger.warning(f"Sem texto de tela: {str(e)[:120]}")
        return None
    name, text = str(out.get("nome", "")).strip(), str(out.get("pergunta", "")).strip().strip('"“”')
    ok = (3 <= len(name) <= 30 and name.lower() in meta["title"].lower() and name.lower() in text.lower()
          and 8 <= len(text) <= 48 and text.endswith("?") and "#" not in text
          and not has_template_echo(text))
    return text if ok else None


def _prepare_video(video_id: str, workdir: str, burn_subs: bool = False,
                   hook_text: str = None) -> tuple[str, str]:
    """
    Baixa e deixa em 1080x1920 com logo, no máximo TRIM_SECONDS.
    Vertical nativo (Shorts) fica em tela cheia; horizontal vai no meio com fundo
    desfocado. Devolve (arquivo, "vertical" | "horizontal").
    """
    from reel_downloader import _make_round_logo, LOGO_TOP
    raw = os.path.join(workdir, f"raw_{video_id}.mp4")
    if not _download(video_id, raw):
        raise RuntimeError("download falhou")
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=width,height", "-of", "csv=p=0", raw], capture_output=True, text=True)
    width, height = (int(x) for x in probe.stdout.strip().split(",")[:2])
    vertical = height > width

    cues = []
    if burn_subs:
        srt = _pt_subtitles(video_id, workdir)
        if not srt:
            raise ValueError("legenda oficial em português não baixou")
        cues = _render_cues(srt, workdir)

    if vertical:
        graph = ("[0:v]scale=1080:1920:force_original_aspect_ratio=decrease,"
                 "pad=1080:1920:(ow-iw)/2:(oh-ih)/2:black,setsar=1[base];")
        cue_y = "H-h-520"            # acima da legenda e dos botões do Instagram
    else:
        graph = ("[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
                 "boxblur=40:6[bg];[0:v]scale=1080:-2[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1[base];")
        cue_y = "1300"               # na faixa desfocada, logo abaixo do vídeo
    graph += f"[base][1:v]overlay=W-w-20:{LOGO_TOP}[v0]"
    inputs = ["-i", raw, "-i", str(_make_round_logo())]
    layers = [(png, start, end, cue_y) for png, start, end in cues]
    if hook_text:
        # pergunta nossa fixa no alto do vídeo: é o que faz o repost virar conteúdo da Morsa
        layers.append((_render_hook(hook_text, workdir), 0, TRIM_SECONDS, "250"))
    for i, (png, start, end, y) in enumerate(layers):
        inputs += ["-i", png]
        graph += (f";[v{i}][{i + 2}:v]overlay=0:{y}:enable='between(t,{start:.2f},{end:.2f})'[v{i + 1}]")
    cues = layers
    out = os.path.join(workdir, f"{video_id}.mp4")
    r = subprocess.run(["ffmpeg", "-y", *inputs, "-filter_complex", graph,
                        "-map", f"[v{len(cues)}]", "-map", "0:a?", "-t", str(TRIM_SECONDS),
                        "-c:v", "libx264", "-preset", "fast", "-crf", "20", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg falhou: {r.stderr[-300:]}")
    return out, "vertical" if vertical else "horizontal"


_PROMO_TITLE_RE = re.compile(r"nos cinemas|em cartaz|ingresso|pré-venda|pré-estreia|"
                             r"já disponível|assista agora|estreia (dia|em|hoje)|"
                             r"in theaters|in cinemas|now playing|get tickets|only in", re.IGNORECASE)


def _is_fresh(q: dict) -> bool:
    return q.get("kind", "fresh") == "fresh" and not q.get("scheduled_for")


# Programa de apresentador (Disney Talks, Gaveta, entrevista, análise, "3 motivos") não
# entra: é o rosto de outra pessoa falando, não cena, teaser ou trailer. O Tulio mandou
# tirar em 13/10/2026 ("muito ruim... são outros rostos de pessoas que estamos pegando").
_TALK_SHOW_RE = re.compile(r"disney ?talks|\bgaveta\b", re.IGNORECASE)            # título ou descrição
_TALK_TITLE_RE = re.compile(
    r"entrevista com|aul[aã]o\b|bate-?papo|podcast|\breacts?\b|reagindo|an[aá]lise\b|painel\b|"
    r"\d+ (motivos|curiosidades|fatos)|motivos pr?a|curiosidades|expectativas|desafio\b|\bquiz\b|"
    r"conex[aã]o emp[aá]tica|teorias? (para|de|sobre)\b", re.IGNORECASE)


def is_talk_show(meta: dict) -> bool:
    title = meta.get("title", "")
    return bool(_TALK_TITLE_RE.search(title)
                or _TALK_SHOW_RE.search(title + " " + meta.get("description", "")[:800]))


def _add_item(queue: list[dict], video_id: str, meta: dict, **extra) -> dict:
    """Baixa, converte, sobe e registra um vídeo na fila (salva a cada item)."""
    # Chamada de bilheteria ("25 de junho, somente nos cinemas") envelhece mal e não
    # é cena: fora dos fluxos de cenas e do TikTok.
    if STREAM != "main" and _PROMO_TITLE_RE.search(meta["title"]):
        raise ValueError("chamada de bilheteria/estreia, não é cena")
    if is_talk_show(meta):
        raise ValueError("programa de apresentador (Disney Talks e afins), não é cena nem trailer")
    # O filtro da legenda não via o vídeo em si: em 18/11/2026 saiu o trailer do
    # documentário da Suzane von Richthofen (crime real).
    from editorial_guard import check
    ok, why = check(meta["title"], meta.get("description", ""))
    if not ok:
        raise ValueError(f"fora da linha editorial: {why}")
    # Português primeiro: canal brasileiro (dublado ou legendado na origem) ou
    # legenda oficial em PT queimada no vídeo. Sem nenhum dos dois, não entra.
    # Exceção: Rockstar, cujos trailers não têm versão em português.
    burn = False
    if not _is_br_channel(meta["channel"]):
        if meta.get("pt_subs"):
            burn = True
        elif meta["channel"] != "Rockstar Games":
            raise ValueError("sem versão em português (canal estrangeiro, sem legenda oficial PT)")
    # Teste A/B no TikTok (desde 11/10/2026): metade dos vídeos novos leva uma
    # pergunta nossa na tela, metade vai como veio. A revisão noturna compara.
    hook = None
    if STREAM == "tiktok" and len(queue) % 2 == 0:
        hook = _hook_text(meta)
    extra["hook_text"] = hook
    with tempfile.TemporaryDirectory(prefix="morsa_queue_") as tmp:
        path, layout = _prepare_video(video_id, tmp, burn_subs=burn, hook_text=hook)
        asset_url = _upload_asset(path)
    extra.setdefault("layout", layout)
    extra.setdefault("lang", "pt" if _is_br_channel(meta["channel"]) else ("pt-legenda" if burn else "en"))
    item = {
        "video_id": video_id, "title": meta["title"], "channel": meta["channel"],
        "channel_id": meta["channel_id"], "category": meta["category"],
        "description": meta["description"], "published": meta["published"],
        "youtube_url": f"https://www.youtube.com/watch?v={video_id}",
        "asset_url": asset_url, "added_at": datetime.now(BRT).isoformat(),
        "posted": False, **extra,
    }
    queue.append(item)
    save_queue(queue)
    return item


def fill() -> int:
    """Lançamentos novos dos canais oficiais (mantém FRESH_TARGET em espera)."""
    queue = load_queue()
    fresh = [q for q in pending(queue) if _is_fresh(q) and q.get("category") in TRAILER_CATS]
    per_channel = {}
    for q in fresh:
        per_channel[q["channel_id"]] = per_channel.get(q["channel_id"], 0) + 1
    missing = FRESH_TARGET - len(fresh)
    logger.info(f"Fila: {len(pending(queue))} pendentes ({len(fresh)} lançamentos, alvo {FRESH_TARGET})")
    if missing <= 0:
        return 0

    added = 0
    for c in find_candidates(queue):
        if added >= missing:
            break
        if per_channel.get(c["channel_id"], 0) >= MAX_PER_CHANNEL or c["category"] not in TRAILER_CATS:
            continue
        seconds = _duration(c["video_id"])
        if seconds == 0:
            logger.warning("Sem duração (YouTube pode ter bloqueado o IP) — parando o fill")
            break
        if not MIN_SECONDS <= seconds <= MAX_SECONDS:
            logger.info(f"Fora da duração ({seconds}s): {c['title'][:60]}")
            continue
        try:
            _add_item(queue, c["video_id"], c, kind="fresh")
        except Exception as e:
            logger.warning(f"Pulando {c['title'][:60]}: {e}")
            continue
        per_channel[c["channel_id"]] = per_channel.get(c["channel_id"], 0) + 1
        added += 1
        logger.info(f"+ [{c['category']}] {c['channel']}: {c['title'][:70]}")
    logger.info(f"Adicionados: {added} | pendentes agora: {len(pending(queue))}")
    return added


class YouTubeBlocked(RuntimeError):
    """O YouTube pediu "confirme que você não é um robô": parar e tentar outro dia."""


def _video_meta(video_id: str) -> dict:
    """Metadados reais do vídeo; recusa qualquer canal fora da lista oficial."""
    from reel_downloader import _ytdlp
    from content_generator import _categorize
    url = f"https://www.youtube.com/watch?v={video_id}"
    r = _ytdlp(url, "--skip-download", "--dump-json", "--extractor-args", "youtube:lang=pt")
    if not r.stdout.strip() and "not a bot" not in r.stderr:
        # com lang=pt o yt-dlp às vezes devolve "vídeo não está disponível" à toa
        r = _ytdlp(url, "--skip-download", "--dump-json")
    if "not a bot" in r.stderr or "confirm you" in r.stderr:
        raise YouTubeBlocked(r.stderr.strip()[-160:])
    if not r.stdout.strip():
        raise ValueError(f"sem metadados: {r.stderr.strip()[-120:]}")
    v = json.loads(r.stdout)
    if v.get("channel_id") not in ALL_OFFICIAL:
        raise ValueError(f"canal fora da lista oficial: {v.get('channel')}")
    channel = ALL_OFFICIAL[v["channel_id"]]
    up = v.get("upload_date", "")
    return {
        "title": v["title"], "channel": channel, "channel_id": v["channel_id"],
        "category": _categorize({"title": f"{v['title']} {channel}"}),
        "description": (v.get("description") or "")[:700],
        "published": f"{up[:4]}-{up[4:6]}-{up[6:8]}" if len(up) == 8 else "",
        "duration": int(v.get("duration") or 0),
        "pt_subs": any(k.lower().startswith("pt") for k in (v.get("subtitles") or {})),
    }


# Bastidores, making of e dublagem: o Tulio apontou em 13/10/2026 que esse conteúdo
# engaja muito, principalmente em reel. Não é programa de apresentador (esse segue
# barrado em is_talk_show): é o elenco, a equipe e os dubladores trabalhando.
_BACKSTAGE_RE = re.compile(
    r"bastidor|backstage|making of|por tr[aá]s d[aeo]s? |dublag|dublador|dublando|"
    r"behind the scenes|featurette|erros de grava|bloopers?|cenas? deletada", re.IGNORECASE)
BACKSTAGE_QUERIES = ("bastidores", "dublagem", "making of")
BACKSTAGE_MAX_SECONDS = 240          # o vídeo é cortado em TRIM_SECONDS; acima disso o corte fica sem sentido


def find_backstage(max_new: int = 60) -> int:
    """
    Procura bastidores nos canais oficiais brasileiros e põe no começo dos planos de
    cenas (2 de cada 3) e do TikTok (1 de cada 3). Só consulta títulos: o download é
    do premap, no ritmo de sempre.
    """
    from reel_downloader import _ytdlp
    known, stock = set(), 0
    for name in STREAMS:
        use_stream(name)
        queue = load_queue()
        known |= {q["video_id"] for q in queue}
        done = {q["video_id"] for q in queue if q.get("posted")}
        if PLAN_PATH.exists():
            plan = json.loads(PLAN_PATH.read_text(encoding="utf-8"))
            known |= {p["video_id"] for p in plan}
            stock += sum(1 for p in plan if p.get("theme") == "bastidores" and p["video_id"] not in done)
    if stock >= 15:
        logger.info(f"bastidores: {stock} em estoque, sem busca nova")
        return 0
    try:
        known |= set(json.loads((ROOT / "data" / "reel_rejected.json").read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    found, seen_titles = [], set()
    for channel_id, channel in ALL_OFFICIAL.items():
        if not _is_br_channel(channel):
            continue
        start = len(found)
        for query in BACKSTAGE_QUERIES:
            if len(found) - start >= 12:           # no máximo 12 por canal, para variar
                break
            r = _ytdlp("--flat-playlist", "--playlist-end", "30", "-J",
                       f"https://www.youtube.com/channel/{channel_id}/search?query={query}")
            if "not a bot" in r.stderr or "confirm you" in r.stderr:
                logger.warning("YouTube bloqueou a busca de bastidores — parando")
                break
            try:
                entries = json.loads(r.stdout).get("entries") or []
            except ValueError:
                continue
            for e in entries:
                title, vid = e.get("title") or "", e.get("id")
                key = re.sub(r"\W+", "", title.lower())[:40]
                if (not vid or vid in known or key in seen_titles or not _BACKSTAGE_RE.search(title)
                        or is_talk_show({"title": title}) or _PROMO_TITLE_RE.search(title)
                        or not 12 <= (e.get("duration") or 0) <= BACKSTAGE_MAX_SECONDS):
                    continue
                if len(found) - start >= 12:
                    break
                known.add(vid); seen_titles.add(key)
                found.append({"video_id": vid, "theme": "bastidores", "_t": f"{channel}: {title}"})
            time.sleep(4)
    # franquias de maior retorno primeiro (mesma ordem de prioridade do feed)
    from content_generator import _categorize, _CATEGORY_TIER
    found.sort(key=lambda f: _CATEGORY_TIER.get(_categorize({"title": f["_t"]}), 4))
    found = found[:max_new]
    split = {"cenas": [f for i, f in enumerate(found) if i % 3 != 2],
             "tiktok": [f for i, f in enumerate(found) if i % 3 == 2]}
    for name, items in split.items():
        use_stream(name)
        plan = json.loads(PLAN_PATH.read_text(encoding="utf-8"))
        new = [{k: v for k, v in f.items() if k != "_t"} for f in items]
        PLAN_PATH.write_text(json.dumps(new + plan, indent=1, ensure_ascii=False), encoding="utf-8")
        for f in items:
            logger.info(f"[{name}] bastidores + {f['_t'][:90]}")
    return len(found)


def premap() -> int:
    """
    Baixa e enfileira o que falta de PLAN_PATH, no máximo PREMAP_MAX_PER_RUN por
    execução e com pausa entre vídeos. Em 06/10/2026, ~35 downloads seguidos
    fizeram o YouTube bloquear o IP de casa; ao primeiro sinal de bloqueio, para.
    """
    plan = json.loads(PLAN_PATH.read_text(encoding="utf-8"))
    queue = load_queue()
    known = {q["video_id"] for q in queue}
    # Recusados em definitivo (bilheteria, canal fora da lista, sem português) ficam
    # anotados: sem isso cada rodada reconsultava o YouTube por centenas de vídeos
    # que nunca vão entrar.
    rejected_path = ROOT / "data" / "reel_rejected.json"
    try:
        rejected = json.loads(rejected_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        rejected = {}
    todo = [p for p in plan if p["video_id"] not in known and p["video_id"] not in rejected]
    batch = todo[:PREMAP_MAX_PER_RUN]
    logger.info(f"[{STREAM}] plano: {len(plan)} itens, {len(todo)} faltando, {len(batch)} nesta execução")
    added = 0
    for n, p in enumerate(batch, 1):
        if n > 1:
            time.sleep(PREMAP_PAUSE_SECONDS)
        try:
            meta = _video_meta(p["video_id"])
            extra = {"kind": "acervo" if STREAM == "main" else "cena", "plan_order": plan.index(p)}
            if p.get("theme") and not p.get("scheduled_for"):
                extra["theme"] = p["theme"]
            if p.get("scheduled_for"):
                extra.update(scheduled_for=p["scheduled_for"], theme=p.get("theme", ""))
            _add_item(queue, p["video_id"], meta, **extra)
            added += 1
            logger.info(f"[{n}/{len(batch)}] + {p.get('scheduled_for', 'sequência')} | "
                        f"{meta['channel']}: {meta['title'][:60]}")
        except YouTubeBlocked as e:
            logger.warning(f"YouTube bloqueou o IP — parando por hoje ({e})")
            break
        except ValueError as e:
            if any(k in str(e) for k in ("bilheteria", "fora da lista oficial", "sem versão em português",
                                         "programa de apresentador", "fora da linha editorial:")) \
                    and "indisponível" not in str(e):
                rejected[p["video_id"]] = str(e)[:80]
                rejected_path.write_text(json.dumps(rejected, indent=1, ensure_ascii=False), encoding="utf-8")
            logger.warning(f"[{n}/{len(batch)}] FALHOU {p['video_id']}: {str(e)[:150]}")
        except Exception as e:
            logger.warning(f"[{n}/{len(batch)}] FALHOU {p['video_id']}: {str(e)[:150]}")
    logger.info(f"[{STREAM}] pré-mapeados: {added} | ainda faltam {len(todo) - added}")
    return added


# ── CI: publicar ────────────────────────────────────────────────────────────

def _minutes_since_last_reel() -> float:
    token, ig = os.environ["FB_ACCESS_TOKEN"], os.environ["IG_USER_ID"]
    url = (f"https://graph.facebook.com/v19.0/{ig}/media"
           f"?fields=id,timestamp,media_type&limit=15&access_token={token}")
    with urllib.request.urlopen(url, timeout=15) as r:
        media = json.loads(r.read()).get("data", [])
    from trial_reels import trial_ids
    trial = trial_ids()          # reel de teste só vai para não seguidor: não conta no intervalo
    times = [datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z")
             for m in media if m.get("media_type") == "VIDEO" and m.get("id") not in trial]
    if not times:
        return 1e9
    return (datetime.now(timezone.utc) - max(times)).total_seconds() / 60


# CCXP26 (04 a 06/12/2026, pedido do Tulio: "manter os reels programados mas como reels
# teste, que passando a CCXP jogo no perfil"): o reel da fila sai só para não seguidor e não
# disputa espaço com os vídeos dele do evento; por isso o intervalo entre reels não vale.
REELS_TESTE = ("2026-12-04", "2026-12-06")


def _em_teste(now=None) -> bool:
    d = (now or datetime.now(BRT)).strftime("%Y-%m-%d")
    return REELS_TESTE[0] <= d <= REELS_TESTE[1]


def is_due() -> tuple[bool, str]:
    """Um reel por dia por fluxo, a partir do horário do fluxo."""
    now = datetime.now(BRT)
    queue = load_queue()
    n = len(pending(queue))
    tag = f"[{STREAM}]"
    if _pick_next(queue, branded_only=True) is None:
        return False, f"{tag} fila sem item pronto para hoje (o Mac precisa abastecer ou pôr a pergunta na tela)"
    if os.environ.get("REEL_FORCE") == "true":
        # Forçar serve para tirar na hora um vídeo próprio do Túlio (kind "proprio").
        # O workflow roda os dois fluxos: sem esta trava, o fluxo que já publicou hoje
        # (ou o de trailers, em quarentena) soltaria junto um item comum da fila.
        pick = _pick_next(queue, branded_only=True) or {}
        posted_today = any(q.get("posted_at", "")[:10] == now.date().isoformat() for q in queue)
        if pick.get("kind") != "proprio" and (posted_today or (STREAM == "main" and _in_quarantine(now.date()))):
            return False, f"{tag} forçado, mas o próximo da fila não é vídeo próprio e o fluxo já saiu hoje ou está em quarentena"
        return True, f"{tag} forçado manualmente ({n} na fila)"
    if STREAM == "main" and _in_quarantine(now.date()):
        return False, f"{tag} trailers parados até {QUARANTINE_UNTIL} (quarentena de repost)"
    if REEL_WEEKDAYS_ONLY and now.weekday() >= 5 and os.environ.get("REEL_FORCE") != "true":
        return False, f"{tag} fim de semana, sem reel"
    slot_h = REEL_SLOT_BRT
    from slot_gate import em_teste_volume, TESTE_REEL_BRT
    teste_volume = em_teste_volume(now)
    pick = _pick_next(queue, branded_only=True) or {}
    if teste_volume and pick.get("kind") != "proprio":
        # Teste de volume (ver slot_gate): 1 reel automático por dia, no fim da tarde, e só
        # se nenhum outro reel saiu no dia. Vídeo próprio e item com a data de hoje mantêm o horário.
        if STREAM == "main":
            return False, f"{tag} teste de volume: trailers parados"
        if pick.get("scheduled_for") != now.date().isoformat():
            slot_h = TESTE_REEL_BRT
    if now.hour < slot_h:
        return False, f"{tag} {now:%H:%M} BRT, antes das {slot_h}h"
    if any(q.get("posted_at", "")[:10] == now.date().isoformat() for q in queue):
        return False, f"{tag} já saiu hoje"
    try:
        gap = _minutes_since_last_reel()
    except Exception as e:
        return False, f"{tag} falha ao consultar o Instagram ({e})"
    if _em_teste(now):
        return True, f"{tag} reel devido como reel de teste (CCXP26, {n} na fila)"
    if gap < MIN_GAP_MIN:
        return False, f"{tag} último reel há {gap:.0f} min (mínimo {MIN_GAP_MIN})"
    # 27/11/2026: a publicação estourou o tempo depois de o reel sair, a fila não marcou e o
    # watchdog publicou de novo. Reel no Instagram depois do horário deste fluxo = já saiu.
    if teste_volume and pick.get("kind") != "proprio" and gap < now.hour * 60 + now.minute:
        return False, f"{tag} teste de volume: já saiu reel hoje (há {gap:.0f} min)"
    slot = now.replace(hour=slot_h, minute=0, second=0, microsecond=0)
    if gap < (now - slot).total_seconds() / 60:
        return False, f"{tag} já tem reel no Instagram hoje depois das {REEL_SLOT_BRT}h (há {gap:.0f} min)"
    return True, f"{tag} reel devido ({n} na fila)"


def _pick_next(queue: list[dict], today=None, branded_only: bool = False) -> dict | None:
    """Fixo do dia → trailer novo de franquia forte → Short vertical → acervo."""
    today = today or datetime.now(BRT).date()
    todo = pending(queue)
    if branded_only and STREAM == "cenas" and _in_quarantine(today):
        todo = [q for q in todo if q.get("ig_hook") or q.get("asset_url_cartao") or q.get("kind") == "proprio"]

    def days_late(q):
        return (today - datetime.strptime(q["scheduled_for"], "%Y-%m-%d").date()).days

    pinned = [q for q in todo if q.get("scheduled_for") and 0 <= days_late(q) <= PIN_GRACE_DAYS]
    if pinned:
        return min(pinned, key=days_late)
    fresh = [q for q in todo if _is_fresh(q) and q.get("category") in TRAILER_CATS]
    if fresh:
        posted = sorted((q for q in queue if q.get("posted")), key=lambda q: q.get("posted_at", ""))
        last_cat = posted[-1]["category"] if posted else None
        return next((q for q in fresh if q["category"] != last_cat), fresh[0])
    acervo = sorted((q for q in todo if not q.get("scheduled_for") and not _is_fresh(q)),
                    key=lambda q: q.get("plan_order", 0))
    # Horizontal (trailer de acervo, featurette de bastidores) só quando acabar o vertical:
    # em 16 reels horizontais de cena, nenhum passou de 500 views.
    shorts = [q for q in acervo if _is_short(q)]
    if shorts:
        acervo = shorts
    # Bastidores dia sim, dia não: entram com força sem virar a única coisa do fluxo
    back = [q for q in acervo if q.get("theme") == "bastidores"]
    rest = [q for q in acervo if q.get("theme") != "bastidores"]
    if back and rest:
        posted = sorted((q for q in queue if q.get("posted")), key=lambda q: q.get("posted_at", ""))
        last_was_back = bool(posted) and posted[-1].get("theme") == "bastidores"
        return rest[0] if last_was_back else back[0]
    return acervo[0] if acervo else None


_THEME_NOTES = {
    "halloween": "Este Reel faz parte do especial de Halloween da Morsa.",
    "natal": "Este Reel faz parte do especial de Natal da Morsa.",
    "ano_novo": "Este Reel é da virada de ano da Morsa.",
    "vingadores": "Este Reel faz parte do aquecimento da Morsa para o novo filme dos Vingadores.",
    "gta": "Este Reel faz parte da contagem da Morsa para GTA VI.",
    "bastidores": "Este Reel é de BASTIDORES (gravação, making of ou dublagem): fale de quem faz a obra "
                  "acontecer e pergunte ao fã sobre isso. Não é cena do filme.",
    "criancas": "Este Reel é do especial de Dia das Crianças da Morsa (12 de outubro).",
    "animacao": "Este Reel é do Dia Internacional da Animação (28 de outubro).",
}


def _age_note(item: dict) -> str:
    """Vídeo antigo é relembrança, nunca notícia."""
    try:
        published = datetime.fromisoformat(item["published"][:10]).date()
    except ValueError:
        return ""
    days = (datetime.now(BRT).date() - published).days
    if days <= 60:
        return ""
    return (f"ATENÇÃO: o vídeo foi publicado pelo canal em {published:%m/%Y}. NÃO é novidade: "
            "escreva como relembrança (\"relembre\", \"vale rever\"), nunca como lançamento, "
            "e não diga que algo \"chegou\", \"saiu\" ou \"estreia em breve\". A obra já foi "
            "lançada: não especule sobre o que \"vai\" acontecer nela; pergunte ao fã o que "
            "achou ou qual a lembrança dele.\n")


# Molde tirado dos maiores reels da conta: pergunta ao fã na 1ª linha, contexto
# curto em voz de fã, chamada para comentar.
HOOK_SYSTEM = """Você é o social media da Morsa Digital, canal brasileiro de cultura pop/nerd.
Escreve legendas para Reels de CENAS, clipes e bastidores de filmes, séries e animações.
O objetivo é fazer o fã comentar.

ESTRUTURA OBRIGATÓRIA:

[LINHA 1: uma pergunta direta ao fã, até 90 caracteres, com o nome da obra ou do personagem. Sem emoji no início. Exemplos do tom: "Você lembrava dessa cena ou tá descobrindo agora?", "Concorda? Ou vai defender outro Aranha?", "Tem como isso perder a graça?"]

[linha em branco]

[2 ou 3 linhas de contexto em voz de fã: por que essa cena marcou, o que ela tem de especial.]

[linha em branco]

[1 linha chamando para comentar. Varie: "Comenta aí...", "Qual é a sua...", "Marca aquele amigo que..."]

[linha em branco]

#hashtags (4 específicas da obra e dos personagens + #MorsaDigital, 5 no total)

REGRAS:
- Português do Brasil, informal, como um fã escreve. Nada de tom de release.
- Use só o que está nos fatos fornecidos e no título. Não invente elenco, datas, bilheteria, bastidores ou curiosidades.
- No contexto, fale de sentimento e memória do fã, não de fatos da obra: nada de lugares, episódios, números, anos, objetos ou acontecimentos que não estejam escritos nos fatos fornecidos. Detalhe "de cabeça" sai errado.
- Você NÃO assistiu ao vídeo. Não afirme o que acontece na cena: quem enfrenta quem, quem vence, quem aparece além dos nomes que estão no título, falas ou golpes. Fale da obra e dos personagens citados no título, e deixe a cena para quem assiste.
- Nunca use travessão.
- Sem hashtag genérica (#Cinema, #Filmes, #Trailer).
- Nomes de filmes e personagens como o público brasileiro conhece (Homem de Ferro, Doutor Estranho, Homem-Aranha: Através do Aranhaverso), mesmo que o título do vídeo esteja em inglês.
- A pergunta da linha 1 tem que dividir opiniões ou puxar memória: melhor ou pior, quem ganha, lembra ou não lembra, concorda ou não. Pergunta morna ("quem mais gostou?") não serve.
- Nada de frase de enchimento como "vale dar o play", "vale a pena rever", "arrepia qualquer fã"."""


from pt_names import PROMPT_RULE
HOOK_SYSTEM += PROMPT_RULE


class CaptionUnavailable(RuntimeError):
    """O modelo não respondeu (limite da Groq: 1.000 chamadas/dia, 8 mil tokens/min)."""


def _caption(item: dict) -> str:
    from content_generator import REEL_TRAILER_SYSTEM, _call_groq, _strip_ai_tells, _cap_hashtags
    from editorial import _with_credit
    trailer = STREAM == "main" and item.get("kind") != "cena"
    system = REEL_TRAILER_SYSTEM if trailer else HOOK_SYSTEM
    user_msg = (
        f"Escreva a legenda para o Reel: {item['title']}\n\n"
        f"{_age_note(item)}{_THEME_NOTES.get(item.get('theme', ''), '')}\n"
        f"FATOS VERIFICADOS (descrição oficial do canal {item['channel']}) — use APENAS estes, "
        f"nunca invente elenco, data ou enredo:\n{item['description']}\n\n"
        "Não copie frases da descrição oficial: escreva com a voz da Morsa.\n"
        "PROIBIDO afirmar qualquer coisa que não esteja nos fatos acima: data de estreia, "
        "elenco, enredo, se é final de série, se terá continuação, opinião sobre a obra "
        "completa (ninguém assistiu ainda). Na dúvida, fale do que o título promete e "
        "faça a pergunta ao fã. Termine com 4 ou 5 hashtags específicas da franquia (nunca mais de 5) "
        "(nada genérico como #Cinema, #Trailer ou #Filmes)."
    )
    # Teste (desde 11/10/2026): metade dos trailers abre com reação em primeira pessoa,
    # como os reels de cena que lideraram a semana. A revisão noturna compara os grupos.
    if trailer:
        item["caption_style"] = "eu" if sum(map(ord, item["video_id"])) % 2 == 0 else "padrao"
        if item["caption_style"] == "eu":
            user_msg += ("\nNESTA legenda a linha 1 é em primeira pessoa (\"eu\"): a sua reação de fã "
                         "em uma frase, terminando numa pergunta direta para quem lê. Reação é "
                         "expectativa ou memória da franquia, nunca opinião sobre a obra completa.")
    text, last_error = "", None
    for attempt in range(3):
        try:
            text = re.sub(r"\n[ \t]*\n+", "\n\n", _call_groq(system, user_msg, 600)).strip()
            if len(text) >= 100:
                break
        except Exception as e:
            last_error = e
            logger.warning(f"Groq falhou na legenda: {e}")
            time.sleep(20 * (attempt + 1))     # limite da conta: 8 mil tokens por minuto
    if len(text) < 100:
        raise CaptionUnavailable(f"sem legenda para {item['video_id']}: {last_error}")
    return _with_credit(_cap_hashtags(_strip_ai_tells(text)), item["channel"])


# ── Auditoria: legendas prontas e arquivos conferidos antes do dia ───────────

_NEWS_WORDS_RE = re.compile(r"\b(chegou|acabou de sair|acaba de sair|estreia em breve|em breve|"
                            r"novo trailer|saiu o trailer)\b", re.IGNORECASE)


def lint_caption(item: dict, caption: str) -> list[str]:
    """Regras fixas que toda legenda tem que cumprir."""
    problems = []
    from editorial_guard import hard_block
    blocked = hard_block(item.get("title", ""), caption)
    if blocked:
        problems.append(f"fora da linha editorial: {blocked}")
    lines = [l for l in caption.splitlines() if l.strip()]
    tags = re.findall(r"#\w+", caption)
    from content_generator import has_template_echo
    if has_template_echo(caption):
        problems.append("contém o molde do prompt")
    # vídeo gravado pelo Túlio (kind "proprio") é original: não leva crédito de canal
    if item.get("kind") != "proprio" and f"Vídeo: {item['channel']}" not in caption:
        problems.append("sem crédito do canal")
    if "—" in caption or "–" in caption:
        problems.append("tem travessão")
    if not 3 <= len(tags) <= 5:
        problems.append(f"{len(tags)} hashtags (esperado 3 a 5)")
    if any(t.lower() in ("#cinema", "#filmes", "#trailer", "#série", "#series") for t in tags):
        problems.append("hashtag genérica")
    if len(caption) < 150 or len(caption) > 1200:
        problems.append(f"tamanho {len(caption)}")
    if lines and not lines[0][0].isalnum() and lines[0][0] not in '"“¿':
        problems.append("começa com emoji ou símbolo")
    if (STREAM != "main" or item.get("kind") == "cena") and lines and "?" not in lines[0]:
        problems.append("1ª linha não é pergunta")
    if _age_note(item) and _NEWS_WORDS_RE.search(caption):
        problems.append("trata vídeo antigo como novidade")
    return problems


JUDGE_MODEL = "openai/gpt-oss-120b"   # modelo maior que o redator, só para checar


def _groq_json(model: str, system: str, user: str, max_tokens: int = 700) -> dict:
    payload = json.dumps({"model": model, "max_tokens": max_tokens + 600, "temperature": 0,
                          "reasoning_effort": "low",     # sem isso o raciocínio come os tokens e a Groq devolve 400
                          "response_format": {"type": "json_object"},
                          "messages": [{"role": "system", "content": system},
                                       {"role": "user", "content": user}]}).encode()
    req = urllib.request.Request(
        "https://api.groq.com/openai/v1/chat/completions", data=payload,
        headers={"Authorization": f"Bearer {os.environ['GROQ_API_KEY']}",
                 "Content-Type": "application/json", "User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.loads(json.loads(r.read())["choices"][0]["message"]["content"])


def judge_caption(item: dict, caption: str) -> list[str]:
    """Um modelo maior confere se a legenda inventou algum detalhe."""
    body = caption.split("\n\nVídeo:")[0]
    try:
        found = _groq_json(
            JUDGE_MODEL,
            "Você é checador de fatos de um perfil de cultura pop. Recebe TÍTULO e DESCRIÇÃO "
            "OFICIAL de um vídeo e a LEGENDA escrita para ele. Aponte os trechos da legenda que "
            "são detalhe factual ERRADO ou INVENTADO sobre a obra: lugar, objeto, número, data, "
            "acontecimento, fala, elenco ou enredo que não está no título/descrição e que você "
            "não tem certeza de ser verdadeiro. NÃO aponte: opinião, pergunta, sentimento, nome "
            "da obra, nem personagens que realmente pertencem à obra. Na dúvida sobre um detalhe "
            'específico, aponte. Responda JSON: {"inventado": ["trecho", ...]} (lista vazia se ok).',
            f"TÍTULO: {item['title']}\nCANAL: {item['channel']}\nDESCRIÇÃO OFICIAL: "
            f"{item['description']}\n\nLEGENDA:\n{body}").get("inventado", [])
        return [f"detalhe sem base: {x}" for x in found if isinstance(x, str)][:4]
    except Exception as e:
        return [f"checagem indisponível ({str(e)[:60]})"]


def _upcoming(queue: list[dict], days: int) -> list[dict]:
    """Itens que o calendário vai publicar nos próximos `days` dias, em ordem."""
    sim = json.loads(json.dumps(queue))
    by_id = {q["video_id"]: q for q in queue}
    day, out = datetime.now(BRT).date(), []
    for _ in range(days):
        if REEL_WEEKDAYS_ONLY and day.weekday() >= 5:
            day += timedelta(days=1)
            continue
        it = _pick_next(sim, day)
        if it is not None:
            it["posted"] = True
            it["posted_at"] = day.isoformat()
            out.append(by_id[it["video_id"]])
        day += timedelta(days=1)
    return out


def _a_preparar(queue: list[dict], days: int) -> list[dict]:
    """`_upcoming` do Instagram mais o do YouTube, que anda na frente quando a cena sai só lá
    (`publish_youtube`). Sem item adiantado, as duas listas são iguais."""
    yt = _upcoming([q for q in queue if q.get("posted") or not q.get("youtube_id")], days)
    ids = {q["video_id"] for q in yt}
    return yt + [q for q in _upcoming(queue, days) if q["video_id"] not in ids]


def prepare_captions(days: int = 6, limit: int = 4) -> dict:
    """
    Gera, audita e guarda a legenda dos próximos dias (até 3 tentativas cada).
    Econômico de propósito: cada modelo da Groq tem 200 mil tokens por dia, e o
    redator é o mesmo dos posts de feed. Na madrugada de 07/10/2026 a auditoria estourou o
    limite e gravou legendas vazias; por isso para no primeiro erro e nunca
    guarda legenda que o modelo não escreveu.
    """
    queue = load_queue()
    todo = [q for q in _a_preparar(queue, days) if q.get("caption_check") != "ok"][:limit]
    stats = {"ok": 0, "revisar": 0}
    for item in todo:
        best, best_problems = None, None
        try:
            for _ in range(3):
                caption = _caption(item)
                problems = lint_caption(item, caption)
                if not problems:
                    problems = judge_caption(item, caption)
                if best is None or len(problems) < len(best_problems):
                    best, best_problems = caption, problems
                if not problems:
                    break
                time.sleep(8)
        except CaptionUnavailable as e:
            logger.warning(f"[{STREAM}] parando a auditoria: {e}")
            break
        item["caption"] = best
        item["caption_check"] = "ok" if not best_problems else "revisar"
        item["caption_problems"] = best_problems
        stats[item["caption_check"]] += 1
        save_queue(queue)
        logger.info(f"[{STREAM}] legenda {item['caption_check']}: {item['title'][:50]} {best_problems or ''}")
        time.sleep(8)
    return stats


def verify_assets() -> list[str]:
    """Confere se o arquivo de cada item pendente está no ar e com tamanho plausível."""
    bad = []
    for q in pending(load_queue()):
        try:
            req = urllib.request.Request(q["asset_url"], method="HEAD")
            with urllib.request.urlopen(req, timeout=20) as r:
                size = int(r.headers.get("Content-Length", 0))
            if size < 300_000:
                bad.append(f"{q['video_id']} arquivo pequeno demais ({size} bytes): {q['title'][:50]}")
        except Exception as e:
            bad.append(f"{q['video_id']} inacessível ({str(e)[:50]}): {q['title'][:50]}")
    return bad


def write_report():
    """Relatório legível dos dois fluxos: calendário, formato, idioma e legenda de cada reel."""
    out = [f"# Fila de reels @morsadigital — {datetime.now(BRT):%d/%m/%Y %H:%M} BRT", ""]
    for name in IG_STREAMS:
        use_stream(name)
        queue = load_queue()
        sim = json.loads(json.dumps(queue))
        day = datetime.now(BRT).date()
        if any(q.get("posted_at", "")[:10] == day.isoformat() for q in queue):
            day += timedelta(days=1)
        rows, empty = [], 0
        while pending(sim) and empty < 20 and len(rows) < 120:
            it = _pick_next(sim, day)
            if it is None:
                empty += 1
                rows.append((day, None))
            else:
                empty = 0
                it["posted"] = True
                it["posted_at"] = day.isoformat()
                rows.append((day, it))
            day += timedelta(days=1)
        while rows and rows[-1][1] is None:
            rows.pop()
        todo = pending(queue)
        out += [f"## {name} — a partir das {REEL_SLOT_BRT}h", "",
                f"{len(todo)} na fila | legendas ok: {sum(1 for q in todo if q.get('caption_check') == 'ok')} | "
                f"a revisar: {sum(1 for q in todo if q.get('caption_check') == 'revisar')} | "
                f"dias sem reel no calendário: {sum(1 for _, it in rows if it is None)}", ""]
        for d, it in rows:
            if it is None:
                out += [f"### {d:%d/%m} — sem reel (fila ainda não cobre este dia)", ""]
                continue
            out += [f"### {d:%d/%m} — {it['title'][:80]}",
                    f"{it['channel']} · {it.get('layout', '?')} · {it.get('lang', '?')} · "
                    f"legenda: {it.get('caption_check', 'ainda não gerada')}"
                    + (f" ({'; '.join(it.get('caption_problems') or [])})" if it.get("caption_problems") else ""),
                    "", "```", it.get("caption", "(gerada na hora da publicação)"), "```", ""]
    path = ROOT / "data" / "reel_report.md"
    path.write_text("\n".join(out), encoding="utf-8")
    return path


def publish() -> int:
    due, reason = is_due()
    logger.info(reason)
    if not due:
        return 0
    from publishers.instagram import publish_reel_from_url
    from posts_log import record_post

    queue = load_queue()
    item = _pick_next(queue, branded_only=True)
    try:
        caption = item.get("caption") or _caption(item)
    except CaptionUnavailable as e:
        logger.error(f"Sem legenda, não publica agora (o próximo gatilho tenta de novo): {e}")
        return 1
    problems = lint_caption(item, caption)
    if any(p.startswith(("contém o molde", "sem crédito", "tamanho")) for p in problems):
        logger.error(f"Legenda reprovada na última checagem, não publica: {problems}")
        item.pop("caption", None)
        item.pop("caption_check", None)
        save_queue(queue)
        return 1
    # Cartão Morsa: o dia da semana decide a versão (`CARTAO_DAYS`; desde 15/12/2026, seg a sex)
    if item.get("kind") == "proprio":
        fmt, asset = "proprio", item["asset_url"]
    elif item.get("asset_url_cartao") and (datetime.now(BRT).weekday() in CARTAO_DAYS or not item.get("ig_hook")):
        fmt, asset = "cartao", item["asset_url_cartao"]
    else:
        fmt, asset = ("pergunta" if item.get("ig_hook") else "cru"), item["asset_url"]
    logger.info(f"Publicando [{item['category']}] ({fmt}) {item['title']}\n{caption}")
    teste = _em_teste()
    result = publish_reel_from_url(asset, caption, trial=teste)
    if teste:
        fmt = f"{fmt}_teste"

    item.update(posted=True, posted_at=datetime.now(BRT).isoformat(), media_id=result["id"], ig_format=fmt)
    save_queue(queue)
    record_post(media_id=result["id"], platform="instagram_reel",
                news_item={"title": item["title"], "source": item["channel"],
                           "url": item["youtube_url"]}, caption=caption)
    # Mesmo vídeo e legenda no TikTok (só se a conta estiver ligada via Zernio).
    # Falha aqui nunca derruba o que já saiu no Instagram.
    # O que é nosso (Cartão Morsa e vídeo próprio) vai também ao TikTok e ao YouTube Shorts,
    # mesmo com os reposts pausados (pedido do Tulio, 29/11/2026: "quero reativar lá").
    from publishers import tiktok, youtube
    ours = fmt.removesuffix("_teste") in CROSSPOST_FORMATS
    if tiktok.enabled() and (TIKTOK_VIDEOS or ours) and not item.get("tiktok_id"):
        try:
            tk = tiktok.post_video(asset, caption)
            item.update(tiktok_id=tk["id"], tiktok_status=tk["status"], tiktok_url=tk["url"])
            logger.info(f"TikTok: {tk['status']} {tk['url'] or ''}")
        except Exception as e:
            item["tiktok_status"] = f"erro: {str(e)[:200]}"
            logger.error(f"TikTok falhou: {e}")
        save_queue(queue)
    if ours and not item.get("youtube_id") and youtube.enabled():
        try:
            yt = youtube.post_short(asset, caption, item.get("cartao_text") or caption.split("\n")[0])
            item.update(youtube_id=yt["id"], youtube_status=yt["status"], youtube_short_url=yt["url"])
            item.pop("youtube_so_em", None)      # saiu com o reel, não adiantado
            logger.info(f"YouTube: {yt['status']} {yt['url'] or ''}")
        except Exception as e:
            item["youtube_status"] = f"erro: {str(e)[:200]}"
            logger.error(f"YouTube falhou: {e}")
        save_queue(queue)

    # Vídeo próprio do Túlio também sai como Reel na Página do Facebook (pedido dele, 11/12/2026)
    if fmt.removesuffix("_teste") == "proprio" and not item.get("facebook_id") and os.environ.get("FB_PAGE_ID"):
        try:
            from publishers import facebook
            from publishers.instagram import cap_hashtags
            fb = facebook.post_reel(asset, cap_hashtags(caption))
            item.update(facebook_id=fb["id"], facebook_status="published")
            logger.info(f"Facebook: Reel {fb['id']}")
        except Exception as e:
            item["facebook_status"] = f"erro: {str(e)[:200]}"
            logger.error(f"Facebook falhou: {e}")
        save_queue(queue)

    # Instagram e TikTok já copiaram o vídeo; o arquivo na Release não é mais necessário
    for name in {f"{item['video_id']}.mp4", os.path.basename(item["asset_url"]),
                 os.path.basename(item.get("asset_url_cartao") or item["asset_url"])}:
        subprocess.run(["gh", "release", "delete-asset", RELEASE_TAG, name,
                        "--repo", REPO, "--yes"], capture_output=True)
    logger.info(f"Reel publicado: {result['id']} | restam {len(pending(queue))} na fila")
    return 0


# Cena das 11h só no YouTube (ok do Tulio em 01/01/2027: "Sim, mantém a cena"). O teste de volume
# (slot_gate) segura o reel automático do Instagram, e o Short só saía junto com ele. Aqui a
# próxima cena com Cartão vai só para o YouTube: não publica nada no Instagram nem no TikTok e
# não marca `posted`, então o item continua na fila do Instagram. Quando o reel dele sair lá, o
# `youtube_id` já gravado impede o Short repetido. Depois do teste segue enquanto houver cena
# adiantada, senão os dias em que o Instagram usa uma delas ficariam sem Short. `YT_CENA=off` desliga.
YT_CENA = os.environ.get("YT_CENA", "on") == "on"
YT_CENA_DESDE = os.environ.get("YT_CENA_DESDE", "2027-01-04")
YT_CENA_HORAS = (11, 17)     # das 11h às 16h59; às 18h entram os cortes do Tulio


def _pick_youtube(queue: list[dict], today=None) -> dict | None:
    """A próxima cena do calendário que já tem Cartão e ainda não foi ao YouTube."""
    return _pick_next([q for q in queue if q.get("posted") or (
        q.get("kind") == "cena" and q.get("asset_url_cartao") and not q.get("youtube_id"))], today)


def youtube_due(now=None) -> tuple[bool, str]:
    """Uma cena por dia útil no YouTube. Uma tentativa por dia: erro não vira Short repetido."""
    from slot_gate import em_teste_volume
    now = now or datetime.now(BRT)
    hoje, tag = now.date().isoformat(), "[youtube]"
    if not YT_CENA or hoje < YT_CENA_DESDE:
        return False, f"{tag} cena só no YouTube desligada ou antes de {YT_CENA_DESDE}"
    if REEL_WEEKDAYS_ONLY and now.weekday() >= 5:
        return False, f"{tag} fim de semana, sem cena"
    if not YT_CENA_HORAS[0] <= now.hour < YT_CENA_HORAS[1]:
        return False, f"{tag} {now:%H:%M} BRT, fora das {YT_CENA_HORAS[0]}h às {YT_CENA_HORAS[1]}h"
    queue = load_queue()

    def saiu_hoje(q):
        return q.get("posted_at", "")[:10] == hoje
    if any(q.get("youtube_so_em") == hoje or (saiu_hoje(q) and q.get("youtube_id") and not q.get("youtube_so_em"))
           for q in queue):
        return False, f"{tag} já foi hoje"
    adiantada = any(q.get("youtube_so_em") and q.get("youtube_id") and (not q.get("posted") or saiu_hoje(q))
                    for q in queue)
    if not em_teste_volume(now) and not adiantada:
        return False, f"{tag} fora do teste de volume: o Short sai junto com o reel"
    if _pick_youtube(queue, now.date()) is None:
        return False, f"{tag} nenhuma cena com Cartão pronta"
    return True, f"{tag} cena devida, só no YouTube"


def publish_youtube() -> bool:
    """Publica a cena do dia só no YouTube. Nunca levanta erro: o reel do Instagram não depende disto."""
    due, reason = youtube_due()
    logger.info(reason)
    if not due:
        return False
    from publishers import youtube
    if not youtube.enabled():
        logger.warning("[youtube] canal não conectado na Zernio, nada a publicar")
        return False
    queue = load_queue()
    item = _pick_youtube(queue)
    now = datetime.now(BRT)
    try:
        caption = item.get("caption") or _caption(item)
        problems = lint_caption(item, caption)
        if any(p.startswith(("contém o molde", "sem crédito", "tamanho")) for p in problems):
            logger.error(f"[youtube] legenda reprovada, o próximo gatilho tenta outra: {problems}")
            item.pop("caption", None)
            item.pop("caption_check", None)
            save_queue(queue)
            return False
        # Dois gatilhos próximos leem a mesma fila antiga: quem decide é o que já está na Zernio.
        from ccxp_live import _ja_saiu, _na_zernio
        ja = _ja_saiu(caption, _na_zernio(now - timedelta(days=7))).get("youtube")
    except Exception as e:
        logger.error(f"[youtube] não deu para preparar a cena, o próximo gatilho tenta de novo: {e}")
        return False
    item.update(youtube_so_em=now.date().isoformat(), caption=caption)
    if ja:
        item.update(youtube_id=ja["id"], youtube_status="published", youtube_short_url=ja["url"])
        save_queue(queue)
        logger.info(f"[youtube] esta cena já estava lá, não repete: {ja['url'] or ja['id']}")
        return False
    try:
        yt = youtube.post_short(item["asset_url_cartao"], caption, item.get("cartao_text") or caption.split("\n")[0])
        item.update(youtube_id=yt["id"], youtube_status=yt["status"], youtube_short_url=yt["url"])
        logger.info(f"[youtube] {yt['status']} {yt['url'] or ''} | {item['title'][:60]}")
    except Exception as e:
        item["youtube_status"] = f"erro: {str(e)[:200]}"
        logger.error(f"[youtube] falhou, a cena fica para o próximo dia útil: {e}")
    save_queue(queue)
    return bool(item.get("youtube_id"))


# ── TikTok: fila própria, agendada por horário exato ────────────────────────

def _checked_caption(item: dict) -> str | None:
    """Legenda que passou no lint e no checador (2 tentativas); None se não passou."""
    for _ in range(2):
        caption = _caption(item)
        problems = lint_caption(item, caption) or judge_caption(item, caption)
        if not problems:
            return caption
        item["caption_problems"] = problems
        time.sleep(8)
    return None


def schedule_tiktok(days_ahead: int = 2, max_new: int = 8) -> int:
    """
    Preenche os horários livres do TikTok nos próximos dias com itens da fila
    própria. Poucos por execução: cada legenda gasta cota do modelo.
    """
    from publishers import tiktok
    if not TIKTOK_VIDEOS:
        logger.info("[tiktok] vídeos pausados (TIKTOK_VIDEOS=off) — nada a agendar")
        return 0
    if not tiktok.enabled():
        logger.info("[tiktok] sem ZERNIO_API_KEY — nada a agendar")
        return 0
    use_stream("tiktok")
    queue = load_queue()
    taken = {q.get("tiktok_scheduled_for") for q in queue}
    now = datetime.now(BRT)
    created = 0
    for offset in range(days_ahead + 1):
        day = (now + timedelta(days=offset)).date()
        for hhmm in TIKTOK_SLOTS_BRT:
            when = datetime.strptime(f"{day} {hhmm}", "%Y-%m-%d %H:%M").replace(tzinfo=BRT)
            stamp = when.strftime("%Y-%m-%dT%H:%M:00")
            if stamp in taken or when < now + timedelta(minutes=20) or created >= max_new:
                continue

            def fits(q):
                window = TIKTOK_THEME_WINDOWS.get(q.get("theme", ""))
                if not window:
                    return 1                                 # sem tema: serve em qualquer dia
                md = f"{day:%m-%d}"
                if window[0] <= md <= window[1]:
                    return 0                                 # tema na semana dele: prioridade
                return 1 if md > window[1] else None         # depois da data vira normal; antes, espera
            pool = sorted((q for q in pending(queue) if fits(q) is not None and q.get("caption_check") != "revisar"),
                          key=lambda q: (fits(q), q.get("plan_order", 0)))
            for item in pool[:3]:                            # até 3 candidatos por horário
                try:
                    caption = _checked_caption(item)
                except CaptionUnavailable as e:
                    logger.warning(f"[tiktok] sem cota para legenda, paro por aqui: {e}")
                    save_queue(queue)
                    return created
                if caption is None:
                    item["caption_check"] = "revisar"
                    save_queue(queue)
                    continue
                try:
                    tk = tiktok.post_video(item["asset_url"], caption, scheduled_for=stamp)
                except Exception as e:
                    logger.error(f"[tiktok] agendamento falhou: {e}")
                    save_queue(queue)
                    return created
                item.update(caption=caption, caption_check="ok", caption_problems=[],
                            tiktok_id=tk["id"], tiktok_status="scheduled", tiktok_scheduled_for=stamp,
                            posted=True, posted_at=stamp)
                taken.add(stamp)
                save_queue(queue)
                created += 1
                logger.info(f"[tiktok] agendado {stamp}: {item['title'][:60]}")
                break
    return created


def sync_tiktok() -> dict:
    """Atualiza o status dos agendados que já passaram e apaga o arquivo dos publicados."""
    from publishers import tiktok
    stats = {"publicados": 0, "falhas": 0}
    if not tiktok.enabled():
        return stats
    use_stream("tiktok")
    queue = load_queue()
    cutoff = (datetime.now(BRT) - timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M:00")
    for item in queue:
        if item.get("tiktok_status") != "scheduled" or item.get("tiktok_scheduled_for", "9") > cutoff:
            continue
        try:
            post = tiktok._api("GET", f"/posts/{item['tiktok_id']}").get("post", {})
        except Exception as e:
            logger.warning(f"[tiktok] não consegui consultar {item['tiktok_id']}: {e}")
            continue
        status = post.get("status")
        if status == "published":
            item["tiktok_status"] = "published"
            stats["publicados"] += 1
            for name in {f"{item['video_id']}.mp4", os.path.basename(item.get("asset_url_cartao") or "")} - {""}:
                subprocess.run(["gh", "release", "delete-asset", RELEASE_TAG, name,
                                "--repo", REPO, "--yes"], capture_output=True)
        elif status in ("failed", "partial"):
            entry = next((p for p in post.get("platforms", []) if p.get("platform") == "tiktok"), {})
            item["tiktok_status"] = f"erro: {json.dumps(entry.get('error') or entry.get('errorMessage') or status)[:200]}"
            stats["falhas"] += 1
            logger.error(f"[tiktok] post falhou: {item['title'][:50]} | {item['tiktok_status']}")
    save_queue(queue)
    return stats


# TikTok 14h e 20h30: reels nossos depois do acervo (ok do Tulio em 15/12/2026, "Pode usar o
# sugerido"). Quando o acervo de 2025 (zernio_retro.py) não tem mais vídeo para agendar, esses
# dois horários recebem um Short da fila do TikTok no formato Cartão Morsa, o mesmo critério do
# que é "nosso" no reel das 11h (`CROSSPOST_FORMATS`); repost cru não entra (o TikTok marca
# como "não original"). Segue a regra dos reels das filas: só de segunda a sexta
# (`REEL_WEEKDAYS_ONLY`). Roda no Mac (baixa do YouTube e monta o cartão com ffmpeg), 2 dias
# à frente. `TIKTOK_OURS=off` desliga.
TIKTOK_OURS = os.environ.get("TIKTOK_OURS", "on") == "on"
TIKTOK_OURS_SLOTS_BRT = ["14:00", "20:30"]     # os mesmos do acervo (zernio_retro.SLOTS["tiktok"])


def _acervo_tiktok() -> tuple[set, int]:
    """Horários do TikTok já ocupados pelo acervo de 2025 e quantos vídeos dele faltam agendar."""
    import zernio_retro
    items = zernio_retro._load()
    taken = {i["tiktok"]["when"] for i in items if i.get("tiktok")}
    left = sum(1 for i in items if not i.get("skip") and not i.get("tiktok"))
    return taken, left


def schedule_tiktok_ours(days_ahead: int = 2, max_new: int = 4) -> int:
    from publishers import tiktok
    if not TIKTOK_OURS:
        logger.info("[tiktok] reels nossos desligados (TIKTOK_OURS=off)")
        return 0
    if not tiktok.enabled():
        logger.info("[tiktok] sem ZERNIO_API_KEY — nada a agendar")
        return 0
    acervo_taken, acervo_left = _acervo_tiktok()
    if acervo_left:
        logger.info(f"[tiktok] acervo de 2025 ainda tem {acervo_left} vídeos: 14h e 20h30 ficam com ele")
        return 0
    use_stream("tiktok")
    queue = load_queue()
    taken = acervo_taken | {q["tiktok_scheduled_for"] for q in queue if q.get("tiktok_scheduled_for")}
    now = datetime.now(BRT)
    created = 0
    for offset in range(days_ahead + 1):
        day = (now + timedelta(days=offset)).date()
        if REEL_WEEKDAYS_ONLY and day.weekday() >= 5:
            continue
        md = f"{day:%m-%d}"

        def theme_rank(q):
            window = TIKTOK_THEME_WINDOWS.get(q.get("theme", ""))
            if not window:
                return 1                       # sem tema de data (inclui bastidores): qualquer dia
            if window[0] <= md <= window[1]:
                return 0                       # tema na semana dele: prioridade
            return None                        # tema fora da semana (Halloween em dezembro): não entra
        for hhmm in TIKTOK_OURS_SLOTS_BRT:
            when = datetime.strptime(f"{day} {hhmm}", "%Y-%m-%d %H:%M").replace(tzinfo=BRT)
            stamp = when.strftime("%Y-%m-%dT%H:%M:00")
            if stamp in taken or when < now + timedelta(minutes=30) or created >= max_new:
                continue
            pool = sorted((q for q in pending(queue) if _is_short(q) and theme_rank(q) is not None
                           and q.get("caption_check") != "revisar" and not q.get("cartao_erro")),
                          key=lambda q: (theme_rank(q), q.get("plan_order", 0)))
            for item in pool[:3]:                    # até 3 candidatos por horário
                text = item.get("cartao_text") or _cartao_text(item)
                if not text:
                    item["cartao_erro"] = "sem frase que passe na checagem"
                    save_queue(queue)
                    continue
                item["cartao_text"] = text
                if not item.get("asset_url_cartao"):
                    try:
                        with tempfile.TemporaryDirectory(prefix="morsa_cartao_") as tmp:
                            item["asset_url_cartao"] = _upload_asset(_make_cartao(item, text, tmp))
                    except YouTubeBlocked as e:
                        logger.warning(f"[tiktok] YouTube bloqueou, paro por aqui: {e}")
                        save_queue(queue)
                        return created
                    except Exception as e:
                        item["cartao_erro"] = str(e)[:150]
                        logger.warning(f"[tiktok] cartão falhou em {item['video_id']}: {item['cartao_erro']}")
                        save_queue(queue)
                        continue
                    save_queue(queue)
                try:
                    caption = _checked_caption(item)
                except CaptionUnavailable as e:
                    logger.warning(f"[tiktok] sem cota para legenda, paro por aqui: {e}")
                    save_queue(queue)
                    return created
                if caption is None:
                    item["caption_check"] = "revisar"
                    save_queue(queue)
                    continue
                try:
                    tk = tiktok.post_video(item["asset_url_cartao"], caption, scheduled_for=stamp)
                except Exception as e:
                    logger.error(f"[tiktok] agendamento falhou: {e}")
                    save_queue(queue)
                    return created
                item.update(caption=caption, caption_check="ok", caption_problems=[],
                            tiktok_id=tk["id"], tiktok_status="scheduled", tiktok_scheduled_for=stamp,
                            tiktok_format="cartao", posted=True, posted_at=stamp)
                taken.add(stamp)
                save_queue(queue)
                created += 1
                logger.info(f"[tiktok] reel nosso agendado {stamp}: {text}")
                time.sleep(3)
                break
    return created


HOOK_SECONDS = 3.2   # a pergunta só abre o vídeo: tela inteira com texto o tempo todo o Tulio achou feio (24/11/2026)


def _render_hook_ig(text: str, workdir: str) -> str:
    """Pergunta de abertura no padrão das capas do feed: Montserrat Black, tarja escura, barra laranja."""
    from PIL import Image, ImageDraw, ImageFont
    font = ImageFont.truetype(str(ROOT / "assets" / "fonts" / "Montserrat.ttf"), 58)
    try:
        font.set_variation_by_name("Black")
    except Exception:
        pass
    rows, row = [], ""
    for w in text.split():
        if font.getlength(f"{row} {w}".strip()) > 860 and row:
            rows.append(row)
            row = w
        else:
            row = f"{row} {w}".strip()
    rows.append(row)
    lh = 72
    width = int(max(font.getlength(r) for r in rows)) + 96
    height = lh * len(rows) + 56
    img = Image.new("RGBA", (1080, height), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    x0 = (1080 - width) // 2
    d.rounded_rectangle([x0, 0, x0 + width, height], radius=26, fill=(8, 8, 10, 205))
    d.rounded_rectangle([x0 + 36, 14, x0 + 116, 22], radius=4, fill=(252, 123, 12, 255))
    for i, r in enumerate(rows):
        d.text(((1080 - font.getlength(r)) / 2, 32 + lh * i), r, font=font, fill="white")
    path = os.path.join(workdir, "hook_ig.png")
    img.save(path)
    return path


def brand(days: int = 6, limit: int = 6) -> int:
    """
    Abre os próximos reels do Instagram (fluxo atual) com a pergunta ao fã nos primeiros
    HOOK_SECONDS, sumindo em seguida. É a transformação mínima da quarentena de repost:
    sem `ig_hook` o reel não sai. O arquivo original fica em `asset_url_orig` e a versão
    com a pergunta sobe como {video_id}_ig.mp4. A pergunta é `hook_override`, ou a 1ª
    linha da legenda quando é curta, ou uma pergunta curta feita a partir do título.
    """
    queue = load_queue()
    done = 0
    for item in _upcoming(queue, days):
        if item.get("ig_hook") or done >= limit:
            continue
        first = (item.get("caption") or "").split("\n")[0].strip()
        hook = item.get("hook_override") or (first if first.endswith("?") and len(first) <= 60 else _hook_text(item))
        if not hook:
            logger.warning(f"[{STREAM}] sem pergunta curta para {item['video_id']}; fica para a próxima rodada")
            continue
        src_url = item.get("asset_url_orig") or item["asset_url"]
        try:
            with tempfile.TemporaryDirectory(prefix="morsa_brand_") as tmp:
                src, out = os.path.join(tmp, "src.mp4"), os.path.join(tmp, f"{item['video_id']}_ig.mp4")
                subprocess.run(["curl", "-sfL", "-o", src, src_url], check=True, timeout=300)
                y = "300" if item.get("layout") == "vertical" else "280"
                end = HOOK_SECONDS - 0.5
                r = subprocess.run(
                    ["ffmpeg", "-y", "-i", src, "-loop", "1", "-t", str(HOOK_SECONDS), "-i", _render_hook_ig(hook, tmp),
                     "-filter_complex",
                     f"[1:v]format=rgba,fade=t=in:st=0:d=0.25:alpha=1,fade=t=out:st={end}:d=0.5:alpha=1[h];"
                     f"[0:v][h]overlay=0:{y}:eof_action=pass[v]",
                     "-map", "[v]", "-map", "0:a?", "-c:v", "libx264", "-preset", "fast", "-crf", "20",
                     "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", out],
                    capture_output=True, text=True)
                if r.returncode != 0:
                    raise RuntimeError(r.stderr[-200:])
                url = _upload_asset(out)
        except Exception as e:
            logger.warning(f"[{STREAM}] pergunta na tela falhou em {item['video_id']}: {str(e)[:150]}")
            continue
        item["asset_url_orig"] = src_url
        item["asset_url"] = url
        item["ig_hook"] = hook
        done += 1
        save_queue(queue)
        logger.info(f"[{STREAM}] {item['video_id']}: {hook}")
        time.sleep(8)
    return done


# Cartão Morsa (teste aprovado pelo Tulio em 29/11/2026): o formato dos reels que passaram
# de 1 milhão em 2025. Cartão com o avatar, o nome e uma frase nossa no alto, a cena oficial
# logo abaixo, durante o vídeo todo. No teste (01 a 12/12) saiu de terça a sexta e a segunda
# ficou com a pergunta de 3 s (`brand`). O Cartão ganhou (2,7 envios por mil de alcance contra
# 0 da pergunta) e, desde 15/12/2026 (ok do Tulio: "Sim"), sai também na segunda.
# `CARTAO_DAYS=off` desliga; "1,2,3,4" volta a deixar a segunda com a pergunta.
_cartao_env = os.environ.get("CARTAO_DAYS", "0,1,2,3,4")
CARTAO_DAYS = set() if _cartao_env == "off" else {int(d) for d in _cartao_env.split(",") if d.strip()}
CARTAO_TEST = ("2026-12-01", "2026-12-12")
CROSSPOST_FORMATS = set(os.environ.get("CROSSPOST_FORMATS", "cartao,proprio").split(","))

CARTAO_SYSTEM = (
    "Você escreve a frase do cartão de um reel do perfil brasileiro de cultura pop @morsadigital. "
    "O cartão imita um post: avatar, nome do perfil e uma frase curta em cima da cena. É a frase "
    "que faz o fã mandar o vídeo para um amigo.\n"
    "Moldes que passaram de 1 milhão de visualizações na conta (use um deles ou algo no mesmo tom):\n"
    "- \"Quando te perguntarem por que o Homem-Aranha do Tom Holland é o mais amigo de todos, mostra esse trailer\"\n"
    "- \"Concorda? Ou vai defender outro Aranha?\"\n"
    "- \"Temos algum fã da nova trilogia aqui?\"\n"
    "- \"Você lembrava dessa cena?\"\n"
    "- \"Marca aquele amigo que chora toda vez nessa parte\"\n"
    "Devolva JSON {\"nome\": ..., \"frase\": ...}. \"nome\": o nome próprio da obra ou do personagem "
    "copiado do título, de 1 a 3 palavras. \"frase\": português do Brasil falado, de 25 a 110 "
    "caracteres, com o nome dentro, falando com o fã. Sem emoji, hashtag, aspas nem travessão. "
    "Nada que não esteja no título ou na descrição: não invente cena, fala, ator nem data.")


def _cartao_text(item: dict) -> str | None:
    """Frase do cartão, conferida como `_hook_text`: o nome tem de estar no título e na frase."""
    from content_generator import _call_anthropic, _call_groq_fallback, has_template_echo
    from editorial_guard import hard_block
    from pt_names import PROMPT_RULE, fix_names
    prompt = (f"Título: {item['title']}\nCanal: {item['channel']}\n"
              f"Descrição: {(item.get('description') or '')[:500]}")
    for call in (_call_anthropic, _call_groq_fallback, _call_groq_fallback):
        try:
            raw = call(CARTAO_SYSTEM + PROMPT_RULE, prompt, max_tokens=300)
            out = json.loads(raw[raw.index("{"):raw.rindex("}") + 1])
        except Exception as e:
            logger.warning(f"Sem frase de cartão para {item['video_id']}: {str(e)[:120]}")
            continue
        name = str(out.get("nome", "")).strip()
        text = fix_names(str(out.get("frase", "")).strip().strip('"“”'))
        if (3 <= len(name) <= 30 and name.lower() in item["title"].lower() and name.lower() in text.lower()
                and 25 <= len(text) <= 115 and not re.search(r"[#—–]", text)
                and not has_template_echo(text) and not hard_block(text)):
            return text
    return None


def _mont(size: int, weight: str):
    from PIL import ImageFont
    font = ImageFont.truetype(str(ROOT / "assets" / "fonts" / "Montserrat.ttf"), size)
    try:
        font.set_variation_by_name(weight)
    except Exception:
        pass
    return font


def _render_cartao(text: str, vertical: bool, workdir: str) -> tuple[str, tuple[int, int, int, int]]:
    """
    Moldura 1080x1920: fundo preto, cabeçalho de post (avatar, nome, selo, @) e a frase, com
    um buraco transparente onde a cena entra. Devolve (png, (x, y, w, h) do buraco).
    Horizontal segue o molde dos hits de 2025 (cartão a 420 px do topo, cena na largura toda);
    Short vertical sobe o cartão e a cena ocupa o resto da tela, inteira, sem corte.
    """
    from PIL import Image, ImageDraw
    from image_generator import _round_logo
    W, H = 1080, 1920
    phrase = _mont(42, "SemiBold")
    rows, row = [], ""
    for w in text.split():
        if phrase.getlength(f"{row} {w}".strip()) > W - 96 and row:
            rows.append(row)
            row = w
        else:
            row = f"{row} {w}".strip()
    rows.append(row)
    y0 = 190 if vertical else 420
    top = y0 + 140 + 56 * len(rows) + 28
    if vertical:
        h = H - top - 110
        w = h * 9 // 16 // 2 * 2
        box, radius = ((W - w) // 2, top, w, h), 28
    else:
        box, radius = (0, top, W, 608), 0

    img = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    hole = Image.new("L", (W, H), 255)
    x, y, w, h = box
    ImageDraw.Draw(hole).rounded_rectangle((x, y, x + w - 1, y + h - 1), radius, fill=0)
    img.putalpha(hole)
    img.alpha_composite(_round_logo(96), (48, y0))
    d = ImageDraw.Draw(img)
    name_font = _mont(38, "Bold")
    d.text((166, y0 + 12), "Morsa", font=name_font, fill="white")
    nx = 166 + int(name_font.getlength("Morsa")) + 12
    d.ellipse((nx, y0 + 20, nx + 30, y0 + 50), fill=(0, 149, 246))
    d.line([(nx + 8, y0 + 35), (nx + 13, y0 + 41), (nx + 23, y0 + 28)], fill="white", width=4)
    d.text((166, y0 + 58), "@morsadigital", font=_mont(30, "Medium"), fill=(150, 150, 150))
    for i, r in enumerate(rows):
        d.text((48, y0 + 140 + 56 * i), r, font=phrase, fill="white")
    path = os.path.join(workdir, "cartao.png")
    img.save(path)
    return path, box


def _make_cartao(item: dict, text: str, workdir: str) -> str:
    """Vídeo do cartão. Fonte limpa (sem a logo da conversão) rebaixada do YouTube; o que tem
    legenda oficial queimada usa o arquivo preparado, recortando só a faixa da cena."""
    # 02/12/2026: a Meta apontou a retenção do começo; o reel de out-nov tinha ~60% de pulo.
    # `cartao_crop` recorta a cena de dentro de um Short que é horizontal com barras (ex.:
    # Crunchyroll) e `cartao_cut` [[ini, fim], ...] em segundos começa no momento forte e tira
    # pausa morta. Ambos escolhidos olhando o vídeo, item a item.
    crop, cuts = item.get("cartao_crop"), item.get("cartao_cut")
    vertical = item.get("layout") == "vertical" and not crop
    src = os.path.join(workdir, "src.mp4")
    clean = item.get("lang") != "pt-legenda" and _download(item["video_id"], src)
    if not clean:
        subprocess.run(["curl", "-sfL", "-o", src, item.get("asset_url_orig") or item["asset_url"]],
                       check=True, timeout=300)
    frame, (x, y, w, h) = _render_cartao(text, vertical, workdir)
    pre = f"crop={crop}," if crop else ("" if clean or vertical else "crop=1080:608:0:656,")
    out = os.path.join(workdir, f"{item['video_id']}_cartao.mp4")
    vin, ain, cut_graph = "[0:v]", "0:a?", ""
    if cuts:
        parts = "".join(f"[0:v]trim={a}:{b},setpts=PTS-STARTPTS[v{i}];[0:a]atrim={a}:{b},asetpts=PTS-STARTPTS[a{i}];"
                        for i, (a, b) in enumerate(cuts))
        joined = "".join(f"[v{i}][a{i}]" for i in range(len(cuts)))
        cut_graph = f"{parts}{joined}concat=n={len(cuts)}:v=1:a=1[vc][ac];"
        vin, ain = "[vc]", "[ac]"
    r = subprocess.run(
        ["ffmpeg", "-y", "-i", src, "-loop", "1", "-i", frame, "-filter_complex",
         f"{cut_graph}{vin}{pre}scale={w}:{h}:force_original_aspect_ratio=decrease,"
         f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:black,pad=1080:1920:{x}:{y}:black,setsar=1[b];"
         f"[b][1:v]overlay=0:0:shortest=1[v]",
         "-map", "[v]", "-map", ain, "-t", str(TRIM_SECONDS), "-r", "30",
         "-c:v", "libx264", "-preset", "fast", "-crf", "20", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out],
        capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr[-300:])
    return out


def cartao(days: int = 8, limit: int = 5) -> int:
    """
    Prepara o Cartão Morsa dos próximos reels (Mac, de madrugada, depois de `brand`). O item
    ganha `cartao_text` e `asset_url_cartao`; quem escolhe a versão é `publish`, pelo dia da
    semana, então a ordem da fila pode mudar sem estragar o teste. Frase errada: trocar
    `cartao_text` e apagar `asset_url_cartao`, que a próxima rodada refaz.
    """
    if not CARTAO_DAYS:
        return 0
    queue = load_queue()
    done = 0
    for item in _a_preparar(queue, days):
        if item.get("asset_url_cartao") or item.get("kind") == "proprio" or done >= limit:
            continue
        text = item.get("cartao_text") or _cartao_text(item)
        if not text:
            continue
        item["cartao_text"] = text
        try:
            with tempfile.TemporaryDirectory(prefix="morsa_cartao_") as tmp:
                url = _upload_asset(_make_cartao(item, text, tmp))
        except YouTubeBlocked:
            raise
        except Exception as e:
            logger.warning(f"[{STREAM}] cartão falhou em {item['video_id']}: {str(e)[:150]}")
            save_queue(queue)
            continue
        item["asset_url_cartao"] = url
        done += 1
        save_queue(queue)
        logger.info(f"[{STREAM}] cartão {item['video_id']}: {text}")
        time.sleep(20)
    return done


def rehook(limit: int = 12) -> int:
    """
    Estende o teste A/B do texto na tela aos vídeos JÁ baixados do TikTok (pedido
    do Tulio em 11/10/2026: no ritmo dos downloads novos o teste só mediria no fim
    do mês). Metade ganha a pergunta por cima do arquivo pronto, metade fica como
    está e vira o grupo de controle. Não rebaixa nada do YouTube.
    """
    use_stream("tiktok")
    queue = load_queue()
    todo = [q for q in queue if "hook_text" not in q and not q.get("tiktok_id") and not q.get("posted")]
    done = 0
    for n, item in enumerate(todo):
        if n % 2:                                  # controle: vai como veio
            item["hook_text"] = None
            continue
        if done >= limit:
            break
        hook = _hook_text(item)
        if hook:
            try:
                with tempfile.TemporaryDirectory(prefix="morsa_hook_") as tmp:
                    src, out = os.path.join(tmp, "src.mp4"), os.path.join(tmp, f"{item['video_id']}.mp4")
                    subprocess.run(["curl", "-sfL", "-o", src, item["asset_url"]], check=True, timeout=300)
                    r = subprocess.run(
                        ["ffmpeg", "-y", "-i", src, "-i", _render_hook(hook, tmp), "-filter_complex",
                         "[0:v][1:v]overlay=0:250[v]", "-map", "[v]", "-map", "0:a?",
                         "-c:v", "libx264", "-preset", "fast", "-crf", "20", "-pix_fmt", "yuv420p",
                         "-c:a", "copy", "-movflags", "+faststart", out], capture_output=True, text=True)
                    if r.returncode != 0:
                        raise RuntimeError(r.stderr[-200:])
                    item["asset_url"] = _upload_asset(out)
            except Exception as e:
                logger.warning(f"[tiktok] texto na tela falhou em {item['video_id']}: {str(e)[:150]}")
                continue                           # sem marca: tenta de novo na próxima rodada
        item["hook_text"] = hook                   # None se o modelo não deu pergunta boa
        done += 1
        save_queue(queue)
        logger.info(f"[tiktok] {item['video_id']}: {hook or 'sem pergunta utilizável (fica como controle)'}")
        time.sleep(8)                              # limite de tokens por minuto da Groq
    save_queue(queue)
    return done


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    # publish/due/status olham os dois fluxos, a não ser que REEL_STREAM escolha um
    chosen = os.environ.get("REEL_STREAM")
    streams = [chosen] if chosen else list(IG_STREAMS)          # publish/due/status/audit
    all_streams = [chosen] if chosen else list(STREAMS)         # premap baixa para todos
    if cmd == "fill":
        use_stream("main")
        fill()
    elif cmd == "tiktok":
        logger.info(f"[tiktok] sincronizado: {sync_tiktok()}")
        logger.info(f"[tiktok] novos agendamentos: {schedule_tiktok()}")
        todo = sorted((q for q in load_queue() if q.get("tiktok_status") == "scheduled"),
                      key=lambda q: q["tiktok_scheduled_for"])
        for q in todo:
            print(f"{q['tiktok_scheduled_for'][5:16].replace('T', ' ')} | {q['channel']}: {q['title'][:70]}")
        print(f"{len(todo)} agendados | {len(pending(load_queue()))} na fila do TikTok")
    elif cmd == "tiktok-nossos":
        logger.info(f"[tiktok] reels nossos agendados (14h e 20h30): {schedule_tiktok_ours()}")
    elif cmd == "backstage":
        logger.info(f"bastidores novos nos planos: {find_backstage()}")
    elif cmd == "brand":
        logger.info(f"[{STREAM}] pergunta na tela aplicada em {brand()} reels")
    elif cmd == "cartao":
        logger.info(f"[{STREAM}] Cartão Morsa preparado em {cartao()} reels")
    elif cmd == "rehook":
        logger.info(f"[tiktok] texto na tela aplicado em {rehook()} vídeos já baixados")
    elif cmd == "premap":
        for name in all_streams:
            use_stream(name)
            if PLAN_PATH.exists():
                premap()
    elif cmd == "publish":
        for name in streams:
            use_stream(name)
            publish()
        if "cenas" in streams:
            use_stream("cenas")
            publish_youtube()
    elif cmd == "audit":
        problems = []
        for name in streams:
            use_stream(name)
            problems += verify_assets()
            logger.info(f"[{name}] legendas: {prepare_captions()}")
        for line in problems:
            logger.warning(f"ARQUIVO: {line}")
        logger.info(f"Relatório: {write_report()}")
    elif cmd == "due":
        any_due = False
        for name in streams:
            use_stream(name)
            due, reason = is_due()
            any_due = any_due or due
            print(reason)
        if "cenas" in streams:
            use_stream("cenas")
            due, reason = youtube_due()
            any_due = any_due or due
            print(reason)
        if os.environ.get("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a") as f:
                f.write(f"reel_due={'true' if any_due else 'false'}\n")
    else:
        for name in streams:
            use_stream(name)
            todo = pending(load_queue())
            print(f"== {name} (a partir das {REEL_SLOT_BRT}h) ==")
            for q in sorted((q for q in todo if q.get("scheduled_for")), key=lambda q: q["scheduled_for"]):
                print(f"{q['scheduled_for']} [{q.get('theme', '')}] {q['channel']}: {q['title'][:70]}")
            for q in todo:
                if _is_fresh(q):
                    print(f"lançamento  [{q['category']}] {q['channel']}: {q['title'][:70]}")
            rest = [q for q in todo if not q.get("scheduled_for") and not _is_fresh(q)]
            print(f"{len(todo)} pendentes: {sum(1 for q in todo if q.get('scheduled_for'))} fixos, "
                  f"{sum(1 for q in todo if _is_fresh(q))} lançamentos, {len(rest)} em sequência")
    return 0


if __name__ == "__main__":
    sys.exit(main())
