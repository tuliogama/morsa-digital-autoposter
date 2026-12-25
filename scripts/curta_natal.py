"""Curta "Feliz Natal | As Aventuras do Morsa" (24/12/2026): confere e publica no Instagram e na Página.

Uso no workflow desta branch: python3 scripts/curta_natal.py check
"""
import json, os, sys, urllib.error, urllib.request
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


if __name__ == "__main__":
    check()
