"""The path from a kit sent to a reviewer to a report that may be called production evidence.

No reviewer has answered, and every record the tree holds about the professional review is a
stand-in (`data/manifests/evidence_provenance.json`). The registered gate of `CONTRACTS.md`
section 10 is the scorer's and is not changed here. This script is the step around it that the
tree did not have: it says, from committed bytes, git history and the decision log, whether the
report under `data/review/` is bound to the kits that were sent and to a statement the operator
made about each returned file, and it refuses, with a named reason, when any link is missing.

    PYTHONPATH=src python scripts/review_production_path.py                # write record and doc
    PYTHONPATH=src python scripts/review_production_path.py --check        # compare with a fresh run
    PYTHONPATH=src python scripts/review_production_path.py status         # read the tree; exit 2 when refused
    PYTHONPATH=src python scripts/review_production_path.py intake-line --slot A --sent-from <commit> --decision D123

Nothing here is registered (`decided` is null in the record). A verdict of
`production_path_complete` says the bytes are bound and the operator's statement stands on the
page; it never says who answered. The negative controls are scripted files that copy the gold of
the tree, committed in temporary git repositories that are deleted; none is a review. The script
calls no model, reads no model output, writes no reviewer answer, no intake line and no decision,
and builds no `test_frozen` item (the pack population is `dev`).
"""

from __future__ import annotations

import argparse
import copy
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from contabench import frozen
from contabench.validators import review_pack as rp
from contabench.validators import review_score as rs
from contabench.validators import review_workflow as rw

ROOT = Path(__file__).resolve().parents[1]
OUT_REL = "data/manifests/review_production_path.json"
DOC_REL = "docs/REVIEW_PRODUCTION_PATH.md"
KITS_REL = "data/manifests/review_pack/kits.json"
REVIEW_REL = "data/review"
SPEC_REL = "data/closure/closure_spec.json"
BLIND_REL = "data/manifests/review_blind_minimum.json"

MARK = "REVIEW-INTAKE"
WITHDRAW = "REVIEW-INTAKE-WITHDRAWN"
_LINE = re.compile(
    rf"{MARK}: (D[0-9]{{3}}) slot=([A-Z]) kit=([0-9a-f]{{64}}) "
    r"sent_from=([0-9a-f]{40}) response=([0-9a-f]{64})"
)
# A line is a candidate when the marker is the first thing on it after markup and white space of
# any kind; prose that names the marker in mid-sentence is not one.
_CANDIDATE = re.compile(rf"[\s\u200b\ufeff>*+\-`~#|_]*{MARK}", re.IGNORECASE)
_SLOT = re.compile(r"slot=([A-Z])(?![0-9A-Za-z_])")

VERDICT_REFUSED = "refused"
VERDICT_COMPLETE = "production_path_complete"

# code -> (class, what it means, what moves it). The classes: `evidence` (a file of the review is
# missing or wrong), `binding` (the operator's line does not name the bytes), `history` (git does
# not show the order the protocol asks), `operator` (a decision the tree's own documents put
# before the answers is not recorded).
REFUSALS: dict[str, tuple[str, str, str]] = {
    "kits_not_this_trees": (
        "evidence",
        "the committed kit checksums are not the ones this tree builds",
        "make review-pack, and send no kit before it is committed",
    ),
    "no_response": (
        "evidence",
        "no reviewer's file is under data/review/responses",
        "two reviewers answer; make review-import RESPONSE=<file> for each",
    ),
    "responses_fewer_than_minimum": (
        "evidence",
        "fewer response files than the registered minimum of reviewers",
        "the missing reviewer answers; make review-import",
    ),
    "review_status_problem": (
        "evidence",
        "make review-status lists a problem (a file that no longer imports, a receipt that is "
        "not what the files give, a file that is not the review's)",
        "the problem printed; a response is never edited",
    ),
    "review_not_reported": (
        "evidence",
        "the review is not at the stage `reported`",
        "the next step of docs/REVIEW_PROTOCOL.md",
    ),
    "report_cannot_be_rebuilt": (
        "evidence",
        "the scorer refuses the committed responses or the resolution",
        "the problem the scorer prints",
    ),
    "report_not_what_the_files_give": (
        "evidence",
        "data/review/report.json is not, byte for byte, what the scorer builds from the "
        "committed responses, the resolution and DECISIONS.md",
        "make review-score with OUT=data/review/report.json; a report is never edited",
    ),
    "report_not_a_professional_review": (
        "evidence",
        "the rebuilt report's evidence_status is not professional_review",
        "nothing in this script; the report says which check did not hold",
    ),
    "no_git_history": (
        "history",
        "the tree is not a git work tree, so nothing shows when a file entered it",
        "run in a clone with history",
    ),
    "file_not_committed": (
        "history",
        "a file of the review is untracked or differs from the committed one",
        "commit data/review/ after each step, before the next",
    ),
    "response_changed_after_added": (
        "history",
        "the newest commit that touches a response file does not add it: the bytes were "
        "changed after they were taken in",
        "nothing; an answer in the tree is fixed, and a changed one is a new round",
    ),
    "response_added_more_than_once": (
        "history",
        "a response path was added more often than once per round",
        "archive the round (review-archive-round) before a response enters again",
    ),
    "gold_shown_before_answers_fixed": (
        "history",
        "the resolution or the report entered the tree in a commit that is not after the "
        "commits that added every response",
        "nothing in this round; the order is what makes the answers blind",
    ),
    "intake_line_missing": (
        "binding",
        "no intake line stands for the slot in DECISIONS.md",
        "the operator writes the line `intake-line` prints, in a dated entry",
    ),
    "intake_line_ambiguous": (
        "binding",
        "more than one intake line stands for the slot",
        "the operator withdraws the earlier line",
    ),
    "intake_line_names_other_response": (
        "binding",
        "the line's response hash is not the committed file's",
        "the operator withdraws the line and writes the one `intake-line` prints",
    ),
    "intake_line_names_other_kit": (
        "binding",
        "the line's kit hash is not the archive this tree builds for the slot",
        "if the pack changed after the kit was sent, the round is stale and is repeated",
    ),
    "sent_from_commit_unknown": (
        "binding",
        "the commit the line says the kit was built from is not in this repository",
        "fetch the history, or correct the line",
    ),
    "sent_from_not_in_history": (
        "binding",
        "that commit is not an ancestor of the commit that added the response",
        "correct the line; a kit is sent before its answer comes back",
    ),
    "kit_at_sent_from_differs": (
        "binding",
        "the kit checksums committed at that commit do not give the kit hash of the line",
        "correct the line, or repeat the round with the kit of the current pack",
    ),
    "operator_decision_open": (
        "operator",
        "a decision the tree's documents ask of the operator before any reviewer answers "
        "has no recorded answer",
        "a dated DECISIONS.md entry by the operator; `leave as registered` is an answer",
    ),
}
CLASSES = ("evidence", "history", "binding", "operator")


def _text(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def _load(name: str, rel: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def reason(code: str, detail: str, slot: str | None = None) -> dict[str, Any]:
    row: dict[str, Any] = {"code": code, "class": REFUSALS[code][0], "detail": detail}
    if slot is not None:
        row["slot"] = slot
    return row


# --- the operator's intake line --------------------------------------------------------------


def intake_line_text(decision: str, slot: str, kit: str, sent_from: str, response: str) -> str:
    line = f"{MARK}: {decision} slot={slot} kit={kit} sent_from={sent_from} response={response}"
    if _LINE.fullmatch(line) is None:
        raise ValueError("not the parts of an intake line: " + line)
    return line


def read_intake(text: str) -> dict[str, Any]:
    """Intake lines that stand, by slot, and every candidate line that does not, with the reason.

    A line stands only as a whole line at column 0 in the fixed form, between two empty lines,
    in the one entry whose heading carries the id the line names, on a line the page reader of
    the authorization line (`contabench.frozen._page`) does not call fenced, hidden or unread,
    in a file with no carriage return. A withdrawal is read the other way round: any line that
    starts with the withdrawal marker withdraws, in any context and across any white space, the
    lines above it for the slot it names, and for every slot when it names none. The reader may
    refuse a line a person would read as standing, and may not do the reverse.
    """
    raw = text.split("\n")
    page = frozen._page(text)
    spans = frozen._entry_spans(text)
    counts: dict[str, int] = {}
    for ident, _, _ in spans:
        counts[ident] = counts.get(ident, 0) + 1
    entry_of: dict[int, str] = {}
    for ident, start, end in spans:
        first = text.count("\n", 0, start)
        for index in range(first, first + text[start:end].count("\n") + 1):
            entry_of.setdefault(index, ident)
    granted: list[dict[str, Any]] = []
    refused: list[dict[str, Any]] = []
    withdrawals: list[dict[str, Any]] = []
    for index, line in enumerate(raw):
        if _CANDIDATE.match(line) is None:
            continue
        where = {"line": index + 1, "entry": entry_of.get(index)}
        if WITHDRAW.casefold() in line.casefold():
            found = _SLOT.search(" ".join(line.split()))
            withdrawals.append({**where, "slot": found.group(1) if found else None})
            continue
        m = _LINE.fullmatch(line)
        at = page[index]
        if "\r" in text:
            why = "the file holds a carriage return"
        elif m is None:
            why = "not a whole line at column 0 in the fixed form"
        elif entry_of.get(index) != m.group(1):
            why = f"names {m.group(1)} and stands in {entry_of.get(index) or 'no entry'}"
        elif counts[m.group(1)] != 1:
            why = f"{m.group(1)} heads more than one entry"
        elif index == 0 or raw[index - 1] != "" or index + 1 >= len(raw) or raw[index + 1] != "":
            why = "not between two empty lines"
        elif at.fenced or at.hidden or at.fence_unread_from or at.inline_unread or not at.plain:
            why = "the page reader does not read the line as standing on the page: " + (
                "fenced"
                if at.fenced
                else at.hidden or at.inline_unread or "below a line that may open a fence"
            )
        else:
            granted.append(
                {
                    **where,
                    "slot": m.group(2),
                    "kit_archive_sha256": m.group(3),
                    "sent_from": m.group(4),
                    "response_sha256": m.group(5),
                }
            )
            continue
        refused.append({**where, "reason": why})
    standing: dict[str, dict[str, Any]] = {}
    ambiguous: list[str] = []
    for slot in sorted({g["slot"] for g in granted}):
        cut = max((w["line"] for w in withdrawals if w["slot"] in (slot, None)), default=0)
        live = [g for g in granted if g["slot"] == slot and g["line"] > cut]
        if len(live) == 1:
            standing[slot] = live[0]
        elif live:
            ambiguous.append(slot)
    return {
        "standing": standing,
        "ambiguous": ambiguous,
        "refused": refused,
        "withdrawals": withdrawals,
    }


# --- git -------------------------------------------------------------------------------------


class Git:
    """Read-only questions to git about one work tree. No variable of the caller's git
    environment and no user or system configuration is read."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", LC_ALL="C")

    def run(self, *argv: str) -> tuple[int, str]:
        try:
            done = subprocess.run(
                ["git", "-C", str(self.root), "-c", "core.quotepath=off", *argv],
                capture_output=True,
                env=self.env,
                check=False,
            )
        except OSError:
            return 127, ""
        return done.returncode, done.stdout.decode("utf-8", "replace")

    def is_work_tree(self) -> bool:
        code, out = self.run("rev-parse", "--show-toplevel")
        return code == 0 and Path(out.strip()).resolve() == self.root.resolve()

    def committed(self, rel: str) -> bool:
        """Tracked, and the file on disk is the committed one."""
        if self.run("ls-files", "--error-unmatch", "--", rel)[0] != 0:
            return False
        code, out = self.run("status", "--porcelain", "--", rel)
        return code == 0 and out.strip() == ""

    def touches(self, rel: str) -> list[tuple[str, str]]:
        """(commit, status letter) for every commit that touches the path, newest first."""
        code, out = self.run("log", "--format=%x00%H", "--name-status", "--no-renames", "--", rel)
        rows = []
        for block in out.split("\x00")[1:] if code == 0 else []:
            lines = [ln for ln in block.split("\n") if ln.strip()]
            if len(lines) >= 2:
                rows.append((lines[0].strip(), lines[1].split("\t")[0][:1]))
        return rows

    def exists(self, commit: str) -> bool:
        return self.run("cat-file", "-e", f"{commit}^{{commit}}")[0] == 0

    def is_ancestor(self, older: str, newer: str) -> bool:
        return self.run("merge-base", "--is-ancestor", older, newer)[0] == 0

    def show(self, commit: str, rel: str) -> str | None:
        code, out = self.run("show", f"{commit}:{rel}")
        return out if code == 0 else None


# --- the reading -----------------------------------------------------------------------------


def operator_open(root: Path = ROOT) -> list[dict[str, str]]:
    """Decisions the tree's own documents put with the operator for the review, that have no
    recorded answer. Read from the closure specification, its signature reader, and the record of
    the blind-minimum packet; this function decides none and adds none."""
    closure = _load("_closure_matrix_for_review_production_path", "scripts/closure_matrix.py")
    spec = closure.load_spec(root)
    gates = closure.all_gates(spec, root)
    text = (root / "DECISIONS.md").read_text(encoding="utf-8")
    signed = closure.read_signatures(text, gates)["standing"]
    rows = [
        {
            "id": gate["id"],
            "question": gate["title"],
            "read_from": SPEC_REL,
            "packet": gate.get("packet") or "",
        }
        for gate in spec["gates"]
        if gate.get("issue") == 1
        and gate["kind"] == "decision"
        and gate["owner"] == "operator"
        and "choice" not in signed.get(gate["id"], {})
    ]
    blind = json.loads((root / BLIND_REL).read_text(encoding="utf-8"))
    if blind.get("decided") is None:
        rows += [
            {
                "id": f"blind-minimum-{q['id']}",
                "question": q["question"],
                "read_from": BLIND_REL,
                "packet": "docs/REVIEW_BLIND_MINIMUM_PACKET.md",
            }
            for q in blind["questions"]
        ]
    return rows


def evaluate(
    root: Path,
    pack: rp.ReviewPack,
    population: Sequence[Any],
    open_decisions: Sequence[dict[str, str]],
) -> dict[str, Any]:
    """Whether the review under `root` may be called production evidence, and every reason not.

    The registered gate is not opened, closed or reread here: `registered_gate` repeats what the
    scorer's rebuilt report says. A gate that fails is still production evidence of a failure.
    """
    reasons: list[dict[str, Any]] = []
    review_dir = root / REVIEW_REL
    decisions_path = root / "DECISIONS.md"
    # Read as bytes: `read_text` would turn a CRLF file into LF and hide what the reader refuses.
    raw_decisions = decisions_path.read_bytes().decode("utf-8") if decisions_path.is_file() else ""
    decisions = raw_decisions.replace("\r\n", "\n")  # what `make review-score` reads
    kits_path = root / KITS_REL
    if not kits_path.is_file() or json.loads(kits_path.read_text(encoding="utf-8")) != pack.kits:
        reasons.append(reason("kits_not_this_trees", KITS_REL))
    status = rw.review_status(review_dir, pack)
    intake = read_intake(raw_decisions)
    slots: dict[str, dict[str, Any]] = {}
    registered_gate = None
    git = Git(root)
    paths = rw.response_paths(review_dir)
    if not paths:
        reasons.append(reason("no_response", "data/review/responses holds no file"))
    else:
        reasons += [reason("review_status_problem", p) for p in status["problems"]]
        if len(paths) < rp.MIN_PROFESSIONAL_REVIEWERS:
            reasons.append(
                reason(
                    "responses_fewer_than_minimum",
                    f"{len(paths)} of {rp.MIN_PROFESSIONAL_REVIEWERS}",
                )
            )
        have_git = git.is_work_tree()
        if not have_git:
            reasons.append(reason("no_git_history", "git does not call this directory a work tree"))
        rounds = len(status["archived_rounds"])
        added_at: dict[str, str] = {}
        for path in paths:
            data = path.read_bytes()
            rel = path.relative_to(root).as_posix()
            try:
                slot = rs.parse_response(data.decode("utf-8"), pack, path.name)["reviewer"]["slot"]
            except (rs.ReviewInputError, UnicodeDecodeError):
                continue  # already a problem of review_status, with the parser's own words
            sha = rw.sha256_bytes(data)
            kit = pack.kits["slots"][slot]["archive_sha256"]
            line = intake["standing"].get(slot)
            row: dict[str, Any] = {
                "response_sha256": sha,
                "response_bytes": len(data),
                "kit_archive_sha256": kit,
                "intake_entry": line["entry"] if line else None,
                "sent_from": line["sent_from"] if line else None,
            }
            slots[slot] = row
            added = None
            if have_git:
                if not git.committed(rel):
                    reasons.append(reason("file_not_committed", rel, slot))
                touches = git.touches(rel)
                if touches and touches[0][1] != "A":
                    reasons.append(
                        reason("response_changed_after_added", f"{rel}: {touches[0][1]}", slot)
                    )
                elif touches:
                    added = added_at[slot] = touches[0][0]
                adds = sum(letter == "A" for _, letter in touches)
                if adds > 1 + rounds:
                    reasons.append(
                        reason(
                            "response_added_more_than_once",
                            f"{rel}: added {adds} times, {rounds} archived rounds",
                            slot,
                        )
                    )
            if slot in intake["ambiguous"]:
                reasons.append(reason("intake_line_ambiguous", f"slot {slot}", slot))
                continue
            if line is None:
                reasons.append(reason("intake_line_missing", f"slot {slot}", slot))
                continue
            if line["response_sha256"] != sha:
                reasons.append(
                    reason("intake_line_names_other_response", f"line {line['line']}", slot)
                )
            if line["kit_archive_sha256"] != kit:
                reasons.append(reason("intake_line_names_other_kit", f"line {line['line']}", slot))
            if not have_git:
                continue
            sent = line["sent_from"]
            if not git.exists(sent):
                reasons.append(reason("sent_from_commit_unknown", sent, slot))
                continue
            if added is not None and not git.is_ancestor(sent, added):
                reasons.append(reason("sent_from_not_in_history", sent, slot))
            then = git.show(sent, KITS_REL)
            try:
                kit_then = json.loads(then or "")["slots"][slot]["archive_sha256"]
            except (ValueError, KeyError, TypeError):
                kit_then = None
            if kit_then != line["kit_archive_sha256"]:
                reasons.append(reason("kit_at_sent_from_differs", sent, slot))
        if have_git:
            for name in (rw.RECEIPT_NAME, rw.ADJUDICATION_NAME, rw.REPORT_NAME):
                rel = f"{REVIEW_REL}/{name}"
                if not (root / rel).exists():
                    continue
                if not git.committed(rel):
                    reasons.append(reason("file_not_committed", rel))
                if name == rw.RECEIPT_NAME:
                    continue
                first = [commit for commit, letter in git.touches(rel) if letter == "A"][:1]
                for slot, added in sorted(added_at.items()):
                    if first and (first[0] == added or not git.is_ancestor(added, first[0])):
                        reasons.append(reason("gold_shown_before_answers_fixed", rel, slot))
        if status["stage"] != "reported":
            reasons.append(reason("review_not_reported", f"stage {status['stage']}"))
        report_path = review_dir / rw.REPORT_NAME
        if report_path.is_file():
            adjudication = review_dir / rw.ADJUDICATION_NAME
            try:
                report = rs.build_report(
                    pack,
                    population,
                    {p.name: p.read_text(encoding="utf-8") for p in paths},
                    adjudication.read_text(encoding="utf-8") if adjudication.is_file() else None,
                    decisions,
                )
            except (rs.ReviewInputError, UnicodeDecodeError) as exc:
                reasons.append(reason("report_cannot_be_rebuilt", str(exc).split("\n")[0]))
            else:
                if report_path.read_bytes() != rs.render_report(report).encode("utf-8"):
                    reasons.append(reason("report_not_what_the_files_give", rw.REPORT_NAME))
                if report["evidence_status"] != "professional_review":
                    reasons.append(
                        reason("report_not_a_professional_review", report["evidence_status"])
                    )
                registered_gate = {
                    "passed": report["gate"]["passed"],
                    "evidence_status": report["evidence_status"],
                }
    reasons += [reason("operator_decision_open", row["id"]) for row in open_decisions]
    complete = not reasons
    return {
        "verdict": VERDICT_COMPLETE if complete else VERDICT_REFUSED,
        "stage": status["stage"],
        "reasons": reasons,
        "reasons_by_class": {cls: sum(r["class"] == cls for r in reasons) for cls in CLASSES},
        "slots": dict(sorted(slots.items())),
        "intake_lines_refused": intake["refused"],
        "intake_withdrawals": intake["withdrawals"],
        "registered_gate": registered_gate,
        "says": (
            "The responses, the kits they answer, the order in which they entered the tree and "
            "the operator's intake lines are bound to each other. Who answered is the "
            "operator's statement in the entries named; nothing here checks it."
            if complete
            else "Not production evidence of a professional review."
        ),
    }


# --- scripted controls in temporary repositories ---------------------------------------------

_SCRATCH_DECISIONS = "# Scripted decision log of a control\n\n## 2000-01-01 — D000: Entry of the scripted controls\n\n- Scripted.\n"
_BLIND = _load("_review_blind_minimum_for_production_path", "scripts/review_blind_minimum.py")
_GAPS = _BLIND.gaps


class Scratch:
    """A temporary repository that holds what `evaluate` reads and nothing else of the tree."""

    def __init__(self, base: Path, pack: rp.ReviewPack, population: Sequence[Any]) -> None:
        self.root = base
        self.pack = pack
        self.population = population
        self.git = Git(base)
        self.git.env.update(
            GIT_AUTHOR_NAME="scripted control",
            GIT_AUTHOR_EMAIL="control@example.invalid",
            GIT_COMMITTER_NAME="scripted control",
            GIT_COMMITTER_EMAIL="control@example.invalid",
            GIT_AUTHOR_DATE="2000-01-01T00:00:00+00:00",
            GIT_COMMITTER_DATE="2000-01-01T00:00:00+00:00",
        )
        base.mkdir(parents=True, exist_ok=True)
        self._run("init", "-q", "-b", "main")
        self.write("DECISIONS.md", _SCRATCH_DECISIONS)
        self.write(KITS_REL, _text(pack.kits))
        self.kit_commit = self.commit("pack and kits")

    def _run(self, *argv: str) -> str:
        code, out = self.git.run(*argv)
        if code != 0:
            raise RuntimeError(f"git {' '.join(argv)} failed in a scripted control ({code})")
        return out.strip()

    def write(self, rel: str, text: str) -> None:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))

    def read(self, rel: str) -> str:
        return (self.root / rel).read_bytes().decode("utf-8")

    def commit(self, message: str) -> str:
        self._run("add", "-A")
        self._run("commit", "-q", "--allow-empty", "-m", message)
        return self._run("rev-parse", "HEAD")

    def take_in(self, data: dict[str, Any], *, commit: bool = True) -> str:
        """`review-import` of a scripted file, as the operator would run it."""
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "respostas.json"
            source.write_bytes(_text(data).encode("utf-8"))
            rw.import_response(source, self.pack, self.root / REVIEW_REL)
        slot = data["reviewer"]["slot"]
        return self.commit(f"response {slot}") if commit else ""

    def entry(self, ident: str, lines: Sequence[str]) -> None:
        text = self.read("DECISIONS.md").rstrip("\n")
        body = "\n\n".join(lines)
        self.write(
            "DECISIONS.md",
            f"{text}\n\n## 2000-01-02 — {ident}: Scripted Entry of a Control, Not a Decision\n\n"
            f"{body}\n",
        )

    def line(self, slot: str, decision: str, sent_from: str | None = None) -> str:
        return intake_line(self.root, self.pack, slot, sent_from or self.kit_commit, decision)

    def report(self, sheet_text: str | None = None) -> None:
        paths = rw.response_paths(self.root / REVIEW_REL)
        if sheet_text is not None:
            self.write(f"{REVIEW_REL}/{rw.ADJUDICATION_NAME}", sheet_text)
        report = rs.build_report(
            self.pack,
            self.population,
            {p.name: p.read_text(encoding="utf-8") for p in paths},
            sheet_text,
            self.read("DECISIONS.md"),
        )
        self.write(f"{REVIEW_REL}/{rw.REPORT_NAME}", rs.render_report(report))

    def scripted(self, slot: str) -> dict[str, Any]:
        return _GAPS.scripted(self.pack, list(self.population), slot)


def intake_line(root: Path, pack: rp.ReviewPack, slot: str, sent_from: str, decision: str) -> str:
    """The line the operator writes for one slot, computed from the committed bytes.

    Refuses when the response is not in the tree as a committed file. It prints a line; it
    writes none, and the statement the line stands for is the operator's."""
    rel = f"{REVIEW_REL}/responses/{slot}.json"
    path = root / rel
    if slot not in pack.kits["slots"] or not path.is_file():
        raise ValueError(f"{rel} is not in the tree; make review-import comes first")
    if not Git(root).committed(rel):
        raise ValueError(f"{rel} is not committed as it is on disk; commit it first")
    return intake_line_text(
        decision,
        slot,
        pack.kits["slots"][slot]["archive_sha256"],
        sent_from,
        rw.sha256_bytes(path.read_bytes()),
    )


def _complete(s: Scratch, *, lines: Callable[[Scratch], list[str]] | None = None) -> None:
    """Both scripted files taken in, one commit each; an entry with both lines; the report."""
    s.take_in(s.scripted("A"))
    s.take_in(s.scripted("B"))
    s.entry("D901", lines(s) if lines else [s.line("A", "D901"), s.line("B", "D901")])
    s.report()
    s.commit("intake entry and report")


def _with_line(change: Callable[[Scratch, str], list[str]]) -> Callable[[Scratch], None]:
    """The complete scripted tree, with slot A's line put through `change` (which returns the
    paragraphs that take its place)."""

    def build(s: Scratch) -> None:
        _complete(s, lines=lambda t: [*change(t, t.line("A", "D901")), t.line("B", "D901")])

    return build


def _open_item(s: Scratch, position: str) -> None:
    """File A leaves the first item of its kit open; the resolution clears it, with A's own
    position after seeing the gold as given."""
    a, b = s.scripted("A"), s.scripted("B")
    _BLIND._blank(a["items"][0])
    s.take_in(a)
    s.take_in(b)
    sheet = _BLIND.worksheet(s.pack, s.population, {"A": a, "B": b})
    text = json.loads(_BLIND.clear_all(sheet, ["scripted-A", "scripted-B"], "D902"))
    for item in text["items"]:
        item["reviewer_positions"]["A"] = position
    s.entry("D901", [s.line("A", "D901"), s.line("B", "D901")])
    s.entry("D902", ["- Scripted resolution; it resolves nothing."])
    s.report(_text(text))
    s.commit("intake entry, resolution and report")


def _control_rows() -> list[tuple[str, str, Callable[[Scratch], None], list[str]]]:
    """(name, what is planted, how the scratch tree is made, the codes the reading must give).

    The codes are compared as a sorted list with repeats removed: a control holds only when the
    reading gives those reasons and no other."""

    def one_response(s: Scratch) -> None:
        s.take_in(s.scripted("A"))
        s.entry("D901", [s.line("A", "D901")])
        s.commit("intake entry")

    def no_lines(s: Scratch) -> None:
        _complete(s, lines=lambda t: ["- No line."])

    def fixture_kind(s: Scratch) -> None:
        _complete(s)
        data = s.scripted("A")
        data["reviewer"]["reviewer_kind"] = "scripted_test_fixture"
        s.write(f"{REVIEW_REL}/responses/A.json", _text(data))
        s.commit("a file that says it is a fixture, put in place by hand")

    def edited_after(s: Scratch) -> None:
        _complete(s)
        data = json.loads(s.read(f"{REVIEW_REL}/responses/A.json"))
        data["items"][0]["notes_pt"] = "scripted: changed after the file was taken in"
        s.write(f"{REVIEW_REL}/responses/A.json", _text(data))
        s.write(
            f"{REVIEW_REL}/{rw.RECEIPT_NAME}",
            rw.render_receipt(rw.import_receipt(s.root / REVIEW_REL, s.pack)),
        )
        s.entry("D903", ["REVIEW-INTAKE-WITHDRAWN: D903 slot=A", s.line_unsafe("A", "D903")])
        s.report()
        s.commit("response replaced with its receipt, line and report rewritten to match")

    def swapped_twice(s: Scratch) -> None:
        _complete(s)
        s._run("rm", "-q", f"{REVIEW_REL}/responses/A.json")
        s.commit("response removed")
        data = s.scripted("A")
        data["items"][0]["notes_pt"] = "scripted: another file for the same slot"
        s.write(f"{REVIEW_REL}/responses/A.json", _text(data))
        s.write(
            f"{REVIEW_REL}/{rw.RECEIPT_NAME}",
            rw.render_receipt(rw.import_receipt(s.root / REVIEW_REL, s.pack)),
        )
        s.commit("another response added at the same path")
        s.entry("D903", ["REVIEW-INTAKE-WITHDRAWN: D903 slot=A", s.line("A", "D903")])
        s.report()
        s.commit("line and report rewritten to match")

    def not_committed(s: Scratch) -> None:
        s.take_in(s.scripted("A"))
        s.take_in(s.scripted("B"), commit=False)
        text = s.read(f"{REVIEW_REL}/responses/B.json")
        kit = s.pack.kits["slots"]["B"]["archive_sha256"]
        made = intake_line_text("D901", "B", kit, s.kit_commit, rw.sha256_bytes(text.encode()))
        s.entry("D901", [s.line("A", "D901"), made])
        s.report()

    def other_response(s: Scratch, line: str) -> list[str]:
        return [line[:-64] + "0" * 64]

    def other_kit(s: Scratch, line: str) -> list[str]:
        return [line.replace(s.pack.kits["slots"]["A"]["archive_sha256"], "0" * 64)]

    def kit_of_b(s: Scratch, line: str) -> list[str]:
        kits = s.pack.kits["slots"]
        return [line.replace(kits["A"]["archive_sha256"], kits["B"]["archive_sha256"])]

    def unknown_commit(s: Scratch, line: str) -> list[str]:
        return [line.replace(s.kit_commit, "0" * 40)]

    def sent_after(s: Scratch) -> None:
        s.take_in(s.scripted("A"))
        late = s.take_in(s.scripted("B"))
        s.entry("D901", [s.line("A", "D901", late), s.line("B", "D901")])
        s.report()
        s.commit("intake entry and report")

    def kit_changed_since(s: Scratch) -> None:
        other = copy.deepcopy(s.pack.kits)
        other["slots"]["A"]["archive_sha256"] = "1" * 64
        s.write(KITS_REL, _text(other))
        early = s.commit("kit checksums of another pack")
        s.write(KITS_REL, _text(s.pack.kits))
        s.commit("kit checksums of this pack")
        _complete(s, lines=lambda t: [t.line("A", "D901", early), t.line("B", "D901")])

    def kits_file_differs(s: Scratch) -> None:
        _complete(s)
        other = copy.deepcopy(s.pack.kits)
        other["slots"]["A"]["archive_sha256"] = "1" * 64
        s.write(KITS_REL, _text(other))
        s.commit("kit checksums changed after the review")

    def gold_with_answers(s: Scratch) -> None:
        s.take_in(s.scripted("A"))
        s.take_in(s.scripted("B"), commit=False)
        s.report()
        s.commit("response B and the report in one commit")
        s.entry("D901", [s.line("A", "D901"), s.line("B", "D901")])
        s.commit("intake entry")
        s.report()
        s.commit("report again")

    def report_edited(s: Scratch) -> None:
        _complete(s)
        rel = f"{REVIEW_REL}/{rw.REPORT_NAME}"
        s.write(rel, s.read(rel).replace("\n", "\n ", 1))
        s.commit("report edited by hand")

    def no_report(s: Scratch) -> None:
        s.take_in(s.scripted("A"))
        s.take_in(s.scripted("B"))
        s.entry("D901", [s.line("A", "D901"), s.line("B", "D901")])
        s.commit("intake entry")

    def no_git(s: Scratch) -> None:
        _complete(s)
        shutil.rmtree(s.root / ".git")

    def stray_file(s: Scratch) -> None:
        _complete(s)
        s.write(f"{REVIEW_REL}/notes.json", "{}\n")
        s.commit("a file that is not the review's")

    def withdrawn(mark: str) -> Callable[[Scratch], None]:
        def build(s: Scratch) -> None:
            _complete(s)
            s.entry("D903", [mark])
            s.report()
            s.commit("withdrawal")

        return build

    def twice(s: Scratch) -> None:
        _complete(s)
        s.entry("D903", [s.line("A", "D903")])
        s.report()
        s.commit("a second line for slot A")

    def crlf(s: Scratch) -> None:
        _complete(s)
        s.write("DECISIONS.md", s.read("DECISIONS.md").replace("\n", "\r\n"))
        s.report()
        s.commit("decision log saved with CRLF line ends")

    def repeated_entry(s: Scratch) -> None:
        _complete(s)
        s.entry("D901", ["- A second entry under the same id."])
        s.report()
        s.commit("the entry id heads two entries")

    line_contexts: list[tuple[str, str, Callable[[Scratch, str], list[str]]]] = [
        ("in_a_code_fence", "inside a ``` fence", lambda s, ln: ["```\n" + ln + "\n```"]),
        ("in_a_tilde_fence", "inside a ~~~ fence", lambda s, ln: ["~~~\n\n" + ln + "\n\n~~~"]),
        ("in_an_html_comment", "inside an HTML comment", lambda s, ln: ["<!--", ln, "-->"]),
        ("in_a_details_element", "inside <details>", lambda s, ln: ["<details>", ln]),
        ("indented_four_spaces", "indented by four spaces", lambda s, ln: ["    " + ln]),
        ("in_a_blockquote", "after `> `", lambda s, ln: ["> " + ln]),
        ("as_a_list_item", "after `- `", lambda s, ln: ["- " + ln]),
        ("in_backticks", "wrapped in backticks", lambda s, ln: ["`" + ln + "`"]),
        ("after_a_label", "after a bold label", lambda s, ln: ["**Intake:** " + ln]),
        ("no_blank_line_above", "directly under a paragraph", lambda s, ln: ["Text.\n" + ln]),
        ("no_blank_line_below", "directly above a paragraph", lambda s, ln: [ln + "\nText."]),
        ("setext_underline", "underlined as a heading", lambda s, ln: [ln + "\n==="]),
        (
            "nbsp_for_a_space",
            "a no-break space for a space",
            lambda s, ln: [ln.replace(" ", "\u00a0", 1)],
        ),
        ("trailing_space", "a space after the line", lambda s, ln: [ln + " "]),
        ("trailing_nbsp", "a no-break space after the line", lambda s, ln: [ln + "\u00a0"]),
        ("leading_bom", "a byte-order mark before the line", lambda s, ln: ["\ufeff" + ln]),
        ("zero_width_space", "a zero-width space before the line", lambda s, ln: ["\u200b" + ln]),
        ("nbsp_line_above", "a no-break space on the line above", lambda s, ln: ["\u00a0\n" + ln]),
        (
            "line_separator_inside",
            "U+2028 inside the line",
            lambda s, ln: [ln.replace(" ", "\u2028", 1)],
        ),
        (
            "lower_case_marker",
            "the marker in lower case",
            lambda s, ln: [ln.replace(MARK, MARK.lower())],
        ),
        (
            "upper_case_hash",
            "the response hash in upper case",
            lambda s, ln: [ln[:-64] + ln[-64:].upper()],
        ),
        (
            "short_commit",
            "the commit shortened to 12 characters",
            lambda s, ln: [ln.replace(s.kit_commit, s.kit_commit[:12])],
        ),
        (
            "names_another_entry",
            "naming D900 inside D901",
            lambda s, ln: [ln.replace("D901", "D900")],
        ),
        (
            "below_an_open_code_span",
            "below a line that leaves a backtick open",
            lambda s, ln: ["An open ` span.", ln],
        ),
        (
            "below_an_unread_fence",
            "below a fence-like line the reader does not read",
            lambda s, ln: ["<div>\n```", ln],
        ),
    ]
    missing = ["intake_line_missing"]
    rows: list[tuple[str, str, Callable[[Scratch], None], list[str]]] = [
        (
            "one_response_only",
            "one scripted file taken in, with its line",
            one_response,
            ["responses_fewer_than_minimum", "review_not_reported"],
        ),
        ("no_intake_line", "both files and the report, no line in any entry", no_lines, missing),
        (
            "fixture_file_put_in_place_by_hand",
            "a file that declares scripted_test_fixture written over response A and committed",
            fixture_kind,
            [
                "intake_line_names_other_response",
                "report_not_a_professional_review",
                "report_not_what_the_files_give",
                "response_changed_after_added",
                "review_status_problem",
            ],
        ),
        (
            "response_edited_with_receipt_line_and_report",
            "response A changed in a later commit; receipt, intake line and report rewritten to match",
            edited_after,
            ["response_changed_after_added"],
        ),
        (
            "response_removed_and_added_again",
            "response A removed in one commit and another file added at its path in the next, everything else rewritten to match",
            swapped_twice,
            ["gold_shown_before_answers_fixed", "response_added_more_than_once"],
        ),
        (
            "response_not_committed",
            "response B, the line and the report on disk and not committed",
            not_committed,
            ["file_not_committed"],
        ),
        (
            "line_names_another_response",
            "slot A's line with a response hash of zeros",
            _with_line(other_response),
            ["intake_line_names_other_response"],
        ),
        (
            "line_names_another_kit",
            "slot A's line with a kit hash of zeros",
            _with_line(other_kit),
            ["intake_line_names_other_kit", "kit_at_sent_from_differs"],
        ),
        (
            "line_names_the_other_slots_kit",
            "slot A's line with slot B's kit hash",
            _with_line(kit_of_b),
            ["intake_line_names_other_kit", "kit_at_sent_from_differs"],
        ),
        (
            "sent_from_unknown_commit",
            "slot A's line with a commit of zeros",
            _with_line(unknown_commit),
            ["sent_from_commit_unknown"],
        ),
        (
            "sent_from_after_the_response",
            "slot A's line names a commit made after response A was added",
            sent_after,
            ["sent_from_not_in_history"],
        ),
        (
            "kit_differs_at_the_commit_named",
            "slot A's line names an earlier commit whose kit checksums were another pack's",
            kit_changed_since,
            ["kit_at_sent_from_differs"],
        ),
        (
            "kit_checksums_changed_after_the_review",
            "the committed kit checksums changed after the report",
            kits_file_differs,
            ["kits_not_this_trees"],
        ),
        (
            "report_in_the_commit_of_a_response",
            "response B and a report enter in one commit",
            gold_with_answers,
            ["gold_shown_before_answers_fixed"],
        ),
        (
            "report_edited_by_hand",
            "one space added to the committed report",
            report_edited,
            ["report_not_what_the_files_give"],
        ),
        ("no_report", "both files and both lines, no report", no_report, ["review_not_reported"]),
        (
            "exported_without_git",
            "the complete scripted tree with .git removed",
            no_git,
            ["no_git_history"],
        ),
        (
            "file_that_is_not_the_reviews",
            "a further JSON file under data/review",
            stray_file,
            ["review_status_problem"],
        ),
        (
            "line_withdrawn",
            "a later entry withdraws slot A's line",
            withdrawn("REVIEW-INTAKE-WITHDRAWN: D903 slot=A"),
            missing,
        ),
        (
            "line_withdrawn_across_nbsp",
            "the withdrawal written with no-break spaces",
            withdrawn("REVIEW-INTAKE-WITHDRAWN:\u00a0D903\u00a0slot=A"),
            missing,
        ),
        (
            "line_withdrawn_in_a_list_item",
            "the withdrawal as a list item in lower case",
            withdrawn("- review-intake-withdrawn: D903 slot=A"),
            missing,
        ),
        (
            "line_withdrawn_naming_no_slot",
            "a withdrawal that names no slot withdraws both",
            withdrawn("REVIEW-INTAKE-WITHDRAWN: D903"),
            missing,
        ),
        (
            "two_lines_for_one_slot",
            "a second standing line for slot A in a later entry",
            twice,
            ["intake_line_ambiguous"],
        ),
        ("decision_log_with_crlf", "the decision log saved with CRLF line ends", crlf, missing),
        (
            "entry_id_heads_two_entries",
            "a second entry under the id that carries the lines",
            repeated_entry,
            missing,
        ),
    ]
    rows += [
        (f"line_{name}", f"slot A's line {what}", _with_line(change), missing)
        for name, what, change in line_contexts
    ]
    return rows


def _line_unsafe(self: Scratch, slot: str, decision: str) -> str:
    """The line for bytes on disk that are not committed yet; only a control writes one."""
    data = (self.root / REVIEW_REL / "responses" / f"{slot}.json").read_bytes()
    kit = self.pack.kits["slots"][slot]["archive_sha256"]
    return intake_line_text(decision, slot, kit, self.kit_commit, rw.sha256_bytes(data))


Scratch.line_unsafe = _line_unsafe  # type: ignore[attr-defined]


def _codes(result: dict[str, Any]) -> list[str]:
    return sorted({r["code"] for r in result["reasons"]})


def run_scratch(
    pack: rp.ReviewPack,
    population: Sequence[Any],
    make: Callable[[Scratch], None],
    open_decisions: Sequence[dict[str, str]] = (),
) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="review_production_path_") as tmp:
        scratch = Scratch(Path(tmp) / "tree", pack, population)
        make(scratch)
        return evaluate(scratch.root, pack, population, open_decisions)


def controls(pack: rp.ReviewPack, population: Sequence[Any]) -> list[dict[str, Any]]:
    rows = []
    for name, plants, make, expected in _control_rows():
        result = run_scratch(pack, population, make)
        observed = _codes(result)
        rows.append(
            {
                "control": name,
                "planted": plants,
                "expected_reasons": sorted(expected),
                "observed_reasons": observed,
                "verdict": result["verdict"],
                "held": observed == sorted(expected) and result["verdict"] == VERDICT_REFUSED,
            }
        )
    return rows


def limits_demonstrated(
    pack: rp.ReviewPack, population: Sequence[Any], open_decisions: Sequence[dict[str, str]]
) -> list[dict[str, Any]]:
    """What the path lets through, each observed on scripted files. A limit is not a control
    that held."""

    def summary(result: dict[str, Any]) -> dict[str, Any]:
        return {
            "verdict": result["verdict"],
            "reasons": _codes(result),
            "registered_gate": result["registered_gate"],
        }

    def one_commit(s: Scratch) -> None:
        s.take_in(s.scripted("A"), commit=False)
        s.take_in(s.scripted("B"), commit=False)
        s.commit("both responses in one commit")
        s.entry("D901", [s.line("A", "D901"), s.line("B", "D901")])
        s.report()
        s.commit("intake entry and report")

    return [
        {
            "limit": "scripted_files_with_the_operator_decisions_taken_as_answered",
            "what": (
                "Two scripted files that copy the gold and declare `professional`, taken in "
                "by review-import, one commit each, an entry with both lines the tool prints, "
                "the report. The list of open operator decisions is passed empty, which is "
                "not the state of the tree."
            ),
            "observed": summary(run_scratch(pack, population, _complete)),
            "means": (
                "The path does not tell a scripted file from a person's. With every decision "
                "answered, what stands between scripted files and the verdict is the "
                "operator's line and nothing a program checks."
            ),
        },
        {
            "limit": "the_same_scripted_files_with_the_decisions_as_they_are",
            "what": "The same tree, read with the operator decisions open in the tree today.",
            "observed": summary(run_scratch(pack, population, _complete, open_decisions)),
            "means": (
                "Today the only reasons that refuse the scripted pair are operator decisions "
                "that have no recorded answer."
            ),
        },
        {
            "limit": "no_blind_answer_on_an_item_then_cleared",
            "what": (
                "File A marks one item cannot_determine; the resolution clears it with both "
                "positions gold_right, citing a scripted entry."
            ),
            "observed": summary(
                run_scratch(pack, population, lambda s: _open_item(s, "gold_right"))
            ),
            "means": (
                "The path adds no rule on blind agreement (D125, D148): what the registered "
                "gate passes, the path calls complete."
            ),
        },
        {
            "limit": "a_closed_registered_gate_is_still_complete",
            "what": (
                "The same open item, with reviewer A's own position gold_wrong, so the item "
                "counts as an error and the registered gate closes."
            ),
            "observed": summary(
                run_scratch(pack, population, lambda s: _open_item(s, "gold_wrong"))
            ),
            "means": (
                "Completeness is about where the evidence came from. A failed gate is "
                "reported as a failed gate and is not refused as evidence."
            ),
        },
        {
            "limit": "both_responses_in_one_commit",
            "what": "Both scripted files taken in and committed together.",
            "observed": summary(run_scratch(pack, population, one_commit)),
            "means": (
                "The path asks that the report come after the responses, not that each "
                "response have a commit of its own."
            ),
        },
    ]


# --- the record ------------------------------------------------------------------------------


def packet(pack: rp.ReviewPack) -> dict[str, Any]:
    """Exactly what each reviewer is sent, and what is never sent, by hash."""
    manifest_files = pack.manifest["files"]
    return {
        "pack_items_sha256": pack.kits["pack_items_sha256"],
        "instructions_sha256": pack.kits["instructions_sha256"],
        "archive_format": pack.kits["archive_format"],
        "slots": {
            slot: {
                "send_this_file_and_nothing_else": block["archive_name"],
                "archive_sha256": block["archive_sha256"],
                "archive_bytes": block["archive_bytes"],
                "files_in_the_archive": block["files"],
                "response_template_sha256": block["response_template_sha256"],
                "order_sha256": pack.manifest["reviewers"][slot]["order_sha256"],
                "build": f"make review-kit REVIEWER={slot} OUT=<new directory>",
                "verify": f"make review-kit-verify REVIEWER={slot} KIT=<the archive>",
            }
            for slot, block in sorted(pack.kits["slots"].items())
        },
        "never_sent": {
            "data/manifests/review_pack/key.jsonl": manifest_files["key.jsonl"]["sha256"],
            "data/manifests/review_pack/manifest.json": "holds the key's hashes and both orders",
            "data/manifests/review_pack/COVERAGE.md": manifest_files["COVERAGE.md"]["sha256"],
            "data/manifests/review_pack/randomization_audit.json": "names key labels",
            "data/manifests/review_pack/kits.json": "the other reviewer's checksums",
            "the repository, its address, or any other file of it": "",
        },
    }


def response_schema(pack: rp.ReviewPack) -> dict[str, Any]:
    """What a returned file is held to, read from the parser; nothing is added to it."""
    template = rp.response_template(pack, sorted(pack.kits["slots"])[0])
    return {
        "parser": "contabench.validators.review_score.parse_response (strict; repairs nothing)",
        "schema_version": template["schema_version"],
        "top_level_keys": sorted(rs._RESPONSE_KEYS),
        "reviewer_keys": sorted(rs._REVIEWER_KEYS),
        "item_keys": sorted(rs._ITEM_KEYS),
        "items_per_response": len(template["items"]),
        "convention_questions": [c["question_id"] for c in template["conventions"]],
        "the_file_names_its_pack": "pack_items_sha256, compared with the committed items.jsonl",
        "the_file_does_not_name": (
            "the kit archive it was filled from, the commit the kit was built on, or its own "
            "hash; the intake line carries those three"
        ),
    }


BINDING_CHAIN: tuple[dict[str, str], ...] = (
    {
        "link": "kit archive -> pack",
        "held_by": "data/manifests/review_pack/kits.json, rebuilt by make review-pack-check",
        "status": "registered (CONTRACTS.md section 10, Orders and kits)",
    },
    {
        "link": "response -> pack and kit order",
        "held_by": "pack_items_sha256 in the file and the item order of the slot's kit, read "
        "by review-import and again by the scorer",
        "status": "registered (section 10, Import)",
    },
    {
        "link": "response bytes -> receipt",
        "held_by": "data/review/import_receipt.json, rebuilt from the response files by "
        "review-status",
        "status": "registered (section 10, Import)",
    },
    {
        "link": "response bytes -> resolution",
        "held_by": "response_sha256 in the adjudication worksheet, compared by the scorer",
        "status": "registered (section 10, Resolution)",
    },
    {
        "link": "responses and resolution -> report",
        "held_by": "this script rebuilds the report and compares bytes; make review-score "
        "writes it",
        "status": "not registered; read by this script only",
    },
    {
        "link": "response bytes -> the commit that added them, never touched since",
        "held_by": "git history, read by this script",
        "status": "not registered; read by this script only",
    },
    {
        "link": "responses -> report and resolution, in that order of commits",
        "held_by": "git history, read by this script",
        "status": "not registered; read by this script only",
    },
    {
        "link": "response bytes -> kit archive sent -> commit the kit was built on",
        "held_by": "the operator's intake line in DECISIONS.md, read by this script",
        "status": "not registered; read by this script only",
    },
    {
        "link": "response -> a person engaged as a professional",
        "held_by": "the operator's words in the entry that carries the line, and a record "
        "outside the repository",
        "status": "checked by nothing in the tree",
    },
)

CHECKLIST: tuple[dict[str, str], ...] = (
    {
        "step": "1. Answer the open questions",
        "who": "operator",
        "do": "Answer each question listed under `Operator decisions open` in a dated "
        "DECISIONS.md entry, before a kit is sent. `Leave as registered` is an answer. An answer "
        "that changes a rule changes CONTRACTS.md section 10 and the scorer in the same commit.",
        "command": "make closure-preflight ACTION=tag OWNER=operator",
        "refused_until": "operator_decision_open",
    },
    {
        "step": "2. Fix the pack",
        "who": "operator",
        "do": "On the commit to send from, with a clean work tree: the pack and its kits are "
        "the tree's. Note the full commit id; it is the `sent_from` of both lines.",
        "command": "make review-pack-check && git rev-parse HEAD",
        "refused_until": "kits_not_this_trees",
    },
    {
        "step": "3. Build and send each kit",
        "who": "operator",
        "do": "Build each archive, compare its SHA-256 with the packet table below, and send "
        "the archive and nothing else to one reviewer. Keep who the reviewer is, their "
        "registration and the engagement outside the repository.",
        "command": "make review-kit REVIEWER=A OUT=<new dir>; make review-kit-verify "
        "REVIEWER=A KIT=<archive>; the same for B",
        "refused_until": "",
    },
    {
        "step": "4. Take in each returned file",
        "who": "operator",
        "do": "Run the format check, return the file to the reviewer if it lists a problem "
        "(never edit it), take it in, and commit data/review/ before anything else is done.",
        "command": "contabench review-check <file>; make review-import RESPONSE=<file>; git commit",
        "refused_until": "no_response, responses_fewer_than_minimum, review_status_problem, "
        "file_not_committed",
    },
    {
        "step": "5. State where each file came from",
        "who": "operator",
        "do": "Write a dated DECISIONS.md entry that says, in the operator's own words, that "
        "each response is the file returned by a professional engaged for that slot and how "
        "that is recorded outside the repository. Put each printed line in it as a paragraph "
        "of its own. The line is a statement by the operator; no session writes one.",
        "command": "make review-intake-line SLOT=A SENT_FROM=<commit of step 2> "
        "DECISION=<the entry's id>; the same for B",
        "refused_until": "intake_line_missing, intake_line_ambiguous, "
        "intake_line_names_other_response, intake_line_names_other_kit, "
        "sent_from_commit_unknown, sent_from_not_in_history, kit_at_sent_from_differs",
    },
    {
        "step": "6. Resolve and report",
        "who": "operator and reviewers",
        "do": "Only now write the worksheet, which shows the gold. Resolve the open items "
        "under the rule answered in step 1, each in a decision entry, write the report and "
        "commit.",
        "command": 'make review-score RESPONSES="data/review/responses/A.json '
        'data/review/responses/B.json" TEMPLATE=data/review/adjudication.json, then with '
        "ADJUDICATION= and OUT=data/review/report.json",
        "refused_until": "gold_shown_before_answers_fixed, review_not_reported, "
        "report_cannot_be_rebuilt, report_not_what_the_files_give, "
        "report_not_a_professional_review",
    },
    {
        "step": "7. Read the verdict",
        "who": "operator",
        "do": "The command exits 0 only when no reason is left. It prints the registered "
        "gate beside the verdict; a closed gate is published as closed.",
        "command": "make review-production-status",
        "refused_until": "",
    },
)

LIMITS: tuple[str, ...] = (
    "Nothing here is registered. CONTRACTS.md section 10, the scorer and the import are as "
    "they were, and no closure gate reads this script. Whether the path becomes a rule of "
    "section 10 or a gate is the operator's.",
    "The path cannot tell a scripted file from a person's. `limits_demonstrated` shows two "
    "scripted files reaching the verdict once the operator decisions are taken as answered. "
    "The intake line is a statement; nothing checks that it is true or who wrote it.",
    "Git history can be rewritten. A response replaced by amending or rebasing the commit "
    "that added it leaves nothing for this script to read; a pushed branch and the hosted "
    "run of each commit are what fix it, and neither is read here.",
    "A shallow clone that does not hold the commit a line names refuses with "
    "sent_from_commit_unknown; that is a refusal of the clone, not of the review.",
    "The commit a line names is shown to hold the kit checksums of the line. That the "
    "archive was sent from that commit, or sent at all, is the operator's statement.",
    "The path adds no rule on blind agreement, adjudicators or cited entries. The candidate "
    "rules of DECISIONS.md D148 are not applied, and a review with no blind answer that the "
    "registered gate passes is complete here once its files are bound.",
    "The open operator decisions are read from the closure specification (decision gates of "
    "issue 1) and from the `decided` field of the blind-minimum record. That field is typed in "
    "scripts/review_blind_minimum.py; an operator answer to its six questions needs a change "
    "there, in the entry that answers them.",
    "Asking for those decisions before the verdict is this script's reading of "
    "docs/REVIEW_PROTOCOL.md, ISSUES.md issue 1 and docs/REVIEW_BLIND_MINIMUM_PACKET.md, which "
    "say the answers come before any reviewer answers. It is not a registered rule.",
    "The page reader is the one of the authorization line (src/contabench/frozen.py), called "
    "through private functions. It may call a visible line hidden and not the reverse, as far "
    "as its own tests show; the intake reader adds the conditions listed in the record.",
    "Every control ran once per build, in temporary repositories made with the git on the "
    "machine. The record holds outcomes and no commit id.",
)


def build() -> dict[str, Any]:
    population = rp.population_items()
    pack = rp.build_review_pack(population)
    problems = rp.check_review_pack(pack=pack)
    if problems:
        raise SystemExit("the committed pack is not this tree's:\n" + "\n".join(problems))
    open_decisions = operator_open(ROOT)
    rows = controls(pack, population)
    return {
        "what_this_is": (
            "The path from a kit sent to a reviewer to a report that may be called production "
            "evidence: the packet by hash, what a returned file is held to, the links that "
            "bind it, the operator's intake line, every reason the path refuses, the tree read "
            "today, and negative controls on scripted files in temporary repositories. No "
            "reviewer has answered, nothing here is registered, and nothing here is evidence "
            "about the gold."
        ),
        "evidence_status": "no_review_scripted_controls_only",
        "decided": None,
        "registered": False,
        "written_by": "scripts/review_production_path.py",
        "pack_items_sha256": pack.manifest["files"]["items.jsonl"]["sha256"],
        "packet": packet(pack),
        "response_schema": response_schema(pack),
        "binding_chain": list(BINDING_CHAIN),
        "intake_line": {
            "form": f"{MARK}: D<nnn> slot=<A|B> kit=<sha256 of the kit archive> "
            "sent_from=<full commit id> response=<sha256 of the response file>",
            "withdrawal_form": f"{WITHDRAW}: D<nnn> slot=<A|B>",
            "printed_by": "make review-intake-line SLOT= SENT_FROM= DECISION=",
            "stands_only": [
                "as a whole line at column 0, in the fixed form, lower-case hexadecimal",
                "between two empty lines",
                "in the one entry whose heading carries the id the line names",
                "on a line the page reader does not call fenced, hidden or unread",
                "in a file with no carriage return",
                "alone for its slot among the lines below the last withdrawal",
            ],
            "withdrawn_by": (
                "any line that starts with the withdrawal marker, in any context, letter case "
                "or white space; it withdraws the lines above it for the slot it names, and "
                "for every slot when it names none"
            ),
        },
        "refusals": {
            code: {"class": cls, "means": means, "moved_by": moved}
            for code, (cls, means, moved) in REFUSALS.items()
        },
        "operator_decisions_open": open_decisions,
        "operator_checklist": list(CHECKLIST),
        "tree_today": evaluate(ROOT, pack, population, open_decisions),
        "controls": rows,
        "n_controls": len(rows),
        "n_held": sum(row["held"] for row in rows),
        "all_held": all(row["held"] for row in rows),
        "refusals_no_control_reaches": sorted(
            set(REFUSALS)
            - {code for row in rows for code in row["observed_reasons"]}
            - {"no_response", "operator_decision_open"}
        ),
        "limits_demonstrated": limits_demonstrated(pack, population, open_decisions),
        "limits": list(LIMITS),
    }


# --- the document ----------------------------------------------------------------------------


def _cell(text: Any) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def render_doc(record: dict[str, Any]) -> str:
    today = record["tree_today"]
    out = [
        "# Professional review: the production-evidence path and the operator's checklist",
        "",
        "Generated by `make review-production-path` from "
        f"`{OUT_REL}`. Do not edit. **No reviewer has answered, nothing below is registered, "
        "and nothing below is decided.** The registered gate is the one of `CONTRACTS.md` "
        "section 10 and `docs/REVIEW_PROTOCOL.md`; this document is the step around it: what is "
        "sent, what binds a returned file to it, and when the report may be called production "
        "evidence of a professional review. Every control was run on scripted files that copy "
        "the gold of the tree; none is evidence about the gold.",
        "",
        "## The tree today",
        "",
        f"- Verdict of `make review-production-status`: `{today['verdict']}`. Review stage: "
        f"`{today['stage']}`.",
        "- Reasons, by class: "
        + ", ".join(f"{cls} {n}" for cls, n in today["reasons_by_class"].items())
        + ".",
    ]
    out += [f"  - `{r['code']}`: {_cell(r['detail'])}" for r in today["reasons"]]
    out += [
        "",
        "## Operator decisions open",
        "",
        "Each is read from the file named and has no recorded answer. The path refuses while "
        "one is open, because the tree's documents put these answers before any reviewer "
        "answers; that reading is this script's and is not registered. `Leave as registered` "
        "is an answer to each. This document proposes no answer.",
        "",
        "| Id | Question | Read from | Packet |",
        "|---|---|---|---|",
    ]
    out += [
        f"| `{row['id']}` | {_cell(row['question'])} | `{row['read_from']}` | "
        + (f"`{row['packet']}`" if row["packet"] else "")
        + " |"
        for row in record["operator_decisions_open"]
    ]
    out += [
        "",
        "Also the operator's, and outside what a program can read: how it is recorded who each "
        "reviewer is (`ISSUES.md` issue 1).",
        "",
        "## Checklist",
        "",
        "| Step | Who | What | Command | The path refuses with, until done |",
        "|---|---|---|---|---|",
    ]
    out += [
        f"| {_cell(row['step'])} | {row['who']} | {_cell(row['do'])} | `{_cell(row['command'])}` "
        f"| {_cell(row['refused_until'])} |"
        for row in record["operator_checklist"]
    ]
    pk = record["packet"]
    out += [
        "",
        "## The packet",
        "",
        f"Pack items `{pk['pack_items_sha256']}`; instructions `{pk['instructions_sha256']}`; "
        f"archive: {pk['archive_format']}.",
        "",
        "| Slot | Send this file and nothing else | SHA-256 | Bytes | Empty response file "
        "SHA-256 |",
        "|---|---|---|---|---|",
    ]
    out += [
        f"| {slot} | `{row['send_this_file_and_nothing_else']}` | `{row['archive_sha256']}` | "
        f"{row['archive_bytes']} | `{row['response_template_sha256']}` |"
        for slot, row in pk["slots"].items()
    ]
    out += ["", "Files in each archive:", ""]
    for slot, row in pk["slots"].items():
        out += [f"- {slot}: " + ", ".join(f"`{n}`" for n in row["files_in_the_archive"])]
    out += ["", "Never sent:", ""]
    out += [f"- `{name}`" if name.startswith("data/") else f"- {name}" for name in pk["never_sent"]]
    schema = record["response_schema"]
    out += [
        "",
        "## What a returned file is held to",
        "",
        f"- Parser: `{schema['parser']}`; schema version {schema['schema_version']}; "
        f"{schema['items_per_response']} items in the order of the slot's kit.",
        "- Keys: "
        + ", ".join(f"`{k}`" for k in schema["top_level_keys"])
        + "; reviewer: "
        + ", ".join(f"`{k}`" for k in schema["reviewer_keys"])
        + "; item: "
        + ", ".join(f"`{k}`" for k in schema["item_keys"])
        + ".",
        f"- The file names its pack: {schema['the_file_names_its_pack']}.",
        f"- The file does not name: {schema['the_file_does_not_name']}.",
        "",
        "## What binds what",
        "",
        "| Link | Held by | Status |",
        "|---|---|---|",
    ]
    out += [
        f"| {_cell(row['link'])} | {_cell(row['held_by'])} | {_cell(row['status'])} |"
        for row in record["binding_chain"]
    ]
    il = record["intake_line"]
    out += [
        "",
        "## The intake line",
        "",
        "One per slot, written by the operator in a dated `DECISIONS.md` entry after the "
        f"response is committed. `{il['printed_by']}` prints it from the committed bytes.",
        "",
        "```",
        il["form"],
        il["withdrawal_form"],
        "```",
        "",
        "It stands only:",
        "",
    ]
    out += [f"- {rule}" for rule in il["stands_only"]]
    out += [
        "",
        f"It is withdrawn by {il['withdrawn_by']}.",
        "",
        "## Refusals",
        "",
        "`make review-production-status` exits 2 and prints every reason that applies.",
        "",
        "| Reason | Class | Means | Moved by |",
        "|---|---|---|---|",
    ]
    out += [
        f"| `{code}` | {row['class']} | {_cell(row['means'])} | {_cell(row['moved_by'])} |"
        for code, row in record["refusals"].items()
    ]
    out += [
        "",
        "## Negative controls",
        "",
        f"{record['n_held']} of {record['n_controls']} held. Each is a temporary git "
        "repository with scripted files and one thing planted; a control holds when the "
        "reading refuses with the reasons listed and no other. Reasons no control reaches: "
        + (", ".join(f"`{c}`" for c in record["refusals_no_control_reaches"]) or "none")
        + ".",
        "",
        "| Control | Planted | Reasons observed | Held |",
        "|---|---|---|---|",
    ]
    out += [
        f"| `{row['control']}` | {_cell(row['planted'])} | "
        + ", ".join(f"`{c}`" for c in row["observed_reasons"])
        + f" | {'yes' if row['held'] else '**no**'} |"
        for row in record["controls"]
    ]
    out += ["", "## What the path lets through", "", "A limit is not a control that held.", ""]
    for row in record["limits_demonstrated"]:
        seen = row["observed"]
        gate = seen["registered_gate"]
        out += [
            f"- `{row['limit']}`: {row['what']} Observed: `{seen['verdict']}`"
            + (
                ", reasons " + ", ".join(f"`{c}`" for c in seen["reasons"])
                if seen["reasons"]
                else ""
            )
            + (
                f"; registered gate passed: {str(gate['passed']).lower()}, "
                f"`{gate['evidence_status']}`"
                if gate
                else ""
            )
            + f". {row['means']}"
        ]
    out += ["", "## Limits", ""]
    out += [f"- {text}" for text in record["limits"]]
    return "\n".join(out) + "\n"


def outputs() -> dict[str, str]:
    record = build()
    return {OUT_REL: _text(record), DOC_REL: render_doc(record)}


def status_lines(result: dict[str, Any]) -> list[str]:
    lines = [f"review-production-status: {result['verdict']} (stage {result['stage']})"]
    lines += [
        f"  {r['class']}: {r['code']}"
        + (f" [slot {r['slot']}]" if "slot" in r else "")
        + f": {r['detail']} -> {REFUSALS[r['code']][2]}"
        for r in result["reasons"]
    ]
    lines += [
        f"  line {r['line']} is not an intake line: {r['reason']}"
        for r in result["intake_lines_refused"]
    ]
    if result["registered_gate"] is not None:
        gate = result["registered_gate"]
        lines.append(
            f"  registered gate: passed={str(gate['passed']).lower()} ({gate['evidence_status']})"
        )
    lines.append("  " + result["says"])
    return lines


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true")
    sub = ap.add_subparsers(dest="mode")
    sub.add_parser("status").add_argument("--format", choices=("text", "json"), default="text")
    line = sub.add_parser("intake-line")
    line.add_argument("--slot", required=True)
    line.add_argument("--sent-from", required=True)
    line.add_argument("--decision", required=True)
    args = ap.parse_args(argv)
    if args.mode == "status":
        population = rp.population_items()
        pack = rp.build_review_pack(population)
        result = evaluate(ROOT, pack, population, operator_open(ROOT))
        print(_text(result) if args.format == "json" else "\n".join(status_lines(result)), end="")
        if args.format == "text":
            print()
        return 0 if result["verdict"] == VERDICT_COMPLETE else 2
    if args.mode == "intake-line":
        pack = rp.build_review_pack()
        git = Git(ROOT)
        code, full = git.run("rev-parse", "--verify", f"{args.sent_from}^{{commit}}")
        try:
            if code != 0:
                raise ValueError(f"{args.sent_from} is not a commit of this repository")
            print(intake_line(ROOT, pack, args.slot, full.strip(), args.decision))
        except ValueError as exc:
            print(f"REFUSED: {exc}", file=sys.stderr)
            return 2
        print(
            "This line is the operator's statement that the response is the file a "
            "professional engaged for the slot returned. Put it in a dated DECISIONS.md "
            "entry, as a paragraph of its own.",
            file=sys.stderr,
        )
        return 0
    files = outputs()
    if args.check:
        stale = [
            rel
            for rel, text in files.items()
            if not (ROOT / rel).exists() or (ROOT / rel).read_text(encoding="utf-8") != text
        ]
        for rel in stale:
            print(f"{rel} is not what this tree gives; run `make review-production-path`")
        return 1 if stale else 0
    for rel, text in files.items():
        (ROOT / rel).write_text(text, encoding="utf-8")
        print(f"wrote {rel}")
    record = json.loads(files[OUT_REL])
    print(f"review-production-path: {record['n_held']} of {record['n_controls']} controls held")
    return 0 if record["all_held"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
