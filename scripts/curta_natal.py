"""Curta "Feliz Natal | As Aventuras do Morsa" (24/12/2026): confere e publica no Instagram e na Página.

Uso no workflow desta branch: python3 scripts/curta_natal.py check|publicar
"""
import json, logging, os, subprocess, sys, tempfile, time, urllib.error, urllib.request
sys.path.insert(0, "src")
G = "https://graph.facebook.com/v22.0"
TOK, IG, PG = os.environ["FB_ACCESS_TOKEN"], os.environ["IG_USER_ID"], os.environ["FB_PAGE_ID"]


def get(path):
    try:
        with urllib.request.urlopen(f"{G}/{path}&access_token={TOK}", timeout=30) as r:
            return json.loads(r.read()).get("data", [])
    except urllib.error.HTTPError as e:
        print("ERRO", path.split("?")[0], e.code, e.read().decode()[:300]); return None


def check():
    for m in get(f"{IG}/media?fields=id,timestamp,media_product_type,permalink,caption&limit=20") or []:
        print("IG", m["timestamp"], m.get("media_product_type"), m.get("permalink"), (m.get("caption") or "")[:80].replace("\n", " "))
    for m in get(f"{IG}/stories?fields=id,timestamp,media_type,permalink") or []:
        print("STORY", m.get("timestamp"), m.get("media_type"), m.get("permalink"))
    for p in ("video_reels", "videos"):
        for m in get(f"{PG}/{p}?fields=id,created_time,published,status,length,permalink_url,description,scheduled_publish_time&limit=20") or []:
            print("FB", p, m.get("created_time"), m.get("published"), json.dumps(m.get("status"))[:200], m.get("length"), m.get("permalink_url"), (m.get("description") or "")[:80].replace("\n", " "))
    from publishers.tiktok import _api
    for post in _api("GET", "/posts?limit=50").get("posts", []):
        t = json.dumps(post, ensure_ascii=False)
        if "elizNatal" in t or "Esse curta" in t or "feliznatal" in t:
            print("ZERNIO", post.get("_id"), post.get("status"), post.get("scheduledFor"), json.dumps(post.get("mediaItems"))[:600],
                  [(x.get("platform"), x.get("platformPostUrl")) for x in post.get("platforms", [])])


VIDEO = "https://media.zernio.com/media/1798078092193_d239def540872bc7_Feliz_Natal_-_FINAL_v7_-_9x16_Instagram.mp4"
CAPTION = """Feliz Natal, clã! 🎄

Esse curta é o nosso presente pra vocês e marca a estreia do nosso nome novo: a partir de agora, a página é só Morsa. Mesma turma, mesmo @, a mesma cultura pop sem enrolação.

Obrigado por cada comentário, compartilhamento e discussão em 2026. Bora pra 2027!

Animação: Omni Creatures

#morsa #feliznatal #asaventurasdomorsa #animacao #culturapop"""
REPO, TAG = os.environ.get("GITHUB_REPOSITORY", ""), "ccxp26-ao-vivo"


def ja_no_ig():
    data = get(f"{IG}/media?fields=id,permalink,caption&limit=10")
    if data is None:
        raise SystemExit("não deu para conferir o Instagram: nada publicado")
    return next((m for m in data if "Esse curta é o nosso presente" in (m.get("caption") or "")), None)


def fora_do_repasse(media_id):
    """O repasse automático (ccxp_live.py) mandaria o reel de novo ao TikTok e ao YouTube, onde ele já está."""
    with tempfile.TemporaryDirectory() as tmp:
        arq = os.path.join(tmp, "ccxp_live.json")
        for _ in range(3):
            subprocess.run(["gh", "release", "download", TAG, "-p", "ccxp_live.json", "-D", tmp, "--clobber", "--repo", REPO], check=True)
            st = json.load(open(arq, encoding="utf-8"))
            if media_id in st:
                print("REPASSE marcado", st[media_id]); return
            st[media_id] = {"tipo": "reel", "dur": 67.1, "pulado": "curta de Natal: já saiu no TikTok, YouTube e Facebook"}
            json.dump(st, open(arq, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            subprocess.run(["gh", "release", "upload", TAG, arq, "--clobber", "--repo", REPO], check=True)
            time.sleep(5)
        raise SystemExit("REPASSE não ficou marcado")


def publicar():
    from publishers.instagram import _clean_caption, _post, _publish_container
    m = ja_no_ig()
    if m:
        print("JÁ ESTAVA", m["permalink"])
    else:
        cid = _post(f"{G}/{IG}/media", {"media_type": "REELS", "video_url": VIDEO, "caption": _clean_caption(CAPTION),
                                        "share_to_feed": "true", "thumb_offset": "16500", "access_token": TOK}, timeout=60)["id"]
        for _ in range(80):                       # até ~13 min: o arquivo tem 130 MB
            time.sleep(10)
            with urllib.request.urlopen(f"{G}/{cid}?fields=status_code,status&access_token={TOK}", timeout=30) as r:
                s = json.loads(r.read())
            if s.get("status_code") in ("FINISHED", "ERROR", "EXPIRED"):
                break
        print("CONTAINER", s)
        if s.get("status_code") != "FINISHED":
            raise SystemExit("a Meta não terminou de processar: nada publicado")
        m = ja_no_ig()                            # a tarefa do PC pode ter publicado enquanto isso
        if not m:
            mid = _publish_container(IG, TOK, cid)
            fora_do_repasse(mid)
            m = ja_no_ig() or {"id": mid}
            print("PUBLICADO", m.get("id"), m.get("permalink"))
    fora_do_repasse(m["id"])


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    if sys.argv[1:] == ["publicar"]:
        publicar()
    else:
        for i, p in enumerate((f"{PG}/video_reels?fields=id,length,published,privacy,status,permalink_url,description&limit=3",)):
            for m in get(p) or []:
                if "Esse curta" in (m.get("description") or ""):
                    print("FBCURTA", json.dumps(m, ensure_ascii=False))
        todos = get(f"{IG}/media?fields=id,timestamp,permalink,caption&limit=30")
        print("IGLIDOS", None if todos is None else len(todos))
        for m in todos or []:
            if "Esse curta é o nosso presente" in (m.get("caption") or ""):
                print("IGCURTA", m["id"], m["timestamp"], m["permalink"])
