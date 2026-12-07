"""
Publica posts no Instagram via Meta Graph API (conta Business/Creator).
Requer: IG_USER_ID, FB_ACCESS_TOKEN

Formatos suportados:
  - Feed (imagem única) — publish()
  - Carrossel editorial  — publish_carousel()
  - Reel (vídeo 9:16)    — publish_reel()

Fluxo feed:
  1. Gera imagem 4:5 (1080x1350) com logo Morsa Digital
  2. Sobe para Imgur (URL pública)
  3. Cria container → publica no Feed
  4. Posta nos Stories + comunidade Clã do Morsa

Fluxo carrossel:
  1. Gera slides via carousel_generator.py
  2. Sobe cada slide para Imgur
  3. Cria child containers (is_carousel_item=true)
  4. Cria container pai (media_type=CAROUSEL)
  5. Publica

Fluxo reel:
  1. Gera vídeo MP4 via reel_generator.py
  2. Faz upload do vídeo (resumable) via Meta API
  3. Cria container (media_type=REELS)
  4. Publica
"""
import json
import logging
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Optional

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

logger = logging.getLogger(__name__)

GRAPH_URL = "https://graph.facebook.com/v19.0"


class NoImageError(Exception):
    """Lançada quando não há imagem real disponível para o post."""



MAX_HASHTAGS = 5      # limite do Instagram desde dez/2025; no TikTok, 3 a 5 relevantes rendem mais


def cap_hashtags(caption: str, max_tags: int = MAX_HASHTAGS) -> str:
    """Corta as hashtags excedentes (fica com as primeiras, que são as mais específicas)."""
    tags = re.findall(r"#\w+", caption or "")
    if len(tags) <= max_tags:
        return caption
    seen, kept = set(), []
    for t in tags:
        if t.lower() not in seen:
            seen.add(t.lower()); kept.append(t)
    body = re.sub(r"#\w+", "", caption)
    body = re.sub(r"[ \t]+\n", "\n", body)
    body = re.sub(r"\n{3,}", "\n\n", body).rstrip()
    return f"{body}\n\n{' '.join(kept[:max_tags])}"


def _clean_caption(caption: str) -> str:
    """Última barreira antes do Instagram: legenda com resto de prompt não sai."""
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from content_generator import has_template_echo
    if has_template_echo(caption or ""):
        raise ValueError("legenda contém o molde do prompt — publicação cancelada")
    from pt_names import fix_names
    return cap_hashtags(fix_names(caption))


def _post(url: str, params: dict, timeout: int = 15) -> dict:
    body = urllib.parse.urlencode(params).encode("utf-8")
    req = urllib.request.Request(
        url, data=body, method="POST",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        # sem isto o log só dizia "400 Bad Request"; o motivo vem no corpo
        detail = e.read().decode("utf-8", "ignore")[:400]
        logger.error(f"Meta recusou {url.rsplit('/', 1)[-1]}: {detail}")
        raise


def _create_container(ig_user_id: str, token: str, caption: str, image_url: str) -> str:
    params = {
        "image_url": image_url,
        "caption": _clean_caption(caption),
        "access_token": token,
    }
    # Cross-post para Facebook se pages_manage_posts estiver disponível
    fb_page_id = os.environ.get("FB_PAGE_ID", "")
    if fb_page_id and os.environ.get("FACEBOOK_POSTS", "off") != "off":
        params["publish_to_facebook"] = "true"
        params["facebook_page_id"] = fb_page_id
    result = _post(f"{GRAPH_URL}/{ig_user_id}/media", params)
    return result["id"]


def _publish_container(ig_user_id: str, token: str, container_id: str) -> str:
    # 27/11/2026: a resposta do media_publish estourou o tempo, o post tinha saído e o
    # watchdog publicou de novo (reel do Batman duplicado). Agora, se a chamada falhar,
    # pergunta ao container se ele já foi publicado antes de dar erro.
    try:
        result = _post(f"{GRAPH_URL}/{ig_user_id}/media_publish", {
            "creation_id": container_id,
            "access_token": token,
        }, timeout=90)
        return result["id"]
    except Exception as e:
        for _ in range(6):
            time.sleep(10)
            try:
                with urllib.request.urlopen(f"{GRAPH_URL}/{container_id}?fields=status_code"
                                            f"&access_token={token}", timeout=20) as r:
                    status = json.loads(r.read()).get("status_code")
                if status != "PUBLISHED":
                    continue
                with urllib.request.urlopen(f"{GRAPH_URL}/{ig_user_id}/media?fields=id,timestamp&limit=1"
                                            f"&access_token={token}", timeout=20) as r:
                    media_id = json.loads(r.read())["data"][0]["id"]
                logger.warning(f"media_publish falhou ({str(e)[:80]}), mas o post saiu: {media_id}")
                return media_id
            except Exception:
                continue
        raise


def _disable_like_count(media_id: str, token: str) -> bool:
    """
    Tenta desabilitar contagem de likes pós-publicação.
    Requer instagram_manage_comments — falha silenciosamente se não disponível.
    """
    try:
        result = _post(f"{GRAPH_URL}/{media_id}", {
            "access_token": token,
        })
        return result.get("success", False)
    except Exception as e:
        logger.debug(f"like_count disable pós-publicação indisponível: {e}")
        return False


def _post_to_stories(ig_user_id: str, token: str, feed_media_id: str, image_url: str = None) -> Optional[str]:
    """
    Posta o Story como imagem direta (slide 1 do feed).
    A Graph API não suporta reshare de feed via source_type=FEED_MEDIA.
    """
    if not image_url:
        logger.warning("Story ignorado: sem image_url para o Story")
        return None
    try:
        container_id = _post(f"{GRAPH_URL}/{ig_user_id}/media", {
            "media_type": "STORIES",
            "image_url": image_url,
            "access_token": token,
        })["id"]

        time.sleep(5)

        story_id = _publish_container(ig_user_id, token, container_id)
        logger.info(f"Story publicado com imagem do feed: {story_id}")
        return story_id
    except Exception as e:
        logger.warning(f"Falha ao publicar Story: {e}")
        return None


def _post_to_broadcast_channel(token: str, media_id: str) -> bool:
    """
    Compartilha o post no canal de transmissão (comunidade) do Instagram.
    Requer MORSA_BROADCAST_CHANNEL_ID no environment.
    """
    channel_id = os.environ.get("MORSA_BROADCAST_CHANNEL_ID", "")
    if not channel_id:
        logger.debug("MORSA_BROADCAST_CHANNEL_ID não configurado — comunidade ignorada")
        return False

    try:
        result = _post(f"{GRAPH_URL}/{channel_id}/messages", {
            "message_type": "SHARED_POST",
            "media_id": media_id,
            "access_token": token,
        })
        success = bool(result.get("id") or result.get("success"))
        if success:
            logger.info(f"Post compartilhado na comunidade Clã do Morsa")
        return success
    except Exception as e:
        logger.warning(f"Falha ao compartilhar na comunidade: {e}")
        return False


def _get_broadcast_channel_id(ig_user_id: str, token: str) -> Optional[str]:
    """
    Busca o ID do canal de transmissão "Clã do Morsa".
    Usar para descobrir o MORSA_BROADCAST_CHANNEL_ID pela primeira vez.
    """
    try:
        url = f"{GRAPH_URL}/{ig_user_id}/broadcast_channels?access_token={token}"
        with urllib.request.urlopen(url, timeout=10) as r:
            data = json.loads(r.read())
        channels = data.get("data", [])
        for ch in channels:
            logger.info(f"Canal encontrado: id={ch.get('id')} name={ch.get('name')}")
        return channels[0]["id"] if channels else None
    except Exception as e:
        logger.warning(f"Falha ao listar canais de transmissão: {e}")
        return None


def publish(post: dict) -> dict:
    """
    Publica no Instagram como carrossel de 2 slides:
      Slide 1: imagem com título, gradiente e logo (formato feed padrão)
      Slide 2: fundo escuro + logo no canto inferior direito (assinatura)

    Lança NoImageError se não conseguir gerar a imagem principal.
    """
    ig_user_id = os.environ["IG_USER_ID"]
    token = os.environ["FB_ACCESS_TOKEN"]

    caption = post["content"]
    news_item = post.get("news_item", {})

    # 1. Gerar par de imagens (slide 1 = feed normal, slide 2 = imagem limpa + logo)
    image_url = None
    slide2_url = None
    image_headline = post.get("image_headline", news_item.get("title", ""))
    try:
        from image_generator import generate_post_image_pair
        image_url, slide2_url = generate_post_image_pair(news_item, headline=image_headline)
    except Exception as e:
        logger.warning(f"Falha ao gerar imagens: {e}")

    if not image_url:
        raise NoImageError(f"Sem imagem real para: {news_item.get('title', '')[:60]}")

    logger.info(f"Slide 1: {image_url}")
    if slide2_url:
        logger.info(f"Slide 2 (imagem limpa): {slide2_url}")

    # 2. Publicar como carrossel ou fallback para imagem simples.
    # Desde 10/11/2026 o carrossel do Instagram é o mesmo do TikTok (5 ou 6 imagens:
    # capa, notícia em partes, pergunta, segue o Morsa). No TikTok ele levou a mediana
    # de 56 para 387 views por post. Se a montagem falhar, vai o de 2 slides.
    slide_urls = [image_url, slide2_url] if slide2_url else [image_url]
    if os.environ.get("IG_CAROUSEL", "on") != "off":
        try:
            import tiktok_slides
            from image_generator import _upload_image
            built = tiktok_slides.build(image_url, caption, slide2_url)
            urls = [_upload_image(b) for b in built]
            if len(urls) >= 3 and all(urls):
                slide_urls = urls[:10]
                logger.info(f"Carrossel de {len(slide_urls)} imagens montado")
        except Exception as e:
            logger.warning(f"Carrossel longo não montou ({str(e)[:150]}); vai o de 2 slides")
    if len(slide_urls) > 1:
        # Criar child containers
        child_ids = []
        for url in slide_urls:
            result = _post(f"{GRAPH_URL}/{ig_user_id}/media", {
                "image_url": url,
                "is_carousel_item": "true",
                "access_token": token,
            })
            child_ids.append(result["id"])
            time.sleep(2)

        logger.info(f"Child containers criados: {child_ids}")

        # Criar container pai CAROUSEL
        carousel_result = _post(f"{GRAPH_URL}/{ig_user_id}/media", {
            "media_type": "CAROUSEL",
            "children": ",".join(child_ids),
            "caption": _clean_caption(caption),
            "access_token": token,
        })
        container_id = carousel_result["id"]
        logger.info(f"Container CAROUSEL criado: {container_id}")
    else:
        # Fallback: imagem simples se o slide de logo falhou
        container_id = _create_container(ig_user_id, token, caption, image_url)
        logger.info(f"Container IMAGE criado (fallback): {container_id}")

    time.sleep(8)

    # 4. Publicar
    media_id = _publish_container(ig_user_id, token, container_id)
    logger.info(f"Instagram feed publicado: {media_id}")

    # 5. Desabilitar contagem de likes
    time.sleep(3)
    if _disable_like_count(media_id, token):
        logger.info("Contagem de likes desabilitada")

    # 6. Story — desabilitado: Graph API não suporta reshare de post como card
    # Fazer manualmente no app após cada publicação

    # 7. Compartilhar na comunidade Clã do Morsa
    time.sleep(2)
    _post_to_broadcast_channel(token, media_id)

    # 8. Registrar no log persistente
    try:
        from posts_log import record_post
        record_post(media_id, "instagram", news_item, caption, image_url=image_url)
    except Exception as e:
        logger.warning(f"Falha ao registrar no posts_log: {e}")

    # Mesma notícia como post de foto no TikTok (as artes são nossas: conteúdo original)
    try:
        from publishers import tiktok
        if tiktok.enabled() and os.environ.get("TIKTOK_PHOTOS", "on") != "off":
            tk = tiktok.post_photos([u for u in (image_url, slide2_url) if u], caption)
            logger.info(f"TikTok (foto): {tk}")
    except Exception as e:
        logger.warning(f"TikTok (foto) falhou, segue só no Instagram: {str(e)[:200]}")

    # Mesma notícia na Página do Facebook, como foto (sem link)
    try:
        fb_id = post_to_facebook_page([image_url, slide2_url], caption)
        if fb_id:
            logger.info(f"Facebook (foto): {fb_id}")
    except Exception as e:
        logger.warning(f"Facebook falhou, segue só no Instagram: {str(e)[:200]}")

    return {"platform": "instagram", "id": media_id, "image_url": image_url}


# ---------------------------------------------------------------------------
# Publicação de Carrossel Editorial
# ---------------------------------------------------------------------------

def publish_carousel(carousel_data: dict, caption: str) -> dict:
    """
    Publica carrossel de múltiplos slides no Instagram.

    carousel_data: dict no formato de carousel_generator.generate_carousel()
    caption: legenda completa do carrossel (gerada pelo content_generator)

    Fluxo Meta API:
      1. Gera slides (PIL)
      2. Faz upload de cada slide para Imgur
      3. Cria child containers (is_carousel_item=true)
      4. Cria container pai CAROUSEL com lista de children
      5. Publica
    """
    import sys, os
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

    ig_user_id = os.environ["IG_USER_ID"]
    token = os.environ["FB_ACCESS_TOKEN"]

    # 1. Gerar slides
    from carousel_generator import generate_carousel
    slides_bytes = generate_carousel(carousel_data)

    if len(slides_bytes) < 2:
        raise ValueError("Carrossel precisa de ao menos 2 slides")

    # Limitar a 10 slides (limite da API do Instagram)
    slides_bytes = slides_bytes[:10]

    # 2. Upload de cada slide para Imgur
    from image_generator import _upload_image
    slide_urls = []
    for i, slide_bytes in enumerate(slides_bytes):
        url = _upload_image(slide_bytes)
        if not url:
            logger.warning(f"Falha no upload do slide {i+1} — pulando")
            continue
        slide_urls.append(url)
        logger.info(f"Slide {i+1}/{len(slides_bytes)} enviado: {url}")
        time.sleep(1)

    if len(slide_urls) < 2:
        raise NoImageError("Upload de slides falhou — não há slides suficientes")

    # 3. Criar child containers
    child_ids = []
    for url in slide_urls:
        result = _post(f"{GRAPH_URL}/{ig_user_id}/media", {
            "image_url": url,
            "is_carousel_item": "true",
            "access_token": token,
        })
        child_ids.append(result["id"])
        logger.info(f"Child container criado: {result['id']}")
        time.sleep(2)

    # 4. Criar container pai CAROUSEL
    carousel_result = _post(f"{GRAPH_URL}/{ig_user_id}/media", {
        "media_type": "CAROUSEL",
        "children": ",".join(child_ids),
        "caption": _clean_caption(caption),
        "access_token": token,
    })
    carousel_container_id = carousel_result["id"]
    logger.info(f"Container CAROUSEL criado: {carousel_container_id}")

    # 5. Publicar
    time.sleep(10)
    media_id = _publish_container(ig_user_id, token, carousel_container_id)
    logger.info(f"Carrossel publicado: {media_id}")

    # Story — desabilitado: Graph API não suporta reshare de post como card
    time.sleep(2)
    _post_to_broadcast_channel(token, media_id)

    # Registrar
    try:
        from posts_log import record_post
        record_post(media_id, "instagram_carousel",
                    {"title": carousel_data.get("title", "Carrossel")},
                    caption, image_url=slide_urls[0] if slide_urls else "")
    except Exception as e:
        logger.warning(f"Falha ao registrar no posts_log: {e}")

    return {
        "platform": "instagram",
        "format": "carousel",
        "id": media_id,
        "slides": len(slide_urls),
    }


# ---------------------------------------------------------------------------
# Publicação de Reel (vídeo 9:16)
# ---------------------------------------------------------------------------

def _upload_video_to_meta(video_path: str, ig_user_id: str, token: str) -> str:
    """
    Upload de vídeo para Meta usando upload resumível.
    Retorna video_url (path no servidor Meta) para criar o container.
    """
    file_size = os.path.getsize(video_path)

    # 1. Iniciar sessão de upload
    init_result = _post(
        f"https://rupload.facebook.com/video-upload/v19.0/{ig_user_id}/videos",
        {
            "upload_phase": "start",
            "file_size": str(file_size),
            "access_token": token,
        }
    )
    upload_session_id = init_result.get("upload_session_id") or init_result.get("id")
    if not upload_session_id:
        raise ValueError(f"Falha ao iniciar upload: {init_result}")

    # 2. Transferir arquivo
    with open(video_path, "rb") as f:
        video_data = f.read()

    upload_url = f"https://rupload.facebook.com/video-upload/v19.0/{upload_session_id}"
    req = urllib.request.Request(
        upload_url,
        data=video_data,
        method="POST",
        headers={
            "Authorization": f"OAuth {token}",
            "offset": "0",
            "file_size": str(file_size),
            "Content-Type": "application/octet-stream",
        },
    )
    with urllib.request.urlopen(req, timeout=120) as r:
        upload_result = json.loads(r.read())

    logger.info(f"Vídeo enviado: {upload_result}")
    return upload_session_id


def publish_reel(reel_data: dict, caption: str) -> dict:
    """
    Gera e publica um Reel no Instagram.

    reel_data = {
        "slides": [
            {"image_url": "https://...", "text": "Headline da notícia"},
            ...
        ],
        "title": "Top anúncios da semana"
    }
    caption: legenda do reel (gerada pelo content_generator)
    """
    import tempfile, sys, os
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

    ig_user_id = os.environ["IG_USER_ID"]
    token = os.environ["FB_ACCESS_TOKEN"]

    slides = reel_data.get("slides", [])
    if len(slides) < 3:
        raise ValueError("Reel precisa de ao menos 3 slides")

    # 1. Gerar vídeo com ffmpeg
    from reel_generator import generate_reel
    with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tmp:
        video_path = tmp.name

    try:
        success = generate_reel(slides, video_path)
        if not success or not os.path.exists(video_path):
            raise ValueError("Falha ao gerar vídeo do reel")

        file_size = os.path.getsize(video_path)
        logger.info(f"Vídeo gerado: {video_path} ({file_size//1024}KB)")

        # 2. Fazer upload do vídeo para o servidor Meta
        upload_session_id = _upload_video_to_meta(video_path, ig_user_id, token)

        # 3. Criar container REELS
        container_result = _post(f"{GRAPH_URL}/{ig_user_id}/media", {
            "media_type": "REELS",
            "upload_id": upload_session_id,
            "caption": _clean_caption(caption),
            "share_to_feed": "true",
            "access_token": token,
        })
        container_id = container_result["id"]
        logger.info(f"Container REELS criado: {container_id}")

        # 4. Aguardar processamento do vídeo (poll status)
        for attempt in range(12):  # máx 2 minutos
            time.sleep(10)
            status_url = (
                f"{GRAPH_URL}/{container_id}"
                f"?fields=status_code,status&access_token={token}"
            )
            with urllib.request.urlopen(status_url, timeout=15) as r:
                status = json.loads(r.read())
            code = status.get("status_code", "")
            logger.info(f"Status do vídeo ({attempt+1}/12): {code}")
            if code == "FINISHED":
                break
            if code == "ERROR":
                raise ValueError(f"Erro no processamento do vídeo: {status}")

        # 5. Publicar
        media_id = _publish_container(ig_user_id, token, container_id)
        logger.info(f"Reel publicado: {media_id}")

        # Comunidade
        time.sleep(3)
        _post_to_broadcast_channel(token, media_id)

        # Registrar
        try:
            from posts_log import record_post
            record_post(media_id, "instagram_reel",
                        {"title": reel_data.get("title", "Reel")},
                        caption, image_url="")
        except Exception as e:
            logger.warning(f"Falha ao registrar no posts_log: {e}")

        return {
            "platform": "instagram",
            "format": "reel",
            "id": media_id,
        }

    finally:
        if os.path.exists(video_path):
            os.unlink(video_path)


def _upload_video_to_github(video_path: str) -> str:
    """
    Faz upload do vídeo como asset de Release no GitHub.
    Releases suportam arquivos binários grandes (até 2GB) sem base64.
    Retorna URL pública de download.
    """
    import subprocess, os

    repo = os.environ.get("GITHUB_REPOSITORY", "tuliogama/morsa-digital-autoposter")
    filename = os.path.basename(video_path)
    tag = "reel-media"

    # Garante que a release "reel-media" existe
    check = subprocess.run(
        ["gh", "release", "view", tag, "--repo", repo],
        capture_output=True, text=True
    )
    if check.returncode != 0:
        subprocess.run(
            ["gh", "release", "create", tag, "--repo", repo,
             "--title", "Reel Media Temp", "--notes", "Vídeos temporários para Reels"],
            capture_output=True, text=True
        )

    # Remove asset anterior com mesmo nome se existir
    subprocess.run(
        ["gh", "release", "delete-asset", tag, filename, "--repo", repo, "--yes"],
        capture_output=True, text=True
    )

    # Upload do vídeo
    result = subprocess.run(
        ["gh", "release", "upload", tag, video_path, "--repo", repo, "--clobber"],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        raise RuntimeError(f"Falha no upload GitHub: {result.stderr}")

    url = f"https://github.com/{repo}/releases/download/{tag}/{filename}"
    logger.info(f"Vídeo hospedado: {url}")
    return url


def publish_video_reel(video_path: str, caption: str) -> dict:
    """
    Publica um arquivo MP4 já processado como Reel no Instagram.
    Hospeda o vídeo no GitHub e usa video_url na Graph API.
    """
    import os

    ig_user_id = os.environ["IG_USER_ID"]
    token      = os.environ["FB_ACCESS_TOKEN"]

    if not os.path.exists(video_path):
        raise FileNotFoundError(f"Vídeo não encontrado: {video_path}")

    file_size = os.path.getsize(video_path)
    logger.info(f"Publicando Reel: {video_path} ({file_size // 1024}KB)")

    return publish_reel_from_url(_upload_video_to_github(video_path), caption)


def publish_reel_from_url(video_url: str, caption: str, trial: bool = False) -> dict:
    """Publica como Reel um MP4 já hospedado em URL pública. `trial`: reel de teste (só não
    seguidor, fora do perfil; o Tulio joga no perfil pelo app quando quiser)."""
    ig_user_id = os.environ["IG_USER_ID"]
    token      = os.environ["FB_ACCESS_TOKEN"]

    # 2. Container REELS com video_url
    params = {
        "media_type": "REELS",
        "video_url": video_url,
        "caption": _clean_caption(caption),
        "access_token": token,
    }
    if trial:
        params["trial_params"] = json.dumps({"graduation_strategy": "MANUAL"})
    else:
        params["share_to_feed"] = "true"
    container_id = _post(f"{GRAPH_URL}/{ig_user_id}/media", params)["id"]
    logger.info(f"Container REELS criado: {container_id}")

    # 3. Poll até o vídeo estar pronto (máx 3 min)
    for attempt in range(18):
        time.sleep(10)
        status_url = (
            f"{GRAPH_URL}/{container_id}"
            f"?fields=status_code,status&access_token={token}"
        )
        with urllib.request.urlopen(status_url, timeout=15) as r:
            status = json.loads(r.read())
        code = status.get("status_code", "")
        logger.info(f"Status vídeo ({attempt+1}/18): {code}")
        if code == "FINISHED":
            break
        if code == "ERROR":
            raise ValueError(f"Erro no processamento: {status}")

    # 4. Publicar
    media_id = _publish_container(ig_user_id, token, container_id)
    logger.info(f"Reel de trailer publicado: {media_id}")

    time.sleep(3)
    if not trial:
        _post_to_broadcast_channel(token, media_id)

    return {"platform": "instagram", "format": "reel_teste" if trial else "reel", "id": media_id}


def post_to_facebook_page(image_urls: list, caption: str) -> Optional[str]:
    """
    A mesma notícia como post de foto na Página do Facebook (desde 23/10/2026). No
    histórico da Ordem Sith foto teve mediana de 37 interações e vídeo, 1; link para
    fora derruba o alcance lá, então vai só a foto com a legenda. Devolve o id do post.
    """
    import json as _json
    page_id, token = os.environ.get("FB_PAGE_ID"), os.environ["FB_ACCESS_TOKEN"]
    # 07/12/2026: espelho de notícia desligado por padrão. Em 30 dias foram 219 posts e 13
    # interações; o Facebook passa a receber os vídeos do Tulio como Reels (ccxp_live.py).
    if not page_id or os.environ.get("FACEBOOK_POSTS", "off") == "off":
        return None
    ids = []
    for u in [u for u in image_urls if u][:10]:
        r = _post(f"{GRAPH_URL}/{page_id}/photos", {"url": u, "published": "false", "access_token": token})
        ids.append(r["id"])
    params = {"message": cap_hashtags(caption), "access_token": token}
    for i, fbid in enumerate(ids):
        params[f"attached_media[{i}]"] = _json.dumps({"media_fbid": fbid})
    return _post(f"{GRAPH_URL}/{page_id}/feed", params).get("id")
