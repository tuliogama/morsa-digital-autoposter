"""
Cobertura da CCXP26 ao vivo: o que o Tulio posta no Instagram pelo app (reels e stories em
vídeo) vai também para o TikTok e o YouTube Shorts do Morsa, via Zernio (pedido de
04/12/2026: "a cada 1h30, verificar no meu Instagram o que foi postado... bem same time").

Roda pelo launchd `com.morsa.ccxplive` a cada 90 min até domingo 06/12. Cada vídeo sai uma
vez só (estado em data/ccxp_live.json). Não entram: reel publicado pela automação (o Cartão
já cruza sozinho), story que é o mesmo vídeo de um reel (mesma duração), vídeo sem arquivo
liberado pela Meta (música do Instagram) e foto. Os envios saem espaçados para não despejar
tudo de uma vez, com teto diário por rede.

  python3 src/ccxp_live.py           # verifica e reposta
  python3 src/ccxp_live.py --dry     # só mostra o que faria
  python3 src/ccxp_live.py status
"""
import json
import logging
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

ROOT = Path(__file__).parent.parent
STATE = ROOT / "data" / "ccxp_live.json"
REPO = "tuliogama/morsa-digital-autoposter"
RELEASE_TAG = "ccxp26-ao-vivo"
BRT = timezone(timedelta(hours=-3))
GRAPH = "https://graph.facebook.com/v22.0"
DESDE = "2026-12-03T00:00:00-03:00"
# 07/12: virou o repasse fixo dos vídeos do Tulio (2 por dia, pedido dele) para TikTok, YouTube e Facebook.
ATE = datetime(2027, 3, 1, 6, 0, tzinfo=BRT)
# 07/12: a CCXP acabou, mas o repasse segue uma semana como teste dos Reels no Facebook (pedido do
# Tulio). Depois dela, story não sai mais (a legenda automática fala da CCXP ao vivo).
FIM_CCXP = datetime(2026, 12, 7, 6, 0, tzinfo=BRT)
# por rede, em 24 h corridas. O TikTok aceita ~15 vídeos/24h pela API e o Cartão das 11h também
# vai para lá; o acervo de 2025 fica pausado de 04 a 06/12 (zernio_retro.PAUSA).
# 04/12: o YouTube recusou tudo depois de 10 Shorts em 2 h ("uploadLimitExceeded"), então o teto
# é 10 e só conta o que publicou de fato (_conferir troca o que falhou por "erro" e reenvia).
TETO_24H = {"tiktok": int(os.environ.get("CCXP_TETO_TIKTOK", "14")), "youtube": int(os.environ.get("CCXP_TETO_YT", "3")),
            "facebook": int(os.environ.get("CCXP_TETO_FB", "4"))}
# 07/12: bônus do Facebook (US$ 12) pede 30 Reels de 10 s ou mais de 06 a 12/12; o vídeo do Tulio é o
# que tem chance de ganhar "visualização qualificada" (o acervo antigo agendado está zerado).
FB_INTERVALO_H = float(os.environ.get("CCXP_FB_INTERVALO_H", "2"))
AUTO_FB_DESDE = datetime(2026, 12, 7, 8, 0, tzinfo=BRT)
REDES = ("tiktok", "youtube", "facebook")
# 24/12: de 08 a 18/12 o repasse repetiu no TikTok e no YouTube os reels que o robô já tinha mandado
# para lá direto (post_shorts, post_pao): eles não passam pelo posts_log. Agora, antes de mandar, a
# legenda é comparada com o que já saiu pela Zernio, e o reel espera um pouco para o envio direto
# (Instagram primeiro, as outras redes minutos depois) aparecer lá.
CARENCIA_MIN = int(os.environ.get("CCXP_CARENCIA_MIN", "30"))
INTERVALO_MIN = int(os.environ.get("CCXP_INTERVALO", "12"))  # entre um envio e outro
HASHTAGS = "#CCXP26 #CCXP #MorsaDigital #SaoPauloExpo #CulturaPop"
DIAS = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]

logger = logging.getLogger("ccxp_live")


def _load() -> dict:
    return json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}


def _save(st: dict):
    STATE.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")


def _get(url: str) -> dict:
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        return {"error": e.read().decode()[:200]}


def _quando(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("+0000", "+00:00")).astimezone(BRT)


def _automaticos() -> set:
    """Posts e stories que o robô publicou: nada disso é do Tulio, então não vai ao TikTok/YouTube.

    05/12: o story automático ("NOVO REEL · assista completo no perfil", data/stories_log.json)
    passava por story do Tulio e ia ao TikTok.
    """
    ids = set()
    for arq, campo in ((ROOT / "logs" / "posts_log.json", "media_id"), (ROOT / "data" / "stories_log.json", "story_id")):
        try:
            ids |= {e.get(campo) for e in json.loads(arq.read_text(encoding="utf-8"))}
        except Exception:
            pass
    return ids


def _legenda(texto: str, story: bool, quando: datetime) -> tuple[str, str]:
    """(legenda, título do Short). Reel usa a legenda do Tulio; story ganha uma nossa."""
    from publishers.instagram import cap_hashtags
    if story or not texto.strip():
        hora = f"{quando.hour}h{quando.minute:02d}"
        titulo = f"CCXP26 ao vivo no São Paulo Expo, {DIAS[quando.weekday()]} {hora}"
        corpo = (f"Direto da CCXP26 no São Paulo Expo, {DIAS[quando.weekday()]} às {hora}. "
                 "Segue o Morsa pra acompanhar a cobertura completa.")
        return f"{corpo}\n\n{HASHTAGS}", titulo
    corpo = re.sub(r"(?<!\w)@[\w.]+", "", texto)           # @ do Instagram não existe igual lá
    corpo = re.sub(r"\s*[—–]\s*", ", ", corpo)
    corpo = re.sub(r"[ \t]+\n", "\n", re.sub(r"[ \t]{2,}", " ", corpo)).strip()
    linha = re.sub(r"\s{2,}", " ", corpo.split("\n")[0].replace("#", "")).strip(" .")
    if quando > FIM_CCXP:
        # Depois da CCXP o repasse é dos vídeos do dia a dia: sem #CCXP26 nem "na CCXP26" no título.
        return cap_hashtags(corpo), (linha or "Morsa")[:100]
    if "#ccxp26" not in corpo.lower():
        corpo += " #CCXP26"
    titulo = (linha or "CCXP26 ao vivo no São Paulo Expo")[:95]
    if "ccxp" not in titulo.lower():
        titulo = f"{titulo} na CCXP26"[:100]
    return cap_hashtags(corpo), titulo


def _candidatos() -> list[dict]:
    tok, ig = os.environ["FB_ACCESS_TOKEN"], os.environ["IG_USER_ID"]
    auto = _automaticos()
    feitos = _load()
    out = []
    reels = _get(f"{GRAPH}/{ig}/media?fields=id,timestamp,media_type,media_product_type,caption,media_url,is_shared_to_feed"
                 f"&limit=40&access_token={tok}").get("data", [])
    for m in reels:
        if m["timestamp"] < DESDE[:10] or m.get("media_product_type") != "REELS" or m["id"] in auto:
            continue
        # reel de teste até 04/12 era nosso (Cartão, acervo). A partir de 05/12 o Tulio testa reel de
        # teste nativo pelo app (Harry Potter), e esse vai às redes como os outros reels dele.
        if m.get("is_shared_to_feed") is False and m["timestamp"] < "2026-12-05T03:00":
            continue
        ins = {x["name"]: x["values"][0]["value"] for x in
               _get(f"{GRAPH}/{m['id']}/insights?metric=views,shares&access_token={tok}").get("data", [])}
        horas = max((datetime.now(BRT) - _quando(m["timestamp"])).total_seconds() / 3600, 0.25)
        out.append({"id": m["id"], "tipo": "reel", "quando": _quando(m["timestamp"]),
                    "url": m.get("media_url"), "texto": m.get("caption") or "",
                    "hype": (ins.get("views", 0) + 100 * ins.get("shares", 0)) / horas})
    for m in _get(f"{GRAPH}/{ig}/stories?fields=id,timestamp,media_type,media_url&access_token={tok}").get("data", []):
        if m.get("media_type") != "VIDEO" or m["id"] in auto:
            continue
        out.append({"id": m["id"], "tipo": "story", "quando": _quando(m["timestamp"]),
                    "url": m.get("media_url"), "texto": ""})
    def pendente(c):
        v = feitos.get(c["id"])
        if not v:
            return True
        if v.get("pulado"):
            return False
        if c["tipo"] == "reel" and not v.get("facebook"):       # 07/12: falta o Reel do Facebook
            return True
        return any("erro" in (v.get(r) or {}) for r in REDES)
    out = [c for c in out if pendente(c)]
    # reel primeiro (em ordem); story do mais novo para o mais antigo, que é o mais "ao vivo"
    # 04/12: o que está bombando no Instagram (views por hora + envios) sai primeiro
    reels = sorted((c for c in out if c["tipo"] == "reel"), key=lambda c: -c.get("hype", 0))
    stories = sorted((c for c in out if c["tipo"] == "story"), key=lambda c: c["quando"], reverse=True)
    return reels + stories


def _duracao(path: str) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                       capture_output=True, text=True)
    return float(r.stdout.strip() or 0)


def _hospedar(path: str, nome: str) -> str:
    env = {**os.environ}
    if subprocess.run(["gh", "release", "view", RELEASE_TAG, "--repo", REPO], capture_output=True, env=env).returncode:
        subprocess.run(["gh", "release", "create", RELEASE_TAG, "--repo", REPO, "--title", "CCXP26 ao vivo",
                        "--notes", "Reels e stories do Tulio na CCXP26, repostados no TikTok e no YouTube (ccxp_live.py)"],
                       capture_output=True, env=env)
    alvo = os.path.join(os.path.dirname(path), nome)        # o nome do asset é o nome do arquivo
    os.replace(path, alvo)
    for _ in range(3):
        r = subprocess.run(["gh", "release", "upload", RELEASE_TAG, alvo, "--repo", REPO, "--clobber"],
                           capture_output=True, text=True, env=env)
        if r.returncode == 0:
            break
    url = f"https://github.com/{REPO}/releases/download/{RELEASE_TAG}/{nome}"
    ok = subprocess.run(["curl", "-sIL", "-o", "/dev/null", "-w", "%{http_code}", url], capture_output=True, text=True)
    if ok.stdout.strip() != "200":
        raise RuntimeError(f"arquivo não ficou disponível na Release ({ok.stdout.strip()})")
    return url


def _miolo(texto: str) -> str:
    """Legenda sem hashtag, @, link, emoji, pontuação e caixa, para comparar entre redes."""
    texto = re.sub(r"https?://\S+|#\w+|(?<!\w)@[\w.]+", " ", texto or "")
    return re.sub(r"[\W_]+", " ", texto.lower()).strip()


def _mesma_legenda(a: str, b: str) -> bool:
    a, b = sorted((_miolo(a), _miolo(b)), key=len)
    if len(a) < 25:                       # curta demais para provar que é o mesmo vídeo
        return False
    return b.startswith(a[:300]) or SequenceMatcher(None, a[:300], b[:300], autojunk=False).ratio() >= 0.93


def _na_zernio(desde: datetime) -> list[dict]:
    """O que saiu ou está agendado no TikTok e no YouTube desde a data. Erro aqui derruba a
    rodada de propósito: sem saber o que já saiu, é melhor não mandar nada."""
    from publishers import tiktok
    out = []
    for pagina in range(1, 21):
        posts = tiktok._api("GET", f"/posts?limit=100&page={pagina}").get("posts", [])
        for p in posts:
            for pl in p.get("platforms", []):
                if pl.get("platform") in ("tiktok", "youtube") and "failed" not in (pl.get("status"), p.get("status")):
                    out.append({"id": p.get("_id"), "rede": pl["platform"], "texto": p.get("content") or "",
                                "url": pl.get("platformPostUrl")})
        if len(posts) < 100 or max(_quando((p.get("scheduledFor") or p["createdAt"]).replace("Z", "+00:00")) for p in posts) < desde:
            break
    return out


def _ja_saiu(texto: str, zernio: list[dict], ignorar: set = frozenset()) -> dict:
    """{rede: envio} do que já foi para lá com esta mesma legenda."""
    return {z["rede"]: z for z in reversed(zernio) if z["id"] not in ignorar and _mesma_legenda(texto, z["texto"])}


def _enviados_24h(st: dict, rede: str, quando: str) -> int:
    fim = datetime.fromisoformat(quando).replace(tzinfo=BRT)
    ini = fim - timedelta(hours=24)
    n = 0
    for v in st.values():
        q = (v.get(rede) or {}).get("quando")
        if q and ini < datetime.fromisoformat(q).replace(tzinfo=BRT) <= fim:
            n += 1
    return n


def _conferir(st: dict):
    """Pergunta à Zernio se o que mandamos publicou; o que falhou volta a "erro" e sai de novo."""
    from publishers import tiktok
    for v in st.values():
        for rede in ("tiktok", "youtube"):
            e = v.get(rede) or {}
            if not e.get("id") or e.get("ok"):
                continue
            try:
                p = tiktok._api("GET", f"/posts/{e['id']}")
            except Exception:
                continue
            p = p.get("post", p)
            pl = next((x for x in p.get("platforms", []) if x.get("platform") == rede), {})
            if pl.get("status") == "published":
                e["ok"] = pl.get("platformPostUrl") or True
            elif pl.get("status") == "failed" or p.get("status") == "failed":
                msg = str(pl.get("errorMessage") or "falhou")
                v[rede] = {"erro": "limite de envios do YouTube" if "uploadLimit" in msg else msg[:150],
                           "falhou": e["id"]}


def rodar(dry: bool = False) -> dict:
    from publishers import tiktok, youtube
    if datetime.now(BRT) > ATE:
        logger.info("CCXP acabou: nada a fazer")
        return {}
    st = _load()
    _conferir(st)
    _save(st)
    agora = datetime.now(BRT)
    cands = [c for c in _candidatos() if c["tipo"] != "reel" or agora - c["quando"] >= timedelta(minutes=CARENCIA_MIN)]
    reels_novos = [c["quando"] for c in cands if c["tipo"] == "reel"]
    zernio = _na_zernio(min(reels_novos) - timedelta(days=3)) if reels_novos else []
    resumo = {"tiktok": 0, "youtube": 0, "facebook": 0, "pulados": 0}
    duracoes_reels = [v.get("dur") for v in st.values() if v.get("tipo") == "reel" and v.get("dur")]
    proximo = datetime.now(BRT) + timedelta(minutes=2)
    for c in cands:
        item = {"tipo": c["tipo"], "postado_ig": c["quando"].isoformat(timespec="minutes")}
        if c["tipo"] == "story" and c["quando"] > FIM_CCXP:
            st[c["id"]] = {**item, "pulado": "story depois da CCXP"}
            resumo["pulados"] += 1
            continue
        if not c["url"]:
            item["pulado"] = "a Meta não libera o arquivo (música do Instagram)"
            st[c["id"]] = item
            resumo["pulados"] += 1
            continue
        repetido = _ja_saiu(c["texto"], zernio) if c["tipo"] == "reel" else {}
        meus = st.get(c["id"], {})
        if {"tiktok", "youtube"} <= set(repetido) and not any((meus.get(r) or {}).get("id") for r in REDES):
            st[c["id"]] = {**item, "pulado": "já saiu direto no TikTok e no YouTube"}
            resumo["pulados"] += 1
            continue
        for r, z in repetido.items():
            if not (meus.get(r) or {}).get("id"):
                item[r] = {"pulado": f"já saiu direto: {z['url'] or z['id']}"}
        with tempfile.TemporaryDirectory(prefix="ccxp_") as tmp:
            arq = os.path.join(tmp, "v.mp4")
            subprocess.run(["curl", "-sfL", "-o", arq, c["url"]], check=True, timeout=300)
            dur = _duracao(arq)
            item["dur"] = round(dur, 1)
            if c["tipo"] == "story" and any(abs(dur - d) < 0.6 for d in duracoes_reels):
                item["pulado"] = "mesmo vídeo de um reel"
                st[c["id"]] = item
                resumo["pulados"] += 1
                continue
            redes = ("tiktok", "youtube") if dur <= 179 else ("tiktok",)   # Short vai até 3 min
            # 07/12 ~9h: o Tulio ligou o compartilhamento automático do Instagram para o Facebook (conta no
            # bônus de US$ 50). Reel novo já chega lá sozinho; o repasse manda só os da CCXP, de antes disso.
            if c["tipo"] == "reel" and 10 <= dur <= 90 and c["quando"] < AUTO_FB_DESDE:
                redes += ("facebook",)
            elif c["tipo"] == "reel":
                item["facebook"] = {"pulado": "fora de 10 a 90 s" if not 10 <= dur <= 90 else "vai pelo compartilhamento do Instagram"}
            # TikTok tem ~15 vídeos/24h: story só entra lá se for "ao vivo" (até 3 h do Instagram)
            if c["tipo"] == "story" and datetime.now(BRT) - c["quando"] > timedelta(hours=3):
                redes = tuple(r for r in redes if r != "tiktok")
                item["tiktok"] = {"pulado": "story antigo"}
            # o YouTube só aceita ~10 por dia: fica para os reels do Tulio
            if c["tipo"] == "story" and "youtube" in redes:
                redes = tuple(r for r in redes if r != "youtube")
                item["youtube"] = {"pulado": "story não vai ao YouTube"}
            anterior = st.get(c["id"], {})
            for r in REDES:
                if (anterior.get(r) or {}).get("id") or (anterior.get(r) or {}).get("pulado"):
                    item[r] = anterior[r]
            redes = tuple(r for r in redes if not (item.get(r) or {}).get("id") and not (item.get(r) or {}).get("pulado"))
            legenda, titulo = _legenda(c["texto"], c["tipo"] == "story", c["quando"])
            if dry:
                print(f"[dry] {c['tipo']} {c['quando']:%d/%m %H:%M} {dur:.0f}s {'+'.join(redes)} → {titulo}")
                continue
            url = _hospedar(arq, f"{c['tipo']}_{c['id']}.mp4")
        quando = proximo.strftime("%Y-%m-%dT%H:%M:00")
        cheias = [r for r in redes if _enviados_24h(st, r, quando) >= TETO_24H[r]]
        # Facebook publica na hora (sem agendamento): intervalo mínimo entre um Reel e outro
        ult_fb = max((v["facebook"]["quando"] for v in st.values() if (v.get("facebook") or {}).get("quando")), default="")
        if "facebook" in redes and "facebook" not in cheias and (resumo["facebook"] or (
                ult_fb and datetime.fromisoformat(quando).replace(tzinfo=BRT)
                - datetime.fromisoformat(ult_fb).replace(tzinfo=BRT) < timedelta(hours=FB_INTERVALO_H))):
            cheias.append("facebook")
        for r in cheias:
            item[r] = {"erro": "teto ou intervalo; tenta na próxima rodada"}   # "erro" = volta depois
        redes = tuple(r for r in redes if r not in cheias)
        if not redes:
            st[c["id"]] = {**st.get(c["id"], {}), **item}
            _save(st)
            continue
        for rede in redes:
            try:
                if rede == "facebook":
                    from publishers import facebook
                    r = facebook.post_reel(url, legenda)
                    r = {**r, "ok": True}
                elif rede == "tiktok":
                    r = tiktok.post_video(url, legenda, scheduled_for=quando)
                else:
                    r = youtube.post_short(url, legenda, titulo, scheduled_for=quando)
                item[rede] = {"id": r.get("id"), "quando": quando, **({"ok": True} if r.get("ok") else {})}
                resumo[rede] += 1
            except Exception as e:
                item[rede] = {"erro": str(e)[:150]}
                logger.warning(f"{rede} falhou em {c['id']}: {str(e)[:150]}")
        item["titulo"] = titulo
        st[c["id"]] = item
        if c["tipo"] == "reel":
            duracoes_reels.append(item["dur"])
        _save(st)
        logger.info(f"{c['tipo']} {c['quando']:%d/%m %H:%M} → {quando[11:16]} · {titulo}")
        proximo += timedelta(minutes=INTERVALO_MIN)
    if not dry:
        _save(st)
    return resumo


def _gh(*args, **kw):
    return subprocess.run(["gh", *args, "--repo", REPO], capture_output=True, text=True, **kw)


def _juntar(a: dict, b: dict) -> dict:
    """Une dois registros: por vídeo e por rede, vale o que tem envio feito (id)."""
    out = dict(a)
    for k, vb in b.items():
        va = out.get(k)
        if not va:
            out[k] = vb
            continue
        m = {**vb, **va}
        for r in REDES:
            ra, rb = va.get(r) or {}, vb.get(r) or {}
            if rb.get("id") and not ra.get("id") and ra.get("falhou") != rb["id"]:
                m[r] = rb
        out[k] = m
    return out


def sincronizar_baixar():
    """Registro compartilhado entre o Mac e o reserva do GitHub: fica na Release, não no git."""
    with tempfile.TemporaryDirectory() as tmp:
        if _gh("release", "download", RELEASE_TAG, "-p", "ccxp_live.json", "-D", tmp).returncode == 0:
            remoto = json.loads(Path(tmp, "ccxp_live.json").read_text(encoding="utf-8"))
            _save(_juntar(_load(), remoto))


def sincronizar_subir(mac: bool):
    with tempfile.TemporaryDirectory() as tmp:
        arq = Path(tmp, "ccxp_live.json")
        arq.write_text(json.dumps(_load(), ensure_ascii=False, indent=1), encoding="utf-8")
        _gh("release", "upload", RELEASE_TAG, str(arq), "--clobber")
        if mac:
            bat = Path(tmp, "mac_batida.txt")
            bat.write_text(datetime.now(BRT).isoformat(timespec="minutes"))
            _gh("release", "upload", RELEASE_TAG, str(bat), "--clobber")


def reserva_devida() -> bool:
    """O GitHub só age se o Mac não roda há mais de 75 min (dormiu ou foi fechado)."""
    if datetime.now(BRT) > ATE:
        return False
    with tempfile.TemporaryDirectory() as tmp:
        if _gh("release", "download", RELEASE_TAG, "-p", "mac_batida.txt", "-D", tmp).returncode:
            return True
        ultima = datetime.fromisoformat(Path(tmp, "mac_batida.txt").read_text().strip())
    return datetime.now(BRT) - ultima > timedelta(minutes=75)


def status():
    st = _load()
    for k, v in sorted(st.items(), key=lambda kv: kv[1].get("postado_ig", "")):
        destino = v.get("pulado") or " / ".join(
            f"{r}: {(v.get(r) or {}).get('quando', '')[11:16] or (v.get(r) or {}).get('erro') or (v.get(r) or {}).get('pulado')}"
            for r in ("tiktok", "youtube"))
        print(f"{v.get('postado_ig','')[5:16]} {v['tipo']:5} {destino} · {v.get('titulo','')[:60]}")


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "status":
        status()
    elif cmd == "reserva":                 # GitHub Actions: só roda se o Mac estiver parado
        devida = reserva_devida()
        print(f"reserva devida: {devida}")
        if os.environ.get("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a") as f:
                f.write(f"devida={'true' if devida else 'false'}\n")
    else:
        mac = "--mac" in sys.argv
        sincronizar_baixar()
        print(rodar(dry="--dry" in sys.argv))
        if "--dry" not in sys.argv:
            sincronizar_subir(mac)


if __name__ == "__main__":
    main()
