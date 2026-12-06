import uuid
from datetime import datetime
from typing import Any

from app.db.enums import UploadStatus
from app.db.store import TimestampedDoc


class BuildUpload(TimestampedDoc):
    """Upload de uma build por um criador. O documento é também o job do worker:
    o worker reclama uploads `uploaded` numa transação.
    """

    collection = "build_uploads"

    release_id: uuid.UUID
    uploaded_by: uuid.UUID | None = None
    version: str
    # Parâmetros da build: web {entry_path, requires_cross_origin_isolation};
    # desktop {executable, args, working_dir, arch}.
    params: dict[str, Any]
    object_key: str
    declared_size: int
    part_size: int
    multipart_upload_id: str | None = None
    status: UploadStatus = UploadStatus.PENDING_UPLOAD
    attempts: int = 0
    locked_at: datetime | None = None
    # Código estável do erro (ex.: "malware_detected", "unsafe_path") + detalhe legível.
    error: str | None = None
    detail: str | None = None
    build_id: uuid.UUID | None = None
