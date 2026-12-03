import base64
import json
import uuid
from datetime import UTC, datetime

import pytest
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from app.core.signing import ManifestSigner, canonical_json, envelope
from app.db.enums import CpuArch, OperatingSystem
from app.modules.builds.desktop_publish import build_manifest
from app.modules.builds.sources import BuildValidationError
from app.modules.builds.web_publish import PublishedFile

FILES = [
    PublishedFile("bin/game", 10, "a" * 64),
    PublishedFile("lib/helper", 5, "b" * 64, executable=True),
    PublishedFile("data/x.pak", 20, "c" * 64),
]


def _manifest(**overrides: object) -> dict[str, object]:
    kwargs: dict[str, object] = {
        "game_id": uuid.uuid4(),
        "build_id": uuid.uuid4(),
        "version": "1.2.3",
        "os": OperatingSystem.LINUX,
        "arch": CpuArch.X86_64,
        "executable": "bin/game",
        "args": ["--launcher"],
        "working_dir": ".",
        "files": FILES,
        "min_launcher_version": "0.1.0",
        "created_at": datetime(2026, 12, 1, 10, 30, 15, 123456, tzinfo=UTC),
    }
    kwargs.update(overrides)
    return build_manifest(**kwargs)  # type: ignore[arg-type]


def test_manifest_shape() -> None:
    m = _manifest()
    assert m["schema"] == 1
    assert m["total_size"] == 35
    assert m["created_at"] == "2026-12-01T10:30:15Z"
    files = {f["path"]: f for f in m["files"]}  # type: ignore[attr-defined]
    assert [f["path"] for f in m["files"]] == ["bin/game", "data/x.pak", "lib/helper"]  # type: ignore[attr-defined]
    # O executável de entrada e ficheiros com bit +x ficam marcados.
    assert files["bin/game"]["executable"] is True
    assert files["lib/helper"]["executable"] is True
    assert "executable" not in files["data/x.pak"]


@pytest.mark.parametrize(
    "overrides",
    [
        {"executable": "bin/missing"},
        {"executable": "../escape"},
        {"working_dir": "../.."},
        {"os": OperatingSystem.ANDROID},
    ],
)
def test_manifest_rejects_invalid_input(overrides: dict[str, object]) -> None:
    with pytest.raises(BuildValidationError):
        _manifest(**overrides)


def test_canonical_json_is_deterministic() -> None:
    assert canonical_json({"b": 1, "a": [1, "é"]}) == '{"a":[1,"é"],"b":1}'.encode()


def test_signature_verifies_and_detects_tampering() -> None:
    key = Ed25519PrivateKey.generate()
    signed = ManifestSigner("k1", key).sign(_manifest())
    payload = base64.b64decode(signed.manifest)
    key.public_key().verify(base64.b64decode(signed.sig), payload)

    tampered = json.loads(payload)
    tampered["entry"]["executable"] = "data/x.pak"
    with pytest.raises(InvalidSignature):
        key.public_key().verify(base64.b64decode(signed.sig), canonical_json(tampered))


def test_envelope_from_stored_manifest_matches_original_signature() -> None:
    key = Ed25519PrivateKey.generate()
    manifest = _manifest()
    signed = ManifestSigner("k1", key).sign(manifest)
    # Simula o round-trip pela BD (JSONB → dict com outra ordem de chaves).
    stored = json.loads(json.dumps(manifest, sort_keys=False))
    rebuilt = envelope(dict(reversed(list(stored.items()))), signed.sig, signed.key_id)
    assert rebuilt == signed
