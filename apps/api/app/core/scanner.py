"""Antivírus: cliente mínimo do clamd (protocolo INSTREAM sobre TCP).

O ficheiro (o zip inteiro) é enviado em blocos; o clamd descomprime arquivos e
analisa o conteúdo. Respostas: "stream: OK", "stream: <assinatura> FOUND" ou "... ERROR".
"""

import socket
import struct
from dataclasses import dataclass
from typing import IO, Protocol

from app.core.config import Settings

_CHUNK = 1024 * 1024


@dataclass(frozen=True, slots=True)
class ScanResult:
    clean: bool
    signature: str | None = None


class ScannerError(RuntimeError):
    """O scan não pôde ser concluído (clamd indisponível, limite excedido…)."""


class Scanner(Protocol):
    def scan(self, fileobj: IO[bytes]) -> ScanResult: ...


class ClamdScanner:
    def __init__(self, host: str, port: int, timeout_s: float) -> None:
        self.host, self.port, self.timeout_s = host, port, timeout_s

    def scan(self, fileobj: IO[bytes]) -> ScanResult:
        try:
            with socket.create_connection((self.host, self.port), timeout=self.timeout_s) as sock:
                sock.sendall(b"zINSTREAM\0")
                while chunk := fileobj.read(_CHUNK):
                    sock.sendall(struct.pack("!L", len(chunk)) + chunk)
                sock.sendall(struct.pack("!L", 0))
                response = b""
                while not response.endswith(b"\0"):
                    data = sock.recv(4096)
                    if not data:
                        break
                    response += data
        except OSError as exc:
            raise ScannerError(f"clamd unavailable: {exc}") from exc
        return parse_clamd_response(response.rstrip(b"\0").decode(errors="replace"))

    def ping(self) -> bool:
        try:
            with socket.create_connection((self.host, self.port), timeout=5) as sock:
                sock.sendall(b"zPING\0")
                return sock.recv(16).rstrip(b"\0") == b"PONG"
        except OSError:
            return False


def parse_clamd_response(text: str) -> ScanResult:
    text = text.strip()
    if text.endswith(": OK"):
        return ScanResult(clean=True)
    if text.endswith(" FOUND"):
        signature = text.removeprefix("stream:").removesuffix(" FOUND").strip()
        return ScanResult(clean=False, signature=signature)
    raise ScannerError(f"clamd error: {text or 'empty response'}")


def scanner_from_settings(settings: Settings) -> Scanner | None:
    if settings.scanner == "none":
        return None
    return ClamdScanner(settings.clamd_host, settings.clamd_port, settings.clamd_timeout_s)
