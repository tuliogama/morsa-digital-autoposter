"""Lista os vídeos de Natal já publicados no @morsadigital e baixa os arquivos (só leitura)."""
import json
import os
import re
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

G = "https://graph.facebook.com/v21.0"
TOKEN, IG = os.environ["FB_ACCESS_TOKEN"], os.environ["IG_USER_ID"]
TEMA = re.compile(r"natal|christmas|noel|himym|how ?i ?met|sch?erbatsky|robin sparkles|cenashimym", re.I)


def ler(caminho, **p):
    p["access_token"] = TOKEN
    try:
        with urllib.request.urlopen(f"{G}/{caminho}?{urllib.parse.urlencode(p)}", timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(e.read().decode("utf-8", "ignore")[:300]) from None


def baixar(m):
    try:
        m["views"] = ler(f"{m['id']}/insights", metric="views")["data"][0]["values"][0]["value"]
    except Exception:
        m["views"] = None
    base = f"saida/{m['timestamp'][:10]}_{m['id']}"
    for campo, ext in (("media_url", "mp4"), ("thumbnail_url", "jpg")):
        if m.get(campo):
            try:
                urllib.request.urlretrieve(m[campo], f"{base}.{ext}")
            except Exception as e:
                print("falhou", m["id"], campo, type(e).__name__)
    return m


os.makedirs("saida", exist_ok=True)
todos, depois = [], None
while True:
    p = {"fields": "id,media_type,media_product_type,timestamp,caption,permalink,media_url,thumbnail_url,"
                   "like_count,comments_count", "limit": 100}
    if depois:
        p["after"] = depois
    r = ler(f"{IG}/media", **p)
    todos += r.get("data", [])
    depois = r.get("paging", {}).get("cursors", {}).get("after")
    if not r.get("paging", {}).get("next"):
        break
print(len(todos), "posts, de", todos[-1]["timestamp"][:10], "a", todos[0]["timestamp"][:10])
achados = [m for m in todos if m["media_type"] == "VIDEO"
           and (TEMA.search(m.get("caption") or "") or "12-20" <= m["timestamp"][5:10] <= "12-27")]
with ThreadPoolExecutor(6) as ex:
    achados = list(ex.map(baixar, achados))
for m in achados:
    tem = "sim" if m.pop("media_url", None) else "NAO"
    m.pop("thumbnail_url", None)
    print(m["timestamp"][:16], m["permalink"], "views", m["views"], "curtidas", m.get("like_count"),
          "arquivo", tem, "|", (m.get("caption") or "")[:160].replace("\n", " "))
json.dump(achados, open("saida/lista.json", "w"), ensure_ascii=False, indent=1)
# candidatos vão para media/natal-classicos na mesma branch
