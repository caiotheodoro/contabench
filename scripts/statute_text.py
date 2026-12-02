"""Planalto HTML -> plain text in force (struck-through wording removed), and article lookup.

Also the hashes of a fetched page (`page_hashes`). planalto.gov.br sits behind an F5 load balancer
that appends one `<script id="f5_cspm">` element after `</html>`; it holds a token that is new on
every request and has a fixed length. Two fetches of an unchanged page therefore have the same
size and never the same SHA-256. The two normalised hashes below leave the token out.
"""

from __future__ import annotations

import hashlib
import re
from html.parser import HTMLParser
from pathlib import Path

_ART = re.compile(r"^\W{0,3}Art\.\s*(\d+(?:\.\d{3})?)\s*[ºo°]?(-[A-Z])?\b", re.MULTILINE)
_BLOCK = {"p", "br", "div", "tr", "table", "li", "blockquote", "h1", "h2", "h3", "h4", "h5", "h6"}
_VOID = {"br", "img", "hr", "meta", "link", "input", "col", "wbr", "area", "base"}
_SKIP = {"script", "style", "head", "title"}
_STRUCK_TAGS = {"strike", "s", "del"}
# The whole element goes, not only the token: its script body is F5's, not the page's.
_F5_BLOCK = re.compile(rb'<script id="f5_cspm">.*?</script>', re.DOTALL)
_F5_TOKEN = re.compile(rb"f5_p:'([A-P]+)'")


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


def strip_f5(raw: bytes) -> tuple[bytes, list[bytes]]:
    """The page bytes without the F5 element(s), and the elements removed.

    Nothing else is touched: no other script, no whitespace, no re-encoding.
    """
    return _F5_BLOCK.sub(b"", raw), _F5_BLOCK.findall(raw)


def text_in_force(raw: bytes) -> str:
    """Decode a Planalto page and return the wording in force, one paragraph per line."""
    parser = _InForce()
    parser.feed(raw.decode("cp1252", errors="replace"))
    text = "".join(parser.out).replace("\xa0", " ")
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in text.split("\n")]
    return "\n".join(ln for ln in lines if ln)


def planalto_text(path: Path) -> str:
    """`text_in_force` of a cached page. This is the text every excerpt is cut from."""
    return text_in_force(path.read_bytes())


def page_hashes(raw: bytes) -> dict:
    """Raw, token-stripped and text hashes of one fetched Planalto page.

    `raw` is the fetch as received and is not reproducible while the F5 element is served.
    `token_stripped` is the same bytes without the F5 element: it pins markup, struck-through
    wording and encoding, and depends on no parser. `text_in_force` is the UTF-8 text the corpus
    builder reads (`text_in_force`); it depends on this module and on `html.parser`.
    """
    stripped, blocks = strip_f5(raw)
    text = text_in_force(raw).encode("utf-8")
    tokens = [m.group(1) for block in blocks for m in _F5_TOKEN.finditer(block)]
    return {
        "raw": {"sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)},
        "f5": {
            "blocks": len(blocks),
            "block_bytes": sum(len(b) for b in blocks),
            "token_chars": sum(len(t) for t in tokens),
        },
        "token_stripped": {"sha256": hashlib.sha256(stripped).hexdigest(), "bytes": len(stripped)},
        "text_in_force": {
            "sha256": hashlib.sha256(text).hexdigest(),
            "bytes": len(text),
            "lines": text.count(b"\n") + 1 if text else 0,
        },
    }


def articles(text: str) -> list[tuple[str, int, int]]:
    """(label, start, end) for every paragraph that opens an article, in document order."""
    hits = [
        (m.group(1).replace(".", "") + (m.group(2) or ""), m.start()) for m in _ART.finditer(text)
    ]
    return [
        (label, start, hits[i + 1][1] if i + 1 < len(hits) else len(text))
        for i, (label, start) in enumerate(hits)
    ]
