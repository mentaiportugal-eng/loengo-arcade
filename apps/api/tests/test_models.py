from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import configure_mappers
from sqlalchemy.schema import CreateIndex, CreateTable

import app.db.models  # noqa: F401
from app.db.base import Base

EXPECTED_TABLES = {
    "users",
    "studios",
    "refresh_tokens",
    "games",
    "platform_releases",
    "game_builds",
    "game_login_grants",
    "game_ratings",
    "library_entries",
    "play_sessions",
    "oauth_codes",
    "orders",
    "outbound_clicks",
    "build_uploads",
    "audit_events",
}


def test_all_tables_registered() -> None:
    assert set(Base.metadata.tables) == EXPECTED_TABLES


def test_mappers_configure() -> None:
    # Falha se algum relationship (ex.: o ciclo release <-> current_build) estiver mal definido.
    configure_mappers()


def test_ddl_compiles_for_postgres() -> None:
    dialect = postgresql.dialect()  # type: ignore[no-untyped-call]
    for table in Base.metadata.sorted_tables:
        str(CreateTable(table).compile(dialect=dialect))
        for index in table.indexes:
            str(CreateIndex(index).compile(dialect=dialect))


def test_enum_columns_have_check_constraints() -> None:
    ddl = str(
        CreateTable(Base.metadata.tables["platform_releases"]).compile(
            dialect=postgresql.dialect()  # type: ignore[no-untyped-call]
        )
    )
    assert "CONSTRAINT ck_platform_releases_platform CHECK" in ddl
    assert "CONSTRAINT ck_platform_releases_platform_os CHECK" in ddl
