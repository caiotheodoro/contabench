# Two engine pairs of the legal audit: decision packages for the operator

`ISSUES.md` issue 32 and `docs/STATUTE_LEGAL_AUDIT.md` leave findings L2 and L3 to the operator.
This packet states each pair, the committed wording on it, what the engine does today, the
policies it could take, what each policy returns, and what choosing each one costs and how it is
undone. It decides neither (`DECISIONS.md` D128). It is an engineer's reading of committed text,
not a professional review (`ISSUES.md` issue 1), and it does not say what the law charges.

Every figure is below the generated marker and comes from
`data/manifests/selective_pair_decision_packages.json`, which
`scripts/selective_pair_decision_packages.py` builds (`make selective-pair-packages`) and
`tests/test_selective_pair_decision_packages.py` rebuilds. No model is called, no `test_frozen`
item is built and nothing is fetched. The engine was not changed for this packet: every policy
other than the tree's is made of calls of the tree's `evaluate_transition` on changed facts, or
of a refusal put in front of it, so no tax arithmetic is written a second time. Every wording
quoted is read from a page under `data/planalto_archive/`; none is typed.

## What is asked

**Package L2, IPI kept for a Zona Franca good that also has an Imposto Seletivo rate.** With
`is_zfm_protected_ipi` true, an IPI rate and a selective category, the engine refuses the
operation while ICMS is charged on it and charges both taxes when no ICMS is. The line of ADCT
art. 126 named `ipi_not_cumulative_with_is` below is printed in every T6 and T7 statute context.
The operator is asked which policy of the L2 tables the engine takes.

**Package L3, an export in the extraction category.** The export branch returns zero for every
tax before the category is read. The Constitution, in the wording EC 132 gave it, has both lines
below named `is_not_on_exports` and `is_on_extraction_whatever_destination`; neither is in the
corpus, and the non-incidence the complementary law would have written for exports is vetoed
(`lc214_export_non_incidence_vetoed`). The operator is asked which policy of the L3 tables the
engine takes.

The two packages are independent: any policy of one goes with any policy of the other.

## How to read the tables

- `tree` is listed first. Choosing it changes no file but the decision entry, and the entry
  then has to say on which reading the behaviour stands, because the audit recorded it as going
  beyond a committed wording.
- `out_of_scope` returns what `tree` returns. The difference is a declared convention in
  `CONTRACTS.md` section 3: the pair is not a case of the benchmark and what the engine returns
  for it is not gold. It touches no engine file.
- `refuse_pair`, `is_only`, `ipi_only` and `charge_on_sale_value` edit
  `src/contabench/rules/transition.py`. Each therefore moves the engine fingerprint and
  invalidates the RFB receipt (`AGENTS.md` rule 11), whatever it does to gold.
- "component check" is `transition_component_violations` run on the answer a policy returns: a
  policy under which it fails needs that check and the contract wording behind it changed too.
- The derived variants are not items. They say how much money would sit between two readings if
  a generator emitted the pair at the rates the tree already uses; they say nothing about a model.

## What the wording settles and what it does not

Stated as what the committed text says, not as what the law charges.

- **L2.** The text says IPI does not apply cumulatively with the Imposto Seletivo. It does not
  say which of the two yields on a good that would bear both, nor whether "cumulatively" is
  about one operation or about the chain; the line `is_same_taxable_event_as_other_taxes`
  allows the Imposto Seletivo the taxable event of another tax. `is_only` and `ipi_only` are the
  two ways of charging one tax, and no committed line chooses between them. The block
  `LC214_ART441` lists goods the Zona Franca regime leaves out; whether a selective category of
  the schedule falls under one of its items is a classification this packet does not make, and
  no item carries an NCM beside the flag.
- **L3.** One line takes exports out of the tax and another says that on extraction it is
  charged whatever the destination. The complementary law puts the taxable event at the
  extraction, names the extractor as taxpayer and a reference value as base
  (`taxable_event_is_the_extraction`, `taxpayer_is_the_extractor`, `base_is_a_reference_value`).
  The engine models a sale, charges the category on the sale value at home and has no reference
  value among its facts. So `charge_on_sale_value` is a stand-in, not the statutory base, and
  `tree` is defensible only as "the tax was due earlier, at the extraction, and is not part of
  this operation", which the engine's own treatment of the same sale at home does not follow.
- **Both.** No generator emits either pair on any split, and the category `mineral_extraction`
  is emitted by none at all (see Reach). Whatever is chosen moves no committed gold value.

## What choosing costs, and how it is undone

| choice | files it touches | fingerprint, receipt, gold | reversal |
|---|---|---|---|
| `tree` (either package) | `DECISIONS.md`, `ISSUES.md` | none | withdraw the entry; issue 32 reopens for the pair |
| `out_of_scope` (either package) | `DECISIONS.md`, `CONTRACTS.md` section 3, `ISSUES.md`; the reach tests of this packet stay as the guard | none | remove the bullet under a new entry; a generator that later emits the pair fails the guard first |
| `refuse_pair` (either package) | `rules/transition.py`, the tests and the audit block named in the manifest | fingerprint and RFB receipt move; no gold value moves on `dev` or `val_cal` | revert the commit, then the receipt path and `make manifests` again |
| `is_only` or `ipi_only` (L2) | as `refuse_pair`, and the refusal while ICMS is charged goes away | as `refuse_pair`; needs a cited text that says which tax yields, and the corpus has none | as `refuse_pair` |
| `charge_on_sale_value` (L3) | as `refuse_pair`, plus the corpus builder (new excerpts, raw caches needed), the component check, the contract wording on exports and the T7 null-flip wording | as `refuse_pair`, and every statute-arm prompt that prints the new excerpts changes | as `refuse_pair`, plus the corpus and its manifests rebuilt |

The needs of each option are listed in full in the manifest (`/options`). An option that edits
the engine also needs the L2 or L3 block of `scripts/statute_legal_audit.py` and the tests that
pin today's behaviour (`tests/test_selective_pair_decision_packages.py`,
`tests/test_is_in_icms_base.py`) updated in the same change; they fail until then, by design.

## How the operator records a choice

A dated `DECISIONS.md` entry that names, for each package, one policy id of the tables below,
the reading it rests on and its reversal clause. Until that entry exists the gate
`issue-32-legal-scope` of `data/closure/closure_spec.json` stays open for L2 and L3. L4 of the
same gate is not part of this packet. Nothing here may be read as that entry.

## Limits

- One engineer's reading; no tax professional has seen either pair.
- The archive is the compiled Planalto page as fetched; the veto message and any regulation of
  the Imposto Seletivo are not in the tree and were not read.
- The schedule's rates are provisional inputs (`AGENTS.md` rule 5), so every amount below is
  conditional on them.
- Facts a model extracts for Arm 3 reach the engine as written; the reach statement covers
  generators, not model output.
- The RFB calculator was not run on either pair; the fuzz vectors set neither the flag nor an
  export (see Reach), so the receipt is no evidence on them.

## Measurements

<!-- BEGIN GENERATED: selective-pair-packages -->

### The wording, as the archive has it

Each line is read from the page named; `corpus` says whether an excerpt of `data/statutes/corpus.json` prints it, and so whether a statute-arm prompt can show it.

- **ipi_not_cumulative_with_is** (`ADCT_ART126`, `data/planalto_archive/corpus/ec132.htm.xz`; corpus: `LC214_2027_CBS_FULL_PIS_EXTINCT`)
  > b) não incidirá de forma cumulativa com o imposto previsto no art. 153, VIII, da Constituição Federal.
- **ipi_zero_except_zfm** (`ADCT_ART126`, `data/planalto_archive/corpus/ec132.htm.xz`; corpus: `LC214_2027_CBS_FULL_PIS_EXTINCT`)
  > a) terá suas alíquotas reduzidas a zero, exceto em relação aos produtos que tenham industrialização incentivada na Zona Franca de Manaus, conforme critérios estabelecidos em lei complementar; e
- **is_same_taxable_event_as_other_taxes** (`CF_ART153_PAR6`, `data/planalto_archive/corpus/ec132.htm.xz`; corpus: not in the corpus)
  > V - poderá ter o mesmo fato gerador e base de cálculo de outros tributos;
- **is_not_on_exports** (`CF_ART153_PAR6`, `data/planalto_archive/corpus/ec132.htm.xz`; corpus: not in the corpus)
  > I - não incidirá sobre as exportações nem sobre as operações com energia elétrica e com telecomunicações;
- **is_on_extraction_whatever_destination** (`CF_ART153_PAR6`, `data/planalto_archive/corpus/ec132.htm.xz`; corpus: not in the corpus)
  > VII - na extração, o imposto será cobrado independentemente da destinação, caso em que a alíquota máxima corresponderá a 1% (um por cento) do valor de mercado do produto.
- **lc214_export_non_incidence_vetoed** (`LC214_ART413`, `data/planalto_archive/corpus/lc214.htm.xz`; corpus: not in the corpus)
  > I - (VETADO);
- **taxable_event_is_the_extraction** (`LC214_ART412`, `data/planalto_archive/corpus/lc214.htm.xz`; corpus: not in the corpus)
  > V - da extração de bem mineral;
- **base_is_a_reference_value** (`LC214_ART414`, `data/planalto_archive/corpus/lc214.htm.xz`; corpus: `LC214_ART409_IMPOSTO_SELETIVO`)
  > b) extração de bem mineral; ou
- **ceiling_for_extracted_minerals** (`LC214_ART422`, `data/planalto_archive/corpus/lc214.htm.xz`; corpus: `LC214_ART409_IMPOSTO_SELETIVO`)
  > § 2º As alíquotas do Imposto Seletivo respeitarão o percentual máximo de 0,25% (vinte e cinco centésimos por cento), nas operações com bens minerais extraídos. (Redação dada pela Lei Complementar nº 227, de 2026)
- **taxpayer_is_the_extractor** (`LC214_ART424`, `data/planalto_archive/corpus/lc214.htm.xz`; corpus: not in the corpus)
  > IV - o produtor-extrativista que realiza a extração; ou
- **trading_company_supply** (`LC214_ART426`, `data/planalto_archive/corpus/lc214.htm.xz`; corpus: not in the corpus)
  > Art. 426. O Imposto Seletivo não incide no fornecimento de bens com o fim específico de exportação a empresa comercial exportadora que atenda ao disposto no caput e nos §§ 1º e 2º do art. 82 desta Lei Complementar.
- **zfm_regime_leaves_out** (`LC214_ART441`, `data/planalto_archive/corpus/lc214.htm.xz`; corpus: not in the corpus)
  > Art. 441. Não estão contemplados pelo regime favorecido da Zona Franca de Manaus:
- **zfm_positive_ipi_rate** (`LC214_ART455`, `data/planalto_archive/corpus/lc214.htm.xz`; corpus: not in the corpus)
  > § 2º Aplicam-se as condições previstas no inciso II do caput e suas alíneas para os produtos industrializados na Zona Franca de Manaus que possuam alíquota positiva de IPI.

Blocks read, with the lines of each that a corpus excerpt prints:

| block | about | lines | printed in the corpus |
|---|---|---|---|
| `CF_ART153_PAR6` | L2, L3 | 8 | 0 |
| `ADCT_ART126` | L2 | 8 | 8 |
| `ADCT_ART92B` | L2 | 10 | 0 |
| `LC214_ART412` | L3 | 9 | 0 |
| `LC214_ART413` | L3 | 4 | 0 |
| `LC214_ART414` | L3 | 13 | 10 |
| `LC214_ART422` | L3 | 15 | 15 |
| `LC214_ART424` | L3 | 6 | 0 |
| `LC214_ART426` | L3 | 1 | 0 |
| `LC214_ART441` | L2 | 7 | 1 |
| `LC214_ART454` | L2 | 8 | 0 |
| `LC214_ART455` | L2 | 9 | 0 |

The full text of every block is in the manifest (`/evidence/blocks`).

### L2: what each policy returns

A good with `is_zfm_protected_ipi` true, IPI at `0.0975` and each of the 5 categories of the official schedule that carry a rate, at mid-year of every year from 2025 to 2033, with ICMS at each of `0.18` and `0.00` (90 cells per policy). A cell names the outcome every category gives.

ICMS `0.18`:

| policy | 2025 | 2026 | 2027 | 2028 | 2029 | 2030 | 2031 | 2032 | 2033 |
|---|---|---|---|---|---|---|---|---|---|
| `tree` | ipi only | ipi only | refused | refused | refused | refused | refused | refused | ipi and is charged |
| `out_of_scope` | ipi only | ipi only | refused | refused | refused | refused | refused | refused | ipi and is charged |
| `refuse_pair` | ipi only | ipi only | refused | refused | refused | refused | refused | refused | refused |
| `is_only` | ipi only | ipi only | is only | is only | is only | is only | is only | is only | is only |
| `ipi_only` | ipi only | ipi only | ipi only | ipi only | ipi only | ipi only | ipi only | ipi only | ipi only |

ICMS `0.00`:

| policy | 2025 | 2026 | 2027 | 2028 | 2029 | 2030 | 2031 | 2032 | 2033 |
|---|---|---|---|---|---|---|---|---|---|
| `tree` | ipi only | ipi only | ipi and is charged | ipi and is charged | ipi and is charged | ipi and is charged | ipi and is charged | ipi and is charged | ipi and is charged |
| `out_of_scope` | ipi only | ipi only | ipi and is charged | ipi and is charged | ipi and is charged | ipi and is charged | ipi and is charged | ipi and is charged | ipi and is charged |
| `refuse_pair` | ipi only | ipi only | refused | refused | refused | refused | refused | refused | refused |
| `is_only` | ipi only | ipi only | is only | is only | is only | is only | is only | is only | is only |
| `ipi_only` | ipi only | ipi only | ipi only | ipi only | ipi only | ipi only | ipi only | ipi only | ipi only |

Example `2030_icms_charged`: `sugary_beverage`, net price `1000.00`, ICMS `0.18`, as of `2030-06-15`.

| policy | legacy_icms_iss | legacy_ipi | is | cbs_cash | ibs_cash | net_cash_payable | total_invoice | component check |
|---|---|---|---|---|---|---|---|---|
| `tree` | refused | refused | refused | refused | refused | refused | refused | - |
| `out_of_scope` | refused | refused | refused | refused | refused | refused | refused | - |
| `refuse_pair` | refused | refused | refused | refused | refused | refused | refused | - |
| `is_only` | 176.64 | 0.00 | 50.00 | 92.40 | 37.17 | 356.21 | 1356.21 | holds |
| `ipi_only` | 168.22 | 113.90 | 0.00 | 88.00 | 35.40 | 405.52 | 1405.52 | holds |

Example `2030_no_icms`: `sugary_beverage`, net price `1000.00`, ICMS `0.00`, as of `2030-06-15`.

| policy | legacy_icms_iss | legacy_ipi | is | cbs_cash | ibs_cash | net_cash_payable | total_invoice | component check |
|---|---|---|---|---|---|---|---|---|
| `tree` | 0.00 | 97.50 | 50.00 | 92.40 | 37.17 | 277.07 | 1277.07 | holds |
| `out_of_scope` | 0.00 | 97.50 | 50.00 | 92.40 | 37.17 | 277.07 | 1277.07 | holds |
| `refuse_pair` | refused | refused | refused | refused | refused | refused | refused | - |
| `is_only` | 0.00 | 0.00 | 50.00 | 92.40 | 37.17 | 179.57 | 1179.57 | holds |
| `ipi_only` | 0.00 | 97.50 | 0.00 | 88.00 | 35.40 | 220.90 | 1220.90 | holds |

Example `2033`: `sugary_beverage`, net price `1000.00`, ICMS `0.18`, as of `2033-06-15`.

| policy | legacy_icms_iss | legacy_ipi | is | cbs_cash | ibs_cash | net_cash_payable | total_invoice | component check |
|---|---|---|---|---|---|---|---|---|
| `tree` | 0.00 | 97.50 | 50.00 | 92.40 | 185.85 | 425.75 | 1425.75 | holds |
| `out_of_scope` | 0.00 | 97.50 | 50.00 | 92.40 | 185.85 | 425.75 | 1425.75 | holds |
| `refuse_pair` | refused | refused | refused | refused | refused | refused | refused | - |
| `is_only` | 0.00 | 0.00 | 50.00 | 92.40 | 185.85 | 328.25 | 1328.25 | holds |
| `ipi_only` | 0.00 | 97.50 | 0.00 | 88.00 | 177.00 | 362.50 | 1362.50 | holds |

### L3: what each policy returns

An exported good in `mineral_extraction`: the Imposto Seletivo of the export, by year.

| policy | 2025 | 2026 | 2027 | 2028 | 2029 | 2030 | 2031 | 2032 | 2033 |
|---|---|---|---|---|---|---|---|---|---|
| `tree` | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| `out_of_scope` | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| `refuse_pair` | 0.00 | 0.00 | refused | refused | refused | refused | refused | refused | refused |
| `charge_on_sale_value` | 0.00 | 0.00 | 2.50 | 2.50 | 2.50 | 2.50 | 2.50 | 2.50 | 2.50 |

Example, as of `2030-06-15`, net price `1000.00`:

| policy | legacy_icms_iss | legacy_ipi | is | cbs_cash | ibs_cash | net_cash_payable | total_invoice | component check |
|---|---|---|---|---|---|---|---|---|
| `tree` | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 1000.00 | holds |
| `out_of_scope` | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 1000.00 | holds |
| `refuse_pair` | refused | refused | refused | refused | refused | refused | refused | - |
| `charge_on_sale_value` | 0.00 | 0.00 | 2.50 | 0.00 | 0.00 | 2.50 | 1002.50 | fails |
| `the same sale not exported (tree)` | 168.64 | 0.00 | 2.50 | 88.22 | 35.49 | 294.85 | 1294.85 | holds |

The official schedule charges `0.0025` on the category. The line of LC 214/2025 art. 422 quoted above names that percentage as a ceiling: `true`.

Exports in the other categories, same date (`status:is_brl`); no policy of L3 touches them:

| category | `tree` | `out_of_scope` | `refuse_pair` | `charge_on_sale_value` |
|---|---|---|---|---|
| `sugary_beverage` | priced:0.00 | priced:0.00 | priced:0.00 | priced:0.00 |
| `alcoholic_beverage` | priced:0.00 | priced:0.00 | priced:0.00 | priced:0.00 |
| `tobacco` | priced:0.00 | priced:0.00 | priced:0.00 | priced:0.00 |
| `polluting_vehicle` | priced:0.00 | priced:0.00 | priced:0.00 | priced:0.00 |

### Reach: who can hand the engine either pair

Dict literals under `src/contabench` that set a fact of the pairs, as written (this holds for every split, `test_frozen` included, and builds no item):

| file | line | is_zfm_protected_ipi | is_export | selective_tax_category |
|---|---|---|---|---|
| `src/contabench/generators/suite.py` | 365 | `absent` | `absent` | `prof.selective_tax_category` |
| `src/contabench/generators/suite.py` | 499 | `absent` | `absent` | `prof.selective_tax_category` |
| `src/contabench/generators/suite.py` | 962 | `False` | `False` | `rng.choice(['none', 'none', 'sugary_beverage', 'alcoholic_beverage'])` |
| `src/contabench/generators/suite.py` | 1044 | `False` | `is_export` | `'none'` |
| `src/contabench/validators/rfb_diff_fuzz.py` | 86 | `False` | `False` | `'none'` |
| `src/contabench/validators/rfb_diff_fuzz.py` | 260 | `absent` | `absent` | `'none'` |
| `src/contabench/validators/rfb_diff_fuzz.py` | 276 | `absent` | `absent` | `prof.selective_tax_category` |
| `src/contabench/validators/rfb_diff_fuzz.py` | 296 | `absent` | `absent` | `is_cat` |

- `is_zfm_protected_ipi` is `False` or absent in every one: `true`.
- `is_export` can be true only where the category is `'none'`: `true`.
- Files that hold the literal `mineral_extraction`: `src/contabench/schema.py` (1).
- NCM profiles by selective category: `alcoholic_beverage` 1, `none` 12, `polluting_vehicle` 1, `sugary_beverage` 1, `tobacco` 1.
- Not covered: facts a model extracts for Arm 3 (`harness/api_runner.py::apply_rule_api`) go to the engine as written; a refusal there is the status `rule_api_error` and the answer is scored as empty.

Items of the two splits that are built here:

| count | `dev` | `val_cal` |
|---|---|---|
| items | 910 | 910 |
| transition_items | 410 | 410 |
| l2_pair | 0 | 0 |
| l3_pair | 0 | 0 |
| zfm_flag_true | 0 | 0 |
| export_with_any_selective_category | 0 | 0 |
| category_mineral_extraction | 0 | 0 |
| t2_exports_whose_ncm_profile_has_a_selective_category | 1 | 3 |

Gold answers of T6 and T7 each policy would move (whole answer compared):

| package | policy | `dev` | `val_cal` |
|---|---|---|---|
| L2 | `tree` | 0 | 0 |
| L2 | `out_of_scope` | 0 | 0 |
| L2 | `refuse_pair` | 0 | 0 |
| L2 | `is_only` | 0 | 0 |
| L2 | `ipi_only` | 0 | 0 |
| L3 | `tree` | 0 | 0 |
| L3 | `out_of_scope` | 0 | 0 |
| L3 | `refuse_pair` | 0 | 0 |
| L3 | `charge_on_sale_value` | 0 | 0 |

### What the pairs would be worth if a generator emitted them

Variants derived in memory from items of the two splits: for L2, T6 goods from 2027 with a selective category, the flag set and IPI at `0.0975`; for L3, T7 exported goods from 2027 with the category set to `mineral_extraction`. They are not items of any split and none is gold.

L2:

| split | variants | by year | net price |
|---|---|---|---|
| `dev` | 26 | 2027: 7, 2029: 6, 2030: 5, 2032: 4, 2033: 4 | 2680195.00 |
| `val_cal` | 18 | 2027: 4, 2029: 2, 2030: 6, 2032: 2, 2033: 4 | 2211120.00 |

| split | policy | priced | refused | net cash payable of the priced |
|---|---|---|---|---|
| `dev` | `tree` | 4 | 22 | 38512.29 |
| `dev` | `out_of_scope` | 4 | 22 | 38512.29 |
| `dev` | `refuse_pair` | 0 | 26 | 0.00 |
| `dev` | `is_only` | 26 | 0 | 1163312.36 |
| `dev` | `ipi_only` | 26 | 0 | 1048659.40 |
| `val_cal` | `tree` | 4 | 14 | 130502.48 |
| `val_cal` | `out_of_scope` | 4 | 14 | 130502.48 |
| `val_cal` | `refuse_pair` | 0 | 18 | 0.00 |
| `val_cal` | `is_only` | 18 | 0 | 881362.10 |
| `val_cal` | `ipi_only` | 18 | 0 | 863196.61 |

- `dev`: `is_only` against `ipi_only` on the 26 variants both price: 188116.12 BRL apart in net cash, 701.87 basis points of their net price.
- `val_cal`: `is_only` against `ipi_only` on the 18 variants both price: 135786.11 BRL apart in net cash, 614.11 basis points of their net price.

L3:

| split | variants | by year | net price |
|---|---|---|---|
| `dev` | 24 | 2027: 8, 2030: 8, 2033: 8 | 4653690.00 |
| `val_cal` | 15 | 2027: 5, 2030: 5, 2033: 5 | 1969785.00 |

| split | policy | priced | refused | net cash payable of the priced |
|---|---|---|---|---|
| `dev` | `tree` | 24 | 0 | 0.00 |
| `dev` | `out_of_scope` | 24 | 0 | 0.00 |
| `dev` | `refuse_pair` | 0 | 24 | 0.00 |
| `dev` | `charge_on_sale_value` | 24 | 0 | 11634.24 |
| `val_cal` | `tree` | 15 | 0 | 0.00 |
| `val_cal` | `out_of_scope` | 15 | 0 | 0.00 |
| `val_cal` | `refuse_pair` | 0 | 15 | 0.00 |
| `val_cal` | `charge_on_sale_value` | 15 | 0 | 4924.47 |

- `dev`: `tree` against `charge_on_sale_value` on the 24 variants both price: 11634.24 BRL apart in net cash, 25.00 basis points of their net price.
- `val_cal`: `tree` against `charge_on_sale_value` on the 15 variants both price: 4924.47 BRL apart in net cash, 25.00 basis points of their net price.

### Beside the two findings

- A category the schedule does not have (`not_a_category`, as of `2030-06-15`) is `priced` with `is_brl` `0.00`. `RateSchedule.selective_tax_rates.get(category, 0)`: a category the schedule does not have is not refused. Dropping `mineral_extraction` from the schedule would therefore price an extraction as untaxed and refuse nothing.

<!-- END GENERATED: selective-pair-packages -->
