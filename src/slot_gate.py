"""
Portão de horários do feed: decide se há um post de feed "devido" agora.

O cron do GitHub Actions atrasa horas (o das 22h BRT chegava ~04h) e o watchdog
disparava runs extras, então saíam 5 posts/dia em horários aleatórios. Aqui a
regra é uma só, para qualquer gatilho: publica se o número de slots já vencidos
hoje (BRT) for maior que o número de posts de feed já publicados hoje.

Só stdlib: roda no runner antes do pip install.
Saída: "due=true|false" em $GITHUB_OUTPUT (se existir) e exit 0.
"""
import json
import os
import sys
import urllib.request
from datetime import datetime, timedelta, timezone

BRT = timezone(timedelta(hours=-3))
SLOTS_BRT = [int(h) for h in os.environ.get("FEED_SLOTS_BRT", "9,16").split(",")]
MIN_GAP_MIN = int(os.environ.get("FEED_MIN_GAP_MIN", "90"))
# CCXP26 (04 a 06/12/2026): feed focado no evento, 5 horários fixos. Desde 05/12 (pedido
# do Tulio) a busca roda de hora em hora, das 10h às 22h; fora dos fixos o main.py só
# publica matéria da CCXP das últimas 3 h (senão sai sem postar).
CCXP_FIXOS = []
if "2026-12-04" <= datetime.now(BRT).strftime("%Y-%m-%d") <= "2026-12-06":
    CCXP_FIXOS = [9, 12, 15, 18, 21]
    SLOTS_BRT = sorted(set(CCXP_FIXOS) | set(range(10, 23)))
    MIN_GAP_MIN = 50

# Teste de volume (ok do Tulio em 30/12/2026): 14 dias com no máximo 2 posts automáticos por
# dia, 1 notícia (16h) e 1 reel (18h, ver reel_queue.is_due), para medir se o volume é o que
# faz seguidor sair. Fora da janela tudo volta sozinho ao ritmo anterior.
TESTE_VOLUME = (os.environ.get("TESTE_VOLUME_DE", "2026-12-31"),
                os.environ.get("TESTE_VOLUME_ATE", "2027-01-13"))
TESTE_NOTICIA_BRT, TESTE_REEL_BRT = 16, 18


def em_teste_volume(now=None) -> bool:
    d = (now or datetime.now(BRT)).strftime("%Y-%m-%d")
    return TESTE_VOLUME[0] <= d <= TESTE_VOLUME[1]


def _release_ids() -> set:
    """Posts de release das distribuidoras (src/release_queue.py) não ocupam slot de feed."""
    try:
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "data", "release_queue.json")
        with open(path) as f:
            return {i["media_id"] for i in json.load(f) if i.get("media_id")}
    except Exception:
        return set()


def fetch_recent_media(limit: int = 15) -> list[dict]:
    token = os.environ["FB_ACCESS_TOKEN"]
    ig_user_id = os.environ["IG_USER_ID"]
    url = (f"https://graph.facebook.com/v19.0/{ig_user_id}/media"
           f"?fields=id,timestamp,media_type&limit={limit}&access_token={token}")
    with urllib.request.urlopen(url, timeout=15) as r:
        media = json.loads(r.read()).get("data", [])
    skip = _release_ids()
    return [m for m in media if m.get("id") not in skip]


def decide(media: list[dict], now: datetime) -> tuple[bool, str]:
    feed_times = sorted(
        (datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z").astimezone(BRT)
         for m in media if m.get("media_type") != "VIDEO"),
        reverse=True,
    )
    posted_today = sum(1 for t in feed_times if t.date() == now.date())
    slots = [TESTE_NOTICIA_BRT] if em_teste_volume(now) else SLOTS_BRT
    slots_due = sum(1 for h in slots if now.hour >= h)
    state = f"{now:%H:%M} BRT | slots vencidos: {slots_due} | feed hoje: {posted_today}"

    if posted_today >= slots_due:
        return False, f"{state} → nada devido"
    if feed_times:
        gap = (now - feed_times[0]).total_seconds() / 60
        if gap < MIN_GAP_MIN:
            return False, f"{state} → último post há {gap:.0f} min (mínimo {MIN_GAP_MIN})"
    return True, f"{state} → post devido"


def main():
    try:
        due, reason = decide(fetch_recent_media(), datetime.now(BRT))
    except Exception as e:
        # Sem leitura do Instagram não dá para garantir que não vai duplicar
        due, reason = False, f"falha ao consultar o Instagram ({e}) → não publica"
    print(reason)
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a") as f:
            f.write(f"due={'true' if due else 'false'}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
