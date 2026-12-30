"""
Reposta no Instagram do Morsa um reel de outro perfil, com crédito (data/repost/pedido.json):
  {"fase": "baixar" ou "publicar", "perfil", "codigo", "titulo", "legenda", "chave", "video" (opcional)}
O vídeo vem do arquivo "video" do repositório ou, sem ele, da API da Meta (business_discovery), que só
funciona com conta profissional e não entrega o arquivo de todo reel.
"baixar" só guarda o MP4 e uma folha de quadros em /tmp/repost para conferência.
"publicar" posta, a menos que um dos 30 últimos posts já tenha a "chave" na legenda.
"""
import json
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
SAIDA = Path("/tmp/repost")


def api(caminho, **params):
    from publishers.instagram import GRAPH_URL
    params["access_token"] = os.environ["FB_ACCESS_TOKEN"]
    try:
        with urllib.request.urlopen(f"{GRAPH_URL}/{caminho}?{urllib.parse.urlencode(params)}", timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise SystemExit(f"Meta recusou: {e.read().decode()[:500]}")


def achar(perfil, codigo):
    cursor = ""
    for _ in range(8):
        campos = f"media.limit(25){cursor}{{permalink,caption,media_type,media_url,timestamp}}"
        dados = api(os.environ["IG_USER_ID"], fields=f"business_discovery.username({perfil}){{{campos}}}")
        media = dados["business_discovery"].get("media", {})
        for m in media.get("data", []):
            if f"/{codigo}" in m.get("permalink", ""):
                return m
        depois = media.get("paging", {}).get("cursors", {}).get("after")
        if not depois:
            break
        cursor = f".after({depois})"
    raise SystemExit(f"{codigo} não apareceu nos posts de @{perfil}")


def main():
    p = json.loads((ROOT / "data/repost/pedido.json").read_text(encoding="utf-8"))
    origem = f"https://www.instagram.com/reel/{p['codigo']}/"
    SAIDA.mkdir(exist_ok=True)
    if p.get("video"):
        video = ROOT / p["video"]
    else:
        m = achar(p["perfil"], p["codigo"])
        print("achado:", m["permalink"], m["media_type"], m["timestamp"], "| vídeo liberado:", "media_url" in m)
        if "media_url" not in m:
            raise SystemExit("a Meta não libera o arquivo deste reel")
        video = SAIDA / "video.mp4"
        urllib.request.urlretrieve(m["media_url"], video)
    if p["fase"] == "baixar":
        print(subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                              "format=duration,size:stream=codec_name,width,height", "-of", "json", str(video)],
                             capture_output=True, text=True, check=True).stdout)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-vf",
                        "fps=1/3,scale=270:-2,tile=6x5", "-frames:v", "1", str(SAIDA / "quadros.jpg")], check=True)
        return
    for post in api(f"{os.environ['IG_USER_ID']}/media", fields="caption,permalink", limit=30)["data"]:
        if p["chave"].lower() in (post.get("caption") or "").lower():
            raise SystemExit(f"já está no Instagram: {post['permalink']}")
    from posts_log import record_post
    from publishers.instagram import publish_video_reel
    media_id = publish_video_reel(str(video), p["legenda"])["id"]
    record_post(media_id, "instagram_reel",
                {"title": p["titulo"], "source": f"repost de @{p['perfil']}", "url": origem}, p["legenda"])
    print("publicado:", api(media_id, fields="permalink")["permalink"])


if __name__ == "__main__":
    main()
