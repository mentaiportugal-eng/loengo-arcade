# AnharaArcade

Plataforma de jogos online para criadores angolanos: jogos **Web** (jogáveis no
browser e no launcher), **Desktop** (instaláveis via launcher) e **Mobile**
(encaminhamento para as lojas).

## Estado

| Fase | Conteúdo | Estado |
|---|---|---|
| 0 | Monorepo, infra, esqueletos, CI | ✅ |
| 1 | Auth, catálogo, jogar Web no browser, lojas Mobile, biblioteca, sessões | ✅ |
| 2 | Launcher Desktop: login com keychain, instalar/atualizar/verificar/lançar jogos, jogos Web em janela isolada | ✅ |
| 3 | Portal de criadores, worker, antivírus, revisão | — |

## Estrutura

```
apps/
  api/        FastAPI + SQLAlchemy 2 + Alembic (Python, gerido com uv)
    app/modules/   auth · catalog · library · sessions · builds
    scripts/       seed_dev · publish_web_build · publish_desktop_build · gen_signing_key · export_openapi
    samples/       jogo web (Kianda Catch) e build Linux de teste (Kalunga Quest)
  web/        React + Vite + react-router (catálogo, detalhe, jogar, biblioteca, conta)
  desktop/    Launcher Electron (electron-vite + electron-builder)
packages/
  core/       Domínio partilhado: manifesto de builds, caminhos seguros, deteção de SO, IPC
  api-client/ Cliente TS tipado, GERADO a partir do OpenAPI da API
  ui/         Componentes React partilhados entre web e desktop
infra/
  docker-compose.yml   Postgres 18 · Redis 8 · SeaweedFS (S3) · Caddy (CDN de jogos)
  caddy/Caddyfile      <slug>.play.localhost:8080 → bucket anhara-play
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
pnpm dev:web        # http://localhost:5173
pnpm dev:desktop    # launcher Electron
```

Login de desenvolvimento: `dev@anhara.local` / `anhara-dev-password`.

Jogos de exemplo:
- **Kianda Catch** (Web): jogável em `/play/kianda-catch`, servido em `http://kianda-catch.play.localhost:8080/<build_id>/`
- **Mulemba Run** (Mobile): links Google Play / App Store através de `/r/{release_id}` (são links de exemplo)
- **Kalunga Quest** (Desktop): build Linux de teste instalável pelo launcher (Windows: só requisitos)

## Publicar uma build Web

```bash
uv --directory apps/api run python -m scripts.publish_web_build \
  --game kianda-catch --version 1.1.0 path/para/build.zip   # ou um diretório
```

A build é validada (caminhos, symlinks, zip bombs, tamanhos), enviada para
`anhara-play/<slug>/<build_id>/` e ativada. Opções: `--entry`, `--no-activate`, `--coi`.

## Publicar uma build Desktop

```bash
uv --directory apps/api run python -m scripts.publish_desktop_build \
  --game kalunga-quest --version 1.1.0 --os linux --arch x86_64 \
  --exe bin/kalunga-quest --arg=--launcher path/para/build      # zip ou diretório
```

Os ficheiros vão para o bucket privado `anhara-builds`. O manifesto (ficheiros, tamanhos,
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

Os testes da API que precisam de base de dados correm quando `ANHARA_TEST_DATABASE_URL`
está definido (`pnpm api:test` usa a BD `anhara_test` do docker-compose).

## Fluxo de contrato API → TypeScript

1. Alterar rotas/schemas em `apps/api`.
2. `pnpm gen:api` → atualiza `packages/api-client/openapi.json` e `src/schema.d.ts`.
3. Fazer commit dos dois. O teste `test_openapi.py` falha se o snapshot estiver desatualizado.

## Empacotar o launcher

```bash
pnpm --filter @anhara/desktop package     # instaladores em apps/desktop/release/
```
