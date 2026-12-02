"""Build `docs/EVIDENCE_MATRIX.md` and the slot tables of the fallback paper outline.

Both are read from committed files: the claim register, the prior-art sources and registry, the
planted-number report and `data/paper/fallback_outline.json`. A slot of the outline reads
"exists" only when every file, value or claim status it names is there today.

Without arguments the generated blocks are rewritten; `--check` fails if any is stale.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import freeze_tools  # noqa: E402

from contabench.audit import claims_gate as gate  # noqa: E402
from contabench.audit.positioning import (  # noqa: E402
    BLOCK,
    REGISTRY_PATH,
    SOURCES_PATH,
    load_json,
    replace_blocks,
    strip_generated,
)

MATRIX = "docs/EVIDENCE_MATRIX.md"
FREEZE = "docs/FREEZE.md"
OUTLINE = "docs/PAPER_OUTLINE_FALLBACK.md"
OUTLINE_DATA = "data/paper/fallback_outline.json"
MUTATION = "data/manifests/claims_gate_mutation.json"
NEEDS = {"evidence": "artifact evidence", "absence": "zero-hit queries", "prior_art": "prior art"}


def _source_index(sources: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {f"{s['kind']}:{s['id']}": s for s in sources["works"]}


def _work_name(key: str, src: dict[str, Any]) -> str:
    ref = f"arXiv:{src['id']}" if src["kind"] == "arxiv" else f"DOI {src['id']}"
    return f"{src['short_name']} ({ref})" if src.get("short_name") else ref


def _citing(claims: dict[str, Any], root: Path) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for rel in claims["gated_documents"]:
        hand = strip_generated((root / rel).read_text(encoding="utf-8"))
        for cid in sorted(set(gate.CLAIM_REF.findall(hand))):
            out.setdefault(cid, []).append(f"`{rel}`")
    return out


def render_claim_matrix(root: Path = ROOT) -> str:
    """One row per claim: what kind of evidence it has and how much of it a machine checks."""
    claims = gate.load_claims(root / "data" / "claims" / "claims.json")
    sources = _source_index(load_json(root / SOURCES_PATH.relative_to(ROOT)))
    mutation = root / MUTATION
    survivors: set[str] | None = None
    if mutation.exists():
        survivors = {s["claim"] for s in load_json(mutation)["claim_evidence"]["survivors"]}
    citing = _citing(claims, root)
    out = [
        "| Claim | Class | Status | Values read from artifacts | Files named without a value "
        "| Prior art (read depth) | Zero-hit queries | Planted wrong value | Cited in "
        "| Missing for `supported` |",
        "|---|---|---|---:|---:|---|---:|---|---|---|",
    ]
    for claim in claims["claims"]:
        evidence = claim.get("evidence", [])
        values = [e for e in evidence if "pointer" in e]
        depths: dict[str, int] = {}
        for key in claim.get("prior_art", []):
            depth = sources[key].get("read_depth", "abstract")
            depths[depth] = depths.get(depth, 0) + 1
        art = ", ".join(f"{n} {d}" for d, n in sorted(depths.items())) or "none"
        numeric = [v for v in gate.claim_values(claim, root) if gate.NUMBER.fullmatch(v)]
        if not numeric:
            planted = "no numeric value"
        elif survivors is None:
            planted = "not run"
        else:
            planted = "survived" if claim["id"] in survivors else "caught"
        if claim["status"] in ("supported", "retired"):
            missing = "nothing"
        else:
            missing = claim.get("blocked_on") or NEEDS[gate.CLASSES[claim["class"]]]
        out.append(
            f"| {claim['id']} | {claim['class']} | {claim['status']} | {len(values)} "
            f"| {len(evidence) - len(values)} | {art} | {len(claim.get('absence_queries', []))} "
            f"| {planted} | {', '.join(citing.get(claim['id'], [])) or 'none'} | {missing} |"
        )
    return "\n".join(out) + "\n"


def render_positioning_matrix(root: Path = ROOT) -> str:
    """One row per pair of a positioning claim and a work it is stated against."""
    claims = gate.load_claims(root / "data" / "claims" / "claims.json")
    sources_doc = load_json(root / SOURCES_PATH.relative_to(ROOT))
    sources, areas = _source_index(sources_doc), sources_doc["areas"]
    registry = load_json(root / REGISTRY_PATH.relative_to(ROOT))["works"]
    out = [
        "| Claim | Class | Work | Area | First posted | Read | Abstract sentences quoted |",
        "|---|---|---|---|---|---|---:|",
    ]
    for claim in claims["claims"]:
        for key in claim.get("prior_art", []):
            src = sources[key]
            out.append(
                f"| {claim['id']} | {claim['class']} | {_work_name(key, src)} "
                f"| {areas[src['area']]} | {registry[key].get('published') or 'not given'} "
                f"| {src.get('read_depth', 'abstract')} | {len(src.get('quotes', []))} |"
            )
    return "\n".join(out) + "\n"


def render_area_matrix(root: Path = ROOT) -> str:
    """Per survey area: how many works are registered, how they were read, how many a claim uses."""
    claims = gate.load_claims(root / "data" / "claims" / "claims.json")
    sources_doc = load_json(root / SOURCES_PATH.relative_to(ROOT))
    used = {key for claim in claims["claims"] for key in claim.get("prior_art", [])}
    out = [
        "| Area | Works registered | Read as abstract only | Read in full text "
        "| With a quoted sentence | Named by a claim | Claims naming a work of the area |",
        "|---|---:|---:|---:|---:|---:|---|",
    ]
    for area, title in sources_doc["areas"].items():
        works = [s for s in sources_doc["works"] if s["area"] == area]
        keys = {f"{s['kind']}:{s['id']}" for s in works}
        naming = [c["id"] for c in claims["claims"] if keys & set(c.get("prior_art", []))]
        out.append(
            f"| {title} | {len(works)} "
            f"| {sum(s.get('read_depth', 'abstract') == 'abstract' for s in works)} "
            f"| {sum(s.get('read_depth') == 'full_text' for s in works)} "
            f"| {sum(bool(s.get('quotes')) for s in works)} | {len(keys & used)} "
            f"| {', '.join(naming) or 'none'} |"
        )
    return "\n".join(out) + "\n"


def need_state(need: dict[str, Any], root: Path = ROOT) -> str | None:
    """None when the need is met today, otherwise what is missing."""
    if "path" in need:
        if not (root / need["path"]).exists():
            return f"`{need['path']}` is not in the tree"
        if "pointer" in need:
            try:
                value = gate.resolve_pointer(load_json(root / need["path"]), need["pointer"])
            except (KeyError, IndexError, ValueError, TypeError):
                return f"`{need['path']}` has no `{need['pointer']}`"
            if "equals" in need and value != need["equals"]:
                return f"`{need['path']}` `{need['pointer']}` is not `{json.dumps(need['equals'])}`"
        return None
    if "claim_supported" in need:
        claims = gate.load_claims(root / "data" / "claims" / "claims.json")["claims"]
        status = next((c["status"] for c in claims if c["id"] == need["claim_supported"]), None)
        return None if status == "supported" else f"{need['claim_supported']} is {status}"
    if "not_built" in need:
        return need["not_built"]
    raise ValueError(f"unknown need {need!r}")


def outline_problems(outline: dict[str, Any], root: Path = ROOT) -> list[str]:
    known = {c["id"] for c in gate.load_claims(root / "data" / "claims" / "claims.json")["claims"]}
    problems = []
    for section in outline["sections"]:
        for slot in section["slots"]:
            label = f"{section['id']}: {slot['slot']}"
            if not slot.get("claims") or not slot.get("needs"):
                problems.append(f"{label}: a slot names its claims and what it needs")
            problems += [f"{label}: unknown claim {c}" for c in slot["claims"] if c not in known]
            for need in slot.get("needs", []):
                if len(need.keys() & {"path", "claim_supported", "not_built"}) != 1:
                    problems.append(f"{label}: a need is a path, a claim or a thing not built")
    return problems


def render_outline_blocks(outline: dict[str, Any], root: Path = ROOT) -> dict[str, str]:
    blocks = {}
    for section in outline["sections"]:
        out = ["| Slot | Claim | Source | Today |", "|---|---|---|---|"]
        for slot in section["slots"]:
            missing = [m for m in (need_state(n, root) for n in slot["needs"]) if m]
            today = "missing: " + "; ".join(missing) if missing else "exists"
            claims = ", ".join(f"[{c}]" for c in slot["claims"])
            out.append(f"| {slot['slot']} | {claims} | {slot['source']} | {today} |")
        blocks[f"slots-{section['id']}"] = "\n".join(out) + "\n"
    return blocks


def all_blocks(root: Path = ROOT) -> dict[str, dict[str, str]]:
    outline = load_json(root / OUTLINE_DATA)
    return {
        MATRIX: {
            "claim-evidence-matrix": render_claim_matrix(root),
            "positioning-matrix": render_positioning_matrix(root),
            "area-matrix": render_area_matrix(root),
        },
        OUTLINE: render_outline_blocks(outline, root),
        FREEZE: {"freeze-readiness": freeze_tools.render_table(freeze_tools.readiness(root))},
    }


def problems(root: Path = ROOT) -> list[str]:
    found = outline_problems(load_json(root / OUTLINE_DATA), root)
    if found:
        return found
    for rel, blocks in all_blocks(root).items():
        text = (root / rel).read_text(encoding="utf-8")
        declared = {m.group("name") for m in BLOCK.finditer(text)}
        found += [f"{rel}: generated block {n!r} is missing" for n in blocks if n not in declared]
        found += [f"{rel}: unknown generated block {n!r}" for n in declared if n not in blocks]
        if not found and replace_blocks(text, blocks) != text:
            found.append(f"{rel}: a generated block is stale; run scripts/build_evidence_matrix.py")
    return found


def main() -> int:
    if "--check" not in sys.argv[1:]:
        for rel, blocks in all_blocks().items():
            path = ROOT / rel
            path.write_text(
                replace_blocks(path.read_text(encoding="utf-8"), blocks), encoding="utf-8"
            )
    found = problems()
    if found:
        print("\n".join(found), file=sys.stderr)
        return 1
    print("evidence-matrix: current")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
