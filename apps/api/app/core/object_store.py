"""Operações de object storage usadas pelo portal de criadores e pelo worker.

Interface pequena para que os testes usem um armazenamento em memória e a produção
use S3/R2/SeaweedFS. Métodos síncronos (boto3); nos endpoints chamam-se via to_thread.
"""

from __future__ import annotations

import contextlib
from functools import lru_cache
from typing import IO, TYPE_CHECKING, Protocol

from botocore.exceptions import ClientError

from app.core.storage import ensure_bucket, get_presign_client, get_s3_client
from app.modules.builds.web_publish import IMMUTABLE_CACHE

if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client


class ObjectStore(Protocol):
    def create_multipart(self, bucket: str, key: str) -> str: ...
    def presign_part(
        self, bucket: str, key: str, upload_id: str, part_number: int, expires_s: int
    ) -> str: ...
    def complete_multipart(self, bucket: str, key: str, upload_id: str) -> tuple[int, int]:
        """Conclui com as partes que o servidor recebeu. Devolve (nº de partes, tamanho)."""
        ...

    def abort_multipart(self, bucket: str, key: str, upload_id: str) -> None: ...
    def list_parts(self, bucket: str, key: str, upload_id: str) -> list[tuple[int, int]]:
        """Partes já recebidas: [(número, tamanho)]."""
        ...

    def download(self, bucket: str, key: str, fileobj: IO[bytes]) -> None: ...
    def delete(self, bucket: str, key: str) -> None: ...
    def put(self, bucket: str, key: str, fileobj: IO[bytes], content_type: str) -> None: ...
    def copy(self, src_bucket: str, key: str, dst_bucket: str) -> None:
        """Cópia server-side (mantém Content-Type e Cache-Control)."""
        ...


class S3ObjectStore:
    def __init__(self, client: S3Client, presign_client: S3Client) -> None:
        self._client = client
        self._presign = presign_client
        self._buckets: set[str] = set()

    def _bucket(self, bucket: str) -> str:
        if bucket not in self._buckets:
            ensure_bucket(self._client, bucket)
            self._buckets.add(bucket)
        return bucket

    def create_multipart(self, bucket: str, key: str) -> str:
        created = self._client.create_multipart_upload(Bucket=self._bucket(bucket), Key=key)
        return created["UploadId"]

    def presign_part(
        self, bucket: str, key: str, upload_id: str, part_number: int, expires_s: int
    ) -> str:
        return self._presign.generate_presigned_url(
            "upload_part",
            Params={"Bucket": bucket, "Key": key, "UploadId": upload_id, "PartNumber": part_number},
            ExpiresIn=expires_s,
        )

    def complete_multipart(self, bucket: str, key: str, upload_id: str) -> tuple[int, int]:
        parts = []
        paginator = self._client.get_paginator("list_parts")
        for page in paginator.paginate(Bucket=bucket, Key=key, UploadId=upload_id):
            parts.extend(page.get("Parts", []))
        if not parts:
            return 0, 0
        self._client.complete_multipart_upload(
            Bucket=bucket,
            Key=key,
            UploadId=upload_id,
            MultipartUpload={
                "Parts": [
                    {"PartNumber": p["PartNumber"], "ETag": p["ETag"]}
                    for p in sorted(parts, key=lambda p: p["PartNumber"])
                ]
            },
        )
        size = self._client.head_object(Bucket=bucket, Key=key)["ContentLength"]
        return len(parts), size

    def list_parts(self, bucket: str, key: str, upload_id: str) -> list[tuple[int, int]]:
        parts: list[tuple[int, int]] = []
        paginator = self._client.get_paginator("list_parts")
        for page in paginator.paginate(Bucket=bucket, Key=key, UploadId=upload_id):
            parts.extend((p["PartNumber"], p["Size"]) for p in page.get("Parts", []))
        return sorted(parts)

    def abort_multipart(self, bucket: str, key: str, upload_id: str) -> None:
        with contextlib.suppress(ClientError):  # já concluído/abortado
            self._client.abort_multipart_upload(Bucket=bucket, Key=key, UploadId=upload_id)

    def download(self, bucket: str, key: str, fileobj: IO[bytes]) -> None:
        self._client.download_fileobj(bucket, key, fileobj)

    def delete(self, bucket: str, key: str) -> None:
        self._client.delete_object(Bucket=bucket, Key=key)

    def copy(self, src_bucket: str, key: str, dst_bucket: str) -> None:
        self._client.copy_object(
            Bucket=self._bucket(dst_bucket),
            Key=key,
            CopySource={"Bucket": src_bucket, "Key": key},
            MetadataDirective="COPY",
        )

    def put(self, bucket: str, key: str, fileobj: IO[bytes], content_type: str) -> None:
        self._client.upload_fileobj(
            fileobj,
            self._bucket(bucket),
            key,
            ExtraArgs={"ContentType": content_type, "CacheControl": IMMUTABLE_CACHE},
        )


class StoreUploader:
    """Adapta um ObjectStore à interface Uploader da publicação de builds."""

    def __init__(self, store: ObjectStore, bucket: str) -> None:
        self._store, self._bucket = store, bucket

    def upload(self, key: str, fileobj: IO[bytes], content_type: str) -> None:
        self._store.put(self._bucket, key, fileobj, content_type)


@lru_cache
def get_object_store() -> ObjectStore:
    return S3ObjectStore(get_s3_client(), get_presign_client())
