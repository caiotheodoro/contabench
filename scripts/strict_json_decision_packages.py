"""Two strict-parsing choices left to the operator, measured and not made (DECISIONS.md D096).

Offline; calls no model, builds no `test_frozen` item, changes no parser. `--write` writes
`data/manifests/strict_json_decision_packages.json` and the generated block of
`docs/STRICT_JSON_OPERATOR_PACKET.md`; without it both are compared byte for byte and nothing
is written (`tests/test_strict_json_decision_packages.py`).

`DECISIONS.md` D077 left two readings open and `ISSUES.md` issue 25 keeps them open:

- **The type of an amount.** `parse_strict_json_prediction` reads `primary_tax_brl` written as
  a JSON number, exponent form included (`1e2` is 100), and refuses the string `"1e2"`.
- **The envelope of a T1-Real answer.** `eval/t1_real.py::parse_ncm` reads the text from the
  first `{` to the last `}`, with anything around it; the main parser reads one object, bare
  or in one fence, and nothing else.

Each choice is written here as a set of policies. Every policy but the tree's only refuses:
it reads an answer as the tree does or does not read it. No policy is applied to the tree;
the tree's parsers are called as they are and a refusal is put on top of their result, so the
script cannot drift from them.

What is measured:

- every committed T1-Real row and the summary each policy would give, beside the committed one;
- every row of the withdrawn pilot (`data/withdrawn/pilot_d043`), for the written form of its
  amount only. No score of a withdrawn row is computed or printed;
- every `dev` and `val_cal` gold amount: whether a serializer that writes it as a number
  writes an exponent, and what the choice is worth at most, on scripted answers that are all
  right and differ only in how the amount is written. Nothing here is a result about a model.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from collections.abc import Callable, Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from contabench.eval import t1_real  # noqa: E402
from contabench.eval.loss import score_predictions  # noqa: E402
from contabench.generators.suite import generate_full_split  # noqa: E402
from contabench.harness import tool_loop  # noqa: E402
from contabench.harness.api_runner import parse_strict_json_prediction  # noqa: E402
from contabench.harness.summaries import summary_path_for  # noqa: E402
from contabench.schema import ModelPrediction, TaskInstance  # noqa: E402

OUT = ROOT / "data" / "manifests" / "strict_json_decision_packages.json"
DOC = ROOT / "docs" / "STRICT_JSON_OPERATOR_PACKET.md"
BEGIN = "<!-- BEGIN GENERATED: strict-json-packages -->"
END = "<!-- END GENERATED: strict-json-packages -->"
DECISION = "DECISIONS.md D096"

T1_REAL_DIR = ROOT / "results" / "t1_real"
PILOT_DIR = ROOT / "data" / "withdrawn" / "pilot_d043" / "llm_runs"
SPLITS = ("dev", "val_cal")  # `test_frozen` is never built here (DECISIONS.md D058)

# ---- the amount ---------------------------------------------------------------------------------

AMOUNT_TREE = "number_any"
AMOUNT_POLICIES: dict[str, dict[str, Any]] = {
    "number_any": {
        "reads": (
            "a plain decimal string, or any finite JSON number read from its own text, "
            "exponent form included"
        ),
        "allowed_forms": ["string", "number_plain", "number_exponent"],
        "is_the_tree": True,
        "needs": [
            "a decision entry saying the amount type is fixed as it is",
            "CONTRACTS.md section 6 already words it; no code, no manifest",
        ],
        "leaves": (
            "a number and a string are not read alike: the number 1e2 is 100 and the string "
            '"1e2" is unparsed; the string "+5" is 5 and the number +5 is not JSON'
        ),
    },
    "number_plain": {
        "reads": (
            "a plain decimal string, or a JSON number written without an exponent; a number "
            "with an exponent is unparsed"
        ),
        "allowed_forms": ["string", "number_plain"],
        "is_the_tree": False,
        "needs": [
            "a decision entry with a reversal clause",
            "a refusal in harness/api_runner.py or harness/strict_json.py",
            "CONTRACTS.md section 6 reworded",
            "make manifests and make arm-harness (the engine fingerprint moves)",
            "scripts/recollection.py amend for the pending pilot amendments, as under D077",
            "the D077 test row that reads 1e3 changed with the behaviour",
        ],
        "leaves": (
            "an amount may still be a number, which the prompt does not ask for; the sign and "
            "leading-zero differences between the two forms stay"
        ),
    },
    "string_only": {
        "reads": "a plain decimal string; any JSON number as the amount is unparsed",
        "allowed_forms": ["string"],
        "is_the_tree": False,
        "needs": [
            "a decision entry with a reversal clause",
            "a refusal in harness/api_runner.py or harness/strict_json.py",
            "CONTRACTS.md section 6 reworded",
            "make manifests and make arm-harness (the engine fingerprint moves)",
            "scripts/recollection.py amend for the pending pilot amendments, as under D077",
            "the D077 tests of a numeric amount changed with the behaviour",
        ],
        "leaves": (
            "a model that answers with the right number and the wrong JSON type is priced as "
            "a zero declaration; Guard G-e reports the rate"
        ),
    },
}

# (what is written between the colon and the brace, a note). Read under every policy.
AMOUNT_PROBES: tuple[tuple[str, str], ...] = (
    ('"100.00"', "the form the prompt asks for"),
    ("100.00", "a number without an exponent"),
    ("100", "an integer"),
    ("1e2", "an exponent"),
    ("1E2", "an exponent, capital letter"),
    ("1e+2", "an exponent with a sign"),
    ("1.0e2", "a fraction and an exponent"),
    ("100e-2", "an exponent that makes a fraction"),
    ("1e-2", "one centavo, as an exponent"),
    ("1e-3", "a tenth of a centavo, as an exponent"),
    ('"0.001"', "a tenth of a centavo, as a string"),
    ("0e0", "zero, as an exponent"),
    ("-1e2", "a negative exponent form"),
    ("1e30", "an exponent far above any item"),
    ("1e-400", "below the double range; a float reads zero"),
    ("1e400", "above the double range"),
    ('"1e2"', "the same exponent as a string"),
    ('"1E+2"', "how `Decimal` prints the number 1e2, as a string"),
    ('"+5"', "a signed string"),
    ("+5", "a signed number; not JSON"),
    ('"007.50"', "a string with leading zeros"),
    ("007.50", "a number with leading zeros; not JSON"),
    ("null", "no amount"),
)


def _fence_candidate(raw_text: str) -> str:
    """The text the main parser loads: the answer stripped, or the inside of its one fence."""
    cleaned = raw_text.strip()
    fenced = tool_loop._FENCE_RE.fullmatch(cleaned)
    return fenced.group(1) if fenced else cleaned


class _Number(str):
    """The text of a JSON number, kept instead of its value."""


def amount_form(raw_text: str) -> str:
    """How `primary_tax_brl` is written in an answer the tree parses.

    `string`, `number_plain`, `number_exponent`, `null` or `other`. The object is loaded with
    every number kept as its own text, so the form is the model's and not a float's.
    """
    obj = json.loads(_fence_candidate(raw_text), parse_float=_Number, parse_int=_Number)
    value = obj["primary_tax_brl"]
    if value is None:
        return "null"
    if isinstance(value, _Number):
        return "number_exponent" if "e" in value.lower() else "number_plain"
    if isinstance(value, str):
        return "string"
    return "other"


def _tree_prediction(raw_text: str, task_id: str = "probe") -> ModelPrediction:
    return parse_strict_json_prediction(raw_text, task_id, "arm0_parametric", "scripted")


def read_amount(raw_text: str, policy: str, task_id: str = "probe") -> ModelPrediction:
    """The tree's reading of an answer, refused where `policy` refuses the form of its amount.

    A policy looks at the amount only where the tree reads one: an abstention or a `null`
    amount is read as the tree reads it.
    """
    pred = _tree_prediction(raw_text, task_id)
    if not pred.parsed_ok or pred.abstained or pred.predicted_tax_brl is None:
        return pred
    if amount_form(raw_text) in AMOUNT_POLICIES[policy]["allowed_forms"]:
        return pred
    return pred.model_copy(
        update={
            "parsed_ok": False,
            "predicted_tax_brl": None,
            "predicted_fields": {},
            "cited_rule_ids": [],
            "confidence": None,
        }
    )


def _amount_text(pred: ModelPrediction) -> str | None:
    if not pred.parsed_ok:
        return None
    return None if pred.predicted_tax_brl is None else str(pred.predicted_tax_brl)


def _amount_probe_rows() -> list[dict[str, Any]]:
    rows = []
    for written, note in AMOUNT_PROBES:
        text = f'{{"primary_tax_brl": {written}, "abstain": false}}'
        readings = {}
        for policy in AMOUNT_POLICIES:
            pred = read_amount(text, policy)
            readings[policy] = (
                "unparsed"
                if not pred.parsed_ok
                else ("no amount" if pred.predicted_tax_brl is None else _amount_text(pred))
            )
        rows.append({"written": written, "note": note, "read_as": readings})
    return rows


def _jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(ln) for ln in path.read_text("utf-8").splitlines() if ln.strip()]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _pilot_files() -> list[Path]:
    return sorted(p for p in PILOT_DIR.glob("*.jsonl") if not p.name.endswith(".usage.jsonl"))


def _pilot_census() -> dict[str, Any]:
    """The written form of the amount in every withdrawn pilot row. No row is scored."""
    files = _pilot_files()
    forms: Counter[str] = Counter()
    moved = {policy: 0 for policy in AMOUNT_POLICIES}
    n_rows = n_tree_parsed = n_amount_read = 0
    digest = hashlib.sha256()
    for path in files:
        digest.update(f"{path.name}\x00{_sha256(path)}\n".encode())
        for row in _jsonl(path):
            n_rows += 1
            tree = _tree_prediction(row["raw_text"])
            if not tree.parsed_ok:
                forms["unparsed_by_the_tree"] += 1
                continue
            n_tree_parsed += 1
            forms[amount_form(row["raw_text"])] += 1
            n_amount_read += not tree.abstained and tree.predicted_tax_brl is not None
            for policy in AMOUNT_POLICIES:
                other = read_amount(row["raw_text"], policy)
                moved[policy] += (other.parsed_ok, _amount_text(other)) != (
                    tree.parsed_ok,
                    _amount_text(tree),
                )
    return {
        "what": (
            "rows of data/withdrawn/pilot_d043/llm_runs, read for the written form of the "
            "amount; the pilot stays withdrawn (DECISIONS.md D043) and nothing here is a score"
        ),
        "n_files": len(files),
        "files_sha256": digest.hexdigest(),
        "n_rows": n_rows,
        "n_parsed_by_the_tree": n_tree_parsed,
        "n_with_an_amount_read": n_amount_read,
        "amount_written_as": {key: forms[key] for key in sorted(forms)},
        "rows_read_differently_from_the_tree": moved,
    }


def _ecmascript_writes_exponent(value: float) -> bool:
    """Number-to-string of ECMA-262: an exponent at 1e21 and above, and below 1e-6."""
    return value != 0 and (abs(value) >= 1e21 or abs(value) < 1e-6)


def _gold(item: TaskInstance) -> Decimal:
    return Decimal(str(item.ground_truth["primary_tax_brl"]))


AMOUNT_WRITINGS: dict[str, Callable[[Decimal], str]] = {
    "string": lambda gold: json.dumps(str(gold)),
    "number_plain": lambda gold: str(gold),
    # `format(..., "E")` is the gold's digits with a power of ten: 1234.56 is 1.23456E+3.
    "number_exponent": lambda gold: format(gold, "E"),
}


def _gold_exposure(items: Sequence[TaskInstance]) -> dict[str, Any]:
    golds = [_gold(it) for it in items]
    nonzero = [abs(g) for g in golds if g != 0]
    return {
        "n_items": len(items),
        "n_gold_zero": len(golds) - len(nonzero),
        "smallest_nonzero_gold_brl": str(min(nonzero)),
        "largest_gold_brl": str(max(nonzero)),
        "written_with_an_exponent_by": {
            "python_json_dumps_of_the_float": sum("e" in json.dumps(float(g)) for g in golds),
            "ecmascript_number_to_string": sum(
                _ecmascript_writes_exponent(float(g)) for g in golds
            ),
        },
        "n_gold_the_nearest_double_prints_as_another_amount": sum(
            Decimal(repr(float(g))) != g for g in golds
        ),
    }


def _scripted_bound(items: Sequence[TaskInstance]) -> dict[str, Any]:
    """All-right answers in three writings, read under each policy and scored as the arms are.

    Only two outcomes exist (every answer read, or none), so each is scored once.
    """
    scored: dict[tuple[bool, ...], dict[str, Any]] = {}
    out: dict[str, Any] = {}
    for writing, write in AMOUNT_WRITINGS.items():
        out[writing] = {}
        for policy in AMOUNT_POLICIES:
            preds = [
                read_amount(
                    f'{{"primary_tax_brl": {write(_gold(it))}, "abstain": false}}',
                    policy,
                    it.task_id,
                )
                for it in items
            ]
            key = tuple(p.parsed_ok for p in preds)
            if key not in scored:
                full = score_predictions(items, preds, score_citations=False)
                scored[key] = {
                    "parse_rate": full["parse_rate"],
                    "exact_accuracy": full["exact_accuracy"],
                    "centavo_accuracy": full["centavo_accuracy"],
                    "efl_bps_audit_strict": {
                        k: full["efl_bps"][k] for k in ("mean", "ci_low", "ci_high")
                    },
                }
            out[writing][policy] = {"n_unparsed": key.count(False), **scored[key]}
    return out


def build_amount_package() -> dict[str, Any]:
    splits = {split: generate_full_split(split)[0] for split in SPLITS}
    return {
        "question": (
            "may `primary_tax_brl` be a JSON number, and if it may, may the number carry an "
            "exponent"
        ),
        "left_open_by": "DECISIONS.md D077; ISSUES.md issue 25",
        "tree_policy": AMOUNT_TREE,
        "policies": AMOUNT_POLICIES,
        "probes": _amount_probe_rows(),
        "collected_answers": _pilot_census(),
        "gold_amounts": {split: _gold_exposure(items) for split, items in splits.items()},
        "scripted_bound": {
            "what": (
                "one answer per item with the gold amount, written three ways and read under "
                "each policy; scored by eval/loss.py::score_predictions, where an unparsed "
                "answer is priced as a zero declaration. A ceiling on what the choice can "
                "move, not a result about a model"
            ),
            **{split: _scripted_bound(items) for split, items in splits.items()},
        },
    }


# ---- the T1-Real envelope -----------------------------------------------------------------------

T1_TREE = "first_to_last_brace"
T1_POLICIES: dict[str, dict[str, Any]] = {
    "first_to_last_brace": {
        "reads": "the text from the first `{` to the last `}`, with anything around it",
        "is_the_tree": True,
        "needs": [
            "a decision entry saying the diagnostic keeps its reader",
            "CONTRACTS.md section 6 already words the difference; no code, no manifest",
        ],
        "leaves": (
            "T1-Real reads answers the arms' parser refuses, so its unparsed counts are not "
            "comparable with Guard G-e; an object quoted inside a refusal, or inside a list, "
            "is read as the answer"
        ),
    },
    "object_first_then_text": {
        "reads": (
            "an object that opens the answer, bare or after an opening fence, up to the last "
            "`}`; text after it is passed over, text before it is not"
        ),
        "is_the_tree": False,
        "needs": [
            "a decision entry with a reversal clause",
            "the envelope changed in eval/t1_real.py::parse_ncm",
            "CONTRACTS.md section 6 and ISSUES.md issue 25 reworded",
            "make manifests (the engine fingerprint moves)",
        ],
        "leaves": (
            "T1-Real still reads answers the arms' parser refuses, the ones with text after "
            "the object; a stray brace after the object is still passed over"
        ),
    },
    "one_object_bare_or_fenced": {
        "reads": (
            "the whole answer, stripped, as one object, or the inside of one fence that is "
            "the whole answer: the envelope of parse_strict_json_prediction"
        ),
        "is_the_tree": False,
        "needs": [
            "a decision entry with a reversal clause, naming the rows and figures that move",
            "the envelope changed in eval/t1_real.py::parse_ncm",
            "the stored `predicted_ncm_8` and `abstained` of the moved rows rewritten from "
            "their unchanged `raw_text`, or contabench replay refuses them",
            "contabench replay --rewrite-artifacts for the summaries, then the README T1-Real "
            "table, which tests/test_claims.py holds to them",
            "CONTRACTS.md section 6 and ISSUES.md issue 25 reworded",
            "make manifests (the engine fingerprint moves)",
            "the D077 test that counts the rows read through prose changed with the behaviour",
        ],
        "leaves": (
            "a committed descriptive result changes after it was seen; the entry has to say "
            "so, and the earlier figures stay in the history"
        ),
    },
    "one_bare_object": {
        "reads": "the whole answer, stripped, as one object; a fence is not passed over",
        "is_the_tree": False,
        "needs": [
            "everything `one_object_bare_or_fenced` needs",
            "a reason for T1-Real to refuse a fence the arms' parser reads",
        ],
        "leaves": "T1-Real would be stricter than the arms, in the other direction",
    },
}

# The envelopes each policy reads; the tree's reads every one that has a span.
T1_ENVELOPES: dict[str, tuple[str, ...]] = {
    "object_first_then_text": ("bare_object", "one_fence", "fence_then_text", "object_then_text"),
    "one_object_bare_or_fenced": ("bare_object", "one_fence"),
    "one_bare_object": ("bare_object",),
}

T1_PROBES: tuple[tuple[str, str], ...] = (
    ('{"ncm_8": "84713012", "abstain": false}', "a bare object"),
    ('```json\n{"ncm_8": "84713012"}\n```', "one fence"),
    ('```json\n{"ncm_8": "84713012"}\n```\n\n**Justificativa:** RGI 1.', "a fence, then text"),
    ('{"ncm_8": "84713012"} (RGI 1)', "the object, then text"),
    ('Resposta: {"ncm_8": "84713012"}', "text, then the object"),
    ('Resposta: {"ncm_8": "84713012"} (RGI 1)', "text on both sides"),
    ('<think>RGI 1</think>{"ncm_8": "84713012"}', "reasoning tags, then the object"),
    (
        'Não sei classificar. O formato seria {"ncm_8": "00000000", "abstain": false}',
        "a refusal that quotes the format",
    ),
    ('[{"ncm_8": "84713012"}]', "the object inside a list"),
    ('[1, {"ncm_8": "84713012"}, 2]', "the object among other list members"),
    ('x} {"ncm_8": "84713012"}', "a stray closing brace before the object"),
    ('{"ncm_8": "84713012"}{', "a stray opening brace after the object"),
    ('{"ncm_8": "11111111"} ou {"ncm_8": "22222222"}', "two objects"),
    ('Nota {RGI 1}: {"ncm_8": "84713012"}', "braces in the text before"),
    ('{"ncm_8": "84713012"} (ver {nota})', "braces in the text after"),
    ('{"answer": {"ncm_8": "84713012"}}', "the object one level down"),
    ('{"ncm_8": "8471', "an answer cut short"),
)


def envelope(raw_text: str) -> str:
    """Where the first-to-last-brace span sits in an answer."""
    text = raw_text.strip()
    match = re.search(r"\{.*\}", text, re.S)
    if match is None:
        return "no_braces"
    before, after = text[: match.start()].strip(), text[match.end() :].strip()
    if not before and not after:
        return "bare_object"
    if tool_loop._FENCE_RE.fullmatch(text):
        return "one_fence"
    if before in ("```", "```json") and after.startswith("```"):
        return "fence_then_text"
    if not before:
        return "object_then_text"
    if not after:
        return "text_then_object"
    return "text_on_both_sides"


def read_ncm(raw_text: str, policy: str) -> tuple[str | None, bool]:
    """`parse_ncm` of the tree, refused where `policy` refuses the envelope."""
    reading = t1_real.parse_ncm(raw_text)
    if policy == T1_TREE:
        return reading
    return reading if envelope(raw_text) in T1_ENVELOPES[policy] else (None, False)


def _t1_probe_rows() -> list[dict[str, Any]]:
    rows = []
    for text, note in T1_PROBES:
        readings = {}
        for policy in T1_POLICIES:
            code, abstained = read_ncm(text, policy)
            readings[policy] = (
                "unparsed"
                if code is None and not abstained
                else f"{code or 'no code'}{', abstained' if abstained else ''}"
            )
        rows.append({"text": text, "note": note, "envelope": envelope(text), "read_as": readings})
    return rows


def _leaves(value: Any, prefix: str = "") -> dict[str, Any]:
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for key, inner in value.items():
            out.update(_leaves(inner, f"{prefix}.{key}" if prefix else key))
        return out
    return {prefix: value}


def _t1_run(summary_path: Path) -> dict[str, Any]:
    meta = json.loads(summary_path.read_text("utf-8"))
    raw = summary_path.with_name(summary_path.name.removesuffix("_summary.json") + ".jsonl")
    if summary_path_for(raw) != summary_path:
        raise SystemExit(f"{summary_path.name}: no row file beside it")
    rows = _jsonl(raw)
    items = t1_real.sample_items(meta["split"], meta["n_per_stratum"], seed=meta["seed"])
    by_key = {row["sha256"]: row for row in rows}
    if len(by_key) != len(rows) or {it["sha256"] for it in items} != set(by_key):
        raise SystemExit(f"{raw.name}: rows are not the items of its summary")

    shapes: dict[str, Counter[str]] = {}
    for row in rows:
        cell = shapes.setdefault(envelope(row["raw_text"]), Counter())
        cell["n_rows"] += 1
        cell["n_code_read_by_the_tree"] += row["predicted_ncm_8"] is not None
        cell["n_cut_by_token_budget"] += row["finish_reason"] == "length"

    policies: dict[str, Any] = {}
    for policy in T1_POLICIES:
        answers, moved = [], []
        for row in rows:
            code, abstained = read_ncm(row["raw_text"], policy)
            if (code, abstained) != (row["predicted_ncm_8"], row["abstained"]):
                moved.append(row["ruling_id"])
            answers.append({**row, "predicted_ncm_8": code, "abstained": abstained})
        strata = t1_real.score(items, answers)
        committed, rebuilt = _leaves(meta["strata"]), _leaves(strata)
        changed = {
            key: {"committed": committed[key], "under_policy": rebuilt[key]}
            for key in committed
            if committed[key] != rebuilt[key]
        }
        if policy == T1_TREE and (moved or changed):
            raise SystemExit(f"{raw.name}: the tree does not rebuild its own summary")
        policies[policy] = {
            "n_rows_whose_stored_reading_moves": len(moved),
            "ruling_ids_moved": sorted(moved),
            "n_summary_values_changed": len(changed),
            "summary_values_changed": changed,
            "strata": strata,
        }
    return {
        "rows": str(raw.relative_to(ROOT)),
        "rows_sha256": _sha256(raw),
        "summary": str(summary_path.relative_to(ROOT)),
        "summary_sha256": _sha256(summary_path),
        "model_id": meta["model_id"],
        "split": meta["split"],
        "n_rows": len(rows),
        "n_cut_by_token_budget": sum(row["finish_reason"] == "length" for row in rows),
        "envelopes": {shape: dict(sorted(cell.items())) for shape, cell in sorted(shapes.items())},
        "policies": policies,
    }


def build_t1_real_package() -> dict[str, Any]:
    runs = [_t1_run(path) for path in sorted(T1_REAL_DIR.glob("*_summary.json"))]
    return {
        "question": (
            "does T1-Real keep reading an object with text around it, or take the envelope "
            "of the arms' parser"
        ),
        "left_open_by": "DECISIONS.md D077; ISSUES.md issue 25",
        "tree_policy": T1_TREE,
        "policies": T1_POLICIES,
        "probes": _t1_probe_rows(),
        "totals": {
            "n_runs": len(runs),
            "n_rows": sum(run["n_rows"] for run in runs),
            "per_policy": {
                policy: {
                    "n_rows_whose_stored_reading_moves": sum(
                        run["policies"][policy]["n_rows_whose_stored_reading_moves"] for run in runs
                    ),
                    "n_runs_with_a_changed_summary": sum(
                        bool(run["policies"][policy]["n_summary_values_changed"]) for run in runs
                    ),
                    "n_summary_values_changed": sum(
                        run["policies"][policy]["n_summary_values_changed"] for run in runs
                    ),
                }
                for policy in T1_POLICIES
            },
        },
        "runs": runs,
    }


# ---- manifest and document ----------------------------------------------------------------------


def build() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "decision": DECISION,
        "what_this_is": (
            "two strict-parsing choices DECISIONS.md D077 left to the operator, each read "
            "under the policies it could take. No policy is chosen and no parser is changed; "
            "the policy marked as the tree's is what the tree does"
        ),
        "no_model_call": True,
        "no_test_frozen_item": True,
        "amount_type": build_amount_package(),
        "t1_real_envelope": build_t1_real_package(),
    }


def render(report: dict[str, Any]) -> str:
    return json.dumps(report, indent=2, ensure_ascii=False) + "\n"


def _code(text: str) -> str:
    shown = text.replace("\n", "⏎").replace("|", "\\|")
    return f"`` {shown} ``" if "`" in shown else f"`{shown}`"


def _interval(block: dict[str, Any]) -> str:
    return f"{block['mean']} ({block['ci_low']} to {block['ci_high']})"


def render_block(report: dict[str, Any]) -> str:
    amount, t1 = report["amount_type"], report["t1_real_envelope"]
    a_ids, t_ids = list(amount["policies"]), list(t1["policies"])
    lines = [
        BEGIN,
        "",
        "Generated by `scripts/strict_json_decision_packages.py` from "
        "`data/manifests/strict_json_decision_packages.json`. The policy in the first column "
        "of each table is the tree's. No other policy is applied anywhere.",
        "",
        "### Package A: the type of an amount",
        "",
        "| Policy | Reads |",
        "|---|---|",
        *(f"| `{p}` | {amount['policies'][p]['reads']} |" for p in a_ids),
        "",
        "How each policy reads `primary_tax_brl` written as shown:",
        "",
        "| Written | What it is | " + " | ".join(f"`{p}`" for p in a_ids) + " |",
        "|---|---|" + "---|" * len(a_ids),
        *(
            f"| {_code(row['written'])} | {row['note']} | "
            + " | ".join(row["read_as"][p] for p in a_ids)
            + " |"
            for row in amount["probes"]
        ),
        "",
    ]
    pilot = amount["collected_answers"]
    forms = ", ".join(f"{n} `{form}`" for form, n in pilot["amount_written_as"].items())
    lines += [
        f"Answers ever collected, {pilot['n_rows']} withdrawn pilot rows in "
        f"{pilot['n_files']} files, by how the amount is written: {forms}. "
        "Rows read differently from the tree: "
        + ", ".join(
            f"{n} under `{p}`" for p, n in pilot["rows_read_differently_from_the_tree"].items()
        )
        + ". The pilot stays withdrawn and no row is scored here.",
        "",
        "| Split | Items | Gold of zero | Smallest other gold | Largest gold | "
        "Exponent from Python `json.dumps` | Exponent from ECMAScript | "
        "Gold a double prints as another amount |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for split, block in amount["gold_amounts"].items():
        by = block["written_with_an_exponent_by"]
        lines.append(
            f"| `{split}` | {block['n_items']} | {block['n_gold_zero']} | "
            f"{block['smallest_nonzero_gold_brl']} | {block['largest_gold_brl']} | "
            f"{by['python_json_dumps_of_the_float']} | {by['ecmascript_number_to_string']} | "
            f"{block['n_gold_the_nearest_double_prints_as_another_amount']} |"
        )
    lines += [
        "",
        "Scripted ceiling: every answer carries the gold amount and differs only in how it is "
        "written. Unparsed answers and `audit_strict` EFL in bps (95% interval). Not a result "
        "about a model.",
        "",
        "| Split | Amount written as | "
        + " | ".join(f"`{p}` unparsed | `{p}` EFL" for p in a_ids)
        + " |",
        "|---|---|" + "---|---|" * len(a_ids),
    ]
    for split in SPLITS:
        for writing, cells in amount["scripted_bound"][split].items():
            lines.append(
                f"| `{split}` | `{writing}` | "
                + " | ".join(
                    f"{cells[p]['n_unparsed']} | {_interval(cells[p]['efl_bps_audit_strict'])}"
                    for p in a_ids
                )
                + " |"
            )
    lines += ["", "What each policy needs and leaves:", ""]
    for p in a_ids:
        block = amount["policies"][p]
        lines.append(f"- `{p}`. Needs: {'; '.join(block['needs'])}. Leaves: {block['leaves']}.")

    lines += [
        "",
        "### Package B: the envelope of a T1-Real answer",
        "",
        "| Policy | Reads |",
        "|---|---|",
        *(f"| `{p}` | {t1['policies'][p]['reads']} |" for p in t_ids),
        "",
        "How each policy reads an answer (`⏎` is a line break):",
        "",
        "| Answer | What it is | " + " | ".join(f"`{p}`" for p in t_ids) + " |",
        "|---|---|" + "---|" * len(t_ids),
        *(
            f"| {_code(row['text'])} | {row['note']} | "
            + " | ".join(row["read_as"][p] for p in t_ids)
            + " |"
            for row in t1["probes"]
        ),
        "",
        f"The committed rows: {t1['totals']['n_rows']} in {t1['totals']['n_runs']} runs. "
        "Where the first-to-last-brace span sits in each answer:",
        "",
        "| Run | Envelope | Rows | Code read by the tree | Cut by the token budget |",
        "|---|---|---|---|---|",
    ]
    for run in t1["runs"]:
        for shape, cell in run["envelopes"].items():
            lines.append(
                f"| `{run['model_id']}` | `{shape}` | {cell['n_rows']} | "
                f"{cell['n_code_read_by_the_tree']} | {cell['n_cut_by_token_budget']} |"
            )
    lines += [
        "",
        "Rows whose stored reading moves, and summary values that change, under each policy:",
        "",
        "| Run | " + " | ".join(f"`{p}` rows | `{p}` values" for p in t_ids) + " |",
        "|---|" + "---|---|" * len(t_ids),
    ]
    for run in t1["runs"]:
        lines.append(
            f"| `{run['model_id']}` | "
            + " | ".join(
                f"{run['policies'][p]['n_rows_whose_stored_reading_moves']} | "
                f"{run['policies'][p]['n_summary_values_changed']}"
                for p in t_ids
            )
            + " |"
        )
    totals = t1["totals"]["per_policy"]
    lines.append(
        "| all runs | "
        + " | ".join(
            f"{totals[p]['n_rows_whose_stored_reading_moves']} | "
            f"{totals[p]['n_summary_values_changed']}"
            for p in t_ids
        )
        + " |"
    )
    for run in t1["runs"]:
        if not any(run["policies"][p]["n_summary_values_changed"] for p in t_ids):
            continue
        lines += [
            "",
            f"`{run['model_id']}`, all {run['policies'][T1_TREE]['strata']['all']['n_items']} "
            f"rulings and each stratum, under each policy (the first is the committed "
            f"summary, `{run['summary']}`):",
            "",
            "| Stratum | Figure | " + " | ".join(f"`{p}`" for p in t_ids) + " |",
            "|---|---|" + "---|" * len(t_ids),
        ]
        for stratum in run["policies"][T1_TREE]["strata"]:
            for figure in ("n_unparseable", "abstain_rate", *t1_real.LEVELS):
                cells = []
                for p in t_ids:
                    value = run["policies"][p]["strata"][stratum][figure]
                    cells.append(_interval(value) if isinstance(value, dict) else str(value))
                lines.append(f"| `{stratum}` | `{figure}` | " + " | ".join(cells) + " |")
    lines += ["", "What each policy needs and leaves:", ""]
    for p in t_ids:
        block = t1["policies"][p]
        lines.append(f"- `{p}`. Needs: {'; '.join(block['needs'])}. Leaves: {block['leaves']}.")
    lines += ["", END]
    return "\n".join(lines)


def doc_with_block(doc_text: str, block: str) -> str:
    start, end = doc_text.index(BEGIN), doc_text.index(END) + len(END)
    return doc_text[:start] + block + doc_text[end:]


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    report = build()
    text = render(report)
    doc = doc_with_block(DOC.read_text(encoding="utf-8"), render_block(report))
    if args.write:
        OUT.write_text(text, encoding="utf-8")
        DOC.write_text(doc, encoding="utf-8")
        print(f"wrote {OUT.relative_to(ROOT)} and the block of {DOC.relative_to(ROOT)}")
        return 0
    stale = [
        str(path.relative_to(ROOT))
        for path, wanted in ((OUT, text), (DOC, doc))
        if not path.exists() or path.read_text(encoding="utf-8") != wanted
    ]
    if stale:
        print(f"stale: {', '.join(stale)}; run make strict-json-packages", file=sys.stderr)
        return 1
    print(f"{OUT.relative_to(ROOT)} and {DOC.relative_to(ROOT)} are current")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
