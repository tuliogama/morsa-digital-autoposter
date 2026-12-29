"""Só leitura: o que já saiu e o que está agendado hoje, antes de publicar o Harry Potter."""
import json, os, sys, urllib.request
from collections import Counter
from datetime import datetime, timezone, timedelta
sys.path.insert(0, "src")
from publishers.tiktok import _api
B = timezone(timedelta(hours=-3)); T = os.environ["FB_ACCESS_TOKEN"]; G = "https://graph.facebook.com/v22.0"
def g(p):
    try:
        with urllib.request.urlopen(f"{G}/{p}&access_token={T}", timeout=60) as r: return json.loads(r.read())
    except urllib.error.HTTPError as e: return {"erro": e.code, "body": e.read().decode()[:200]}
h = lambda s: datetime.fromisoformat(s.replace("Z", "+00:00").replace("+0000", "+00:00")).astimezone(B).strftime("%d/%m %H:%M")
print("CONTAS", [(a.get("platform"), a.get("username") or a.get("displayName"), a.get("isActive")) for a in _api("GET", "/accounts").get("accounts", [])])
for p in _api("GET", "/posts?limit=60&page=1").get("posts", []):
    q = p.get("scheduledFor") or p["createdAt"]
    print("ZERNIO", h(q), p.get("status"), [(x.get("platform"), x.get("status")) for x in p.get("platforms", [])], (p.get("content") or "")[:50].replace("\n", " "))
for m in g(f"{os.environ['IG_USER_ID']}/media?fields=caption,media_type,media_product_type,timestamp&limit=40").get("data", []):
    if m.get("media_product_type") == "REELS": print("IG", h(m["timestamp"]), (m.get("caption") or "")[:60].replace("\n", " "))
r = g(f"{os.environ['FB_PAGE_ID']}/video_reels?fields=description,created_time&limit=70")
for m in r.get("data", []): print("FB", h(m["created_time"]), (m.get("description") or "")[:60].replace("\n", " "))
if "erro" in r: print("FB", r)
r = g(f"{os.environ['FB_PAGE_ID']}/scheduled_posts?fields=message,scheduled_publish_time&limit=25")
print("FBSCHED", json.dumps(r)[:1500])
