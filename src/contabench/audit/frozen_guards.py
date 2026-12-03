"""Static audit of the guards on `test_frozen` (DECISIONS.md D095). Reads source, runs none.

`generate_full_split` has refused the confirmatory split since D058. The family generators it
calls did not: each took `split="test_frozen"` and drew. This module reads
`src/contabench/generators/suite.py` as text and reports every function that could build an
item of the split without asking for an access, and reads the package and the scripts for
every place an access is handed to a generator. Nothing is imported from the file audited and
no generator is called, so the audit cannot build an item of any split.

What is checked, per function of `generators/suite.py` that takes a `split` or constructs a
`TaskInstance` or a `TemporalTrajectory`:

- it has a keyword-only parameter `frozen_access`;
- its first statement after the docstring is `require_frozen_access(split, frozen_access)`,
  so the refusal comes before the first draw;
- every call it makes to another guarded function passes `frozen_access=frozen_access`, so an
  authorized build does not lose its access halfway.

`require_frozen_access` must be `contabench.frozen.require_build`. A function that takes a
split and is not guarded must be listed in `EXEMPT` with the reason, and may not construct an
item.

The second list, `ACCESS_SITES`, is every file that may pass a value for `frozen_access`, or
call `authorize`. A new file doing either fails the audit until it is added here, which is a
change a `DECISIONS.md` entry explains.

This is a reading of the source, not a proof about the interpreter: code that patches the
module, or reaches the engine functions the generators call, is outside it.
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

from contabench.audit.provenance import REPO_ROOT

SUITE_REL = "src/contabench/generators/suite.py"
FROZEN_REL = "src/contabench/frozen.py"
GUARD_NAME = "require_frozen_access"
GUARD_ORIGIN = ("contabench.frozen", "require_build")
ACCESS_PARAM = "frozen_access"
ITEM_TYPES: frozenset[str] = frozenset({"TaskInstance", "TemporalTrajectory"})
# Functions of the suite that take a split and build no item, with what they return.
EXEMPT: dict[str, str] = {
    "_company_name": "returns a company name drawn from the split's pool; builds no item",
    "_render_prompt": (
        "returns the prompt text for facts it is handed, under the split's framing; draws "
        "nothing and builds no item"
    ),
    "_sample_t1_value": (
        "returns one amount on the split's T1 grid from the caller's generator; builds no item "
        "(tests/test_tipi_ipi_check.py reads the grid of every split to show they are disjoint)"
    ),
}
# The functions a split is assembled from. The audit fails if one of these names is missing
# from the file, so renaming a generator out of the audit's sight is itself a finding.
EXPECTED_GUARDED: tuple[str, ...] = (
    "_t7_trajectory",
    "generate_anchor_cfc_pairs",
    "generate_full_split",
    "generate_t1_ncm",
    "generate_t2_fiscal_coding",
    "generate_t3_simples",
    "generate_t4_iss",
    "generate_t5_nfse_audit",
    "generate_t6_transition",
    "generate_t7_trajectories",
)
# Files that may hand an access to a generator or ask `authorize` for one, and why.
ACCESS_SITES: dict[str, str] = {
    FROZEN_REL: "defines authorize, require, require_build and probe_session",
    SUITE_REL: "generate_full_split passes the access it was given to the family generators",
    "src/contabench/audit/leak_protocol.py": (
        "run_authorized_probe: purpose leak_probe, inside a probe session, recorded in the ledger"
    ),
    "src/contabench/cli.py": (
        "generate (purpose freeze_generation), leak-probe (leak_probe) and eval-llm "
        "(confirmatory_run): each asks authorize with the entry the operator names"
    ),
    "src/contabench/harness/summaries.py": (
        "run_summary passes a confirmatory_run access to generate_full_split"
    ),
    "scripts/leak_probe_rehearsal.py": (
        "the rehearsal: accesses issued from scripted files in a temporary copy, handed to a "
        "stand-in that builds no item of the split"
    ),
    "scripts/frozen_guard_controls.py": (
        "the negative controls of D095: accesses issued from scripted files, every one refused"
    ),
}
SCANNED_TOPS: tuple[str, ...] = ("src/contabench", "scripts")


def _functions(tree: ast.Module) -> dict[str, ast.FunctionDef]:
    return {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)}


def _params(fn: ast.FunctionDef) -> tuple[list[str], list[str]]:
    positional = [a.arg for a in (*fn.args.posonlyargs, *fn.args.args)]
    return positional, [a.arg for a in fn.args.kwonlyargs]


def _constructs_item(fn: ast.FunctionDef) -> bool:
    return any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in ITEM_TYPES
        for node in ast.walk(fn)
    )


def _first_statement(fn: ast.FunctionDef) -> ast.stmt | None:
    body = list(fn.body)
    if (
        body
        and isinstance(body[0], ast.Expr)
        and isinstance(body[0].value, ast.Constant)
        and isinstance(body[0].value.value, str)
    ):
        body = body[1:]
    return body[0] if body else None


def _is_guard_call(stmt: ast.stmt | None) -> bool:
    if not isinstance(stmt, ast.Expr) or not isinstance(stmt.value, ast.Call):
        return False
    call = stmt.value
    return (
        isinstance(call.func, ast.Name)
        and call.func.id == GUARD_NAME
        and not call.keywords
        and [a.id if isinstance(a, ast.Name) else None for a in call.args]
        == ["split", ACCESS_PARAM]
    )


def _guard_origin(tree: ast.Module) -> tuple[str, str] | None:
    """(module, name) that `require_frozen_access` is imported as, at module level."""
    found: tuple[str, str] | None = None
    for node in tree.body:
        if isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if (alias.asname or alias.name) == GUARD_NAME:
                    found = (node.module or "", alias.name)
    return found


def _rebinds_guard(tree: ast.Module) -> list[int]:
    """Lines that give `require_frozen_access` another meaning anywhere in the file."""
    lines: list[int] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef | ast.ClassDef) and node.name == GUARD_NAME:
            lines.append(node.lineno)
        elif (
            isinstance(node, ast.Name) and node.id == GUARD_NAME and isinstance(node.ctx, ast.Store)
        ):
            lines.append(node.lineno)
        elif isinstance(node, ast.arg) and node.arg in (GUARD_NAME, "split_guard"):
            lines.append(node.lineno)
    return sorted(lines)


def audit_suite_source(source: str) -> dict[str, Any]:
    """Which functions of the suite are guarded, which are exempt, and every problem found."""
    tree = ast.parse(source)
    functions = _functions(tree)
    problems: list[str] = []
    origin = _guard_origin(tree)
    if origin != GUARD_ORIGIN:
        problems.append(
            f"{GUARD_NAME} is {'.'.join(origin) if origin else 'not imported'}, not "
            f"{'.'.join(GUARD_ORIGIN)}"
        )
    for line in _rebinds_guard(tree):
        problems.append(f"line {line}: {GUARD_NAME} is given another meaning")

    in_scope = sorted(
        name
        for name, fn in functions.items()
        if "split" in [*_params(fn)[0], *_params(fn)[1]] or _constructs_item(fn)
    )
    guarded: list[str] = []
    for name in in_scope:
        fn = functions[name]
        positional, keyword_only = _params(fn)
        if name in EXEMPT:
            if _constructs_item(fn):
                problems.append(f"{name}: listed as exempt and constructs an item")
            continue
        missing = []
        if "split" not in positional and "split" not in keyword_only:
            missing.append("takes no split to check, and constructs an item")
        if ACCESS_PARAM not in keyword_only:
            missing.append(f"has no keyword-only parameter {ACCESS_PARAM}")
        if not _is_guard_call(_first_statement(fn)):
            missing.append(f"its first statement is not {GUARD_NAME}(split, {ACCESS_PARAM})")
        if missing:
            problems.append(f"{name}: " + "; ".join(missing))
        else:
            guarded.append(name)

    for name in EXPECTED_GUARDED:
        if name not in functions:
            problems.append(f"{name}: expected in the suite and not found")
        elif name not in guarded and not any(p.startswith(f"{name}: ") for p in problems):
            problems.append(f"{name}: expected to be guarded and is not in scope")
    for name in sorted(set(EXEMPT) - set(functions)):
        problems.append(f"{name}: listed as exempt and not found")

    scope = set(in_scope) - set(EXEMPT)
    for name in sorted(scope):
        for node in ast.walk(functions[name]):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id in scope
            ):
                passed = [
                    kw.value.id if isinstance(kw.value, ast.Name) else None
                    for kw in node.keywords
                    if kw.arg == ACCESS_PARAM
                ]
                if passed != [ACCESS_PARAM]:
                    problems.append(
                        f"{name}: line {node.lineno} calls {node.func.id} without "
                        f"{ACCESS_PARAM}={ACCESS_PARAM}"
                    )
    return {
        "guarded": guarded,
        "exempt": {name: EXEMPT[name] for name in sorted(EXEMPT) if name in functions},
        "problems": problems,
    }


def _hands_over_an_access(tree: ast.Module) -> list[int]:
    """Lines that pass a value for `frozen_access`, call `authorize` or build a `FrozenAccess`."""
    lines: set[int] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        called = (
            func.id
            if isinstance(func, ast.Name)
            else func.attr
            if isinstance(func, ast.Attribute)
            else ""
        )
        if called in ("authorize", "FrozenAccess", "probe_session"):
            lines.add(node.lineno)
        for kw in node.keywords:
            is_none = isinstance(kw.value, ast.Constant) and kw.value.value is None
            if kw.arg == ACCESS_PARAM and not is_none:
                lines.add(node.lineno)
    return sorted(lines)


def audit_access_sites(root: Path = REPO_ROOT) -> dict[str, Any]:
    """Every file of the package and the scripts that hands an access to something."""
    found: dict[str, list[int]] = {}
    for top in SCANNED_TOPS:
        for path in sorted((root / top).rglob("*.py")):
            lines = _hands_over_an_access(ast.parse(path.read_text(encoding="utf-8")))
            if lines:
                found[path.relative_to(root).as_posix()] = lines
    problems = [
        f"{rel}: hands over an access (lines {', '.join(map(str, lines))}) and is not listed "
        "in ACCESS_SITES"
        for rel, lines in found.items()
        if rel not in ACCESS_SITES
    ]
    problems += [
        f"{rel}: listed in ACCESS_SITES and hands over no access"
        for rel in sorted(set(ACCESS_SITES) - set(found))
        if (root / rel).exists()
    ]
    return {"sites": found, "problems": problems}


def audit(root: Path = REPO_ROOT) -> dict[str, Any]:
    """The whole static audit of one tree. Builds nothing and imports nothing from it."""
    suite = audit_suite_source((root / SUITE_REL).read_text(encoding="utf-8"))
    sites = audit_access_sites(root)
    problems = [f"{SUITE_REL}: {p}" for p in suite["problems"]] + sites["problems"]
    return {
        "method": "the source is parsed, not run; no generator is called",
        "test_frozen_built": False,
        "suite": SUITE_REL,
        "guarded_generators": suite["guarded"],
        "exempt": suite["exempt"],
        "access_sites": {
            rel: {"lines": lines, "why": ACCESS_SITES.get(rel)}
            for rel, lines in sites["sites"].items()
        },
        "problems": problems,
        "passed": not problems,
    }


def problems(root: Path = REPO_ROOT) -> list[str]:
    return list(audit(root)["problems"])
