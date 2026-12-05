"""
Busca notícias nerd/geek/pop/games de fontes brasileiras e internacionais.
Reddit é usado APENAS como sinal de tendência no CMO Brain — nunca como fonte de posts.
"""
import json
import re
from pathlib import Path
import time
import logging
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from typing import Optional

logger = logging.getLogger(__name__)

# Feeds RSS nerd/geek/pop — curados por performance
# Removido: Gizmodo (gerava promos de gadgets/tech off-brand), The Verge (basketball, GTA release timing)
NERD_RSS_FEEDS = [
    # Brasil — prioridade máxima
    ("IGN Brasil",          "https://br.ign.com/feed.xml"),
    ("GameBlast",           "https://www.gameblast.com.br/feeds/posts/default"),
    ("AnimeUnited",         "https://animeunited.com.br/feed/"),
    # Internacional — cultura pop/nerd pura
    ("IGN",                 "https://feeds.feedburner.com/ign/all"),
    ("Kotaku",              "https://kotaku.com/rss"),
    ("ComicBook",           "https://comicbook.com/feed/"),
    ("Den of Geek",         "https://www.denofgeek.com/feed/"),
    ("Deadline",            "https://deadline.com/feed/"),
    ("Variety",             "https://variety.com/feed/"),
    ("Anime News Network",  "https://www.animenewsnetwork.com/all/rss.xml"),
    ("Eurogamer",           "https://www.eurogamer.net/?format=rss"),
    # Anime mainstream — cobrir títulos de alto engajamento
    ("Crunchyroll News",    "https://www.crunchyroll.com/news/rss"),
]

# Feeds dedicados a GTA — alimentam a cota diária de GTA (ver fetch_gta_news)
GTA_RSS_FEEDS = [
    ("RockstarIntel",   "https://rockstarintel.com/feed/"),
    ("GamesRadar GTA",  "https://www.gamesradar.com/feeds/tag/grand-theft-auto/"),
    ("Dexerto GTA",     "https://www.dexerto.com/gta/feed/"),
]
GTA_TITLE_RE = re.compile(r"\bgta\b|grand theft auto", re.IGNORECASE)
# Guia de compra/promoção não é notícia
_GTA_BLOCK_RE = re.compile(
    r"\bdeals?\b|discount|pre-?order|onde comprar|com desconto|pré-venda|age rating",
    re.IGNORECASE)

# Fontes 100% nerd — aceitar todos os artigos sem filtro de keyword
NERD_SOURCES = {
    "IGN Brasil", "GameBlast", "AnimeUnited",
    "IGN", "Kotaku", "ComicBook", "Den of Geek",
    "Anime News Network", "Eurogamer", "Crunchyroll News",
}

HEADERS = {
    "User-Agent": "MorsaDigital-Autoposter/1.0 (https://instagram.com/morsadigital)"
}

# Palavras-chave para filtrar fontes mistas (Verge, Deadline, Variety, Gizmodo)
# Palavras que indicam conteúdo a rejeitar independente da fonte
BLOCK_KEYWORDS = [
    # Podcasts
    "podcast", "episódio", "episode", "ep.", " ep ", "rapaduracast", "nerdcast",
    "jovemnerd", "maniacast", "ouça", "ouça agora", "escute",
    # Listas/clickbait sem novidade factual
    "melhores animes de", "melhores games de", "melhores filmes de",
    "top 10", "top 5", "top 3", "ranking dos",
    # Conteúdo proibido
    "política", "eleição", "crypto", "bitcoin", "nft", "invest",
    "fake news", "teoria da conspiração", "hoax",
    # Tech/gadgets off-brand (Gizmodo-style) — não é cultura pop
    "galaxy s", "iphone ", "pixel ", "samsung galaxy", "apple watch",
    "smartwatch", "notebook ", "laptop ", "processador", "chip ",
    "inteligência artificial", "ia generativa", "chatgpt", "openai",
    "robô de limpeza", "aspirador robô", "smart home", "casa inteligente",
    "oferta ", "cupom ", "desconto ", "promoção de", "por menos de r$",
    "review do", "análise do produto", "melhor celular",
    # Conteúdo promocional / venda de serviço — Morsa só NOTICIA, nunca vende
    "assine ", "assinatura", "plano premium", "contrate", "garanta o seu",
    "publieditorial", "publipost", "patrocinado", "em parceria com",
    "use o cupom", "frete grátis", "black friday", "pré-venda com desconto",
    " deal", "on sale", "discount", "% off", "prime day", "price drop", "lowest price",
    # Esportes reais sem relação com cultura pop
    "copa do mundo de futebol", "nba 2k", " nfl ", "basquete real",
    # Séries/franquias de baixíssimo engajamento no Brasil
    "stargate", "battlestar", "babylon 5",
]

NERD_KEYWORDS = [
    "game", "games", "gaming", "gta", "playstation", "xbox", "nintendo",
    "ps5", "steam", "indie", "rpg", "esport", "zelda", "call of duty",
    "resident evil", "final fantasy", "pokemon",
    "marvel", "dc", "star wars", "disney", "netflix", "hbo", "amazon prime",
    "anime", "manga", "série", "séries", "filme", "filmes", "trailer", "season",
    "temporada", "avengers", "batman", "spider-man", "superman", "deadpool",
    "one piece", "naruto", "demon slayer", "attack on titan", "jujutsu kaisen",
    "dragon ball", "bleach", "dorama", "k-drama",
    "cosplay", "comic", "comics", "nerd", "geek", "otaku", "comic con",
]


def _fetch_url(url: str, timeout: int = 10) -> Optional[str]:
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="replace")
    except Exception as e:
        logger.warning(f"Falha ao buscar {url}: {e}")
        return None


def _is_blocked(title: str) -> bool:
    """Rejeita podcasts, listas genéricas e conteúdo proibido independente da fonte."""
    title_lower = title.lower()
    from editorial_guard import hard_block
    if hard_block(title):
        return True
    return any(kw in title_lower for kw in BLOCK_KEYWORDS)


def fetch_article_text(url: str, max_chars: int = 1800) -> str:
    """
    Busca o corpo do artigo e extrai texto legível (sem tags).
    Usado para ENRIQUECER notícias cuja description do RSS é fina demais
    para o modelo entregar a especificidade que o título promete
    (nomes de listas, datas de estreia, qual regra mudou, etc.).
    Retorna "" se não conseguir extrair conteúdo útil.
    """
    import re
    if not url:
        return ""
    html = _fetch_url(url, timeout=12)
    if not html:
        return ""

    # Remove blocos que nunca contêm o conteúdo do artigo
    html = re.sub(r"(?is)<(script|style|nav|header|footer|aside|form|figure)[^>]*>.*?</\1>", " ", html)

    # Preferir o conteúdo dentro de <article> quando existir
    article_match = re.search(r"(?is)<article[^>]*>(.*?)</article>", html)
    body = article_match.group(1) if article_match else html

    # Extrai parágrafos e itens de lista — onde ficam nomes, datas e enumerações
    chunks = re.findall(r"(?is)<(?:p|li|h2|h3)[^>]*>(.*?)</(?:p|li|h2|h3)>", body)
    texts = []
    for c in chunks:
        c = re.sub(r"(?is)<[^>]+>", " ", c)           # tira tags internas
        c = re.sub(r"&[a-z]+;|&#\d+;", " ", c)        # tira entidades HTML
        c = re.sub(r"\s+", " ", c).strip()
        if len(c) >= 40:                               # ignora migalhas (botões, captions)
            texts.append(c)

    full = "\n".join(texts)
    return full[:max_chars].strip()


def _is_nerd_content(title: str, source: str) -> bool:
    if _is_blocked(title):
        return False
    if source in NERD_SOURCES:
        return True
    title_lower = title.lower()
    return any(kw in title_lower for kw in NERD_KEYWORDS)


def _text(element, tag: str, ns: dict = None) -> Optional[str]:
    el = element.find(tag, ns) if ns else element.find(tag)
    if el is not None and el.text:
        return el.text.strip()
    return None


def _attr(element, tag: str, attr: str, ns: dict = None) -> Optional[str]:
    el = element.find(tag, ns) if ns else element.find(tag)
    if el is not None:
        return el.get(attr, "").strip() or None
    return None


def _parse_date(raw: str) -> Optional[datetime]:
    if not raw:
        return None
    formats = [
        "%a, %d %b %Y %H:%M:%S %z",
        "%a, %d %b %Y %H:%M:%S GMT",
        "%Y-%m-%dT%H:%M:%S%z",
        "%Y-%m-%dT%H:%M:%SZ",
        "%Y-%m-%dT%H:%M:%S+00:00",
        "%d/%m/%Y %H:%M:%S",
    ]
    for fmt in formats:
        try:
            dt = datetime.strptime(raw.strip(), fmt)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt
        except ValueError:
            continue
    return None


def fetch_rss(max_per_feed: int = 6, feeds: list = None, max_age_hours: int = 72,
              title_re=None) -> list[dict]:
    """
    Busca artigos dos feeds RSS nerd/geek/pop.
    Com `title_re`, só entram títulos que casam com o padrão (de qualquer fonte).
    """
    items = []
    cutoff = datetime.now(timezone.utc) - timedelta(hours=max_age_hours)

    for feed_name, feed_url in (feeds or NERD_RSS_FEEDS):
        raw = _fetch_url(feed_url)
        if not raw:
            continue
        try:
            root = ET.fromstring(raw)
        except ET.ParseError:
            continue

        ns = {"atom": "http://www.w3.org/2005/Atom"}
        entries = root.findall(".//item") or root.findall(".//atom:entry", ns)
        count = 0

        for entry in entries:
            if count >= max_per_feed:
                break

            title = (_text(entry, "title") or _text(entry, "atom:title", ns) or "").strip()

            # Atom feeds (ex: Blogger): preferir rel="alternate" — evita URLs de comentários
            atom_links = entry.findall("atom:link", ns)
            alternate = next((l.get("href","") for l in atom_links if l.get("rel") == "alternate"), "")
            link = (alternate or _text(entry, "link") or _attr(entry, "atom:link", "href", ns) or "").strip()

            # Ignorar URLs que são páginas de feed/comentários, não artigos
            if "/feeds/" in link or link.endswith("/comments"):
                continue

            if not title or not link:
                continue
            if title_re is not None:
                if not title_re.search(title) or _is_blocked(title):
                    continue
            elif not _is_nerd_content(title, feed_name):
                continue

            pub_raw = (
                _text(entry, "pubDate") or _text(entry, "atom:published", ns)
                or _text(entry, "atom:updated", ns) or ""
            )
            ts = _parse_date(pub_raw)
            if ts and ts < cutoff:
                continue

            description = (
                _text(entry, "description") or _text(entry, "atom:summary", ns) or ""
            )[:300]

            items.append({
                "source": feed_name,
                "title": title,
                "url": link,
                "description": description,
                "score": 0,
                "published_at": ts.isoformat() if ts else "",
            })
            count += 1

        time.sleep(0.2)

    return items


# Revisão de 21/10/2026: em 30 dias o estático de GTA teve mediana 5 contra 8 do
# feed; nostalgia e jogabilidade rendem, detalhe técnico de GTA 6 afunda.
_GTA_GAMEPLAY_RE = re.compile(
    r"gameplay|jogabilidade|mec[aâ]nic|mapa|\bmap\b|miss[aãõ]|mission|ve[ií]culo|vehicle|"
    r"r[aá]dio|online|armas?|weapon|pol[ií]cia|police|trailer|lucia|jason|"
    r"gta (iii|3|iv|4|v|5)\b|vice city|san andreas|liberty city|trilogia|trilogy|cl[aá]ssic|"
    r"nostalgi|lembra|remember|anos 2000|ps2", re.IGNORECASE)
_GTA_TECH_RE = re.compile(
    r"detalh|detail|f[ií]sica|physics|gr[aá]fic|graphic|textura|texture|resolu[cç]|\bfps\b|"
    r"ray ?tracing|rosto|face|ilumina|lighting|reflex|frame|polygon|npc", re.IGNORECASE)
_GTA_CORPORATE_RE = re.compile(
    r"switch|xbox|nintendo|take-?two|zelnick|\bceo\b|a[cç][oõ]es|shares|stock|investor|earnings|"
    r"receita|revenue|vendas|sales|pre[cç]o|price|processo|lawsuit|sindicato|union|demiss|layoff|"
    r"pol[ií]tic|analista|analyst", re.IGNORECASE)


def fetch_gta_news(max_age_days: int = 5) -> list[dict]:
    """
    Notícias de GTA para a cota diária: varre os feeds gerais sem o teto por
    feed (GTA costuma estar além do 6º item) mais os feeds dedicados.
    Ordem: fontes BR primeiro, depois mais recentes.
    """
    items = fetch_rss(max_per_feed=50, feeds=NERD_RSS_FEEDS + GTA_RSS_FEEDS,
                      max_age_hours=max_age_days * 24, title_re=GTA_TITLE_RE)
    seen, unique = set(), []
    for item in items:
        key = item["title"].lower()[:60]
        if key in seen or _GTA_BLOCK_RE.search(item["title"]):
            continue
        seen.add(key)
        unique.append(item)
    br_sources = {"IGN Brasil", "GameBlast"}
    unique.sort(key=lambda i: i["published_at"], reverse=True)
    unique.sort(key=lambda i: i["source"] not in br_sources)
    # Jogabilidade na frente, assunto de empresa no fim (sorts estáveis: o último manda)
    unique.sort(key=lambda i: (bool(_GTA_CORPORATE_RE.search(i["title"])),
                               bool(_GTA_TECH_RE.search(i["title"])) and not _GTA_GAMEPLAY_RE.search(i["title"]),
                               not _GTA_GAMEPLAY_RE.search(i["title"])))
    logger.info(f"GTA: {len(unique)} notícias nos últimos {max_age_days} dias")
    return unique


# CCXP26 (03 a 06/12/2026, pedido do Tulio em 04/12: "feed focado em CCXP 26: colecionáveis,
# artistas, novidades, stands"). Bing Notícias em RSS traz o link real da matéria (o Google
# News esconde atrás de redirecionamento). Serviço (como chegar, ingresso, onde assistir) fica fora.
CCXP_ATE = "2026-12-07"
CCXP_QUERIES = ["CCXP26", "CCXP 2026 novidade", "CCXP 2026 estande", "CCXP 2026 colecionáveis",
                "CCXP 2026 Artists Valley", "CCXP26 painel anuncia", "CCXP26 trailer",
                # 05/12, pedido do Tulio: painel é o coração da CCXP (Aranhaverso, Christopher Lloyd,
                # Sociedade do Anel, Jumanji). Busca o que rolou em cada palco e o resumo do dia.
                "CCXP26 Palco Thunder", "CCXP26 Palco Omelete", "CCXP26 painel elenco",
                "o que rolou CCXP26", "CCXP26 pôster inédito"]
# Painel, elenco no palco e anúncio vão na frente de estande e colecionável
_CCXP_PAINEL_RE = re.compile(r"painel|palco|elenco|trailer|teaser|p[ôo]ster|anuncia|estreia|revela|"
                             r"homenage|surpresa|re[úu]ne|plateia|f[ãa]s brasileiros", re.IGNORECASE)
_CCXP_SERVICO_RE = re.compile(r"como chegar|ingresso|onde assistir|ao vivo na|guia completo|"
                              r"programação|horários?|mapa oficial|o que esperar|dicas? para|vale a pena ir|"
                              r"que horas|como assistir|transmiss|"
                              # ação de marca não é notícia (04/12: o Jeep Avenger Marvel ia sair no lugar do Stallone)
                              r"\bjeep\b|série especial|e-commerce|patrocin", re.IGNORECASE)


def _reservado(titulo: str) -> bool:
    """Tema guardado para carrossel com foto do Tulio (data/ccxp_reservado.txt, uma regex por linha)."""
    arq = Path(__file__).resolve().parent.parent / "data" / "ccxp_reservado.txt"
    try:
        linhas = [l.strip() for l in arq.read_text(encoding="utf-8").splitlines()
                  if l.strip() and not l.startswith("#")]
    except OSError:
        return False
    return any(re.search(l, titulo, re.IGNORECASE) for l in linhas)


def fetch_ccxp_news(max_age_hours: int = 30) -> list[dict]:
    """Matérias da CCXP26 das últimas horas, uma por assunto, mais recentes primeiro."""
    if datetime.now().strftime("%Y-%m-%d") >= CCXP_ATE:
        return []
    seen, out = set(), []
    limite = datetime.now(timezone.utc) - timedelta(hours=max_age_hours)
    for q in CCXP_QUERIES:
        url = "https://www.bing.com/news/search?" + urllib.parse.urlencode(
            {"q": q, "format": "rss", "setlang": "pt-br", "cc": "BR"})
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            root = ET.fromstring(urllib.request.urlopen(req, timeout=20).read())
        except Exception as e:
            logger.warning(f"CCXP: busca '{q}' falhou: {e}")
            continue
        for it in root.findall(".//item"):
            titulo = (it.findtext("title") or "").strip()
            link = it.findtext("link") or ""
            real = urllib.parse.parse_qs(urllib.parse.urlparse(link).query).get("url", [link])[0]
            try:
                ts = datetime.strptime(it.findtext("pubDate") or "", "%a, %d %b %Y %H:%M:%S %Z").replace(tzinfo=timezone.utc)
            except ValueError:
                ts = None
            if not titulo or "ccxp" not in titulo.lower() + (it.findtext("description") or "").lower():
                continue
            if _CCXP_SERVICO_RE.search(titulo) or (ts and ts < limite) or _reservado(titulo):
                continue
            chave = re.sub(r"\W+", " ", titulo.lower())[:50]
            if chave in seen or real in seen:
                continue
            seen.update({chave, real})
            fonte = urllib.parse.urlparse(real).netloc.replace("www.", "")
            out.append({"source": fonte, "title": titulo, "url": real,
                        "description": (it.findtext("description") or "")[:300], "score": 0,
                        "published_at": ts.isoformat() if ts else "", "ccxp": True})
        time.sleep(0.5)
    out.sort(key=lambda i: i["published_at"], reverse=True)
    out.sort(key=lambda i: not _CCXP_PAINEL_RE.search(i["title"]))   # estável: painel primeiro, mais novo primeiro
    logger.info(f"CCXP26: {len(out)} matérias novas")
    return out


def fetch_all_news(limit: int = 40) -> list[dict]:
    """
    Agrega notícias nerd/geek/pop dos 13 feeds RSS.
    Reddit NÃO entra aqui — é usado apenas como sinal de tendência no CMO Brain.
    """
    logger.info("Buscando notícias de filmes, séries, animes, games e cultura pop...")
    items = fetch_rss(max_per_feed=6)

    # Deduplicar por título similar
    seen, unique = set(), []
    for item in items:
        key = item["title"].lower()[:60]
        if key not in seen:
            seen.add(key)
            unique.append(item)

    # Prioridade: BR primeiro, depois internacional
    br_sources = {"IGN Brasil", "GameBlast", "AnimeUnited"}
    br    = [i for i in unique if i["source"] in br_sources]
    intl  = [i for i in unique if i["source"] not in br_sources]

    combined = br + intl
    logger.info(f"RSS: {len(br)} BR + {len(intl)} internacional = {len(combined)} notícias")
    return combined[:limit]
