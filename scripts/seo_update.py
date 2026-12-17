"""SEO dos vídeos do Doomsday no YouTube (17/12/2026, pedido do Túlio: "tem que engajar").
Troca título, descrição, tags, idioma e capa dos 2 longos e dos 8 Shorts já publicados (Zernio
update-metadata), sobe a legenda .srt dos longos, recoloca o Short do Homem-Formiga agendado com
capa, e tenta a capa dos Reels na Página do Facebook. Uso: python3 scripts/seo_update.py
"""
import json, os, sys, urllib.request, urllib.parse, uuid
sys.path.insert(0, "src")
sys.path.insert(0, "scripts")
from publishers.tiktok import _api
from publishers import youtube

RAW = "https://raw.githubusercontent.com/tuliogama/morsa-digital-autoposter/claude/project-thread-4ti9ed/media"
SEM_URL, COM_URL = "https://youtu.be/aA-s5LhpEf8", "https://youtu.be/OEeAFJLNR6w"
TAGS_BASE = ["vingadores doutor destino", "avengers doomsday", "vingadores doomsday", "doutor destino",
             "robert downey jr", "marvel", "mcu", "vingadores 5"]
HASH = "#VingadoresDoutorDestino #AvengersDoomsday #Marvel"

CAP_SEM = """0:00 Nota 10 ou nota 2?
0:35 O começo do filme
1:21 O CGI
1:51 Quarteto e X-Men juntos
2:29 O Doutor Destino
2:44 Uma ode ao Robert Downey Jr.
3:10 Meu veredito
3:37 Thor e Steve Rogers
4:10 A cena antes dos créditos
4:37 Nota final"""
CAP_COM = """0:00 Nota 10 ou nota 2?
0:35 O começo do filme
1:21 O CGI
1:51 Quarteto e X-Men juntos
2:43 O Doutor Destino
2:58 Uma ode ao Robert Downey Jr.
3:32 ⚠️ SPOILERS: de Robert viemos, a Robert iremos
4:09 O plano
5:13 O final do final
6:00 Thor, Steve Rogers e a cena que me fez chorar
6:23 A cena antes dos créditos
7:10 Nota final"""

LONGOS = {
  "sem": dict(post="6b2415f7beb3c11690382e99", video="aA-s5LhpEf8", thumb="thumbs/longo_sem.jpg", srt="longos/sem.srt",
    title="VINGADORES: DOUTOR DESTINO é NOTA 10 ou BOMBA? Crítica SEM SPOILERS | Avengers Doomsday",
    description=f"""Vingadores: Doutor Destino (Avengers: Doomsday) é nota 10 ou bomba? Crítica SEM SPOILERS do novo filme dos Vingadores com o Robert Downey Jr. como Doutor Destino.

Saí do cinema oscilando: fica bom, fica ruim, fica bom de novo. Aqui eu explico meu critério pra dar nota, o que achei do começo, do CGI, de Vingadores, Quarteto Fantástico e X-Men juntos e do Doutor Destino, sem contar nada do filme.

E pra você, qual a nota? Comenta aqui embaixo 👇

▶ Já viu o filme? O FINAL EXPLICADO, com spoilers: {COM_URL}

Capítulos
{CAP_SEM}

{HASH} #CriticaSemSpoiler""",
    tags=TAGS_BASE + ["vingadores doutor destino critica", "vingadores doutor destino sem spoiler", "avengers doomsday review",
                      "avengers doomsday critica", "vingadores doutor destino é bom", "review sem spoilers"]),
  "com": dict(post="6b24161abeb3c11690382f56", video="OEeAFJLNR6w", thumb="thumbs/longo_com.jpg", srt="longos/com.srt",
    title="VINGADORES: DOUTOR DESTINO FINAL EXPLICADO e minha TEORIA (COM SPOILERS) | Avengers Doomsday",
    description=f"""⚠️ SPOILERS de Vingadores: Doutor Destino (Avengers: Doomsday) a partir de 3:32. Até ali o vídeo é sem spoiler.

Vingadores: Doutor Destino, o final explicado: minha teoria é que esse filme existe pra dizer "de Robert viemos, a Robert iremos". Explico por que o filme é uma ode ao Robert Downey Jr., o plano, o final do final e por que eu fiquei curioso pro próximo filme.

Faz sentido pra você? Comenta aqui embaixo 👇

▶ Ainda não viu? Crítica SEM SPOILERS: {SEM_URL}

Capítulos
{CAP_COM}

{HASH} #FinalExplicado""",
    tags=TAGS_BASE + ["vingadores doutor destino final explicado", "avengers doomsday final explicado", "avengers doomsday spoilers",
                      "vingadores doutor destino spoilers", "final explicado", "teoria marvel"]),
}

def short_desc(caption):
    body = caption.rsplit("\n\n", 1)[0]
    return f"{body}\n\n▶ Crítica completa sem spoiler: {SEM_URL}\n▶ Final explicado (spoilers): {COM_URL}\n\n{HASH} #Shorts"

from post_shorts import SHORTS
SHORT_IDS = {"comeco": ("6b24317e479934797aa4b9d9", "PexLm8sMUt8"), "cenafinal": ("6b24361a7e17842555de5fa4", "GsOZ-FbbTqs"),
             "robert": ("6b243ae58f320d5d582b45a2", "V6TrhAzJyfk"), "tony": ("6b243f883a7281652f8eb8a9", "hvgzpGk2uJQ"),
             "cgi": ("6b24281389e147fc321388c7", "4HiTsTcvrWI"), "nota": ("6b241ec487bdb130976a57e4", "z7IJSrgu4ac"),
             "thor": ("6b242cbd754175106c176d87", "aMFOgIhnmfA"), "doom": ("6b242374d9acf3ed4da18241", "uB2l4VQlI14")}
FB_IDS = {"comeco": "1835733440981018", "cenafinal": "1049913320700357", "robert": "1179655581477137", "tony": "3648854558615966",
          "cgi": "1209048298745506", "nota": "1034065322466673", "thor": "1691684352658640", "doom": "4112572619047903",
          "formiga": "2587595125067944"}
SHORT_TITLES = {
  "nota": "VINGADORES: DOUTOR DESTINO é NOTA 10 ou NOTA 2? (sem spoiler)",
  "doom": "O DOUTOR DESTINO do Robert Downey Jr. é BRABO? | Vingadores: Doutor Destino",
  "cgi": "CGI DE PLAY 2? O problema de Vingadores: Doutor Destino",
  "thor": "THOR É O MVP de Vingadores: Doutor Destino (sem spoiler)",
  "comeco": "O COMEÇO de Vingadores: Doutor Destino é ABSURDO (sem spoiler)",
  "cenafinal": "A cena ANTES dos créditos de Vingadores: Doutor Destino (sem spoiler)",
  "robert": "DE ROBERT VIEMOS, A ROBERT IREMOS: minha teoria de Vingadores: Doutor Destino (SPOILERS)",
  "tony": "O FINAL DO FINAL de Vingadores: Doutor Destino (CONTÉM SPOILERS)",
  "formiga": "Você CHOROU em qual cena de Vingadores: Doutor Destino? (CONTÉM SPOILERS)",
}

def update(post, **fields):
    body = dict(platform="youtube", defaultLanguage="pt-BR", defaultAudioLanguage="pt-BR", **fields)
    try:
        r = _api("POST", f"/posts/{post}/update-metadata", body)
    except Exception as e:
        r = {"erro": str(e)[:400]}
        if "thumbnailUrl" in fields:   # capa recusada não pode derrubar o título
            body.pop("thumbnailUrl")
            try: r = {"sem_capa": _api("POST", f"/posts/{post}/update-metadata", body), "erro_capa": r["erro"]}
            except Exception as e2: r["erro2"] = str(e2)[:300]
    return r

def subtitles(video, srt_url):
    acc = youtube.account_id()
    req = urllib.request.Request(f"https://api.zernio.com/v2/accounts/{acc}/youtube-videos/{video}/edits", method="POST",
        data=json.dumps({"platformOptions": {"subtitles": [{"url": srt_url, "language": "pt-BR"}]}}).encode(),
        headers={"Authorization": f"Bearer {os.environ['ZERNIO_API_KEY']}", "Content-Type": "application/json", "User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r: return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e: return {"erro": e.code, "body": e.read().decode()[:400]}
    except Exception as e: return {"erro": str(e)[:300]}

def fb_thumb(video_id, url):
    """Capa do Reel/vídeo na Página: POST /{video}/thumbnails com o arquivo."""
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

out = {}
for k, v in LONGOS.items():
    assert len(v["title"]) <= 100, (k, len(v["title"]))
    out[f"longo_{k}"] = update(v["post"], title=v["title"], description=v["description"], tags=v["tags"],
                               thumbnailUrl=f"{RAW}/{v['thumb']}")
    out[f"longo_{k}_srt"] = subtitles(v["video"], f"{RAW}/{v['srt']}")
    print(k, json.dumps(out[f"longo_{k}"], ensure_ascii=False), json.dumps(out[f"longo_{k}_srt"], ensure_ascii=False)[:300], flush=True)

for k, (post, vid) in SHORT_IDS.items():
    t = SHORT_TITLES[k]; assert len(t) <= 100, (k, len(t))
    tags = TAGS_BASE + ["shorts", "vingadores doutor destino shorts"]
    out[k] = update(post, title=t, description=short_desc(SHORTS[k][2]), tags=tags, thumbnailUrl=f"{RAW}/thumbs/short_{k}.jpg")
    print(k, json.dumps(out[k], ensure_ascii=False), flush=True)

# Homem-Formiga: troca o agendado por um com capa e título novos
OLD = "6b2444c03cd4a5cabd4c1468"
try:
    _api("DELETE", f"/posts/{OLD}")
    cap = short_desc(SHORTS["formiga"][2])
    body = {"content": cap[:4900], "mediaItems": [{"type": "video", "url": f"{RAW}/reels/doomsday_formiga.mp4",
            "thumbnail": f"{RAW}/thumbs/short_formiga.jpg"}],
            "platforms": [{"platform": "youtube", "accountId": youtube.account_id(),
                           "platformSpecificData": {"title": SHORT_TITLES["formiga"], "visibility": "public", "categoryId": "1",
                                                    "madeForKids": False}}],
            "tags": TAGS_BASE + ["shorts"], "scheduledFor": "2026-12-18T17:15:00", "timezone": "America/Sao_Paulo"}
    p = _api("POST", "/posts", body).get("post", {})
    out["formiga"] = {"id": p.get("_id"), "status": p.get("status")}
except Exception as e:
    out["formiga"] = {"erro": str(e)[:300]}
print("formiga", json.dumps(out["formiga"]), flush=True)

for k, vid in FB_IDS.items():
    out[f"fb_{k}"] = fb_thumb(vid, f"{RAW}/thumbs/short_{k}.jpg")
    print("fb", k, json.dumps(out[f"fb_{k}"])[:200], flush=True)
print("RESULT", json.dumps(out, ensure_ascii=False))
