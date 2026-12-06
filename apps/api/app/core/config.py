from functools import lru_cache
from pathlib import Path
from typing import Literal, Self
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import AliasChoices, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DEV_JWT_SECRET = "dev-only-insecure-jwt-secret-change-me-0123456789"  # noqa: S105
# Raiz do monorepo em desenvolvimento. Dentro do contentor (/app/app/core/config.py) não há
# monorepo: os caminhos que dependem disto (chave de dev) são sempre definidos por env.
_PARENTS = Path(__file__).resolve().parents
REPO_ROOT = _PARENTS[4] if len(_PARENTS) > 4 else _PARENTS[-1]


class Settings(BaseSettings):
    """Configuração lida de variáveis de ambiente com prefixo LOENGO_ (e de .env)."""

    model_config = SettingsConfigDict(env_prefix="LOENGO_", env_file=".env", extra="ignore")

    env: Literal["dev", "test", "prod"] = "dev"
    # DATABASE_URL: o nome que o Neon (integração da Vercel) usa; ver _normalize_database_url.
    database_url: str = Field(
        default="postgresql+asyncpg://loengo:loengo@localhost:5432/loengo",
        validation_alias=AliasChoices("LOENGO_DATABASE_URL", "DATABASE_URL"),
    )
    # Funções serverless (Vercel): sem pool próprio (cada invocação pode ser outra instância) e
    # compatível com o pooler do Neon/pgbouncer (sem prepared statements em cache).
    db_serverless: bool = False
    # Cron da Vercel (Authorization: Bearer <CRON_SECRET>). Sem valor, o endpoint não existe.
    cron_secret: str | None = Field(
        default=None, validation_alias=AliasChoices("LOENGO_CRON_SECRET", "CRON_SECRET")
    )
    # Cabeçalho com o IP real do cliente, quando a plataforma o garante (ex.: "x-real-ip" na
    # Vercel). Sem valor: o IP da ligação (atrás do Caddy, via --proxy-headers do uvicorn).
    client_ip_header: str | None = None
    # app://bundle é a origem do renderer do launcher Electron em produção.
    cors_origins: list[str] = ["http://localhost:5173", "http://localhost:5174", "app://bundle"]
    # URL público desta API (usado para construir links absolutos, ex.: /r/{release_id}).
    public_api_url: str = "http://localhost:8000"

    # --- Auth ---------------------------------------------------------------
    jwt_secret: str = _DEV_JWT_SECRET
    jwt_issuer: str = "loengo"
    jwt_audience: str = "loengo-api"
    access_token_ttl_s: int = 15 * 60
    refresh_token_ttl_days: int = 30
    # Cookie httpOnly do refresh token (clientes web). Os browsers aceitam cookies Secure
    # em http://localhost; só os testes (http://testserver) precisam de o desligar.
    refresh_cookie_secure: bool = True

    # --- Jogos Web ----------------------------------------------------------
    # Cada jogo é servido num subdomínio próprio de um domínio SEPARADO da plataforma.
    # Em dev, *.play.localhost resolve para 127.0.0.1 (Caddy em infra/).
    play_base_url_template: str = "http://{slug}.play.localhost:8080"
    # Pré-visualização de builds web ainda não aprovadas (app.preview, outro site/origem).
    preview_base_url: str = "http://preview.play.localhost:8081"
    preview_token_ttl_s: int = 3600

    # --- Sessões de jogo ------------------------------------------------------
    session_heartbeat_interval_s: int = 60
    session_timeout_s: int = 180
    session_reaper_enabled: bool = True

    # --- Builds Desktop ----------------------------------------------------------
    # Chave privada Ed25519 (PEM) que assina os manifestos. Em produção: segredo/KMS.
    manifest_signing_key_path: Path = REPO_ROOT / "infra" / "keys" / "manifest-signing-dev.pem"
    manifest_signing_key_id: str = "dev-1"
    min_launcher_version: str = "0.1.0"
    # Página /download: pasta (URL, com "/" no fim) com os instaladores do launcher e o
    # downloads.json do workflow de release. None = download ainda indisponível.
    launcher_feed_url: str | None = None
    launcher_feed_cache_s: int = 300
    download_url_ttl_s: int = 3600

    # --- Uploads de criadores e worker ----------------------------------------
    upload_part_size: int = 16 * 1024 * 1024
    max_upload_bytes: int = 2 * 1024 * 1024 * 1024
    upload_url_ttl_s: int = 3600
    upload_expiry_hours: int = 48
    # "clamav" (clamd via TCP) ou "none" (dev sem antivírus: builds ficam scan_status=pending).
    scanner: Literal["clamav", "none"] = "clamav"
    clamd_host: str = "localhost"
    clamd_port: int = 3310
    clamd_timeout_s: int = 600
    worker_poll_interval_s: float = 2.0
    worker_job_timeout_s: int = 30 * 60
    worker_max_attempts: int = 3

    # --- Object storage --------------------------------------------------------
    s3_endpoint_url: str | None = "http://localhost:8333"
    # Endpoint usado nos URLs pré-assinados entregues aos clientes (se diferente do interno).
    s3_public_endpoint_url: str | None = None
    s3_region: str = "us-east-1"
    s3_access_key: str = "loengo"
    s3_secret_key: str = "loengo-dev-secret"  # noqa: S105 - valor apenas de desenvolvimento
    s3_bucket_builds: str = "loengo-builds"
    s3_bucket_play: str = "loengo-play"
    # Uploads brutos dos criadores (privado; apagados após processamento).
    s3_bucket_uploads: str = "loengo-uploads"

    redis_url: str = "redis://localhost:6379/0"
    log_format: Literal["text", "json"] = "text"
    log_level: str = "INFO"
    rate_limit_enabled: bool = True
    # "redis" (partilhado entre instâncias) ou "memory" (testes / instância única).
    rate_limit_backend: Literal["redis", "memory"] = "redis"

    # Pagamentos (jogos pagos). "simulated" imita os números de teste do sandbox da ProxyPay
    # e só é aceite fora de produção. "proxypay" = Multicaixa Express via ProxyPay OPG.
    # Sem valor: "simulated" em dev/test, "disabled" em produção.
    payments_provider: Literal["disabled", "simulated", "proxypay"] | None = None
    proxypay_api_url: str = "https://api.sandbox.proxypay.co.ao"
    proxypay_api_key: str | None = None
    proxypay_pos_id: int | None = None
    # Sem resposta do fornecedor ao fim deste tempo, a encomenda expira.
    order_expiry_s: int = 600
    # Acesso assinado aos ficheiros de jogos Web pagos (por jogador e build).
    play_token_ttl_s: int = 6 * 3600

    # Observabilidade (tudo desligado por omissão; nada sai do servidor sem configuração).
    # Sentry: erros (e traces, se a taxa > 0). Sem PII: sem corpos, cookies nem query strings.
    sentry_dsn: str | None = None
    sentry_traces_sample_rate: float = Field(default=0.0, ge=0.0, le=1.0)
    # OpenTelemetry: traces por OTLP/HTTP, ex.: http://otel-collector:4318
    otel_endpoint: str | None = None
    otel_sample_ratio: float = Field(default=1.0, ge=0.0, le=1.0)
    # Versão reportada (imagem/tag), ex.: 0.2.0
    app_version: str = "dev"

    @field_validator("database_url")
    @classmethod
    def _normalize_database_url(cls, value: str) -> str:
        """postgres://…?sslmode=require (Neon, Heroku…) → postgresql+asyncpg://…?ssl=require."""
        parts = urlsplit(value)
        if parts.scheme not in {"postgres", "postgresql"}:
            return value
        query = []
        for key, val in parse_qsl(parts.query, keep_blank_values=True):
            if key == "sslmode":
                query.append(("ssl", val))
            elif key != "channel_binding":  # o asyncpg não conhece este parâmetro
                query.append((key, val))
        return urlunsplit(parts._replace(scheme="postgresql+asyncpg", query=urlencode(query)))

    @field_validator("cron_secret", "client_ip_header", mode="before")
    @classmethod
    def _blank_as_none(cls, value: object) -> object:
        return None if value == "" else value

    @field_validator("payments_provider", "proxypay_api_key", "proxypay_pos_id", mode="before")
    @classmethod
    def _empty_as_unset(cls, value: object) -> object:
        # O compose passa variáveis opcionais vazias ("${VAR:-}"): contam como não definidas.
        return None if value == "" else value

    @model_validator(mode="after")
    def _check_production_secrets(self) -> Self:
        if self.payments_provider is None:
            self.payments_provider = "disabled" if self.env == "prod" else "simulated"
        if self.env == "prod":
            if self.jwt_secret == _DEV_JWT_SECRET or len(self.jwt_secret) < 32:
                raise ValueError("LOENGO_JWT_SECRET must be set to a strong value in prod")
            if not self.refresh_cookie_secure:
                raise ValueError("LOENGO_REFRESH_COOKIE_SECURE must be true in prod")
            if self.payments_provider == "simulated":
                raise ValueError("LOENGO_PAYMENTS_PROVIDER=simulated is not allowed in prod")
            if self.payments_provider == "proxypay" and not (
                self.proxypay_api_key and self.proxypay_pos_id
            ):
                raise ValueError("LOENGO_PROXYPAY_API_KEY and LOENGO_PROXYPAY_POS_ID are required")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
