"""The four signing readers of `DECISIONS.md` on hostile text, at the file and on a page (D167).

Offline; calls no model, builds no `test_frozen` item, writes no signing, withdrawing or
authorization line to any file, and changes no reader. `--write` writes
`data/signing_readers/reader_parity.json` and the generated block of
`docs/SIGNING_READER_PARITY.md`; without it both are compared byte for byte and nothing is
written (`tests/test_signing_reader_parity.py`).

The readers: the authorization reader (`contabench.frozen.read_decisions`, D058, D094, D107),
the strict-parsing reader (`scripts/strict_json_migration.py`, D113, D121), the H4 reader
(`scripts/h4_signoff.py`, D109) and the closure reader (`scripts/closure_matrix.py`, D117,
D145). Each context is read three ways:

- **in memory:** the reader on the string, as `tests/test_signing_reader_contexts.py` reads it;
- **at the file:** the string written as bytes to a temporary file and read back with
  `Path.read_text(encoding="utf-8")`, which is how every one of the four reads `DECISIONS.md`
  (this script checks that none of the four files reads it any other way);
- **on a page:** one CommonMark implementation (`markdown-it-py`, a locked transitive
  dependency, `commonmark` preset) says whether the line is a paragraph of its own. It is not
  GitHub's renderer and it is not an oracle; it is a second reading that a reader can be
  compared with.

It also tries the withdrawal of each reader across gaps of white space, the strict-parsing gate
on a line that names a policy the packet does not have, candidate repairs applied in memory
only (a pattern of a loaded module replaced and put back), and, for each reader file, the
committed files that hold its SHA-256 or are bound to it by name. The CI recording paths are
left out of that hash search: the evidence, the receipt and the table built from it are
historical records, not followers rebuilt when a reader changes, and a newly stored log of an
old run must not make this report stale. The manifest holds no SHA-256: a digest of a parser or
of a file that holds one would make it a file the strict-parsing consequences manifest has to
follow (D138, D150).
"""

from __future__ import annotations

import argparse
import ast
import contextlib
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
for _p in (ROOT / "src", ROOT / "scripts"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import ci_receipt as ci  # noqa: E402
import closure_matrix as cm  # noqa: E402
import h4_signoff as h4  # noqa: E402
import strict_json_migration as mg  # noqa: E402

from contabench import frozen  # noqa: E402
from contabench.audit import provenance  # noqa: E402

OUT_REL = "data/signing_readers/reader_parity.json"
DOC_REL = "docs/SIGNING_READER_PARITY.md"
BEGIN = "<!-- BEGIN GENERATED: signing-reader-parity -->"
END = "<!-- END GENERATED: signing-reader-parity -->"
DECISION = "DECISIONS.md D167, D181, D191"
READERS = ("authorization", "strict_parsing", "h4", "closure")
READER_FILES = {
    "authorization": "src/contabench/frozen.py",
    "strict_parsing": "scripts/strict_json_migration.py",
    "h4": "scripts/h4_signoff.py",
    "closure": "scripts/closure_matrix.py",
}
HEAD = "## 2026-12-04 — D901: an entry made up for this probe\n"

_GATES = cm.all_gates(cm.load_spec(), ROOT)
_GATE = next(g for g in _GATES if g.get("options"))


def _lines() -> dict[str, str]:
    return {
        "authorization": f"{frozen.MARKER}: D901 leak_probe",
        "strict_parsing": mg.signing_line(dict(mg.TREE_POLICY), "D901"),
        "h4": h4.signing_line(
            dict.fromkeys(h4.h4s.AXIS_NAMES, "made_up"), h4.DISPOSITIONS[0], "D901"
        ),
        "closure": f"{cm.SIGN}: D901 {_GATE['id']}={_GATE['options'][0]['id']}",
    }


def _withdrawal(reader: str, gap: str) -> str:
    return {
        "authorization": f"{frozen.REVOKE_MARKER}:{gap}D901{gap}leak_probe",
        "strict_parsing": f"{mg.WITHDRAW_MARKER}:{gap}D901",
        "h4": f"{h4.WITHDRAW_MARKER}:{gap}D901",
        "closure": f"{cm.WITHDRAW}:{gap}D901{gap}{_GATE['id']}",
    }[reader]


def stands(reader: str, text: str) -> bool:
    if reader == "authorization":
        return bool(frozen.read_decisions(text).standing)
    if reader == "strict_parsing":
        return bool(mg.read_signatures(text)["in_force"])
    if reader == "h4":
        return bool(h4.read_signatures(text)["standing"])
    return bool(cm.read_signatures(text, _GATES)["standing"])


def at_the_file(text: str) -> str:
    """What a reader sees of `text` once it is the bytes of a file read the way all four read."""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "DECISIONS.md"
        path.write_bytes(text.encode("utf-8"))
        return path.read_text(encoding="utf-8")


def on_the_page(text: str, line: str) -> bool:
    from markdown_it import MarkdownIt

    tokens = MarkdownIt("commonmark").parse(text)
    return any(
        tok.type == "inline" and tokens[i - 1].type == "paragraph_open" and tok.content == line
        for i, tok in enumerate(tokens)
        if i and tok.level == 1
    )


_TEXT = f"{HEAD}\nText.\n\n{{L}}\n\nMore.\n"
CONTEXTS: dict[str, str] = {
    "plain": _TEXT,
    "crlf_file": _TEXT.replace("\n", "\r\n"),
    "lone_cr_file": _TEXT.replace("\n", "\r"),
    "cr_on_the_line_only": f"{HEAD}\nText.\n\n{{L}}\r\n\nMore.\n",
    "lone_cr_neighbours": f"{HEAD}\nText.\n\r{{L}}\r\rMore.\n",
    "lone_cr_joins_the_line_above": f"{HEAD}\nText.\r{{L}}\n\nMore.\n",
    "directly_under_its_heading": f"{HEAD}{{L}}\n\nMore.\n",
    "next_heading_directly_below": f"{HEAD}\nText.\n\n{{L}}\n## 2026-12-05 — D902: next\n\nText.\n",
    "list_item_directly_below": f"{HEAD}\nText.\n\n{{L}}\n- an item\n",
    "nbsp_line_above": f"{HEAD}\nText.\n\u00a0\n{{L}}\n\nMore.\n",
    "setext_dash_below": f"{HEAD}\nText.\n\n{{L}}\n-\n\nMore.\n",
    "setext_equals_below": f"{HEAD}\nText.\n\n{{L}}\n===\n",
    "dash_and_space_below": f"{HEAD}\nText.\n\n{{L}}\n- \n\nMore.\n",
    "dash_and_two_spaces_below": f"{HEAD}\nText.\n\n{{L}}\n-  \n\nMore.\n",
    "star_and_space_below": f"{HEAD}\nText.\n\n{{L}}\n* \n\nMore.\n",
    "dash_space_crlf_below": f"{HEAD}\nText.\n\n{{L}}\n- \r\n\nMore.\n",
    "thematic_break_below": f"{HEAD}\nText.\n\n{{L}}\n***\n",
    "fence_directly_below": f"{HEAD}\nText.\n\n{{L}}\n```\ncode\n```\n",
    "block_quote_directly_below": f"{HEAD}\nText.\n\n{{L}}\n> quoted\n",
    "html_comment_around": f"{HEAD}\nText.\n\n<!--\n\n{{L}}\n\n-->\n",
    "backtick_fence_around": f"{HEAD}\nText.\n\n```\n\n{{L}}\n\n```\n",
}
GAPS = {
    "space": " ",
    "two_spaces": "  ",
    "tab": "\t",
    "none": "",
    "nbsp": "\u00a0",
    "em_space": "\u2003",
    "narrow_nbsp": "\u202f",
    "form_feed": "\x0c",
    "line_separator": "\u2028",
    "zero_width_space": "\u200b",
}


def _verdict(reader_stands: bool, page_shows: bool) -> str:
    if reader_stands == page_shows:
        return "agrees_with_the_page"
    return (
        "stands_where_the_page_shows_no_line_of_its_own"
        if reader_stands
        else "refuses_a_line_the_page_shows"
    )


def read_contexts() -> dict[str, Any]:
    lines = _lines()
    rows = {}
    for name, template in CONTEXTS.items():
        row: dict[str, Any] = {}
        for reader in READERS:
            text = template.replace("{L}", lines[reader])
            memory, file = stands(reader, text), stands(reader, at_the_file(text))
            page = on_the_page(text, lines[reader])
            row[reader] = {
                "in_memory": memory,
                "at_the_file": file,
                "page": page,
                "at_the_file_against_the_page": _verdict(file, page),
            }
        rows[name] = row
    return rows


def read_withdrawals() -> dict[str, Any]:
    lines = _lines()
    out: dict[str, Any] = {}
    for gap, chars in GAPS.items():
        out[gap] = {}
        for reader in READERS:
            signed = f"{HEAD}\nText.\n\n{lines[reader]}\n\nMore.\n\n"
            assert stands(reader, signed), reader
            out[gap][reader] = not stands(
                reader, at_the_file(signed + _withdrawal(reader, chars) + "\n")
            )
    return out


def unknown_policy() -> dict[str, Any]:
    """The strict-parsing reader on a line naming no policy of the packet, and its gate."""
    line = f"{mg.SIGN_MARKER}: D901 amount_type=no_such_policy t1_real_envelope=no_such_policy"
    text = (ROOT / "DECISIONS.md").read_text(encoding="utf-8") + f"\n{HEAD}\nText.\n\n{line}\n"
    reading = mg.read_signatures(text)
    packet_path, manifest_path = ROOT / mg.PACKET_REL, ROOT / mg.MANIFEST_REL
    problems = mg.check_record(
        mg.unsigned_record(),
        status=mg.tree_status(ROOT),
        packet=json.loads(packet_path.read_text(encoding="utf-8")),
        packet_sha256=mg._sha(packet_path),
        rehearsal=json.loads(manifest_path.read_text(encoding="utf-8")),
        rehearsal_sha256=mg._sha(manifest_path),
        decisions_text=text,
    )
    return {
        "the_reader_puts_it_in_force": "D901" in reading["in_force"],
        "the_gate_on_the_unsigned_record_refuses": bool(problems),
        "gate_reasons": problems,
    }


# ---- candidate repairs, in memory only ------------------------------------------------------


@contextlib.contextmanager
def _patched(module: Any, name: str, value: Any) -> Iterator[None]:
    old = getattr(module, name)
    setattr(module, name, value)
    try:
        yield
    finally:
        setattr(module, name, old)


_BASE_READ_DECISIONS = frozen.read_decisions
_AUTHORIZATION_REVOCATION_GAPS = re.compile(
    rf"{frozen.REVOKE_MARKER}:(?P<first>[^\S\n]+)(?P<id>\S+)(?P<second>[^\S\n]+)(?P<purpose>\S+)"
)


def _read_decisions_with_wider_revocations(text: str) -> frozen.DecisionsReading:
    """Prototype of an authorization revocation pattern of its own.

    A revocation line is canonicalized to the two ASCII spaces D076 reads before the committed
    reader sees it. Granting lines are not touched, so the prototype cannot widen a grant.
    """
    lines = []
    for line in text.split("\n"):
        lines.append(
            _AUTHORIZATION_REVOCATION_GAPS.sub(
                lambda m: f"{frozen.REVOKE_MARKER}: {m['id']} {m['purpose']}",
                line,
            )
        )
    return _BASE_READ_DECISIONS("\n".join(lines))


CANDIDATES: dict[str, dict[str, Any]] = {
    "bullet_needs_text": {
        "what": (
            "a list item below a signing line is an item only when text follows its marker: "
            "`contabench.frozen._BULLET_LINE` becomes `[-*][ \\t]+\\S`"
        ),
        "files": ["src/contabench/frozen.py"],
        "direction": "narrows signing and granting",
        "patches": [
            (frozen, "_BULLET_LINE", re.compile(r"[-*][ \t]+\S")),
        ],
        "smallest_file_edit": "one regex assignment in src/contabench/frozen.py",
        "rollback": "restore that one regex; because no grant is committed, no historical grant changes state",
        "owed_before_application": [
            "make manifests",
            "the leak-probe rehearsal",
            "a statute-mutant run or an adoption under its own rule",
            "the same entry as the authorization revocation repair",
        ],
    },
    "authorization_withdrawal_any_white_space": {
        "what": (
            "the authorization withdrawal reads any white space other than a newline between "
            "the marker, the entry id and the purpose; the grant pattern is unchanged"
        ),
        "files": ["src/contabench/frozen.py"],
        "direction": "widens withdrawing only",
        "patches": [
            (frozen, "read_decisions", _read_decisions_with_wider_revocations),
        ],
        "smallest_file_edit": (
            "split frozen._OWN_LINE into a grant pattern and a revocation pattern, or normalize "
            "only the revocation gaps before the D076 line reading"
        ),
        "rollback": "restore the shared D076 line pattern; no committed withdrawal is rewritten or deleted",
        "owed_before_application": [
            "make manifests",
            "the leak-probe rehearsal",
            "a statute-mutant run or an adoption under its own rule",
            "the same entry as the authorization bullet repair",
        ],
    },
    "strict_withdrawal_any_white_space": {
        "what": (
            "the strict-parsing withdrawal reads any white space of its line between the marker "
            "and the entry id: `_WITHDRAWS_ANYWHERE` gap `[^\\S\\n]*`"
        ),
        "files": ["scripts/strict_json_migration.py"],
        "direction": "widens withdrawing only",
        "patches": [
            (mg, "_WITHDRAWS_ANYWHERE", re.compile(rf"{mg.WITHDRAW_MARKER}:?[^\S\n]*`?(D\d{{3}})")),
        ],
        "smallest_file_edit": "one regex assignment in scripts/strict_json_migration.py",
        "rollback": "restore that one regex; the strict-parsing record is unsigned, so no standing signature changes state",
        "owed_before_application": [
            "the strict-json rehearsal of the edited harness",
            "the strict-parsing packet policy decision remains unsigned",
        ],
    },
    "strict_line_names_a_packet_policy": {
        "what": (
            "the strict-parsing signing line names a policy of the packet or signs nothing: "
            "`_SIGN_LINE` lists the policies of `REGIONS`"
        ),
        "files": ["scripts/strict_json_migration.py"],
        "direction": "narrows signing",
        "patches": [
            (
                mg,
                "_SIGN_LINE",
                re.compile(
                    rf"{mg.SIGN_MARKER}: (D\d{{3}}) "
                    + " ".join(
                        f"{axis}=({'|'.join(map(re.escape, mg.REGIONS[axis][1]))})"
                        for axis in mg.AXES
                    )
                ),
            )
        ],
        "smallest_file_edit": (
            "one regex assignment in scripts/strict_json_migration.py, built from the packet "
            "policies already in REGIONS"
        ),
        "rollback": "restore the permissive regex; the strict-parsing record is unsigned, so no standing signature changes state",
        "owed_before_application": [
            "the strict-json rehearsal of the edited harness",
            "the strict-parsing packet policy decision remains unsigned",
        ],
    },
}

APPLIED_REPAIRS: dict[str, dict[str, Any]] = {
    "h4_withdrawal_and_empty_bullet": {
        "applied_in": "DECISIONS.md D181",
        "what": (
            "the H4 withdrawal accepts any white space other than a newline between the marker "
            "and the entry id, and the H4 reader treats a list marker as an item only when text "
            "follows it"
        ),
        "files": ["scripts/h4_signoff.py"],
        "direction": "widens withdrawing and narrows signing in the H4 reader only",
        "smallest_file_edit": "two regex assignments and their comments in scripts/h4_signoff.py",
        "rollback": "restore the two regex assignments; no H4 signature is committed, so no standing signature changes state",
        "exact_hash_and_fingerprint_consequence": (
            "the SHA-256 of scripts/h4_signoff.py moves; no committed file holds that digest, "
            "the file is outside the engine fingerprint and the RFB receipt files, and no gold, "
            "replay or leak-probe hash is owed"
        ),
    }
}


def _with(patches: list[tuple[Any, str, Any]], fn: Callable[[], Any]) -> Any:
    with contextlib.ExitStack() as stack:
        for module, name, value in patches:
            stack.enter_context(_patched(module, name, value))
        return fn()


def _hazards(contexts: dict[str, Any], withdrawals: dict[str, Any]) -> dict[str, list[str]]:
    signing = sorted(
        f"{name}:{reader}"
        for name, row in contexts.items()
        for reader, cell in row.items()
        if cell["at_the_file_against_the_page"] == "stands_where_the_page_shows_no_line_of_its_own"
    )
    page_gaps = ("space", "two_spaces", "tab", "nbsp", "em_space", "narrow_nbsp")
    failing = sorted(
        f"{gap}:{r}" for gap in page_gaps for r, ok in withdrawals[gap].items() if not ok
    )
    return {
        "signing_stands_where_the_page_shows_no_line": signing,
        "withdrawal_fails_across_a_visible_gap": failing,
    }


def candidates(before: dict[str, list[str]], unknown_before: bool) -> dict[str, Any]:
    out = {}
    for name, spec in CANDIDATES.items():
        contexts, withdrawals, unknown = _with(
            spec["patches"], lambda: (read_contexts(), read_withdrawals(), unknown_policy())
        )
        after = _hazards(contexts, withdrawals)
        newly = {k: sorted(set(after[k]) - set(before[k])) for k in after}
        out[name] = {
            "what": spec["what"],
            "files": spec["files"],
            "direction": spec["direction"],
            "smallest_file_edit": spec["smallest_file_edit"],
            "rollback": spec["rollback"],
            "owed_before_application": spec["owed_before_application"],
            "hazards_closed": {k: sorted(set(before[k]) - set(after[k])) for k in after},
            "hazards_opened": newly,
            "unknown_policy_line_in_force_after": unknown["the_reader_puts_it_in_force"],
            "unknown_policy_line_in_force_before": unknown_before,
            "plain_context_still_stands_in_every_reader": all(
                contexts["plain"][r]["at_the_file"] for r in READERS
            ),
        }
    return out


# ---- what an edit of a reader file moves ----------------------------------------------------


def _tracked() -> list[str]:
    done = subprocess.run(
        ["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=False
    )
    if done.returncode == 0 and done.stdout:
        return sorted(done.stdout.split())
    return sorted(
        p.relative_to(ROOT).as_posix()
        for p in ROOT.rglob("*")
        if p.is_file() and ".git" not in p.parts
    )


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def holders(files: list[str]) -> dict[str, Any]:
    """Committed files holding the SHA-256 (whole or first twelve) of an edited file or of the
    engine fingerprint the edit moves, then files holding the SHA-256 of those, to a fixpoint.

    The CI recording paths are not searched. Their files are evidence of past runs, or the
    receipt and table built from that evidence; none is regenerated because a signing reader
    changes. Treating a stored log as a follower made every recording commit able to stale
    this report without any dependency of a repair changing.
    """
    tracked = [
        p for p in _tracked() if p != OUT_REL and p != DOC_REL and not ci.is_recording_path(p)
    ]
    texts: dict[str, str] = {}
    for rel in tracked:
        try:
            texts[rel] = (ROOT / rel).read_bytes().decode("utf-8")
        except (UnicodeDecodeError, FileNotFoundError, IsADirectoryError):
            continue
    needles: dict[str, list[str]] = {}
    for rel in files:
        digest = _sha((ROOT / rel).read_bytes())
        needles[rel] = [digest, digest[:12]]
    fingerprinted = [rel for rel in files if rel in provenance.fingerprint_files(ROOT)]
    if fingerprinted:
        fp = provenance.engine_fingerprint_full(ROOT)["sha256"]
        needles["engine_fingerprint"] = [fp, fp[:12]]
    found: dict[str, dict[str, Any]] = {}
    level = 1
    while needles:
        new = {
            rel: sorted(root for root, values in needles.items() if any(v in text for v in values))
            for rel, text in texts.items()
            if rel not in found and rel not in files
        }
        new = {rel: roots for rel, roots in new.items() if roots}
        for rel, roots in new.items():
            found[rel] = {"level": level, "through": roots}
        needles = {}
        for rel in new:
            digest = _sha(texts[rel].encode("utf-8"))
            needles[rel] = [digest, digest[:12]]
        level += 1
    by_name = []
    if any(rel in mg.BOUND_FILES for rel in files):
        by_name.append("scripts/strict_json_migration.py BOUND_FILES (the rehearsal manifest)")
    if any(rel in mg.DRY_BOUND_FILES for rel in files):
        by_name.append("scripts/strict_json_migration.py DRY_BOUND_FILES (the dry run)")
    return {
        "in_the_engine_fingerprint": fingerprinted,
        "in_the_rfb_receipt_files": [
            rel for rel in files if rel.removeprefix("src/contabench/") in _rfb_files()
        ],
        "files_holding_a_moved_hash": dict(sorted(found.items())),
        "bound_by_name": by_name,
        "excluded_from_the_hash_search": {
            "recording_paths": list(ci.RECORDING_PATHS),
            "why": (
                "historical CI evidence and the receipt/table built from it are records, "
                "not followers rebuilt when a signing reader changes"
            ),
        },
    }


def _rfb_files() -> tuple[str, ...]:
    from contabench.validators import rfb_diff_fuzz

    return tuple(rfb_diff_fuzz.ENGINE_FILES)


def read_paths() -> dict[str, Any]:
    """How each reader file reads a file, from its source: every `read_text` call is counted and
    every `read_bytes` or `open` call is printed, since one of those on `DECISIONS.md` would keep
    a carriage return and the rows at the file would not hold for that reader."""
    out = {}
    for reader, rel in READER_FILES.items():
        n_read_text, other = 0, []
        for node in ast.walk(ast.parse((ROOT / rel).read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call):
                func = node.func
                name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
                if name == "read_text":
                    n_read_text += 1
                elif name in ("read_bytes", "open"):
                    other.append(ast.unparse(node))
        out[reader] = {"n_read_text_calls": n_read_text, "read_bytes_or_open_calls": sorted(other)}
    return out


def build() -> dict[str, Any]:
    from importlib.metadata import version

    contexts, withdrawals = read_contexts(), read_withdrawals()
    hazards = _hazards(contexts, withdrawals)
    unknown = unknown_policy()
    committed = (ROOT / "DECISIONS.md").read_text(encoding="utf-8")
    edits = {name: holders(spec["files"]) for name, spec in CANDIDATES.items()}
    applied = {
        name: {**spec, "what_the_edit_moved": holders(spec["files"])}
        for name, spec in APPLIED_REPAIRS.items()
    }
    return {
        "schema_version": 1,
        "decision": DECISION,
        "what": (
            "the four signing readers of DECISIONS.md on hostile text in memory, at the file and "
            "on one CommonMark page; withdrawals across gaps; candidate repairs applied in memory "
            "only; what editing each reader file moves; the H4 repair applied by D181. Decides "
            "nothing, signs nothing, authorizes nothing"
        ),
        "no_model_call": True,
        "no_test_frozen_item": True,
        "no_line_written_to_any_file": True,
        "page_reader": f"markdown-it-py {version('markdown-it-py')} commonmark preset; not GitHub's renderer",
        "reader_files": READER_FILES,
        "how_each_reader_file_reads_files": read_paths(),
        "committed_decisions_signs_nothing_in_any_reader": not any(
            stands(r, committed) for r in READERS
        ),
        "contexts": contexts,
        "withdrawals_at_the_file": withdrawals,
        "hazards": hazards,
        "unknown_policy_strict_reader": unknown,
        "repairs_applied": applied,
        "candidate_repairs_in_memory": candidates(hazards, unknown["the_reader_puts_it_in_force"]),
        "what_an_edit_moves": edits,
    }


def render(report: dict[str, Any]) -> str:
    return json.dumps(report, indent=2, ensure_ascii=False) + "\n"


def _yn(v: bool) -> str:
    return "stands" if v else "refused"


def render_block(report: dict[str, Any]) -> str:
    out = [
        BEGIN,
        "",
        f"Written by `scripts/signing_reader_parity.py --write` ({DECISION}). Page: {report['page_reader']}.",
        "",
    ]
    out += [
        "### Contexts (in memory / at the file / page)",
        "",
        "| Context | " + " | ".join(READERS) + " |",
        "|---|" + "---|" * len(READERS),
    ]
    for name, row in report["contexts"].items():
        cells = [
            f"{_yn(c['in_memory'])} / {_yn(c['at_the_file'])} / {'shown' if c['page'] else 'not shown'}"
            + (
                " **(hazard)**"
                if c["at_the_file_against_the_page"].startswith("stands_where")
                else ""
            )
            for c in (row[r] for r in READERS)
        ]
        out.append(f"| `{name}` | " + " | ".join(cells) + " |")
    out += [
        "",
        "### Withdrawals at the file (withdraws / fails)",
        "",
        "| Gap | " + " | ".join(READERS) + " |",
        "|---|" + "---|" * len(READERS),
    ]
    for gap, row in report["withdrawals_at_the_file"].items():
        out.append(
            f"| `{gap}` | "
            + " | ".join("withdraws" if row[r] else "**fails**" for r in READERS)
            + " |"
        )
    u = report["unknown_policy_strict_reader"]
    out += [
        "",
        "### A strict-parsing line naming no policy of the packet",
        "",
        f"- the reader puts it in force: {u['the_reader_puts_it_in_force']}",
        f"- the gate on the unsigned record refuses: {u['the_gate_on_the_unsigned_record_refuses']}",
        "",
        "### Repair applied by D181",
        "",
        "| Repair | Files | Direction | Files holding a moved hash | Engine fingerprint | RFB receipt files |",
        "|---|---|---|---|---|---|",
    ]
    for name, c in report["repairs_applied"].items():
        moved = c["what_the_edit_moved"]
        out.append(
            f"| `{name}` | {', '.join(f'`{f}`' for f in c['files'])} | {c['direction']} | "
            f"{', '.join(f'`{f}`' for f in moved['files_holding_a_moved_hash']) or 'none'} | "
            f"{', '.join(f'`{f}`' for f in moved['in_the_engine_fingerprint']) or 'none'} | "
            f"{', '.join(f'`{f}`' for f in moved['in_the_rfb_receipt_files']) or 'none'} |"
        )
    out += [
        "",
        "### Candidate repairs, applied in memory only",
        "",
        "| Candidate | Files | Direction | Hazards closed | Hazards opened | Files holding a moved hash | Bound by name |",
        "|---|---|---|---|---|---|---|",
    ]
    for name, c in report["candidate_repairs_in_memory"].items():
        closed = sum(len(v) for v in c["hazards_closed"].values())
        opened = sum(len(v) for v in c["hazards_opened"].values())
        moved = report["what_an_edit_moves"][name]
        out.append(
            f"| `{name}` | {', '.join(f'`{f}`' for f in c['files'])} | {c['direction']} | {closed} | {opened} | "
            f"{', '.join(f'`{f}`' for f in moved['files_holding_a_moved_hash']) or 'none'} | "
            f"{'; '.join(moved['bound_by_name']) or 'none'} |"
        )
    out += ["", END]
    return "\n".join(out)


def doc_with_block(doc: str, block: str) -> str:
    start, end = doc.index(BEGIN), doc.index(END) + len(END)
    return doc[:start] + block + doc[end:]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    report = build()
    text = render(report)
    doc_path = ROOT / DOC_REL
    doc = doc_with_block(doc_path.read_text(encoding="utf-8"), render_block(report))
    out_path = ROOT / OUT_REL
    if args.write:
        out_path.write_text(text, encoding="utf-8")
        doc_path.write_text(doc, encoding="utf-8")
        print(f"wrote {OUT_REL} and the block of {DOC_REL}")
        return 0
    stale = [
        rel
        for rel, wanted in ((OUT_REL, text), (DOC_REL, doc))
        if not (ROOT / rel).exists() or (ROOT / rel).read_text(encoding="utf-8") != wanted
    ]
    if stale:
        print(
            f"not what this tree gives: {', '.join(stale)}; run make signing-reader-parity",
            file=sys.stderr,
        )
        return 1
    print(f"{OUT_REL} and {DOC_REL} are what this tree gives")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
