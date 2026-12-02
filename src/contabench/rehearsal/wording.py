"""Fixed wording for the wave-2 no-go criteria NG4, NG5 and NG6, read from a decision result.

The decision function (`contabench.analysis.confirmatory`) returns one of a closed list of
outcomes. This module says, for every outcome, in which state each of the three criteria is and
prints one sentence per state. The sentences were written before any frontier-model answer
exists; `{models}` is the only slot and is filled with model names, never with a number.

Criteria as the roadmap states them:

- NG4: on every frontier model the 95% upper bound of the closed-book stale rate is below 0.05,
  and the statute arm is at ceiling. Consequence: temporal-shift paper abandoned.
- NG5: on every frontier model the lower bound of stale minus anticipation is at or below zero.
  Consequence: no stale-law persistence claim.
- NG6: a wording-only ablation removes more than half of the directional effect (lower bound of
  removal above 1/2). Consequence: effect recorded as a prompt artefact; same as NG4.

Where the decision function is stricter or narrower than that text, the state says so:
`fired_by_default` (the rule decided, not the data), `not_fired_statute_not_at_ceiling`,
`not_fired_no_claim` (the direction is positive on a model whose K1 reading fired, so no claim
rests on it) and `open`. `not_read` means the reading that would settle the criterion has not
been made; it is never a pass.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from typing import Any

from contabench.analysis.confirmatory import Outcome, render_decision_entry

NG_CODES = ("NG4", "NG5", "NG6")
LITERAL = "literal"  # NG5 under a fired K1: read from the per-model rule readings

NG_WORDING: dict[str, dict[str, str]] = {
    "NG4": {
        "fired": (
            "NG4 fired: on every frontier model the upper bound of the closed-book stale rate is "
            "below 0.05 and the statute-text arm is at ceiling. The temporal-shift paper is "
            "abandoned; the choice is the engine-and-validation paper or stopping."
        ),
        "fired_by_default": (
            "NG4 is applied by default: K1 was indeterminate after the one permitted extension, "
            "and the rule fixed in advance counts that as fired. The consequence is that of NG4; "
            "the write-up says the rule decided, not the data."
        ),
        "not_fired_statute_not_at_ceiling": (
            "NG4 did not fire as written: the closed-book upper bound is below 0.05 on every "
            "frontier model, but the statute-text arm is not at ceiling on {models}. No "
            "closed-book stale-law claim is made; the statute-text reading is an open "
            "observation, not a claim."
        ),
        "not_fired": (
            "NG4 did not fire: at least one frontier model has a closed-book stale rate whose "
            "lower bound is at or above 0.05."
        ),
        "not_read": "NG4 is not read on this reading: {reason}",
    },
    "NG5": {
        "fired": (
            "NG5 fired: on no frontier model is the lower bound of stale minus anticipation "
            "above zero. No stale-law persistence claim is made; at most the finding is "
            "date-insensitive summation, which is a prompt finding."
        ),
        "not_fired_no_claim": (
            "NG5 did not fire as written: the lower bound of stale minus anticipation is above "
            "zero on {models}. K1 fired, so no stale-law persistence claim rests on that reading."
        ),
        "not_fired": (
            "NG5 did not fire: on {models} the closed-book stale rate has a lower bound at or "
            "above 0.05 and stale minus anticipation has a lower bound above zero."
        ),
        "not_read": "NG5 is not read on this reading: {reason}",
    },
    "NG6": {
        "fired": (
            "NG6 fired: on {models} a wording-only ablation (C1 or C2) removes more than half of "
            "the directional effect (lower bound of removal above 1/2), and no frontier model "
            "passed the wording test. The effect is recorded as a prompt artefact; the "
            "consequence is that of NG4."
        ),
        "open": (
            "NG6 is open: on {models} no wording-only ablation has a lower bound of removal "
            "above 1/2, and removal is not bounded below 2/3 for both ablations on any model. "
            "The temporal claim is restricted to the statute-text arm."
        ),
        "not_fired": (
            "NG6 did not fire: on {models} the upper bound of removal is below 2/3 for both "
            "wording-only ablations."
        ),
        "not_read": "NG6 is not read on this reading: {reason}",
    },
}

_R_SUPPRESSION = (
    "asking for components lowers the stale rate, so nothing is read until the component "
    "wording changes."
)
_R_EXTEND = "K1 is indeterminate and the one permitted extension has not been collected."
_R_NO_EFFECT = "no frontier model carries a directional effect, so there is nothing to ablate."
_R_GATE = (
    "on no model that carries the claim is the lower bound of the closed-book stale rate at or "
    "above 0.10; the wording question is recorded as open."
)
_R_GATE_EXTEND = (
    "the gate for the wording test is closed and the one permitted extension has not been "
    "collected."
)
_R_PENDING = "C1, C2 and C3 answers have not been collected for the models named."

# outcome -> (NG4, NG5, NG6), each a (state, reason) pair; the reason is used by `not_read` only.
NG_BY_OUTCOME: dict[Outcome, tuple[tuple[str, str], tuple[str, str], tuple[str, str]]] = {
    Outcome.INSTRUMENT_SUPPRESSING: (
        ("not_read", _R_SUPPRESSION), ("not_read", _R_SUPPRESSION), ("not_read", _R_SUPPRESSION),
    ),
    Outcome.K1_EXTEND: (("not_read", _R_EXTEND), ("not_read", _R_EXTEND), ("not_read", _R_EXTEND)),
    Outcome.K1_FIRED_STATUTE_AT_CEILING: (("fired", ""), (LITERAL, ""), ("not_read", _R_NO_EFFECT)),
    Outcome.K1_FIRED_STATUTE_NOT_AT_CEILING: (
        ("not_fired_statute_not_at_ceiling", ""), (LITERAL, ""), ("not_read", _R_NO_EFFECT),
    ),
    Outcome.K1_FIRED_BY_DEFAULT: (
        ("fired_by_default", ""), (LITERAL, ""), ("not_read", _R_NO_EFFECT),
    ),
    Outcome.DIRECTION_FIRED: (("not_fired", ""), ("fired", ""), ("not_read", _R_NO_EFFECT)),
    Outcome.K2_GATE_CLOSED_EXTEND: (
        ("not_fired", ""), ("not_fired", ""), ("not_read", _R_GATE_EXTEND),
    ),
    Outcome.K2_GATE_CLOSED_FINAL: (("not_fired", ""), ("not_fired", ""), ("not_read", _R_GATE)),
    Outcome.ABLATIONS_PENDING: (("not_fired", ""), ("not_fired", ""), ("not_read", _R_PENDING)),
    Outcome.K2_FIRED: (("not_fired", ""), ("not_fired", ""), ("fired", "")),
    Outcome.K2_OPEN: (("not_fired", ""), ("not_fired", ""), ("open", "")),
    Outcome.CONTROL_REWRITTEN: (("not_fired", ""), ("not_fired", ""), ("not_fired", "")),
    Outcome.CONTROL_OPEN: (("not_fired", ""), ("not_fired", ""), ("not_fired", "")),
    Outcome.TEMPORAL_KNOWLEDGE_GAP: (("not_fired", ""), ("not_fired", ""), ("not_fired", "")),
}  # fmt: skip

# States in which the criterion's consequence applies.
CONSEQUENCE_APPLIES = {"fired", "fired_by_default"}
# Outcomes after which nothing more is collected and none of the three criteria applies.
PAPER_NOT_STOPPED_BY_NG = (
    Outcome.K2_GATE_CLOSED_FINAL,
    Outcome.K2_OPEN,
    Outcome.CONTROL_REWRITTEN,
    Outcome.CONTROL_OPEN,
    Outcome.TEMPORAL_KNOWLEDGE_GAP,
)


def ng_wording_sha256() -> str:
    payload = {
        "wording": NG_WORDING,
        "by_outcome": {o.value: NG_BY_OUTCOME[o] for o in Outcome},
    }
    text = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _names(models: list[str]) -> str:
    return ", ".join(sorted(models)) if models else "no model"


def ng_reading(result: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """State and sentence of NG4, NG5 and NG6 for one result of the decision function."""
    outcome = Outcome(result["outcome"])
    frontier = list(result["frontier_models"])
    rules = {m: result["models"][m]["rules"] for m in frontier}
    carriers = [m for m in frontier if rules[m]["carries_claim"]]
    out: dict[str, dict[str, Any]] = {}
    for code, (state, reason) in zip(NG_CODES, NG_BY_OUTCOME[outcome], strict=True):
        models = list(result["outcome_models"])
        if code == "NG5":
            positive = [m for m in frontier if rules[m]["direction_lower_bound_above_zero"]]
            if state == LITERAL:
                state = "not_fired_no_claim" if positive else "fired"
                models = positive
            elif state == "not_fired":
                models = carriers
        elif code == "NG6" and state == "not_fired":
            models = [m for m in frontier if (rules[m]["k2"] or {}).get("state") == "passed"]
        sentence = NG_WORDING[code][state].format(models=_names(models), reason=reason)
        out[code] = {
            "state": state,
            "consequence_applies": state in CONSEQUENCE_APPLIES,
            "sentence": sentence,
        }
    return out


def render_wave2_entry(result: Mapping[str, Any], action: Mapping[str, Any]) -> str:
    """Body of the wave-2 `DECISIONS.md` entry: the decision function's entry, then NG4-NG6 and
    what the staged plan does next. Every figure is formatted from `result`; none is typed."""
    reading = ng_reading(result)
    lines = [render_decision_entry(result).rstrip("\n")]
    lines.append("")
    lines.append(f"- **No-go criteria** (wording `{ng_wording_sha256()}`):")
    for code in NG_CODES:
        lines.append(f"  - `{code}` `{reading[code]['state']}`: {reading[code]['sentence']}")
    stage = action["stage"]
    if stage is None:
        lines.append(f"- **Next:** nothing more is collected. {action['note']}")
    else:
        names = _names(list(action["models"]))
        lines.append(f"- **Next:** collect `{stage}` for {names}. {action['note']}")
    return "\n".join(lines) + "\n"
