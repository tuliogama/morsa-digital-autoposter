import json,os,sys
sys.path.insert(0,"src")
import ccxp_live as c
from datetime import datetime
from publishers import tiktok
p=tiktok._api("GET","/posts?limit=2&page=2"); print("PAG",{k:v for k,v in p.items() if k!="posts"},sorted(p["posts"][0]))
os.makedirs("data",exist_ok=True); c.sincronizar_baixar(); st=c._load()
z=c._na_zernio(datetime(2026,12,1,tzinfo=c.BRT)); print("ZN",len(z))
tok,ig=os.environ["FB_ACCESS_TOKEN"],os.environ["IG_USER_ID"]
u=f"{c.GRAPH}/{ig}/media?fields=id,timestamp,media_product_type,caption&limit=100&access_token={tok}"
ms=[]
while u and len(ms)<200:
    d=c._get(u); ms+=d.get("data",[]); u=d.get("paging",{}).get("next")
meus={(v.get(r) or {}).get("id") for v in st.values() for r in c.REDES}
for m in ms:
    if m["id"] in st and m["media_product_type"]=="REELS":
        v=st[m["id"]]; j=c._ja_saiu(m.get("caption") or "",z,meus)
        print("R",m["timestamp"][:16],{r:(x["url"] or x["id"])[-20:] for r,x in j.items()},"| repasse:",[r for r in("tiktok","youtube") if (v.get(r) or {}).get("id")],v.get("pulado",""),"|",(m.get("caption") or "")[:50].replace("\n"," "))
