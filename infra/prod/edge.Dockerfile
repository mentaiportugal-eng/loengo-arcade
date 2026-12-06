# Proxy de borda: Caddy (HTTPS automático) + a app web já compilada.
# Build (a partir da raiz):
#   docker build -f infra/prod/edge.Dockerfile --build-arg VITE_API_URL=https://api.exemplo.ao .

FROM node:24.22.1-alpine AS web
RUN corepack enable
WORKDIR /repo
ENV COREPACK_ENABLE_DOWNLOAD_PROMPT=0
# Manifests primeiro: a instalação fica em cache enquanto o lockfile não mudar.
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml tsconfig.base.json ./
COPY apps/web/package.json apps/web/
COPY apps/desktop/package.json apps/desktop/
COPY packages/core/package.json packages/core/
COPY packages/api-client/package.json packages/api-client/
COPY packages/ui/package.json packages/ui/
RUN pnpm install --frozen-lockfile --filter "@loengo/web..."
COPY packages ./packages
COPY apps/web ./apps/web
# Guias para estúdios (/dev/docs): importados pela web no build.
COPY docs/developers ./docs/developers
ARG VITE_API_URL
# Opcionais: erros do browser para o Sentry.
ARG VITE_SENTRY_DSN=
ARG VITE_APP_VERSION=
# Opcional: botão "Continuar com Google" (ID do cliente OAuth, público).
ARG VITE_GOOGLE_CLIENT_ID=
RUN test -n "$VITE_API_URL" || (echo "VITE_API_URL build arg is required" && exit 1)
RUN pnpm --filter @loengo/web build

FROM caddy:2.11.9-alpine
COPY infra/prod/Caddyfile /etc/caddy/Caddyfile
COPY infra/prod/web /etc/caddy/web
COPY --from=web /repo/apps/web/dist /srv/web
