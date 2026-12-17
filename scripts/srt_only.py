"""Só a legenda .srt dos 2 longos do Doomsday no YouTube (Zernio v2 edits, pede Idempotency-Key)."""
import json, os, sys, urllib.request, uuid
sys.path.insert(0, "src")
from publishers import youtube
RAW = "https://raw.githubusercontent.com/tuliogama/morsa-digital-autoposter/claude/project-thread-4ti9ed/media"
acc = youtube.account_id()
for k, vid in (("sem", "aA-s5LhpEf8"), ("com", "OEeAFJLNR6w")):
    req = urllib.request.Request(f"https://api.zernio.com/v2/accounts/{acc}/youtube-videos/{vid}/edits", method="POST",
        data=json.dumps({"platformOptions": {"subtitles": [{"url": f"{RAW}/longos/{k}.srt", "language": "pt-BR"}]}}).encode(),
        headers={"Authorization": f"Bearer {os.environ['ZERNIO_API_KEY']}", "Content-Type": "application/json",
                 "User-Agent": "Mozilla/5.0", "Idempotency-Key": str(uuid.uuid4())})
    try:
        with urllib.request.urlopen(req, timeout=60) as r: res = json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e: res = {"erro": e.code, "body": e.read().decode()[:500]}
    print("RESULT", k, json.dumps(res, ensure_ascii=False)[:800], flush=True)
