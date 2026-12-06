"""Rate limiting por janela fixa (Redis em produção; memória em testes/dev sem Redis).

Uso como dependência FastAPI:
    @router.post("/login", dependencies=[Depends(limit("login_ip", 10, 60, by_ip))])

Se o Redis falhar, o pedido é PERMITIDO (fail-open) e regista-se um aviso: um backend
de limites em baixo não deve impedir os jogadores de entrar.
"""

import logging
import time
from collections.abc import Awaitable, Callable
from functools import lru_cache
from typing import Protocol

from fastapi import HTTPException, Request, status
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.audit import client_ip
from app.core.config import get_settings

log = logging.getLogger("loengo.ratelimit")


class Limiter(Protocol):
    async def hit(self, key: str, window_s: int) -> tuple[int, int]:
        """Incrementa o contador da janela. Devolve (contagem, segundos até ao reset)."""
        ...


class RedisLimiter:
    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def hit(self, key: str, window_s: int) -> tuple[int, int]:
        bucket = int(time.time() // window_s)
        redis_key = f"rl:{key}:{bucket}"
        async with self._redis.pipeline(transaction=True) as pipe:
            pipe.incr(redis_key)
            pipe.expire(redis_key, window_s + 1)
            count, _ = await pipe.execute()
        return int(count), window_s - int(time.time() % window_s)


class MemoryLimiter:
    def __init__(self) -> None:
        self._counts: dict[str, int] = {}

    async def hit(self, key: str, window_s: int) -> tuple[int, int]:
        bucket = int(time.time() // window_s)
        full = f"{key}:{bucket}"
        self._counts[full] = self._counts.get(full, 0) + 1
        return self._counts[full], window_s - int(time.time() % window_s)

    def reset(self) -> None:
        self._counts.clear()


@lru_cache
def get_limiter() -> Limiter:
    settings = get_settings()
    if settings.rate_limit_backend == "memory":
        return MemoryLimiter()
    return RedisLimiter(Redis.from_url(settings.redis_url, socket_timeout=1))


KeyFn = Callable[[Request], Awaitable[str | None]]


async def by_ip(request: Request) -> str | None:
    # Atrás do Caddy: uvicorn com --proxy-headers. Na Vercel: client_ip_header (x-real-ip).
    return client_ip(request)


async def by_login_email(request: Request) -> str | None:
    """Limita tentativas por conta (contra password spraying com muitos IPs)."""
    try:
        body = await request.json()
    except ValueError:
        return None
    email = body.get("email") if isinstance(body, dict) else None
    return email.strip().lower()[:320] if isinstance(email, str) else None


def limit(
    name: str, max_hits: int, window_s: int, key_fn: KeyFn = by_ip
) -> Callable[[Request], Awaitable[None]]:
    async def dependency(request: Request) -> None:
        if not get_settings().rate_limit_enabled:
            return
        key = await key_fn(request)
        if key is None:
            return
        try:
            count, reset_in = await get_limiter().hit(f"{name}:{key}", window_s)
        except (RedisError, OSError):
            log.warning("rate limiter unavailable; allowing request (%s)", name)
            return
        if count > max_hits:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                detail="rate_limited",
                headers={"Retry-After": str(max(reset_in, 1))},
            )

    return dependency
