"""Troca um trecho da legenda de UM post agendado na Zernio, sem mexer em mais nada."""
import json, os, sys, urllib.request, urllib.error

BASE, POST = "https://zernio.com/api/v1", "6b333851d020258135320dba"
OLD, NEW = "ainda decorou as falas", "ainda lembra as falas"
IGNORE = {"updatedAt", "content", "__v"}


def api(method, body=None):
    req = urllib.request.Request(f"{BASE}/posts/{POST}", method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": f"Bearer {os.environ['ZERNIO_API_KEY']}",
                 "Content-Type": "application/json", "User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        sys.exit(f"Zernio {method}: HTTP {e.code}")


def resumo(p):
    print(json.dumps({"status": p.get("status"), "scheduledFor": p.get("scheduledFor"), "timezone": p.get("timezone"),
        "plataformas": [(x.get("platform"), x.get("status"), bool(x.get("customContent"))) for x in p.get("platforms", [])],
        "midia": [m.get("url") for m in p.get("mediaItems", [])], "content": p.get("content")}, ensure_ascii=False, indent=1))


antes = api("GET")["post"]
print("ANTES"); resumo(antes)
if antes.get("status") != "scheduled":
    sys.exit("o post não está agendado: nada foi mudado")
if any(OLD in (x.get("customContent") or "") for x in antes["platforms"]):
    sys.exit("há legenda própria da plataforma com o trecho: nada foi mudado")
if antes["content"].count(OLD) != 1:
    sys.exit("trecho não encontrado uma única vez: nada foi mudado")
certo = antes["content"].replace(OLD, NEW)
api("PUT", {"content": certo})
depois = api("GET")["post"]
print("DEPOIS"); resumo(depois)
mudou = [k for k in sorted(set(antes) | set(depois)) if k not in IGNORE and antes.get(k) != depois.get(k)]
print("outros campos que mudaram:", mudou or "nenhum")
if depois.get("content") != certo or mudou:
    sys.exit("CONFERIR: resultado diferente do esperado")
print("OK")
