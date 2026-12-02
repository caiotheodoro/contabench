#!/usr/bin/env python3
"""Build RFB's SQLite database from the pinned Flyway SQL and record what the build gave.

Writes `data/manifests/rfb_sqlite_manifest.json`: the pinned commit, the number of migrations,
tables and foreign-key issues, the row counts the README quotes, and whether the `cClassTrib`
snapshot exported from this build equals the committed `data/tables/rfb_cclasstrib_verified.json`
(every field except `source_db_sha256`, which is the hash of the database file and depends on
the SQLite library that wrote it).

    PYTHONPATH=src python scripts/rfb_sqlite_manifest.py            # write the manifest
    PYTHONPATH=src python scripts/rfb_sqlite_manifest.py --check    # rebuild and compare

Needs `external/rfb-calculators/calculadora-rtc-regime-regular` checked out at the commit in
`data/manifests/rfb_repos_manifest.json` (`scripts/pin_rfb_repos.sh`; not part of
`make validate`, which has no network). No model call. The committed snapshot is never written.
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from contabench.validators.rfb_sqlite_sync import (
    build_rfb_sqlite_from_flyway,
    export_verified_cclasstrib_snapshot,
)

ROOT = Path(__file__).resolve().parents[1]
REPO = "calculadora-rtc-regime-regular"
CHECKOUT = f"external/rfb-calculators/{REPO}"
REPOS_MANIFEST = "data/manifests/rfb_repos_manifest.json"
SNAPSHOT = "data/tables/rfb_cclasstrib_verified.json"
MANIFEST = "data/manifests/rfb_sqlite_manifest.json"
SCHEMA_VERSION = "2.0.0"
# Depends on the SQLite library, not on RFB's SQL: left out of the snapshot comparison.
LIBRARY_DEPENDENT_SNAPSHOT_FIELDS = ("source_db_sha256",)


class BuildError(Exception):
    pass


def _git(cwd: Path, *args: str) -> str:
    done = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if done.returncode != 0:
        raise BuildError(f"git {' '.join(args)} failed in {cwd}: {done.stderr.strip()}")
    return done.stdout.strip()


def build(root: Path = ROOT) -> dict[str, Any]:
    checkout = root / CHECKOUT
    if not (checkout / "flyway" / "sql").is_dir():
        raise BuildError(f"{CHECKOUT} is not checked out; run scripts/pin_rfb_repos.sh")
    pinned = json.loads((root / REPOS_MANIFEST).read_text(encoding="utf-8"))["repos"][REPO]
    head = _git(checkout, "rev-parse", "HEAD")
    if head != pinned["commit_sha"]:
        raise BuildError(f"{CHECKOUT} is at {head}, not the pinned {pinned['commit_sha']}")
    if _git(checkout, "status", "--porcelain", "--", "flyway"):
        raise BuildError(f"{CHECKOUT}/flyway differs from the pinned commit")
    names = sorted(
        (p.name for p in (checkout / "flyway/sql/manutencao").glob("V*.sql")),
        key=lambda name: int(re.match(r"V(\d+)__", name).group(1)),  # type: ignore[union-attr]
    )
    committed = json.loads((root / SNAPSHOT).read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(prefix="contabench-rfb-sqlite-") as tmp:
        db_info = build_rfb_sqlite_from_flyway(checkout, Path(tmp) / "rfb.db")
        export_verified_cclasstrib_snapshot(Path(tmp) / "rfb.db", Path(tmp) / "snapshot.json")
        rebuilt = json.loads((Path(tmp) / "snapshot.json").read_text(encoding="utf-8"))
    differing = sorted(
        key
        for key in set(committed) | set(rebuilt)
        if key not in LIBRARY_DEPENDENT_SNAPSHOT_FIELDS and committed.get(key) != rebuilt.get(key)
    )
    return {
        "schema_version": SCHEMA_VERSION,
        "written_by": "scripts/rfb_sqlite_manifest.py",
        "rfb_repo": pinned["url"],
        "rfb_commit_sha": head,
        "n_migrations": db_info["n_migrations"],
        "n_versioned_migrations": len(names),
        "baseline_migration": "B0001__sistema_tributario_completo.sql",
        "last_migration": names[-1],
        "n_tables": db_info["n_tables"],
        "fk_check_issues": db_info["fk_check_issues"],
        "official_table_counts": rebuilt["official_table_counts"],
        "n_cclasstrib": len(rebuilt["cclasstrib_ibscbs"]) + len(rebuilt["cclasstrib_is"]),
        "snapshot": {
            "path": SNAPSHOT,
            "fields_not_compared": list(LIBRARY_DEPENDENT_SNAPSHOT_FIELDS),
            "fields_that_differ_from_the_committed_file": differing,
            "equals_committed": not differing,
        },
        "database_file": {
            "note": (
                "The bytes of the database depend on the SQLite library, so its hash is a "
                "record of this build and is not compared by --check."
            ),
            "sqlite_version": sqlite3.sqlite_version,
            "sha256": db_info["sha256"],
            "size_bytes": db_info["size_bytes"],
            "committed_snapshot_source_db_sha256": committed["source_db_sha256"],
        },
    }


def render(manifest: dict[str, Any]) -> str:
    return json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"


def comparable(manifest: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in manifest.items() if key != "database_file"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="rebuild and compare; write nothing")
    args = parser.parse_args(argv)
    try:
        manifest = build(ROOT)
    except BuildError as exc:
        print(f"rfb-sqlite: {exc}", file=sys.stderr)
        return 1
    if not manifest["snapshot"]["equals_committed"]:
        print(
            f"rfb-sqlite: the snapshot built here differs from {SNAPSHOT} in "
            f"{manifest['snapshot']['fields_that_differ_from_the_committed_file']}",
            file=sys.stderr,
        )
        return 1
    path = ROOT / MANIFEST
    if args.check:
        committed = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        if comparable(committed) != comparable(manifest):
            print(f"rfb-sqlite: {MANIFEST} is stale; run without --check", file=sys.stderr)
            return 1
    else:
        path.write_text(render(manifest), encoding="utf-8")
    print(
        f"rfb-sqlite: {manifest['n_migrations']} migrations, {manifest['n_tables']} tables, "
        f"{manifest['fk_check_issues']} FK issues at {manifest['rfb_commit_sha'][:7]}; "
        "snapshot equals the committed file"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
