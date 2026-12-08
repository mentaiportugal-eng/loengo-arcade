# Deployment em produção

Guia para pôr a Loengo a correr num servidor próprio com Docker Compose. Tudo o que é
preciso está em `infra/prod/`.

## Arquitetura

```
                       Internet (80/443)
                              │
                    ┌─────────▼─────────┐
                    │  edge (Caddy)     │  HTTPS automático (Let's Encrypt)
                    │  + app web        │
                    └─┬───┬───┬───┬───┬─┘
       WEB_DOMAIN ────┘   │   │   │   └──── *.PLAY_DOMAIN (jogos, certificado on-demand)
       API_DOMAIN ────────┘   │   └──────── PREVIEW_DOMAIN (builds por aprovar)
       STORAGE_DOMAIN ────────┘
                              │ rede interna (sem portas expostas)
   ┌─────────┬─────────┬──────┴───┬──────────┬─────────┐
   │ api     │ worker  │ preview  │ seaweedfs│ clamav  │ redis
   └────┬────┴────┬────┴────┬─────┴──────────┴─────────┘
        └─────────┴─────────┴──── Firestore (Google Cloud, fora do servidor)
   (api, worker e preview usam a mesma imagem)
```

| Serviço | Função |
|---|---|
| `edge` | Caddy: HTTPS, app web estática, proxy para API, storage, preview e jogos |
| `api` | FastAPI (`--workers` configurável) |
| `worker` | Processa uploads de criadores: antivírus, validação, publicação |
| `preview` | Pré-visualização de builds web por aprovar (origem isolada, sem rotas da API) |
| `redis` · `seaweedfs` · `clamav` | Rate limiting, ficheiros, antivírus |
| Firestore (Firebase) | Dados (contas, catálogo, bibliotecas, sessões, compras); ver [Firestore](#firestore-base-de-dados) |

## Requisitos

- Servidor Linux com Docker Engine 24+ e o plugin Compose v2.
- **4 GB de RAM** no mínimo (o ClamAV usa ~1–1,5 GB) e disco para builds dos jogos e backups.
- Portas 80 e 443 abertas (443 também em UDP, para HTTP/3).
- Dois domínios registáveis diferentes:
  - um para a plataforma, ex.: `loengo.ao`;
  - outro para os jogos, ex.: `loengo-jogos.ao`.

  Os jogos têm de ficar noutro *site*: assim o código de um jogo nunca partilha cookies nem
  storage com a plataforma.

### DNS

Todos os registos apontam (A/AAAA) para o IP do servidor:

| Registo | Exemplo | Uso |
|---|---|---|
| `WEB_DOMAIN` | `loengo.ao` | app web (com a web na Vercel, aponta para a Vercel e não para o servidor) |
| `API_DOMAIN` | `api.loengo.ao` | API |
| `STORAGE_DOMAIN` | `storage.loengo.ao` | uploads/downloads por URLs pré-assinados |
| `*.PLAY_DOMAIN` (wildcard) | `*.play.loengo-jogos.ao` | um subdomínio por jogo |
| `PREVIEW_DOMAIN` | `preview.loengo-jogos.ao` | pré-visualização |

> `PREVIEW_DOMAIN` tem de ficar **fora** de `*.PLAY_DOMAIN`. O Caddy não emite certificado
> próprio para um nome que o wildcard on-demand já cobre.

## Primeira instalação

```bash
git clone <repositório> loengo && cd loengo/infra/prod

./scripts/init.sh        # cria .env (segredos aleatórios), chave de assinatura e config do storage
nano .env                # domínios, ACME_EMAIL e o Firebase (ver "Firestore" abaixo)

docker compose up -d --build
docker compose ps        # o clamav demora alguns minutos no primeiro arranque (assinaturas)

# Primeiro administrador (a palavra-passe é pedida no terminal):
docker compose run --rm api python -m scripts.create_admin --email ops@loengo.ao --name "Ops"
```

O `init.sh`:
- é idempotente: nunca substitui um `.env` ou uma chave que já existam;
- imprime a **chave pública** de assinatura, que vai ser precisa para o launcher.

### Guardar num cofre (fora do servidor)

| Ficheiro | Porquê |
|---|---|
| `infra/prod/secrets/manifest-signing.pem` | Sem ela não se publicam builds desktop que os launchers já instalados aceitem. |
| `infra/prod/.env` | Conta de serviço do Firebase, palavras-passe do storage e o segredo JWT. |

## Firestore (base de dados)

Os dados da plataforma estão no Firestore (modo nativo). A API acede-lhe com uma conta de
serviço; os clientes (web, launcher) nunca falam com o Firestore diretamente, e as regras
(`firestore.rules`) recusam todo o acesso que não venha da API.

1. Em <https://console.firebase.google.com>: **Adicionar projeto** (o plano Spark, grátis,
   chega para começar; não pede cartão).
2. **Firestore Database → Criar base de dados**, modo de produção. A localização não se pode
   mudar depois: `africa-south1` (Joanesburgo) é a mais próxima de Angola.
3. Regras e índices compostos (a partir da raiz do repositório):

   ```bash
   npx firebase-tools login
   npx firebase-tools deploy --only firestore --project <id-do-projeto>
   ```

   Sem os índices de `firestore.indexes.json`, algumas consultas falham em produção com
   `FAILED_PRECONDITION` (o emulador não os exige). Ao acrescentar uma consulta com igualdade
   num campo e ordem/intervalo noutro, acrescentar o índice lá.
4. Credenciais da API. `FIREBASE_PROJECT_ID` é o id do projeto.
   - **Na Vercel, sem chaves** (organizações Google Cloud novas proíbem chaves de contas de
     serviço): ver [Credenciais sem chaves](#credenciais-sem-chaves-vercel--google-cloud).
   - **No servidor próprio:** **Definições do projeto → Contas de serviço → Gerar nova chave
     privada**. O JSON é um segredo e vai para `FIREBASE_SERVICE_ACCOUNT` em
     `infra/prod/.env`, numa só linha.

Unicidade (emails, slugs, uma compra pendente por jogo…) é garantida pela coleção `_unique`:
cada chave única ocupa um documento criado na mesma escrita atómica do documento que a usa.

**Backups:** as exportações geridas (`gcloud firestore export`) e os backups agendados exigem
o plano Blaze. No plano Spark não há backup automático dos dados.

**Desenvolvimento:** `pnpm infra:up` arranca o emulador do Firestore (porta 8085, dados só em
memória) e `LOENGO_FIRESTORE_EMULATOR_HOST=localhost:8085` liga a API a ele. Os testes usam o
mesmo emulador (`pnpm api:test`).

## API na Vercel

A API também corre como função da Vercel (projeto com **Root Directory** `apps/api`; a
configuração está em `apps/api/vercel.json`). O worker de uploads, o antivírus e o storage S3
não correm na Vercel: sem eles, os uploads de builds pelos criadores ficam indisponíveis.

| Variável | Valor |
|---|---|
| `LOENGO_ENV` | `prod` |
| `LOENGO_JWT_SECRET` | segredo forte (sensível) |
| `FIREBASE_PROJECT_ID` | id do projeto Firebase |
| `GCP_WORKLOAD_IDENTITY_PROVIDER` · `GCP_SERVICE_ACCOUNT` | ver [Credenciais sem chaves](#credenciais-sem-chaves-vercel--google-cloud) |
| `CRON_SECRET` | segredo (sensível); a Vercel envia-o ao cron das sessões abandonadas |
| `LOENGO_SESSION_REAPER_ENABLED` | `false` (o cron `/internal/cron/reap-sessions` faz esse trabalho) |
| `LOENGO_RATE_LIMIT_BACKEND` | `memory` (sem Redis) |
| `LOENGO_CLIENT_IP_HEADER` | `x-real-ip` |
| `LOENGO_CORS_ORIGINS` · `LOENGO_PUBLIC_API_URL` | origem da app web |

### Credenciais sem chaves (Vercel → Google Cloud)

Em cada pedido a Vercel dá à função um token OIDC de curta duração; a Google troca-o por um
token de acesso da conta de serviço do Firebase (Workload Identity Federation). Não há
segredos guardados. Na consola Google Cloud do projeto:

1. **APIs e serviços → Ativar**: *IAM Service Account Credentials API* e *Security Token
   Service API*.
2. **IAM e administrador → Federação de identidade da carga de trabalho → Criar pool**
   (id `vercel`) com um fornecedor **OpenID Connect** (id `vercel`):
   - Emissor: `https://oidc.vercel.com/<slug-da-equipa-vercel>`
   - Públicos permitidos: `https://vercel.com/<slug-da-equipa-vercel>`
   - Mapeamento: `google.subject` = `assertion.sub`
   - Condição: `assertion.sub == "owner:<slug>:project:loengo-api:environment:production"`
3. No pool: **Conceder acesso → Representação de conta de serviço**, conta
   `firebase-adminsdk-…@<projeto>.iam.gserviceaccount.com`, só para o `subject` acima.
4. Na Vercel (`loengo-api`): `GCP_WORKLOAD_IDENTITY_PROVIDER` =
   `projects/<número-do-projeto>/locations/global/workloadIdentityPools/vercel/providers/vercel`
   e `GCP_SERVICE_ACCOUNT` = o email da conta de serviço.

Domínios (DNS na Cloudflare, só DNS — sem o proxy laranja — para a Vercel emitir os certificados):
`loengo.app` → `loengo-web` (`www.loengo.app` redireciona para lá) e `api.loengo.app` → `loengo-api`.
Os endereços `*.vercel.app` continuam ativos (os launchers já instalados usam-nos).
A app web reencaminha `/v1/*` para a API (`apps/web/vercel.json`), por isso o cookie de sessão
fica na mesma origem.

## Login com Google

O botão "Continuar com Google" (modal de entrar/criar conta) usa o Google Identity Services:
a Google entrega ao browser um ID token, e a API (`POST /v1/auth/google`) valida-o (assinatura,
emissor, audiência = o nosso client id, validade) e devolve uma sessão Loengo normal.

- Primeira vez: cria uma conta sem palavra-passe. Se já existir uma conta com o mesmo email
  (verificado pela Google), fica ligada a essa conta; a palavra-passe continua a funcionar.
- A ligação é pelo identificador da conta Google (`sub`), não pelo email.

Configuração (uma vez, na Google Cloud do projeto `loengo-prod`):

1. **Google Auth Platform → Branding**: nome da app "Loengo", email de suporte; público
   **Externo**. Em **Público**, publicar a app (com os escopos básicos não precisa de revisão).
2. **Google Auth Platform → Clientes → Criar cliente**, tipo **Aplicação Web**. Em
   **Origens JavaScript autorizadas**: `https://loengo.app`, `https://www.loengo.app` e
   `https://loengo-web.vercel.app`, e para desenvolvimento `http://localhost` e `http://localhost:5173`.
   Não precisa de URIs de redirecionamento nem do segredo do cliente.
3. O **ID do cliente** (`…apps.googleusercontent.com`, público) vai para:
   - API (`loengo-api`): `GOOGLE_CLIENT_ID`;
   - Web (`loengo-web`): `VITE_GOOGLE_CLIENT_ID` (lido no build: fazer redeploy).
   - Servidor próprio: `GOOGLE_CLIENT_ID` no `infra/prod/.env` (serve aos dois).

Sem o ID do cliente, o botão não aparece e o endpoint responde 404. A CSP da web já permite
`https://accounts.google.com/gsi/` e estilos inline (`style-src 'unsafe-inline'`): o botão da Google
insere os seus próprios estilos. Os scripts continuam restritos a `'self'` e ao script da Google.

## SEO

- **Por página** (`apps/web/src/seo.ts`): título, descrição, URL canónico, Open Graph e, nas
  páginas de jogos, dados estruturados `VideoGame` (preço, plataformas, avaliação). As páginas
  de conta, de jogo em curso, do portal de criadores e de admin têm `noindex`.
- **`robots.txt`** (`apps/web/public`): bloqueia as páginas privadas e aponta para o sitemap.
- **Sitemap**: `/sitemap.xml` é servido pela API (`/v1/seo/sitemap.xml`): páginas públicas e
  todos os jogos publicados, sempre atualizado.
- **Pré-visualizações de links**: os robôs do WhatsApp, Facebook, X, LinkedIn, Telegram,
  Discord e Slack não correm JavaScript. Em `/games/{slug}` são encaminhados (pelo User-Agent,
  em `apps/web/vercel.json` e no Caddy) para `/v1/seo/games/{slug}`, com o título, a descrição e
  a capa do jogo. O Google e os browsers recebem sempre a app normal.

Configuração:

- API: `LOENGO_PUBLIC_WEB_URL` = o endereço público da web (na Vercel,
  `https://loengo.app`; no servidor próprio vem de `WEB_DOMAIN`).
- Web (opcional): `VITE_SITE_URL` fixa a origem canónica (ex.: `https://loengo.app`). Sem ela,
  usa a origem onde a página abriu.
- Com domínio próprio: atualizar o `Sitemap:` do `robots.txt`, o `og:image` do `index.html` e
  as rewrites da API no `vercel.json`.
- Google Search Console: adicionar a propriedade do site e submeter `/sitemap.xml`.


A app web pode ser servida pela Vercel em vez do Caddy (o API, o worker e o resto continuam
no servidor). A configuração está em `apps/web/vercel.json`: build do workspace pnpm, rotas da
app para o `index.html`, cache longa em `/assets` e os mesmos cabeçalhos de segurança do Caddy.

1. Na Vercel: **Add New → Project** e importar `mentaiportugal-eng/loengo-arcade`.
2. **Root Directory**: `apps/web` (o framework fica "Vite"; os comandos vêm do `vercel.json`).
3. **Environment Variables** (Production e Preview):
   - `VITE_API_URL` = `https://api.loengo.ao`
   - `ENABLE_EXPERIMENTAL_COREPACK` = `1` (o projeto usa pnpm 12, fixado em `packageManager`)
   - opcionais: `VITE_SENTRY_DSN`, `VITE_APP_VERSION`
4. **Domains**: adicionar `loengo.ao`. Tem de ser um domínio do Loengo e não `*.vercel.app`:
   o cookie de sessão é `SameSite=Strict` e só chega ao API (`api.loengo.ao`) a partir do
   mesmo site. Nos deploys de preview (`*.vercel.app`) a navegação funciona, mas o login não.
5. No servidor, `WEB_HOSTING=vercel` no `infra/prod/.env` (já é o valor do `.env.example`): o
   Caddy deixa de servir `WEB_DOMAIN` e não pede certificado para ele. O CORS do API já aceita
   `https://${WEB_DOMAIN}`.

A CSP do `vercel.json` tem os domínios de produção escritos à mão (`api.loengo.ao`,
`storage.loengo.ao`, `*.play.loengo-jogos.ao`): se mudarem, atualizar também lá.

## Launcher Desktop

Os instaladores são gerados pelo workflow `Release` ao publicar uma tag `vX.Y.Z`.

1. Em *Settings → Secrets and variables → Actions → Variables*, define:
   - `LOENGO_API_URL` = `https://api.loengo.ao`
   - `TRUSTED_MANIFEST_KEYS` = o JSON impresso pelo `init.sh`, ex.: `{"prod-1":"…"}`
2. Opcional, mas recomendado (sem isto o Windows SmartScreen e o macOS Gatekeeper avisam):
   - `CSC_LINK` e `CSC_KEY_PASSWORD`: certificado de assinatura de código;
   - `APPLE_ID`, `APPLE_APP_SPECIFIC_PASSWORD` e `APPLE_TEAM_ID`: notarização no macOS.
3. Publica a tag com `git tag v0.1.0 && git push --tags`. O workflow:
   - publica a imagem da API no GHCR;
   - cria um Release em **rascunho** com os instaladores, para rever antes de publicar.

O launcher só aceita manifestos assinados pelas chaves embutidas no seu build. A chave de
desenvolvimento nunca entra num build de release.

### Atualizações automáticas do launcher

O launcher procura atualizações no GitHub Releases do repositório ao arrancar e de 4 em 4 horas,
descarrega em segundo plano e instala ao fechar (ou com "Reiniciar e atualizar").

Além do sha512 do `latest.yml` (que vem do mesmo sítio que o instalador), o launcher exige uma
**declaração assinada** (`update-signature.json`) com o sha512 de cada instalador. A chave
privada fica só nos segredos do CI. Quem conseguir alterar os ficheiros de um release não
consegue, sem essa chave, pôr launchers a instalar outra coisa: a atualização é recusada antes
de ser descarregada.

Configurar uma vez:

```bash
openssl genpkey -algorithm ed25519 -out update-signing.pem
openssl pkey -in update-signing.pem -pubout -outform DER | tail -c 32 | base64   # chave pública
```

| Onde | Nome | Valor |
|---|---|---|
| Secret | `UPDATE_SIGNING_KEY` | conteúdo de `update-signing.pem` (guardar também no cofre) |
| Variable | `UPDATE_KEY_ID` | ex.: `rel-1` |
| Variable | `UPDATE_KEYS` | `{"rel-1":"<chave pública>"}` |

Sem `UPDATE_KEYS`, o launcher sai com as atualizações automáticas desligadas.

**Canais:** cada jogador escolhe "estável" ou "beta" no rodapé do launcher.
- Tag `v0.3.0` → release normal, recebido por todos.
- Tag `v0.3.0-beta.1` → *pre-release*, só para o canal beta.

O release fica em rascunho até ser publicado: só nessa altura os launchers o veem.

**Rodar a chave:** acrescenta a nova chave pública a `UPDATE_KEYS` (ex.: `{"rel-1":"…","rel-2":"…"}`)
e publica um release ainda assinado com a antiga. Só depois muda `UPDATE_SIGNING_KEY` e
`UPDATE_KEY_ID`.

**Limitações:**
- No Linux, só o AppImage se atualiza sozinho; o `.deb` é atualizado pelo utilizador.
- No macOS é preciso um build assinado e notarizado.

### Canais beta dos jogos

- Os criadores enviam builds Desktop no canal "beta" (portal → enviar build → canal).
- Depois de aprovada pelo admin, a beta chega só aos jogadores que ativarem "Receber versões
  beta" na página do jogo no launcher.
- Se uma estável mais recente for aprovada, esses jogadores voltam a recebê-la.
- O criador pode promover uma beta aprovada a estável sem nova revisão.
- Os jogos Web não têm canal beta.

## Mudança de nome: AnharaArcade → Loengo

Só interessa a servidores instalados antes da mudança de nome (e antes da passagem para o
Firestore: os passos abaixo assumem a versão antiga, com Postgres). Mudaram: o projeto Compose
(`anhara-prod` → `loengo-prod`, logo volumes novos e vazios), o utilizador e a base de dados
Postgres (`loengo`), os buckets (`loengo-play`, `loengo-builds`, `loengo-uploads`), o prefixo das
variáveis da API (`LOENGO_*`) e os contextos HMAC (tokens de preview/jogo e sessões em curso
deixam de ser válidos; os jogadores voltam a entrar).

1. **Antes** de atualizar o código: `./scripts/backup.sh /srv/backups` com a versão antiga.
2. Atualiza o código, arranca só o `postgres` e repõe o dump na base `loengo`
   (`pg_restore --no-owner --role=loengo`).
3. Copia os objetos de cada bucket antigo para o novo (ex.: `aws s3 sync s3://anhara-play
   s3://loengo-play` contra o SeaweedFS) e corrige os prefixos guardados:
   `UPDATE game_builds SET storage_prefix = replace(storage_prefix, 's3://anhara-', 's3://loengo-');`
4. Só depois de verificares, apaga os volumes `anhara-prod_*`.

Launchers já distribuídos com o nome antigo **não** se atualizam sozinhos para o Loengo: a
declaração de atualização assinada passou a ter `product: "loengo-launcher"`. Distribui o novo
instalador manualmente.

## Atualizar

```bash
cd loengo && git pull
cd infra/prod && docker compose up -d --build
```

Não há migrações: o Firestore não tem esquema. Campos novos têm valor por omissão no modelo
(`app/db/models`), por isso documentos antigos continuam a ler-se. Se a versão nova precisar de
um índice composto novo, fazer o deploy de `firestore.indexes.json` **antes** de atualizar.

## Backups e reposição

```bash
./scripts/backup.sh /caminho/para/backups
# Agendar diariamente, ex. com cron:
#   15 3 * * *  cd /opt/loengo/infra/prod && ./scripts/backup.sh /srv/backups >> /var/log/loengo-backup.log 2>&1
```

O script (os dados do Firestore ficam de fora; ver [Firestore](#firestore-base-de-dados)):
- arquiva o volume do storage, com uma pausa de segundos no SeaweedFS para a cópia ficar consistente;
- apaga backups com mais de 14 dias.

Os ficheiros ficam só legíveis pelo dono. **Copia-os para fora do servidor.**

Para repor o storage:

```bash
docker compose stop seaweedfs
docker run --rm -v loengo-prod_seaweedfs-data:/data -v "$PWD":/backup alpine:3.22 \
  sh -c 'rm -rf /data/* && tar xzf /backup/loengo-storage-<data>.tar.gz -C /data'
docker compose start seaweedfs
```

## Pagamentos (Multicaixa Express)

Os jogos pagos são cobrados por Multicaixa Express através da **ProxyPay OPG**. Sem configuração
(`PAYMENTS_PROVIDER` vazio), a API arranca com os pagamentos desligados: jogos grátis funcionam
normalmente e as compras respondem `503 payments_unavailable`.

1. Pede à ProxyPay a chave da API e o `pos_id` do teu ponto de venda (primeiro no sandbox).
2. No `.env`:
   ```sh
   PAYMENTS_PROVIDER=proxypay
   PROXYPAY_API_URL=https://api.proxypay.co.ao      # sandbox: https://api.sandbox.proxypay.co.ao
   PROXYPAY_API_KEY=<chave>
   PROXYPAY_POS_ID=<pos id>
   ```
3. `docker compose up -d api` e testa uma compra (no sandbox, o número `900000000` aceita).

A API envia à ProxyPay um `callback_url` em `https://${API_DOMAIN}/v1/payments/proxypay/callback/…`
com uma assinatura HMAC no caminho. O callback só serve para acelerar a confirmação: o corpo é
ignorado e a API volta a consultar a transação com a sua chave. Sem callback (ex.: bloqueado por
firewall) as compras confirmam-se na mesma, pelas consultas da web e do launcher.

Encomendas sem resposta ao fim de 10 min expiram. Cada compra paga fica no
log de auditoria (`order.paid`), com o id da transação da ProxyPay para reconciliação.

## Observabilidade (opcional)

Por omissão nada sai do servidor. Para ativar, preenche no `.env`:

| Variável | Efeito |
|---|---|
| `SENTRY_DSN` | Erros da API, do worker e do preview no Sentry |
| `SENTRY_TRACES_SAMPLE_RATE` | Fração de pedidos com trace no Sentry (`0` = só erros) |
| `OTEL_ENDPOINT` | Traces OpenTelemetry por OTLP/HTTP, ex.: `http://otel-collector:4318` |
| `OTEL_SAMPLE_RATIO` | Fração de traces enviada (`1.0` = todos) |
| `WEB_SENTRY_DSN` e `WEB_SENTRY_CONNECT_SRC` | Erros do browser. A origem de ingestão entra na CSP da app web. |

O que cada um faz:
- **Traces OpenTelemetry:** cobrem os pedidos HTTP (exceto `/health` e `/internal`), cada query
  SQL e cada upload processado pelo worker. Com traces ativos, os logs JSON trazem `trace_id`.
- **Privacidade:**
  - não se enviam corpos de pedidos, cookies, cabeçalhos de autenticação, query strings
    (URLs pré-assinados, tokens de preview) nem dados do utilizador;
  - no launcher, os caminhos com o nome de utilizador do SO são encurtados para `~`.
- **Launcher:** define a variável `LAUNCHER_SENTRY_DSN` no GitHub. O Sentry recebe os erros do
  main process e os crashes nativos (minidumps).

## Operação

- **Logs:** `docker compose logs -f api worker`.
  - Saem em JSON, uma linha por evento, com `request_id`.
  - Cada resposta da API traz `X-Request-ID`; usa-o para encontrar o pedido nos logs.
- **Saúde:** `https://API_DOMAIN/health` (processo vivo) e `/health/ready` (base de dados acessível).
- **Antivírus:** se o clamd estiver em baixo, o worker espera e não consome as tentativas dos uploads.
- **Auditoria:** `GET /v1/admin/audit` (só admins).

## Segurança: checklist

- [ ] `LOENGO_JWT_SECRET` forte; a API recusa arrancar em `prod` com o valor de dev.
- [ ] `PLAY_DOMAIN` num domínio registável diferente do `WEB_DOMAIN`.
- [ ] `.env` e `secrets/` com permissões 600 e fora do controlo de versões. O `.gitignore` já os exclui.
- [ ] Chave de assinatura e backups copiados para um cofre e para fora do servidor.
- [ ] Só as portas 80/443 expostas: `docker compose ps` não mostra outras portas publicadas.
- [ ] Firewall do servidor com SSH limitado (chaves, sem password).
- [ ] Instaladores do launcher assinados antes de uma distribuição pública.
- [ ] `PROXYPAY_API_KEY` só no `.env` do servidor; `PAYMENTS_PROVIDER=simulated` é recusado em `prod`.

## Crescer para além de um servidor

A configuração é toda por variáveis de ambiente (`LOENGO_*` no `compose.yml`), por isso cada
peça pode ser substituída por um serviço gerido sem alterar código:

| Componente | Alternativa gerida | Variáveis |
|---|---|---|
| SeaweedFS | S3 / Cloudflare R2 / Backblaze B2 | `LOENGO_S3_ENDPOINT_URL`, `LOENGO_S3_PUBLIC_ENDPOINT_URL` e chaves; CORS do bucket = `https://WEB_DOMAIN`; o bucket de jogos com leitura pública através de um CDN |
| Redis | Redis gerido | `LOENGO_REDIS_URL` |
| API | Várias réplicas atrás de um balanceador | o estado partilhado já está no Firestore/Redis |
| Worker | Várias réplicas | cada upload é reclamado numa transação do Firestore, por isso nunca é processado duas vezes |

## Testar a stack de produção localmente

Com domínios `*.localhost` e a CA interna do Caddy:

```bash
cd infra/prod && ./scripts/init.sh
sed -i -e 's/^WEB_DOMAIN=.*/WEB_DOMAIN=loengo.localhost/' \
       -e 's/^API_DOMAIN=.*/API_DOMAIN=api.loengo.localhost/' \
       -e 's/^STORAGE_DOMAIN=.*/STORAGE_DOMAIN=storage.loengo.localhost/' \
       -e 's/^PLAY_DOMAIN=.*/PLAY_DOMAIN=play.localhost/' \
       -e 's/^PREVIEW_DOMAIN=.*/PREVIEW_DOMAIN=preview.localhost/' \
       -e 's/^CADDY_EXTRA_GLOBAL=.*/CADDY_EXTRA_GLOBAL=local_certs/' \
       -e 's/^CADDY_PLAY_TLS_ISSUER=.*/CADDY_PLAY_TLS_ISSUER=internal/' .env
docker compose up -d --build     # abrir https://loengo.localhost (aceitar a CA local)
docker compose down -v           # no fim (o -v apaga também os dados)
```
