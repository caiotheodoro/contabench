"""The strict-parsing choices of issue 25, rehearsed on scratch copies; and the gate on a signature.

Offline; calls no model, builds no `test_frozen` item, scores no withdrawn row. DECISIONS.md D113.

`scripts/strict_json_decision_packages.py` (D096) reads the tree's data under each policy the
two open choices could take, with a refusal put on top of the tree's parsers. It changed no
parser and rehearsed no downstream step. This script does the part D096 left out, and still
makes no choice:

1. `rehearse` copies the working tree to a temporary directory once per scenario, writes the
   policy into the copy's parser (`set-policy`), and walks the migration there: the stored
   fields of the T1-Real rows, `contabench replay --rewrite-artifacts`, the README table,
   `make manifests`, `make arm-harness`, the pending pilot amendments, the paper's generated
   files. It records every file
   that moved and how, which cheap gates fail after the edit and after the migration, which
   focused tests fail, whether the edited parser reads a corpus exactly as the packet's policy
   does, and whether setting the tree's policy back and walking the same steps gives the first
   tree again byte for byte. `--write` writes `data/manifests/strict_json_migration_rehearsal.json`
   and the generated block of `docs/STRICT_JSON_MIGRATION.md`. Minutes; not part of validate.
2. `check` compares the bindings of that manifest (the files a rehearsal depends on) with the
   tree and rebuilds the document block. It reruns nothing. `rehearse` without `--write` reruns
   everything and compares bytes.
3. `status` says which policy each parser of this tree implements, by its source text and by
   what it reads.
4. `signoff-check` holds `data/manifests/strict_json_signoff.json` to the tree, the packet, the
   rehearsal and `DECISIONS.md`. The committed record is `unsigned`, and then the tree must
   implement the policies D096 calls the tree's. `signoff-template` prints the record and the
   line a signature would be. It writes nothing and signs nothing.
5. `apply` is the same walk on this tree. It refuses unless the tree is a copy without `.git`
   (`--scratch`) or `--decision` names an entry of `DECISIONS.md` that signs exactly the
   policies asked for.

A signature is a line of its own in a dated `DECISIONS.md` entry, written by the operator:

    SIGNS-STRICT-JSON: <entry id> amount_type=<policy> t1_real_envelope=<policy>

and it is withdrawn by a line `WITHDRAWS-STRICT-JSON: <entry id>` of its own. A sentence that
quotes the marker, a block quote, an indented line and a fenced block sign nothing. The gate
cannot tell who wrote the line.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
for extra in (ROOT / "src", ROOT / "scripts"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

MANIFEST_REL = "data/manifests/strict_json_migration_rehearsal.json"
RECORD_REL = "data/manifests/strict_json_signoff.json"
PACKET_REL = "data/manifests/strict_json_decision_packages.json"
DOC_REL = "docs/STRICT_JSON_MIGRATION.md"
DECISIONS_REL = "DECISIONS.md"
README_REL = "README.md"
AMENDMENTS_REL = "data/manifests/pilot_pending_amendments.json"
T1_DIR_REL = "results/t1_real"
BEGIN = "<!-- BEGIN GENERATED: strict-json-migration -->"
END = "<!-- END GENERATED: strict-json-migration -->"
DECISION = "DECISIONS.md D113"
SCHEMA_VERSION = 1
T1_HEADING = "### T1-Real"
SIGN_MARKER = "SIGNS-STRICT-JSON"
WITHDRAW_MARKER = "WITHDRAWS-STRICT-JSON"
AXES = ("amount_type", "t1_real_envelope")

# ---- the policies as source text -------------------------------------------------------------
# Each parser has one region. The first variant of each is the text of the tree; the others are
# what `set-policy` writes in its place. Nothing under `src` carries a policy name.

AMOUNT_FILE = "src/contabench/harness/api_runner.py"
_AMOUNT_TAIL = (
    "        tax_val = None if (abstained or raw_tax is None) else strict_json.amount(raw_tax)\n"
)
AMOUNT_VARIANTS: dict[str, str] = {
    "number_any": _AMOUNT_TAIL,
    "number_plain": (
        "        if not abstained and isinstance(raw_tax, Decimal):\n"
        "            # A number written with an exponent is not an amount; the text decides.\n"
        '            written = json.loads(candidate, parse_float=str)["primary_tax_brl"]\n'
        '            if "e" in written.lower():\n'
        '                raise ValueError("amount written with an exponent")\n' + _AMOUNT_TAIL
    ),
    "string_only": (
        "        if not abstained and raw_tax is not None and not isinstance(raw_tax, str):\n"
        '            raise ValueError("amount must be a decimal string")\n' + _AMOUNT_TAIL
    ),
}

ENVELOPE_FILE = "src/contabench/eval/t1_real.py"
_ENVELOPE_HEAD = "    try:\n        obj = strict_json.loads("
ENVELOPE_VARIANTS: dict[str, str] = {
    "first_to_last_brace": (
        '    match = re.search(r"\\{.*\\}", raw_text, re.S)\n'
        "    if not match:\n"
        "        return None, False\n" + _ENVELOPE_HEAD + "match.group(0))\n"
    ),
    "object_first_then_text": (
        "    text = raw_text.strip()\n"
        '    match = re.search(r"\\{.*\\}", text, re.S)\n'
        "    if not match:\n"
        "        return None, False\n"
        "    before, after = text[: match.start()].strip(), text[match.end() :].strip()\n"
        '    if before and not (before in ("```", "```json") and after.startswith("```")):\n'
        "        return None, False\n" + _ENVELOPE_HEAD + "match.group(0))\n"
    ),
    "one_object_bare_or_fenced": (
        "    cleaned = raw_text.strip()\n"
        '    fenced = re.fullmatch(r"```(?:json)?\\s*(\\{.*\\})\\s*```", cleaned, flags=re.DOTALL)\n'
        + _ENVELOPE_HEAD
        + "fenced.group(1) if fenced else cleaned)\n"
    ),
    "one_bare_object": _ENVELOPE_HEAD + "raw_text.strip())\n",
}
REGIONS: dict[str, tuple[str, dict[str, str]]] = {
    "amount_type": (AMOUNT_FILE, AMOUNT_VARIANTS),
    "t1_real_envelope": (ENVELOPE_FILE, ENVELOPE_VARIANTS),
}
TREE_POLICY = {axis: next(iter(variants)) for axis, (_, variants) in REGIONS.items()}

# Scenarios rehearsed: one policy moved at a time, then the pair that puts both readers on the
# envelope and the type the prompt asks for. `one_bare_object` is not rehearsed.
SCENARIOS: tuple[tuple[str, dict[str, str]], ...] = (
    ("amount_number_plain", {"amount_type": "number_plain"}),
    ("amount_string_only", {"amount_type": "string_only"}),
    ("envelope_object_first_then_text", {"t1_real_envelope": "object_first_then_text"}),
    ("envelope_one_object_bare_or_fenced", {"t1_real_envelope": "one_object_bare_or_fenced"}),
    (
        "string_only_and_one_object_bare_or_fenced",
        {"amount_type": "string_only", "t1_real_envelope": "one_object_bare_or_fenced"},
    ),
)
NOT_REHEARSED = {
    "t1_real_envelope=one_bare_object": (
        "its source variant is in the script and `status` recognises it; the packet lists it as "
        "needing a reason of its own, and no scenario walks it"
    ),
}
# The slow rebuild (the recollection plan carries the engine fingerprint) is walked in one
# scenario only; in the others the file is named as invalidated and left as it is.
SLOW_SCENARIO = "string_only_and_one_object_bare_or_fenced"

_ENV_DROP = ("OPENCODE_API_KEY", "CONTABENCH_API_KEY", "CONTABENCH_API_BASE_URL")

# Gates that take seconds and need no git. Run on the copy before anything, after the source
# edit alone, and after the migration.
GATES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("gold-check", ("-m", "typer", "contabench.cli", "run", "gold-hashes")),
    ("replay", ("-m", "typer", "contabench.cli", "run", "replay")),
    ("strict-json-packages-check", ("scripts/strict_json_decision_packages.py",)),
    ("strict-json-signoff-check", ("scripts/strict_json_migration.py", "signoff-check")),
    (
        "recollection-check STATE=both",
        ("scripts/recollection.py", "check", "--expect-state", "both"),
    ),
    ("pilot-amendments-check", ("scripts/strict_json_migration.py", "amendments", "--check")),
    ("withdrawal-check", ("scripts/pilot_withdrawal.py", "check")),
    ("paper-check", ("scripts/paper.py", "check")),
    ("claims-gate", ("scripts/check_claims.py",)),
    (
        "number-only-floor-check",
        (
            "-m",
            "typer",
            "contabench.cli",
            "run",
            "number-only-floor",
            "--out",
            "results/number_only_floor.json",
            "--check",
        ),
    ),
)
# Test files run on the copy after the migration (and once on an untouched copy). Not the
# suite: `tests/test_replay.py` and the two arm-harness files take minutes and their subject is
# walked as the steps `replay` and `arm-harness`.
FOCUSED_TESTS = (
    "tests/test_t1_real.py",
    "tests/test_strict_json_residuals.py",
    "tests/test_strict_json_decision_packages.py",
    "tests/test_claims.py",
    "tests/test_readme_figures.py",
    "tests/test_provenance.py",
    "tests/test_loss_and_calibration.py",
    "tests/test_contracts_wording.py",
    "tests/test_pilot_disclosure.py",
    "tests/test_raw_row_provenance.py",
    "tests/test_adversarial_validation.py",
)
# The first reads the committed manifest of this script, so a copy would test the rehearsal
# with the rehearsal before it; the others take minutes.
TESTS_NOT_RUN = (
    "tests/test_strict_json_migration.py",
    "tests/test_replay.py",
    "tests/test_arm_harnesses.py",
    "tests/test_arm_harness_hardening.py",
)
# Files a rehearsal depends on. `check` compares these and nothing else.
BOUND_FILES = (
    "scripts/strict_json_migration.py",
    "scripts/strict_json_decision_packages.py",
    AMOUNT_FILE,
    ENVELOPE_FILE,
    "src/contabench/harness/strict_json.py",
    PACKET_REL,
    "tests/test_strict_json_migration.py",
    *FOCUSED_TESTS,
)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def _jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(ln) for ln in path.read_text("utf-8").splitlines() if ln.strip()]


def _dump_rows(rows: Sequence[Mapping[str, Any]]) -> str:
    return "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)


# ---- which policy a tree implements -----------------------------------------------------------


def source_policy(root: Path, axis: str) -> str | None:
    """The policy whose variant is in the parser's source, once; `None` if none or several."""
    rel, variants = REGIONS[axis]
    text = (root / rel).read_text(encoding="utf-8")
    found = []
    for policy, variant in variants.items():
        # A variant that ends with the tree's text contains it; the longest match is the policy.
        if text.count(variant) == 1:
            found.append(policy)
    if not found:
        return None
    longest = max(found, key=lambda p: len(variants[p]))
    others = [p for p in found if p != longest and variants[p] not in variants[longest]]
    return None if others else longest


def set_policy(root: Path, axis: str, policy: str) -> bool:
    """Write `policy` into the parser's region. True when the file changed."""
    rel, variants = REGIONS[axis]
    current = source_policy(root, axis)
    if current is None:
        raise SystemExit(f"{rel}: the region of {axis} is not one of the known variants")
    if current == policy:
        return False
    path = root / rel
    text = path.read_text(encoding="utf-8")
    if text.count(variants[current]) != 1:
        raise SystemExit(f"{rel}: the region of {axis} is not there exactly once")
    path.write_text(text.replace(variants[current], variants[policy]), encoding="utf-8")
    return True


def _packet_probe_readings(packet: Mapping[str, Any], axis: str) -> dict[str, list[str]]:
    return {
        policy: [row["read_as"][policy] for row in packet[axis]["probes"]]
        for policy in packet[axis]["policies"]
    }


def _own_probe_readings(axis: str) -> list[str]:
    """What this tree's parser reads on the packet's probes, worded as the packet words it."""
    import strict_json_decision_packages as pk

    from contabench.eval import t1_real

    if axis == "amount_type":
        out = []
        for written, _ in pk.AMOUNT_PROBES:
            pred = pk._tree_prediction(f'{{"primary_tax_brl": {written}, "abstain": false}}')
            out.append(
                "unparsed"
                if not pred.parsed_ok
                else (
                    "no amount" if pred.predicted_tax_brl is None else str(pred.predicted_tax_brl)
                )
            )
        return out
    out = []
    for text, _ in pk.T1_PROBES:
        code, abstained = t1_real.parse_ncm(text)
        out.append(
            "unparsed"
            if code is None and not abstained
            else f"{code or 'no code'}{', abstained' if abstained else ''}"
        )
    return out


def behaviour_policy(root: Path, axis: str) -> list[str]:
    """Policies of the committed packet whose probe column this tree's parser reproduces."""
    packet = json.loads((root / PACKET_REL).read_text(encoding="utf-8"))
    own = _own_probe_readings(axis)
    return [p for p, column in _packet_probe_readings(packet, axis).items() if column == own]


def tree_status(root: Path = ROOT) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for axis in AXES:
        by_source, by_behaviour = source_policy(root, axis), behaviour_policy(root, axis)
        out[axis] = {
            "by_source": by_source,
            "by_behaviour_on_the_packet_probes": by_behaviour,
            "agree": by_source is not None and by_behaviour == [by_source],
        }
    return out


# ---- steps that act on a tree -----------------------------------------------------------------


def migrate_rows(root: Path, write: bool) -> dict[str, Any]:
    """Stored `predicted_ncm_8` and `abstained` of every T1-Real row, set to what this tree's
    `parse_ncm` reads in the row's unchanged `raw_text`. No other byte of a row file moves."""
    from contabench.eval import t1_real

    out: dict[str, Any] = {}
    for path in sorted((root / T1_DIR_REL).glob("*.jsonl")):
        rows = _jsonl(path)
        if _dump_rows(rows) != path.read_text(encoding="utf-8"):
            raise SystemExit(f"{path.name}: not the serialisation this script writes; not touched")
        moved = []
        for row in rows:
            reading = t1_real.parse_ncm(row["raw_text"])
            if reading != (row["predicted_ncm_8"], row["abstained"]):
                moved.append(row["ruling_id"])
                row["predicted_ncm_8"], row["abstained"] = reading
        if moved and write:
            path.write_text(_dump_rows(rows), encoding="utf-8")
        out[path.name] = {
            "n_rows": len(rows),
            "n_rows_moved": len(moved),
            "ruling_ids": sorted(moved),
        }
    return out


def readme_t1_rows(root: Path) -> dict[tuple[str, str, str], str]:
    """The README T1-Real table rows the summaries give, in the cells `tests/test_claims.py` reads."""
    rows: dict[tuple[str, str, str], str] = {}
    for path in sorted((root / T1_DIR_REL).glob("*_summary.json")):
        summary = json.loads(path.read_text(encoding="utf-8"))
        for stratum, block in summary["strata"].items():
            cells = [
                f"`{summary['model_id']}`",
                f"`{summary['split']}`",
                f"`{stratum}`",
                f"`{block['n_items']}`",
                f"`{block['n_unparseable']}`",
            ]
            for level in ("chapter_2", "heading_4", "subheading_6", "ncm_8"):
                cell = block[level]
                cells.append(f"`{cell['mean']:.4f}` [{cell['ci_low']:.2f}, {cell['ci_high']:.2f}]")
            rows[(summary["model_id"], summary["split"], stratum)] = "| " + " | ".join(cells) + " |"
    return rows


def _t1_section_span(readme: str) -> tuple[int, int]:
    start = readme.index(T1_HEADING)
    ends = [readme.find(mark, start + len(T1_HEADING)) for mark in ("\n## ", "\n### ", "\n---")]
    ends = [end for end in ends if end != -1]
    return start, (min(ends) if ends else len(readme))


def readme_table(root: Path, write: bool) -> dict[str, Any]:
    """Rewrite the data rows of the README T1-Real table from the summaries. Prose is not touched."""
    path = root / README_REL
    readme = path.read_text(encoding="utf-8")
    start, end = _t1_section_span(readme)
    wanted = readme_t1_rows(root)
    lines, changed, seen = readme[start:end].split("\n"), [], set()
    for i, line in enumerate(lines):
        if not line.startswith("| `"):
            continue
        cells = [c.strip().strip("`") for c in line.strip().strip("|").split("|")]
        key = (cells[0], cells[1], cells[2])
        seen.add(key)
        if key not in wanted:
            raise SystemExit(f"README T1-Real row without a summary: {key}")
        if wanted[key] != line:
            changed.append({"row": list(key), "was": line, "becomes": wanted[key]})
            lines[i] = wanted[key]
    if seen != set(wanted):
        raise SystemExit("README T1-Real table lacks a row of a summary; add it by hand")
    if changed and write:
        path.write_text(readme[:start] + "\n".join(lines) + readme[end:], encoding="utf-8")
    return {"n_rows": len(wanted), "n_rows_changed": len(changed), "rows_changed": changed}


def _py(root: Path, args: Sequence[str], timeout: int = 3600) -> subprocess.CompletedProcess[str]:
    env = {k: v for k, v in os.environ.items() if k not in _ENV_DROP}
    env["PYTHONPATH"] = "src"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return subprocess.run(
        [sys.executable, *args],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def amendments(root: Path, check: bool) -> int:
    """`scripts/recollection.py amend` for every decision the amendment file already names."""
    decisions = [
        entry["decision"]
        for entry in json.loads((root / AMENDMENTS_REL).read_text(encoding="utf-8"))["amendments"]
    ]
    worst = 0
    for decision in decisions:
        args = ["scripts/recollection.py", "amend", "--decision", decision]
        done = _py(root, args + (["--check"] if check else []))
        print(
            f"amend {decision}: rc {done.returncode}: {(done.stdout or done.stderr).strip()[-200:]}"
        )
        worst = max(worst, done.returncode)
    return worst


# (name, arguments to the interpreter, what it is). `self:` steps are functions of this file.
def migration_steps(slow: bool) -> list[tuple[str, tuple[str, ...]]]:
    steps: list[tuple[str, tuple[str, ...]]] = [
        ("migrate-rows", ("scripts/strict_json_migration.py", "migrate-rows", "--write")),
        (
            "replay --rewrite-artifacts",
            ("-m", "typer", "contabench.cli", "run", "replay", "--rewrite-artifacts"),
        ),
        ("readme-table", ("scripts/strict_json_migration.py", "readme-table", "--write")),
        ("gold-hashes --write", ("-m", "typer", "contabench.cli", "run", "gold-hashes", "--write")),
        (
            "replay --write-receipt",
            ("-m", "typer", "contabench.cli", "run", "replay", "--write-receipt"),
        ),
        ("arm-harness", ("-m", "typer", "contabench.cli", "run", "arm-harness")),
        ("pilot amendments", ("scripts/strict_json_migration.py", "amendments")),
        ("paper build", ("scripts/paper.py", "build")),
    ]
    if slow:
        steps.append(("recollection-plan", ("scripts/recollection_plan.py", "build")))
    return steps


def walk(root: Path, slow: bool) -> list[dict[str, Any]]:
    out = []
    for name, args in migration_steps(slow):
        done = _py(root, args)
        out.append({"step": name, "rc": done.returncode})
        if done.returncode != 0:
            out[-1]["last_output"] = (done.stdout + done.stderr).strip()[-600:]
    return out


# ---- signature --------------------------------------------------------------------------------

_HEADING = re.compile(r"^## (\d{4}-\d{2}-\d{2}) — (D\d{3}):", re.MULTILINE)
_SIGN_LINE = re.compile(
    rf"{SIGN_MARKER}: (D\d{{3}}) amount_type=([a-z_]+) t1_real_envelope=([a-z_]+)"
)
# The withdrawing marker followed by an entry id, wherever on a line it stands (D121).
_WITHDRAWS_ANYWHERE = re.compile(rf"{WITHDRAW_MARKER}:?[ \t]*`?(D\d{{3}})")


def read_signatures(decisions_text: str) -> dict[str, Any]:
    """Signing and withdrawing lines of `DECISIONS.md`, read on the page (D094, D107, D121).

    A signing line counts only as a whole line at column 0 inside the entry it names, and only
    where the reader of the authorization line (`contabench.frozen`) would let a grant stand:
    not in a fence, an HTML comment or block, a math block, below a code span left open, as
    the continuation of the text above it, or under an entry id that heads two entries. A
    withdrawal withdraws wherever its marker and an entry id stand on one line, hidden or not,
    quoted or not: a refusal costs a rewritten entry, a signature that stands after its
    withdrawal moves a parser. Returns the signatures in force (not withdrawn), the withdrawn
    entry ids, and the lines that carry a marker and neither sign nor withdraw.
    """
    from contabench import frozen

    signed: dict[str, dict[str, str]] = {}
    withdrawn: list[str] = []
    ignored: list[str] = []
    page = frozen._page(decisions_text)
    duplicates = set(frozen.read_decisions(decisions_text).duplicate_ids)
    starts = [
        (decisions_text.count("\n", 0, start), ident)
        for ident, start, _ in frozen._entry_spans(decisions_text)
    ]
    entry, heading, nxt = "", None, 0
    for index, line in enumerate(page):
        while nxt < len(starts) and starts[nxt][0] <= index:
            heading, entry = starts[nxt]
            nxt += 1
        body = line.body
        if SIGN_MARKER not in body and WITHDRAW_MARKER not in body:
            continue
        gone = _WITHDRAWS_ANYWHERE.findall(body)
        withdrawn += gone
        if WITHDRAW_MARKER in body and not gone:
            ignored.append(body.strip()[:120])
        if SIGN_MARKER not in body:
            continue
        sign = _SIGN_LINE.fullmatch(body)
        parts = {"indent": "", "bullet": None, "label": None, "id": entry}
        if (
            sign is None
            or sign.group(1) != entry
            or entry in duplicates
            or sign.group(1) in signed  # a second line in one entry signs nothing more
            or frozen._grant_problem(page, index, parts, heading) is not None  # type: ignore[arg-type]
        ):
            ignored.append(body.strip()[:120])
        else:
            signed[sign.group(1)] = {AXES[0]: sign.group(2), AXES[1]: sign.group(3)}
    in_force = {d: c for d, c in signed.items() if d not in withdrawn}
    return {"in_force": in_force, "withdrawn": sorted(set(withdrawn)), "ignored": ignored}


def signing_line(choice: Mapping[str, str], decision: str = "<entry id>") -> str:
    return f"{SIGN_MARKER}: {decision} " + " ".join(f"{axis}={choice[axis]}" for axis in AXES)


RECORD_KEYS = (
    "schema_version",
    "what",
    "issue",
    "status",
    "choices",
    "consequences",
    "bound_to",
    "decision",
    "signed_on",
)


def unsigned_record() -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "what": (
            "the operator's signature on the two strict-parsing choices of ISSUES.md issue 25: "
            "one policy for the type of an amount and one for the envelope of a T1-Real answer; "
            "held to the tree, the packet and the rehearsal by scripts/strict_json_migration.py "
            "signoff-check"
        ),
        "issue": "ISSUES.md issue 25",
        "status": "unsigned",
        "choices": {axis: None for axis in AXES},
        "consequences": None,
        "bound_to": None,
        "decision": None,
        "signed_on": None,
    }


def render_json(value: Any) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False) + "\n"


def consequences(choice: Mapping[str, str], packet: Mapping[str, Any]) -> dict[str, Any]:
    """What the committed packet says the two policies move. A signed record must carry this."""
    t1 = packet["t1_real_envelope"]["totals"]["per_policy"][choice["t1_real_envelope"]]
    pilot = packet["amount_type"]["collected_answers"]["rows_read_differently_from_the_tree"]
    return {
        "t1_real_rows_whose_stored_reading_moves": t1["n_rows_whose_stored_reading_moves"],
        "t1_real_summary_values_changed": t1["n_summary_values_changed"],
        "t1_real_runs_with_a_changed_summary": t1["n_runs_with_a_changed_summary"],
        "withdrawn_pilot_rows_read_differently": pilot[choice["amount_type"]],
    }


def template(choice: Mapping[str, str], root: Path = ROOT) -> dict[str, Any]:
    packet = json.loads((root / PACKET_REL).read_text(encoding="utf-8"))
    for axis in AXES:
        if choice[axis] not in REGIONS[axis][1]:
            raise SystemExit(f"{axis}: no policy {choice[axis]!r}")
    record = unsigned_record()
    record.update(
        status="signed",
        choices=dict(choice),
        consequences=consequences(choice, packet),
        bound_to={
            "packet_sha256": _sha(root / PACKET_REL),
            "rehearsal_sha256": (
                _sha(root / MANIFEST_REL) if (root / MANIFEST_REL).exists() else None
            ),
        },
        decision="<entry id>",
        signed_on="<date of the entry>",
    )
    return record


def check_record(
    record: Any,
    *,
    status: Mapping[str, Any],
    packet: Mapping[str, Any],
    packet_sha256: str,
    rehearsal: Mapping[str, Any] | None,
    rehearsal_sha256: str | None,
    decisions_text: str,
) -> list[str]:
    """Why the record does not hold; empty when it does."""
    problems: list[str] = []
    if not isinstance(record, dict) or tuple(record) != RECORD_KEYS:
        return [f"the record's keys are not {list(RECORD_KEYS)}"]
    signatures = read_signatures(decisions_text)
    implemented = {axis: status[axis]["by_source"] for axis in AXES}
    for axis in AXES:
        if not status[axis]["agree"]:
            problems.append(
                f"{axis}: the parser's source ({status[axis]['by_source']}) and what it reads on "
                f"the packet's probes ({status[axis]['by_behaviour_on_the_packet_probes']}) do "
                "not name one policy"
            )
    if record["status"] == "unsigned":
        if record != unsigned_record():
            problems.append("an unsigned record carries something other than the empty record")
        for axis in AXES:
            if implemented[axis] != TREE_POLICY[axis]:
                problems.append(
                    f"{axis}: the tree implements {implemented[axis]} and nobody signed it; "
                    f"an unsigned tree reads as {TREE_POLICY[axis]}"
                )
        if signatures["in_force"]:
            problems.append(
                f"DECISIONS.md signs {sorted(signatures['in_force'])} and the record is unsigned"
            )
        return problems
    if record["status"] != "signed":
        return [*problems, f"status is {record['status']!r}; it is `unsigned` or `signed`"]
    choice = record["choices"]
    if not isinstance(choice, dict) or tuple(choice) != AXES:
        return [*problems, f"choices does not name exactly {list(AXES)}"]
    for axis in AXES:
        if choice[axis] not in REGIONS[axis][1]:
            problems.append(f"{axis}: {choice[axis]!r} is not a policy of the packet")
        elif implemented[axis] != choice[axis]:
            problems.append(
                f"{axis}: signed as {choice[axis]} and the tree implements {implemented[axis]}"
            )
    if problems:
        return problems
    decision = record["decision"]
    if not isinstance(decision, str) or not re.fullmatch(r"D\d{3}", decision):
        problems.append("decision is not an entry id")
    elif decision in signatures["withdrawn"]:
        problems.append(f"the signature of {decision} is withdrawn in DECISIONS.md")
    elif signatures["in_force"].get(decision) != choice:
        problems.append(
            f"{decision} has no signing line of its own for these policies: "
            f"`{signing_line(choice, decision)}`"
        )
    if len(signatures["in_force"]) > 1:
        problems.append(f"more than one signature in force: {sorted(signatures['in_force'])}")
    dated = dict((d, date) for date, d in _HEADING.findall(decisions_text))
    if isinstance(decision, str) and record["signed_on"] != dated.get(decision):
        problems.append("signed_on is not the date of the entry's heading")
    # The consequences are the packet's at the time of signing. After the migration the packet
    # is a record of its date: its figures are held by the hash, not rebuilt on the new tree.
    bound = record["bound_to"]
    if not isinstance(bound, dict) or tuple(bound) != ("packet_sha256", "rehearsal_sha256"):
        problems.append("bound_to does not name the packet and the rehearsal")
    else:
        if bound["packet_sha256"] != packet_sha256:
            problems.append("the packet is not the one the record was signed against")
        if bound["rehearsal_sha256"] != rehearsal_sha256:
            problems.append("the rehearsal is not the one the record was signed against")
    if record["consequences"] != consequences(choice, packet):
        problems.append("consequences are not what the packet gives for these policies")
    moved = any(choice[axis] != TREE_POLICY[axis] for axis in AXES)
    if moved and rehearsal is None:
        problems.append("no rehearsal manifest is committed; a pair that moves a parser needs one")
    elif moved:
        walked = [s for s in rehearsal["scenarios"] if _full_choice(s["policies"]) == dict(choice)]
        if not walked:
            problems.append("no scenario of the rehearsal walks this pair of policies")
        elif not all(_scenario_held(s) for s in walked):
            problems.append("the rehearsal of this pair did not hold")
    return problems


def _full_choice(partial: Mapping[str, str]) -> dict[str, str]:
    return {axis: partial.get(axis, TREE_POLICY[axis]) for axis in AXES}


def _scenario_held(scenario: Mapping[str, Any]) -> bool:
    return bool(
        scenario["parser_equals_the_packet_policy"]["equal"]
        and scenario["reversal"]["tree_restored_byte_for_byte"]
        and all(step["rc"] == 0 for step in scenario["steps"])
        and all(step["rc"] == 0 for step in scenario["reversal"]["steps"])
    )


def check_tree(root: Path = ROOT) -> tuple[str, list[str]]:
    record = json.loads((root / RECORD_REL).read_text(encoding="utf-8"))
    packet_path, manifest_path = root / PACKET_REL, root / MANIFEST_REL
    rehearsal = json.loads(manifest_path.read_text("utf-8")) if manifest_path.exists() else None
    problems = check_record(
        record,
        status=tree_status(root),
        packet=json.loads(packet_path.read_text(encoding="utf-8")),
        packet_sha256=_sha(packet_path),
        rehearsal=rehearsal,
        rehearsal_sha256=_sha(manifest_path) if rehearsal is not None else None,
        decisions_text=(root / DECISIONS_REL).read_text(encoding="utf-8"),
    )
    return (record.get("status", "?") if isinstance(record, dict) else "?"), problems


# ---- the rehearsal ----------------------------------------------------------------------------


def tree_files(root: Path = ROOT) -> list[str]:
    """Tracked files and untracked files git does not ignore, as the working tree has them."""
    if not (root / ".git").exists():
        raise SystemExit("the rehearsal copies a git working tree; this is a copy")
    out = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=root,
        capture_output=True,
        check=True,
    ).stdout.decode("utf-8")
    return sorted(rel for rel in out.split("\0") if rel and (root / rel).is_file())


def copy_tree(dest: Path, files: Sequence[str], root: Path = ROOT) -> None:
    for rel in files:
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / rel, target)


def hash_tree(root: Path) -> dict[str, str]:
    out = {}
    for path in sorted(root.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts and ".pytest_cache" not in path.parts:
            out[str(path.relative_to(root))] = _sha(path)
    return out


def run_gates(root: Path) -> dict[str, int]:
    return {name: _py(root, args).returncode for name, args in GATES}


_FAILED = re.compile(r"^(?:FAILED|ERROR) (\S+)", re.MULTILINE)


def run_tests(root: Path) -> dict[str, Any]:
    present = [rel for rel in FOCUSED_TESTS if (root / rel).exists()]
    done = _py(
        root, ["-m", "pytest", "-q", "-rfE", "--no-header", "-p", "no:cacheprovider", *present]
    )
    failed = sorted({m.split(" ")[0] for m in _FAILED.findall(done.stdout)})
    if done.returncode not in (0, 1):
        raise SystemExit(f"pytest did not run on the copy:\n{(done.stdout + done.stderr)[-1500:]}")
    # A parametrised id may hold spaces; the test is named up to its bracket.
    return {"rc": done.returncode, "failed": sorted({f.split("[")[0] for f in failed})}


def _leaves(value: Any, prefix: str = "") -> dict[str, Any]:
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for key, inner in value.items():
            out.update(_leaves(inner, f"{prefix}.{key}" if prefix else str(key)))
        return out
    if isinstance(value, list):
        out = {}
        for i, inner in enumerate(value):
            out.update(_leaves(inner, f"{prefix}[{i}]"))
        return out
    return {prefix: value}


_HEX64 = re.compile(r"[0-9a-f]{64}")


def describe_move(rel: str, before: bytes, after: bytes) -> dict[str, Any]:
    """How a file moved, in terms that do not depend on files outside the rehearsal's bindings."""
    out: dict[str, Any] = {"path": rel}
    if rel.endswith(".jsonl"):
        a, b = before.decode().splitlines(), after.decode().splitlines()
        out["kind"] = "rows"
        out["n_rows"] = len(b)
        out["n_rows_changed"] = sum(x != y for x, y in zip(a, b, strict=True))
        fields = set()
        for x, y in zip(a, b, strict=True):
            if x != y:
                rx, ry = json.loads(x), json.loads(y)
                fields |= {k for k in rx if rx[k] != ry.get(k)}
        out["fields_changed"] = sorted(fields)
        out["sha256_after"] = sha256_bytes(after)
    elif rel.endswith(".json"):
        la, lb = _leaves(json.loads(before)), _leaves(json.loads(after))
        changed = sorted(k for k in set(la) | set(lb) if la.get(k) != lb.get(k))
        digests = [
            k
            for k in changed
            if all(isinstance(v, str) and _HEX64.fullmatch(v) for v in (la.get(k), lb.get(k)))
        ]
        out["kind"] = "json"
        out["n_values_changed"] = len(changed)
        out["n_of_them_sha256_digests"] = len(digests)
        out["values_changed_other_than_digests"] = [k for k in changed if k not in digests][:40]
        if rel.startswith("results/"):
            out["sha256_after"] = sha256_bytes(after)
    else:
        a, b = before.decode().split("\n"), after.decode().split("\n")
        out["kind"] = "text"
        out["n_lines_before"], out["n_lines_after"] = len(a), len(b)
        out["n_lines_not_in_the_other"] = {
            "removed": len([x for x in a if x not in set(b)]),
            "added": len([x for x in b if x not in set(a)]),
        }
    return out


def corpus(packet_module: Any, t1_rows: Sequence[str]) -> dict[str, list[str]]:
    """Texts both readers are compared on: the packet's probes, the committed T1-Real answers
    (for the envelope) and seeded combinations of an object with text, fences and braces."""
    rng = random.Random("strict-json-migration")
    objects = [
        '{"ncm_8": "84713012"}',
        '{"ncm_8": "8471.30.12", "abstain": false}',
        '{"abstain": true}',
    ]
    around = [
        "",
        " ",
        "\n",
        "```",
        "```json",
        "```json\n",
        "\n```",
        "Resposta: ",
        " (RGI 1)",
        "{",
        "}",
        "[",
        "]",
        "x",
    ]
    t1 = [text for text, _ in packet_module.T1_PROBES] + list(t1_rows)
    for _ in range(400):
        t1.append(
            rng.choice(around)
            + rng.choice(around)
            + rng.choice(objects)
            + rng.choice(around)
            + rng.choice(around)
        )
    amounts = [w for w, _ in packet_module.AMOUNT_PROBES]
    for _ in range(300):
        digits = str(rng.randrange(0, 10 ** rng.randrange(1, 9)))
        frac = rng.choice(["", f".{rng.randrange(0, 100):02d}", ".5"])
        exp = rng.choice(["", "", f"e{rng.randrange(-4, 5)}", f"E+{rng.randrange(0, 4)}"])
        amounts.append(rng.choice(["", "-"]) + digits + frac + exp)
        amounts.append(json.dumps(digits + frac + exp))
    answers = []
    for written in amounts:
        answers.append(f'{{"primary_tax_brl": {written}, "abstain": false}}')
        answers.append(f'{{"primary_tax_brl": {written}, "abstain": true}}')
        answers.append(f'```json\n{{"primary_tax_brl": {written}}}\n```')
    return {"t1_real": t1, "amount": answers}


def read_corpus(path: Path) -> dict[str, list[Any]]:
    """What this tree's parsers read on a corpus file. Run inside a copy."""
    from contabench.eval import t1_real
    from contabench.harness.api_runner import parse_strict_json_prediction

    texts = json.loads(path.read_text(encoding="utf-8"))
    amount = []
    for text in texts["amount"]:
        pred = parse_strict_json_prediction(text, "probe", "arm0_parametric", "scripted")
        amount.append(
            [
                pred.parsed_ok,
                pred.abstained,
                None if pred.predicted_tax_brl is None else str(pred.predicted_tax_brl),
            ]
        )
    return {
        "t1_real": [list(t1_real.parse_ncm(text)) for text in texts["t1_real"]],
        "amount": amount,
    }


def expected_readings(
    packet_module: Any, texts: Mapping[str, Sequence[str]], choice: Mapping[str, str]
) -> dict[str, list[Any]]:
    """The same corpus under the packet's policies: the tree's reading with a refusal on top."""
    amount = []
    for text in texts["amount"]:
        pred = packet_module.read_amount(text, choice["amount_type"])
        amount.append(
            [
                pred.parsed_ok,
                pred.abstained,
                None if pred.predicted_tax_brl is None else str(pred.predicted_tax_brl),
            ]
        )
    return {
        "t1_real": [
            list(packet_module.read_ncm(t, choice["t1_real_envelope"])) for t in texts["t1_real"]
        ],
        "amount": amount,
    }


def rehearse_scenario(
    name: str,
    partial: Mapping[str, str],
    files: Sequence[str],
    texts: Mapping[str, Sequence[str]],
    packet_module: Any,
    baseline_tests: Sequence[str],
) -> dict[str, Any]:
    choice = _full_choice(partial)
    slow = name == SLOW_SCENARIO
    with tempfile.TemporaryDirectory(prefix="contabench_strict_json_") as tmp:
        copy = Path(tmp) / "tree"
        copy_tree(copy, files)
        before = hash_tree(copy)
        first = {rel: (copy / rel).read_bytes() for rel in before}

        def tool(*args: str) -> subprocess.CompletedProcess[str]:
            done = _py(copy, ["scripts/strict_json_migration.py", *args])
            if done.returncode != 0:
                raise SystemExit(f"{name}: {' '.join(args)} failed:\n{done.stdout}{done.stderr}")
            return done

        flags = [f"--{axis.replace('_', '-')}={choice[axis]}" for axis in AXES]
        tool("set-policy", "--scratch", *flags)
        corpus_path = Path(tmp) / "corpus.json"
        corpus_path.write_text(json.dumps(texts), encoding="utf-8")
        got = json.loads(tool("read-corpus", str(corpus_path)).stdout)
        want = expected_readings(packet_module, texts, choice)
        differing = {
            kind: sum(g != w for g, w in zip(got[kind], want[kind], strict=True)) for kind in want
        }
        status = json.loads(tool("status", "--json").stdout)
        lint = _py(copy, ["-m", "ruff", "check", "--no-cache", AMOUNT_FILE, ENVELOPE_FILE])
        fmt = _py(
            copy, ["-m", "ruff", "format", "--no-cache", "--check", AMOUNT_FILE, ENVELOPE_FILE]
        )
        gates_after_edit = run_gates(copy)
        steps = walk(copy, slow)
        after = hash_tree(copy)
        moved = [
            describe_move(rel, first[rel], (copy / rel).read_bytes())
            for rel in sorted(before)
            if after.get(rel) != before[rel]
        ]
        gates_after_migration = run_gates(copy)
        tests = run_tests(copy)
        readme_now = readme_t1_rows(copy)

        for axis in AXES:
            tool("set-policy", "--scratch", f"--{axis.replace('_', '-')}={TREE_POLICY[axis]}")
        back = walk(copy, slow)
        restored = hash_tree(copy)
        not_restored = sorted(
            rel for rel in set(before) | set(restored) if before.get(rel) != restored.get(rel)
        )
    return {
        "scenario": name,
        "policies": dict(partial),
        "parser_equals_the_packet_policy": {
            "what": (
                "the copy's parsers after the source edit, and the packet's policy (the tree's "
                "reading with a refusal on top), read the same corpus"
            ),
            "n_texts": {kind: len(texts[kind]) for kind in texts},
            "n_read_differently": differing,
            "equal": not any(differing.values()),
            "status_of_the_copy": status,
        },
        "edited_source_is_lint_clean": lint.returncode == 0 and fmt.returncode == 0,
        "gates_failing_after_the_source_edit_alone": sorted(
            g for g, rc in gates_after_edit.items() if rc != 0
        ),
        "steps": steps,
        "files_moved": moved,
        "n_files_moved": len(moved),
        "files_invalidated_and_not_rebuilt_here": (
            []
            if slow
            else [
                {
                    "path": "data/manifests/recollection_plan.json",
                    "why": "carries the engine fingerprint; rebuilt in the scenario "
                    f"{SLOW_SCENARIO} only (minutes)",
                }
            ]
        ),
        "gates_failing_after_the_migration": sorted(
            g for g, rc in gates_after_migration.items() if rc != 0
        ),
        "focused_tests_failing_after_the_migration": [
            t for t in tests["failed"] if t not in baseline_tests
        ],
        "readme_t1_real_rows_after": [
            readme_now[key]
            for key in sorted(readme_now)
            if any(m["path"] == README_REL for m in moved)
        ],
        "reversal": {
            "what": (
                "the tree's variants written back into the copy and the same steps walked "
                "again; nothing is restored from a saved file"
            ),
            "steps": back,
            "tree_restored_byte_for_byte": not not_restored,
            "files_not_restored": not_restored,
        },
    }


def bindings(root: Path = ROOT) -> dict[str, Any]:
    readme = (root / README_REL).read_text(encoding="utf-8")
    start, end = _t1_section_span(readme)
    t1 = sorted((root / T1_DIR_REL).glob("*"))
    return {
        "files": {rel: _sha(root / rel) for rel in BOUND_FILES},
        "t1_real_files": {str(p.relative_to(root)): _sha(p) for p in t1},
        "readme_t1_real_section_sha256": sha256_bytes(readme[start:end].encode("utf-8")),
        "pilot_amendment_decisions": [
            e["decision"]
            for e in json.loads((root / AMENDMENTS_REL).read_text(encoding="utf-8"))["amendments"]
        ],
    }


def build() -> dict[str, Any]:
    import strict_json_decision_packages as pk

    files = tree_files()
    rows = [
        row["raw_text"]
        for path in sorted((ROOT / T1_DIR_REL).glob("*.jsonl"))
        for row in _jsonl(path)
    ]
    texts = corpus(pk, rows)
    with tempfile.TemporaryDirectory(prefix="contabench_strict_json_") as tmp:
        copy = Path(tmp) / "tree"
        copy_tree(copy, files)
        before = hash_tree(copy)
        base_gates = run_gates(copy)
        base_tests = run_tests(copy)
        base_steps = walk(copy, slow=False)
        untouched = hash_tree(copy) == before
    scenarios = [
        rehearse_scenario(name, partial, files, texts, pk, base_tests["failed"])
        for name, partial in SCENARIOS
    ]
    return {
        "schema_version": SCHEMA_VERSION,
        "decision": DECISION,
        "what_this_is": (
            "the migration each rehearsed policy would need, walked on temporary copies of the "
            "working tree. No policy is chosen; the tree's parsers are unchanged and nothing "
            "under results/ or README.md in the tree moved. A figure a copy's summary took "
            "under a policy is not a committed result"
        ),
        "no_model_call": True,
        "no_test_frozen_item": True,
        "tree_policies": TREE_POLICY,
        "bound_to": bindings(),
        "untouched_copy": {
            "what": "a copy with no policy written: the gates, the focused tests and the steps",
            "gates_failing": sorted(g for g, rc in base_gates.items() if rc != 0),
            "focused_tests_failing": base_tests["failed"],
            "steps": base_steps,
            "steps_leave_every_byte": untouched,
        },
        "gates_run": [name for name, _ in GATES],
        "focused_test_files": list(FOCUSED_TESTS),
        "test_files_not_run": list(TESTS_NOT_RUN),
        "not_rehearsed": NOT_REHEARSED,
        "not_run_on_any_copy": [
            "make validate, the whole test suite, make named-defects, make statute-mutants "
            "(the committed report of the last one hashes the two parser files and is stale "
            "under any source edit)",
            "gates that read git (ci-receipt-check, freeze-check): a copy has no history",
            "a live comparison with RFB: no policy touches a file of the RFB receipt",
        ],
        "scenarios": scenarios,
    }


def render_block(report: Mapping[str, Any]) -> str:
    lines = [
        BEGIN,
        "",
        f"Generated by `scripts/strict_json_migration.py` from `{MANIFEST_REL}`. Every row is "
        "what happened in a temporary copy. The tree's policies are "
        + " and ".join(f"`{p}`" for p in report["tree_policies"].values())
        + ".",
        "",
        "An untouched copy: gates failing "
        f"{len(report['untouched_copy']['gates_failing'])} of {len(report['gates_run'])}, "
        f"focused tests failing {len(report['untouched_copy']['focused_tests_failing'])}, the "
        "steps leave every byte: "
        f"{'yes' if report['untouched_copy']['steps_leave_every_byte'] else 'no'}.",
        "",
        "| Scenario | Edited parser reads the corpus as the packet's policy | Steps failed | "
        "Files moved | Gates failing after the edit alone | Gates failing after the migration | "
        "Focused tests failing after the migration | Reversal restores every byte |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for s in report["scenarios"]:
        eq = s["parser_equals_the_packet_policy"]
        lines.append(
            f"| `{s['scenario']}` | {'yes' if eq['equal'] else 'no'} "
            f"({sum(eq['n_texts'].values())} texts) | "
            f"{sum(step['rc'] != 0 for step in s['steps'])} of {len(s['steps'])} | "
            f"{s['n_files_moved']} | {len(s['gates_failing_after_the_source_edit_alone'])} | "
            f"{len(s['gates_failing_after_the_migration'])} | "
            f"{len(s['focused_tests_failing_after_the_migration'])} | "
            f"{'yes' if s['reversal']['tree_restored_byte_for_byte'] else 'no'} |"
        )
    for s in report["scenarios"]:
        lines += ["", f"### `{s['scenario']}`", ""]
        lines.append(
            "Policies written: "
            + ", ".join(f"`{axis}={policy}`" for axis, policy in s["policies"].items())
            + "."
        )
        lines += ["", "| File moved | Kind | What moved |", "|---|---|---|"]
        for m in s["files_moved"]:
            if m["kind"] == "rows":
                what = f"{m['n_rows_changed']} of {m['n_rows']} rows; fields {', '.join(f'`{f}`' for f in m['fields_changed'])}"
            elif m["kind"] == "json":
                what = (
                    f"{m['n_values_changed']} values, {m['n_of_them_sha256_digests']} of them "
                    "SHA-256 digests"
                )
            else:
                n = m["n_lines_not_in_the_other"]
                what = f"{n['removed']} lines removed, {n['added']} added"
            lines.append(f"| `{m['path']}` | {m['kind']} | {what} |")
        for item in s["files_invalidated_and_not_rebuilt_here"]:
            lines.append(f"| `{item['path']}` | not rebuilt | {item['why']} |")
        for label, key in (
            (
                "Gates failing after the source edit alone",
                "gates_failing_after_the_source_edit_alone",
            ),
            ("Gates failing after the migration", "gates_failing_after_the_migration"),
            (
                "Focused tests failing after the migration",
                "focused_tests_failing_after_the_migration",
            ),
        ):
            lines += ["", f"{label}: " + (", ".join(f"`{x}`" for x in s[key]) or "none") + "."]
        if s["readme_t1_real_rows_after"]:
            lines += [
                "",
                "The README T1-Real rows the copy ended with (not in the README; not a result):",
                "",
                "| Model | Split | Stratum | Items | Unparseable | 2 digits | 4 digits | 6 digits | 8 digits |",
                "|---|---|---|---:|---:|---|---|---|---|",
                *s["readme_t1_real_rows_after"],
            ]
    lines += ["", END]
    return "\n".join(lines)


def doc_with_block(doc_text: str, block: str) -> str:
    start, end = doc_text.index(BEGIN), doc_text.index(END) + len(END)
    return doc_text[:start] + block + doc_text[end:]


def stale_bindings(root: Path = ROOT) -> list[str]:
    committed = json.loads((root / MANIFEST_REL).read_text(encoding="utf-8"))["bound_to"]
    now = bindings(root)
    out = []
    for group in ("files", "t1_real_files"):
        for rel in sorted(set(committed[group]) | set(now[group])):
            if committed[group].get(rel) != now[group].get(rel):
                out.append(rel)
    for key in ("readme_t1_real_section_sha256", "pilot_amendment_decisions"):
        if committed[key] != now[key]:
            out.append(key)
    return out


# ---- commands ---------------------------------------------------------------------------------


def _is_scratch(root: Path) -> bool:
    return not (root / ".git").exists()


def _authorize(choice: Mapping[str, str], scratch: bool, decision: str | None) -> None:
    if scratch:
        if not _is_scratch(ROOT):
            raise SystemExit("--scratch is for a copy without .git; this is a git working tree")
        return
    if decision is None:
        raise SystemExit(
            "refused: changing a parser is the operator's choice. Name the entry that signs it "
            f"(--decision Dnnn, carrying `{signing_line(choice)}`), or work on a copy (--scratch)"
        )
    signed = read_signatures((ROOT / DECISIONS_REL).read_text(encoding="utf-8"))["in_force"]
    if signed.get(decision) != dict(choice):
        raise SystemExit(
            f"refused: {decision} has no signing line in force for these policies: "
            f"`{signing_line(choice, decision)}`"
        )


def _choice(args: argparse.Namespace) -> dict[str, str]:
    choice = {"amount_type": args.amount_type, "t1_real_envelope": args.t1_real_envelope}
    for axis in AXES:
        if choice[axis] is None:
            choice[axis] = source_policy(ROOT, axis) or TREE_POLICY[axis]
        if choice[axis] not in REGIONS[axis][1]:
            raise SystemExit(f"{axis}: no policy {choice[axis]!r}; one of {list(REGIONS[axis][1])}")
    return choice


def _cmd_set_policy(args: argparse.Namespace) -> int:
    choice = _choice(args)
    _authorize(choice, args.scratch, args.decision)
    for axis in AXES:
        changed = set_policy(ROOT, axis, choice[axis])
        print(f"{axis}: {choice[axis]} ({'written' if changed else 'already there'})")
    return 0


def _cmd_apply(args: argparse.Namespace) -> int:
    rc = _cmd_set_policy(args)
    for step in walk(ROOT, slow=True):
        print(f"{step['step']}: rc {step['rc']}")
        rc = max(rc, step["rc"])
    print(
        "walked. Still by hand: the decision entry, CONTRACTS.md section 6 and ISSUES.md issue "
        "25, the tests that pin the earlier reading, data/manifests/strict_json_signoff.json "
        "(signoff-template), and make statute-mutants."
    )
    return rc


def _cmd_status(args: argparse.Namespace) -> int:
    status = tree_status(ROOT)
    if args.json:
        print(json.dumps(status))
    else:
        for axis, block in status.items():
            print(
                f"{axis}: source {block['by_source']}; reads the packet's probes as "
                f"{block['by_behaviour_on_the_packet_probes']}"
            )
    return 0 if all(block["agree"] for block in status.values()) else 1


def _cmd_rehearse(args: argparse.Namespace) -> int:
    report = build()
    text = render_json(report)
    doc_path = ROOT / DOC_REL
    doc = doc_with_block(doc_path.read_text(encoding="utf-8"), render_block(report))
    if args.write:
        (ROOT / MANIFEST_REL).write_text(text, encoding="utf-8")
        doc_path.write_text(doc, encoding="utf-8")
        print(f"wrote {MANIFEST_REL} and the block of {DOC_REL}")
        return 0
    stale = [
        rel
        for rel, wanted in ((MANIFEST_REL, text), (DOC_REL, doc))
        if not (ROOT / rel).exists() or (ROOT / rel).read_text(encoding="utf-8") != wanted
    ]
    if stale:
        print(f"differs from a rerun: {', '.join(stale)}", file=sys.stderr)
        return 1
    print(f"{MANIFEST_REL} and {DOC_REL} are what a rerun gives")
    return 0


def _cmd_check(args: argparse.Namespace) -> int:
    del args
    if not (ROOT / MANIFEST_REL).exists():
        print(
            f"{MANIFEST_REL} is not committed: no rehearsal has completed. "
            "Run make strict-json-rehearsal (one process; long).",
            file=sys.stderr,
        )
        return 1
    stale = stale_bindings(ROOT)
    report = json.loads((ROOT / MANIFEST_REL).read_text(encoding="utf-8"))
    doc = (ROOT / DOC_REL).read_text(encoding="utf-8")
    if doc_with_block(doc, render_block(report)) != doc:
        stale.append(f"the generated block of {DOC_REL}")
    if stale:
        print(
            "the rehearsal is not of this tree; changed since it ran: "
            + ", ".join(stale)
            + ". Run make strict-json-rehearsal (minutes).",
            file=sys.stderr,
        )
        return 1
    held = sum(_scenario_held(s) for s in report["scenarios"])
    print(
        f"{MANIFEST_REL}: bound files unchanged since the rehearsal; {held} of "
        f"{len(report['scenarios'])} scenarios held. Nothing was rerun."
    )
    return 0 if held == len(report["scenarios"]) else 1


def _cmd_signoff_check(args: argparse.Namespace) -> int:
    del args
    status, problems = check_tree(ROOT)
    if problems:
        print(f"{RECORD_REL}: {status}; does not hold:", file=sys.stderr)
        for problem in problems:
            print(f"  - {problem}", file=sys.stderr)
        return 1
    if status == "unsigned":
        print(
            f"{RECORD_REL}: unsigned. The tree reads as "
            + " and ".join(TREE_POLICY.values())
            + " and nobody has signed either choice (ISSUES.md issue 25)."
        )
    else:
        print(
            f"{RECORD_REL}: signed, and the tree, the packet, the rehearsal and DECISIONS.md agree."
        )
    return 0


def _cmd_signoff_template(args: argparse.Namespace) -> int:
    choice = _choice(args)
    print(render_json(template(choice)), end="")
    print(f"\nThe line, on its own, in the entry that signs:\n\n{signing_line(choice)}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)

    def policies(p: argparse.ArgumentParser) -> None:
        p.add_argument("--amount-type")
        p.add_argument("--t1-real-envelope")

    p = sub.add_parser("rehearse")
    p.add_argument("--write", action="store_true")
    p.set_defaults(func=_cmd_rehearse)
    sub.add_parser("check").set_defaults(func=_cmd_check)
    p = sub.add_parser("status")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=_cmd_status)
    for name, func in (("set-policy", _cmd_set_policy), ("apply", _cmd_apply)):
        p = sub.add_parser(name)
        policies(p)
        p.add_argument("--scratch", action="store_true")
        p.add_argument("--decision")
        p.set_defaults(func=func)
    p = sub.add_parser("migrate-rows")
    p.add_argument("--write", action="store_true")
    p.set_defaults(func=lambda a: print(json.dumps(migrate_rows(ROOT, a.write))) or 0)
    p = sub.add_parser("readme-table")
    p.add_argument("--write", action="store_true")
    p.set_defaults(
        func=lambda a: print(json.dumps(readme_table(ROOT, a.write), ensure_ascii=False)) or 0
    )
    p = sub.add_parser("amendments")
    p.add_argument("--check", action="store_true")
    p.set_defaults(func=lambda a: amendments(ROOT, a.check))
    p = sub.add_parser("read-corpus")
    p.add_argument("path", type=Path)
    p.set_defaults(func=lambda a: print(json.dumps(read_corpus(a.path))) or 0)
    sub.add_parser("signoff-check").set_defaults(func=_cmd_signoff_check)
    p = sub.add_parser("signoff-template")
    policies(p)
    p.set_defaults(func=_cmd_signoff_template)
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
