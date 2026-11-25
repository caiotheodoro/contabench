"""Planalto HTML -> plain text in force (struck-through wording removed), and article lookup."""

from __future__ import annotations

import re
from html.parser import HTMLParser
from pathlib import Path

_ART = re.compile(r"^\W{0,3}Art\.\s*(\d+(?:\.\d{3})?)\s*[ºo°]?(-[A-Z])?\b", re.MULTILINE)
_BLOCK = {"p", "br", "div", "tr", "table", "li", "blockquote", "h1", "h2", "h3", "h4", "h5", "h6"}
_VOID = {"br", "img", "hr", "meta", "link", "input", "col", "wbr", "area", "base"}
_SKIP = {"script", "style", "head", "title"}
_STRUCK_TAGS = {"strike", "s", "del"}


class _InForce(HTMLParser):
    """Collects text, leaving out anything inside a struck-through element.

    Planalto marks superseded wording with <strike>, <s> or an inline line-through style, often
    nested inside the same paragraph as the wording in force.
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[tuple[str, bool]] = []
        self.out: list[str] = []

    def _hidden(self) -> bool:
        return any(flag for _, flag in self.stack)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _BLOCK:
            self.out.append("\n")
        if tag in _VOID:
            return
        if tag == "p":  # an unclosed <p> ends where the next one starts
            for idx in range(len(self.stack) - 1, -1, -1):
                if self.stack[idx][0] == "p":
                    del self.stack[idx:]
                    break
        style = (dict(attrs).get("style") or "").replace(" ", "").lower()
        struck = tag in _STRUCK_TAGS or tag in _SKIP or "line-through" in style
        self.stack.append((tag, struck))

    def handle_endtag(self, tag: str) -> None:
        if tag in _BLOCK:
            self.out.append("\n")
        for idx in range(len(self.stack) - 1, -1, -1):
            if self.stack[idx][0] == tag:
                del self.stack[idx:]
                break

    def handle_data(self, data: str) -> None:
        if not self._hidden():
            self.out.append(re.sub(r"\s+", " ", data))


def planalto_text(path: Path) -> str:
    """Decode a Planalto page and return the wording in force, one paragraph per line."""
    parser = _InForce()
    parser.feed(path.read_bytes().decode("cp1252", errors="replace"))
    text = "".join(parser.out).replace("\xa0", " ")
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in text.split("\n")]
    return "\n".join(ln for ln in lines if ln)


def articles(text: str) -> list[tuple[str, int, int]]:
    """(label, start, end) for every paragraph that opens an article, in document order."""
    hits = [
        (m.group(1).replace(".", "") + (m.group(2) or ""), m.start()) for m in _ART.finditer(text)
    ]
    return [
        (label, start, hits[i + 1][1] if i + 1 < len(hits) else len(text))
        for i, (label, start) in enumerate(hits)
    ]
