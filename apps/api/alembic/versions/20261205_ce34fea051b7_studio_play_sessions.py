"""studio play sessions

Revision ID: ce34fea051b7
Revises: 34dd6c36efd4
Create Date: 2026-12-05 15:42:29.089609

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "ce34fea051b7"
down_revision: str | Sequence[str] | None = "34dd6c36efd4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


_OLD = ("web", "desktop_webview", "desktop_native")
_NEW = (*_OLD, "studio")


def _check(values: tuple[str, ...]) -> str:
    return "client IN (" + ", ".join(f"'{v}'" for v in values) + ")"


def upgrade() -> None:
    """Sessões reportadas por jogos fora do Loengo (client = 'studio')."""
    op.drop_constraint(op.f("ck_play_sessions_session_client"), "play_sessions", type_="check")
    op.create_check_constraint(
        op.f("ck_play_sessions_session_client"), "play_sessions", _check(_NEW)
    )


def downgrade() -> None:
    op.execute("DELETE FROM play_sessions WHERE client = 'studio'")
    op.drop_constraint(op.f("ck_play_sessions_session_client"), "play_sessions", type_="check")
    op.create_check_constraint(
        op.f("ck_play_sessions_session_client"), "play_sessions", _check(_OLD)
    )
