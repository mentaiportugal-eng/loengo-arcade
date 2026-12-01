"""initial schema: users, studios, catalog, library, sessions

Revision ID: 7d5a4292be24
Revises:
Create Date: 2026-11-30

Notas:
- Enums guardados como VARCHAR + CHECK (ver app/db/base.py:str_enum).
- platform_releases.current_build_id <-> game_builds.release_id é circular: a FK
  current_build_id é criada no fim com ALTER TABLE (o SQLAlchemy omitiria
  silenciosamente uma FK use_alter dentro de create_table).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "7d5a4292be24"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _enum(*values: str, name: str) -> sa.Enum:
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=True, length=32)


def _ts(name: str, *, nullable: bool = False, default_now: bool = True) -> sa.Column[object]:
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        server_default=sa.text("now()") if default_now else None,
        nullable=nullable,
    )


def upgrade() -> None:
    # --- users ---------------------------------------------------------------
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("display_name", sa.String(length=64), nullable=False),
        sa.Column(
            "role",
            _enum("player", "developer", "admin", name="user_role"),
            server_default="player",
            nullable=False,
        ),
        sa.Column("country", sa.String(length=2), server_default="AO", nullable=False),
        _ts("created_at"),
        _ts("updated_at"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
    )
    op.create_index(
        "uq_users_email_lower", "users", [sa.literal_column("lower(email)")], unique=True
    )

    op.create_table(
        "refresh_tokens",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("device_name", sa.String(length=120), nullable=True),
        _ts("expires_at", default_now=False),
        _ts("revoked_at", nullable=True, default_now=False),
        sa.Column("replaced_by_id", sa.Uuid(), nullable=True),
        _ts("created_at"),
        sa.ForeignKeyConstraint(
            ["replaced_by_id"],
            ["refresh_tokens.id"],
            name=op.f("fk_refresh_tokens_replaced_by_id_refresh_tokens"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_refresh_tokens_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_refresh_tokens")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_refresh_tokens_token_hash")),
    )
    op.create_index(op.f("ix_refresh_tokens_user_id"), "refresh_tokens", ["user_id"])

    op.create_table(
        "studios",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("slug", sa.String(length=80), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("verified", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        _ts("created_at"),
        _ts("updated_at"),
        sa.ForeignKeyConstraint(
            ["owner_id"], ["users.id"], name=op.f("fk_studios_owner_id_users"), ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_studios")),
        sa.UniqueConstraint("slug", name=op.f("uq_studios_slug")),
    )
    op.create_index(op.f("ix_studios_owner_id"), "studios", ["owner_id"])

    # --- catálogo ------------------------------------------------------------
    op.create_table(
        "games",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("studio_id", sa.Uuid(), nullable=False),
        sa.Column("slug", sa.String(length=80), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("short_description", sa.String(length=280), server_default="", nullable=False),
        sa.Column("description", sa.Text(), server_default="", nullable=False),
        sa.Column(
            "genres",
            postgresql.ARRAY(sa.String(length=32)),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column(
            "tags",
            postgresql.ARRAY(sa.String(length=32)),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.Column("age_rating", sa.String(length=16), nullable=True),
        sa.Column("cover_url", sa.String(length=2048), nullable=True),
        sa.Column(
            "screenshots",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "status",
            _enum("draft", "in_review", "published", "unlisted", "removed", name="game_status"),
            server_default="draft",
            nullable=False,
        ),
        _ts("published_at", nullable=True, default_now=False),
        _ts("created_at"),
        _ts("updated_at"),
        sa.ForeignKeyConstraint(
            ["studio_id"],
            ["studios.id"],
            name=op.f("fk_games_studio_id_studios"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_games")),
        sa.UniqueConstraint("slug", name=op.f("uq_games_slug")),
    )
    op.create_index(op.f("ix_games_status"), "games", ["status"])
    op.create_index(op.f("ix_games_studio_id"), "games", ["studio_id"])

    op.create_table(
        "platform_releases",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("game_id", sa.Uuid(), nullable=False),
        sa.Column("platform", _enum("web", "desktop", "mobile", name="platform"), nullable=False),
        sa.Column(
            "os",
            _enum("any", "windows", "linux", "macos", "android", "ios", name="operating_system"),
            nullable=False,
        ),
        sa.Column("current_build_id", sa.Uuid(), nullable=True),
        sa.Column("store_url", sa.String(length=2048), nullable=True),
        sa.Column("package_id", sa.String(length=255), nullable=True),
        sa.Column("app_store_id", sa.String(length=32), nullable=True),
        sa.Column("min_requirements", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "status",
            _enum("draft", "active", "disabled", name="release_status"),
            server_default="draft",
            nullable=False,
        ),
        _ts("created_at"),
        _ts("updated_at"),
        sa.CheckConstraint(
            "(platform = 'web' AND os = 'any')"
            " OR (platform = 'desktop' AND os IN ('windows', 'linux', 'macos'))"
            " OR (platform = 'mobile' AND os IN ('android', 'ios', 'any'))",
            name=op.f("ck_platform_releases_platform_os"),
        ),
        sa.CheckConstraint(
            "platform <> 'mobile' OR current_build_id IS NULL",
            name=op.f("ck_platform_releases_mobile_no_build"),
        ),
        sa.CheckConstraint(
            "platform <> 'mobile' OR store_url IS NOT NULL",
            name=op.f("ck_platform_releases_mobile_store_url"),
        ),
        sa.CheckConstraint(
            "store_url IS NULL OR store_url LIKE 'https://%'",
            name=op.f("ck_platform_releases_store_url_https"),
        ),
        sa.ForeignKeyConstraint(
            ["game_id"],
            ["games.id"],
            name=op.f("fk_platform_releases_game_id_games"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_platform_releases")),
        sa.UniqueConstraint(
            "game_id", "platform", "os", name=op.f("uq_platform_releases_game_id_platform_os")
        ),
    )

    op.create_table(
        "game_builds",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("release_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.String(length=64), nullable=False),
        sa.Column(
            "channel",
            _enum("stable", "beta", name="build_channel"),
            server_default="stable",
            nullable=False,
        ),
        sa.Column("arch", _enum("x86_64", "aarch64", name="cpu_arch"), nullable=True),
        sa.Column("storage_prefix", sa.String(length=512), nullable=False),
        sa.Column("entry_path", sa.String(length=512), nullable=False),
        sa.Column("total_size", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("file_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("manifest", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("manifest_sig", sa.Text(), nullable=True),
        sa.Column("sig_key_id", sa.String(length=64), nullable=True),
        sa.Column(
            "requires_cross_origin_isolation",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column(
            "scan_status",
            _enum("pending", "clean", "infected", "error", name="scan_status"),
            server_default="pending",
            nullable=False,
        ),
        sa.Column(
            "review_status",
            _enum("pending", "approved", "rejected", name="review_status"),
            server_default="pending",
            nullable=False,
        ),
        sa.Column("changelog", sa.Text(), nullable=True),
        sa.Column("uploaded_by", sa.Uuid(), nullable=True),
        _ts("published_at", nullable=True, default_now=False),
        _ts("created_at"),
        sa.CheckConstraint(
            "manifest_sig IS NULL OR (manifest IS NOT NULL AND sig_key_id IS NOT NULL)",
            name=op.f("ck_game_builds_signed_manifest"),
        ),
        sa.CheckConstraint(
            "total_size >= 0 AND file_count >= 0", name=op.f("ck_game_builds_non_negative_sizes")
        ),
        sa.ForeignKeyConstraint(
            ["release_id"],
            ["platform_releases.id"],
            name=op.f("fk_game_builds_release_id_platform_releases"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by"],
            ["users.id"],
            name=op.f("fk_game_builds_uploaded_by_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_game_builds")),
        sa.UniqueConstraint(
            "release_id",
            "version",
            "channel",
            "arch",
            name=op.f("uq_game_builds_release_id_version_channel_arch"),
            postgresql_nulls_not_distinct=True,
        ),
    )
    op.create_index(op.f("ix_game_builds_release_id"), "game_builds", ["release_id"])

    # FK circular criada depois de ambas as tabelas existirem.
    op.create_foreign_key(
        op.f("fk_platform_releases_current_build_id_game_builds"),
        "platform_releases",
        "game_builds",
        ["current_build_id"],
        ["id"],
        ondelete="SET NULL",
    )

    # --- biblioteca, sessões, cliques -----------------------------------------
    op.create_table(
        "library_entries",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("game_id", sa.Uuid(), nullable=False),
        sa.Column(
            "source",
            _enum("free_claim", "purchase", "gift", "dev", name="library_source"),
            server_default="free_claim",
            nullable=False,
        ),
        _ts("added_at"),
        _ts("last_played_at", nullable=True, default_now=False),
        sa.Column("total_playtime_s", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("hidden", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.ForeignKeyConstraint(
            ["game_id"],
            ["games.id"],
            name=op.f("fk_library_entries_game_id_games"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_library_entries_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_library_entries")),
        sa.UniqueConstraint("user_id", "game_id", name=op.f("uq_library_entries_user_id_game_id")),
    )
    op.create_index(op.f("ix_library_entries_game_id"), "library_entries", ["game_id"])

    op.create_table(
        "play_sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("game_id", sa.Uuid(), nullable=False),
        sa.Column("release_id", sa.Uuid(), nullable=False),
        sa.Column("build_id", sa.Uuid(), nullable=True),
        sa.Column(
            "client",
            _enum("web", "desktop_webview", "desktop_native", name="session_client"),
            nullable=False,
        ),
        sa.Column("client_version", sa.String(length=32), nullable=True),
        sa.Column(
            "os",
            _enum("any", "windows", "linux", "macos", "android", "ios", name="session_os"),
            nullable=True,
        ),
        _ts("started_at"),
        _ts("last_heartbeat_at"),
        _ts("ended_at", nullable=True, default_now=False),
        sa.Column("duration_s", sa.Integer(), nullable=True),
        sa.Column("exit_code", sa.Integer(), nullable=True),
        sa.Column(
            "end_reason",
            _enum("quit", "crash", "killed", "timeout", name="session_end_reason"),
            nullable=True,
        ),
        sa.CheckConstraint(
            "(ended_at IS NULL) = (end_reason IS NULL)",
            name=op.f("ck_play_sessions_ended_has_reason"),
        ),
        sa.CheckConstraint(
            "duration_s IS NULL OR duration_s >= 0",
            name=op.f("ck_play_sessions_non_negative_duration"),
        ),
        sa.ForeignKeyConstraint(
            ["build_id"],
            ["game_builds.id"],
            name=op.f("fk_play_sessions_build_id_game_builds"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["game_id"],
            ["games.id"],
            name=op.f("fk_play_sessions_game_id_games"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["release_id"],
            ["platform_releases.id"],
            name=op.f("fk_play_sessions_release_id_platform_releases"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_play_sessions_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_play_sessions")),
    )
    op.create_index(op.f("ix_play_sessions_game_id"), "play_sessions", ["game_id"])
    op.create_index(
        "ix_play_sessions_open",
        "play_sessions",
        ["last_heartbeat_at"],
        postgresql_where=sa.text("ended_at IS NULL"),
    )
    op.create_index("ix_play_sessions_user_started", "play_sessions", ["user_id", "started_at"])

    op.create_table(
        "outbound_clicks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("release_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("user_agent", sa.String(length=512), nullable=True),
        _ts("created_at"),
        sa.ForeignKeyConstraint(
            ["release_id"],
            ["platform_releases.id"],
            name=op.f("fk_outbound_clicks_release_id_platform_releases"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_outbound_clicks_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_outbound_clicks")),
    )
    op.create_index(
        "ix_outbound_clicks_release_created", "outbound_clicks", ["release_id", "created_at"]
    )


def downgrade() -> None:
    op.drop_table("outbound_clicks")
    op.drop_table("play_sessions")
    op.drop_table("library_entries")
    op.drop_constraint(
        op.f("fk_platform_releases_current_build_id_game_builds"),
        "platform_releases",
        type_="foreignkey",
    )
    op.drop_table("game_builds")
    op.drop_table("platform_releases")
    op.drop_table("games")
    op.drop_table("studios")
    op.drop_table("refresh_tokens")
    op.drop_table("users")
