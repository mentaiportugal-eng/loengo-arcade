"""game login suspension

Revision ID: 540b18c6b25c
Revises: ce34fea051b7
Create Date: 2026-12-05 17:13:45.135251

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "540b18c6b25c"
down_revision: str | Sequence[str] | None = "ce34fea051b7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Entrar com Loengo: um admin pode suspender o login de um jogo."""
    op.add_column(
        "games", sa.Column("login_suspended_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "games", sa.Column("login_suspended_reason", sa.String(length=500), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("games", "login_suspended_reason")
    op.drop_column("games", "login_suspended_at")
