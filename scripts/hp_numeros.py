"""Só leitura: números do Harry Potter (48 h) e dos outros reels das 2 semanas, para comparar."""
import json, os, urllib.parse, urllib.request, urllib.error
T = os.environ["FB_ACCESS_TOKEN"]; G = "https://graph.facebook.com/v22.0"; IG = os.environ["IG_USER_ID"]
def get(u, h=None):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0", **(h or {})}), timeout=60) as r: return json.loads(r.read())
    except urllib.error.HTTPError as e: return {"erro": e.code, "body": e.read().decode()[:220]}
    except Exception as e: return {"erro": str(e)[:150]}
g = lambda p: get(f"{G}/{p}&access_token={T}")
def ins(mid, metr, extra=""):
    r = g(f"{mid}/insights?metric={metr}{extra}")
    return {d["name"]: (d.get("values") or [{}])[0].get("value", d.get("total_value")) for d in r["data"]} if "data" in r else r
HP = ("DhjC-NtxiwX", "DhjNRmXSFN-", "DhjXkrCv6Hp")
n = 0
for m in g(f"{IG}/media?fields=caption,permalink,media_product_type,timestamp,like_count,comments_count&limit=60").get("data", []):
    if m.get("media_product_type") != "REELS" or n >= 22: continue
    n += 1; hp = any(x in m["permalink"] for x in HP)
    print("IG", "HP" if hp else "--", m["timestamp"][:16], "L", m.get("like_count"), "C", m.get("comments_count"), json.dumps(ins(m["id"], "views,reach,saved,shares,reels_skip_rate,ig_reels_avg_watch_time")), (m.get("caption") or "")[:45].replace("\n", " "))
    if hp:
        for met in ("reach", "views"): print("   SPLIT", met, json.dumps(g(f"{m['id']}/insights?metric={met}&breakdown=follow_type"))[:400])
        for c in g(f"{m['id']}/comments?fields=text,like_count&limit=40").get("data", []): print("   COMENT", c.get("like_count"), c["text"][:140].replace("\n", " "))
for v in ("2182597849043249", "1536613188359466", "30022766340694405"):
    print("FB", v, json.dumps(g(f"{v}?fields=views,likes.summary(true).limit(0),comments.summary(true).limit(0)"))[:400])
    print("   FBINS", json.dumps(g(f"{v}/video_insights?metric=blue_reels_play_count,post_impressions_unique,post_video_avg_time_watched"))[:500])
Z = {"Authorization": f"Bearer {os.environ['ZERNIO_API_KEY']}"}
for pl in ("tiktok", "youtube"):
    r = get(f"https://zernio.com/api/v1/analytics?platform={pl}&source=all&fromDate=2026-12-15&limit=100&sortBy=date", Z)
    if "posts" not in r: print("Z", pl, r); continue
    for p in r["posts"]: 
        a = p.get("analytics") or {}; c = (p.get("content") or "").replace("\n", " ")
        print("Z", pl, "HP" if "Harry Potter" in c else "--", (p.get("publishedAt") or "")[:16], p.get("mediaType"), json.dumps({k: a.get(k) for k in a if k != "lastUpdated"})[:330], c[:45])
