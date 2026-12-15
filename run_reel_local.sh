#!/bin/bash
# Abastece as filas de Reels e do TikTok (roda no Mac, via launchd com.morsa.dailyreel).
# O YouTube bloqueia o IP do GitHub, então o DOWNLOAD só funciona em casa. A
# PUBLICAÇÃO é do GitHub (workflow reel-queue.yml): com a fila cheia, o Mac
# pode ficar dias desligado.

cd "$HOME/Code/Omni/morsa-digital-autoposter" || exit 1

# launchd não herda o PATH do shell — fixa o Homebrew (python3.14, yt-dlp, ffmpeg, gh)
export PATH="/opt/homebrew/bin:/usr/bin:/bin:$PATH"
# O gh deste Mac pode estar com outra conta ativa (em 10/11/2026 estava "adosilvaviana"
# e todo disparo e upload falhou). Os scripts usam sempre a conta tuliogama.
export GH_TOKEN="$(gh auth token --user tuliogama 2>/dev/null)"

mkdir -p logs

# Roda de madrugada (23h30, 1h30, 3h30, 5h30) para não pesar no Mac durante o dia.
# Mantém o Mac acordado só enquanto este script estiver rodando.
command -v caffeinate >/dev/null && caffeinate -i -w $$ &   # só no Mac; no Windows o plano de energia não suspende

# Uma rodada por vez: duas ao mesmo tempo sobrescrevem a fila uma da outra.
LOCK=/tmp/morsa_reel.lock
if ! mkdir "$LOCK" 2>/dev/null; then
  if [ -n "$(find "$LOCK" -maxdepth 0 -mmin +300 2>/dev/null)" ]; then
    rmdir "$LOCK" 2>/dev/null; mkdir "$LOCK" || exit 0    # trava esquecida há mais de 5h
  else
    echo "outra rodada em andamento — saindo"; exit 0
  fi
fi
trap 'rmdir "$LOCK" 2>/dev/null' EXIT
LOG="logs/reel_local_$(date +%Y%m%d_%H%M%S).log"

set -a
source .env.secrets
set +a

{
  # yt-dlp velho quebra em silêncio quando o YouTube muda (403 no download)
  brew upgrade yt-dlp >/dev/null 2>&1 || python3 -m pip install -q -U yt-dlp >/dev/null 2>&1 || true   # Mac: brew; Windows: pip

  git pull -q --rebase --autostash origin main || echo "pull falhou — segue com a fila local"

  python3 src/reel_queue.py fill
  # TIKTOK_BOOST=N: lote extra só do TikTok antes do normal (usado pelo night_boost.sh)
  if [ -n "$TIKTOK_BOOST" ]; then
    REEL_STREAM=tiktok PREMAP_MAX_PER_RUN="$TIKTOK_BOOST" PREMAP_PAUSE_SECONDS=45 python3 src/reel_queue.py premap
  fi
  # bastidores, making of e dublagem: busca nos canais oficiais quando o estoque baixa
  python3 src/reel_queue.py backstage
  python3 src/reel_queue.py premap   # baixa o que faltar dos planos (acervo, cenas e TikTok)

  # legendas prontas e checadas, arquivos conferidos, relatório em data/reel_report.md
  python3 src/reel_queue.py audit

  # quarentena de repost (até 25/12/2026): reel do Instagram só sai com a pergunta na tela
  REEL_STREAM=cenas python3 src/reel_queue.py brand

  # Cartão Morsa (seg a sex desde 15/12/2026): frase + cartão dos próximos reels
  REEL_STREAM=cenas python3 src/reel_queue.py cartao

  # acervo de 2025 no YouTube Shorts e no TikTok: mantém 14 dias agendados na Zernio
  python3 src/zernio_retro.py schedule

  # TikTok 14h e 20h30: quando o acervo de 2025 acaba, entram reels nossos (Cartão Morsa da fila do TikTok)
  python3 src/reel_queue.py tiktok-nossos

  # teste do texto na tela: aplica a pergunta em metade dos vídeos já baixados
  python3 src/reel_queue.py rehook

  # TikTok: acervo do feed como post de foto, 10 por dia até alcançar o dia atual
  python3 src/tiktok_photos.py schedule

  # TikTok: confere os que já saíram e agenda os próximos horários (Zernio)
  python3 src/reel_queue.py tiktok

  git add data/reel_queue.json data/reel_queue_cenas.json data/reel_queue_tiktok.json data/reel_report.md data/reel_rejected.json data/tiktok_photo_backlog.json 2>/dev/null
  git diff --staged --quiet || {
    git commit -q -m "chore: fila de reels abastecida [skip ci]"
    git pull -q --rebase --autostash origin main
    git push -q origin main || echo "push falhou (token do gh expirado?)"
  }
  python3 src/reel_queue.py status
} >> "$LOG" 2>&1

echo "Log: $LOG"
