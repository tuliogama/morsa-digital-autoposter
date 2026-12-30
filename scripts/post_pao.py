"""Teoria do pão de ló (18/12/2026, aprovado pelo Túlio: "Os dois aprovados, pode postar").

1. Longo no YouTube do Morsa (Zernio), com capa, tags e legenda .srt.
2. Curto nas 4 redes: Instagram (Graph API), TikTok e YouTube Shorts (Zernio), Reel na Página
   do Facebook (com capa). Falha numa rede não derruba as outras.
Uso no workflow: python3 scripts/post_pao.py [longo] [curto]
"""
import hashlib, json, os, subprocess, sys, time, urllib.request, urllib.error, uuid
sys.path.insert(0, "src")
from publishers.tiktok import _api
from publishers import youtube

REPO = os.environ.get("GITHUB_REPOSITORY", "tuliogama/morsa-digital-autoposter")
RAW = f"https://raw.githubusercontent.com/{REPO}/claude/project-thread-tby3i6/media"
TAG = "longos-youtube"
MD5 = "af1c7e6408f747b0238445e30e3d2217"
FIM = "Comenta aqui embaixo 👇"
AVISO = "ALERTA DE SPOILER de Vingadores: Doutor Destino. Só assiste se já viu o filme."
TAGS = ["homem-formiga", "scott lang", "cassie lang", "vingadores doutor destino", "avengers doomsday",
        "guerras secretas", "teoria marvel", "pão de ló", "reino quântico", "jovens vingadores", "mcu", "marvel"]

LONGO_TITLE = "A RECEITA DE PÃO DE LÓ ERA UM CÓDIGO? Homem-Formiga vai salvar Guerras Secretas (TEORIA)"
LONGO_DESC = f"""⚠️ {AVISO}

Naquela cena do Scott Lang com a Cassie, ele passa uma receita de pão de ló. E se não for só uma receita? Neste vídeo eu explico a teoria: cada passo da receita seria uma instrução escondida pra Cassie e os Jovens Vingadores sobreviverem às incursões e virarem o jogo em Vingadores: Guerras Secretas.

Quatro ovos, os frascos de partícula Pym. Espalhe sobre o creme, os trajes quânticos. Compartilhe com os amigos, Kate Bishop e Kamala Khan. Não coloque na geladeira, coma na hora: agir agora.

E aí, você compra essa teoria? {FIM}

Capítulos
0:00 O Homem-Formiga vai salvar o MCU de novo
0:17 Homem-Formiga 1 e 2: o Reino Quântico
0:44 Homem-Formiga 3 e o Kang
1:22 Por que ele vai ser importante em Guerras Secretas
1:29 A cena do pão de ló
2:07 A teoria: a receita era um código
2:41 O Reino Quântico e o mundo do Doutor Destino
3:15 E você, o que acha?

Segue o Morsa no Instagram e no TikTok: @morsadigital

#HomemFormiga #VingadoresDoutorDestino #GuerrasSecretas"""

CURTO_TITLE = "A receita de pão de ló do Scott era um código? (CONTÉM SPOILERS)"
CURTO_CAPTION = f"""{AVISO}

A receita de pão de ló que o Scott Lang passa pra Cassie não era só uma despedida: pra mim, era um código.

Quatro ovos = os quatro frascos de partícula Pym da viagem no tempo. Espalhe sobre o creme = vestir os trajes quânticos. Compartilhe com os amigos = não ir sozinha, levar a Kate Bishop e a Kamala Khan. Não coloque na geladeira, coma na hora = não esperar, agir agora. E o reino quântico seria o lugar seguro pra fugir das incursões e voltar no mundo que o Doutor Destino criou no final 🐜

Faz sentido ou eu tô louco? {FIM}

#homemformiga #vingadores #doutordestino #guerrassecretas #marvel"""


def sh(*a):
    r = subprocess.run(a, capture_output=True, text=True)
    print(" ".join(a[:4]), r.returncode, r.stderr[-300:], flush=True)
    return r


def wait_post(pid, plat):
    for _ in range(60):                          # até ~10 min
        time.sleep(10)
        post = _api("GET", f"/posts/{pid}").get("post", {})
        if post.get("status") in ("published", "failed", "partial"):
            e = next((p for p in post.get("platforms", []) if p.get("platform") == plat), {})
            return {"id": pid, "status": post.get("status"), "url": e.get("platformPostUrl"), "entry": json.dumps(e)[:300]}
    return {"id": pid, "status": "timeout"}


def yt_post(video_url, desc, title, thumb, tags):
    body = {"content": desc[:4900], "mediaItems": [{"type": "video", "url": video_url, "thumbnail": thumb}],
            "platforms": [{"platform": "youtube", "accountId": youtube.account_id(),
                           "platformSpecificData": {"title": title[:100], "visibility": "public", "categoryId": "1",
                                                    "madeForKids": False}}],
            "tags": tags, "publishNow": True}
    pid = _api("POST", "/posts", body).get("post", {}).get("_id")
    return wait_post(pid, "youtube")


def subtitles(video, srt_url):
    acc = youtube.account_id()
    req = urllib.request.Request(f"https://api.zernio.com/v2/accounts/{acc}/youtube-videos/{video}/edits", method="POST",
        data=json.dumps({"platformOptions": {"subtitles": [{"url": srt_url, "language": "pt-BR"}]}}).encode(),
        headers={"Authorization": f"Bearer {os.environ['ZERNIO_API_KEY']}", "Content-Type": "application/json",
                 "User-Agent": "Mozilla/5.0", "Idempotency-Key": uuid.uuid4().hex})
    try:
        with urllib.request.urlopen(req, timeout=60) as r: return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e: return {"erro": e.code, "body": e.read().decode()[:400]}
    except Exception as e: return {"erro": str(e)[:300]}


def fb_thumb(video_id, url):
    token = os.environ["FB_ACCESS_TOKEN"]
    img = urllib.request.urlopen(url, timeout=60).read()
    b = uuid.uuid4().hex
    parts = [f'--{b}\r\nContent-Disposition: form-data; name="is_preferred"\r\n\r\ntrue\r\n'.encode(),
             f'--{b}\r\nContent-Disposition: form-data; name="access_token"\r\n\r\n{token}\r\n'.encode(),
             f'--{b}\r\nContent-Disposition: form-data; name="source"; filename="capa.jpg"\r\nContent-Type: image/jpeg\r\n\r\n'.encode() + img + b"\r\n",
             f"--{b}--\r\n".encode()]
    req = urllib.request.Request(f"https://graph.facebook.com/v22.0/{video_id}/thumbnails", data=b"".join(parts), method="POST",
                                 headers={"Content-Type": f"multipart/form-data; boundary={b}"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r: return json.loads(r.read())
    except urllib.error.HTTPError as e: return {"erro": e.code, "body": e.read().decode()[:300]}


def longo():
    path = "/tmp/pao_de_lo_longo.mp4"
    with open(path, "wb") as out:
        for part in sorted(p for p in os.listdir("media/longos") if p.startswith("pao.part")):
            out.write(open(f"media/longos/{part}", "rb").read())
    md5 = hashlib.md5(open(path, "rb").read()).hexdigest()
    assert md5 == MD5, f"md5 {md5} != {MD5}"
    if subprocess.run(["gh", "release", "view", TAG, "--repo", REPO], capture_output=True).returncode:
        sh("gh", "release", "create", TAG, "--repo", REPO, "--title", "Vídeos longos do YouTube", "--notes", "Arquivos dos longos.")
    sh("gh", "release", "upload", TAG, path, "--repo", REPO, "--clobber")
    url = f"https://github.com/{REPO}/releases/download/{TAG}/pao_de_lo_longo.mp4"
    res = yt_post(url, LONGO_DESC, LONGO_TITLE, f"{RAW}/thumbs/pao_longo.jpg", TAGS)
    print("LONGO", json.dumps(res, ensure_ascii=False), flush=True)
    vid = (res.get("url") or "").rstrip("/").split("/")[-1].split("=")[-1]
    if vid:
        print("SRT", json.dumps(subtitles(vid, f"{RAW}/longos/pao.srt"), ensure_ascii=False)[:400], flush=True)
    return res.get("url")


def curto(longo_url=None, redes=("instagram", "tiktok", "youtube", "facebook")):
    from publishers.instagram import publish_reel_from_url, cap_hashtags
    from publishers import tiktok, facebook
    url = f"{RAW}/reels/pao_de_lo_curto.mp4"
    body, tags = CURTO_CAPTION.rsplit("\n\n", 1)
    yt_desc = body + (f"\n\n▶ Vídeo completo: {longo_url}" if longo_url else "") + "\n\n#HomemFormiga #VingadoresDoutorDestino #Shorts"
    out = {}
    for rede, fn in (
        ("instagram", lambda: publish_reel_from_url(url, CURTO_CAPTION)),
        ("tiktok", lambda: tiktok.post_video(url, CURTO_CAPTION)),
        ("youtube", lambda: yt_post(url, yt_desc, CURTO_TITLE, f"{RAW}/thumbs/pao_curto.jpg", TAGS + ["shorts"])),
        ("facebook", lambda: facebook.post_reel(url, cap_hashtags(CURTO_CAPTION))),
    ):
        if rede not in redes: continue
        for tent in range(2):
            try:
                out[rede] = fn(); break
            except Exception as e:
                out[rede] = {"erro": str(e)[:300]}
                print(f"{rede} falhou ({tent+1}/2): {e}", flush=True)
                time.sleep(30)
        print("PARCIAL", rede, json.dumps(out[rede], ensure_ascii=False, default=str)[:500], flush=True)
    fb = out.get("facebook") or {}
    fbid = fb.get("id") or fb.get("video_id") if isinstance(fb, dict) else None
    if fbid:
        out["facebook_capa"] = fb_thumb(fbid, f"{RAW}/thumbs/pao_curto.jpg")
    print("RESULT", json.dumps(out, ensure_ascii=False, default=str), flush=True)


def wait_until(iso_utc):
    from datetime import datetime, timezone
    t = datetime.fromisoformat(iso_utc).replace(tzinfo=timezone.utc)
    secs = (t - datetime.now(timezone.utc)).total_seconds()
    if secs > 0:
        print(f"esperando {secs/60:.0f} min (limite diário de upload do YouTube)", flush=True); time.sleep(secs)


if __name__ == "__main__":
    # 18/12 14h48: o YouTube estava no limite diário de uploads até 20:01 UTC (17h01 BRT).
    if sys.argv[1:] == ["redes"]:          # Instagram, TikTok e Facebook agora
        curto(redes=("instagram", "tiktok", "facebook"))
    elif sys.argv[1:] == ["youtube"]:      # longo + Shorts depois que o limite libera
        wait_until("2026-12-18T20:05:00")
        lu = None
        for tent in range(3):
            try:
                lu = longo(); break
            except Exception as e:
                print(f"longo falhou ({tent+1}/3): {e}", flush=True); time.sleep(600)
        curto(lu, redes=("youtube",))
        try:
            tk = _api("GET", "/posts/6b254879eb49dc8df711bb3e").get("post", {})
            print("TIKTOK", tk.get("status"), json.dumps(tk.get("platforms", []))[:400], flush=True)
        except Exception as e:
            print("TIKTOK erro", e, flush=True)
