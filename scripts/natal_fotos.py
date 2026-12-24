"""Baixa as fotos oficiais de divulgação dos episódios e filmes dos carrosséis de Natal
(24/12/2026). Só leitura na web, sem chave: páginas de imagens do TMDB e API pública do
TVmaze. Uso: python3 scripts/natal_fotos.py  →  media/natal/src/*.jpg + fontes.json"""
import json
import re
import urllib.request
from pathlib import Path

OUT = Path(__file__).parent.parent / "media" / "natal" / "src"
SHOWS = {
    "friends": (1668, 431, [(2, 9), (9, 10), (3, 10), (6, 10), (7, 10)]),
    "himym": (1100, 171, [(2, 11), (4, 11), (6, 12), (7, 12), (8, 11), (8, 12)]),
    "tbbt": (1418, 66, [(2, 11), (3, 11), (6, 11), (7, 11), (8, 11)]),
    "office": (2316, 526, [(9, 9), (7, 11), (7, 12), (5, 11), (2, 10), (3, 10), (3, 11)]),
    "chris": (252, None, [(1, 11)]),
    "simpsons": (456, 83, [(1, 1)]),
    "b99": (48891, 49, [(3, 10)]),
}
FILMS = {"esqueceram": 771, "grinch": 8871, "duende": 10719, "jack": 9479, "gremlins": 927, "klaus": 508965,
         "duro": 562}
fontes = {}


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "pt-BR"})
    return urllib.request.urlopen(req, timeout=30).read()


def tmdb(page, prefix, n):
    try:
        html = get(f"https://www.themoviedb.org/{page}").decode("utf-8", "ignore")
    except Exception as e:
        print("falhou", page, e)
        return
    ids = list(dict.fromkeys(re.findall(r"/t/p/original/(\w+\.jpg)", html)
                             or re.findall(r"/t/p/[\w,()]+/(\w+\.jpg)", html)))
    print(page, "|", re.search(r"<title>(.*?)</title>", html, re.S).group(1).strip()[:90], "|", len(ids))
    for k, i in enumerate(ids[:n]):
        try:
            (OUT / f"{prefix}_{k}.jpg").write_bytes(get(f"https://image.tmdb.org/t/p/w1280/{i}"))
            fontes[f"{prefix}_{k}.jpg"] = f"https://www.themoviedb.org/{page}"
        except Exception as e:
            print("  falhou", i, e)


OUT.mkdir(parents=True, exist_ok=True)
for s, (tid, maze, eps) in SHOWS.items():
    tmdb(f"tv/{tid}/images/backdrops?image_language=xx", f"{s}_bg", 10)
    for se, ep in eps:
        tmdb(f"tv/{tid}/season/{se}/episode/{ep}/images/backdrops", f"{s}_{se}x{ep:02d}", 8)
        if maze:
            try:
                e = json.loads(get(f"https://api.tvmaze.com/shows/{maze}/episodebynumber?season={se}&number={ep}"))
                print("  tvmaze", s, se, ep, e["name"])
                if e.get("image"):
                    (OUT / f"{s}_{se}x{ep:02d}_m.jpg").write_bytes(get(e["image"]["original"]))
                    fontes[f"{s}_{se}x{ep:02d}_m.jpg"] = e["url"]
            except Exception as x:
                print("  tvmaze falhou", s, se, ep, x)
for f, tid in FILMS.items():
    tmdb(f"movie/{tid}/images/backdrops?image_language=xx", f"filme_{f}", 12)
(OUT / "fontes.json").write_text(json.dumps(fontes, indent=1))
print(len(list(OUT.glob("*.jpg"))), "fotos em", OUT)
