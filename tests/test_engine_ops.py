"""What js/engine_ops.js adds around the ported engines.

The byte order mark rule is upstream's decode_utf8_bom / safe_write_text(bom=),
which lives in its file handling rather than in clean_markdown or clean_html, so
the container parity suite never reaches it.
"""
from __future__ import annotations

import base64
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
NODE = shutil.which("node")
BOM = b"\xef\xbb\xbf"

pytestmark = pytest.mark.skipif(NODE is None, reason="needs node")


def _op(op: str, data: bytes | None = None, **args) -> dict:
    req: dict = {"op": op, "args": args}
    if data is not None:
        req["file"] = base64.b64encode(data).decode()
    proc = subprocess.run([NODE, str(ROOT / "tests" / "engine_ops_cli.js")],
                          input=json.dumps(req), capture_output=True, text=True, check=True)
    out = json.loads(proc.stdout)
    if "file" in out:
        out["file"] = base64.b64decode(out["file"])
    return out


@pytest.mark.parametrize("bom", [b"", BOM])
def test_markdown_bom_survives_and_does_not_hide_the_frontmatter(bom: bytes) -> None:
    src = bom + b"---\r\ntitle: Demo\r\ngenerator: Claude\r\n---\r\nBody\r\n"
    got = _op("cleanContainerFile", src, kind="markdown")
    assert got["file"] == bom + b"---\r\ntitle: Demo\r\n---\r\nBody\r\n"
    assert "frontmatter key: generator" in got["findings"]


@pytest.mark.parametrize("bom", [b"", BOM])
def test_html_bom_survives(bom: bytes) -> None:
    got = _op("cleanContainerFile", bom + b'<p data-ai="1">Hi</p>', kind="html")
    assert got["file"] == bom + b"<p>Hi</p>"


@pytest.mark.parametrize("bom", [b"", BOM])
def test_text_bom_survives_and_a_later_one_is_still_removed(bom: bytes) -> None:
    assert _op("cleanTextFile", bom + b"a" + BOM + b"b")["file"] == bom + b"ab"


def test_page_counts_korean_sentences() -> None:
    korean = "오늘은 맑다. 그래서 걸었다. 책도 읽었다."
    assert _op("stylometryScore", text=korean)["sentence_count"] == 3
