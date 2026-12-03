"""Duplos de teste: object storage em memória e antivírus falso."""

import io
from dataclasses import dataclass, field
from typing import IO

from app.core.scanner import ScanResult

EICAR = rb"X5O!P%@AP[4\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"


@dataclass
class FakeObjectStore:
    objects: dict[tuple[str, str], bytes] = field(default_factory=dict)
    multipart: dict[str, dict[int, bytes]] = field(default_factory=dict)
    content_types: dict[tuple[str, str], str] = field(default_factory=dict)

    def create_multipart(self, bucket: str, key: str) -> str:
        upload_id = f"mp-{len(self.multipart) + 1}"
        self.multipart[upload_id] = {}
        return upload_id

    def presign_part(
        self, bucket: str, key: str, upload_id: str, part_number: int, expires_s: int
    ) -> str:
        return f"https://s3.test/{bucket}/{key}?uploadId={upload_id}&partNumber={part_number}&X-Amz-Expires={expires_s}"

    # Simula o PUT do browser para o URL pré-assinado.
    def receive_part(self, upload_id: str, part_number: int, data: bytes) -> None:
        self.multipart[upload_id][part_number] = data

    def complete_multipart(self, bucket: str, key: str, upload_id: str) -> tuple[int, int]:
        parts = self.multipart.pop(upload_id)
        if not parts:
            return 0, 0
        data = b"".join(parts[n] for n in sorted(parts))
        self.objects[(bucket, key)] = data
        return len(parts), len(data)

    def list_parts(self, bucket: str, key: str, upload_id: str) -> list[tuple[int, int]]:
        return sorted((n, len(d)) for n, d in self.multipart[upload_id].items())

    def abort_multipart(self, bucket: str, key: str, upload_id: str) -> None:
        self.multipart.pop(upload_id, None)

    def download(self, bucket: str, key: str, fileobj: IO[bytes]) -> None:
        # Como o boto3 em ficheiros grandes: escreve partes fora de ordem com seek, pelo que
        # a posição final NÃO é o fim do ficheiro.
        data = self.objects[(bucket, key)]
        half = len(data) // 2
        fileobj.seek(half)
        fileobj.write(data[half:])
        fileobj.seek(0)
        fileobj.write(data[:half])

    def delete(self, bucket: str, key: str) -> None:
        self.objects.pop((bucket, key), None)

    def put(self, bucket: str, key: str, fileobj: IO[bytes], content_type: str) -> None:
        self.objects[(bucket, key)] = fileobj.read()
        self.content_types[(bucket, key)] = content_type

    def copy(self, src_bucket: str, key: str, dst_bucket: str) -> None:
        self.objects[(dst_bucket, key)] = self.objects[(src_bucket, key)]
        self.content_types[(dst_bucket, key)] = self.content_types.get((src_bucket, key), "")

    def keys(self, bucket: str) -> list[str]:
        return sorted(k for b, k in self.objects if b == bucket)


class FakeScanner:
    """Deteta a assinatura de teste EICAR em qualquer ponto do ficheiro (mesmo dentro do zip,
    desde que não comprimido — os testes usam ZIP_STORED para isso)."""

    def __init__(self) -> None:
        self.scanned = 0

    def scan(self, fileobj: IO[bytes]) -> ScanResult:
        self.scanned += 1
        data = fileobj.read()
        if EICAR in data:
            return ScanResult(clean=False, signature="Eicar-Test-Signature")
        return ScanResult(clean=True)


def make_zip(
    files: dict[str, bytes], *, stored: bool = False, executable: set[str] | None = None
) -> bytes:
    import zipfile

    buffer = io.BytesIO()
    mode = zipfile.ZIP_STORED if stored else zipfile.ZIP_DEFLATED
    with zipfile.ZipFile(buffer, "w", mode) as zf:
        for name, data in files.items():
            info = zipfile.ZipInfo(name)
            info.compress_type = mode
            info.external_attr = (0o100755 if name in (executable or set()) else 0o100644) << 16
            zf.writestr(info, data)
    return buffer.getvalue()
