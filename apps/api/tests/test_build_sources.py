import hashlib
import io
import stat
import uuid
import zipfile
from pathlib import Path
from typing import IO

import pytest

from app.modules.builds.sources import BuildValidationError, ZipBuildSource, open_build_source
from app.modules.builds.web_publish import content_type_for, upload_web_build


def make_zip(files: dict[str, bytes], *, symlink: str | None = None) -> zipfile.ZipFile:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in files.items():
            zf.writestr(name, data)
        if symlink:
            info = zipfile.ZipInfo(symlink)
            info.external_attr = (stat.S_IFLNK | 0o777) << 16
            zf.writestr(info, "/etc/passwd")
    buffer.seek(0)
    return zipfile.ZipFile(buffer)


class FakeUploader:
    def __init__(self) -> None:
        self.objects: dict[str, tuple[bytes, str]] = {}

    def upload(self, key: str, fileobj: IO[bytes], content_type: str) -> None:
        self.objects[key] = (fileobj.read(), content_type)


def test_strips_single_top_level_folder() -> None:
    source = ZipBuildSource(make_zip({"MeuJogo/index.html": b"<html>", "MeuJogo/js/a.js": b"1"}))
    assert [e.path for e in source.entries] == ["index.html", "js/a.js"]


def test_nested_folder_with_same_name_is_not_confused() -> None:
    source = ZipBuildSource(make_zip({"Game/Game/index.html": b"a", "Game/index.html": b"b"}))
    assert [e.path for e in source.entries] == ["Game/index.html", "index.html"]
    with source.materialize(source.entries[1]) as f:
        assert f.fileobj.read() == b"b"


@pytest.mark.parametrize(
    "name",
    ["../evil.js", "a/../../evil.js", "/abs.js", "C:/win.js", "con.txt", "a\\b.js", "x/ "],
)
def test_rejects_unsafe_paths(name: str) -> None:
    with pytest.raises(BuildValidationError):
        ZipBuildSource(make_zip({"index.html": b"x", name: b"y"}))


def test_rejects_symlinks() -> None:
    with pytest.raises(BuildValidationError, match="symlink"):
        ZipBuildSource(make_zip({"index.html": b"x"}, symlink="link"))


def test_rejects_case_insensitive_duplicates() -> None:
    with pytest.raises(BuildValidationError, match="duplicate"):
        ZipBuildSource(make_zip({"index.html": b"x", "INDEX.html": b"y"}))


def test_rejects_zip_bomb_ratio() -> None:
    with pytest.raises(BuildValidationError, match="compression ratio"):
        ZipBuildSource(make_zip({"index.html": b"x", "zeros.bin": b"\0" * (8 * 1024 * 1024)}))


def test_rejects_empty_build() -> None:
    with pytest.raises(BuildValidationError, match="empty"):
        ZipBuildSource(make_zip({}))


def test_upload_hashes_and_sets_content_types() -> None:
    source = ZipBuildSource(
        make_zip({"index.html": b"<html>", "game.js": b"js", "game.wasm": b"\0asm"})
    )
    uploader = FakeUploader()
    build_id = uuid.uuid4()
    files = upload_web_build(
        source, uploader=uploader, slug="demo", build_id=build_id, entry_path="index.html"
    )
    assert {f.path: f.sha256 for f in files}["index.html"] == hashlib.sha256(b"<html>").hexdigest()
    assert uploader.objects[f"demo/{build_id}/game.wasm"][1] == "application/wasm"
    assert uploader.objects[f"demo/{build_id}/game.js"][1] == "text/javascript"
    assert uploader.objects[f"demo/{build_id}/index.html"] == (b"<html>", "text/html")


def test_upload_requires_entry_file() -> None:
    source = ZipBuildSource(make_zip({"main.html": b"x"}))
    with pytest.raises(BuildValidationError, match="not found"):
        upload_web_build(
            source,
            uploader=FakeUploader(),
            slug="d",
            build_id=uuid.uuid4(),
            entry_path="index.html",
        )


def test_directory_source_rejects_symlinks(tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text("x")
    (tmp_path / "link").symlink_to("/etc/passwd")
    with pytest.raises(BuildValidationError, match="symlink"), open_build_source(tmp_path):
        pass


def test_sample_game_is_a_valid_build() -> None:
    sample = Path(__file__).resolve().parents[1] / "samples" / "web" / "kianda-catch"
    with open_build_source(sample) as source:
        assert "index.html" in {e.path for e in source.entries}


def test_content_types() -> None:
    assert content_type_for("a/b.PCK") == "application/octet-stream"
    assert content_type_for("noext") == "application/octet-stream"
    assert content_type_for("x.css") == "text/css"
