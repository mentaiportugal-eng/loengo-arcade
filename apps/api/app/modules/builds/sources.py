"""Leitura segura de builds enviadas por criadores (zip ou diretório).

Tudo o que vem de um upload é hostil até prova em contrário:
- caminhos validados com is_safe_relative_path (sem travessia, absolutos, nomes reservados);
- symlinks e entradas cifradas rejeitados;
- limites de nº de ficheiros, tamanho total/por ficheiro e rácio de compressão (zip bombs);
- o tamanho real descomprimido é contado em streaming e não pode exceder o declarado.
"""

import hashlib
import stat
import tempfile
import zipfile
from abc import ABC, abstractmethod
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import IO

from app.core.paths import is_safe_relative_path

MAX_FILES = 10_000
MAX_FILE_BYTES = 512 * 1024 * 1024
MAX_TOTAL_BYTES = 2 * 1024 * 1024 * 1024
MAX_COMPRESSION_RATIO = 200
_CHUNK = 1024 * 1024


class BuildValidationError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class SourceEntry:
    path: str  # caminho final relativo à raiz da build ("/" como separador), já validado
    size: int  # tamanho declarado
    original: str  # nome dentro do zip / caminho relativo no diretório
    executable: bool = False  # bit de execução Unix (relevante para builds Desktop)


@dataclass(frozen=True, slots=True)
class MaterializedFile:
    path: str
    size: int
    sha256: str
    executable: bool
    fileobj: IO[bytes]


def validate_entries(raw: list[tuple[str, int, bool]]) -> list[SourceEntry]:
    """Valida a lista (nome original, tamanho, executável) e calcula os caminhos finais."""
    if not raw:
        raise BuildValidationError("build is empty")
    if len(raw) > MAX_FILES:
        raise BuildValidationError(f"too many files (max {MAX_FILES})")

    # Muitos zips têm uma única pasta de topo ("MeuJogo/index.html"): remove-se.
    prefix = ""
    tops = {name.split("/", 1)[0] for name, _, _ in raw}
    if len(tops) == 1 and all("/" in name for name, _, _ in raw):
        prefix = next(iter(tops)) + "/"

    seen: set[str] = set()
    total = 0
    entries: list[SourceEntry] = []
    for original, size, executable in raw:
        path = original.removeprefix(prefix)
        if not is_safe_relative_path(path):
            raise BuildValidationError(f"unsafe path: {original!r}")
        key = path.lower()
        if key in seen:
            raise BuildValidationError(f"duplicate path (case-insensitive): {path!r}")
        seen.add(key)
        if size > MAX_FILE_BYTES:
            raise BuildValidationError(f"{path}: file too large")
        total += size
        if total > MAX_TOTAL_BYTES:
            raise BuildValidationError("build too large")
        entries.append(SourceEntry(path=path, size=size, original=original, executable=executable))
    return sorted(entries, key=lambda e: e.path)


class BuildSource(ABC):
    entries: list[SourceEntry]

    @abstractmethod
    def _open(self, entry: SourceEntry) -> IO[bytes]: ...

    @contextmanager
    def materialize(self, entry: SourceEntry) -> Iterator[MaterializedFile]:
        """Copia o ficheiro para um temporário, calculando SHA-256 e o tamanho real."""
        digest = hashlib.sha256()
        written = 0
        with tempfile.SpooledTemporaryFile(max_size=16 * 1024 * 1024) as tmp:
            with self._open(entry) as src:
                while chunk := src.read(_CHUNK):
                    written += len(chunk)
                    if written > entry.size:
                        raise BuildValidationError(f"{entry.path}: larger than declared size")
                    digest.update(chunk)
                    tmp.write(chunk)
            if written != entry.size:
                raise BuildValidationError(f"{entry.path}: size mismatch")
            tmp.seek(0)
            yield MaterializedFile(entry.path, written, digest.hexdigest(), entry.executable, tmp)


class ZipBuildSource(BuildSource):
    def __init__(self, zf: zipfile.ZipFile) -> None:
        self._zf = zf
        raw: list[tuple[str, int, bool]] = []
        for info in zf.infolist():
            if info.is_dir():
                continue
            if stat.S_ISLNK(info.external_attr >> 16):
                raise BuildValidationError(f"symlinks not allowed: {info.filename!r}")
            if info.flag_bits & 0x1:
                raise BuildValidationError(f"encrypted entries not allowed: {info.filename!r}")
            ratio = info.file_size / max(info.compress_size, 1)
            if info.file_size > _CHUNK and ratio > MAX_COMPRESSION_RATIO:
                raise BuildValidationError(f"suspicious compression ratio: {info.filename!r}")
            mode = info.external_attr >> 16
            raw.append((info.filename, info.file_size, bool(mode & 0o111)))
        self.entries = validate_entries(raw)

    def _open(self, entry: SourceEntry) -> IO[bytes]:
        return self._zf.open(entry.original)


class DirectoryBuildSource(BuildSource):
    def __init__(self, root: Path) -> None:
        self._root = root.resolve()
        raw: list[tuple[str, int, bool]] = []
        for path in sorted(self._root.rglob("*")):
            if path.is_symlink():
                raise BuildValidationError(f"symlinks not allowed: {path}")
            if path.is_file():
                st = path.stat()
                rel = path.relative_to(self._root).as_posix()
                raw.append((rel, st.st_size, bool(st.st_mode & 0o111)))
        self.entries = validate_entries(raw)

    def _open(self, entry: SourceEntry) -> IO[bytes]:
        path = (self._root / entry.original).resolve()
        if not path.is_relative_to(self._root):
            raise BuildValidationError(f"path escapes build root: {entry.original!r}")
        return path.open("rb")


@contextmanager
def open_build_source(path: Path) -> Iterator[BuildSource]:
    if path.is_dir():
        yield DirectoryBuildSource(path)
    elif zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as zf:
            yield ZipBuildSource(zf)
    else:
        raise BuildValidationError(f"not a directory or zip file: {path}")
