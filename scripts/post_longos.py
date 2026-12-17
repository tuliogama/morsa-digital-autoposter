"""Publica os 2 longos do Doomsday no YouTube do Morsa (via Zernio). Pedido do Túlio em 17/12/2026, 14h10."""
import hashlib, json, os, subprocess, sys
sys.path.insert(0, "src")
from publishers import youtube

REPO = os.environ.get("GITHUB_REPOSITORY", "tuliogama/morsa-digital-autoposter")
TAG = "longos-youtube"
MD5 = {"sem": "045b62f45527c7d8194ea043119c4192", "com": "2b5fa17785e8ccd4fbd17cdeb8849e3c"}

SEM_DESC = """Vi Vingadores: Doutor Destino (Avengers: Doomsday) e saí oscilando: fica bom, fica ruim, fica bom de novo. Nesta crítica SEM SPOILER eu explico meu critério pra dar nota, o que achei do começo, do CGI, dos times misturados (Vingadores, Quarteto Fantástico e X-Men) e do Doutor Destino do Robert Downey Jr.

E pra você, qual a nota? Comenta aqui embaixo 👇

Capítulos
0:00 Nota 10 ou nota 2?
0:35 O começo do filme
1:21 O CGI
1:51 Quarteto e X-Men juntos
2:29 O Doutor Destino
2:44 Uma ode ao Robert Downey Jr.
3:10 Meu veredito
3:37 Thor e Steve Rogers
4:10 A cena antes dos créditos
4:37 Nota final

Versão COM SPOILERS, com o final explicado, no canal.

#VingadoresDoutorDestino #AvengersDoomsday #Marvel"""

COM_DESC = """⚠️ ATENÇÃO: SPOILERS de Vingadores: Doutor Destino (Avengers: Doomsday) a partir de 3:32. Até ali o vídeo é sem spoiler.

Minha teoria: esse filme existe pra dizer "de Robert viemos, a Robert iremos". Explico por que o filme é uma ode ao Robert Downey Jr., o que acontece no final do final e por que eu fiquei curioso pro próximo.

Faz sentido pra você? Comenta aqui embaixo 👇

Capítulos
0:00 Nota 10 ou nota 2?
0:35 O começo do filme
1:21 O CGI
1:51 Quarteto e X-Men juntos
2:43 O Doutor Destino
2:58 Uma ode ao Robert Downey Jr.
3:32 ⚠️ SPOILERS: de Robert viemos, a Robert iremos
4:09 O plano
5:13 O final do final
6:00 Thor, Steve Rogers e a cena que me fez chorar
6:23 A cena antes dos créditos
7:10 Nota final

#VingadoresDoutorDestino #AvengersDoomsday #Marvel"""

VIDEOS = [
    ("sem", "Vingadores: Doutor Destino vale nota 10? Crítica SEM SPOILER | Avengers: Doomsday", SEM_DESC),
    ("com", "Vingadores: Doutor Destino, o FINAL EXPLICADO (com spoilers) | Avengers: Doomsday", COM_DESC),
]

def sh(*a):
    r = subprocess.run(a, capture_output=True, text=True)
    print(" ".join(a[:4]), r.returncode, r.stderr[-300:])
    return r

if subprocess.run(["gh", "release", "view", TAG, "--repo", REPO], capture_output=True).returncode:
    sh("gh", "release", "create", TAG, "--repo", REPO, "--title", "Vídeos longos do YouTube", "--notes", "Arquivos dos longos.")
only = sys.argv[1:] or ["sem", "com"]
for key, title, desc in VIDEOS:
    if key not in only: continue
    path = f"/tmp/doomsday_{key}.mp4"
    with open(path, "wb") as out:
        for part in sorted(p for p in os.listdir("media/longos") if p.startswith(key + ".part")):
            out.write(open(f"media/longos/{part}", "rb").read())
    md5 = hashlib.md5(open(path, "rb").read()).hexdigest()
    assert md5 == MD5[key], f"{key}: md5 {md5} != {MD5[key]}"
    sh("gh", "release", "upload", TAG, path, "--repo", REPO, "--clobber")
    url = f"https://github.com/{REPO}/releases/download/{TAG}/doomsday_{key}.mp4"
    assert len(title) <= 100, len(title)
    try:
        res = youtube.post_short(url, desc, title, wait=True)
    except Exception as e:
        res = {"error": str(e)[:500]}
    print("RESULT", key, json.dumps(res, ensure_ascii=False), flush=True)
