"""Importa todos os modelos para registar as tabelas em Base.metadata (Alembic, testes)."""

from app.db.models.activity import LibraryEntry, OutboundClick, PlaySession
from app.db.models.audit import AuditEvent
from app.db.models.catalog import Game, GameBuild, PlatformRelease
from app.db.models.commerce import Order
from app.db.models.gameauth import GameLoginGrant, OAuthCode
from app.db.models.ratings import GameRating
from app.db.models.uploads import BuildUpload
from app.db.models.users import RefreshToken, Studio, User

__all__ = [
    "AuditEvent",
    "BuildUpload",
    "Game",
    "GameBuild",
    "GameLoginGrant",
    "GameRating",
    "LibraryEntry",
    "OAuthCode",
    "Order",
    "OutboundClick",
    "PlatformRelease",
    "PlaySession",
    "RefreshToken",
    "Studio",
    "User",
]
