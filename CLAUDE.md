# Morsa Digital Autoposter — Guia para Claude

## O que é esse projeto

Autoposter de cultura pop/nerd/geek para @morsadigital no Instagram. Foco em filmes, séries, animes, doramas e games. Tom: fã apaixonado + jornalista, não robô corporativo.

**Contas:**
- Instagram: @morsadigital (IG_USER_ID=17841405897887153)
- Facebook Page ID: 108393784135641
- Meta App ID: 1309470283986322 (app "Morsa Digital", Consumer type)
- Tudo é @morsadigital — nunca confundir com @tuliogama ou @ordemsithbrasil

**Twitter: SKIP** — conta com erro 402, nunca tente postar lá.

---

## Workflow padrão (toda sessão)

### 1. Checar estado atual
```bash
# Ver posts recentes e métricas
python3 -c "
import sys; sys.path.insert(0, 'src')
from posts_log import get_recent_posts
import json
posts = get_recent_posts(limit=10)
for p in posts:
    m = p.get('metrics', {})
    print(f\"{p['published_at'][:10]} | L:{m.get('likes','?')} C:{m.get('comments','?')} S:{m.get('saved','?')} | {p['title'][:60]}\")
"

# Atualizar métricas dos últimos 7 dias (requer instagram_manage_insights)
cd src && python3 -m metrics_analyzer
```

### 2. Antes de publicar qualquer post
- Sempre checar `posts_log.py:is_duplicate()` antes de selecionar notícia
- O publisher já chama `is_duplicate` automaticamente via `main.py`
- Para scripts ad-hoc, lembrar de verificar manualmente

### 3. Publicar post
```bash
# Fluxo normal (GitHub Actions roda automaticamente 6x/dia)
cd /Users/tuliogama/Code/Omni/morsa-digital-autoposter
source .env.secrets && export $(cat .env.secrets | grep -v '#' | xargs)
python3 src/main.py --platforms instagram

# Batch catch-up (quando houve gap de posts)
python3 batch_catchup.py
```

### 4. Após publicar — registrar aprendizados
Atualizar a seção "O que funciona" abaixo com observações reais.

---

## Análise de performance (fazer mensalmente)

```python
# Pegar relatório de performance
import sys; sys.path.insert(0, 'src')
from metrics_analyzer import performance_report
print(performance_report())
```

**Padrões a observar:**
- Qual tipo de hook gera mais engajamento (afirmação ousada vs pergunta vs dado)
- Quais franquias performam melhor (Marvel, anime, games nacionais)
- Melhor horário de publicação (comparar `published_at` com likes/reach)
- Posts com mais "salvos" = conteúdo de valor, replicar formato

---

## Análise de concorrentes e tendências

```bash
# Feeds RSS já cobrem as principais fontes. Para tendências adicionais:
# 1. IGN Brasil + Cinema com Rapadura = fontes BR prioritárias
# 2. Kotaku + IGN + ComicBook = cobertura internacional
# 3. Verificar trending hashtags manualmente no Instagram antes de grandes posts

# Para checar o que está em alta hoje:
python3 -c "
import sys; sys.path.insert(0, 'src')
from news_fetcher import fetch_all_news
news = fetch_all_news(limit=30)
for n in news[:15]:
    print(f\"[{n['source']}] {n['title']}\")
"
```

**Concorrentes para monitorar (manualmente):**
- @omelete — maior canal nerd BR
- @jovemnerd — podcast/portal geek
- @cinemascomrapadura — filmes
- @geekpublishing — quadrinhos/cultura geek

Observar: formatos que geram muito engajamento neles para adaptar (nunca copiar).

---

## O que funciona — dados reais (análise jun/2026, 50 posts, 27k seguidores)

### Performance por categoria (análise 200 posts, jun/2026)
| Categoria | Avg likes | Notas |
|---|---|---|
| DC (Batman, Superman) | 144 | **PRIORIDADE MÁXIMA** |
| Marvel/Avengers/Spider-Man | 46 | **PRIORIDADE MÁXIMA** |
| Filmes blockbuster (Pixar, Disney) | 32 | bom potencial |
| Star Wars | 26 | consistente |
| Séries (Stranger Things, The Boys) | 19 | só grandes nomes |
| Games grandes (GoW, Zelda, GTA, CoD, FF) | 14 | só franquias top |
| Anime mainstream (OP, JJK, DBS) | 13 | só os grandes |
| Games nichê internacional | 3–4 | **NUNCA postar** |
| Tech/gadgets/IA | 1–2 | **off-brand, NUNCA** |

### Horários que mais engajam (BRT) — análise real 200 posts
- **18h**: 243 avg likes — **MELHOR JANELA**
- **21h**: 116 avg likes — **2ª MELHOR**
- 10h: 62 avg likes
- 09h: 46 avg likes
- 08h, 12h–15h: abaixo de 20 avg — evitar

### Tipos de post
- **VIDEO/Reel**: 5.589 avg likes — dominante absoluto
- CAROUSEL: 36 avg likes — 3x melhor que imagem
- IMAGE: 13 avg likes — formato mais fraco

### Captions que engajam
- Hook: **afirmação direta com o nome da franquia** — o fã precisa ver o personagem/franquia no 1º segundo
- Opinião ousada supera fato neutro: "isso é preguiça criativa" > "X lançou Y"
- Sem emoji no início — parece bot e prejudica alcance
- Hashtags específicas da franquia, nunca genéricas (#Marvel não #Filmes)
- CTA variado — nunca repetir o mesmo chamado à ação dois posts seguidos

### Conteúdo que performa bem
- Marvel/DC com qualquer novidade real (trailer, confirmação, polêmica)
- Notícias de animes populares **com grande base BR**: One Piece, JJK, Demon Slayer, Dragon Ball, Bleach
- Games com fandom consolidado: God of War, Zelda, GTA, Elden Ring, Call of Duty
- Polêmicas da indústria (Rockstar, cancelamentos, brigas de estúdio)
- Conteúdo brasileiro com novidade real (Irmão do Jorel, games indie nacionais)

### Evitar
- **Gizmodo-style tech**: celulares, laptops, gadgets, IA, robôs domésticos, promoções de produto
- Anime muito nichê sem base no Brasil (verificar se tem > 100k fãs BR antes)
- Séries antigas sem hype atual (Stargate, Battlestar, Babylon 5)
- Posts sobre celebridades sem relação com cultura pop nerd/geek
- Mesmo formato de hook em posts consecutivos
- Começar legenda com emoji (parece bot)
- Emojis no início de cada parágrafo
- Hashtags genéricas (#Filmes, #Games, #Animes, #MundoNerd)

---

## Curadoria editorial — garantia de especificidade (jun/2026)

Problema histórico: o título prometia (lista "7 heróis…", "anime ganha data de estreia") e o corpo entregava genérico, porque a `description` do RSS é só um teaser de 300 chars. Posts vendendo "serviço da Morsa" também vazavam.

Correções implementadas (`news_fetcher.py` + `content_generator.py`):
1. **Enriquecimento de fonte** — `fetch_article_text(url)` busca o corpo real do artigo quando a descrição é fina (<220 chars) ou o título promete lista/data. Dá dados reais ao modelo.
2. **Gate de verificação** — `_verify_specificity()` roda após gerar e PULA o post se:
   - título é lista numerada e o corpo não nomeia os itens (mín. 3 nomes), ou usa enchimento ("vários", "entre outros");
   - título promete estreia/data e o corpo não traz data concreta (dia/mês ou mês/ano);
   - há linguagem de venda/serviço em 1ª pessoa.
3. **Bloqueio na fonte** — `BLOCK_KEYWORDS` agora barra conteúdo promocional/publieditorial/assinatura.
4. **Prompt** — regra absoluta: Morsa só NOTICIA, nunca vende; lista sem nomes ou estreia sem data → modelo responde `PULAR` e o post é descartado.

Resultado: posts de lista/estreia só saem quando entregam os nomes/datas. Posts pulados não contam como falha — `main.py` tenta o próximo candidato (por isso `candidates_count = posts_per_run * 4`).

## Prioridade por categoria e cota de GTA (out/2026)

Análise de 200 posts (ago-out/2026), mediana de likes: DC 11 · Marvel 8 · anime 8 ·
GTA 6 · Star Wars 5 · outros games 5. Média engana (um post de 302 likes distorce);
usar mediana. Os "picos" de horário 05h/07h eram outliers, não mexer na agenda por eles.
- `_CATEGORY_TIER` em `content_generator.py` ordena os candidatos; o Groq só ordena
  dentro do tier. Repetir categoria no dia custa prioridade; `game_niche` só entra
  se faltar pauta. Antes, o Groq via só os 20 primeiros itens (feeds BR de games) e
  games viraram 47% dos posts.
- **Cota de GTA**: `main.py` checa no Instagram o que já saiu hoje (BRT); sem GTA no
  dia, `fetch_gta_news()` (feeds gerais sem teto + `GTA_RSS_FEEDS`) vai na frente da
  fila. Máximo 1 GTA por run.

## Agenda real, portão de slots e revisão noturna (out/2026)

- **Cron do GitHub atrasa ~5h** e o watchdog antigo tinha bug (hora "08"/"09" virava
  octal e disparava post extra). Resultado: 5 posts/dia, vários às 03h-05h BRT.
- **`src/slot_gate.py`** é a regra única: publica se slots vencidos hoje (11h, 16h,
  21h BRT, env `FEED_SLOTS_BRT`) > posts de feed de hoje, com 90 min de intervalo.
  Crons e watchdog são só gatilhos. Disparo manual publica na hora (`gate=false`).
- **Revisão noturna** (`src/daily_review.py`, workflow `daily-review.yml`, 22h BRT):
  grava `data/learned_weights.json` (categoria sobe/desce um degrau, n≥5, mediana
  ≥1,4× ou ≤0,6× a geral), `logs/day_brief.json` (orientação de amanhã) e o
  relatório em `data/daily_review/`. Desde 06/10/2026 o token tem
  `instagram_manage_insights`: nota = curtidas+comentários+salvos+compartilhamentos,
  e o relatório traz alcance (mediana de 179 contas por post de feed, <1% dos 26k). O `cmo_brain.run_daily_analysis` antigo não roda mais.
- **Reels**: só canal oficial (`_is_official`: ID conferido ou selo + nome de
  estúdio), crédito do canal sempre na legenda (`_with_credit`), legenda sempre
  nossa, nunca a descrição do YouTube.

## Hashtags, curadoria e dedup (jun/2026)

- **Hashtags**: `_cap_hashtags()` corta para no máximo 8 (modelo despejava 15-20). Aplicado em `generate_post` antes de retornar.
- **Curadoria anti-nichê**: `_categorize()` + `_rerank_for_diversity()` em `content_generator.py` rebaixam games nichê (MMORPG indie, sim de fábrica — 3-4 likes) para o fim e impedem 3 posts da mesma categoria em sequência. Franquia grande (GTA, VALORANT, Zelda…) basta para classificar como `game_big`.
- **Dedup no mesmo run**: `is_duplicate()` só checa o log histórico; duas notícias do mesmo evento de fontes/idiomas diferentes entram juntas (o log ainda não tem nenhuma) → publicavam em dobro (caso Leviatán). `main.py` agora mantém `run_keywords`/`run_urls` e barra o 2º via overlap de palavras-chave (threshold 2). O `select_best_news` também é instruído a nunca escolher a mesma notícia de 2 fontes.

## Tokens — validade

- **PAT local do `gh`** (`ghp_…`, usado para upload de Reels manuais via GitHub Releases): é **classic PAT com expiração**. Checar com `gh api -i /user | grep -i token-expiration`. Quando expirar: gerar novo em github.com/settings/tokens (escopos `repo` + `workflow`) e `gh auth login`. **Expira 2026-06-28.**
- **Auto-post diário no GitHub Actions** usa `secrets.GITHUB_TOKEN` (automático, renovado a cada run) — não expira, independente do PAT local.

## Infraestrutura técnica

### Arquivos importantes
- `src/main.py` — entry point principal
- `src/news_fetcher.py` — RSS feeds nerd/geek/pop
- `src/content_generator.py` — geração de captions com Claude Haiku
- `src/image_generator.py` — imagem 4:5 1080x1350 com logo (Pillow + Imgur)
- `src/publishers/instagram.py` — publicação via Graph API
- `src/posts_log.py` — **memória persistente de posts publicados**
- `src/metrics_analyzer.py` — análise de engajamento via Insights API
- `batch_catchup.py` — recuperar gap de posts sem duplicar
- `logs/posts_log.json` — banco de dados de todos os posts
- `.github/workflows/auto-post.yml` — 6x/dia no GitHub Actions (sem MacBook)
- `.env.secrets` — chaves locais (NUNCA commitar)

### Credenciais
- `ANTHROPIC_API_KEY` — Claude Haiku para geração de conteúdo
- `FB_ACCESS_TOKEN` — Page Access Token permanente (não expira) — atualizar GitHub Secret ao renovar
- `IG_USER_ID=17841405897887153`
- `FB_PAGE_ID=108393784135641`

### Token permanente
Page Access Token (expires_at=0 = permanente) derivado de:
1. User token curto → long-lived (60d): `GET /oauth/access_token?grant_type=fb_exchange_token`
2. Long-lived → page token permanente: `GET /me/accounts`
O page token não expira enquanto a senha não mudar.

### Permissões que FALTAM (a adicionar no app Meta)
- `instagram_manage_insights` — para buscar métricas via API (hoje: manual)
- `instagram_manage_comments` — para desabilitar likes via API após publicar
  - **Workaround atual**: `like_and_view_counts_disabled=true` no container de criação (pode não funcionar sem a permissão)
  - **Ação manual**: desabilitar likes nos posts pelo app do Instagram enquanto não temos a permissão

### Facebook
- Atualmente PAUSADO — app é Consumer type, sem `pages_manage_posts`
- Para ativar: criar novo app Business type no Meta Developer
  - Usar caso de uso "Manage everything on your Page"
  - Gerar System User token (nunca expira, independe do usuário)

### GitHub Actions — agenda atual (jun/2026, BRT)
Baseada nos dados reais de performance. Horários em BRT (cron em UTC = +3):
- **Feed (imagem)**: 10h, 18h, 21h — `POSTS_PER_RUN=1` → **3 posts/dia** (reduzido de 8 em 22/jun: 8 imagens/dia estavam estrangulando o alcance — análise mostrou 6 avg likes, algoritmo sufocado)
- **Carrossel**: 10h30 (eleva a manhã) + 18h30 (pico) → **2/dia**
- **Estreia Hoje**: 09h — só publica se algum filme/série estreia no dia
- Plataforma padrão: `instagram`
- Secret `FB_ACCESS_TOKEN` precisa ser atualizado via `gh secret set FB_ACCESS_TOKEN`

### Reel — fila: Mac abastece, GitHub publica (out/2026)
O YouTube bloqueia o IP do GitHub ("confirme que não é um robô"; testado em
06/10/2026 com yt-dlp atual, com e sem cookies — cookies expiram em semanas).
Então o download é local e a publicação é do CI. Tudo em `src/reel_queue.py`.
- **Fonte**: só uploads recentes (RSS do YouTube) dos canais em `OFFICIAL_CHANNELS`,
  conferidos por ID + inscritos. Só adicionar canal por ID: `@dcbrasil` (3 inscritos)
  e `@UniversalPicturesBr` são falsos. Nada de busca livre, nada de corte de cena.
- **Mac** (`run_reel_local.sh`, launchd `com.morsa.dailyreel`, de madrugada: 23h30, 1h30, 3h30 e 5h30,
  em baixa prioridade, a pedido do Tulio para não travar o Mac de dia;
  até 10 vídeos por fluxo por execução, 70s de pausa, para o YouTube não bloquear): `fill` baixa,
  converte para 9:16 (fundo desfocado + logo, máx. 179s; era 90s até 24/11/2026 e cortava trailer no meio), sobe na Release
  `reel-queue` e grava `data/reel_queue.json` até ter 7 pendentes. Com a fila
  cheia o Mac pode ficar dias desligado. yt-dlp SEM cookies (com cookies do Chrome
  o YouTube serve "only images"; foi o que zerou os reels de ago a out/2026) e
  sempre atualizado (`brew upgrade yt-dlp` no script: versão velha dá 403).
- **Dois fluxos, 1 reel/dia cada** (`STREAMS` em `reel_queue.py`):
  - `cenas`, 11h: cenas, clipes e bastidores de canais oficiais com legenda de
    pergunta ao fã (`HOOK_SYSTEM`). É o formato dos maiores reels da conta: os 8
    maiores (436 mil a 1,2 mi de alcance, 2025) eram cena/nostalgia/opinião, nenhum
    trailer. Plano em `data/reel_plan_cenas.json`, fila em `reel_queue_cenas.json`.
  - `main`, 13h: trailers. Ordem: fixo do dia (`scheduled_for`: Halloween, Natal,
    contagem GTA VI) → lançamento novo (`fill`) → acervo (`data/reel_plan.json`).
  - Horário: em 184 reels de nov/24 a out/25, 11h-13h deu 1,2x a mediana do mês;
    17h-19h, 0,6x. Feed estático foi para 9h/16h/21h para não colidir.
- **Português e vertical primeiro** (pedido do Tulio, 06/10/2026: reel em inglês
  com faixas desfocadas não serve). Fonte preferida: Shorts dos canais oficiais
  BRASILEIROS (aba /shorts; vertical nativo, dublado ou legendado na origem).
  Canal estrangeiro só entra com legenda OFICIAL em PT, queimada no vídeo com
  Pillow (o ffmpeg do Homebrew não tem drawtext/libass). Exceção: Rockstar, que
  não tem versão PT. Horizontal vira 9:16 com fundo desfocado só como último caso.
- **TikTok** (@morsadigital, 103 seguidores em 09/10/2026): `publishers/tiktok.py`
  publica via Zernio (ex-Late; app já auditado pelo TikTok, grátis até 2 contas,
  chave em `ZERNIO_API_KEY`). A API oficial não serve: app não auditado só posta
  privado e a auditoria recusa ferramenta de uso interno. Cada reel que sai no
  Instagram vai junto para o TikTok; sem a chave, é no-op.
- **Fila só do TikTok** (`STREAMS["tiktok"]`, plano `data/reel_plan_tiktok.json`, 300
  Shorts oficiais BR): `reel_queue.py tiktok` agenda na Zernio os horários livres
  em 8 horários por dia (`TIKTOK_SLOTS_BRT`, hora exata, sem cron do GitHub) e
  confere os que já saíram. Total no TikTok: 10/dia (2 do Instagram + 8 próprios),
  meta do Tulio por um mês a partir de 09/10/2026; depois ele entra com vídeos próprios. O arquivo na Release só é
  apagado depois de publicado, porque a Zernio busca o vídeo na hora de postar.
- **Alcance baixo: o que se sabe (estudo de 09/10/2026)**. Não há evidência de que a
  Meta penalize post via API ou legenda escrita por IA (Mosseri: agendar não muda
  alcance; rótulo de IA só vale para perfil de pessoa gerada por IA). O que existe é
  a regra de conteúdo original: conta que reposta sem transformar ("agregador")
  sai das recomendações; em abr/2026 passou a valer também para foto e carrossel.
  Recupera após 30 dias sem repost. Vale para trailer/Short repostado cru e para
  carrossel com foto de portal. A revisão noturna mostra o alcance de não
  seguidores (`fetch_reach_split`); o veredito está no app, em Configurações >
  Status da conta. Em 2025 os reels grandes eram cena + comentário próprio.
- **Teste A/B do texto na tela** (TikTok, desde 11/10/2026): em 10/10 as views do
  TikTok caíram de mediana 146 para 4 com reposts crus. Metade dos Shorts novos
  ganha uma pergunta nossa fixa no alto do vídeo (`_hook_text` via gpt-oss-120b,
  `_render_hook` com Pillow; campo `hook_text` no item). A revisão noturna compara
  em `_hook_ab`. Se o texto ganhar, estender às cenas do Instagram.
- **Stories automáticos** (`src/stories.py`, workflow `stories.yml`, desde 11/10/2026;
  o mesmo arquivo roda no ordem-sith-autoposter): cada post ou reel novo ganha um
  story: reel → teaser de 15s do próprio vídeo com selo discreto; post → a arte do
  post sobre preto. (A 1ª versão, um print do vídeo com texto por cima, o Tulio
  reprovou como "grotesca"; manter o desenho limpo e sem texto duplicado.)
  Máx. 3/dia, **um por período** (manhã 8h–12h, tarde 12h–18h, noite 18h–23h;
  `PERIODS`/`_period`, pedido e aprovado pelo Tulio em 11/10/2026), 2h30 de
  intervalo. Reel tem prioridade sobre estático. O vídeo do teaser sobe por upload
  direto à Meta (`_publish_video_story`), nunca por URL de release: o repo da Ordem
  Sith é privado e a Meta não alcança o link (erro 2207076). O workflow tem portão
  `--due` e só instala ffmpeg quando o story é de reel. A API não tem enquete,
  caixinha, link nem "compartilhar post": story interativo só à mão, pelo app.
- **Ajustes de 11/10/2026, vindos da rotina diária de análise (aprovados pelo Tulio):**
  GTA: `fetch_gta_news` põe jogabilidade na frente e assunto de empresa no fim
  (`_GTA_GAMEPLAY_RE`/`_GTA_CORPORATE_RE`), bloqueia vazamento com nudez, e a legenda
  de GTA abre pelo que muda no jogo e fecha com pergunta de opinião. "Rockstar" conta
  como GTA na cota (um post de GTA sem a sigla na 1ª linha gerava 2 no dia).
  Trailers (`_caption`, fluxo main): metade com linha 1 em primeira pessoa
  (`caption_style` "eu"/"padrao"); a revisão compara em `_trailer_ab`.
  TikTok: `reel_queue.py rehook` (na rotina noturna) aplica a pergunta na tela em metade
  dos vídeos já baixados, sem rebaixar do YouTube; a outra metade é controle.
  Revisão: quando o cron atrasa para a madrugada, revisa o dia anterior
  (`_review_day`); a orientação usa 7 dias e só posts com +20h (com 48h ela virava
  de lado toda noite).
- **Crons do GitHub disparam bem menos que o configurado** (medido em 11/10/2026: o
  watchdog de 15 min rodou 4 a 5 vezes por dia; 9h saiu 11h–12h). Solução, instalada
  em 11/10/2026 com o ok do Tulio: `tick_local.sh` via launchd `com.morsa.tick`
  (`~/Library/LaunchAgents/com.morsa.tick.plist`), a cada 10 min das 8h às 23h. Roda
  os portões localmente (feed, reel, story) dos DOIS repositórios e só dispara o
  workflow quando há algo devido; espera 40 min antes de repetir o mesmo disparo
  (`~/.morsa_tick`). ~45 MB por alguns segundos; log em `logs/tick.log`. Os crons do
  GitHub ficam como reserva para quando o Mac estiver desligado.
  Desligar: `launchctl bootout gui/$(id -u)/com.morsa.tick`.
- **Linha editorial: `src/editorial_guard.py`** (pedido do Tulio em 12/10/2026, depois de
  sair um post sobre vazamento de GTA 6 com personagem nua: "filtros anti disseminação
  de coisa idiota, crime e coisas que deixem os incels da internet felizes. O Morsa não
  é isso, e nem o Ordem"). Fora da página: nudez/sexo/sexualização, crime ou tragédia
  real, vazamento de material roubado, isca de ódio e guerra cultural, fofoca e
  humilhação de pessoa real, política, bobagem sem valor. Duas camadas: `hard_block`
  (lista de termos; título em `_is_blocked`, legenda em `_validate_caption`, reels em
  `lint_caption`) e `check` (juiz `gpt-oss-120b` com a política `POLICY`, chamado em
  `generate_post`). Juiz fora do ar = pauta recusada, de propósito. Arquivo idêntico
  no ordem-sith-autoposter. Não afrouxar; ao mexer na lista, testar com frases reais.
- **Repetição e registro de posts (13/10/2026):** o `logs/posts_log.json` foi zerado
  várias vezes porque o passo "Persistir log" fazia `git stash pop` e deixava marcador
  de conflito dentro do JSON; o fluxo seguinte não conseguia ler e recomeçava do zero.
  Sem memória, saiu pauta repetida (rádio a pé do GTA 6 em 11 e 12/10). Correções:
  `editorial_guard.same_story` compara cada pauta com as últimas 40 legendas lidas do
  próprio Instagram (juiz `gpt-oss`, barra se não responder); os workflows gravam com
  `rebase -X theirs` + `posts_log.py union` (nunca `stash`); `_load` recupera entradas
  de arquivo corrompido; `categories_posted_today` soma o registro ao Instagram, para
  post apagado continuar contando na cota de GTA. Registro reconstruído do histórico
  do git (166 entradas). O mesmo vale para o ordem-sith-autoposter.
- **Programa de apresentador fora dos reels e do TikTok (13/10/2026, pedido do Tulio):**
  Disney Talks, Gaveta (Marvel Brasil), entrevista, análise, "3 motivos", teorias,
  curiosidades. É o rosto de outra pessoa falando; a página quer cena, teaser e
  trailer. `reel_queue.is_talk_show` barra em `_add_item` (título e descrição);
  30 itens já baixados foram removidos e 3 agendamentos do TikTok cancelados.
- **13/10/2026, da rotina de análise (ok do Tulio):** DC e Marvel com pessoa no título
  (ator, diretor) sobem um degrau em `_tier` (`_FACE_RE`) e a legenda abre pelo nome.
  TikTok: os horários da manhã saíram; grade nova 13h30, 15h, 16h30, 17h15, 18h, 19h30,
  21h, 22h30 (+ os 2 reels do Instagram às 11h e 13h = 10/dia). Agendamento já feito
  se move com `PUT /posts/{id}` na Zernio (`scheduledFor` + `timezone`).
- **Bastidores, making of e dublagem (13/10/2026):** o Tulio apontou que engajam muito,
  principalmente em reel. `reel_queue.py backstage` (`find_backstage`, na rotina
  noturna) busca nos canais oficiais BR por "bastidores", "dublagem" e "making of",
  filtra por título (`_BACKSTAGE_RE`), duração (12 a 240s) e fora programa de
  apresentador, e põe no começo dos planos de cenas (2/3) e do TikTok (1/3) com
  `theme: bastidores`. Só busca quando há menos de 15 em estoque. No fluxo de cenas,
  `_pick_next` alterna: bastidores dia sim, dia não. Não confundir com Disney Talks
  (apresentador), que segue barrado.
- **Hashtags: no máximo 5** (14/10/2026). O Instagram limita a 5 desde dez/2025 e os posts do Morsa saíam com 8 (feed) e 6 (reels). `publishers.instagram.cap_hashtags` corta na barreira final de todo envio (e no TikTok, em `publishers.tiktok`); prompts pedem 3 a 5.
- **TikTok: notícia estática como post de FOTO (14/10/2026).** Os vídeos repostados
  aparecem no TikTok como "Não se qualifica para recomendação" (conteúdo não original:
  importado de outra fonte, com logotipo) e a mediana caiu de 154 views (09/10) para
  0 a 7. O TikTok passou a recomendar foto à conta. Cada notícia do feed agora vai
  também ao TikTok como carrossel de fotos (`publishers.tiktok.post_photos`, chamado
  no fim de `instagram.publish`; título = 1ª linha, legenda em `description`,
  `auto_add_music`). Desliga com `TIKTOK_PHOTOS=off`. Limite da Zernio: 15 fotos e
  15 vídeos por 24h, contados à parte. Não burlar a detecção de conteúdo não
  original (espelhar, mudar tom, cortar borda de vídeo de terceiros): perguntado em
  14/10, recusado; o caminho é conteúdo nosso (fotos, narração, vídeos do Tulio).
- **Acervo do feed no TikTok (14/10/2026, pedido do Tulio: "vai pra cima dos mil
  seguidores nerds"):** `src/tiktok_photos.py` põe as notícias estáticas publicadas no
  Instagram desde 29/05/2026 no TikTok como post de foto, 10 por dia (`PHOTO_SLOTS_BRT`,
  fora dos minutos dos vídeos), da mais antiga para a mais nova, até alcançar hoje
  (~467 posts, termina perto de 28/11/2026). `build` monta
  `data/tiktok_photo_backlog.json` (fora: linha editorial, data relativa como "hoje",
  repetido, e post fraco da fase de junho: promoção, preço, tecnologia, empresa,
  `_weak`); `schedule` roda na rotina noturna, agenda 2 dias à frente, baixa as
  imagens do Instagram (a URL expira) e sobe na Release `tiktok-fotos`;
  `clean_caption` tira travessão, markdown e emoji do começo. Com as 3 notícias do
  dia são 13 fotos por dia (limite da Zernio: 15). Metas seguintes: 1 mil seguidores
  (Marketplace), 10 mil e 100 mil views em 30 dias (Recompensas do Criador).
- **15/10/2026:** a Meta passou a recusar `like_and_view_counts_disabled` na criação do container (erro "(#3) Unknown method", HTTP 400): todo feed e reel falhou até ser retirado. `_post` agora registra o corpo do erro da Meta.
- **22/10/2026, da rotina de análise:** GTA em estático com detalhe técnico (gráfico,
  física, rosto) vai para o fim da fila (`_GTA_TECH_RE`); nostalgia e jogabilidade na
  frente. `fetch_tiktok` agora pagina (a 1ª página cobria só 4 dias e o teste do
  texto na tela parecia parado) e o relatório separa FOTO de VÍDEO: em 7 dias, fotos
  com mediana de 37 views e vídeos com 4. O "melhor horário" que a rotina via era o
  das fotos, então a grade dos vídeos não foi mexida. A orientação automática só
  pode citar categoria que a conta aponta acima/abaixo da mediana (n>=5), nas duas
  contas.
- **Vídeos repostados no TikTok PAUSADOS (22/10/2026, ok do Tulio):** mediana de 4 views
  contra 37 das fotos em 7 dias, e 105 → 106 seguidores em 8 dias. `TIKTOK_VIDEOS`
  (padrão off) desliga `schedule_tiktok` e o envio dos reels do Instagram ao TikTok;
  18 agendamentos cancelados. O TikTok fica só com fotos (notícias do dia + acervo).
  No mesmo dia, ok do Tulio: acervo de 10 para **3 por dia** (12h, 14h, 18h30; com as
  notícias, ~6 fotos), ordenado pelo engajamento que o post teve no Instagram
  (`tiktok_photos.py rank`, `ig_score`) e com notícia datada no fim (`_DATED_RE`). A
  revisão mostra comunidade (curtidas e comentários por post, % de engajamento) e
  seguidores do dia (`data/tiktok_followers.json`).
  Meta fixa das páginas (Tulio, 22/10): engajamento, visualização, seguidores e
  comunidade; toda mudança deve dizer qual desses números move.
- **Imgur não serve para o TikTok (22/10/2026):** a Zernio recebe do Imgur a imagem "conteúdo indisponível na sua região", e os 2 posts manuais da CCXP saíram assim. `post_photos` rehospeda na Release `tiktok-fotos` qualquer URL que não seja do GitHub; o workflow de feed ganhou `GH_TOKEN` para isso. Post publicado não pode ser apagado pela Zernio: só no app.
- **Facebook religado (23/10/2026, ok do Tulio):** o app ganhou `pages_manage_posts` e
  `pages_read_user_content` (caso de uso "Gerenciar tudo na sua Página"); o token
  permanente da página herdou as permissões. Cada estático do Instagram sai também
  como post de FOTO na Página (`instagram.post_to_facebook_page`, sem link, mesma
  legenda; desliga com `FACEBOOK_POSTS=off`). Reels não vão (vídeo nunca rendeu lá e
  repost de terceiros é derrubado). Histórico lido: Ordem Sith (13.994 seguidores)
  teve mediana de 102 interações em 2022 e morreu por falta de post (8 em 2024); foto
  37, vídeo 1; melhor hora 8h-9h e 15h. Morsa (254) nunca passou de mediana 1. A
  revisão noturna traz a seção Facebook (`_facebook_section`).
- **Carrossel de 5 ou 6 imagens no TikTok (23/10/2026, ok do Tulio):** `src/tiktok_slides.py`
  monta capa (arte do post) + até 3 slides com a notícia em partes + a pergunta da
  legenda em destaque + "segue o Morsa". Fundo = a própria arte desfocada; fonte
  Montserrat (OFL) em `assets/fonts`. Vale para notícia do dia e acervo, dentro de
  `publishers.tiktok.post_photos` (slides sobem na Release `tiktok-fotos` via
  `tiktok_photos.host_bytes`); se falhar, vai com as 2 imagens. Desliga com
  `TIKTOK_CAROUSEL=off`. Motivo: com 2 imagens eram 2-3 curtidas a cada 50 views;
  estudos apontam 5-6 imagens como ideal em conta pequena.
- **Carrossel de 5 ou 6 imagens também no Instagram (10/11/2026, ok do Tulio):** no TikTok o
  carrossel levou a mediana de 56 para 387 views e as curtidas de 2,1 para 7,3 por post.
  `instagram.publish` monta com `tiktok_slides.build` e sobe por `_upload_image`; se falhar,
  vai o de 2 slides. Desliga com `IG_CAROUSEL=off`. Comparar alcance, salvos e
  compartilhamentos por 2 semanas antes de levar para a Ordem.
- **Conta do GitHub (10/11/2026):** o `gh` deste Mac tem duas contas, a do Ado
  (adosilvaviana, ativa) e a do Tulio. Desde 27/10 a ativa era a do Ado e todo disparo
  da conferência e upload do acervo falhou (271 fotos). Os scripts (`tick_local.sh`,
  `run_reel_local.sh`, `night_boost.sh`) exportam `GH_TOKEN=$(gh auth token --user
  tuliogama)`. NUNCA trocar a conta ativa nem deslogar o Ado (pedido do Tulio).
- **Stories na revisão noturna** (desde 11/10/2026): `stories.py --insights` roda em toda
  conferência do workflow e guarda alcance, views, respostas, saídas e visitas ao perfil
  em `data/stories_log.json` (a Meta só responde com o story no ar e com 5+ espectadores).
  `daily_review._stories_section` monta a tabela das 24h e a mediana por período.
- **Auditoria** (`reel_queue.py audit`, roda no fim de `run_reel_local.sh`): confere
  os arquivos, gera a legenda dos próximos 6 dias e passa por `lint_caption` (regras
  fixas) e `judge_caption` (gpt-oss-120b aponta detalhe inventado). Legenda aprovada
  fica no item (`caption`) e é a que o CI publica. Calendário e legendas em
  `data/reel_report.md`.
- **Molde do prompt na legenda** (07/10/2026, post das 9h10 foi ao ar com
  "[HOOK, 1 a 2 linhas...]" e "[linha em branco]"): o modelo reserva copiou as
  instruções entre colchetes. Três barreiras em `content_generator.py` e
  `publishers/instagram.py`: `_strip_template_echo` limpa, `has_template_echo`
  descarta a resposta e tenta o próximo modelo, e `_clean_caption` cancela a
  publicação em qualquer caminho (feed, reel, estreia). Ao trocar de modelo,
  SEMPRE gerar e ler legendas reais antes de pôr em produção.
- **Cota da Groq**: 200 mil tokens/dia POR MODELO. Em 07/10/2026 a auditoria da
  madrugada gastou tudo do qwen (1.186 chamadas falhas) e quase derrubou o feed do
  dia. Hoje: auditoria limitada a 4 legendas por fluxo por execução, e
  `_call_groq_fallback` cai para gpt-oss-120b/20b no 429. Nunca rodar geração em
  massa de legenda.
- **CI** (`reel-queue.yml` + watchdog): `publish` olha os dois fluxos, 90 min de
  intervalo entre reels, legenda nossa (fatos = descrição oficial; vídeo com +60
  dias é relembrança) e crédito do canal. `premap` baixa o que faltar dos planos.
  Para acrescentar reels: pôr o ID no plano e rodar `premap` no Mac.
- **Vertical primeiro nos dois horários (19/11/2026, pedido do Tulio: "voltar a ter views e
  relevância").** Em 90 reels de 06/10 a 18/11: Short vertical em PT, mediana 228 views e
  todos os picos (6,5 mil The Last of Us, 2,9 mil Shrek, 2,1 mil Halloween); featurette de
  bastidores horizontal, 175 e nenhum acima de 500; trailer, 165, e em novembro nenhum
  passou de 150 (nem lançamento). Não seguidores caíram de 69% para 27% do alcance.
  Regras em `_pick_next`: fixo do dia → trailer novo só de `TRAILER_CATS` (DC, Marvel,
  Star Wars, GTA; `fill` só busca esses) → Short vertical (`_is_short`) → horizontal só
  se acabar o vertical. A fila das 13h recebeu 68 Shorts que estavam parados na fila do
  TikTok (vídeos pausados lá); no TikTok ficaram com `skip`. Item com `skip` fica na fila
  só para o premap não rebaixar. Legenda de Short no fluxo main usa `HOOK_SYSTEM`
  (pergunta na 1ª linha), decidido pelo `kind == "cena"`, não pelo fluxo.
- **Linha editorial também na escolha do vídeo (19/11/2026):** saiu às 13h de 18/11 o
  trailer do documentário da Suzane von Richthofen; o filtro só olhava a legenda.
  `_add_item` agora passa título + descrição pelo `editorial_guard.check`. Ficaram de fora
  da fila: Hazbin Hotel/Helluva Boss (palavrão, personagem sexualizado), bastidores de
  Ângela Diniz e Bateau Mouche, chamadas "hoje nos cinemas" vencidas.
- **Reel com alcance 1** (Shrek 2, Prime Video, 18/11/2026): sem aviso de direito autoral,
  apto a impulsionar, mas zero distribuição. Hipótese: o Instagram achou o mesmo vídeo no
  perfil oficial e mostrou o original. Se repetir com o mesmo canal, rever o canal.
- **Nomes oficiais no Brasil (24/11/2026, pedido do Tulio):** saíram "Doutor Demônio" (é Doutor
  Destino), "Avengers: Doomsday" (no Brasil, Vingadores: Doutor Destino) e "Captain America" no
  meio da legenda; o título da arte era gerado da manchete em inglês sem pedir português.
  `src/pt_names.py`: `PROMPT_RULE` (lista de nomes) vai nos prompts do feed, do trailer, das
  cenas e do título da arte; `fix_names` troca o que escapar em `_strip_ai_tells` e em
  `_clean_caption` (última barreira de todo envio). Hashtags não mudam. "Doom" sozinho (jogo
  DOOM), "Marvel's ..." (nome de jogo) e Wolverine, Deadpool, Gambit, Loki etc. ficam como estão.
  Ao achar nome errado novo, acrescentar em `_FIXES` (só se nunca for nome oficial aqui) ou na lista.
- **PLANO B EM VIGOR (24/11/2026, aprovado pelo Tulio).** Plano completo:
  https://claude.ai/artifact/QsRs1Q6SJgt2BXGUNatT84 (diagnóstico: 3.795 posts e 32 concorrentes;
  conta virou agregador e saiu das recomendações; não seguidores 69% → 27%).
  - Frente 1 aplicada: feed em 9h e 16h (`FEED_SLOTS_BRT`); trailers (fluxo main) parados até
    `REPOST_QUARANTINE_UNTIL` = 2026-12-25; reel só de seg a sex (`REEL_WEEKDAYS_ONLY`); o reel
    das 11h só sai com a pergunta escrita no vídeo (`ig_hook`, aplicada por `reel_queue.py brand`
    no Mac, que usa fonte do macOS); capa do carrossel em `image_generator._cover_art`; pauta
    Star Wars/Marvel/DC/cinema primeiro; cota diária de GTA desligada (`GTA_DAILY=on` religa).
  - Quadros, nesta ordem: Morsa Pergunta (reel 11h), Primeiro Olhar (carrossel quando sai imagem
    oficial, modelo do carrossel de Doutor Destino), Voz do Brasil (dublagem, vídeo do Tulio),
    Estreia da Semana (sexta). Depois Lado a Lado e Linha do Tempo.
  - Vídeos do Tulio na câmera: pautas nos eventos "🎬 Morsa: gravar..." da agenda dele; ele salva
    em ~/Documents/Morsa Digital/gravacoes/brutos/AAAA-MM-DD; Claude edita (projeto CapCut com
    faixas separadas + render), mostra prévia e agenda como item `kind: "proprio"` com
    `scheduled_for` na fila de cenas (sai sem crédito de canal e sem exigir `ig_hook`).
  - Mídia kit e contatos: ~/Documents/Morsa Digital/midia-kit/ (rascunhos no Gmail, nunca enviar).
  - Metas de 90 dias: 30 mil seguidores, 60% do alcance de não seguidores, 60 interações
    medianas por post. Revisar em 24/02/2027.
- **Teste do Cartão Morsa (01 a 12/12/2026, aprovado pelo Tulio em 29/11/2026).** Estudo:
  https://claude.ai/artifact/2Ljutwv6KBc7T19gnir4Zw (2025: 15,9 mi de views, os hits eram cena
  oficial + frase nossa num cartão de post, com 24,6 envios por mil de alcance; 2026: mediana 0).
  Reel das 11h de terça a sexta sai com o cartão (avatar, "Morsa Digital", selo, @ e a frase no
  alto, a cena inteira embaixo, o vídeo todo); segunda fica com a pergunta de 3 s (`brand`).
  `reel_queue.py cartao` (Mac, na rotina noturna, depois de `brand`) grava `cartao_text` e
  `asset_url_cartao`; `publish` escolhe a versão pelo dia (`CARTAO_DAYS`, padrão "1,2,3,4";
  "off" desliga) e grava `ig_format` no item. Frase: a das 2 primeiras semanas foi escrita
  pelo Claude e mostrada ao Tulio; depois, `_cartao_text` (Claude Haiku, reserva Groq; o nome
  da obra tem de estar no título). Trocar frase: editar `cartao_text` e apagar
  `asset_url_cartao`. A revisão noturna compara views, alcance e envios por mil em
  `_format_ab`. Decidir em 12/12: ganha quem tiver mais envios por mil de alcance.
  Frases das 2 semanas aprovadas pelo Tulio em 29/11/2026.
  **Resultado e segunda (15/12/2026, ok do Tulio: "Sim"):** o Cartão ganhou (2,7 envios por mil
  de alcance contra 0 da pergunta) e passa a sair também na segunda (`CARTAO_DAYS` padrão
  "0,1,2,3,4"). Com isso o reel de segunda também vai ao TikTok e ao YouTube Shorts.
  **Retenção (02/12/2026):** a Meta encerrou o caso 1158453696595200 dizendo que não há restrição
  nem sinalização; o freio é o começo do vídeo. Hits de 2025: 30% de pulo e 25 s assistidos;
  out-nov/2026: ~60% e 8 s (`reels_skip_rate`, `ig_reels_avg_watch_time`, no boletim). Todo
  cartão passa por revisão do começo antes da fila: `cartao_crop` (Short com barras, ex.
  Crunchyroll, vira cena em largura cheia) e `cartao_cut` [[ini, fim], ...] começa no momento
  forte, tira silêncio e o "assista já" do fim. Rimuru (03/12) e TLOU (04/12) refeitos assim,
  aprovados pelo Tulio. Upload por `gh release upload --clobber` pode dar 404 e deixar o asset
  travado: conferir o download (tamanho e md5) e, se preciso, apagar o asset e subir de novo.
- **TikTok e YouTube religados só com o que é nosso (29/11/2026, pedido do Tulio: "quero
  reativar lá").** Reel com Cartão Morsa ou vídeo próprio (`CROSSPOST_FORMATS`, padrão
  "cartao,proprio") sai também no TikTok (mesmo com `TIKTOK_VIDEOS` off) e no YouTube Shorts
  (`publishers/youtube.py`, via Zernio, `platformSpecificData` com título = `cartao_text`).
  O de segunda (pergunta de 3 s) fica só no Instagram. YouTube só publica quando o canal do
  Morsa estiver conectado na Zernio (conectado pelo Tulio em 29/11/2026, conta morsadigital).
  Instagram NÃO vai para a Zernio: segue direto pela Graph API (lá seria a 3ª conta, paga). Risco no YouTube: cena de
  estúdio costuma levar reivindicação do Content ID; se vier aviso de direitos autorais
  (strike), desligar com `CROSSPOST_FORMATS=proprio` nos secrets/env do workflow.
- **Acervo de 2025 no YouTube Shorts e no TikTok (29/11/2026, pedido do Tulio: "programa tudo
  lá, retroativo também, mais de um por dia, bora bombar o YouTube").** `src/zernio_retro.py`:
  os reels do Morsa de 2025 (formato cartão, 15,9 mi de views), do maior para o menor, em
  `data/zernio_retro.json`. Fora: linha editorial (`hard_block`) e legenda que venceu
  (`_DATED_RE`: estreia com data, nos cinemas, ingresso...). A Meta entrega em até 360p; o
  script amplia para 1080x1920 e sobe na Release `zernio-retro`. Horários (30/11/2026, 3 por
  dia): YouTube 12h30, 16h30 e 19h30; TikTok 14h, 17h30 e 20h30 (`SLOTS`). No TikTok a foto
  do acervo caiu para 1 por dia (12h) para não voltar ao excesso de out/2026. Revisão em
  07/12 pela tarefa agendada `revisar-volume-morsa` (regras: 3º horário <50% dos outros ou
  fadiga >50% volta para 2; nunca sobe para 4 sem o Tulio). 14 dias agendados à frente,
  completados na rotina da madrugada. Boletim de números às 9h e 21h: `src/numeros.py`
  (tarefa `numeros-morsa`), com quantos dias o acervo ainda dura. Revisão à mão em 30/11:
  muitas legendas de 2025 são hype de lançamento que já passou ("tá chegando", "primeiro
  trailer", Oscar, "acabou de ser confirmado") ou têm nome apagado; cancelados ou corrigidos
  via `PUT /posts/{id}` (a Zernio não aceita PATCH). Títulos do modelo erraram fato (Alan
  Cumming "como Doutor Destino"): conferir título a título antes de agendar lote novo. Sobrou
  acervo só até 14/12, mais La La Land no Natal (24/12). Título do Short pelo gpt-oss-120b a partir da legenda. Cancelar agendado:
  `DELETE /posts/{id}` na Zernio (ids no json).
  **Depois do acervo, reels nossos às 14h e 20h30 (15/12/2026, ok do Tulio: "Pode usar o
  sugerido"):** o acervo não é reabastecido. Quando não sobra vídeo dele para agendar,
  `reel_queue.py tiktok-nossos` (Mac, rotina noturna, depois do `zernio_retro.py schedule`)
  põe nesses dois horários um Short da fila do TikTok (`reel_queue_tiktok.json`) no formato
  Cartão Morsa, 2 dias à frente, só de segunda a sexta (`REEL_WEEKDAYS_ONLY`). Tema de data
  fora da semana (Halloween) não entra. Item agendado ganha `tiktok_format: "cartao"`; o
  `sync_tiktok` confere o status. Desliga com `TIKTOK_OURS=off`. Em 15/12 a fila tinha 120
  Shorts verticais aptos (~60 dias úteis a 2 por dia). Obs.: `data/zernio_retro.json` só
  é atualizado no Mac (a rotina noturna não o commita).
- **Reels de teste do Instagram (01/12/2026, ok do Tulio: "começa hoje... errar rápido e acertar
  rápido").** Diagnóstico de 01/12: saem ~11 seguidores/dia constante, entram ~5; em 28 dias só
  5,3 mil não seguidores viram a conta (90% das views são de seguidor). `src/trial_reels.py`
  publica o acervo de 2025 (Release `zernio-retro`) como reel de teste (`trial_params`,
  graduação MANUAL): vai só para não seguidor, não aparece no perfil (`is_shared_to_feed`
  false). Ordem: o que mais rendeu no TikTok/YouTube na semana, depois views de 2025. 2 por
  dia (`TRIAL_SLOTS`, 8h e 20h), chamado pelo `tick_local.sh`; estado em
  `data/trial_reels.json`, que o `_minutes_since_last_reel` usa para não contar teste no
  intervalo entre reels. Resultado no boletim (`numeros.py`) e em `trial_reels.py report`.
  Graduar (mandar para os seguidores) só à mão, no app, se o teste for muito bem.
- **CCXP26 ao vivo no TikTok e no YouTube (04/12/2026, pedido do Tulio: "a cada 1h30, verificar
  no meu Instagram o que foi postado... bem same time").** `src/ccxp_live.py`, via launchd
  `com.morsa.ccxplive` (`run_ccxp_live.sh`, a cada 90 min, se desliga sozinho em 07/12 6h; um
  `caffeinate` mantém o Mac acordado até lá).
  - **O que reposta:** os reels e stories em vídeo que o Tulio posta pelo app. Ficam de fora o reel
    da automação (o Cartão já cruza sozinho), o story igual a um reel (mesma duração) e o vídeo
    com música do Instagram (a Meta não libera o arquivo).
  - **Como sobe:** pela Release `ccxp26-ao-vivo`, com 12 min entre um envio e outro.
  - **Teto em 24 h corridas:** TikTok 13 (o limite da API é ~15/24h) e YouTube 15. No TikTok, story
    só entra se saiu no Instagram há menos de 3 h. Vídeo com mais de 179 s vai só para o TikTok.
  - **Falhas:** envio que falhou volta na rodada seguinte.
  - **Estado:** `data/ccxp_live.json`. Ver com `python3 src/ccxp_live.py status`.
  - **Acervo pausado:** o de 2025 fica parado de 04 a 06/12 (`zernio_retro.PAUSA`); os 18 envios
    cancelados voltaram para a fila.
  - **Reel das 11h:** reel manual depois das 11h trava o reel automático do dia (regra contra
    duplicado). Por isso o Cartão do Rimuru não saiu em 03/12.
  - **Checagem e prioridade:** a cada 30 min. O reel que mais bomba no Instagram (views por hora
    + 100 x envios) sai primeiro.
  - **Reserva:** `.github/workflows/ccxp-live.yml`, a cada 30 min. Só age se o Mac não roda há
    mais de 75 min (`mac_batida.txt`).
  - **Registro compartilhado:** fica como asset `ccxp_live.json` da Release, unido nos dois lados
    (`_juntar`). Não usa o git, para não conflitar com a fila.
- **Feed focado na CCXP26 (04 a 06/12/2026, pedido do Tulio: "colecionáveis, artistas,
  novidades, stands").**
  - **Busca:** `news_fetcher.fetch_ccxp_news` procura no Bing Notícias em RSS (traz o link real da
    matéria; o Google News esconde atrás de redirecionamento), em 7 buscas (`CCXP_QUERIES`), com
    matérias das últimas 30 h.
  - **Fora:** matéria de serviço (ingresso, como chegar, onde assistir, programação).
  - **Prioridade:** `main.py` põe até 8 pautas da CCXP na frente da fila, antes do GTA.
  - **Volume:** `slot_gate` abre 5 horários nesses dias (9h, 12h, 15h, 18h, 21h); cada horário faz
    uma busca nova.
  - **Fim:** desliga sozinho em 07/12 (`CCXP_ATE`), e o feed volta para 9h e 16h.
- `editorial.run_reel` e `data/trailer_backlog.json` são o fluxo antigo, sem uso.

---

## Checklist antes de qualquer publicação manual

- [ ] `source .env.secrets && export $(cat .env.secrets | grep -v '#' | xargs)`
- [ ] Verificar que não é duplicata (`posts_log.py`)
- [ ] Confirmar que a imagem foi gerada (não placeholder)
- [ ] Conferir que `like_and_view_counts_disabled=true` foi enviado
- [ ] Após publicar: checar o post no app do Instagram para desabilitar likes manualmente se necessário

---

## Self-improvement loop (mensal)

1. `python3 -m metrics_analyzer` → atualizar métricas
2. `performance_report()` → identificar top posts
3. Analisar padrões: qual fonte, qual tipo de hook, qual franquia
4. Atualizar seção "O que funciona" acima
5. Se necessário, ajustar prompts em `content_generator.py`
6. Checar feeds em `news_fetcher.py` — feeds mortos quebram silenciosamente
7. Monitorar concorrentes para novas tendências de formato
- **Rebranding "Morsa" (13/12/2026, decisão do Tulio):** o nome público é só "Morsa" e a cor
  oficial é a laranja da logo, #FC7B0C (medida em `assets/morsa_logo.png`). Texto visível e cor
  trocados no Cartão, no último slide do carrossel, nas artes de feed e reel. O @morsadigital e o
  nome de exibição do Instagram NÃO mudam (pedido do Tulio). Lançamento oficial no Natal, com o
  curta "Feliz Natal". Os prompts internos ainda dizem "Morsa Digital" (não aparece ao público).
- **Reels nativos na Página do Facebook, 5 por dia (14/12/2026, aprovado pelo Tulio: "quero que lá
  vire fonte de verba extra").** Bônus semanal da Meta: US$12 por 30 reels de 10 s ou mais + 10
  visualizações qualificadas em 1 deles. Perdemos 3 semanas: com repost do Instagram ficava em 1
  view qualificada; com 21 reels enviados direto à Página (10-11/12) foram 81, mas faltaram 4 reels.
  `src/fb_reels.py fill` (workflow `fb-reels.yml`, 22h15 e 10h15 BRT) agenda na Página 2 dias à
  frente, às 11h, 13h, 15h, 18h e 21h (`FB_REEL_SLOTS_BRT`), com `video_state=SCHEDULED`. Fontes:
  reel nosso da CCXP (Release `ccxp26-ao-vivo`, só reel, story não) → acervo de 2025
  (`zernio-retro`, legenda datada ou com nome apagado fica de fora) → Short oficial com legenda
  auditada, no máximo 1 por dia (repost de terceiro tira a Página da monetização). Prefere 45 a
  60 s (painel: 72% mais views). Log em `data/fb_reels_bonus.json`; confere a legenda contra os
  reels que já estão na Página. Desligar: variável do repositório `FB_REELS=off`.
  **Igual ao Ordem (14/12/2026, pedido do Tulio: "faz o mesmo pro facebook do Morsa"):** semana do
  bônus é domingo a sábado e, se os horários normais não fecham 30, `future_slots` abre extras
  (22h, 9h, 17h; até 3 por dia). Nova fonte `top`: reels do Morsa com 10 mil views ou mais no
  Instagram fora do acervo e da CCXP (`top-scan`, aos domingos, `data/fb_top.json`), do mais visto
  para o menos, em 2 dos 5 horários (15h e 21h); sobem por bytes (a Meta não busca a URL do
  Instagram: 403), só de 10 a 90 s (ffprobe), sem "Siga @morsadigital"; os mesmos filtros de
  legenda datada, nome apagado e já na Página. `medir` guarda as views de cada reel no registro.
  Plano visual: https://claude.ai/artifact/5jzA2UWhoLjm4dvzYZ3uPu. O acervo dura até ~26/12 a esse
  ritmo: depois disso precisa de vídeo novo nosso (Voz do Brasil, vídeos do Tulio e do Pedro).
- **Repasse sem repetir (24/12/2026, pedido do Tulio: "Resolve por favor"):** de 08 a 18/12 o
  `ccxp_live.py` repetiu 12 reels no TikTok e no YouTube, porque os vídeos publicados por script
  avulso (`post_shorts`, `post_pao`, fila com cruzamento) não estavam no `posts_log`. Agora ele
  compara a legenda com o que já saiu ou está agendado na Zernio (`_ja_saiu`), rede por rede, e
  espera 30 min depois do post no Instagram (`CCXP_CARENCIA_MIN`). Se a Zernio não responder, a
  rodada para sem mandar nada.
- **Teste de volume (31/12/2026 a 13/01/2027, ok do Tulio em 30/12):** no máximo 2 posts automáticos
  por dia no Instagram: 1 notícia às 16h e 1 reel às 18h (seg a sex), só se nenhum reel saiu no dia.
  Trailers (fluxo main) parados. Vídeo próprio, item com data do dia, releases e post manual seguem
  normais. Motivo: em dezembro foram ~5 posts por dia, saíam ~283 seguidores em 28 dias e entravam
  ~193. Regra em `slot_gate.em_teste_volume`; termina sozinho. Comparar saídas em 14/01/2027.
- **Cena das 11h só no YouTube (01/01/2027, ok do Tulio: "Sim, mantém a cena"):** o teste de volume
  segurava também o Short, que só saía junto com o reel. De 04/01 em diante, em dia útil,
  `reel_queue.publish_youtube` manda às 11h a próxima cena com Cartão só para o YouTube. Não publica no
  Instagram nem no TikTok e não marca `posted`: o item segue na fila, e o `youtube_id` evita o Short
  repetido quando o reel sair. Depois de 13/01 continua enquanto houver cena adiantada. Uma tentativa
  por dia; antes de mandar, confere na Zernio se a cena já está lá. Desligar: `YT_CENA=off`.
