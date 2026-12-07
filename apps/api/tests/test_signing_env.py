"""A chave que assina manifestos pode vir de uma variável de ambiente (PEM), sem ficheiro."""

from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from pydantic import SecretStr

from app.core.config import Settings
from app.core.signing import public_key_b64, signer_from_settings


def test_signer_reads_pem_from_env_before_the_file(tmp_path: Path) -> None:
    key = Ed25519PrivateKey.generate()
    pem = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()
    settings = Settings(
        manifest_signing_key=SecretStr(pem),
        manifest_signing_key_id="prod-1",
        manifest_signing_key_path=tmp_path / "nao-existe.pem",
    )
    signer = signer_from_settings(settings)
    assert signer.key_id == "prod-1"
    assert public_key_b64(signer.private_key) == public_key_b64(key)
