"""
Morsa Digital Autoposter — ciclo CMO completo.
Uso: python src/main.py [--dry-run] [--platforms instagram] [--skip-brief]
"""
import argparse
import json
import logging
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from news_fetcher import fetch_all_news, fetch_gta_news, fetch_ccxp_news
from publishers import twitter, instagram, facebook

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%dT%H:%M:%S",
)
logger = logging.getLogger("morsa.main")

PUBLISHERS = {
    "twitter": twitter.publish,
    "instagram": instagram.publish,
    "facebook": facebook.publish,
}


def save_run_log(posts: list[dict], results: list[dict], dry_run: bool):
    logs_dir = Path(__file__).parent.parent / "logs"
    logs_dir.mkdir(exist_ok=True)
    timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    log_file = logs_dir / f"run_{timestamp}.json"
    log_file.write_text(json.dumps({
        "timestamp": timestamp,
        "dry_run": dry_run,
        "posts_generated": len(posts),
        "results": results,
        "posts": [{k: v for k, v in p.items() if k != "news_item"} for p in posts],
    }, indent=2, ensure_ascii=False))
    logger.info(f"Log salvo em {log_file}")


BRT = timezone(timedelta(hours=-3))


def categories_posted_today() -> list[str]:
    """
    Categorias já publicadas hoje (dia em BRT): Instagram mais o registro local,
    para um post apagado continuar contando na cota do dia.
    """
    from posts_log import captions_posted_on, get_recent_posts
    from content_generator import _categorize
    today = datetime.now(BRT).date()
    titles = captions_posted_on(today, BRT)
    # O registro local entra SEMPRE, não só quando a API falha: post apagado some do
    # Instagram e a cota do dia reabria (12/10/2026: saíram 3 de GTA no mesmo dia).
    if True:
        for p in get_recent_posts(platform="instagram", limit=20):
            try:
                pub = datetime.fromisoformat(p.get("published_at", ""))
            except ValueError:
                continue
            if pub.tzinfo is None:
                pub = pub.replace(tzinfo=timezone.utc)
            if pub.astimezone(BRT).date() == today:
                titles.append(p.get("title", ""))
    return [_categorize({"title": t}) for t in titles]


def main():
    parser = argparse.ArgumentParser(description="Morsa Digital Autoposter")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--platforms", default="instagram")
    args = parser.parse_args()

    platforms = [p.strip() for p in args.platforms.split(",") if p.strip()]
    dry_run = args.dry_run or os.environ.get("DRY_RUN", "").lower() == "true"
    posts_per_run = int(os.environ.get("POSTS_PER_RUN", "2"))
    delay_between = int(os.environ.get("DELAY_BETWEEN_POSTS", "90"))

    if dry_run:
        logger.info("=== MODO DRY RUN ===")

    logger.info(f"Morsa Digital Autoposter | plataformas: {platforms} | {posts_per_run} posts/run")

    # ------------------------------------------------------------------ #
    # ETAPA 1 — Orientação do dia                                         #
    # ------------------------------------------------------------------ #
    # A orientação do dia é escrita pela revisão noturna (src/daily_review.py)
    brief = None
    try:
        from cmo_brain import load_todays_brief
        brief = load_todays_brief()
        logger.info(f"Orientação do dia: {brief['strategy_note']}" if brief
                    else "Sem orientação da revisão noturna para hoje — critérios padrão")
    except Exception as e:
        logger.warning(f"Falha ao carregar a orientação do dia: {e}")

    # ------------------------------------------------------------------ #
    # ETAPA 2 — Busca de notícias                                         #
    # ------------------------------------------------------------------ #
    logger.info("Buscando notícias...")
    news = fetch_all_news(limit=50)
    logger.info(f"{len(news)} notícias encontradas")

    if not news:
        logger.error("Nenhuma notícia. Abortando.")
        sys.exit(1)

    # ------------------------------------------------------------------ #
    # ETAPA 3 — Deduplicação contra log persistente                       #
    # ------------------------------------------------------------------ #
    from posts_log import is_duplicate

    def _dedup(items: list) -> list:
        return [n for n in items
                if not is_duplicate(n["title"], platform="instagram", url=n.get("url", ""))]

    try:
        before = len(news)
        news = _dedup(news)
        logger.info(f"Dedup: {len(news)}/{before} notícias únicas")
    except Exception as e:
        logger.warning(f"Dedup falhou: {e}")

    # ------------------------------------------------------------------ #
    # ETAPA 4 — Curadoria: cota diária de GTA + prioridade por categoria   #
    # ------------------------------------------------------------------ #
    from content_generator import (select_best_news, generate_post,
                                   CaptionGenerationError, _categorize)
    from publishers.instagram import NoImageError

    today_cats = categories_posted_today()
    logger.info(f"Categorias já publicadas hoje: {today_cats or 'nenhuma'}")

    # Pelo menos 1 post de GTA por dia: enquanto a cota não fechou, GTA vai na frente
    gta_first = []
    # A cota diária de GTA foi desligada no plano de 24/11/2026 (GTA de notícia: mediana 7).
    # GTA continua entrando pela fila normal; para religar, GTA_DAILY=on.
    if os.environ.get("GTA_DAILY", "off") == "on" and "gta" not in today_cats:
        try:
            gta_first = _dedup(fetch_gta_news())[:4]
        except Exception as e:
            logger.warning(f"Busca de GTA falhou: {e}")
        if gta_first:
            logger.info(f"Cota de GTA em aberto — {len(gta_first)} candidatos na frente da fila")
        else:
            logger.warning("Cota de GTA em aberto, mas sem notícia nova de GTA — segue pauta normal")

    # CCXP26 (até 06/12/2026): matéria do evento vai na frente de tudo
    # 05/12, pedido do Tulio: busca de notícia a cada hora. Fora dos 5 horários fixos
    # (slot_gate.CCXP_FIXOS) só sai matéria da CCXP das últimas 3 h; notícia genérica, não.
    from slot_gate import CCXP_FIXOS
    so_ccxp = bool(CCXP_FIXOS) and datetime.now(BRT).hour not in CCXP_FIXOS
    try:
        ccxp_first = _dedup(fetch_ccxp_news(max_age_hours=3 if so_ccxp else 30))[:8]
    except Exception as e:
        ccxp_first = []
        logger.warning(f"Busca da CCXP falhou: {e}")
    if ccxp_first:
        logger.info(f"CCXP26: {len(ccxp_first)} candidatos na frente da fila")
    if so_ccxp:
        if not ccxp_first:
            logger.info("CCXP26: rodada de hora em hora sem matéria nova do evento; nada a publicar")
            return
        news, gta_first = [], []
    gta_first = ccxp_first + gta_first

    # Selecionar 4× candidatos para cobrir possíveis falhas de imagem
    candidates_count = posts_per_run * 4
    logger.info(f"Selecionando até {candidates_count} candidatos de {len(news)} notícias...")
    if brief:
        logger.info(f"Estratégia do dia: {brief.get('strategy_note', '')}")
    best_news = select_best_news(news, count=candidates_count, brief=brief,
                                 today_cats=today_cats + (["gta"] if gta_first else [])) if news else []

    if not best_news and not gta_first:
        logger.error("Nenhuma notícia selecionada. Abortando.")
        sys.exit(1)

    if dry_run:
        # Em dry run, apenas mostrar os candidatos
        for n in (gta_first[:1] + best_news)[:max(posts_per_run, 4)]:
            logger.info(f"\n{'='*60}\n[{_categorize(n)}] {n['title'][:80]}\nURL: {n.get('url','')}\n{'='*60}")
        save_run_log([], [], dry_run=True)
        logger.info("Dry run concluído.")
        return

    # ------------------------------------------------------------------ #
    # ETAPA 5+6 — Geração e publicação (pula posts sem imagem real)       #
    # ------------------------------------------------------------------ #
    results = []
    published = 0

    # Dedup DENTRO do run: o is_duplicate() checa o log histórico, mas duas
    # notícias do mesmo evento (fontes/idiomas diferentes) entram juntas e o
    # log ainda não tem nenhuma. Rastreamos o que já saiu NESTE run.
    from posts_log import _key_words
    run_keywords: list[set] = []
    run_urls: set = set()

    def _is_same_run_dup(item: dict) -> bool:
        url = item.get("url", "")
        if url and url in run_urls:
            return True
        kw = _key_words(item.get("title", ""))
        if not kw:
            return False
        for prev in run_keywords:
            if len(kw & prev) >= 2:   # mesmo threshold do is_duplicate
                return True
        return False

    gta_done = False
    for n in gta_first + best_news:
        if published >= posts_per_run:
            break

        if _categorize(n) == "gta" and not n.get("ccxp"):
            if gta_done:
                continue

        if _is_same_run_dup(n):
            logger.info(f"⏭️  Pulando '{n['title'][:60]}' — mesmo evento já publicado neste run")
            continue

        import editorial_guard
        repeated, same_as = editorial_guard.same_story(n.get("title", ""), n.get("description", ""))
        if repeated:
            logger.info(f"⏭️  Pulando '{n['title'][:60]}' — história já publicada: {same_as}")
            continue

        if published > 0:
            logger.info(f"Aguardando {delay_between}s antes do próximo post...")
            time.sleep(delay_between)

        for platform in platforms:
            if platform not in PUBLISHERS:
                logger.warning(f"Publisher não encontrado: {platform}")
                continue

            try:
                post = generate_post(n, platform, brief=brief)
                logger.info(f"\n{'='*60}")
                logger.info(f"PLATAFORMA: {post['platform'].upper()}")
                logger.info(f"FONTE: {post.get('source_title', post.get('title', ''))[:80]}")
                logger.info(f"LEGENDA:\n{post['content']}")
                logger.info(f"{'='*60}")

                result = PUBLISHERS[platform](post)
                results.append({"status": "ok", **result})
                logger.info(f"✅ Publicado [{platform}]: {result}")
                published += 1
                gta_done = gta_done or _categorize(n) == "gta"

                # Registra no dedup do run para barrar o mesmo evento de outra fonte
                run_keywords.append(_key_words(n.get("title", "")))
                if n.get("url"):
                    run_urls.add(n["url"])

            except (NoImageError, CaptionGenerationError) as e:
                logger.info(f"⏭️  Pulando '{n['title'][:60]}' — {e}. Tentando próximo...")
                break  # tenta próximo candidato

            except Exception as e:
                logger.error(f"❌ Erro [{platform}]: {e}")
                results.append({"platform": platform, "status": "error", "error": str(e)})

    save_run_log([], results, dry_run=False)

    ok = sum(1 for r in results if r.get("status") == "ok")
    logger.info(f"\nConcluído: {ok}/{posts_per_run} posts publicados")

    # Falha visível: run sem nenhum post publicado não pode passar como sucesso
    if ok == 0:
        logger.error("Nenhum post publicado neste run — sinalizando falha.")
        sys.exit(1)


if __name__ == "__main__":
    main()
