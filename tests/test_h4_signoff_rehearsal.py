"""The H4 signoff rehearsal and the operator's attestation (DECISIONS.md D103).

No model is called and no `test_frozen` item is built. Every signature here is made with a
key derived from a printed sentence, in a temporary directory; the tree's record is unsigned
and its key file enrolls no key, and the first test says so.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import h4_attestation as att  # noqa: E402
import h4_sensitivity as h4s  # noqa: E402
import h4_signoff as sg  # noqa: E402
import h4_signoff_rehearsal as rh  # noqa: E402


@pytest.fixture(scope="module")
def manifest() -> dict[str, Any]:
    return rh.build(ROOT)


def test_the_tree_is_unsigned_and_enrolls_no_key() -> None:
    assert json.loads((ROOT / sg.RECORD_REL).read_text(encoding="utf-8")) == sg.unsigned_record()
    key_file = json.loads((ROOT / sg.KEY_REL).read_text(encoding="utf-8"))
    assert key_file == sg.unenrolled_key_file()
    assert sg.check_tree(ROOT) == ("unsigned", [])


def test_committed_rehearsal_is_current_and_every_expectation_holds(
    manifest: dict[str, Any],
) -> None:
    assert rh.stale_files(ROOT, manifest) == []
    assert manifest["every_expectation_holds"] is True, manifest["expectations"]
    assert all(manifest["expectations"].values())


def test_every_cell_is_rehearsed_with_each_disposition(manifest: dict[str, Any]) -> None:
    want = {(sg._cell_id(c), d) for c in h4s.all_choices() for d in sg.DISPOSITIONS}
    got = [(p["cell"], p["disposition"]) for p in manifest["paths_rehearsed"]]
    assert len(got) == len(set(got)) and set(got) == want
    for cell in {c for c, _ in want}:
        rows = [p for p in manifest["paths_rehearsed"] if p["cell"] == cell]
        assert sum(p["disposition_is_what_the_matrix_reads"] for p in rows) == 1
        for p in rows:
            assert (
                p["completes_up_to_the_operators_key"] == p["disposition_is_what_the_matrix_reads"]
            )
            assert p["the_freeze_item_passes_on_the_rehearsed_record"] is False
            assert (p["reversal"] is not None) == p["completes_up_to_the_operators_key"]
            if p["reversal"] is not None:
                assert all(p["reversal"].values()), (cell, p["reversal"])


def test_only_the_draft_cell_completes_as_the_code_stands(manifest: dict[str, Any]) -> None:
    done = [
        p["cell"]
        for p in manifest["paths_rehearsed"]
        if p["problems_as_the_code_stands"] == rh.ONLY_THE_KEY
    ]
    assert done == [sg._cell_id(h4s.DRAFT)]


def test_every_forgery_is_refused_and_the_one_that_is_not_is_reported(
    manifest: dict[str, Any],
) -> None:
    f = manifest["forgeries"]
    assert f["planted"] == len(rh.FORGERIES) == f["refused"]
    for row in f["rows"]:
        assert row["refused"] and row["baseline_is_only_the_rehearsal_key"], row
        assert row["freeze_item_passes"] is False
    own = f["not_refused_by_the_offline_gate"]
    # Reported, not hidden: the offline gate cannot know whose key is enrolled.
    assert own["the_offline_gate_passes_it"] is True
    assert own["anchor_verdict_refuses_a_key_the_listing_does_not_hold"] is True
    doc = (ROOT / rh.DOC_REL).read_text(encoding="utf-8")
    assert f"Not refused offline: {rh.NOT_REFUSED_OFFLINE}" in doc
    assert "passes the offline gate" in doc


def test_rehearsal_states_what_the_tree_does_not_hold(manifest: dict[str, Any]) -> None:
    gaps = manifest["what_a_signature_would_rest_on_that_the_tree_does_not_hold"]
    assert gaps["the_record_is"] == "unsigned" and gaps["the_operator_key_is"] == "not_enrolled"
    assert gaps["the_anchor_was_consulted_by_this_script"] is False
    assert gaps["every_row_of_the_matrix_and_the_packet_is_scripted"] is True
    assert gaps["a_model_has_a_selective_prediction_figure"] is False
    assert gaps["h4s_block_has_a_control_line"] is False
    # The statements of the hand-written part of the document.
    assert gaps["paths_that_complete_with_the_code_as_it_stands"] == 1
    assert manifest["matrix_consistency"]["consistent"] is True
    assert manifest["matrix_consistency"]["the_disposition_is_fixed_by_the_cell"] is True


def test_rehearsal_refuses_a_scratch_directory_inside_the_tree() -> None:
    with pytest.raises(RuntimeError, match="not written inside the repository"):
        with rh.scratch_dir(ROOT / "data"):
            pass
    assert not list((ROOT / "data").glob("h4-rehearsal-*"))


def test_the_rehearsal_key_is_refused_even_on_a_consistent_record(tmp_path: Path) -> None:
    scratch = rh.Scratch(tmp_path)
    rh.prepare(scratch, h4s.DRAFT, sg.DISPOSITIONS[0])
    status, problems = scratch.check()
    assert status == "signed" and problems == [sg.REHEARSAL_KEY_PROBLEM]


def test_a_new_refusal_of_the_gate_is_not_counted_until_it_is_named() -> None:
    assert rh.kind_of("a sentence the gate never wrote").startswith("unclassified")
    assert rh.kind_of(sg.REHEARSAL_KEY_PROBLEM) == "rehearsal_key"


def test_moving_the_draft_in_memory_is_undone() -> None:
    before = dict(h4s.DRAFT)
    other = next(c for c in h4s.all_choices() if c != before)
    with pytest.raises(KeyError):
        with rh.moved_draft(other):
            assert dict(h4s.DRAFT) == other
            raise KeyError
    assert dict(h4s.DRAFT) == before


WRITES = re.compile(r"\.write_text\(|\.write_bytes\(|\.open\(\s*[\"'][wax]|open\([^)]*[\"'][wax]")


def test_no_script_writes_the_record_the_key_file_or_a_decision() -> None:
    """Signing and enrolling are not commands. The signoff script writes the packet and the
    document only; the rehearsal writes its manifest, its document and scratch copies."""
    signoff = (ROOT / "scripts" / "h4_signoff.py").read_text(encoding="utf-8")
    writes = [line.strip() for line in signoff.splitlines() if WRITES.search(line)]
    assert writes and all("PACKET_REL" in w or "DOC_REL" in w for w in writes), writes
    assert not WRITES.search((ROOT / "scripts" / "h4_attestation.py").read_text(encoding="utf-8"))
    assert "subprocess" not in signoff and "ssh-keygen -Y sign" in signoff  # printed, never run
    rehearsal = (ROOT / "scripts" / "h4_signoff_rehearsal.py").read_text(encoding="utf-8")
    for line in rehearsal.splitlines():
        if WRITES.search(line) and "ROOT" in line:
            assert "REHEARSAL_REL" in line or "DOC_REL" in line, line
    makefile = (ROOT / "Makefile").read_text(encoding="utf-8")
    assert "ssh-keygen" not in makefile


def test_hand_written_part_of_the_rehearsal_document_types_no_count() -> None:
    doc = (ROOT / rh.DOC_REL).read_text(encoding="utf-8")
    head, rest = doc.split(rh.DOC_BEGIN)
    _, tail = rest.split(rh.DOC_END)
    prose = re.sub(r"`[^`\n]*`", "", head + tail)
    prose = re.sub(r"\bD\d{3}\b|issue \d+|\bH4\b", "", prose)
    assert not re.findall(r"\d", prose), re.findall(r"[^\n]*\d[^\n]*", prose)


# ---------------------------------------------------------------------------
# The attestation
# ---------------------------------------------------------------------------

# RFC 8032, section 7.1, test 1.
RFC_SEED = bytes.fromhex("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60")
RFC_PUBLIC = bytes.fromhex("d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a")
RFC_SIGNATURE = bytes.fromhex(
    "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e06522490155"
    "5fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b"
)


def test_ed25519_reproduces_the_rfc_vector() -> None:
    assert att.ed25519_public(RFC_SEED) == RFC_PUBLIC
    assert att.ed25519_sign(RFC_SEED, b"") == RFC_SIGNATURE
    assert att.ed25519_verify(RFC_PUBLIC, b"", RFC_SIGNATURE)
    assert not att.ed25519_verify(RFC_PUBLIC, b"x", RFC_SIGNATURE)
    high = RFC_SIGNATURE[:32] + (int.from_bytes(RFC_SIGNATURE[32:], "little") + att._L).to_bytes(
        32, "little"
    )
    assert not att.ed25519_verify(RFC_PUBLIC, b"", high)


def test_attestation_verifies_only_the_enrolled_key_the_bytes_and_the_namespace() -> None:
    seed = hashlib.sha256(b"a fixture").digest()
    key = att.PublicKey(att.ed25519_public(seed))
    lines = att.sign(seed, b"payload\n")
    att.verify(lines, b"payload\n", key)
    cases = [
        (lines, b"payload", key, att.NAMESPACE, "does not verify"),
        (lines, b"payload\n", att.rehearsal_key(), att.NAMESPACE, "not the enrolled key"),
        (att.sign(seed, b"payload\n", "git"), b"payload\n", key, att.NAMESPACE, "namespace"),
        (lines[1:], b"payload\n", key, att.NAMESPACE, None),
        ("\n".join(lines), b"payload\n", key, att.NAMESPACE, None),
        ([*lines, "trailing"], b"payload\n", key, att.NAMESPACE, None),
        (None, b"payload\n", key, att.NAMESPACE, None),
    ]
    for signature, message, enrolled, namespace, fragment in cases:
        with pytest.raises(att.AttestationError, match=fragment):
            att.verify(signature, message, enrolled, namespace)


@pytest.mark.parametrize(
    "line",
    [
        "ssh-rsa AAAAB3NzaC1yc2EAAAADAQABAAAAQQC7",
        "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIKyN",
        "",
        None,
    ],
)
def test_a_key_that_is_not_one_ed25519_key_is_refused(line: Any) -> None:
    with pytest.raises(att.AttestationError):
        att.parse_public_key(line)
    good = att.rehearsal_key().line
    for bad in (good + " comment", " " + good, "no-pty " + good, good + "\n"):
        with pytest.raises(att.AttestationError):
            att.parse_public_key(bad)
    assert att.parse_public_key(good).fingerprint == att.rehearsal_key().fingerprint


def test_the_payload_covers_every_field_but_the_attestation() -> None:
    record = sg.unsigned_record()
    base = sg.signing_payload(record)
    for key in sg.RECORD_KEYS:
        changed = {**record, key: "changed"}
        assert (sg.signing_payload(changed) != base) == (key != "attestation"), key


@pytest.mark.skipif(shutil.which("ssh-keygen") is None, reason="ssh-keygen is not installed")
def test_a_signature_ssh_keygen_writes_is_read_and_one_this_module_writes_is_accepted_by_it(
    tmp_path: Path,
) -> None:
    """The operator signs with `ssh-keygen -Y sign`; the gate must read exactly that."""
    key_path = tmp_path / "key"
    subprocess.run(
        ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "", "-f", str(key_path)], check=True
    )
    payload = sg.signing_payload(sg.unsigned_record())
    (tmp_path / "payload").write_bytes(payload)
    subprocess.run(
        ["ssh-keygen", "-Y", "sign", "-f", str(key_path), "-n", att.NAMESPACE, "payload"],
        check=True,
        capture_output=True,
        cwd=tmp_path,
    )
    lines = (tmp_path / "payload.sig").read_text(encoding="ascii").splitlines()
    public = " ".join(key_path.with_suffix(".pub").read_text(encoding="ascii").split()[:2])
    key = att.parse_public_key(public)
    att.verify(lines, payload, key)
    with pytest.raises(att.AttestationError):
        att.verify(lines, payload + b" ", key)
    # The other way: ssh-keygen accepts what the rehearsal signs.
    mine = att.rehearsal_key()
    (tmp_path / "allowed").write_text(f"rehearsal {mine.line}\n", encoding="ascii")
    (tmp_path / "mine.sig").write_text(
        "\n".join(att.sign(att.rehearsal_seed(), payload)) + "\n", encoding="ascii"
    )
    done = subprocess.run(
        ["ssh-keygen", "-Y", "verify", "-f", "allowed", "-I", "rehearsal", "-n", att.NAMESPACE]
        + ["-s", "mine.sig"],
        input=payload,
        capture_output=True,
        cwd=tmp_path,
    )
    assert done.returncode == 0, done.stderr


def test_anchor_verdict_passes_only_an_enrolled_key_the_listing_holds() -> None:
    mine = att.rehearsal_key()
    other = att.PublicKey(att.ed25519_public(rh.OTHER_SEED))
    assert sg.anchor_verdict(mine, [mine])[0] == 0
    assert sg.anchor_verdict(mine, [other])[0] == 1
    assert sg.anchor_verdict(mine, [])[0] == 1
    assert sg.anchor_verdict(None, [mine])[0] == 2
    listing = [{"key": mine.line, "title": "x"}, {"key": "ssh-rsa AAAA"}, "odd", {"key": None}]
    assert [k.raw for k in sg.listed_keys(listing)] == [mine.raw]
    with pytest.raises(ValueError):
        sg.listed_keys({"message": "rate limit exceeded"})
