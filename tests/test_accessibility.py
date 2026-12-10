"""Static guards for the accessibility rules stated at the top of css/app.css.

They catch the regressions that are easy to make and hard to see: a colour used
outside the palette, a removed focus ring, small type, an icon without words.
They do not replace trying the page with a keyboard and a screen reader.
"""
from __future__ import annotations

import re
from html.parser import HTMLParser
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
CSS = re.sub(r"/\*.*?\*/", "", (ROOT / "css" / "app.css").read_text(encoding="utf-8"), flags=re.S)
HTML = (ROOT / "index.html").read_text(encoding="utf-8")
JS = (ROOT / "js" / "app.js").read_text(encoding="utf-8")


class _Page(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.tags: list[tuple[str, dict[str, str | None]]] = []
        self.feed(HTML)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tags.append((tag, dict(attrs)))


TAGS = _Page().tags
IDS = [a["id"] for _, a in TAGS if a.get("id")]


def test_font_is_atkinson_hyperlegible_and_self_hosted() -> None:
    assert re.search(r'--font-sans:\s*"Atkinson Hyperlegible"', CSS)
    urls = re.findall(r'url\("([^"]+)"\)', CSS)
    assert urls
    for u in urls:
        assert not u.startswith(("http", "//")), u
        assert (ROOT / "css" / u).resolve().is_file(), u
    assert (ROOT / "fonts" / "OFL.txt").is_file(), "the font licence must ship with the font"


def test_colours_come_from_the_palette() -> None:
    """Literal colours are allowed only in the two token blocks the contrast test reads."""
    rules = re.sub(r'(:root|\[data-theme="light"\])\s*\{.*?\n\}', "", CSS, flags=re.S)
    assert not re.findall(r":[^;{}]*#[0-9a-fA-F]{3,8}\b", rules)


def test_type_is_never_smaller_than_1rem() -> None:
    sizes = re.findall(r"font-size:\s*([\d.]+)(\w+)", CSS)
    assert sizes
    for n, unit in sizes:
        assert unit in ("rem", "em"), f"{n}{unit}: px ignores the browser font-size setting"
        if unit == "rem":
            assert float(n) >= 1, f"{n}rem"


def test_focus_ring_is_not_removed() -> None:
    for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", CSS):
        if re.search(r"outline:\s*(none\b|0(?![.\d]))", body):
            assert sel.strip() == "main:focus", sel


@pytest.mark.parametrize("status,style", [
    ("uncertain", "dashed"), ("unavailable", "dotted"), ("error", "double"),
])
def test_statuses_differ_without_colour(status: str, style: str) -> None:
    rule = re.search(rf"\.status-{status}\b[^{{]*\{{([^}}]*)\}}", CSS)
    assert rule and f"border-style: {style}" in rule.group(1)
    assert "STATUS_ICON" in JS


def test_structure() -> None:
    names = [t for t, _ in TAGS]
    assert names.count("h1") == 1
    assert len(IDS) == len(set(IDS)), "duplicate ids"
    levels = [int(t[1]) for t in names if re.fullmatch(r"h[1-6]", t)]
    for prev, cur in zip(levels, levels[1:]):
        assert cur <= prev + 1, f"heading jumps from h{prev} to h{cur}"


def test_references_resolve() -> None:
    for tag, a in TAGS:
        for attr in ("aria-describedby", "aria-labelledby", "aria-controls", "for"):
            for ref in (a.get(attr) or "").split():
                assert ref in IDS, f"<{tag}> {attr}={ref}"
        if tag == "use":
            assert (a["href"] or "")[1:] in IDS, a["href"]
    for name in re.findall(r'icon\("(\w+)"\)|withIcon\([^;]*?, "(\w+)"', JS):
        assert "i-" + (name[0] or name[1]) in IDS, name


def test_every_field_has_a_label() -> None:
    labelled = {a.get("for") for t, a in TAGS if t == "label"}
    wrapped = re.findall(r"<label[^>]*>(?:(?!</label>).)*", HTML, re.S)
    for tag, a in TAGS:
        if tag not in ("input", "select", "textarea") or "hidden" in a:
            continue
        ok = a.get("id") in labelled or "aria-label" in a or any(
            f'id="{a.get("id")}"' in w or f'value="{a.get("value")}"' in w for w in wrapped)
        assert ok, f"<{tag} id={a.get('id')}> has no label"
