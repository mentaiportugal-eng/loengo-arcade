import os

import pytest
from fastapi.testclient import TestClient

from app.core.ratelimit import RedisLimiter
from tests.factories import PASSWORD, register


def test_login_is_limited_per_account_across_ips(api: TestClient) -> None:
    register(api, "alvo@example.ao")
    statuses = [
        api.post(
            "/v1/auth/login", json={"email": "alvo@example.ao", "password": "errada-1234"}
        ).status_code
        for _ in range(11)
    ]
    assert statuses[:10] == [401] * 10
    assert statuses[10] == 429
    # Mesmo a password certa é bloqueada até a janela expirar.
    blocked = api.post("/v1/auth/login", json={"email": "ALVO@example.ao", "password": PASSWORD})
    assert blocked.status_code == 429
    assert int(blocked.headers["retry-after"]) > 0
    assert blocked.json() == {"detail": "rate_limited"}


def test_register_is_limited_per_ip(api: TestClient) -> None:
    codes = [
        api.post(
            "/v1/auth/register",
            json={"email": f"u{i}@example.ao", "password": PASSWORD, "display_name": "Utilizador"},
        ).status_code
        for i in range(11)
    ]
    assert codes.count(201) == 10
    assert codes[-1] == 429


@pytest.mark.skipif(
    not os.environ.get("ANHARA_TEST_REDIS_URL"), reason="ANHARA_TEST_REDIS_URL não definido"
)
def test_redis_limiter_counts_per_window() -> None:
    import asyncio
    import uuid

    from redis.asyncio import Redis

    async def go() -> list[int]:
        redis = Redis.from_url(os.environ["ANHARA_TEST_REDIS_URL"])
        limiter = RedisLimiter(redis)
        key = f"test:{uuid.uuid4()}"
        counts = [(await limiter.hit(key, 60))[0] for _ in range(3)]
        await redis.aclose()
        return counts

    assert asyncio.run(go()) == [1, 2, 3]
