"""
YouTube Shorts do Morsa via Zernio (a mesma conta que publica no TikTok).

Religado em 29/11/2026 a pedido do Tulio ("quero reativar lá"): vai só o que é nosso,
o reel com o Cartão Morsa e o vídeo próprio. Vídeo vertical de até 3 min vira Short
sozinho, sem flag. Sem canal do YouTube conectado na Zernio, tudo aqui é no-op.
"""
import json
import logging
import time

from publishers.tiktok import _api, enabled as _zernio_on

logger = logging.getLogger(__name__)


def account_id() -> str | None:
    accounts = [a for a in _api("GET", "/accounts").get("accounts", [])
                if a.get("platform") == "youtube" and a.get("isActive", True)]
    return accounts[0]["_id"] if accounts else None


def enabled() -> bool:
    try:
        return _zernio_on() and bool(account_id())
    except Exception:
        return False


def post_short(video_url: str, caption: str, title: str, scheduled_for: str = None, wait: bool = True) -> dict:
    """Publica (ou agenda, `scheduled_for` em ISO 8601 BRT) um Short público. Devolve {"id", "status", "url"}."""
    from publishers.instagram import cap_hashtags
    body = {
        "content": cap_hashtags(caption)[:4900],
        "mediaItems": [{"type": "video", "url": video_url}],
        "platforms": [{
            "platform": "youtube", "accountId": account_id(),
            "platformSpecificData": {"title": title[:100], "visibility": "public",
                                     "categoryId": "1", "madeForKids": False},
        }],
    }
    if scheduled_for:
        body.update(scheduledFor=scheduled_for, timezone="America/Sao_Paulo")
    else:
        body["publishNow"] = True
    post = _api("POST", "/posts", body).get("post", {})
    result = {"id": post.get("_id"), "status": post.get("status"), "url": None}
    if scheduled_for or not wait or not result["id"]:
        return result
    for _ in range(30):                       # até ~5 min
        time.sleep(10)
        post = _api("GET", f"/posts/{result['id']}").get("post", {})
        result["status"] = post.get("status")
        if result["status"] in ("published", "failed", "partial"):
            entry = next((p for p in post.get("platforms", []) if p.get("platform") == "youtube"), {})
            result["url"] = entry.get("platformPostUrl")
            if result["status"] != "published":
                raise RuntimeError(f"YouTube recusou o post: {json.dumps(entry)[:300]}")
            return result
    return result
