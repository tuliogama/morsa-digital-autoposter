"""Harry Potter HBO, eps 1 e 2 (29/12/2026). Aprovado pelo Túlio às 17h30: "Pode meter marcha.
Coloca pra sair hoje em todas as redes".

longo          -> YouTube (Zernio), com capa e legenda .srt
curto N HH:MM  -> Instagram, TikTok, YouTube Shorts e Reel na Página do Facebook, no horário (BRT)
Antes de cada envio confere se a mesma legenda já está na rede: nunca publica duas vezes.
"""
import hashlib, json, os, subprocess, sys, time, urllib.request, urllib.error, uuid
from datetime import datetime, timedelta, timezone
sys.path.insert(0, "src")
from publishers import youtube, tiktok, facebook, instagram
from publishers.tiktok import _api
from ccxp_live import _mesma_legenda

BRT = timezone(timedelta(hours=-3))
REPO = os.environ.get("GITHUB_REPOSITORY", "tuliogama/morsa-digital-autoposter")
RAW = f"https://raw.githubusercontent.com/{REPO}/claude/project-thread-e1qd6a/media"
TAG = "longos-youtube"
G = "https://graph.facebook.com/v22.0"
MD5 = "115c779a54939cec64fe0071066fbaf5"
TAGS = ["harry potter", "harry potter hbo", "série harry potter", "hbo max", "hogwarts", "harry potter episódio 1",
        "harry potter episódio 2", "review harry potter", "voldemort", "dumbledore", "morsa"]
LONGO_TITLE = "Harry Potter da HBO: eu tava errado (episódios 1 e 2)"
LONGO_DESC = """Contém spoilers dos episódios 1 e 2.

Eu fui assistir a nova série de Harry Potter da HBO com medo de ser só hype. Saí querendo mais 12 episódios. Nesse vídeo: o Harry atrevido, a tirada no Malfoy, a noite do Voldemort na casa dos Potter, os bruxos no mundo trouxa, Gringotes, Hogwarts e o novo Dumbledore.

A série tem episódio novo todo domingo na HBO e na HBO Max. O próximo sai dia 3 de janeiro.

E você, o que achou da série? Comenta aqui embaixo 👇

#HarryPotter #HBOMax #Hogwarts #Series #CulturaPop"""
CURTOS = {
 "1": ("O Harry virou outro! Harry Potter da HBO (spoilers dos eps 1 e 2)", """A nova série de Harry Potter já deixou uma coisa clara: esse Harry responde.

Nos filmes ele passava um tempão quietinho. Aqui ele já chega atrevido, do jeito que quem leu os livros diz que ele é, e ainda dá uma tirada no Malfoy no Expresso de Hogwarts. E a Hermione sozinha no vagão, tentando fazer amigos? Fofa demais. ⚡

Você prefere o Harry atrevido ou o dos filmes? Comenta aqui embaixo 👇

#HarryPotter #HBOMax #DracoMalfoy #Hermione #CulturaPop"""),
 "2": ("Eu tava errado sobre Harry Potter da HBO (spoilers dos eps 1 e 2)", """Eu achei que a série de Harry Potter era só pra viver do hype. Não podia estar mais errado.

Fui com a nostalgia dos filmes na cabeça e um pé atrás. Dois episódios depois, o elenco, os cenários e o enredo me ganharam. 🏰

E você, a série já te convenceu? Comenta aqui embaixo 👇

#HarryPotter #HBOMax #Hogwarts #Series #CulturaPop"""),
 "3": ("Os filmes de Harry Potter mal mostraram isso (spoilers dos eps 1 e 2)", """A série de Harry Potter abriu com a noite que os filmes quase não mostraram: o Voldemort na casa dos Potter.

E depois vem a melhor parte: os bruxos comemorando na rua, todos coloridos, no meio do mundo trouxa. Olha a diferença pro tio Válter. 🧙

Ficou melhor que nos filmes? Comenta aqui embaixo 👇

#HarryPotter #HBOMax #Voldemort #Series #CulturaPop"""),
}


def log(*a): print(datetime.now(BRT).strftime("%H:%M:%S"), *a, flush=True)


def graph(path):
    with urllib.request.urlopen(f"{G}/{path}&access_token={os.environ['FB_ACCESS_TOKEN']}", timeout=60) as r:
        return json.loads(r.read())


def hospedar(path):
    """Sobe na Release pública (a Meta e a Zernio buscam o vídeo por URL)."""
    if subprocess.run(["gh", "release", "view", TAG, "--repo", REPO], capture_output=True).returncode:
        subprocess.run(["gh", "release", "create", TAG, "--repo", REPO, "--title", "Vídeos longos do YouTube", "--notes", "Arquivos dos longos."])
    subprocess.run(["gh", "release", "upload", TAG, path, "--repo", REPO, "--clobber"], check=True)
    url = f"https://github.com/{REPO}/releases/download/{TAG}/{os.path.basename(path)}"
    tam = subprocess.run(["curl", "-sIL", "-o", "/dev/null", "-w", "%{http_code} %header{content-length}", url], capture_output=True, text=True).stdout
    log("arquivo", url, tam); assert tam.startswith("200"), tam
    return url


# ---- o que já está em cada rede com esta legenda (devolve o link ou o id; None = nada)
def na_zernio(texto, rede):
    for p in _api("GET", "/posts?limit=50&page=1").get("posts", []):
        for pl in p.get("platforms", []):
            if pl.get("platform") == rede and "failed" not in (pl.get("status"), p.get("status")) and _mesma_legenda(texto, p.get("content") or ""):
                return p["_id"]


def no_instagram(texto):
    for m in graph(f"{os.environ['IG_USER_ID']}/media?fields=caption,permalink&limit=15").get("data", []):
        if _mesma_legenda(texto, m.get("caption") or ""): return m["permalink"]


def no_facebook(texto):
    for m in graph(f"{os.environ['FB_PAGE_ID']}/video_reels?fields=description,permalink_url&limit=15").get("data", []):
        if _mesma_legenda(texto, m.get("description") or ""): return "https://www.facebook.com" + m.get("permalink_url", "")


def espera_zernio(pid, rede):
    for _ in range(60):
        post = _api("GET", f"/posts/{pid}").get("post", {})
        if post.get("status") in ("published", "failed", "partial"):
            e = next((p for p in post.get("platforms", []) if p.get("platform") == rede), {})
            if post["status"] != "published": raise RuntimeError(json.dumps(e)[:400])
            return e.get("platformPostUrl") or pid
        time.sleep(10)
    return f"{pid} (ainda processando)"


def yt(url, desc, titulo, capa):
    pid = na_zernio(desc, "youtube")
    if not pid:
        body = {"content": desc[:4900], "mediaItems": [{"type": "video", "url": url, "thumbnail": capa}],
                "platforms": [{"platform": "youtube", "accountId": youtube.account_id(),
                               "platformSpecificData": {"title": titulo[:100], "visibility": "public", "categoryId": "1", "madeForKids": False}}],
                "tags": TAGS, "publishNow": True}
        pid = _api("POST", "/posts", body)["post"]["_id"]
    return espera_zernio(pid, "youtube")


def tk(url, legenda):
    pid = na_zernio(legenda, "tiktok") or tiktok.post_video(url, legenda, wait=False)["id"]
    return espera_zernio(pid, "tiktok")


def ig(url, legenda, capa, com_capa=True):
    ja = no_instagram(legenda)
    if ja: return ja
    original = instagram._post
    def _post(u, params, *a, **k):          # a capa entra só na criação do container do Reel
        if com_capa and params.get("media_type") == "REELS": params = {**params, "cover_url": capa}
        return original(u, params, *a, **k)
    instagram._post = _post
    try: mid = instagram.publish_reel_from_url(url, legenda)["id"]
    finally: instagram._post = original
    return graph(f"{mid}?fields=permalink")["permalink"]


def fb(url, legenda, capa):
    ja = no_facebook(legenda)
    if ja: return ja
    vid = facebook.post_reel(url, legenda)["id"]
    img = urllib.request.urlopen(capa, timeout=60).read(); b = uuid.uuid4().hex
    campo = lambda n, v: f'--{b}\r\nContent-Disposition: form-data; name="{n}"\r\n\r\n{v}\r\n'.encode()
    corpo = (campo("is_preferred", "true") + campo("access_token", os.environ["FB_ACCESS_TOKEN"]) +
             f'--{b}\r\nContent-Disposition: form-data; name="source"; filename="capa.jpg"\r\nContent-Type: image/jpeg\r\n\r\n'.encode() + img + f"\r\n--{b}--\r\n".encode())
    try:
        with urllib.request.urlopen(urllib.request.Request(f"{G}/{vid}/thumbnails", data=corpo, method="POST",
                headers={"Content-Type": f"multipart/form-data; boundary={b}"}), timeout=60) as r: log("capa facebook", r.read()[:100])
    except urllib.error.HTTPError as e: log("capa facebook falhou", e.code, e.read()[:200])
    return f"https://www.facebook.com/reel/{vid}"


def srt(link, url):
    vid = link.rstrip("/").split("/")[-1].split("=")[-1]
    req = urllib.request.Request(f"https://api.zernio.com/v2/accounts/{youtube.account_id()}/youtube-videos/{vid}/edits", method="POST",
        data=json.dumps({"platformOptions": {"subtitles": [{"url": url, "language": "pt-BR"}]}}).encode(),
        headers={"Authorization": f"Bearer {os.environ['ZERNIO_API_KEY']}", "Content-Type": "application/json",
                 "User-Agent": "Mozilla/5.0", "Idempotency-Key": uuid.uuid4().hex})
    try:
        with urllib.request.urlopen(req, timeout=60) as r: log("srt", r.read()[:300])
    except urllib.error.HTTPError as e: log("srt falhou", e.code, e.read()[:300])


def tenta(nome, *fns):
    """Tenta cada função até dar certo. Cada uma confere antes se o post já saiu."""
    for i, fn in enumerate(fns):
        try:
            r = fn(); print("RESULTADO", nome, r, flush=True); return r
        except Exception as e:
            log(nome, f"falhou {i+1}/{len(fns)}:", str(e)[:400])
            if i < len(fns) - 1: time.sleep(60)
    print("RESULTADO", nome, "FALHOU", flush=True)


def longo():
    path = "/tmp/harry_potter_longo.mp4"
    with open(path, "wb") as out:
        for i in range(3): out.write(open(f"media/longos/hp.part0{i}", "rb").read())
    assert hashlib.md5(open(path, "rb").read()).hexdigest() == MD5
    url = hospedar(path); f = lambda: yt(url, LONGO_DESC, LONGO_TITLE, f"{RAW}/thumbs/hp_longo.jpg")
    link = tenta("longo youtube", f, f)
    if link and link.startswith("http"):
        srt(link, f"{RAW}/longos/hp.srt")
        with open(os.environ["GITHUB_OUTPUT"], "a") as o: o.write(f"link={link}\n")
    if not link: sys.exit(1)


def curto(n, hora):
    titulo, legenda = CURTOS[n]
    url, capa = hospedar(f"media/reels/hp_curto{n}.mp4"), f"{RAW}/thumbs/hp_curto{n}.jpg"
    h, m = map(int, hora.split(":")); alvo = datetime(2026, 12, 29, h, m, tzinfo=BRT)
    falta = (alvo - datetime.now(BRT)).total_seconds()
    log(f"curto {n}: esperando {max(0, falta)/60:.0f} min até {hora}")
    if falta > 0: time.sleep(falta)
    if datetime.now(BRT).date() != alvo.date(): sys.exit("passou de hoje: não publico sem conferir")
    longo_url = os.environ.get("LONGO_URL") or ""
    corpo, tags = legenda.rsplit("\n\n", 1)
    desc = corpo + (f"\n\n▶ Vídeo completo: {longo_url}" if longo_url else "") + "\n\n" + tags
    i1, i2 = (lambda: ig(url, legenda, capa)), (lambda: ig(url, legenda, capa, com_capa=False))
    t, y, f = (lambda: tk(url, legenda)), (lambda: yt(url, desc, titulo, capa)), (lambda: fb(url, legenda, capa))
    r = [tenta(f"curto{n} instagram", i1, i2), tenta(f"curto{n} tiktok", t, t), tenta(f"curto{n} youtube", y, y), tenta(f"curto{n} facebook", f, f)]
    if not all(r): sys.exit(1)


if __name__ == "__main__":
    longo() if sys.argv[1] == "longo" else curto(sys.argv[2], sys.argv[3])
