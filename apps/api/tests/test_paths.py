"""Mesmos casos de packages/core/src/paths.test.ts: as duas implementações têm de concordar."""

import pytest

from app.core.paths import is_safe_relative_path


@pytest.mark.parametrize(
    "path",
    [
        "bin/Game.exe",
        "data/pak0.pck",
        "a",
        "Game_Data/Managed/Assembly-CSharp.dll",
        "nested/dir/file.v2.bin",
    ],
)
def test_accepts(path: str) -> None:
    assert is_safe_relative_path(path)


@pytest.mark.parametrize(
    "path",
    [
        "",
        "/etc/passwd",
        "../evil.exe",
        "bin/../../evil.exe",
        "./bin/game",
        "bin//game",
        "bin/",
        "bin\\game.exe",
        "C:/Windows/system32",
        "C:evil.exe",
        "bin/game\x00.exe",
        "CON",
        "bin/nul.txt",
        "COM¹",
        "bin/game.",
        "bin/game ",
        "bin/ga*me",
        "a/" * 300 + "b",
    ],
)
def test_rejects(path: str) -> None:
    assert not is_safe_relative_path(path)
