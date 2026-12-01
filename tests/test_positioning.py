"""Survey, prior-art registry and claims gate: they pass as committed and fail on planted errors."""

from __future__ import annotations

import copy

from contabench.audit import claims_gate as gate
from contabench.audit import positioning as pos

SOURCES = pos.load_json(pos.SOURCES_PATH)
REGISTRY = pos.load_json(pos.REGISTRY_PATH)
SURVEY = pos.SURVEY_PATH.read_text(encoding="utf-8")
CLAIMS = gate.load_claims()


def test_survey_and_registry_pass_as_committed() -> None:
    assert pos.survey_problems() == []
    assert all(s.get("read_depth") == "abstract" for s in SOURCES["works"])


def test_claims_gate_passes_as_committed() -> None:
    assert gate.gate_problems() == []
    assert {c["class"] for c in CLAIMS["claims"]} <= set(gate.CLASSES)
    assert not [
        c["id"] for c in CLAIMS["claims"] if c["class"] == "confirmatory" and c["status"] != "open"
    ]


def test_unregistered_identifier_and_venue_fail() -> None:
    planted = SURVEY + "\nSee arXiv:2599.99999 for details.\n"
    assert any("2599.99999" in p for p in pos.survey_problems(planted, SOURCES, REGISTRY))
    planted = SURVEY + "\nThis appeared at AAAI.\n"
    assert any("venue" in p for p in pos.survey_problems(planted, SOURCES, REGISTRY))
    label = SOURCES["unverified"][0]["label"]
    assert any(
        "unverified" in p for p in pos.survey_problems(SURVEY + f"\n{label}\n", SOURCES, REGISTRY)
    )


def test_altered_quote_short_name_and_stale_block_fail() -> None:
    sources = copy.deepcopy(SOURCES)
    quoted = next(s for s in sources["works"] if s.get("quotes"))
    quoted["quotes"][0] = quoted["quotes"][0] + " in every case"
    assert any("quote" in p for p in pos.registry_problems(sources, REGISTRY))
    sources = copy.deepcopy(SOURCES)
    sources["works"][0]["short_name"] = "NotItsName"
    assert any("short_name" in p for p in pos.registry_problems(sources, REGISTRY))
    registry = copy.deepcopy(REGISTRY)
    key = next(iter(registry["works"]))
    registry["works"][key]["title"] += " (edited)"
    assert any("stale" in p for p in pos.survey_problems(SURVEY, SOURCES, registry))
    registry = copy.deepcopy(REGISTRY)
    registry["positive_control_queries"][0]["total_results"] = 0
    assert any("positive control" in p for p in pos.registry_problems(SOURCES, registry))


def test_planted_wrong_number_fails() -> None:
    claim = next(c for c in CLAIMS["claims"] if c["id"] == "C-RFB-AGREE")
    n_vectors, n_compared = gate.claim_values(claim)[:2]
    good = f"The fuzz compared {n_compared} of {n_vectors} vectors [C-RFB-AGREE]."
    assert gate.document_problems(good, CLAIMS, label="planted") == []
    wrong = good.replace(n_compared, str(int(n_compared) + 1))
    assert any("number" in p for p in gate.document_problems(wrong, CLAIMS, label="planted"))
    unbound = f"The fuzz compared {n_compared} vectors."
    assert any("number" in p for p in gate.document_problems(unbound, CLAIMS, label="planted"))
    for text in (
        "Accuracy was 91.5%.",
        "It covers 7 families.",
        "The rate is 0.6082 [C-RFB-AGREE].",
    ):
        assert gate.document_problems(text, CLAIMS, label="planted"), text
    for text in (
        "LC 214/2025 art. 12 applies from 2027.",
        "See arXiv:2508.21051 and `0.01`.",
        "2. Second item",
    ):
        assert gate.document_problems(text, CLAIMS, label="planted") == [], text


def test_stale_artifact_value_and_bad_register_fail() -> None:
    claims = copy.deepcopy(CLAIMS)
    claim = next(c for c in claims["claims"] if c["id"] == "C-RFB-AGREE")
    next(e for e in claim["evidence"] if e.get("pointer") == "/discrepancies")["equals"] = 1
    assert any("does not resolve" in p for p in gate.register_problems(claims))
    for field, value, word in (
        ("class", "novel", "unknown class"),
        ("evidence", [], "without evidence"),
        (
            "evidence",
            [{"artifact": "MEASUREMENT_CARD.json", "pointer": "/no/such"}],
            "does not resolve",
        ),
    ):
        claims = copy.deepcopy(CLAIMS)
        next(c for c in claims["claims"] if c["id"] == "C-RFB-AGREE")[field] = value
        assert any(word in p for p in gate.register_problems(claims)), word
    claims = copy.deepcopy(CLAIMS)
    next(c for c in claims["claims"] if c["class"] == "confirmatory")["status"] = "supported"
    assert any("freeze" in p for p in gate.register_problems(claims))
    claims = copy.deepcopy(CLAIMS)
    next(c for c in claims["claims"] if c["class"] == "delta")["absence_queries"] = ["all:tax"]
    assert any("absence query" in p for p in gate.register_problems(claims))
    claims = copy.deepcopy(CLAIMS)
    next(c for c in claims["claims"] if c["class"] == "extension")["prior_art"] = [
        "arxiv:2599.99999"
    ]
    assert any("prior art" in p for p in gate.register_problems(claims))


def test_retired_term_and_unknown_claim_fail() -> None:
    text = "A bi-temporal engine on the newsvendor frontier."
    assert len(gate.document_problems(text, CLAIMS, label="planted")) == 2
    assert (
        gate.document_problems(
            text + " [C-RET-BITEMPORAL] [C-RET-NEWSVENDOR]", CLAIMS, label="planted"
        )
        == []
    )
    assert any(
        "unknown claim" in p for p in gate.document_problems("x [C-NOPE]", CLAIMS, label="planted")
    )
