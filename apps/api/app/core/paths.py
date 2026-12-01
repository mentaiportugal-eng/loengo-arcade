"""Validação de caminhos relativos de builds.

Espelho de packages/core/src/paths.ts: as duas implementações têm de aceitar e
rejeitar exatamente os mesmos caminhos (os testes de ambos usam os mesmos casos).
"""

import re

MAX_PATH_LENGTH = 512
MAX_SEGMENT_LENGTH = 255

_WINDOWS_RESERVED = re.compile(r"^(con|prn|aux|nul|com[0-9¹²³]|lpt[0-9¹²³])(\..*)?$", re.IGNORECASE)
_FORBIDDEN_CHARS = re.compile(r'[<>:"|?*\x00-\x1f\\]')


def is_safe_relative_path(path: str) -> bool:
    if not path or len(path) > MAX_PATH_LENGTH or path.startswith("/"):
        return False
    for segment in path.split("/"):
        if segment in ("", ".", ".."):
            return False
        if len(segment) > MAX_SEGMENT_LENGTH:
            return False
        if _FORBIDDEN_CHARS.search(segment) or _WINDOWS_RESERVED.match(segment):
            return False
        if segment.endswith((".", " ")):
            return False
    return True
