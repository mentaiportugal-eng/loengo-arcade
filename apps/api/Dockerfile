# Imagem única para API, worker e preview (muda só o comando).
# Build (a partir da raiz do repositório):
#   docker build -f apps/api/Dockerfile -t anhara-api .

FROM python:3.14.4-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /app
# Dependências primeiro (camada em cache enquanto o lockfile não mudar).
COPY apps/api/pyproject.toml apps/api/uv.lock apps/api/.python-version ./
RUN uv sync --locked --no-dev --no-install-project
COPY apps/api/alembic.ini ./
COPY apps/api/alembic ./alembic
COPY apps/api/app ./app
COPY apps/api/scripts ./scripts

FROM python:3.14.4-slim
RUN useradd --system --uid 10001 --home-dir /app --shell /usr/sbin/nologin anhara
WORKDIR /app
COPY --from=build --chown=root:root /app /app
ENV PATH=/app/.venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    ANHARA_ENV=prod \
    ANHARA_LOG_FORMAT=json
USER anhara
EXPOSE 8000
# --proxy-headers: o IP real do cliente vem do proxy de borda (rate limiting, auditoria).
# Só o proxy alcança este contentor (rede interna), por isso confia-se nos seus headers.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*", "--no-access-log"]
