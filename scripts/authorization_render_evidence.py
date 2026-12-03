"""How GitHub renders an authorization line in contexts where a reader could disagree with it.

`--write` posts each text of `CASES` to the public Markdown endpoint (`gh api /markdown`, mode
`gfm`, read-only; needs network) and stores what came back in
`data/manifests/authorization_render_evidence.json`. Nothing here reads `DECISIONS.md`, grants
an access or builds an item. `tests/test_wave4_residual_audit.py` holds the stored texts to
`CASES` and compares the stored page with `contabench.frozen.read_decisions` (DECISIONS.md
D104). The file is evidence of what the endpoint returned at `fetched_at`; it is not rebuilt
offline, and a renderer that changes later is seen only at the next `--write`.
"""

from __future__ import annotations

import datetime as dt
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "manifests" / "authorization_render_evidence.json"
HEAD = "## 2026-12-09 — D900: An Entry Written for a Test\n"
LINE = "AUTHORIZES-TEST-FROZEN-ACCESS: D900 leak_probe"

# Each text ends an entry. The first two are the contexts the wave-4 verifier reported as
# granting although hidden on the page; the third is the form GitHub does typeset as math.
CASES: dict[str, str] = {
    "plain_line_of_its_own": f"{HEAD}\n{LINE}\n",
    "after_an_unclosed_code_span_and_a_blank_line": (
        f"{HEAD}\ntext `open\n\n{LINE}\n\nclose` text\n"
    ),
    "between_dollar_lines_with_blank_lines": f"{HEAD}\n$$\n\n{LINE}\n\n$$\n",
    "between_dollar_lines_without_blank_lines": f"{HEAD}\n$$\n{LINE}\n$$\n",
}


def paragraph_of_its_own(html: str) -> bool:
    """True when the rendered page holds the line as the whole content of one paragraph."""
    return any(f">{LINE}</p>" in row for row in html.split("\n"))


def render(text: str) -> str:
    done = subprocess.run(
        ["gh", "api", "--method", "POST", "/markdown", "-f", f"text={text}", "-f", "mode=gfm"],
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout


def main() -> int:
    if "--write" not in sys.argv[1:]:
        print("usage: authorization_render_evidence.py --write  (network)", file=sys.stderr)
        return 2
    cases = {}
    for name, text in CASES.items():
        html = render(text)
        cases[name] = {
            "text": text,
            "html": html,
            "line_is_a_paragraph_of_its_own": paragraph_of_its_own(html),
        }
    record = {
        "what": (
            "What POST /markdown (mode gfm) of api.github.com returned for each text. "
            "Evidence of the renderer at fetched_at; not rebuilt offline."
        ),
        "built_by": "scripts/authorization_render_evidence.py --write",
        "fetched_at": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "cases": cases,
    }
    OUT.write_text(json.dumps(record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for name, row in cases.items():
        print(f"{name}: paragraph of its own = {row['line_is_a_paragraph_of_its_own']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
