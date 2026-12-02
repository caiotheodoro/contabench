"""Plant a wrong number at every place a claims gate reads, and record which plants are caught.

Three scopes, all offline and without a model:

- `claim_evidence`: for every value a registered claim renders, a sentence that cites the claim
  with the value changed, and the true value with no claim cited. Both must fail the docs gate.
- `gated_documents`: every number in the hand-written text of the gated documents, changed in
  place. Each must fail the docs gate.
- `readme`: every number in `README.md`, changed in place, against the test functions that read
  the README. Here survivors are expected and counted: most README figures have no gate.

`--write` writes `data/manifests/claims_gate_mutation.json`; without it the committed file is
compared byte for byte. A `paper/` source that is not a gated document is a failure in both modes.
"""

from __future__ import annotations

import copy
import hashlib
import importlib.util
import inspect
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from contabench.audit import claims_gate as gate  # noqa: E402
from contabench.audit.positioning import BLOCK  # noqa: E402

OUT = ROOT / "data" / "manifests" / "claims_gate_mutation.json"
README_TEST_FILES = (
    "test_claims.py",
    "test_pilot_disclosure.py",
    "test_readme_figures.py",
    "test_raw_row_provenance.py",
    "test_t2_stepdown.py",
    "test_t7_nulls_and_sampler.py",
)
# Modules the test files above import from tests/ by name; copied beside them, not scanned.
README_TEST_SUPPORT = ("history.py",)
PAPER_SUFFIXES = (".md", ".tex", ".txt", ".bib")


def perturb(number: str) -> str:
    """The same token with its last digit moved by one, so the format is kept and the value is not."""
    idx = max(i for i, ch in enumerate(number) if ch.isdigit())
    return number[:idx] + str((int(number[idx]) + 1) % 10) + number[idx + 1 :]


def _blank(match: re.Match[str]) -> str:
    return "".join(ch if ch == "\n" else " " for ch in match.group(0))


def number_spans(text: str, code_is_text: bool = True) -> list[tuple[int, int, int]]:
    """(line number, start, end) of every number in hand-written text.

    With `code_is_text` the masks are the docs gate's own, so text in backticks carries no
    number. The README puts its figures in backticks, so its scope reads them.
    """
    hand = BLOCK.sub(_blank, text)
    for pattern in (gate.CLAIM_REF, *gate.NOT_A_NUMBER):
        if pattern.pattern.startswith("`") and not code_is_text:
            continue
        hand = pattern.sub(_blank, hand)
    return [
        (hand.count("\n", 0, m.start()) + 1, m.start(), m.end()) for m in gate.NUMBER.finditer(hand)
    ]


def _heading_at(text: str, pos: int) -> str:
    found = "(before the first heading)"
    for match in re.finditer(r"^## (.+)$", text, re.MULTILINE):
        if match.start() > pos:
            break
        found = match.group(1).strip()
    return found


def claim_evidence_scope(claims: dict[str, Any]) -> dict[str, Any]:
    rows, survivors = [], []
    for claim in claims["claims"]:
        values = [v for v in gate.claim_values(claim) if gate.NUMBER.fullmatch(v)]
        for value in dict.fromkeys(values):
            wrong = perturb(value)
            cited_wrong = f"The value is {wrong} [{claim['id']}]."
            uncited = f"The value is {value}."
            caught_wrong = bool(gate.document_problems(cited_wrong, claims, label="planted"))
            caught_bare = bool(gate.document_problems(uncited, claims, label="planted"))
            passes_true = not gate.document_problems(
                f"The value is {value} [{claim['id']}].", claims, label="planted"
            )
            row = {
                "claim": claim["id"],
                "value": value,
                "planted": wrong,
                "true_value_cited_passes": passes_true,
                "wrong_value_cited_caught": caught_wrong,
                "true_value_uncited_caught": caught_bare,
            }
            rows.append(row)
            if not (passes_true and caught_wrong and caught_bare):
                # A changed value that equals another value of the same claim is not detectable.
                row["collides_with_another_value_of_the_claim"] = wrong in values
                survivors.append(row)
    return {"n_values": len(rows), "n_survivors": len(survivors), "survivors": survivors}


def gated_documents_scope(claims: dict[str, Any], root: Path = ROOT) -> dict[str, Any]:
    per_doc, survivors = {}, []
    for rel in claims["gated_documents"]:
        text = (root / rel).read_text(encoding="utf-8")
        baseline = len(gate.document_problems(text, claims, label=rel))
        spans = number_spans(text)
        caught = 0
        for line, start, end in spans:
            planted = text[:start] + perturb(text[start:end]) + text[end:]
            if len(gate.document_problems(planted, claims, label=rel)) > baseline:
                caught += 1
            else:
                survivors.append({"document": rel, "line": line, "number": text[start:end]})
        per_doc[rel] = {"n_numbers": len(spans), "n_caught": caught}
        # The gate reads no number inside a code span; these are counted, not planted.
        per_doc[rel]["n_numbers_in_code_spans_not_read"] = len(
            number_spans(text, code_is_text=False)
        ) - len(spans)
    return {
        "documents": per_doc,
        "n_numbers": sum(d["n_numbers"] for d in per_doc.values()),
        "n_numbers_in_code_spans_not_read": sum(
            d["n_numbers_in_code_spans_not_read"] for d in per_doc.values()
        ),
        "n_survivors": len(survivors),
        "survivors": survivors,
    }


def _readme_sandbox(tmp: Path, root: Path) -> Path:
    """A copy of the tree in which only README.md and tests/ are real files; the rest is linked."""
    for entry in sorted(root.iterdir()):
        if entry.name in ("README.md", "tests") or entry.name.startswith("."):
            continue
        (tmp / entry.name).symlink_to(entry)
    (tmp / "tests").mkdir()
    for name in (*README_TEST_FILES, *README_TEST_SUPPORT):
        shutil.copyfile(root / "tests" / name, tmp / "tests" / name)
    return tmp


def _memo(fn: Any) -> Any:
    """Package functions do not read the README, so one call per argument list is enough."""
    cache: dict[str, Any] = {}

    def wrapper(*args: Any, **kwargs: Any) -> Any:
        key = repr((args, sorted(kwargs.items())))
        if key not in cache:
            cache[key] = fn(*args, **kwargs)
        return copy.deepcopy(cache[key])

    return wrapper


def _readme_checks(sandbox: Path) -> tuple[list[tuple[str, Any]], list[str]]:
    """Test functions that read the README, and those left out because their result depends on
    the clone (they skip without the full history), which would make this report differ by clone."""
    checks, left_out = [], []
    # A test file may import another by name (`from test_claims import ...`, `from history
    # import ...`). Those imports must resolve to the sandbox copies, which read the sandbox
    # README, and not to modules pytest already loaded from the real tests directory.
    by_name = [name[:-3] for name in (*README_TEST_FILES, *README_TEST_SUPPORT)]
    saved = {name: sys.modules.pop(name) for name in by_name if name in sys.modules}
    sys.path.insert(0, str(sandbox / "tests"))
    try:
        modules = []
        for name in README_TEST_FILES:
            spec = importlib.util.spec_from_file_location(
                f"_planted_{name[:-3]}", sandbox / "tests" / name
            )
            assert spec is not None and spec.loader is not None
            module = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = module
            spec.loader.exec_module(module)
            modules.append((name, module))
    finally:
        sys.path.remove(str(sandbox / "tests"))
        for name in by_name:
            sys.modules.pop(name, None)
        sys.modules.update(saved)
    for name, module in modules:
        for attr, obj in list(vars(module).items()):
            if inspect.isfunction(obj) and obj.__module__.startswith("contabench."):
                setattr(module, attr, _memo(obj))
        for fn_name, fn in sorted(vars(module).items()):
            if not fn_name.startswith("test_") or not inspect.isfunction(fn):
                continue
            if inspect.signature(fn).parameters:
                continue
            source = inspect.getsource(fn)
            if "README" not in source and "_section(" not in source and "_readme()" not in source:
                continue
            if "surviving_mutants(" in source:
                # It plants every gated number itself; run once per plant it only repeats
                # what the direct checks of the same file already decide.
                continue
            if "pytest.skip" in source or "_history" in source or "subprocess" in source:
                left_out.append(f"tests/{name}::{fn_name}")
            else:
                checks.append((f"tests/{name}::{fn_name}", fn))
    return checks, left_out


def _fails(fn: Any) -> bool:
    try:
        fn()
    except Exception:  # noqa: BLE001 - any failure of a gate function is a catch
        return True
    except BaseException as exc:  # pytest's Skipped is not an Exception
        if type(exc).__name__ != "Skipped":
            raise
    return False


def readme_scope(root: Path = ROOT) -> dict[str, Any]:
    text = (root / "README.md").read_text(encoding="utf-8")
    spans = number_spans(text, code_is_text=False)
    with tempfile.TemporaryDirectory(prefix="contabench-planted-") as tmp:
        sandbox = _readme_sandbox(Path(tmp), root)
        target = sandbox / "README.md"
        target.write_text(text, encoding="utf-8")
        checks, left_out = _readme_checks(sandbox)
        broken = [name for name, fn in checks if _fails(fn)]
        live = [(name, fn) for name, fn in checks if name not in broken]
        sections: dict[str, dict[str, int]] = {}
        caught_by: dict[str, int] = {name: 0 for name, _ in live}
        for _line, start, end in spans:
            target.write_text(
                text[:start] + perturb(text[start:end]) + text[end:], encoding="utf-8"
            )
            hits = [name for name, fn in live if _fails(fn)]
            for name in hits:
                caught_by[name] += 1
            cell = sections.setdefault(_heading_at(text, start), {"n_numbers": 0, "n_caught": 0})
            cell["n_numbers"] += 1
            cell["n_caught"] += bool(hits)
    n_caught = sum(c["n_caught"] for c in sections.values())
    return {
        "n_numbers": len(spans),
        "n_caught": n_caught,
        "n_not_gated": len(spans) - n_caught,
        "by_section": sections,
        "caught_by_test": caught_by,
        "tests_failing_before_any_plant": broken,
        "tests_not_run_because_they_depend_on_the_clone": left_out,
    }


def paper_problems(claims: dict[str, Any], root: Path = ROOT) -> list[str]:
    """A paper source is a gated document and carries no number in a code span.

    The docs gate does not read code spans, so a paper figure written in one would be unchecked.
    """
    paper = root / "paper"
    if not paper.is_dir():
        return []
    gated = set(claims["gated_documents"])
    problems = []
    for path in sorted(p for p in paper.rglob("*") if p.is_file() and p.suffix in PAPER_SUFFIXES):
        rel = path.relative_to(root).as_posix()
        if rel not in gated:
            problems.append(f"{rel}: paper source is not in gated_documents")
        text = path.read_text(encoding="utf-8")
        read = {(start, end) for _, start, end in number_spans(text)}
        for line, start, end in number_spans(text, code_is_text=False):
            if (start, end) not in read:
                problems.append(f"{rel}:{line}: number {text[start:end]} is in a code span")
    return problems


def build(root: Path = ROOT) -> dict[str, Any]:
    claims = gate.load_claims(root / "data" / "claims" / "claims.json")
    evidence = claim_evidence_scope(claims)
    documents = gated_documents_scope(claims, root)
    return {
        "schema_version": "1.0.0",
        "what": "wrong numbers planted where the claims gates read; no model, no result changed",
        "perturbation": "last digit of the number plus one, modulo ten",
        "claim_evidence": evidence,
        "gated_documents": documents,
        "readme": readme_scope(root),
        "readme_inputs_sha256": readme_inputs(root),
        "paper_directory_present": (root / "paper").is_dir(),
        "gated_scopes_have_no_survivor": evidence["n_survivors"] == 0
        and documents["n_survivors"] == 0,
    }


def render(report: dict[str, Any]) -> str:
    return json.dumps(report, indent=2, ensure_ascii=False) + "\n"


def fast_scopes(root: Path = ROOT) -> dict[str, Any]:
    """The two gated scopes, which take seconds; the README scope takes longer."""
    claims = gate.load_claims(root / "data" / "claims" / "claims.json")
    return {
        "claim_evidence": claim_evidence_scope(claims),
        "gated_documents": gated_documents_scope(claims, root),
    }


def readme_inputs(root: Path = ROOT) -> dict[str, str]:
    """Hashes of what the README scope read, so a stale report is detected without rerunning it."""
    paths = ["README.md", *(f"tests/{name}" for name in README_TEST_FILES)]
    return {p: hashlib.sha256((root / p).read_bytes()).hexdigest() for p in paths}


def main() -> int:
    claims = gate.load_claims()
    problems = paper_problems(claims)
    text = render(build())
    if "--write" in sys.argv[1:]:
        OUT.write_text(text, encoding="utf-8")
        # A claim may read this report, so its own values are among those planted: rebuild
        # once more and require the same bytes.
        text = render(build())
        if OUT.read_text(encoding="utf-8") != text:
            OUT.write_text(text, encoding="utf-8")
            if render(build()) != text:
                problems.append("the report does not settle; a claim value depends on it")
    elif not OUT.exists() or OUT.read_text(encoding="utf-8") != text:
        problems.append(f"{OUT.relative_to(ROOT)} is missing or stale; run with --write")
    report = json.loads(text)
    if not report["gated_scopes_have_no_survivor"]:
        problems.append("a planted wrong number survived in a gated scope")
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1
    readme = report["readme"]
    print(
        f"claims-mutation: {report['claim_evidence']['n_values']} claim values and "
        f"{report['gated_documents']['n_numbers']} document numbers planted, none survived; "
        f"README: {readme['n_caught']} of {readme['n_numbers']} planted numbers caught"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
