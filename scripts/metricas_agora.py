"""Leitura pontual (somente leitura) de views e engajamento: IG, FB, YouTube e TikTok."""
import json, os, urllib.request, urllib.parse, concurrent.futures as cf
G = "https://graph.facebook.com/v22.0"
TOK, IG = os.environ["FB_ACCESS_TOKEN"], os.environ["IG_USER_ID"]
def get(url, h=None):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=h or {}), timeout=40) as r:
            return json.loads(r.read())
    except Exception as e:
        body = getattr(e, "read", lambda: b"")()[:300]
        return {"_erro": str(e)[:120], "_body": body.decode("utf-8", "ignore")}
out = {}
q = json.load(open("data/reel_queue_cenas.json", encoding="utf-8")) + json.load(open("data/reel_queue.json", encoding="utf-8"))
out["proprios"] = [{k: i.get(k) for k in ("video_id", "posted_at", "media_id", "facebook_id", "youtube_id", "tiktok_id", "youtube_short_url")}
                   for i in q if i.get("kind") == "proprio"]
out["ig_followers"] = get(f"{G}/{IG}?fields=followers_count&access_token={TOK}").get("followers_count")
media = get(f"{G}/{IG}/media?fields=id,caption,media_product_type,timestamp,like_count,comments_count&limit=60&access_token={TOK}").get("data", [])
def ins(m):
    mt = "views,reach,saved,shares,total_interactions" + (",reels_skip_rate,ig_reels_avg_watch_time" if m.get("media_product_type") == "REELS" else "")
    r = get(f"{G}/{m['id']}/insights?metric={mt}&access_token={TOK}")
    m["ins"] = {x["name"]: x["values"][0]["value"] for x in r.get("data", [])} if "data" in r else r
    m["caption"] = (m.get("caption") or "")[:60]
    return m
with cf.ThreadPoolExecutor(8) as ex:
    out["ig"] = list(ex.map(ins, media))
fb = {}
for p in out["proprios"]:
    if p.get("facebook_id"):
        fb[p["facebook_id"]] = get(f"{G}/{p['facebook_id']}?fields=views,created_time,length&access_token={TOK}")
out["fb_proprios"] = fb
try:
    out["fb_log"] = [{k: x.get(k) for k in ("source", "fb_video_id", "when", "views", "title")} for x in json.load(open("data/fb_reels_bonus.json", encoding="utf-8"))][-40:]
except Exception as e:
    out["fb_log"] = str(e)
H = {"Authorization": f"Bearer {os.environ['ZERNIO_API_KEY']}"}
out["zernio_accounts"] = [{k: a.get(k) for k in ("platform", "followersCount", "username")} for a in get("https://zernio.com/api/v1/accounts", H).get("accounts", [])]
for pl in ("youtube", "tiktok"):
    r = get(f"https://zernio.com/api/v1/analytics?platform={pl}&limit=60", H)
    out[pl] = [{"id": p.get("latePostId") or p.get("_id"), "quando": p.get("publishedAt"), "titulo": (p.get("content") or "")[:60],
                **{k: (p.get("analytics") or {}).get(k) for k in ("views", "likes", "comments", "shares", "impressions", "reach")}}
               for p in r.get("posts", [])] if "posts" in r else r
print("METRICAS_JSON_INICIO")
print(json.dumps(out, ensure_ascii=False))
print("METRICAS_JSON_FIM")
