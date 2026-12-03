import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPkMixin, str_enum
from app.db.enums import UploadStatus


class BuildUpload(UUIDPkMixin, TimestampMixin, Base):
    """Upload de uma build por um criador. A linha é também o job do worker:
    o worker reclama linhas `uploaded` com SELECT … FOR UPDATE SKIP LOCKED.
    """

    __tablename__ = "build_uploads"

    release_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("platform_releases.id", ondelete="CASCADE"), index=True
    )
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    version: Mapped[str] = mapped_column(String(64))
    # Parâmetros da build: web {entry_path, requires_cross_origin_isolation};
    # desktop {executable, args, working_dir, arch}.
    params: Mapped[dict[str, Any]] = mapped_column(JSONB)
    object_key: Mapped[str] = mapped_column(String(512))
    declared_size: Mapped[int] = mapped_column(BigInteger)
    part_size: Mapped[int] = mapped_column(BigInteger)
    multipart_upload_id: Mapped[str | None] = mapped_column(String(512))
    status: Mapped[UploadStatus] = mapped_column(
        str_enum(UploadStatus, "upload_status"),
        default=UploadStatus.PENDING_UPLOAD,
        server_default=UploadStatus.PENDING_UPLOAD,
    )
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Código estável do erro (ex.: "malware_detected", "unsafe_path") + detalhe legível.
    error: Mapped[str | None] = mapped_column(String(64))
    detail: Mapped[str | None] = mapped_column(Text)
    build_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("game_builds.id", ondelete="SET NULL")
    )

    __table_args__ = (
        Index(
            "ix_build_uploads_queue",
            "status",
            "created_at",
            postgresql_where=text("status IN ('uploaded', 'processing')"),
        ),
    )
