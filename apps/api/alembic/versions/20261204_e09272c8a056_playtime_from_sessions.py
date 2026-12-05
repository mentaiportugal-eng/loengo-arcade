"""playtime from sessions

Revision ID: e09272c8a056
Revises: 29303a3f10f4
Create Date: 2026-12-04 18:59:49.164426

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "e09272c8a056"
down_revision: str | Sequence[str] | None = "29303a3f10f4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # O tempo de jogo passa a ser calculado a partir de play_sessions (fonte única); estas
    # colunas eram uma cópia que só contava jogos na biblioteca. Nada se perde.
    op.create_index(
        "ix_play_sessions_user_game", "play_sessions", ["user_id", "game_id"], unique=False
    )
    op.drop_column("library_entries", "last_played_at")
    op.drop_column("library_entries", "total_playtime_s")


def downgrade() -> None:
    """Downgrade schema."""
    op.add_column(
        "library_entries",
        sa.Column(
            "total_playtime_s",
            sa.BIGINT(),
            server_default=sa.text("'0'::bigint"),
            autoincrement=False,
            nullable=False,
        ),
    )
    op.add_column(
        "library_entries",
        sa.Column(
            "last_played_at",
            postgresql.TIMESTAMP(timezone=True),
            autoincrement=False,
            nullable=True,
        ),
    )
    # Reconstrói a cópia a partir das sessões.
    op.execute(
        """
        UPDATE library_entries AS le SET
            total_playtime_s = agg.total,
            last_played_at = agg.last
        FROM (
            SELECT user_id, game_id,
                   SUM(GREATEST(COALESCE(duration_s,
                       EXTRACT(EPOCH FROM last_heartbeat_at - started_at)::int), 0)) AS total,
                   MAX(COALESCE(ended_at, last_heartbeat_at)) AS last
            FROM play_sessions WHERE user_id IS NOT NULL
            GROUP BY user_id, game_id
        ) AS agg
        WHERE le.user_id = agg.user_id AND le.game_id = agg.game_id
        """
    )
    op.drop_index("ix_play_sessions_user_game", table_name="play_sessions")
