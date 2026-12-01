"""Run the claims gate. `--write` first refreshes the generated claim register in docs/CLAIMS.md."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from contabench.audit import claims_gate as gate  # noqa: E402
from contabench.audit.positioning import replace_blocks  # noqa: E402


def main() -> int:
    if "--write" in sys.argv[1:]:
        claims = gate.load_claims()
        problems = gate.register_problems(claims)
        if problems:
            print("\n".join(problems), file=sys.stderr)
            return 1
        path = ROOT / "docs" / "CLAIMS.md"
        blocks = {"claim-register": gate.render_claim_table(claims)}
        path.write_text(replace_blocks(path.read_text(encoding="utf-8"), blocks), encoding="utf-8")
    problems = gate.gate_problems()
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1
    print("claims-gate: clean")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
