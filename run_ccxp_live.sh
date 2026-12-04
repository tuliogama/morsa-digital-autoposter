#!/bin/bash
# CCXP26 ao vivo: a cada 30 min (era 90; mudou em 04/12 para pegar o hype) (launchd com.morsa.ccxplive) reposta no TikTok e no YouTube
# Shorts o que o Tulio postou no Instagram pelo app. Se desliga sozinho depois de domingo.
export PATH="/opt/homebrew/bin:/usr/bin:/bin:$PATH"
cd /Users/tuliogama/Code/Omni/morsa-digital-autoposter
export GH_TOKEN="$(gh auth token --user tuliogama 2>/dev/null)"
set -a; . ./.env.secrets; set +a
if [ "$(date +%Y%m%d%H)" -ge 2026120706 ]; then
  launchctl bootout gui/$(id -u)/com.morsa.ccxplive 2>/dev/null
  rm -f ~/Library/LaunchAgents/com.morsa.ccxplive.plist
  exit 0
fi
echo "== $(date '+%d/%m %H:%M')" >> logs/ccxp_live.log
python3 src/ccxp_live.py --mac >> logs/ccxp_live.log 2>&1
