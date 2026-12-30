"""Só leitura: estado e link dos posts do Harry Potter na Zernio."""
import sys
sys.path.insert(0, "src")
from publishers.tiktok import _api
for p in _api("GET", "/posts?limit=30&page=1").get("posts", []):
    if "Harry Potter" in (p.get("content") or ""):
        for x in p.get("platforms", []): print("LINK", p["_id"], x.get("platform"), x.get("status"), x.get("platformPostUrl"), x.get("errorMessage"), p["content"][:50].replace("\n", " "))
import os, urllib.request
from publishers import youtube
for u in ("youtube-videos/Cv_yOozUcPc/edits/job_6b3419d1fbdf6d5edf310c5f", "youtube-videos/Cv_yOozUcPc/edits"):
    try:
        r = urllib.request.Request(f"https://api.zernio.com/v2/accounts/{youtube.account_id()}/{u}", headers={"Authorization": f"Bearer {os.environ['ZERNIO_API_KEY']}", "User-Agent": "Mozilla/5.0"})
        print("SRT", urllib.request.urlopen(r, timeout=60).read()[:500]); break
    except Exception as e: print("SRT erro", e)
