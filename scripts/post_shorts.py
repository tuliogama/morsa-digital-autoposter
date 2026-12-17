"""Publica os 9 verticais do Doomsday (17/12/2026) nas 4 redes do Morsa, cada um no seu horário.

Pedido do Túlio em 17/12/2026: "progeama eles pra sairem todos hoje". Uso no workflow:
    python3 scripts/post_shorts.py NOME     # espera até o horário (BRT) e publica
Instagram (Graph API) + TikTok e YouTube Shorts (Zernio) + Reel na Página do Facebook.
Falha numa rede não derruba as outras.
"""
import json, logging, sys, time
from datetime import datetime, timedelta, timezone

sys.path.insert(0, "src")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
BRT = timezone(timedelta(hours=-3))
RAW = "https://raw.githubusercontent.com/tuliogama/morsa-digital-autoposter/claude/project-thread-4ti9ed/media/reels"
AVISO = "ALERTA DE SPOILER de Vingadores: Doutor Destino. Só assiste se já viu o filme.\n\n"
FIM = "Comenta aqui embaixo 👇"

SHORTS = {
  "nota": ("14:40", "Vingadores: Doutor Destino é nota 10 ou nota 2? (sem spoiler)",
    "Vingadores: Doutor Destino é nota 10 ou nota 2? Eu gostei, mas fico oscilando. Pra mim, filme bom é o que te faz gostar, chorar, gritar e sair querendo a parte 2. As cenas de ação são ótimas, o começo é maravilhoso e o final é bom.\n\nE pra você, qual a nota? " + FIM + "\n\n#VingadoresDoutorDestino #DoutorDestino #Marvel #AvengersDoomsday #culturapop"),
  "doom": ("15:00", "O Doutor Destino do Robert Downey Jr. convence? (sem spoiler)",
    "O Doutor Destino de Vingadores: Doutor Destino tá absurdo de bom. Os times misturados (Vingadores, Quarteto e X-Men) rendem um fanservice bão, tem ação por muito tempo, e a balança de poder da Marvel muda mesmo.\n\nO Robert Downey Jr. convence como vilão? " + FIM + "\n\n#VingadoresDoutorDestino #DoutorDestino #RobertDowneyJr #Marvel #culturapop"),
  "cgi": ("15:20", "O problema de Vingadores: Doutor Destino: os bonecões de CGI",
    "Vingadores: Doutor Destino tem um problema: os bonecão de CGI. O que custa, dona Marvel? Grava com gente e troca o rosto depois, se for o caso. Me tirou um pouquinho do filme, mas é implicância minha.\n\nO CGI te incomodou? " + FIM + "\n\n#VingadoresDoutorDestino #Marvel #CGI #AvengersDoomsday #culturapop"),
  "thor": ("15:40", "Thor é o MVP de Vingadores: Doutor Destino? (sem spoiler)",
    "Em Vingadores: Doutor Destino, o Thor é o MVP. O cara tá bruto, tá brabo. E a cena do Steve Rogers com a Yelena falando da Natasha é impecável: escorre uma lagriminha e tá tudo bem.\n\nQuem foi o MVP pra você? " + FIM + "\n\n#VingadoresDoutorDestino #Thor #SteveRogers #Marvel #culturapop"),
  "comeco": ("16:00", "O começo de Vingadores: Doutor Destino chega voando (sem spoiler)",
    "O começo de Vingadores: Doutor Destino já chega com a energia lá em cima. O filme abre no meio de uma incursão, com personagens que já se conhecem, e não perde tempo explicando.\n\nO que você achou do começo? " + FIM + "\n\n#VingadoresDoutorDestino #XMen #Marvel #AvengersDoomsday #culturapop"),
  "cenafinal": ("16:20", "A cena antes dos créditos de Vingadores: Doutor Destino (sem spoiler)",
    "A cena que fecha Vingadores: Doutor Destino não é pós-crédito: ela acontece antes dos créditos. Não é que ela seja boa, ela é curiosa, e eu fiquei querendo ver o que vem depois.\n\nVocê curtiu essa cena? " + FIM + "\n\n#VingadoresDoutorDestino #Marvel #MCU #AvengersDoomsday #culturapop"),
  "robert": ("16:40", "Minha teoria sobre Vingadores: Doutor Destino (CONTÉM SPOILERS)",
    AVISO + "Minha teoria: esse filme existe pra dizer \"de Robert viemos, a Robert iremos\". A Marvel mexeu no multiverso, deu errado, e chamou de volta quem fez tudo dar certo em 2008.\n\nFaz sentido pra você? " + FIM + "\n\n#VingadoresDoutorDestino #RobertDowneyJr #DoutorDestino #Marvel #culturapop"),
  "tony": ("17:00", "O final do final de Vingadores: Doutor Destino (CONTÉM SPOILERS)",
    AVISO + "E o final do final? Fiquei curioso: como eles vão explicar isso, o que vem depois, tudo volta ao normal?\n\nPra onde você acha que isso vai? " + FIM + "\n\n#VingadoresDoutorDestino #RobertDowneyJr #Marvel #MCU #culturapop"),
  "formiga": ("17:20", "Você chorou em qual cena de Vingadores: Doutor Destino? (CONTÉM SPOILERS)",
    AVISO + "Nunca pensei que ia falar isso na vida, mas eu chorei com o Homem-Formiga. E a cena do Steve com a Yelena também pega.\n\nVocê chorou em qual cena? " + FIM + "\n\n#VingadoresDoutorDestino #AvengersDoomsday #Marvel #MCU #culturapop"),
}


def main(name: str, wait: bool = True) -> None:
    hhmm, title, caption = SHORTS[name]
    assert len(title) <= 100 and caption.count("#") <= 5, name
    h, m = map(int, hhmm.split(":"))
    slot = datetime(2026, 12, 17, h, m, tzinfo=BRT)
    secs = (slot - datetime.now(BRT)).total_seconds()
    if wait and secs > 0:
        print(f"{name}: esperando {secs/60:.0f} min até {hhmm} BRT", flush=True)
        time.sleep(secs)
    url = f"{RAW}/doomsday_{name}.mp4"
    out = {"name": name, "slot": hhmm}

    from publishers.instagram import publish_reel_from_url, cap_hashtags
    from publishers import tiktok, youtube, facebook
    for rede, fn in (
        ("instagram", lambda: publish_reel_from_url(url, caption)),
        ("tiktok", lambda: tiktok.post_video(url, caption)),
        ("youtube", lambda: youtube.post_short(url, caption, title)),
        ("facebook", lambda: facebook.post_reel(url, cap_hashtags(caption))),
    ):
        for tent in range(2):
            try:
                out[rede] = fn()
                break
            except Exception as e:
                out[rede] = {"erro": str(e)[:300]}
                logging.error(f"{rede} falhou ({tent+1}/2): {e}")
                time.sleep(30)
        print("PARCIAL", rede, json.dumps(out[rede], ensure_ascii=False), flush=True)
    print("RESULT", json.dumps(out, ensure_ascii=False), flush=True)


def yt_later(name: str, when: str) -> None:
    """Só o YouTube, agendado (o canal bate no limite diário de uploads)."""
    from publishers import youtube
    _, title, caption = SHORTS[name]
    res = youtube.post_short(f"{RAW}/doomsday_{name}.mp4", caption, title, scheduled_for=when)
    print("RESULT", json.dumps({"name": name, "youtube": res, "scheduled_for": when}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    if "--yt" in sys.argv:
        yt_later(sys.argv[1], sys.argv[sys.argv.index("--yt") + 1])
    else:
        main(sys.argv[1], wait="--agora" not in sys.argv)
