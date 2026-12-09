#!/usr/bin/env python3
"""Which tree each `DECISIONS.md` entry was written on, and what moved before it was read
on the integrated line (DECISIONS.md D146).

An entry written on a lane says what is true of that lane: "no gold hash moves", an engine
fingerprint. Merged, it stands in one file beside the entries of the other lanes, and the
same words read as a statement about the tree the reader has. Entries are not edited, so the
context is generated beside them instead. Everything here is read from `git` and from the
committed `data/manifests/gold_hashes.json` of the commits named; no entry text is
interpreted beyond two patterns (a title phrase starting "No Gold", a hex token after the
word "fingerprint").

Terms, all mechanical:

* **arrival** of an entry: the first commit, walking the first-parent line of `HEAD` from the
  root, whose `DECISIONS.md` has a heading with the entry's identifier. An entry of the
  working tree that no such commit has arrives on the line.
* **line entry**: its arrival has one parent or none. **Lane entry**: its arrival is a merge;
  the lane tip is the second parent and the lane base is the merge base of the two parents.
* **next line entry** of a lane entry: the first line entry after it in the file. Its tree is
  the tree of its arrival, or the working tree while it is not committed. It is the first
  tree in which somebody wrote an entry with the lane merged.

    python scripts/decision_scope.py --write   # data/manifests/decision_scope.json, docs/DECISION_SCOPE.md
    python scripts/decision_scope.py --check   # are both of this tree? changes nothing

No commit identifier of a line entry is stored, so a commit can carry an index that is true
of itself. No model call, no network, no `test_frozen` item.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECISIONS = "DECISIONS.md"
GOLD = "data/manifests/gold_hashes.json"
OUT_JSON = "data/manifests/decision_scope.json"
OUT_MD = "docs/DECISION_SCOPE.md"
SCHEMA_VERSION = "1.0.0"
HASH_KINDS = ("gold_sha256", "inputs_sha256", "items_sha256")

HEADING = re.compile(r"(?m)^## (\d{4}-\d{2}-\d{2}) — (D\d+): (.*)$")
TITLE_GOLD_CLAIM = re.compile(r"(?i)\bno gold\b[^;,:]*")
MOVE_WORDS = re.compile(r"(?i)\b(moves?|moved|changes?|changed)\b")
FINGERPRINT_SPAN = re.compile(r"(?i)fingerprint[^.;\n]{0,200}")
HEX_TOKEN = re.compile(r"(?<![0-9A-Za-z])[0-9a-f]{12,64}(?![0-9A-Za-z])")
LANE_IN_SUBJECT = (
    re.compile(r"contabench-wave\d+/([A-Za-z0-9._-]+)"),
    re.compile(r"^Merge ([A-Za-z0-9._-]+)"),
)

# Entries whose text in this tree is not the text of their arrival, and what differs. Each was
# changed in the open before D146 (D036 by `3a9dc37`; D048, D051, D052 and D053 during the
# wave-1 and wave-2 merges; D113 by D118; D126, D131, D132, D133 and D134 by D134). An entry
# that differs and is not here, or differs in another part, fails the check: a rebuilt index
# does not take an edit in silently. Adding a line here is a decision entry's to do.
CHANGED_ON_RECORD: dict[str, tuple[str, ...]] = {
    "D036": ("body",),
    "D048": ("body",),
    "D051": ("body",),
    "D052": ("body",),
    "D053": ("body",),
    "D113": ("heading",),
    "D126": ("heading",),
    "D131": ("heading",),
    "D132": ("heading",),
    "D133": ("heading",),
    "D134": ("heading", "body"),
    # D210 rekeys colliding wave-11 lane decision numbers; these two reversal
    # clauses name the rekeyed entry rather than the lane-local D201.
    "D206": ("body",),
    "D209": ("body",),
    # D210 was broadened after its first integration commit to disclose every
    # completed red lane-tip hosted run found by read-only inspection.
    "D210": ("body",),
    # D223 corrects the D214 heading date to the 2026-12-06 lane and merge
    # timestamps; the body of D214 is unchanged.
    "D214": ("heading",),
    # D277 records why the integrated D276 body moves from the lane-base 36
    # undecided operator rows to the integrated tree's 37 rows after D273 adds
    # the run-displacement policy row.
    "D276": ("body",),
    # D277's own generated-follower bullet was broadened during final-head
    # integration to record the displacement-packet digest-holder repair found
    # by the receipt-derived tests.
    "D277": ("body",),
    # D285 records the wave-19 integration edits: D278's attempt-log example is
    # corrected to the hyphenated create-only namespace, and lane-local recursive
    # readiness entry D278 is rekeyed to D281 with its citation rekeyed to D279.
    "D278": ("body",),
    "D281": ("body",),
    # D301's body stopped spelling the SHA-256 of the restored statute-mutant report
    # after its first lane commit: DECISIONS.md is hand-written and must not become a
    # holder of a hash the strict-parsing consequence scan follows. D301 says so itself.
    "D301": ("body",),
}

HAZARD_TITLE_GOLD = "title_says_no_gold_moved_and_gold_hashes_moved_before_the_next_line_entry"
HAZARD_TITLE_GOLD_LANE = "title_says_no_gold_moved_and_the_lane_manifest_moved"
HAZARD_FINGERPRINT = "fingerprint_quoted_is_not_the_base_and_not_the_next_line_entry"


class HistoryUnavailable(RuntimeError):
    """The clone cannot answer: no `.git`, no `git`, or a commit that is not there."""


# --------------------------------------------------------------------------- text


def parse_entries(text: str) -> list[dict]:
    """Every `## date — Dnnn: title` entry, in file order, with its body."""
    marks = list(HEADING.finditer(text))
    out = []
    for k, m in enumerate(marks):
        end = marks[k + 1].start() if k + 1 < len(marks) else len(text)
        out.append(
            {
                "id": m.group(2),
                "date": m.group(1),
                "title": m.group(3),
                "heading": m.group(0),
                "body": text[m.end() : end].strip(),
            }
        )
    return out


def title_gold_claims(title: str) -> list[dict]:
    """Title phrases that start "No Gold", and which kind each is.

    `hash`: names a hash and a move. `unqualified`: a move of "gold" with no noun after it.
    `other`: anything else (a gold value, a gold file); the manifests hold hashes, so this
    index says nothing about it.
    """
    out = []
    for m in TITLE_GOLD_CLAIM.finditer(title):
        phrase = " ".join(m.group(0).split())
        words = phrase.lower().split()
        if not MOVE_WORDS.search(phrase):
            kind = "other"
        elif "hash" in words or "hashes" in words:
            kind = "hash"
        elif len(words) == 3:
            kind = "unqualified"
        else:
            kind = "other"
        out.append({"phrase": phrase, "kind": kind})
    return out


def fingerprint_tokens(entry_text: str) -> list[str]:
    """Hex tokens of twelve digits or more that follow the word "fingerprint", in order."""
    out: list[str] = []
    for span in FINGERPRINT_SPAN.finditer(entry_text):
        for tok in HEX_TOKEN.findall(span.group(0)):
            if tok not in out:
                out.append(tok)
    return out


def lane_name(merge_subject: str) -> str | None:
    for pattern in LANE_IN_SUBJECT:
        m = pattern.search(merge_subject)
        if m:
            return m.group(1)
    return None


def text_fields(entry: dict) -> dict:
    return {
        "id": entry["id"],
        "date": entry["date"],
        "title_sha256": hashlib.sha256(entry["title"].encode()).hexdigest(),
        "title_gold_claims": title_gold_claims(entry["title"]),
        "fingerprints_quoted": fingerprint_tokens(entry["heading"] + "\n" + entry["body"]),
    }


# --------------------------------------------------------------------------- git


class Repo:
    def __init__(self, root: Path):
        self.root = Path(root)
        self._gold: dict[str, dict | None] = {}
        if not (self.root / ".git").exists():
            raise HistoryUnavailable("no .git here")
        try:
            shallow = self.git("rev-parse", "--is-shallow-repository")
        except FileNotFoundError as exc:
            raise HistoryUnavailable("git is not installed") from exc
        if shallow == "true":
            raise HistoryUnavailable("shallow clone")

    def git(self, *args: str, ok: bool = False) -> str:
        done = subprocess.run(
            ["git", "-C", str(self.root), *args], capture_output=True, text=True, check=False
        )
        if done.returncode != 0:
            if ok:
                return ""
            raise HistoryUnavailable(f"git {' '.join(args)}: {done.stderr.strip()}")
        return done.stdout.strip("\n")

    def first_parent_line(self) -> list[tuple[str, list[str]]]:
        rows = self.git("log", "--first-parent", "--reverse", "--format=%H %P", "HEAD")
        return [(r.split()[0], r.split()[1:]) for r in rows.splitlines() if r.strip()]

    def show(self, commit: str, path: str) -> str | None:
        done = subprocess.run(
            ["git", "-C", str(self.root), "show", f"{commit}:{path}"],
            capture_output=True,
            check=False,
        )
        return done.stdout.decode("utf-8") if done.returncode == 0 else None

    def gold(self, commit: str | None) -> dict | None:
        """The gold-hash manifest of a commit; of the working tree for `None`."""
        key = commit or ""
        if key not in self._gold:
            if commit is None:
                path = self.root / GOLD
                raw = path.read_text(encoding="utf-8") if path.exists() else None
            else:
                raw = self.show(commit, GOLD)
            self._gold[key] = json.loads(raw) if raw else None
        return self._gold[key]


def engine_of(manifest: dict | None) -> str | None:
    return ((manifest or {}).get("engine") or {}).get("sha256")


def moved(before: dict | None, after: dict | None) -> dict | None:
    """Families whose hash differs between two manifests, by hash kind and split."""
    if before is None or after is None:
        return None
    out: dict[str, dict[str, list[str]]] = {}
    splits = sorted(set(before.get("splits", {})) | set(after.get("splits", {})))
    for kind in HASH_KINDS:
        out[kind] = {}
        for split in splits:
            a = before.get("splits", {}).get(split, {}).get("families", {})
            b = after.get("splits", {}).get(split, {}).get("families", {})
            out[kind][split] = [
                fam
                for fam in sorted(set(a) | set(b))
                if a.get(fam, {}).get(kind) != b.get(fam, {}).get(kind)
            ]
    return out


def any_moved(delta: dict | None, kind: str = "gold_sha256") -> bool:
    return bool(delta) and any(delta[kind].values())


def _matches(token: str, full: str | None) -> bool:
    return bool(full) and full.startswith(token)


# --------------------------------------------------------------------------- build


def hazards_for(row: dict) -> list[dict]:
    """Reading hazards of one lane entry, from its generated context alone."""
    arrival = row["arrival"]
    if arrival["kind"] != "lane":
        return []
    out = []
    gold = row["gold_moved"]
    for claim in row["title_gold_claims"]:
        if claim["kind"] == "other":
            continue
        if any_moved(gold["on_the_lane"]):
            out.append({"id": row["id"], "kind": HAZARD_TITLE_GOLD_LANE, "phrase": claim["phrase"]})
        elif any_moved(gold["base_to_next_line_entry"]):
            out.append({"id": row["id"], "kind": HAZARD_TITLE_GOLD, "phrase": claim["phrase"]})
    if arrival["next_line_entry"] is not None:
        for tok in row["fingerprints_quoted"]:
            if not tok["at_base"] and not tok["at_next_line_entry"]:
                out.append({"id": row["id"], "kind": HAZARD_FINGERPRINT, "token": tok["token"]})
    return out


def build(root: Path = ROOT) -> dict:
    """The index of this tree. Raises `HistoryUnavailable` where git cannot answer."""
    root = Path(root)
    repo = Repo(root)
    entries = parse_entries((root / DECISIONS).read_text(encoding="utf-8"))
    ids = [e["id"] for e in entries]
    if len(set(ids)) != len(ids):
        raise ValueError("an entry identifier appears twice in DECISIONS.md")

    arrival: dict[str, dict] = {}
    for commit, parents in repo.first_parent_line():
        text = repo.show(commit, DECISIONS)
        if text is None:
            continue
        for e in parse_entries(text):
            if e["id"] not in arrival:
                arrival[e["id"]] = {"commit": commit, "parents": parents, "entry": e}

    def is_lane(entry_id: str) -> bool:
        return entry_id in arrival and len(arrival[entry_id]["parents"]) >= 2

    rows = []
    changed: dict[str, list[str]] = {}
    for n, entry in enumerate(entries):
        row = text_fields(entry)
        tokens = row["fingerprints_quoted"]
        seen = arrival.get(entry["id"])
        if seen is not None:
            parts = [part for part in ("heading", "body") if seen["entry"][part] != entry[part]]
            if parts:
                changed[entry["id"]] = parts
        if not is_lane(entry["id"]):
            own = engine_of(repo.gold(seen["commit"] if seen else None))
            row["arrival"] = {"kind": "line"}
            row["fingerprints_quoted"] = [
                {"token": t, "at_own_tree": _matches(t, own)} for t in tokens
            ]
            rows.append(row)
            continue
        merge, parents = seen["commit"], seen["parents"]
        tip = parents[1]
        base = repo.git("merge-base", parents[0], tip)
        nxt = next((i for i in ids[n + 1 :] if not is_lane(i)), None)
        g_base, g_tip = repo.gold(base), repo.gold(tip)
        if nxt is None:
            g_next = None
        else:
            g_next = repo.gold(arrival[nxt]["commit"] if nxt in arrival else None)
        row["arrival"] = {
            "kind": "lane",
            "lane": lane_name(repo.git("log", "-1", "--format=%s", merge)),
            "merge": merge,
            "base": base,
            "tip": tip,
            "next_line_entry": nxt,
        }
        row["engine_fingerprint"] = {
            "base": engine_of(g_base),
            "lane_tip": engine_of(g_tip),
            "next_line_entry": engine_of(g_next),
        }
        row["gold_moved"] = {
            "on_the_lane": moved(g_base, g_tip),
            "base_to_next_line_entry": moved(g_base, g_next),
        }
        row["fingerprints_quoted"] = [
            {
                "token": t,
                "at_base": _matches(t, engine_of(g_base)),
                "at_lane_tip": _matches(t, engine_of(g_tip)),
                "at_next_line_entry": _matches(t, engine_of(g_next)),
            }
            for t in tokens
        ]
        rows.append(row)

    hazards = [h for row in rows for h in hazards_for(row)]
    not_on_record = {
        i: parts for i, parts in changed.items() if tuple(parts) != CHANGED_ON_RECORD.get(i)
    }
    lanes = [r for r in rows if r["arrival"]["kind"] == "lane"]
    kinds = sorted({h["kind"] for h in hazards})
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_by": "scripts/decision_scope.py",
        "source": DECISIONS,
        "reads": [GOLD + " of the commits named", "git history of the first-parent line"],
        "counts": {
            "entries": len(rows),
            "line_entries": len(rows) - len(lanes),
            "lane_entries": len(lanes),
            "lane_entries_with_no_line_entry_after_them": sum(
                1 for r in lanes if r["arrival"]["next_line_entry"] is None
            ),
            "lane_entries_before_whose_next_line_entry_a_gold_hash_moved": sum(
                1 for r in lanes if any_moved(r["gold_moved"]["base_to_next_line_entry"])
            ),
            "lane_entries_whose_lane_manifest_moved_a_gold_hash": sum(
                1 for r in lanes if any_moved(r["gold_moved"]["on_the_lane"])
            ),
            "reading_hazards": len(hazards),
            "reading_hazards_by_kind": {
                k: sum(1 for h in hazards if h["kind"] == k) for k in kinds
            },
            "entries_changed_since_arrival": len(changed),
            "entries_changed_since_arrival_not_on_record": len(not_on_record),
        },
        "reading_hazards": hazards,
        "changed_since_arrival": changed,
        "changed_since_arrival_not_on_record": not_on_record,
        "entries": rows,
    }


# --------------------------------------------------------------------------- render


def _short(value: str | None, n: int = 7) -> str:
    return f"`{value[:n]}`" if value else "none"


def _families(delta: dict | None, kind: str = "gold_sha256") -> str:
    if delta is None:
        return "not read"
    per_split = {split: fams for split, fams in delta[kind].items() if fams}
    if not per_split:
        return "none"
    distinct = {tuple(f) for f in per_split.values()}
    if len(distinct) == 1 and len(per_split) == len(delta[kind]):
        return ", ".join(f"`{f}`" for f in next(iter(distinct))) + " (every split)"
    return "; ".join(
        f"{split}: " + ", ".join(f"`{f}`" for f in fams) for split, fams in per_split.items()
    )


def _hazard_line(h: dict, by_id: dict[str, dict]) -> str:
    row = by_id[h["id"]]
    arr, eng, gold = row["arrival"], row["engine_fingerprint"], row["gold_moved"]
    nxt = arr["next_line_entry"]
    if h["kind"] == HAZARD_TITLE_GOLD:
        said = f'title says "{h["phrase"]}"'
        fact = (
            f"true of the lane's own manifest; between the lane base {_short(arr['base'])} and "
            f"the tree of {nxt}, `gold_sha256` moved for "
            f"{_families(gold['base_to_next_line_entry'])}"
        )
    elif h["kind"] == HAZARD_TITLE_GOLD_LANE:
        said = f'title says "{h["phrase"]}"'
        fact = (
            f"the manifest of the lane tip {_short(arr['tip'])} differs from the lane base in "
            f"`gold_sha256` for {_families(gold['on_the_lane'])}"
        )
    else:
        tok = next(t for t in row["fingerprints_quoted"] if t["token"] == h["token"])
        said = f"quotes engine fingerprint `{h['token']}`"
        where = "the lane tip's" if tok["at_lane_tip"] else "of no tree read here"
        fact = (
            f"{where}; the tree of {nxt} has {_short(eng['next_line_entry'], 12)}, "
            f"the lane base has {_short(eng['base'], 12)}"
        )
    return f"| {h['id']} | `{arr['lane']}` | {said} | {fact} |"


def render(index: dict) -> str:
    c = index["counts"]
    by_id = {r["id"]: r for r in index["entries"]}
    lines = [
        "# Decision entries: which tree each was written on",
        "",
        "Generated by `scripts/decision_scope.py` (`make decision-scope`) from `DECISIONS.md`, "
        "the git history of the first-parent line and the `data/manifests/gold_hashes.json` of "
        "the commits named. Do not edit; `make decision-scope-check` and "
        "`tests/test_decision_scope.py` compare it with a rebuild. Decision entry: D146.",
        "",
        "## How to read an entry",
        "",
        "- A **line entry** was written on the line this branch is the head of. Its statements "
        "are about the tree of the commit that carries it.",
        "- A **lane entry** arrived by a merge. Its statements are about the lane: the tree of "
        'the lane tip, compared with the lane base. "No gold hash moves" and an engine '
        "fingerprint in such an entry are the lane's. They are not statements about the merged "
        "tree, and nothing in the entry is evidence about the head.",
        "- The **next line entry** is the first entry written on the line after the lane was "
        "merged, in practice the integration entry of that wave. The columns below say what "
        "moved between the lane base and that tree. What is true of the head is read from the "
        "committed manifests of the head, not from any entry.",
        "- The comparison reads committed manifests. It does not regenerate a split, so a "
        "manifest that a lane did not rebuild reads as no move on that lane.",
        "",
        "## Counts",
        "",
        f"- Entries: {c['entries']}; line entries {c['line_entries']}, lane entries "
        f"{c['lane_entries']}.",
        "- Lane entries between whose base and next line entry a `gold_sha256` moved: "
        f"{c['lane_entries_before_whose_next_line_entry_a_gold_hash_moved']}.",
        "- Lane entries whose own tip manifest differs from the base in a `gold_sha256`: "
        f"{c['lane_entries_whose_lane_manifest_moved_a_gold_hash']}.",
        f"- Lane entries with no line entry after them: "
        f"{c['lane_entries_with_no_line_entry_after_them']}.",
        f"- Reading hazards: {c['reading_hazards']}.",
        f"- Entries whose text is not the text of their arrival: "
        f"{c['entries_changed_since_arrival']}; not on record: "
        f"{c['entries_changed_since_arrival_not_on_record']}.",
        "",
        "## Reading hazards",
        "",
        "A hazard is a lane entry whose title or text, read as a statement about the "
        "integrated tree, is false of it. None is an error of the entry and none is corrected "
        "there.",
        "",
    ]
    if index["reading_hazards"]:
        lines += [
            "| Entry | Lane | What the entry says | What the trees say |",
            "|---|---|---|---|",
        ]
        lines += [_hazard_line(h, by_id) for h in index["reading_hazards"]]
    else:
        lines.append("None.")
    lines += ["", "## Entries changed after they arrived", ""]
    if index["changed_since_arrival"]:
        lines += [
            "Each of these differs from its text in the commit it arrived by. The list on "
            "record is `CHANGED_ON_RECORD` in the script; a difference that is not on it "
            "fails the check.",
            "",
            "| Entry | Differs in | On record |",
            "|---|---|---|",
        ]
        for i, parts in index["changed_since_arrival"].items():
            on_record = "no" if i in index["changed_since_arrival_not_on_record"] else "yes"
            lines.append(f"| {i} | {', '.join(parts)} | {on_record} |")
    else:
        lines.append("None.")
    lines += [
        "",
        "## Every entry",
        "",
        'Engine fingerprints are the first twelve hex digits of `engine.sha256`. "Moved" is '
        "`gold_sha256` by family; `inputs_sha256` and `items_sha256` are in the JSON.",
        "",
        "| Entry | Written on | Base | Tip | Merge | Next line entry | Engine: base, tip, next "
        "| Moved on the lane | Moved from base to next line entry | Title phrase on gold |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in index["entries"]:
        arr = r["arrival"]
        claims = "; ".join(f'"{cl["phrase"]}" ({cl["kind"]})' for cl in r["title_gold_claims"])
        if arr["kind"] == "line":
            lines.append(f"| {r['id']} | the line | | | | | | | | {claims} |")
            continue
        eng, gold = r["engine_fingerprint"], r["gold_moved"]
        lines.append(
            f"| {r['id']} | lane `{arr['lane']}` | {_short(arr['base'])} | {_short(arr['tip'])} "
            f"| {_short(arr['merge'])} | {arr['next_line_entry'] or 'none yet'} "
            f"| {_short(eng['base'], 12)}, {_short(eng['lane_tip'], 12)}, "
            f"{_short(eng['next_line_entry'], 12)} | {_families(gold['on_the_lane'])} "
            f"| {_families(gold['base_to_next_line_entry'])} | {claims} |"
        )
    return "\n".join(lines) + "\n"


def dumps(index: dict) -> str:
    return json.dumps(index, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


# --------------------------------------------------------------------------- check


def check(root: Path = ROOT) -> tuple[list[str], str]:
    """Problems found, and how far the check could go (`history` or `text_only`)."""
    root = Path(root)
    json_path, md_path = root / OUT_JSON, root / OUT_MD
    if not json_path.exists() or not md_path.exists():
        return [f"{OUT_JSON} or {OUT_MD} is missing; run make decision-scope"], "none"
    stored_text = json_path.read_text(encoding="utf-8")
    stored = json.loads(stored_text)
    problems = []
    if md_path.read_text(encoding="utf-8") != render(stored):
        problems.append(f"{OUT_MD} is not the rendering of {OUT_JSON}")
    try:
        index = build(root)
    except HistoryUnavailable:
        entries = parse_entries((root / DECISIONS).read_text(encoding="utf-8"))
        want = [text_fields(e) for e in entries]
        have = [
            {
                **{k: r[k] for k in ("id", "date", "title_sha256", "title_gold_claims")},
                "fingerprints_quoted": [t["token"] for t in r["fingerprints_quoted"]],
            }
            for r in stored["entries"]
        ]
        if want != have:
            problems.append(f"{OUT_JSON} does not list the entries of {DECISIONS} as they read")
        return problems, "text_only"
    if dumps(index) != stored_text:
        problems.append(f"{OUT_JSON} is not of this tree; run make decision-scope")
    for i, parts in index["changed_since_arrival_not_on_record"].items():
        problems.append(
            f"{i} differs from the text it arrived with ({', '.join(parts)}) and that is not "
            "on record in CHANGED_ON_RECORD"
        )
    return problems, "history"


def in_ci() -> bool:
    return os.environ.get("CI", "").lower() in ("1", "true") or bool(
        os.environ.get("GITHUB_ACTIONS")
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    if args.write:
        try:
            index = build(ROOT)
        except HistoryUnavailable as exc:
            print(f"decision-scope: not written, history unavailable ({exc})", file=sys.stderr)
            return 2
        (ROOT / OUT_JSON).write_text(dumps(index), encoding="utf-8")
        (ROOT / OUT_MD).write_text(render(index), encoding="utf-8")
        c = index["counts"]
        print(
            f"decision-scope: {c['entries']} entries, {c['lane_entries']} lane entries, "
            f"{c['reading_hazards']} reading hazards, "
            f"{c['entries_changed_since_arrival_not_on_record']} changed and not on record"
        )
        return 2 if index["changed_since_arrival_not_on_record"] else 0
    problems, depth = check(ROOT)
    for p in problems:
        print(f"decision-scope-check: {p}", file=sys.stderr)
    if depth == "text_only":
        print(
            "decision-scope-check: no git history here; entry list, title phrases and quoted "
            "fingerprints compared, arrivals and gold moves not recomputed",
            file=sys.stderr,
        )
        if in_ci():
            print("decision-scope-check: CI must check out full history", file=sys.stderr)
            return 2
    if problems:
        return 2
    print(f"decision-scope-check: current ({depth})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
