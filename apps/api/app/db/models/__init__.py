"""Documentos do Firestore (uma classe por coleção)."""

from app.db.models.activity import GamePlayer, LibraryEntry, OutboundClick, PlaySession
from app.db.models.audit import AuditEvent
from app.db.models.catalog import Game, GameBuild, PlatformRelease
from app.db.models.commerce import Order
from app.db.models.gameauth import GameLoginGrant, OAuthCode
from app.db.models.media import GameImage
from app.db.models.ratings import GameRating
from app.db.models.social import Notification, StudioFollow
from app.db.models.uploads import BuildUpload
from app.db.models.users import LauncherAuthCode, RefreshToken, Studio, StudioMember, User

__all__ = [
    "AuditEvent",
    "BuildUpload",
    "Game",
    "GameBuild",
    "GameImage",
    "GameLoginGrant",
    "GamePlayer",
    "GameRating",
    "LauncherAuthCode",
    "LibraryEntry",
    "Notification",
    "OAuthCode",
    "Order",
    "OutboundClick",
    "PlatformRelease",
    "PlaySession",
    "RefreshToken",
    "Studio",
    "StudioFollow",
    "StudioMember",
    "User",
]
