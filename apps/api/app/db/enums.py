"""Enums de domínio. Os valores coincidem com packages/core/src/domain.ts."""

from enum import StrEnum


class UserRole(StrEnum):
    PLAYER = "player"
    DEVELOPER = "developer"
    ADMIN = "admin"


class GameStatus(StrEnum):
    DRAFT = "draft"
    IN_REVIEW = "in_review"
    PUBLISHED = "published"
    UNLISTED = "unlisted"
    REMOVED = "removed"


class Platform(StrEnum):
    WEB = "web"
    DESKTOP = "desktop"
    MOBILE = "mobile"


class OperatingSystem(StrEnum):
    ANY = "any"
    WINDOWS = "windows"
    LINUX = "linux"
    MACOS = "macos"
    ANDROID = "android"
    IOS = "ios"


class ReleaseStatus(StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    DISABLED = "disabled"


class BuildChannel(StrEnum):
    STABLE = "stable"
    BETA = "beta"


class CpuArch(StrEnum):
    X86_64 = "x86_64"
    AARCH64 = "aarch64"


class ScanStatus(StrEnum):
    PENDING = "pending"
    CLEAN = "clean"
    INFECTED = "infected"
    ERROR = "error"


class ReviewStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class LibrarySource(StrEnum):
    FREE_CLAIM = "free_claim"
    PURCHASE = "purchase"
    GIFT = "gift"
    DEV = "dev"


class SessionClient(StrEnum):
    WEB = "web"
    DESKTOP_WEBVIEW = "desktop_webview"
    DESKTOP_NATIVE = "desktop_native"
    # Jogo fora do Loengo (site do estúdio) que reporta a sessão com "Entrar com Loengo".
    STUDIO = "studio"


class SessionEndReason(StrEnum):
    QUIT = "quit"
    CRASH = "crash"
    KILLED = "killed"
    TIMEOUT = "timeout"


class UploadStatus(StrEnum):
    """Ciclo de vida de um upload de build (é também o estado do job no worker)."""

    PENDING_UPLOAD = "pending_upload"  # à espera que o cliente envie as partes
    UPLOADED = "uploaded"  # na fila do worker
    PROCESSING = "processing"  # reclamado por um worker
    READY = "ready"  # build criada, aguarda revisão
    REJECTED = "rejected"  # build inválida ou com malware
    FAILED = "failed"  # erro interno após várias tentativas
    EXPIRED = "expired"  # upload nunca concluído


class OrderStatus(StrEnum):
    PENDING = "pending"  # pedido enviado ao telemóvel; à espera da confirmação
    PAID = "paid"
    FAILED = "failed"  # recusado (cliente, saldo, processador…)
    EXPIRED = "expired"  # sem resposta do fornecedor dentro do prazo


class MembershipStatus(StrEnum):
    """Pedido de um criador para entrar num estúdio; o dono do estúdio aceita ou recusa."""

    PENDING = "pending"
    ACTIVE = "active"
    DENIED = "denied"
