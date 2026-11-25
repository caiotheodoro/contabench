"""Build and sync official RFB MIT SQLite tables directly from Receita Federal's Flyway SQL."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from pathlib import Path
from typing import Any


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def build_rfb_sqlite_from_flyway(
    regular_repo_root: Path,
    out_db_path: Path,
) -> dict[str, Any]:
    """Execute RFB's official Flyway SQLite migrations (beforeMigrate + B0001 + V* + afterMigrate)."""
    sql_root = regular_repo_root / "flyway" / "sql"
    if not sql_root.exists():
        raise FileNotFoundError(f"RFB flyway SQL dir not found at {sql_root}")

    out_db_path.parent.mkdir(parents=True, exist_ok=True)
    if out_db_path.exists():
        out_db_path.unlink()

    conn = sqlite3.connect(out_db_path)
    conn.executescript((sql_root / "criacao" / "beforeMigrate.sql").read_text(encoding="utf-8"))
    baseline = sql_root / "criacao" / "B0001__sistema_tributario_completo.sql"
    migrations = sorted(
        (sql_root / "manutencao").glob("V*.sql"),
        key=lambda p: int(re.match(r"V(\d+)__", p.name).group(1)),  # type: ignore[union-attr]
    )
    for sql_file in [baseline, *migrations, sql_root / "criacao" / "afterMigrate.sql"]:
        conn.execute("PRAGMA foreign_keys = OFF;")
        conn.executescript(sql_file.read_text(encoding="utf-8"))
    conn.execute("PRAGMA foreign_keys = ON;")
    fk_issues = conn.execute("PRAGMA foreign_key_check;").fetchall()
    conn.commit()
    n_tables = conn.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table'").fetchone()[0]
    conn.close()

    return {
        "db_path": str(out_db_path),
        "n_migrations": len(migrations) + 1,
        "n_tables": n_tables,
        "fk_check_issues": len(fk_issues),
        "size_bytes": out_db_path.stat().st_size,
        "sha256": _sha256_file(out_db_path),
    }


def export_verified_cclasstrib_snapshot(
    db_path: Path,
    out_json: Path,
) -> dict[str, Any]:
    """Export all 202 official RFB cClassTrib + CST-IBS/CBS + reduction + legal citation rows."""
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    rows = conn.execute(
        """
        SELECT
            c.CLTR_CD,
            s.SITR_CD,
            s.SITR_DESCRICAO,
            c.CLTR_DESCRICAO,
            c.CLTR_INICIO_VIGENCIA,
            c.CLTR_FIM_VIGENCIA,
            (SELECT MAX(p.PERE_VALOR)
             FROM PERCENTUAL_REDUCAO p
             WHERE p.PERE_CLTR_ID = c.CLTR_ID AND p.PERE_FIM_VIGENCIA IS NULL) AS max_red_pct,
            (SELECT GROUP_CONCAT(f.FDLG_REFERENCIA_NORMATIVA, '; ')
             FROM FUNDAMENTACAO_CLASSIFICACAO fc
             JOIN FUNDAMENTACAO_LEGAL f ON f.FDLG_ID = fc.FDCL_FDLG_ID
             WHERE fc.FDCL_CLTR_ID = c.CLTR_ID) AS legal_refs,
            EXISTS(
                SELECT 1 FROM TRIBUTO_SITUACAO_TRIBUTARIA ts
                WHERE ts.TRST_SITR_ID = s.SITR_ID AND ts.TRST_TBTO_ID = 1
            ) AS is_seletivo
        FROM CLASSIFICACAO_TRIBUTARIA c
        JOIN SITUACAO_TRIBUTARIA s ON s.SITR_ID = c.CLTR_SITR_ID
        ORDER BY c.CLTR_CD, is_seletivo
        """
    ).fetchall()

    ref_rates = conn.execute(
        """
        SELECT t.TBTO_SIGLA, a.ALRE_VALOR, a.ALRE_INICIO_VIGENCIA, a.ALRE_FIM_VIGENCIA
        FROM ALIQUOTA_REFERENCIA a
        JOIN TRIBUTO t ON t.TBTO_ID = a.ALRE_TBTO_ID
        ORDER BY a.ALRE_ID
        """
    ).fetchall()

    counts = {
        tbl: conn.execute(f'SELECT COUNT(*) FROM "{tbl}"').fetchone()[0]
        for tbl in (
            "NCM",
            "NCM_APLICAVEL",
            "EXCECAO_NCM_APLICAVEL",
            "NBS",
            "CLASSIF_NBS_INDOP_LC",
            "LISTA_SERVICOS_LC_116",
            "MUNICIPIO",
            "CLASSIFICACAO_TRIBUTARIA",
            "SITUACAO_TRIBUTARIA",
            "FUNDAMENTACAO_LEGAL",
            "ATIVIDADE_SIMPLES_NACIONAL",
        )
    }
    conn.close()

    ibscbs_map: dict[str, dict[str, Any]] = {}
    is_map: dict[str, dict[str, Any]] = {}
    for r in rows:
        entry = {
            "cst": r[1],
            "cst_desc": r[2],
            "descricao": r[3],
            "valid_from": r[4],
            "valid_to": r[5],
            "max_reduction_pct": r[6],
            "legal_refs": r[7],
        }
        if r[8]:
            is_map[r[0]] = entry
        else:
            ibscbs_map[r[0]] = entry

    snapshot = {
        "source_db_sha256": _sha256_file(db_path),
        "official_table_counts": counts,
        "aliquota_referencia": [
            {"tributo": r[0], "valor_pct": r[1], "valid_from": r[2], "valid_to": r[3]}
            for r in ref_rates
        ],
        "cclasstrib_ibscbs": ibscbs_map,
        "cclasstrib_is": is_map,
    }
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(snapshot, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {
        "n_total_rows": len(rows),
        "n_ibscbs": len(ibscbs_map),
        "n_is": len(is_map),
        "out_json": str(out_json),
        "counts": counts,
    }


def inspect_rfb_sqlite_databases(
    rfb_root: Path, out_manifest: Path | None = None
) -> dict[str, Any]:
    """Locate SQLite databases in cloned RFB calculator repos and summarize schemas/row counts."""
    if not rfb_root.exists():
        return {"found": False, "rfb_root": str(rfb_root), "databases": []}

    db_files = sorted(
        list(rfb_root.rglob("*.db"))
        + list(rfb_root.rglob("*.sqlite"))
        + list(rfb_root.rglob("*.sqlite3"))
    )
    dbs: list[dict[str, Any]] = []
    for db_path in db_files:
        tables: dict[str, dict[str, Any]] = {}
        try:
            conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
            cur = conn.cursor()
            table_names = [
                row[0]
                for row in cur.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
                ).fetchall()
            ]
            for tname in table_names:
                cols = [r[1] for r in cur.execute(f'PRAGMA table_info("{tname}")').fetchall()]
                cnt = cur.execute(f'SELECT COUNT(*) FROM "{tname}"').fetchone()[0]
                tables[tname] = {"rows": cnt, "columns": cols}
            conn.close()
        except sqlite3.Error as exc:
            tables["_error"] = {"message": str(exc)}
        dbs.append(
            {
                "path": str(db_path.relative_to(rfb_root)),
                "size_bytes": db_path.stat().st_size,
                "sha256": _sha256_file(db_path),
                "tables": tables,
            }
        )

    summary = {
        "found": len(dbs) > 0,
        "rfb_root": str(rfb_root),
        "n_databases": len(dbs),
        "databases": dbs,
    }
    if out_manifest is not None:
        out_manifest.parent.mkdir(parents=True, exist_ok=True)
        out_manifest.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary
