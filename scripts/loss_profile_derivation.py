#!/usr/bin/env python3
"""Where each coefficient of the loss profiles comes from: statute text, a series, or nowhere.

ISSUES.md issue 31 found that the only source of `c_under` and `c_over` is the `citation`
string of each profile in `src/contabench/eval/loss.py`. This script holds each coefficient to
what can be read from a committed source and says which ones cannot (DECISIONS.md D110).

    loss_profile_derivation.py fetch     network: fetch each Planalto page and the BCB series
                                         twice, write data/loss_evidence (pages without the F5
                                         element, as xz; the series as returned) and
                                         data/loss_evidence/sources.json. Not part of validate.
    loss_profile_derivation.py build     no network: read data/loss_evidence, the profiles of
                                         `contabench.eval.loss`, CONTRACTS.md section 4 and
                                         PRE-REGISTRATION.md H5; write
                                         data/manifests/loss_profile_derivation.json and
                                         docs/LOSS_PROFILES.md.
    loss_profile_derivation.py check     the same build compared with the committed files.

No profile value is changed by anything here. An excerpt is cut from the archived page by the
corpus builder's own functions and is never typed; a percentage counts as read from a statute
only if the wording that carries it is found in the excerpt. The pages are not part of
`data/statutes/corpus.json`, are shown to no model and are read by nothing under
`src/contabench`. Arithmetic is `Decimal` and `Fraction`; nothing passes through a float.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import lzma
import re
import sys
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "src"))
from statute_text import page_hashes, strip_f5, text_in_force  # noqa: E402

EVIDENCE = ROOT / "data" / "loss_evidence"
SOURCES_FILE = EVIDENCE / "sources.json"
MANIFEST = ROOT / "data" / "manifests" / "loss_profile_derivation.json"
DOC = ROOT / "docs" / "LOSS_PROFILES.md"
USER_AGENT = "Mozilla/5.0 (research client)"  # the one scripts/build_statute_corpus.py sends
BASE = "https://www.planalto.gov.br/ccivil_03/"
PAGES: dict[str, tuple[str, str]] = {
    "l9430": ("Lei 9.430/1996", BASE + "leis/l9430.htm"),
    "l9250": ("Lei 9.250/1995", BASE + "leis/l9250.htm"),
    "ctn": ("Lei 5.172/1966 (CTN)", BASE + "leis/l5172compilado.htm"),
}
SERIES_KEY = "bcb_sgs_4390"
SERIES_URL = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.4390/dados?formato=json"
SERIES_NAME = (
    "Banco Central do Brasil, SGS series 4390 (Selic accumulated in the month, % per month)"
)

# excerpt id -> (page, article, parts); parts None = the whole article.
LOCATORS: dict[str, tuple[str, str, list[str] | None]] = {
    "L9430_ART44": ("l9430", "44", None),
    "L9430_ART61": ("l9430", "61", ["caput", "§1", "§2", "§3"]),
    "L9430_ART5_P3": ("l9430", "5", ["§3"]),
    "L9430_ART74": ("l9430", "74", ["caput", "§1", "§2"]),
    "L9250_ART39_P4": ("l9250", "39", ["§4"]),
    "CTN_ART138": ("ctn", "138", ["caput", "pu"]),
    "CTN_ART165": ("ctn", "165", ["caput"]),
    "CTN_ART168": ("ctn", "168", ["caput"]),
}

# What is read from an excerpt. `value` is a decimal fraction of the tax, or null when the
# wording states a rule and no number. `wording` must be found in the excerpt or the build
# fails; it is matched after whitespace is collapsed, case kept.
FACTS: dict[str, dict] = {
    "ex_officio_fine": {
        "excerpt": "L9430_ART44",
        "value": "0.75",
        "wording": "I - de 75% (setenta e cinco por cento) sobre a totalidade ou diferença de "
        "imposto ou contribuição nos casos de falta de pagamento ou recolhimento, de falta de "
        "declaração e nos de declaração inexata",
        "says": "Art. 44, I: on an assessment made by the tax authority, a fine of 75% of the "
        "whole tax or of the difference.",
    },
    "ex_officio_fine_qualified": {
        "excerpt": "L9430_ART44",
        "value": "1.00",
        "wording": "100% (cem por cento) sobre a totalidade ou a diferença de imposto ou de "
        "contribuição objeto do lançamento de ofício",
        "says": "Art. 44, § 1, VI: the fine of item I becomes 100% in the cases of arts. 71 to "
        "73 of Lei 4.502/1964. No profile cites it.",
    },
    "ex_officio_fine_reductions": {
        "excerpt": "L9430_ART44",
        "value": None,
        "wording": "Aplicam-se às multas de que trata este artigo as reduções previstas no "
        "art. 6º da Lei nº 8.218, de 29 de agosto de 1991",
        "says": "Art. 44, § 3: the fines of the article are subject to the reductions of "
        "another law. That law is not archived here, so the reduced percentages are not "
        "evidenced in the tree. No profile applies a reduction.",
    },
    "late_fine_per_day": {
        "excerpt": "L9430_ART61",
        "value": "0.0033",
        "wording": "multa de mora, calculada à taxa de trinta e três centésimos por cento, "
        "por dia de atraso",
        "says": "Art. 61, caput: a late-payment fine of 0.33% per day of delay.",
    },
    "late_fine_ceiling": {
        "excerpt": "L9430_ART61",
        "value": "0.20",
        "wording": "O percentual de multa a ser aplicado fica limitado a vinte por cento",
        "says": "Art. 61, § 2: the late-payment fine is limited to 20%.",
    },
    "late_interest_rule": {
        "excerpt": "L9430_ART61",
        "value": None,
        "wording": "incidirão juros de mora calculados à taxa a que se refere o § 3º do art. "
        "5º, a partir do primeiro dia do mês subseqüente ao vencimento do prazo até o mês "
        "anterior ao do pagamento e de um por cento no mês de pagamento",
        "says": "Art. 61, § 3: interest at the rate of art. 5, § 3 from the month after the "
        "due date to the month before payment, and 1% in the month of payment.",
    },
    "late_interest_rate_is_selic": {
        "excerpt": "L9430_ART5_P3",
        "value": None,
        "wording": "taxa referencial do Sistema Especial de Liquidação e Custódia - SELIC, "
        "para títulos federais, acumulada mensalmente",
        "says": "Art. 5, § 3: the rate is the SELIC reference rate, accumulated monthly.",
    },
    "payment_month_interest": {
        "excerpt": "L9430_ART61",
        "value": "0.01",
        "wording": "e de um por cento no mês de pagamento",
        "says": "Art. 61, § 3: 1% for the month of payment.",
    },
    "spontaneous_disclosure": {
        "excerpt": "CTN_ART138",
        "value": None,
        "wording": "A responsabilidade é excluída",
        "says": "CTN art. 138: liability is excluded by spontaneous disclosure with payment of "
        "the tax and interest, before any procedure of the tax authority.",
    },
    "restitution_right": {
        "excerpt": "CTN_ART165",
        "value": None,
        "wording": "tem direito, independentemente de prévio protesto, à restituição total ou "
        "parcial do tributo",
        "says": "CTN art. 165: a tax paid in excess is to be returned, in whole or in part.",
    },
    "restitution_term_years": {
        "excerpt": "CTN_ART168",
        "value": "5",
        "wording": "O direito de pleitear a restituição extingue-se com o decurso do prazo de "
        "5 (cinco) anos",
        "says": "CTN art. 168: the right to claim it ends after five years.",
    },
    "restitution_interest": {
        "excerpt": "L9250_ART39_P4",
        "value": None,
        "wording": "a compensação ou restituição será acrescida de juros equivalentes à taxa "
        "referencial do Sistema Especial de Liquidação e de Custódia - SELIC",
        "says": "Lei 9.250/1995 art. 39, § 4: an amount offset or returned carries SELIC interest.",
    },
    "offset_of_credit": {
        "excerpt": "L9430_ART74",
        "value": None,
        "wording": "poderá utilizá-lo na compensação de débitos próprios",
        "says": "Art. 74: a credit that can be returned may be offset against the taxpayer's "
        "own debts by a declaration.",
    },
}
# Wording whose presence is reported and not required: it decides a reading of a profile.
OBSERVED: dict[str, dict] = {
    "spontaneous_disclosure_names_the_late_fine": {
        "excerpt": "CTN_ART138",
        "wording": "A responsabilidade é excluída, inclusive em relação à multa de mora, pela "
        "denúncia espontânea da infração",
        "says": "Whether the archived wording of CTN art. 138 excludes the late-payment fine "
        "by name.",
    },
}

SECONDARY = ("audit_strict_selic", "self_correction", "risk_adjusted", "symmetric_l1")
REACH_GLOBS = ("MEASUREMENT_CARD.json", "results/*.json", "data/manifests/*.json")
ONE = Decimal("1")


def _corpus_builder():
    spec = importlib.util.spec_from_file_location(
        "_lpd_build_statute_corpus", ROOT / "scripts" / "build_statute_corpus.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def digest(data: bytes) -> dict:
    return {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}


def render(obj: dict) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=1) + "\n"


def dec(value: Decimal | Fraction, places: int = 4) -> str:
    """A decimal string rounded half up; a `Fraction` is divided exactly first."""
    if isinstance(value, Fraction):
        value = Decimal(value.numerator) / Decimal(value.denominator)
    return str(value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP))


def short(value: Decimal) -> str:
    """A decimal string without trailing zeros beyond the second place."""
    text = format(value.normalize(), "f")
    whole, _, digits = text.partition(".")
    return f"{whole}.{digits.ljust(2, '0')}"


def frac(value: Fraction) -> str:
    return f"{value.numerator}/{value.denominator}"


# --- fetch ---------------------------------------------------------------------------------


def _get(url: str) -> bytes:
    req = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(req, timeout=60.0) as resp:  # noqa: S310 - fixed https URLs
        return resp.read()


def fetch() -> None:
    """Two requests per source. A Planalto page is kept without its F5 element; the raw fetch
    is not kept, and its SHA-256 is recorded only as the hash of something not reproducible."""
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    (EVIDENCE / "planalto").mkdir(exist_ok=True)
    started = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    pages = {}
    for key, (name, url) in PAGES.items():
        fetches = [_get(url) for _ in range(2)]
        hashes = [page_hashes(raw) for raw in fetches]
        stripped, blocks = strip_f5(fetches[0])
        if hashes[0]["token_stripped"] != hashes[1]["token_stripped"]:
            raise SystemExit(f"{key}: two fetches differ after the token is removed")
        if re.search(rb"f5_cspm|f5_p:", stripped):
            raise SystemExit(f"{key}: an F5 trace is left after stripping")
        packed = lzma.compress(stripped, format=lzma.FORMAT_XZ, preset=9 | lzma.PRESET_EXTREME)
        path = EVIDENCE / "planalto" / f"{key}.htm.xz"
        path.write_bytes(packed)
        pages[key] = {
            "name": name,
            "url": url,
            "path": path.relative_to(ROOT).as_posix(),
            "xz": digest(packed),
            "page": hashes[0]["token_stripped"],
            "text_in_force": hashes[0]["text_in_force"],
            "f5_blocks_removed": len(blocks),
            "raw_sha256_of_each_fetch": [h["raw"]["sha256"] for h in hashes],
            "fetches_equal_without_the_token": True,
        }
    series = [_get(SERIES_URL) for _ in range(2)]
    if series[0] != series[1]:
        raise SystemExit("the two fetches of the series differ")
    json.loads(series[0])
    path = EVIDENCE / f"{SERIES_KEY}.json"
    path.write_bytes(series[0])
    record = {
        "what": (
            "What scripts/loss_profile_derivation.py fetch received: three Planalto pages "
            "and one series of the Banco Central do Brasil, each requested twice. A page is "
            "committed without its F5 element (the bytes hashed as `page`), compressed as xz; "
            "the raw fetch is not kept. The series is committed as returned. These files are "
            "evidence for docs/LOSS_PROFILES.md only: they are not part of "
            "data/statutes/corpus.json and nothing under src/contabench reads them."
        ),
        "fetched_utc": started,
        "python": sys.version.split()[0],
        "pages": pages,
        "series": {
            "name": SERIES_NAME,
            "url": SERIES_URL,
            "path": path.relative_to(ROOT).as_posix(),
            "file": digest(series[0]),
            "fetches_equal": True,
        },
    }
    SOURCES_FILE.write_text(render(record), encoding="utf-8")
    print(f"wrote {SOURCES_FILE.relative_to(ROOT)} and {len(pages)} pages")


def retext() -> None:
    """After a change to scripts/statute_text.py: `text_in_force` of each page row of the fetch
    record computed again from the committed page. The page is held to the `xz` and `page`
    hashes of its row first; no other field changes and nothing is fetched."""
    record = json.loads(SOURCES_FILE.read_text(encoding="utf-8"))
    moved = []
    for key, row in record["pages"].items():
        packed = (ROOT / row["path"]).read_bytes()
        if digest(packed) != row["xz"]:
            raise SystemExit(f"{row['path']}: not the file the fetch record names")
        page = lzma.decompress(packed, format=lzma.FORMAT_XZ)
        if digest(page) != row["page"]:
            raise SystemExit(f"{row['path']}: decompresses to another page")
        text = page_hashes(page)["text_in_force"]
        if text != row["text_in_force"]:
            moved.append(key)
            row["text_in_force"] = text
    SOURCES_FILE.write_text(render(record), encoding="utf-8")
    print(f"wrote {SOURCES_FILE.relative_to(ROOT)}; text_in_force moved for {moved}")


# --- evidence ------------------------------------------------------------------------------


def load_sources() -> tuple[dict, dict[str, str], list[tuple[int, int, Decimal]]]:
    """The fetch record, the text in force of each page and the series as (year, month, %).

    Every committed file is held to the hash the record carries before it is read."""
    record = json.loads(SOURCES_FILE.read_text(encoding="utf-8"))
    texts = {}
    for key, row in record["pages"].items():
        packed = (ROOT / row["path"]).read_bytes()
        if digest(packed) != row["xz"]:
            raise SystemExit(f"{row['path']}: not the file the fetch record names")
        page = lzma.decompress(packed, format=lzma.FORMAT_XZ)
        if digest(page) != row["page"]:
            raise SystemExit(f"{row['path']}: decompresses to another page")
        text = text_in_force(page)
        if hashlib.sha256(text.encode("utf-8")).hexdigest() != row["text_in_force"]["sha256"]:
            raise SystemExit(f"{key}: the text in force is not the recorded one")
        texts[key] = text
    raw = (ROOT / record["series"]["path"]).read_bytes()
    if digest(raw) != record["series"]["file"]:
        raise SystemExit("the series file is not the one the fetch record names")
    series = []
    for row in json.loads(raw):
        _day, month, year = row["data"].split("/")
        series.append((int(year), int(month), Decimal(row["valor"])))
    if series != sorted(series) or len({(y, m) for y, m, _ in series}) != len(series):
        raise SystemExit("the series is not one row per month in order")
    return record, texts, series


def build_excerpts(texts: dict[str, str]) -> dict[str, dict]:
    builder = _corpus_builder()
    out = {}
    for name, (page, art, parts) in LOCATORS.items():
        body = builder.article_body(texts[page], page, art)
        locator = f"{PAGES[page][0]}, art. {art}"
        if parts is not None:
            got = builder.parts_of(body)
            absent = [p for p in parts if p not in {label for label, _ in got}]
            if absent:
                raise SystemExit(f"{name}: parts not found {absent}")
            body = "\n".join(text for label, text in got if label in parts)
            locator += " (" + ", ".join(parts) + ")"
        out[name] = {
            "source": page,
            "locator": locator,
            "text": body,
            "sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
        }
    return out


def _has(excerpt: dict, wording: str) -> bool:
    return " ".join(wording.split()) in " ".join(excerpt["text"].split())


def build_facts(excerpts: dict[str, dict]) -> tuple[dict, dict]:
    facts = {}
    for name, fact in FACTS.items():
        if not _has(excerpts[fact["excerpt"]], fact["wording"]):
            raise SystemExit(f"{name}: wording not found in {fact['excerpt']}")
        facts[name] = {**fact, "found_in_excerpt": True}
    observed = {
        name: {**row, "found_in_excerpt": _has(excerpts[row["excerpt"]], row["wording"])}
        for name, row in OBSERVED.items()
    }
    return facts, observed


# --- SELIC ---------------------------------------------------------------------------------


def interest(by_month: dict[int, Decimal], due: int, paid: int) -> Decimal:
    """Art. 61, § 3 as a fraction of the tax: the monthly rates of the months after the month
    it fell due and before the month it is paid, added, plus 1% for the month of payment."""
    months = range(due + 1, paid)
    return sum((by_month[m] for m in months), Decimal(0)) / 100 + Decimal("0.01")


def build_selic(record: dict, series: list[tuple[int, int, Decimal]], registered: Decimal) -> dict:
    fetched = datetime.strptime(record["fetched_utc"], "%Y-%m-%dT%H:%M:%SZ")
    cut = fetched.year * 12 + fetched.month - 1  # the month of the fetch is not complete
    by_month = {y * 12 + m - 1: v for y, m, v in series if y * 12 + m - 1 < cut}
    last = max(by_month)
    first_due = 1997 * 12  # art. 61 applies to events from January 1997

    def label(index: int) -> str:
        return f"{index // 12:04d}-{index % 12 + 1:02d}"

    def window(paid: int, horizon: int) -> dict:
        return {
            "paid": label(paid),
            "due": label(paid - horizon),
            "interest": str(interest(by_month, paid - horizon, paid)),
        }

    horizon = 24
    windows = [window(paid, horizon) for paid in range(first_due + horizon, last + 1)]
    values = [Decimal(w["interest"]) for w in windows]
    at_least = [w for w in windows if Decimal(w["interest"]) >= registered]
    by_year = {}
    for year in sorted({w["paid"][:4] for w in windows})[-3:]:
        rows = [Decimal(w["interest"]) for w in windows if w["paid"].startswith(year)]
        by_year[year] = {"n": len(rows), "min": str(min(rows)), "max": str(max(rows))}
    latest = windows[-1]
    return {
        "series": SERIES_NAME,
        "rule": (
            "Lei 9.430/1996 art. 61, § 3 (excerpt L9430_ART61): the monthly rates of the "
            "months after the month the tax fell due and before the month it is paid are "
            "added, and 1% is added for the month of payment. Paid 24 months after it fell "
            "due, that is 23 monthly rates and 1%."
        ),
        "not_checked": (
            "That the table the Receita Federal applies equals this series month by month; "
            "and any month after the last complete one. The engine dates run to 2033, for "
            "which no rate exists."
        ),
        "first_month": label(min(by_month)),
        "last_complete_month": label(last),
        "month_of_the_fetch_left_out": label(cut),
        "horizon_months": horizon,
        "registered_interest": str(registered),
        "registered_interest_as_mean_monthly_rate_pct": dec(
            (registered - Decimal("0.01")) * 100 / (horizon - 1)
        ),
        "windows": {
            "n": len(windows),
            "first_paid": windows[0]["paid"],
            "last_paid": latest["paid"],
            "min": min(windows, key=lambda w: Decimal(w["interest"])),
            "max": max(windows, key=lambda w: Decimal(w["interest"])),
            "n_at_or_above_registered": len(at_least),
            "last_at_or_above_registered": at_least[-1] if at_least else None,
            "n_below_registered": len(values) - len(at_least),
            "by_year_of_payment_last_three": by_year,
        },
        "latest_window": latest,
        "registered_minus_latest": str(registered - Decimal(latest["interest"])),
        "paid_in_last_complete_month_by_horizon": {
            str(h): window(last, h)["interest"] for h in (12, 24, 36, 60)
        },
    }


# --- profiles ------------------------------------------------------------------------------


def contract_table() -> dict[str, dict[str, str]]:
    text = (ROOT / "CONTRACTS.md").read_text(encoding="utf-8")
    section = text.split("## 4. Statutory Asymmetric Fiscal Loss Profiles")[1].split("\n## ")[0]
    rows = {}
    for line in section.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        m = re.match(r"`(\w+)`", cells[0]) if cells else None
        if m and len(cells) == 6:
            c_under, c_over, c_fixed, gamma, quantile = (c.strip("`") for c in cells[1:])
            rows[m.group(1)] = {
                "c_under": c_under,
                "c_over": c_over,
                "c_fixed": c_fixed,
                "gamma": gamma,
                "newsvendor_quantile": quantile,
            }
    return rows


def h5_gammas() -> list[str]:
    text = (ROOT / "PRE-REGISTRATION.md").read_text(encoding="utf-8")
    line = next(ln for ln in text.splitlines() if ln.startswith("- **H5 "))
    m = re.search(r"\\\{([0-9., ]+)\\\}", line)
    if m is None:
        raise SystemExit("PRE-REGISTRATION.md: the set of asymmetries of H5 was not found")
    return [v.strip() for v in m.group(1).split(",")]


def build_profiles(facts: dict, observed: dict, selic: dict) -> dict:
    from contabench.eval.loss import FISCAL_PROFILES

    table = contract_table()
    fine = Decimal(facts["ex_officio_fine"]["value"])
    late = Decimal(facts["late_fine_ceiling"]["value"])
    strict = FISCAL_PROFILES["audit_strict"]
    with_interest = FISCAL_PROFILES["audit_strict_selic"]
    risk = FISCAL_PROFILES["risk_adjusted"]
    held = with_interest.c_under - strict.c_under  # the interest the registered values imply
    m = re.search(r"p_audit=([0-9.]+)", risk.citation)
    if m is None:
        raise SystemExit("the citation of risk_adjusted names no audit probability")
    p_audit = Decimal(m.group(1))

    principal = {
        "amount": "1.00",
        "basis": "convention",
        "what": "The tax not declared, counted as lost. It is owed whatever the answer; "
        "counting it is a choice of this benchmark, and no statute sets it.",
    }
    statute_fine = {
        "amount": str(fine),
        "basis": "statute",
        "fact": "ex_officio_fine",
        "what": "Fine on an assessment by the tax authority.",
    }
    interest_term = {
        "amount": str(held),
        "basis": "convention",
        "what": "Interest for 24 months. The rule is statute (late_interest_rule); the "
        "amount is not: it depends on the months, the tree names none, and no 24-month "
        "window of the archived series paid since "
        + (selic["windows"]["last_at_or_above_registered"] or {"paid": "the series began"})["paid"]
        + " reaches it.",
    }
    never = {
        "amount": "1.00",
        "basis": "convention",
        "what": "The whole excess counted as lost. The statute gives a right to have it "
        "returned or offset with interest for five years (restitution_right, "
        "restitution_term_years, restitution_interest, offset_of_credit); the coefficient "
        "is the case in which that right is never used.",
    }
    friction = {
        "amount": "0.35",
        "basis": "no_source",
        "what": "Called a recovery friction by the citation. No statute, series or committed "
        "file gives the figure.",
    }
    terms: dict[str, dict] = {
        "audit_strict": {
            "c_under": [principal, statute_fine],
            "c_over": [never],
            "assumed": [
                "every underpayment is assessed (the citation's p_audit=1.0)",
                "no reduction of art. 44, § 3 is applied (ex_officio_fine_reductions)",
                "no interest",
            ],
        },
        "audit_strict_selic": {
            "c_under": [principal, statute_fine, interest_term],
            "c_over": [never],
            "assumed": [
                "every underpayment is assessed",
                "interest is charged on the tax and not on the fine",
                "the same interest whatever the date of the item, 2025 to 2033",
            ],
        },
        "self_correction": {
            "c_under": [
                principal,
                {
                    "amount": str(late),
                    "basis": "statute",
                    "fact": "late_fine_ceiling",
                    "what": "The ceiling of the late-payment fine. It is art. 61, § 2 of Lei "
                    "9.430/1996 and not art. 44.",
                },
            ],
            "c_over": [friction],
            "assumed": [
                "the delay reaches the ceiling (late_fine_days_to_ceiling)",
                "no interest, although art. 61, § 3 charges it on the same debt",
                "the late-payment fine is owed on a correction made before any procedure; "
                "the archived CTN art. 138 is read against this "
                "(spontaneous_disclosure_names_the_late_fine)",
            ],
        },
        "risk_adjusted": {
            "c_under": [
                {
                    "amount": str(risk.c_under),
                    "basis": "no_source",
                    "what": "Not the product its citation names; see readings.",
                }
            ],
            "c_over": [friction],
            "assumed": ["an audit probability of " + str(p_audit) + ", which cites nothing"],
        },
        "symmetric_l1": {
            "c_under": [{"amount": "1.00", "basis": "definition", "what": "Absolute error."}],
            "c_over": [{"amount": "1.00", "basis": "definition", "what": "Absolute error."}],
            "assumed": [],
        },
    }
    status = {
        "audit_strict": "fine_from_statute_rest_convention",
        "audit_strict_selic": "fine_from_statute_interest_and_rest_convention",
        "self_correction": "fine_from_statute_other_than_art_44_rest_unsourced",
        "risk_adjusted": "not_derived",
        "symmetric_l1": "definition",
    }
    profiles = {}
    for name, profile in FISCAL_PROFILES.items():
        gamma = Fraction(profile.c_under) / Fraction(profile.c_over)
        quantile = Fraction(profile.c_under) / Fraction(profile.c_under + profile.c_over)
        under = sum((Decimal(t["amount"]) for t in terms[name]["c_under"]), Decimal(0))
        over = sum((Decimal(t["amount"]) for t in terms[name]["c_over"]), Decimal(0))
        row = table.get(name)
        if row is None:
            raise SystemExit(f"CONTRACTS.md section 4 has no row for {name}")
        net = Fraction(profile.c_under) - 1
        profiles[name] = {
            "citation": profile.citation,
            "c_under": str(profile.c_under),
            "c_over": str(profile.c_over),
            "c_fixed": str(profile.c_fixed),
            "gamma": {"exact": frac(gamma), "rounded": dec(gamma, 2)},
            "newsvendor_quantile": {"exact": frac(quantile), "rounded": dec(quantile, 4)},
            "contract_row": row,
            "contract_row_agrees": row
            == {
                "c_under": str(profile.c_under),
                "c_over": str(profile.c_over),
                "c_fixed": str(profile.c_fixed),
                "gamma": dec(gamma, 2),
                "newsvendor_quantile": dec(quantile, 4),
            },
            "status": status[name],
            "c_under_terms": terms[name]["c_under"],
            "c_under_terms_sum": str(under),
            "c_under_terms_sum_is_registered": under == profile.c_under,
            "c_over_terms": terms[name]["c_over"],
            "c_over_terms_sum_is_registered": over == profile.c_over,
            "assumed": terms[name]["assumed"],
            "without_the_principal": {
                "c_under": dec(net, 2),
                "gamma": dec(net / Fraction(profile.c_over), 2),
                "asymmetry_keeps_its_direction": (net > Fraction(profile.c_over))
                == (Fraction(profile.c_under) > Fraction(profile.c_over)),
            },
        }

    total = ONE + fine + held
    candidates = [
        (
            "probability_times_tax_fine_interest",
            "p * (1 + fine + interest)",
            p_audit * total,
            "The product the citation names: the amount of audit_strict_selic, owed with the "
            "audit probability.",
        ),
        (
            "probability_times_tax_fine",
            "p * (1 + fine)",
            p_audit * (ONE + fine),
            "The same without interest.",
        ),
        (
            "probability_times_fine_interest",
            "p * (fine + interest)",
            p_audit * (fine + held),
            "The same without the principal.",
        ),
        (
            "probability_plus_interest",
            "p + interest",
            p_audit + held,
            "The citation string read as a sum. It adds a probability to a rate.",
        ),
        (
            "probability_times_tax_qualified_fine",
            "p * (1 + qualified fine)",
            p_audit * (ONE + Decimal(facts["ex_officio_fine_qualified"]["value"])),
            "The 100% fine of art. 44, § 1, VI and no interest. The citation names neither.",
        ),
        (
            "overpayment_rate_times_audit_strict",
            "c_over * (1 + fine)",
            risk.c_over * (ONE + fine),
            "audit_strict scaled by this profile's own c_over.",
        ),
    ]
    readings = [
        {
            "reading": name,
            "expression": expr,
            "value": short(value),
            "is_registered": value == risk.c_under,
            "what": what,
        }
        for name, expr, value, what in candidates
    ]
    product = p_audit * total
    moved_gamma = Fraction(product) / Fraction(risk.c_over)
    moved_q = Fraction(product) / Fraction(product + risk.c_over)

    def order(values: dict[str, Fraction]) -> list[str]:
        return sorted(values, key=lambda k: (values[k], k))

    gammas = {n: Fraction(p.c_under) / Fraction(p.c_over) for n, p in FISCAL_PROFILES.items()}
    listed = h5_gammas()
    by_rounded = {dec(g, 2): n for n, g in gammas.items()}
    return {
        "profiles": profiles,
        "late_fine_days_to_ceiling": int(
            -(-Fraction(late) // Fraction(Decimal(facts["late_fine_per_day"]["value"])))
        ),
        "interest_the_registered_values_imply": str(held),
        "risk_adjusted": {
            "audit_probability_in_citation": str(p_audit),
            "audit_probability_source": None,
            "registered_c_under": str(risk.c_under),
            "product_named_by_citation": short(product),
            "registered_minus_product": short(risk.c_under - product),
            "registered_is_the_product": risk.c_under == product,
            "readings": readings,
            "readings_that_give_the_registered_value": [
                r["reading"] for r in readings if r["is_registered"]
            ],
            "if_moved_to_the_product": {
                "c_under": short(product),
                "gamma": {"exact": frac(moved_gamma), "rounded": dec(moved_gamma, 2)},
                "newsvendor_quantile": {"exact": frac(moved_q), "rounded": dec(moved_q, 4)},
                "under_side_of_every_loss_multiplied_by": frac(
                    Fraction(product) / Fraction(risk.c_under)
                ),
                "profiles_by_gamma_now": order(gammas),
                "profiles_by_gamma_then": order({**gammas, "risk_adjusted": moved_gamma}),
            },
        },
        "h5": {
            "asymmetries_listed": listed,
            "profiles_listed": [by_rounded.get(v) for v in listed],
            "profiles_left_out": sorted(set(gammas) - {by_rounded.get(v) for v in listed}),
        },
    }


def build_reach() -> dict:
    """Committed result and manifest files that carry the name of a secondary profile."""
    files = sorted({p for pattern in REACH_GLOBS for p in ROOT.glob(pattern) if p != MANIFEST})
    out: dict[str, list[str]] = {name: [] for name in SECONDARY}
    for path in files:
        text = path.read_text(encoding="utf-8")
        for name in SECONDARY:
            if f'"{name}"' in text:
                out[name].append(path.relative_to(ROOT).as_posix())
    card = json.loads((ROOT / "MEASUREMENT_CARD.json").read_text(encoding="utf-8"))
    return {
        "searched": list(REACH_GLOBS),
        "files_naming_the_profile": out,
        "measurement_card_profiles_defined": card.get("profiles_defined"),
        "measurement_card_carries_a_figure_under_a_secondary_profile": any(
            f'"{name}"' in json.dumps({k: v for k, v in card.items() if k != "profiles_defined"})
            for name in SECONDARY
        ),
    }


def build() -> dict:
    from contabench.eval.loss import FISCAL_PROFILES

    record, texts, series = load_sources()
    excerpts = build_excerpts(texts)
    facts, observed = build_facts(excerpts)
    held = FISCAL_PROFILES["audit_strict_selic"].c_under - FISCAL_PROFILES["audit_strict"].c_under
    selic = build_selic(record, series, held)
    derived = build_profiles(facts, observed, selic)
    return {
        "what": (
            "Each coefficient of the loss profiles of src/contabench/eval/loss.py held to "
            "what a committed source gives: a percentage found in an archived statute "
            "excerpt, the archived SELIC series, a convention, or nothing. Written by "
            "scripts/loss_profile_derivation.py build (DECISIONS.md D110, ISSUES.md issue "
            "31). No profile value was changed. Not a legal opinion: no professional has "
            "read it."
        ),
        "calls_no_model": True,
        "builds_no_test_frozen_item": True,
        "sources": {
            "fetched_utc": record["fetched_utc"],
            "record": SOURCES_FILE.relative_to(ROOT).as_posix(),
            "pages": {
                key: {k: row[k] for k in ("name", "url", "path", "page", "text_in_force")}
                for key, row in record["pages"].items()
            },
            "series": record["series"],
            "limits": (
                "One day's fetch, each source requested twice. The pages are the compiled "
                "text Planalto served on that day; a later amendment is not in them, and "
                "which wording was in force on an item's date is not established here."
            ),
        },
        "excerpts": excerpts,
        "facts": facts,
        "observed": observed,
        "selic_24_months": selic,
        **derived,
        "reach": build_reach(),
    }


# --- document ------------------------------------------------------------------------------


def document(m: dict) -> str:
    p = m["profiles"]
    ra = m["risk_adjusted"]
    s = m["selic_24_months"]
    w = s["windows"]
    moved = ra["if_moved_to_the_product"]
    names = m["reach"]["files_naming_the_profile"]

    def carriers(profile: str) -> str:
        files = [f for f in names[profile] if f != "MEASUREMENT_CARD.json"]
        if not files:
            return "No committed figure."
        return "The `" + profile + "` figures of " + ", ".join(f"`{f}`" for f in files) + "."

    late_named = m["observed"]["spontaneous_disclosure_names_the_late_fine"]["found_in_excerpt"]
    lines = [
        "# Loss profiles: what each coefficient rests on",
        "",
        "Generated by `scripts/loss_profile_derivation.py build` from "
        "`data/manifests/loss_profile_derivation.json`; do not edit by hand. "
        "`tests/test_loss_profile_derivation.py` fails when it is stale. "
        "It answers `ISSUES.md` issue 31 (`DECISIONS.md` D110).",
        "",
        "No profile value was changed. This is not a legal opinion and no professional has "
        "read it. The statute pages were fetched once, on "
        f"{m['sources']['fetched_utc'][:10]}, and are the compiled text Planalto served that "
        "day; which wording was in force on an item's date is not established here.",
        "",
        "## Profiles",
        "",
        "| Profile | `c_under` | Terms of `c_under` | `c_over` | Basis of `c_over` | Status |",
        "|---|---:|---|---:|---|---|",
    ]
    for name, row in p.items():
        under = " + ".join(f"{t['amount']} ({t['basis']})" for t in row["c_under_terms"])
        over = ", ".join(t["basis"] for t in row["c_over_terms"])
        lines.append(
            f"| `{name}` | `{row['c_under']}` | {under} | `{row['c_over']}` | {over} | "
            f"`{row['status']}` |"
        )
    lines += [
        "",
        "`statute`: the percentage is found in an archived excerpt. `convention`: a choice "
        "of this benchmark that a statute bounds or describes and does not set. "
        "`no_source`: nothing committed gives the figure. `definition`: absolute error.",
        "",
        "The asymmetry and the newsvendor quantile of every row of `CONTRACTS.md` §4 are the "
        "exact ratios rounded half up: "
        + ", ".join(
            f"`{n}` {r['gamma']['exact']} and {r['newsvendor_quantile']['exact']}"
            for n, r in p.items()
        )
        + ". "
        + (
            "Every row of the contract agrees."
            if all(r["contract_row_agrees"] for r in p.values())
            else "A row of the contract does not agree: "
            + ", ".join(n for n, r in p.items() if not r["contract_row_agrees"])
            + "."
        ),
        "",
        "## What the statute text gives",
        "",
        "| Fact | Value | Excerpt | Reading |",
        "|---|---:|---|---|",
    ]
    for name, fact in m["facts"].items():
        value = fact["value"] if fact["value"] is not None else "rule"
        locator = m["excerpts"][fact["excerpt"]]["locator"]
        lines.append(f"| `{name}` | {value} | {locator} | {fact['says']} |")
    lines += [
        "",
        "Each row is wording found in the excerpt named, cut from the archived page by the "
        "corpus builder's functions. The excerpts and their hashes are in the manifest. The "
        "pages are not part of `data/statutes/corpus.json` and no model is shown them.",
        "",
        "## Findings",
        "",
        f"**1. `audit_strict` (primary).** `{p['audit_strict']['c_under']}` is the tax plus "
        f"the {m['facts']['ex_officio_fine']['value']} of art. 44, I. The fine is statute. "
        "Three things are conventions: that every underpayment is assessed, that the "
        "reductions art. 44, § 3 refers to are not applied, and that the tax itself is "
        "counted as lost. On the last one: the tax is owed whatever the answer, so the "
        f"amount an underpayment adds is the fine, `{p['audit_strict']['without_the_principal']['c_under']}` "
        f"per real, against `{p['audit_strict']['c_over']}` for an overpayment; read that "
        f"way the asymmetry would be {p['audit_strict']['without_the_principal']['gamma']} "
        "and would "
        + (
            "keep"
            if p["audit_strict"]["without_the_principal"]["asymmetry_keeps_its_direction"]
            else "change"
        )
        + " its direction. The registered reading prices the amount assessed, not the "
        "amount added; the contract now says so.",
        "",
        f"**2. `audit_strict_selic`.** The registered values imply interest of "
        f"`{s['registered_interest']}` of the tax for 24 months, a mean of "
        f"{s['registered_interest_as_mean_monthly_rate_pct']}% a month. Under art. 61, § 3 "
        f"and the archived series ({s['first_month']} to {s['last_complete_month']}), a debt "
        f"paid 24 months after it fell due carried between {w['min']['interest']} (paid "
        f"{w['min']['paid']}) and {w['max']['interest']} (paid {w['max']['paid']}) over "
        f"{w['n']} windows; {w['n_at_or_above_registered']} of them reach the registered "
        "figure"
        + (
            f", the last paid {w['last_at_or_above_registered']['paid']}"
            if w["last_at_or_above_registered"]
            else ""
        )
        + f". The latest window (paid {s['latest_window']['paid']}) gives "
        f"{s['latest_window']['interest']}, so the registered figure is "
        f"{s['registered_minus_latest']} above it. By year of payment: "
        + "; ".join(
            f"{year} {row['min']} to {row['max']}"
            for year, row in w["by_year_of_payment_last_three"].items()
        )
        + ". The figure is therefore a round convention above every recent window, not a "
        "derived amount, and for item dates after the series ends no rate exists. It also "
        "charges interest on the tax only. Not checked: that the Receita Federal's table "
        "equals this series.",
        "",
        f"**3. `self_correction`.** The {m['facts']['late_fine_ceiling']['value']} is the "
        "ceiling of the late-payment fine of art. 61, § 2, not a fine of art. 44; at "
        f"{m['facts']['late_fine_per_day']['value']} a day it is reached on day "
        f"{m['late_fine_days_to_ceiling']}. A debt that late also carries the interest of "
        "art. 61, § 3, which the profile leaves out. The archived CTN art. 138 "
        + (
            'excludes liability "inclusive em relação à multa de mora" on a spontaneous '
            "disclosure made before any procedure, with the tax and interest paid. Read "
            "against the profile, a self-correction of that kind would owe the tax and "
            "interest and no late-payment fine. The page marks that wording as given by a "
            "2026 complementary law; from which date it applies is not established here."
            if late_named
            else "does not name the late-payment fine."
        ),
        "",
        f"**4. `risk_adjusted`.** The citation names an audit probability of "
        f"{ra['audit_probability_in_citation']} and 24 months of SELIC. That product is "
        f"`{ra['product_named_by_citation']}`; the registered value is "
        f"`{ra['registered_c_under']}` ({ra['registered_minus_product']}). The probability "
        "cites nothing. Readings tried:",
        "",
        "| Reading | Expression | Value | Registered value? |",
        "|---|---|---:|---|",
    ]
    for r in ra["readings"]:
        lines.append(
            f"| {r['what']} | `{r['expression']}` | {r['value']} | "
            f"{'yes' if r['is_registered'] else 'no'} |"
        )
    lines += [
        "",
        "The registered value is not the product the citation names. "
        + (
            f"{len(ra['readings_that_give_the_registered_value'])} of the readings give it, "
            "and the citation states neither as its arithmetic."
            if ra["readings_that_give_the_registered_value"]
            else "None of the readings gives it."
        )
        + f" Moving it to the product would give an asymmetry of {moved['gamma']['rounded']} "
        f"and a quantile of {moved['newsvendor_quantile']['rounded']}, multiply the "
        f"underpayment side of every loss under this profile by "
        f"{moved['under_side_of_every_loss_multiplied_by']}, and change the order of the "
        "profiles by asymmetry from "
        + " < ".join(moved["profiles_by_gamma_now"])
        + " to "
        + " < ".join(moved["profiles_by_gamma_then"])
        + ".",
        "",
        "**5. `c_over`.** No statute sets a cost of paying too much. The archived text gives "
        "a right to have the excess returned (CTN art. 165) or offset (Lei 9.430/1996 art. "
        "74) with SELIC interest (Lei 9.250/1995 art. 39, § 4) for "
        f"{m['facts']['restitution_term_years']['value']} years (CTN art. 168). `1.00` is "
        "the case in which the right is never used, an upper bound. `0.35` is called a "
        "recovery friction and has no source of any kind.",
        "",
        "**6. H5.** The draft lists the asymmetries "
        + ", ".join(m["h5"]["asymmetries_listed"])
        + ", which are "
        + ", ".join(f"`{n}`" for n in m["h5"]["profiles_listed"])
        + "; left out: "
        + ", ".join(f"`{n}`" for n in m["h5"]["profiles_left_out"])
        + ".",
        "",
        "**7. Reach.** Files under "
        + ", ".join(f"`{g}`" for g in m["reach"]["searched"])
        + " that name a secondary profile: "
        + "; ".join(
            f"`{n}` " + (", ".join(f"`{f}`" for f in fs) if fs else "none")
            for n, fs in m["reach"]["files_naming_the_profile"].items()
        )
        + ". The card "
        + (
            "carries a figure under one of them."
            if m["reach"]["measurement_card_carries_a_figure_under_a_secondary_profile"]
            else "lists them as defined and carries no figure under any of them."
        )
        + " The figures in the result files are of the floor arms."
        " The model-arm pilot is withdrawn (D043), so no committed model figure exists "
        "under any profile.",
        "",
        "## What is the operator's to decide",
        "",
        "Nothing below was decided. Each choice that changes a value in "
        "`src/contabench/eval/loss.py` moves the engine fingerprint and needs `make "
        "manifests`, `scripts/recollection.py amend`, `make recollection-plan`, a new row in "
        "`CONTRACTS.md` §4 and a dated entry; one that changes an asymmetry H5 lists is an "
        "edit of `PRE-REGISTRATION.md` and must come before the tag. No gold hash moves "
        "under any of them: a profile prices answers and enters no item.",
        "",
        "| Question | Keep | Change | What the change moves |",
        "|---|---|---|---|",
        f"| `risk_adjusted` `c_under` | `{ra['registered_c_under']}`, with a citation that "
        "calls it a convention and names no product | "
        f"`{ra['product_named_by_citation']}`, the product | The row of §4 (asymmetry "
        f"{moved['gamma']['rounded']}, quantile {moved['newsvendor_quantile']['rounded']}); "
        "`tests/test_wave3_residual_audit.py`, which pins both figures; the order of the "
        f"profiles by asymmetry. {carriers('risk_adjusted')} |",
        f"| The interest of `audit_strict_selic` | `{s['registered_interest']}`, called a "
        "convention | A dated window of the series, named in the contract | `c_under`, the "
        f"asymmetry {p['audit_strict_selic']['gamma']['rounded']} that H5 lists, and "
        f"`risk_adjusted` if it stays a product of it. {carriers('audit_strict_selic')} |",
        f"| `self_correction` `c_under` | `{p['self_correction']['c_under']}`, cited to art. "
        "61, § 2 | The tax and interest without the fine, if CTN art. 138 as archived is "
        "taken to apply; or the fine and the interest together | `c_under`, the asymmetry "
        f"{p['self_correction']['gamma']['rounded']} that H5 lists. "
        f"{carriers('self_correction')} |",
        "| `c_over` `0.35` | As a convention with no source, said so | A sourced figure, or "
        "`1.00` | The asymmetries of `self_correction` and `risk_adjusted`. "
        f"{carriers('self_correction')} |",
        "| The principal in `c_under` | Counted, as registered | Not counted | Every profile "
        "and the asymmetry of the primary endpoint, with every committed `audit_strict` "
        "figure. |",
        "| `risk_adjusted` in H5 | Left out, said so in the draft | Listed | The set of "
        "asymmetries of H5. |",
        "",
        "To reverse D110 itself: see its reversal clause. Its only change of behaviour is "
        "that a transaction value of zero or less is refused.",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("command", choices=("fetch", "retext", "build", "check"))
    args = parser.parse_args()
    if args.command == "fetch":
        fetch()
        return
    if args.command == "retext":
        retext()
        return
    manifest = build()
    wanted = {MANIFEST: render(manifest), DOC: document(manifest)}
    if args.command == "build":
        for path, text in wanted.items():
            path.write_text(text, encoding="utf-8")
            print(f"wrote {path.relative_to(ROOT)}")
        return
    stale = [
        path.relative_to(ROOT).as_posix()
        for path, text in wanted.items()
        if not path.exists() or path.read_text(encoding="utf-8") != text
    ]
    if stale:
        raise SystemExit("stale: " + ", ".join(stale) + " (make loss-profile-derivation)")
    print("loss-profile-derivation: the manifest and the document are what the tree gives")


if __name__ == "__main__":
    main()
