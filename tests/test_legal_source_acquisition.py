"""Acts and veto messages the L2/L3/L4 wording points at, and the record a fetched page carries
(DECISIONS.md D170).

The plan and its two documents are rebuilt and compared. The other tests pin what the lane may
not do: fetch, decide, take an address the archived pages do not give, or let a record stand
that does not pin its file and the act it is of. Every page planted here is synthetic.
"""

from __future__ import annotations

import importlib.util
import json
import lzma
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "legal_source_acquisition.py"


def _load():
    spec = importlib.util.spec_from_file_location("legal_source_acquisition", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


mod = _load()


@pytest.fixture(scope="module")
def built() -> dict:
    return mod.build()


@pytest.fixture(scope="module")
def committed() -> dict:
    return json.loads(mod.PLAN.read_text("utf-8"))


def test_committed_files_are_what_the_tree_produces(built: dict) -> None:
    packet = mod.execution_packet(built)
    assert mod.PLAN.read_text("utf-8") == mod._serialized(built)
    assert mod.EXEC_PACKET.read_text("utf-8") == mod._serialized(packet)
    assert mod.DOC.read_text("utf-8") == mod.render(built)
    assert mod.EXEC_DOC.read_text("utf-8") == mod.render_execution(packet)
    assert mod.DOC_PT.read_text("utf-8") == mod.render_pt(built)


def test_nothing_is_fetched_decided_or_answered(committed: dict) -> None:
    for key in ("decides_nothing", "fetches_nothing", "calls_no_model", "edits_no_source_file"):
        assert committed[key] is True, key
    assert committed["an_answer_is_in_the_tree"] is False
    assert committed["counts"]["addresses_requested"] == 0
    q = committed["questions"]
    assert q["asked_of_anyone"] is False and q["an_answer_is_in_the_tree"] is False
    assert q["part_of_the_blind_review_pack"] is False
    source = SCRIPT.read_text("utf-8")
    assert '"test_frozen"' not in source and "split=" not in source
    assert "import contabench" not in source and "from contabench" not in source


def test_the_ledger_is_empty_and_holds_no_page() -> None:
    ledger = mod.read_ledger(ROOT)
    assert ledger == mod.empty_ledger()
    pages = ROOT / mod.PAGES_REL
    assert not pages.exists() or not any(pages.rglob("*"))


def test_every_gap_of_d151_is_a_target(committed: dict) -> None:
    gaps = json.loads(mod.EVIDENCE.read_text("utf-8"))["evidence_gaps"]
    tgt = committed["targets"]
    assert sorted(k for k, v in tgt.items() if v["kind"] == "act") == sorted(
        f"act:{k}" for k in gaps["acts_named_and_not_archived"]
    )
    quoted = {
        (row["from"], row["line"])
        for v in tgt.values()
        if v["kind"] == "veto_message"
        for row in v["vetoed_lines_of_that_page_the_packets_quote"]
    }
    assert quoted == {(r["from"], r["line"]) for r in gaps["vetoed_lines"]}
    delegated = [v for v in tgt.values() if v["kind"] == "delegated_act"]
    assert len(delegated) == len(gaps["lines_that_leave_the_matter_to_another_act"])
    assert all(v["candidate_addresses"] == [] for v in delegated)
    assert gaps["a_veto_message_is_archived"] is False


def test_every_candidate_address_is_a_link_of_a_committed_page(committed: dict) -> None:
    """An address is taken from bytes in the tree, never typed: each is found in a page."""
    pages = mod._archived_pages(ROOT)
    links = {u for row in pages.values() for u, _t in mod.page_links(row["page"], row["url"])}
    for name, spec in committed["targets"].items():
        for url in spec["candidate_addresses"]:
            assert url in links, (name, url)
            assert url.startswith(f"https://{mod.HOST}/"), (name, url)
        if spec["kind"] == "act":
            for row in spec["links_under_an_anchor_that_names_the_act"]:
                for page_key in row["linked_from"]:
                    found = mod.page_links(pages[page_key]["page"], pages[page_key]["url"])
                    assert any(
                        u == row["url"] and spec["act_key"] in mod.act_keys(t) for u, t in found
                    ), (name, row["url"], page_key)


def test_a_quoted_line_is_a_committed_line(committed: dict) -> None:
    pairs = json.loads(mod.PAIRS.read_text("utf-8"))["evidence"]["blocks"]
    l4 = json.loads(mod.L4.read_text("utf-8"))["committed_text"]["lines"]
    known = {(b, ln) for b, s in pairs.items() for ln in s["lines"]}
    known |= {(s["label"], s["line"]) for s in l4}
    for spec in committed["targets"].values():
        rows = spec.get("lines_that_name_it", []) + spec.get(
            "vetoed_lines_of_that_page_the_packets_quote", []
        )
        if spec["kind"] == "delegated_act":
            rows = [spec]
        for row in rows:
            assert (row["from"], row["line"]) in known


def test_the_identity_rule_names_every_committed_act_page(committed: dict) -> None:
    rule = committed["identity_rule_on_committed_pages"]
    assert rule["pages_of_a_kind_the_rule_names"] > 0
    assert (
        rule["of_those_the_rule_gives_the_act_of_the_page"]
        == rule["pages_of_a_kind_the_rule_names"]
    )


def test_every_planted_refusal_holds(committed: dict) -> None:
    ctl = committed["controls"]
    assert ctl["pages_are_synthetic"] is True and ctl["written_under_the_tree"] is False
    assert ctl["a_record_that_stands"]["problems"] == []
    assert ctl["a_record_that_stands"]["f5_blocks_removed"] == 1
    assert ctl["a_record_that_stands"]["second_hop_targets_the_plan_adds"]
    assert ctl["a_veto_message_that_names_no_article_stands"]["problems"] == []
    assert not any(
        ctl["a_veto_message_that_names_no_article_stands"]["identity"][
            "articles_of_the_vetoed_lines_named"
        ].values()
    )
    inspect = ctl["offline_inspect_control"]
    assert inspect["accepted"] is True and inspect["problems"] == []
    assert inspect["files_left"] == [] and inspect["records_left"] == 0
    unanswered = ctl["unanswered_source_refusal_control"]
    assert unanswered["fetch_refused_with"] == "target_has_no_candidate_address"
    assert "address_not_a_candidate_of_the_plan" in unanswered["explicit_url_fetch_refused_with"]
    assert "address_not_a_candidate_of_the_plan" in unanswered["ingest_refused_with"]
    assert unanswered["network_requests"] == []
    assert unanswered["files_left"] == [] and unanswered["records_left"] == 0
    for name, row in ctl["refused_by_the_reader"].items():
        assert row["held"], (name, row)
    for name, row in ctl["refused_at_ingest"].items():
        assert row["refused"] and not row["files_left"] and row["records_left"] == 0, name
    assert ctl["n_refusals_held"] == ctl["n_refusals_planted"]


def test_fetch_uses_one_request_and_never_takes_an_address_the_plan_does_not_give(
    tmp_path: Path,
) -> None:
    root = mod._scratch_root(tmp_path)
    plan = mod.targets(root, mod.read_ledger(root))["targets"]
    target = "act:l8248"
    spec = plan[target]
    page = mod.synthetic_page(spec["act"].upper().replace("Nº", "N&ordm;") + ", DE 2000.")
    calls = []

    def fetcher(url: str, timeout: float) -> dict:
        calls.append(url)
        return {"raw": page, "final_url": url, "http_status": 200, "last_modified": None}

    rec = mod.fetch_and_ingest(root, target, None, None, fetcher=fetcher)
    assert calls == spec["candidate_addresses"]
    assert rec["fetch"]["user_agent"] and rec["locator"]["origin"] == "link_in_an_archived_page"
    assert mod.validate_ledger(mod.read_ledger(root), plan, root) == []
    stored = lzma.decompress((root / rec["path"]).read_bytes())
    assert b"f5_cspm" not in stored and b"f5_cspm" in page
    with pytest.raises(mod.Refused):
        mod.fetch_and_ingest(root, target, "https://example.org/x.htm", None, fetcher=fetcher)
    assert len(calls) == 1


def test_strict_reading_repairs_nothing() -> None:
    for text in ('{"a": 1, "a": 2}', '{"a": 1.0}', '{"a": NaN}', "{'a': 1}", ""):
        with pytest.raises(mod.Refused):
            mod.strict_json(text)


def test_the_portuguese_sheet_names_no_policy_and_no_engineer_mapping(committed: dict) -> None:
    text = mod.DOC_PT.read_text("utf-8")
    for word in ("refuse_pair", "is_only", "ipi_only", "charge_on_sale_value", "out_of_scope"):
        assert word not in text
    for group in ("general", "acts", "vetoed_lines", "delegated"):
        for block in committed["questions"][group]:
            items = [block] if group == "general" else block["questions"]
            for item in items:
                assert len(item["answers"]) == len(item["follows"]), item["id"]
                for follows in item["follows"]:
                    assert follows not in text


def test_execution_packet_is_exact_offline_scaffolding(built: dict) -> None:
    packet = json.loads(mod.EXEC_PACKET.read_text("utf-8"))
    assert packet["network_used_to_write_it"] is False
    assert packet["operator_or_owner_choice_made"] is False
    assert packet["public_verifiable_sources_only"]["host"] == mod.HOST
    assert packet["counts"] == {
        "exact_first_pass_targets": 8,
        "acts_in_exact_first_pass": 7,
        "veto_messages_in_exact_first_pass": 1,
        "unanswered_source_refusals": 9,
        "second_day_rechecks_complete": 0,
    }
    rows = packet["exact_first_pass_plan"]
    assert [r["target"] for r in rows] == built["acquisition_order"]
    assert [r["sequence"] for r in rows] == list(range(1, len(rows) + 1))
    for row in rows:
        assert row["url"] in built["targets"][row["target"]]["candidate_addresses"]
        assert row["url"].startswith(f"https://{mod.HOST}/")
        assert row["fetch_command"].endswith(f" fetch {row['target']}")
        assert row["offline_inspect_command"].startswith(
            f"PYTHONPATH=src uv run python scripts/legal_source_acquisition.py inspect {row['target']} {row['url']} /tmp/"
        )
        assert (
            f" --final-url {row['url']} --fetched-utc YYYY-MM-DDTHH:MM:SSZ"
            in row["offline_inspect_command"]
        )
        assert row["recheck_offline_file"].endswith(".second.htm")
        assert row["recheck_offline_inspect_command"].startswith(
            f"PYTHONPATH=src uv run python scripts/legal_source_acquisition.py inspect {row['target']} {row['url']} /tmp/"
        )
        assert row["professional_question_ids"]
    assert len(packet["unanswered_source_refusals"]) == len(
        [t for t in built["targets"].values() if t["kind"] == "delegated_act"]
    )
    for row in packet["unanswered_source_refusals"]:
        assert row["kind"] == "delegated_act"
        assert row["refusal_without_an_answer"]["fetch_without_url"] == (
            "target_has_no_candidate_address"
        )
        assert row["professional_question_ids"]
        assert row["not_a_permission_to_type_a_citation"] is True
    proto = packet["second_day_recheck_protocol"]
    assert proto["same_day_second_success"].endswith("same_day_record_is_not_a_second_day_recheck")
    assert len(proto["rows"]) == len(rows)
    assert all(r["state"] == "first_pass_not_acquired" for r in proto["rows"])
    q = packet["professional_questions"]
    assert q["language"] == "pt-BR" and q["asked_of_anyone"] is False
    assert q["an_answer_is_in_the_tree"] is False


def test_offline_inspect_writes_nothing_and_uses_the_ledger_checks(tmp_path: Path) -> None:
    root = mod._scratch_root(tmp_path)
    plan = mod.targets(root, mod.read_ledger(root))["targets"]
    target = "act:l8248"
    spec = plan[target]
    page = mod.synthetic_page(spec["act"].upper().replace("Nº", "N&ordm;") + ", DE 2000.")
    preview = mod.preview_ingest(
        root, target, spec["candidate_addresses"][0], page, fetched_utc="2000-01-01T00:00:00Z"
    )
    assert preview["accepted"] is True and preview["problems"] == []
    assert preview["writes_nothing"] is True
    assert not (root / preview["would_write"]).exists()
    assert mod.read_ledger(root)["records"] == []
    bad = mod.preview_ingest(
        root,
        target,
        spec["candidate_addresses"][0],
        mod.synthetic_page("LEI N&ordm; 1, DE 2000."),
        fetched_utc="2000-01-01T00:00:00Z",
    )
    assert bad["accepted"] is False
    assert any("page_does_not_name_the_act" in p for p in bad["problems"])
    assert mod.read_ledger(root)["records"] == []


def test_second_day_recheck_rule_and_statuses(tmp_path: Path) -> None:
    root = mod._scratch_root(tmp_path)
    plan = mod.targets(root, mod.read_ledger(root))["targets"]
    target = "act:l8248"
    spec = plan[target]
    heading = spec["act"].upper().replace("Nº", "N&ordm;") + ", DE 2000."
    first_page = mod.synthetic_page(heading)
    url = spec["candidate_addresses"][0]
    first = mod.ingest(root, target, url, first_page, fetched_utc="2000-01-01T23:00:00Z")
    with pytest.raises(mod.Refused, match="same_day_record_is_not_a_second_day_recheck"):
        mod.ingest(root, target, url, first_page, fetched_utc="2000-01-01T23:30:00Z")
    assert len(mod.read_ledger(root)["records"]) == 1
    with pytest.raises(mod.Refused, match="records_of_a_target_out_of_fetch_order"):
        mod.ingest(root, target, url, first_page, fetched_utc="1999-12-31T00:00:00Z")
    assert len(mod.read_ledger(root)["records"]) == 1
    changed_page = mod.synthetic_page(heading, "<p>redacao posterior de controle</p>")
    second = mod.ingest(root, target, url, changed_page, fetched_utc="2000-01-02T00:00:00Z")
    ledger = mod.read_ledger(root)
    assert len(ledger["records"]) == 2
    assert mod.validate_ledger(ledger, mod.targets(root, ledger)["targets"], root) == []
    row = mod.recheck_rows(ledger, [target])[0]
    assert first["content"]["sha256"] != second["content"]["sha256"]
    assert row["comparison"] == "different_token_stripped_content_sha256"
    assert row["state"] == "second_day_recheck_complete_content_changed"


def test_public_planalto_address_boundary() -> None:
    good = "https://www.planalto.gov.br/ccivil_03/leis/L8248.htm"
    assert mod._planalto(good)
    for bad in (
        good.replace("https://", "https://user@"),
        good.replace("https://", "https://user:pass@"),
        good + "#art1",
        good + "?x=1",
        good.replace("www.planalto.gov.br", "www.planalto.gov.br:443"),
        good.replace("www.planalto.gov.br", "www.planalto.gov.br:bad"),
        good.replace("https", "http"),
    ):
        assert not mod._planalto(bad), bad
