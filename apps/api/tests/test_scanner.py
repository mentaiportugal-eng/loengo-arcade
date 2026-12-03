import io
import socket
import struct
import threading
from collections.abc import Iterator

import pytest

from app.core.scanner import ClamdScanner, ScannerError, parse_clamd_response
from tests.fakes import EICAR


def test_parse_responses() -> None:
    assert parse_clamd_response("stream: OK").clean
    found = parse_clamd_response("stream: Win.Test.EICAR_HDB-1 FOUND")
    assert not found.clean
    assert found.signature == "Win.Test.EICAR_HDB-1"
    with pytest.raises(ScannerError):
        parse_clamd_response("INSTREAM size limit exceeded. ERROR")
    with pytest.raises(ScannerError):
        parse_clamd_response("")


@pytest.fixture
def fake_clamd() -> Iterator[tuple[int, list[bytes]]]:
    """Servidor que implementa INSTREAM: junta os blocos e responde como o clamd."""
    received: list[bytes] = []
    server = socket.create_server(("127.0.0.1", 0))
    port = server.getsockname()[1]

    def serve() -> None:
        while True:
            try:
                conn, _ = server.accept()
            except OSError:
                return
            with conn:
                command = b""
                while not command.endswith(b"\0"):
                    command += conn.recv(1)
                data = b""
                while True:
                    size = struct.unpack("!L", conn.recv(4, socket.MSG_WAITALL))[0]
                    if size == 0:
                        break
                    data += conn.recv(size, socket.MSG_WAITALL)
                received.append(data)
                reply = b"stream: Eicar-Signature FOUND\0" if EICAR in data else b"stream: OK\0"
                conn.sendall(reply)

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    yield port, received
    server.close()


def test_clamd_instream_protocol(fake_clamd: tuple[int, list[bytes]]) -> None:
    port, received = fake_clamd
    scanner = ClamdScanner("127.0.0.1", port, timeout_s=5)
    payload = b"a" * (3 * 1024 * 1024 + 7)  # vários blocos de 1 MiB
    assert scanner.scan(io.BytesIO(payload)).clean
    assert received[0] == payload
    result = scanner.scan(io.BytesIO(b"prefix" + EICAR))
    assert not result.clean and result.signature == "Eicar-Signature"


def test_clamd_unavailable_raises() -> None:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    with pytest.raises(ScannerError, match="unavailable"):
        ClamdScanner("127.0.0.1", port, timeout_s=2).scan(io.BytesIO(b"x"))
