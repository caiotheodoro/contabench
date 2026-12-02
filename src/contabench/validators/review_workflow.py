"""Taking a reviewer's file into the tree, and saying where a review stands.

`review_score` compares answers with gold. This module is the step before and the bookkeeping
around it, and it reads no gold:

- `import_problems` checks the bytes a reviewer returned: encoding, strict format, that the
  items are in the order of that reviewer's kit, that the file is a professional's and carries
  no personal identifier. `import_response` then copies the bytes, unchanged, to
  `data/review/responses/<slot>.json`. It never overwrites: an answer in the tree is fixed.
- `import_receipt` is a pure function of the response files and the pack. It is committed
  beside them, so a response that changed after it was taken in no longer matches.
- `review_status` reads the review directory and says which step of `docs/REVIEW_PROTOCOL.md`
  it is at and what is inconsistent.
- `archive_round` closes a round whose pack went stale after a gold fix: answers,
  adjudication, report and the pack they were given to move under `rounds/<n>/` with a
  checksum list, and are not rescored against the corrected gold.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from contabench.validators.review_pack import (
    KITS_NAME,
    MIN_PROFESSIONAL_REVIEWERS,
    REPO_ROOT,
    ReviewPack,
)
from contabench.validators.review_packaging import (
    SUMS_NAME,
    parse_sha256sums,
    sha256_bytes,
)
from contabench.validators.review_score import (
    ReviewInputError,
    hidden_material_flags,
    parse_response,
)

REVIEW_DIR = REPO_ROOT / "data" / "review"
RECEIPT_NAME = "import_receipt.json"
ADJUDICATION_NAME = "adjudication.json"
REPORT_NAME = "report.json"
ROUND_PACK_FILES: tuple[str, ...] = ("items.jsonl", "key.jsonl", "manifest.json", KITS_NAME)

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_REGISTRATION = re.compile(r"\b(?:CRC|OAB|CPF|CNPJ)\b|\d{5,}", re.IGNORECASE)

STAGES: tuple[str, ...] = (
    "designed_not_run",
    "collecting_responses",
    "answers_fixed_worksheet_not_written",
    "resolution_in_progress",
    "report_missing",
    "reported",
)


def _decode(data: bytes) -> tuple[str | None, list[str]]:
    problems = []
    if data.startswith(b"\xef\xbb\xbf"):
        problems.append("the file starts with a byte-order mark; save it as UTF-8 without BOM")
    if b"\x00" in data:
        problems.append("the file holds NUL bytes; it is not UTF-8 text (was it saved as UTF-16?)")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        return None, [*problems, f"the file is not UTF-8: {exc}"]
    return (None, problems) if problems else (text, [])


def import_problems(
    data: bytes, pack: ReviewPack, source: str = "response"
) -> tuple[dict[str, Any] | None, list[str]]:
    """The parsed file and every reason it cannot be taken in. Reads no gold, repairs nothing."""
    text, problems = _decode(data)
    if text is None:
        return None, problems
    try:
        parsed = parse_response(text, pack, source)
    except ReviewInputError as exc:
        return None, exc.problems
    reviewer = parsed["reviewer"]
    slot = reviewer["slot"]
    if [item["review_id"] for item in parsed["items"]] != pack.manifest["reviewers"][slot]["order"]:
        problems.append(
            f"the items are not in the order of kit {slot}: the file was not filled in from "
            f"that reviewer's respostas.json, or the slot was changed"
        )
    if reviewer["reviewer_kind"] != "professional":
        problems.append(
            "reviewer_kind is not 'professional': a scripted file is never taken into the tree"
        )
    if _EMAIL.search(reviewer["pseudonym"]) or _REGISTRATION.search(reviewer["pseudonym"]):
        problems.append(
            "reviewer.pseudonym looks like an e-mail address or a registration number; it "
            "must not identify the reviewer"
        )
    emails = sorted(
        item["review_id"]
        for item in parsed["items"]
        for key in ("legal_basis_pt", "notes_pt")
        if isinstance(item[key], str) and _EMAIL.search(item[key])
    )
    if emails:
        problems.append(f"an e-mail address is written in {emails[:5]}; remove it")
    return parsed, problems


def _receipt_entry(data: bytes, parsed: Mapping[str, Any], pack: ReviewPack) -> dict[str, Any]:
    slot = parsed["reviewer"]["slot"]
    kit = (pack.kits or {"slots": {}})["slots"].get(slot, {})
    return {
        "response_sha256": sha256_bytes(data),
        "response_bytes": len(data),
        "pseudonym": parsed["reviewer"]["pseudonym"],
        "date_completed": parsed["reviewer"]["date_completed"],
        "attests_blind_and_independent": parsed["reviewer"]["attests_blind_and_independent"],
        "kit_archive_sha256": kit.get("archive_sha256"),
        "kit_order_sha256": pack.manifest["reviewers"][slot]["order_sha256"],
        "items_not_reviewed": sum(it["status"] == "not_reviewed" for it in parsed["items"]),
        "names_material_outside_the_kit": hidden_material_flags(parsed, pack),
    }


def response_paths(review_dir: Path) -> list[Path]:
    return sorted((review_dir / "responses").glob("*.json"))


def import_receipt(review_dir: Path, pack: ReviewPack) -> dict[str, Any]:
    """What was taken in, recomputed from the response files. Raises if one no longer imports."""
    slots: dict[str, Any] = {}
    for path in response_paths(review_dir):
        data = path.read_bytes()
        parsed, problems = import_problems(data, pack, path.name)
        if parsed is not None and path.name != f"{parsed['reviewer']['slot']}.json":
            problems.append(f"the file of slot {parsed['reviewer']['slot']} is not named for it")
        if problems or parsed is None:
            raise ReviewInputError(path.name, problems)
        slots[parsed["reviewer"]["slot"]] = _receipt_entry(data, parsed, pack)
    names = [entry["pseudonym"] for entry in slots.values()]
    if len(set(names)) != len(names):
        raise ReviewInputError("responses", ["two slots carry the same pseudonym"])
    return {
        "what_this_is": (
            "Reviewer response files as they were taken into the tree. Rebuilt from the files; "
            "a response that changed afterwards no longer matches."
        ),
        "pack_items_sha256": pack.manifest["files"]["items.jsonl"]["sha256"],
        "slots": dict(sorted(slots.items())),
    }


def render_receipt(receipt: Mapping[str, Any]) -> str:
    return json.dumps(receipt, indent=2, ensure_ascii=False) + "\n"


def import_response(source: Path, pack: ReviewPack, review_dir: Path = REVIEW_DIR) -> Path:
    """Copy one reviewer's file into the tree, byte for byte, and rewrite the receipt."""
    data = source.read_bytes()
    parsed, problems = import_problems(data, pack, source.name)
    if problems or parsed is None:
        raise ReviewInputError(source.name, problems)
    for name in (ADJUDICATION_NAME, REPORT_NAME):
        if (review_dir / name).exists():
            raise ReviewInputError(
                source.name,
                [f"{name} exists: the gold has been shown and no answer enters after that"],
            )
    target = review_dir / "responses" / f"{parsed['reviewer']['slot']}.json"
    if target.exists():
        if target.read_bytes() == data:
            return target
        raise ReviewInputError(
            source.name,
            [f"{target.name} is already in the tree with other bytes; an answer is not replaced"],
        )
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    try:
        receipt = import_receipt(review_dir, pack)
    except ReviewInputError:
        target.unlink()
        raise
    (review_dir / RECEIPT_NAME).write_text(render_receipt(receipt), encoding="utf-8")
    return target


def review_status(review_dir: Path, pack: ReviewPack) -> dict[str, Any]:
    """Which step the review is at, from the files alone. Reads no gold and scores nothing."""
    problems: list[str] = []
    responses = response_paths(review_dir)
    adjudication = review_dir / ADJUDICATION_NAME
    report = review_dir / REPORT_NAME
    receipt_path = review_dir / RECEIPT_NAME
    rounds = (
        sorted(p.name for p in (review_dir / "rounds").iterdir())
        if (review_dir / "rounds").is_dir()
        else []
    )
    for name in rounds:
        problems += [f"rounds/{name}: {p}" for p in round_problems(review_dir / "rounds" / name)]
    if review_dir.is_dir():
        known = {"responses", "rounds", ADJUDICATION_NAME, REPORT_NAME, RECEIPT_NAME}
        problems += [
            f"{p.name}: not a file of the review"
            for p in sorted(review_dir.iterdir())
            if p.name not in known
        ]
    if not responses:
        for path in (adjudication, report, receipt_path):
            if path.exists():
                problems.append(f"{path.name} exists and no reviewer answer does")
        stage = "designed_not_run"
    else:
        try:
            receipt = import_receipt(review_dir, pack)
        except ReviewInputError as exc:
            problems += [f"{exc.source}: {p}" for p in exc.problems]
            receipt = None
        if receipt is not None and (
            not receipt_path.exists()
            or receipt_path.read_text(encoding="utf-8") != render_receipt(receipt)
        ):
            problems.append(
                f"{RECEIPT_NAME} is not what the response files give: a response was added "
                "or changed without `review-import`"
            )
        if len(responses) < MIN_PROFESSIONAL_REVIEWERS:
            stage = "collecting_responses"
            if adjudication.exists() or report.exists():
                problems.append("the gold was shown before the required reviewers answered")
        elif not adjudication.exists():
            # with no open item there is nothing to resolve and a report can exist directly
            stage = "reported" if report.exists() else "answers_fixed_worksheet_not_written"
        else:
            try:
                entries = json.loads(adjudication.read_text(encoding="utf-8"))["items"]
                pending = sum(entry.get("verdict") is None for entry in entries)
            except (ValueError, KeyError, TypeError, AttributeError):
                problems.append(f"{ADJUDICATION_NAME} is not a worksheet")
                pending = 1
            if pending:
                stage = "resolution_in_progress"
            else:
                stage = "reported" if report.exists() else "report_missing"
    return {
        "stage": stage,
        "responses": [path.name for path in responses],
        "archived_rounds": rounds,
        "problems": problems,
        "evidence": (
            "none: no reviewer has answered" if stage == "designed_not_run" else "see report"
        ),
    }


def round_problems(round_dir: Path) -> list[str]:
    """An archived round is checked against its own checksum list and nothing else."""
    sums = round_dir / SUMS_NAME
    if not sums.is_file():
        return [f"{SUMS_NAME} is missing"]
    try:
        listed = parse_sha256sums(sums.read_text(encoding="utf-8"))
    except ValueError as exc:
        return [str(exc)]
    problems = []
    present = {
        path.relative_to(round_dir).as_posix()
        for path in round_dir.rglob("*")
        if path.is_file() and path.name != SUMS_NAME
    }
    for name in sorted(set(listed) | present):
        if name not in present:
            problems.append(f"{name}: listed and missing")
        elif name not in listed:
            problems.append(f"{name}: not listed")
        elif sha256_bytes((round_dir / name).read_bytes()) != listed[name]:
            problems.append(f"{name}: changed after the round was archived")
    return problems


def archive_round(review_dir: Path, pack_dir: Path, tree_commit: str) -> Path:
    """Move the finished round and the pack it was given to under `rounds/<n>/`.

    For use after a `gold_wrong` verdict, in the commit before the gold fix: the report was
    built against the gold as it then was and is kept as it is. `tree_commit` is the commit
    that rebuilds it. Names in the checksum list are paths relative to the round.
    """
    if not re.fullmatch(r"[0-9a-f]{40}", tree_commit):
        raise ReviewInputError("archive", ["tree_commit must be a full 40-character commit id"])
    report = review_dir / REPORT_NAME
    if not report.is_file() or not response_paths(review_dir):
        raise ReviewInputError("archive", ["only a round with answers and a report is archived"])
    rounds = review_dir / "rounds"
    number = 1 + sum(1 for _ in rounds.iterdir()) if rounds.is_dir() else 1
    target = rounds / f"{number:02d}"
    (target / "pack").mkdir(parents=True)
    for name in ROUND_PACK_FILES:
        (target / "pack" / name).write_bytes((pack_dir / name).read_bytes())
    (review_dir / "responses").rename(target / "responses")
    for name in (ADJUDICATION_NAME, REPORT_NAME, RECEIPT_NAME):
        if (review_dir / name).exists():
            (review_dir / name).rename(target / name)
    (target / "round.json").write_text(
        json.dumps(
            {
                "round": number,
                "tree_commit": tree_commit,
                "note": (
                    "Scored against the gold of tree_commit. Not rescored after any gold "
                    "change; a later round is reported beside this one."
                ),
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    files = {
        path.relative_to(target).as_posix(): path.read_bytes()
        for path in sorted(target.rglob("*"))
        if path.is_file()
    }
    (target / SUMS_NAME).write_text(
        "".join(f"{sha256_bytes(data)}  {name}\n" for name, data in sorted(files.items())),
        encoding="utf-8",
    )
    return target
