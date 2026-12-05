# Loengo

Plataforma de jogos online para criadores angolanos: jogos **Web** (jogáveis no
browser e no launcher), **Desktop** (instaláveis via launcher) e **Mobile**
(encaminhamento para as lojas).

## Estado

| Fase | Conteúdo | Estado |
|---|---|---|
| 0 | Monorepo, infra, esqueletos, CI | ✅ |
| 1 | Auth, catálogo, jogar Web no browser, lojas Mobile, biblioteca, sessões | ✅ |
| 2 | Launcher Desktop: login com keychain, instalar/atualizar/verificar/lançar jogos, jogos Web em janela isolada | ✅ |
| 3 | Portal de criadores, uploads diretos para S3, worker com antivírus, revisão por admin | ✅ |
| 4a | Rate limiting, auditoria, builds web públicas só após aprovação (+ preview assinado), uploads retomáveis, métricas para criadores, logs com request id | ✅ |
| Deploy | Docker Compose de produção (Caddy + HTTPS automático, TLS on-demand por jogo), imagens, backups, workflow de release | ✅ |
| 4b | Auto-update do launcher com declaração assinada e canais estável/beta, canais beta de jogos, Job Objects (Windows), Sentry/OpenTelemetry opcionais | ✅ |
| Preços | Jogos grátis ou pagos (Kwanza), compra por Multicaixa Express (ProxyPay OPG), acesso protegido a jogos Web pagos | ✅ |

## Produção

Ver **[docs/deployment.md](docs/deployment.md)**: arquitetura, DNS, primeira instalação
(`infra/prod/scripts/init.sh` + `docker compose up -d --build`), launcher (workflow
`Release`), atualizações, backups e checklist de segurança.

## Estrutura

```
apps/
  api/        FastAPI + SQLAlchemy 2 + Alembic (Python, gerido com uv)
    app/modules/   auth · catalog · hub · library · commerce · sessions · builds · launcher · creator · admin
    app/worker/    processamento de uploads (fila em Postgres, ClamAV, publicação)
    scripts/       seed_dev · publish_web_build · publish_desktop_build · gen_signing_key · export_openapi
    samples/       jogo web (Kianda Catch) e build Linux de teste (Kalunga Quest)
  web/        React + Vite + react-router (catálogo, jogar, biblioteca, conta, portal /dev, revisão /admin)
  desktop/    Launcher Electron (electron-vite + electron-builder)
packages/
  core/       Domínio partilhado: manifesto de builds, caminhos seguros, deteção de SO, IPC
  api-client/ Cliente TS tipado, GERADO a partir do OpenAPI da API
  ui/         Baga System: tokens/CSS, layout de 3 colunas, cartões, badges e páginas partilhadas
              (hub, estúdios, comunidade) + abstração de runtime web/desktop
infra/
  prod/                compose de produção, Caddyfile, edge.Dockerfile, scripts (init, backup)
  docker-compose.yml   Postgres 18 · Redis 8 · SeaweedFS (S3) · Caddy (CDN de jogos) · ClamAV
  caddy/Caddyfile      <slug>.play.localhost:8080 → bucket loengo-play
  keys/                Chave Ed25519 de dev que assina manifestos (gerada, nunca versionada)
```

## Requisitos

- Node 24 (`.nvmrc`) com pnpm via corepack: `corepack enable pnpm`
- Python 3.13+ com [uv](https://docs.astral.sh/uv/)
- Docker

## Arranque

```bash
pnpm install
uv --directory apps/api sync

pnpm infra:up                                  # Postgres, Redis, SeaweedFS, Caddy
cp apps/api/.env.example apps/api/.env
pnpm api:migrate                               # alembic upgrade head
pnpm api:seed                                  # utilizador dev, 3 jogos, build web + build Linux assinada

pnpm dev:api        # http://localhost:8000  (docs em /docs)
pnpm dev:worker     # processa uploads de criadores (antivírus + publicação)
pnpm dev:preview    # http://preview.play.localhost:8081 — pré-visualização de builds web por aprovar
pnpm dev:web        # http://localhost:5173
pnpm dev:desktop    # launcher Electron
```

Login de desenvolvimento: `dev@loengo.local` / `loengo-dev-password`.

Jogos de exemplo:
- **Kianda Catch** (Web): jogável em `/play/kianda-catch`, servido em `http://kianda-catch.play.localhost:8080/<build_id>/`
- **Mulemba Run** (Mobile): links Google Play / App Store através de `/r/{release_id}` (são links de exemplo)
- **Kalunga Quest** (Desktop): build Linux de teste instalável pelo launcher (Windows: só requisitos)

## Portal de criadores (Fase 3)

Fluxo: **estúdio → jogo (rascunho) → plataformas → builds → submeter → revisão → publicado**.

| Passo | Como |
|---|---|
| Upload | O browser envia o `.zip` **diretamente** para o bucket privado `loengo-uploads` em partes de 16 MB (multipart S3, URLs pré-assinados pedidos por lote, nova tentativa por parte). A API nunca recebe os bytes. |
| Conclusão | A API conclui o multipart com as partes que o storage recebeu e confirma o tamanho declarado. Se não coincidir, o upload é rejeitado e apagado. |
| Worker | `pnpm dev:worker`. A fila é a própria tabela `build_uploads` (`FOR UPDATE SKIP LOCKED`), pelo que pode haver vários workers. Jobs de um worker que morreu são retomados após timeout; até 3 tentativas. |
| Antivírus | O zip inteiro passa pelo ClamAV (`clamd`, protocolo INSTREAM). Com malware, o upload é rejeitado com a assinatura detetada e não se publica nada. |
| Publicação | Usa a mesma validação que o CLI (caminhos, symlinks, zip bombs). Web → bucket público; desktop → bucket privado + manifesto assinado. A build fica **pendente de revisão** e inativa. |
| Revisão | `/admin/review`: aprovar/rejeitar jogos e builds, com nota visível para o criador. Builds web podem ser testadas antes da aprovação. |

Regras:
- Só o dono do estúdio vê e altera os seus recursos; os outros recebem 404.
- Metadados e plataformas só se editam em rascunho.
- Cada versão é única por plataforma.
- Uploads não concluídos expiram ao fim de 48 h.

Com `LOENGO_SCANNER=none` (dev sem ClamAV), as builds ficam com `scan_status=pending`, marcadas como "não verificado" na revisão.

## Produção: proteções da Fase 4a

| Tema | Como |
|---|---|
| Rate limiting | Janela fixa em Redis, partilhada entre instâncias. Login: 20/min por IP **e** 10/15 min por conta (contra password spraying com muitos IPs). Registo: 10/h por IP. Refresh: 60/min. Sessões e uploads também têm limite. Responde 429 com `Retry-After`. Se o Redis falhar, os pedidos passam (fail-open, com aviso no log). |
| Auditoria | Tabela `audit_events`, gravada na mesma transação da ação: registos, estúdios, jogos (criar, submeter, aprovar, rejeitar), uploads (concluir, cancelar, pronto, rejeitado pelo worker) e builds (aprovar, rejeitar, ativar). Inclui quem, quando, IP e contexto. Consulta em `GET /v1/admin/audit`. |
| Builds web por aprovar | Ficam no bucket **privado**; só a aprovação as copia para o CDN público. Criador e admin testam-nas no serviço `app.preview`: outra origem, sem rotas da API, com token HMAC de 1 h e acesso apenas aos ficheiros do inventário da build. |
| Uploads retomáveis | O browser guarda o upload em curso por ficheiro. Ao reenviar o mesmo ficheiro (mesmo depois de recarregar a página), pergunta à API que partes o storage já tem e envia só as que faltam. Uploads abandonados podem ser cancelados, o que liberta a versão. |
| Métricas | `GET /v1/dev/games/{id}/stats?days=30`: sessões, jogadores, tempo, clientes, bibliotecas, cliques para lojas e evolução diária. Só agregados, nunca dados pessoais dos jogadores. |
| Logs | `X-Request-ID` em todas as respostas (aceita o do proxy, se válido), log de acesso com duração e `LOENGO_LOG_FORMAT=json` para agregadores. |

## Interface: Baga System

Design system partilhado (`@loengo/ui`, `import "@loengo/ui/baga.css"`): tema escuro `#141418`/`#1A1A20`,
roxo `#9333EA`, ciano `#22D3EE`, dourado `#FBBF24`, verde `#10B981`, Inter (incluída no bundle, sem CDN,
compatível com a CSP `font-src 'self'`). Layout de 3 colunas: navegação (240px) · conteúdo · atividade.

- **Mesmo React na web e no launcher.** As páginas partilhadas pedem ações a um `LoengoRuntime`
  (`playWeb`, `install`, `launch`, jogos instalados, downloads). Na web, jogar abre `/play/<slug>`
  (iframe sandbox) e não há instalação; no launcher, tudo passa pelo IPC validado do processo main.
  O renderer só envia slugs/ids: URLs de download, caminhos e tokens nunca chegam à UI.
- **Navegação** por caminhos comuns (`/`, `/library`, `/studios`, `/games/<slug>`): react-router na
  web, histórico em memória no launcher (`LinkProvider`).
- **Badges**: `Instalado`, `SHA-256 Verificado` (todos os ficheiros conferidos contra o manifesto
  assinado na instalação), `Pronto para Web`, `Na Nuvem` (Desktop por instalar), `Lojas Mobile`, preço.
- **Hub** (`GET /v1/hub`): destaque da semana (mais jogado, ou o mais recente), "Em Alta" e feed de
  atividade. Só eventos públicos do catálogo e contagens agregadas: nenhum dado de jogadores.
  `GET /v1/studios` lista estúdios com jogos publicados; `GET /v1/games?studio=<slug>` filtra.
- **Página `/download`** (web): versões do launcher para Windows, macOS e Linux, com o sistema do visitante sugerido primeiro. Lê `GET /v1/launcher/downloads`, que o API tira do `downloads.json` publicado com os instaladores em cada release (`LOENGO_LAUNCHER_FEED_URL`: `https://github.com/mentaiportugal-eng/loengo-arcade/releases/latest/download/`).

## Tempo de jogo

Como numa consola, cada jogador vê quanto jogou: total, por jogo (sessões, última vez, "a jogar
agora") e por dia (`GET /v1/me/playtime?days=7&tz=Africa/Luanda`, privado). Página "Tempo de Jogo"
na web e no launcher, linha "Jogaste X" na página de cada jogo e horas no cartão de perfil.

- **Fonte única: `play_sessions`.** Conta qualquer jogo aberto (browser, janela do launcher, jogo
  instalado), esteja ou não na biblioteca, e não se perde ao remover/readicionar o jogo.
- **Sem tempos declarados pelo cliente:** a duração vem do servidor (início → fim, ou → último
  heartbeat se a sessão cair). Um crash não infla o tempo.
- **Resiliente:** se a rede falhar ou o PC suspender mais do que o timeout (180 s), o cliente abre
  uma sessão nova assim que volta e continua a contar; só o tempo offline fica de fora.
- Dias calculados no fuso do jogador (uma sessão que passa a meia-noite conta nos dois dias).

## Jogos grátis e pagos

| Tema | Como |
|---|---|
| Preço | `games.price_minor` em cêntimos de Kwanza (0 = grátis; pago: mín. 50 Kz). O criador define-o no portal enquanto o jogo está em rascunho. |
| Compra | `POST /v1/games/{id}/orders` com o número Multicaixa Express → o jogador confirma na app → a web/launcher consulta `GET /v1/orders/{id}`. Pago = entrada na biblioteca (`source=purchase`) e evento de auditoria `order.paid`. |
| Confirmação | O backend nunca confia no cliente nem no corpo do callback (não autenticado): cada callback e cada consulta perguntam o estado à ProxyPay com a chave da API e verificam o valor. Uma encomenda pendente por jogador e jogo; o id da encomenda é a `Idempotency-Key`. |
| Dados | Só se guarda o número mascarado (`9•••••789`). |
| Posse | Instalar (manifesto/downloads) exige o jogo na biblioteca; jogos pagos só lá entram por compra (402 `payment_required`). O dono do estúdio tem acesso sem pagar. |
| Web pagos | As builds ficam no bucket privado. `GET /v1/games/{slug}/play` dá a quem tem o jogo um URL assinado `https://<slug>.<PLAY_DOMAIN>/~p/<token>/…` (6 h, por jogador e build), servido pelo `app.preview` só com ficheiros do inventário. Mudar o preço move as builds entre os buckets. |
| Dev | `LOENGO_PAYMENTS_PROVIDER=simulated` (omissão fora de produção) imita o sandbox: `900000000` aceita após ~3 s, `900003000` recusa, `900002004` expira; qualquer outro número é recusado. |

## Publicar uma build Web (CLI de admin)

```bash
uv --directory apps/api run python -m scripts.publish_web_build \
  --game kianda-catch --version 1.1.0 path/para/build.zip   # ou um diretório
```

A build é validada (caminhos, symlinks, zip bombs, tamanhos), enviada para
`loengo-play/<slug>/<build_id>/` e ativada. Opções: `--entry`, `--no-activate`, `--coi`.

## Publicar uma build Desktop (CLI de admin)

```bash
uv --directory apps/api run python -m scripts.publish_desktop_build \
  --game kalunga-quest --version 1.1.0 --os linux --arch x86_64 \
  --exe bin/kalunga-quest --arg=--launcher path/para/build      # zip ou diretório
```

Os ficheiros vão para o bucket privado `loengo-builds`. O manifesto (ficheiros, tamanhos,
SHA-256, executável, argumentos) é assinado com Ed25519 e o launcher só instala manifestos
assinados por uma chave embutida no seu build.

A chave de dev é criada por `pnpm api:seed` (ou `uv run python -m scripts.gen_signing_key`).
A chave privada fica em `infra/keys/` e a pública em `apps/desktop/.env.local`; os dois
ficheiros são ignorados pelo git. Depois de gerar a chave, volta a fazer o build do launcher.

## Launcher Desktop (Fase 2)

| Função | Como |
|---|---|
| Sessão | Refresh token só no main process, cifrado pelo SO (`safeStorage`: DPAPI/Keychain/libsecret); a UI recebe só access tokens |
| Instalar | manifesto assinado → verificação (chave, jogo, SO, arquitetura, versão mínima do launcher) → downloads com retoma e SHA-256 num `utilityProcess` → `staging/` → rename atómico para `builds/<build_id>` |
| Atualizar | Ficheiros com o mesmo hash são reutilizados (hardlink, reverificados); só o resto é descarregado |
| Verificar | Hash de todos os ficheiros; repara apenas os corrompidos/em falta |
| Lançar | Executável e argumentos vêm do manifesto assinado; `realpath` dentro da build; ambiente sem `ELECTRON_*`/`NODE_OPTIONS`; stdout/stderr em `logs/<game_id>/` |
| Fechar | `SIGTERM` ao process group (Windows: `taskkill /T`), `SIGKILL` após 5 s |
| Jogos Web | Janela própria, sem preload, partição por jogo, só fullscreen/pointer lock, navegação limitada à origem do jogo |

Dados por utilizador (sem admin): `<userData>/installs.json`, `games/<game_id>/{staging,builds}/`, `logs/`.

Para correr o launcher fora do terminal integrado (por exemplo, a partir de ferramentas baseadas
em Electron), garantir que `ELECTRON_RUN_AS_NODE` não está definido: em dev não há fuses que o
bloqueiem. Nas builds empacotadas, a fuse `RunAsNode` desativa-o.

## API

| Método | Caminho | Notas |
|---|---|---|
| POST | `/v1/auth/register` · `/login` · `/refresh` · `/logout` | `client: "web"` → refresh em cookie httpOnly; `"desktop"` → no corpo |
| GET | `/v1/me` | Bearer |
| GET | `/v1/games?q=&platform=&limit=&offset=` | só jogos publicados |
| GET | `/v1/games/{slug}` | releases por plataforma (união discriminada por `platform`) |
| GET | `/r/{release_id}` | regista o clique e redireciona (302) para a loja |
| GET/PUT/DELETE | `/v1/library[/{game_id}]` | Bearer |
| POST | `/v1/sessions` · `/{id}/heartbeat` · `/{id}/end` | o id da sessão é a capability; sessões sem heartbeat fecham por timeout |
| GET | `/v1/releases/{id}/manifest` | launcher; Bearer + jogo na biblioteca; manifesto assinado |
| POST | `/v1/builds/{id}/download-urls` | launcher; URLs pré-assinados (1 h) só para caminhos do manifesto |
| * | `/v1/dev/…` | portal de criadores: estúdios, jogos, releases, uploads (`/uploads/{id}/parts`, `/complete`), ativar builds |
| GET/POST | `/v1/admin/review` · `/v1/admin/{games,builds}/{id}/review` | só `role=admin` |

## Segurança (resumo)

**Auth**
- Passwords com argon2id e tempo de resposta igual para emails inexistentes.
- Access JWT de 15 min, só em memória no cliente.
- Refresh tokens opacos, guardados como hash, rodados a cada uso.
- Reutilizar um token já rodado revoga todos os tokens do utilizador, com tolerância de 10 s para pedidos concorrentes.

**Jogos Web**
- Domínio separado e um subdomínio por jogo.
- iframe `sandbox="allow-scripts allow-same-origin allow-pointer-lock allow-orientation-lock"`.
- `frame-ancestors` limitado à plataforma e ao launcher.
- Bucket com leitura anónima apenas; não é possível listar nem escrever.

**Uploads**
- Validação de caminhos partilhada (`packages/core/src/paths.ts` ↔ `apps/api/app/core/paths.py`, com os mesmos casos de teste).
- Rejeição de symlinks, entradas cifradas e zip bombs.
- O tamanho real é verificado em streaming.

**Launcher**
- Ver `apps/desktop/src/main/security.ts`.

## Qualidade

```bash
pnpm lint && pnpm typecheck && pnpm test && pnpm build   # TypeScript
pnpm api:lint && pnpm api:test                            # Python
```

Os testes da API que precisam de base de dados correm quando `LOENGO_TEST_DATABASE_URL`
está definido (`pnpm api:test` usa a BD `loengo_test` do docker-compose).

## Fluxo de contrato API → TypeScript

1. Alterar rotas/schemas em `apps/api`.
2. `pnpm gen:api` → atualiza `packages/api-client/openapi.json` e `src/schema.d.ts`.
3. Fazer commit dos dois. O teste `test_openapi.py` falha se o snapshot estiver desatualizado.

## Empacotar o launcher

```bash
pnpm --filter @loengo/desktop package     # instaladores em apps/desktop/release/
```
