"""Testes de migrações.

- Offline (sempre): gera o SQL de `upgrade head` para Postgres sem ligação à BD.
- Online (só com ANHARA_TEST_DATABASE_URL, ex.: no CI): upgrade -> check -> downgrade
  numa base de dados real. `alembic check` falha se os modelos divergirem das migrações.
"""

import io

import pytest
from alembic import command

from tests.conftest import TEST_DB_URL, alembic_config


def test_offline_sql_contains_schema() -> None:
    buffer = io.StringIO()
    cfg = alembic_config("postgresql+asyncpg://offline/offline")
    cfg.output_buffer = buffer
    command.upgrade(cfg, "head", sql=True)
    sql = buffer.getvalue()

    for table in ("users", "games", "platform_releases", "game_builds", "play_sessions"):
        assert f"CREATE TABLE {table}" in sql
    # A FK circular tem de existir (criada via ALTER TABLE).
    assert "fk_platform_releases_current_build_id_game_builds" in sql
    assert "NULLS NOT DISTINCT" in sql
    assert "WHERE ended_at IS NULL" in sql


@pytest.mark.skipif(not TEST_DB_URL, reason="ANHARA_TEST_DATABASE_URL não definido")
def test_online_upgrade_check_downgrade() -> None:
    assert TEST_DB_URL is not None
    cfg = alembic_config(TEST_DB_URL)
    command.upgrade(cfg, "head")
    command.check(cfg)  # modelos == migrações
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
