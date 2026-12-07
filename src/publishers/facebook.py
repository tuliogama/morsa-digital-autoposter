"""
Publica posts no Facebook via Graph API.
Requer: FB_PAGE_ID, FB_ACCESS_TOKEN (Page Access Token com pages_manage_posts)
"""
import json
import logging
import os
import urllib.parse
import urllib.request

logger = logging.getLogger(__name__)

GRAPH_URL = "https://graph.facebook.com/v19.0"


def publish(post: dict) -> dict:
    """Publica post na Page do Facebook."""
    page_id = os.environ["FB_PAGE_ID"]
    token = os.environ["FB_ACCESS_TOKEN"]

    text = post["content"]
    url = post.get("url", "")

    params = {
        "message": text,
        "access_token": token,
    }
    if url:
        params["link"] = url

    body = urllib.parse.urlencode(params).encode("utf-8")
    req = urllib.request.Request(
        f"{GRAPH_URL}/{page_id}/feed",
        data=body,
        method="POST",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        result = json.loads(resp.read().decode("utf-8"))
        post_id = result["id"]
        logger.info(f"Facebook post publicado: {post_id}")
        return {"platform": "facebook", "id": post_id}


def post_reel(video_url: str, description: str) -> dict:
    """
    Publica um vídeo como Reel na Página (07/12/2026: teste de uma semana com os vídeos do Tulio,
    que no Instagram trouxeram 93% de alcance fora da base; foto espelhada não rendia nada).
    Fluxo da Graph API: start → upload por URL (rupload) → finish com video_state=PUBLISHED.
    """
    page_id, token = os.environ["FB_PAGE_ID"], os.environ["FB_ACCESS_TOKEN"]
    base = "https://graph.facebook.com/v22.0"

    def _form(url: str, params: dict) -> dict:
        req = urllib.request.Request(url, data=urllib.parse.urlencode(params).encode(), method="POST",
                                     headers={"Content-Type": "application/x-www-form-urlencoded"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode())

    start = _form(f"{base}/{page_id}/video_reels", {"upload_phase": "start", "access_token": token})
    vid = start["video_id"]
    up = urllib.request.Request(start.get("upload_url") or f"https://rupload.facebook.com/video-upload/v22.0/{vid}",
                                method="POST", headers={"Authorization": f"OAuth {token}", "file_url": video_url})
    with urllib.request.urlopen(up, timeout=120) as r:
        json.loads(r.read().decode())
    fim = _form(f"{base}/{page_id}/video_reels", {"upload_phase": "finish", "video_id": vid,
                                                  "video_state": "PUBLISHED", "description": description,
                                                  "access_token": token})
    if not fim.get("success"):
        raise RuntimeError(f"Reel do Facebook não publicou: {fim}")
    logger.info(f"Facebook Reel publicado: {vid}")
    return {"platform": "facebook", "id": vid}
