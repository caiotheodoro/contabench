"""The T1-Real collector parses the compendium layout, and the committed file matches its manifest."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "collect_ceclam_rulings", ROOT / "scripts" / "collect_ceclam_rulings.py"
)
collector = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(collector)

SAMPLE = """\
   COMPÊNDIO DE EMENTAS DO CENTRO DE CLASSIFICAÇÃO FISCAL DE MERCADORIAS (CECLAM)
                                             Atualizado até 29/08/2025
 Código                                                                 SC/SD
                                  Ementa
 SC/SD                                                                  Equipe

0000.00.00 Conjunto que não possui classificação única na NCM.          SC 98.114/2020
           Cada componente segue seu próprio regime.                       2ª Turma

9608.10.00 Caneta esferográfica, contendo banner publicitário.          SC 98.354/2019
                                                                           5ª Turma
9615.11.00 Conjunto formado por uma escova de cabelo e um pente,        SD 98.003/2021
           ambos de plástico, próprios para bebês.                         Comitê
"""


def test_parser_reads_code_ementa_ruling_and_panel() -> None:
    records, stats = collector.parse(SAMPLE)
    assert [(r["ncm"], r["kind"], r["number"], r["year"], r["panel"]) for r in records] == [
        ("0000.00.00", "SC", "98.114", 2020, "2ª Turma"),
        ("9608.10.00", "SC", "98.354", 2019, "5ª Turma"),
        ("9615.11.00", "SD", "98.003", 2021, "Comitê"),
    ]
    assert records[2]["lines"] == [
        "Conjunto formado por uma escova de cabelo e um pente,",
        "ambos de plástico, próprios para bebês.",
    ]
    assert not stats


def test_committed_rulings_match_manifest() -> None:
    manifest = json.loads((ROOT / "data" / "manifests" / "ceclam_rulings.json").read_text("utf-8"))
    path = ROOT / manifest["out"]
    assert hashlib.sha256(path.read_bytes()).hexdigest() == manifest["out_sha256"]
    rows = [json.loads(ln) for ln in path.read_text("utf-8").splitlines()]
    assert len(rows) == manifest["n_records"]
    assert (
        sum(r["contamination_tag"] == "post_cutoff_real" for r in rows)
        == manifest["n_post_cutoff_real"]
    )
    assert all(len(r["ncm_8"]) == 8 and r["ncm_8"].isdigit() and r["ementa"] for r in rows)
