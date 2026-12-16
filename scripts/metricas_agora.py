import json, os, urllib.request
H = {"Authorization": f"Bearer {os.environ['ZERNIO_API_KEY']}"}
def get(u):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=40) as r: return json.loads(r.read())
    except Exception as e: return {"_erro": str(e)[:150], "_body": getattr(e, "read", lambda: b"")()[:400].decode("utf-8", "ignore")}
out = {}
for i in ("6b22a3c74ae0e60c0a87b404", "6b22a3ee8fa8b5c9970ffea6", "6b20513b0bec3cf0cbee082f"):
    p = get(f"https://zernio.com/api/v1/posts/{i}")
    out[i] = json.dumps(p, ensure_ascii=False)[:1500]
for pl in ("tiktok",):
    r = get(f"https://zernio.com/api/v1/analytics?platform={pl}&limit=10")
    out["an_"+pl] = [(p.get("latePostId"), p.get("publishedAt"), (p.get("analytics") or {}).get("views"), (p.get("content") or "")[:40]) for p in r.get("posts", [])][:6] if "posts" in r else r
print("METRICAS_JSON_INICIO"); print(json.dumps(out, ensure_ascii=False)); print("METRICAS_JSON_FIM")
