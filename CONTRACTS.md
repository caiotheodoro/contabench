# contabench — Contracts (v1.0.0)

Specification of schemas, bi-temporal statutory DSL, task families, loss profiles, experimental arms, data splits, and guard conditions. Nothing here is frozen yet: the tag `prereg-v1` does not exist. The tag will freeze this file as it stands in the tagged commit, together with `PRE-REGISTRATION.md`; until then a change is a dated `DECISIONS.md` entry with a reversal clause, and the version number in the title names the draft, not a release (`DECISIONS.md` D110).

---

## 1. Scope & Non-Overlap with `malha`

- `../malha` owns **2025 static-law `lucro_real` SPED auditing** (ECD + EFD-Contribuições + NF-e XML reconciliation priced in Lei 8.218/1991 art. 12 fines).
- `contabench` owns **bi-temporal statutory regime transitions (`as_of` 2025–2033)** across NCM/RGI, legacy+reform fiscal coding (`CFOP/CST/CSOSN` & `CST-IBS/CBS` + `cClassTrib`), Simples Nacional / Simples Híbrido, ISS (LC 116/2003), NFS-e semantic fiscal validation, 2026–2033 dual-regime transition algebra, 5-date statutory trajectories + null-flip controls, and Anchor A (canonical vs perturbed CFC).

---

## 2. Bi-Temporal Rule Engine Contract (`src/contabench/rules/`)

Every encoded statutory rule MUST carry:
- `rule_id`: globally unique identifier (e.g., `LC214_ART348_2026_TEST`, `LC123_ART18_FATOR_R`).
- `citation`: exact primary statutory reference (statute, article, paragraph/inciso).
- `valid_from: date` and `valid_to: date | None` (inclusive statutory validity window).
- `enacted_at: date` (bi-temporal enactment timestamp; supports retroactive rules under CTN art. 106).
- `status`: `"verified"` | `"provisional"` (only `"verified"` rules emit benchmark items; provisional future Senate rates are always injected via explicit `RateSchedule`).

Every call to `evaluate(facts, as_of, rate_schedule=None)` returns:
- `answer`: typed structured ground truth (`Decimal` BRL exact to `0.01`, exact code strings, booleans). CBS, IBS and Imposto Seletivo follow the RFB numeric policy (half-even, per-entity IBS, 4-place effective rate; `DECISIONS.md` D004); legacy taxes round half-up.
- `proof_dag`: ordered list of `ProofStep(rule_id, citation, inputs, output, formula)` forming a deterministic Citation Proof-DAG.

---

## 3. Task Families

| Family | Code | Core Oracle | Primary Output Fields |
|---|---|---|---|
| **T1** | `ncm_rgi` | RGI 1–6 / COSIT rulings + Multi-tax cliff table (TIPI + EFD 4.3.10/13 + CEST + LC 214 Annexes) | `ncm_8`, `rgi_applied`, `tax_regime_flags`, `effective_tax_brl` |
| **T2a/b/c** | `fiscal_coding` | Legacy CFOP/CST/CSOSN/PIS-COFINS + NT 2025.002 `CST-IBS/CBS` & `cClassTrib` + Dual 2026–32 | `cfop`, `cst_icms_or_csosn`, `cst_pis_cofins`, `cst_ibs_cbs`, `c_class_trib` |
| **T3 / T3-Opt** | `simples_nacional` | LC 123/2006 + Res. CGSN 140/2018 + LC 214 art. 41 § 3º / art. 47 § 9º Simples Híbrido | `annex`, `effective_rate`, `das_brl`, `outside_das_brl`, `optimal_regime` |
| **T4** | `iss_lc116` | LC 116/2003 (art. 3º 25 exceptions, art. 6º § 2º, 2%/5% bounds, art. 2º export) + versioned CTM rates | `situs_municipality`, `withholding_required`, `iss_rate`, `iss_brl` |
| **T5** | `nfse_audit` | Semantic fiscal-consistency checker over legacy + Padrão Nacional / Grupo UB NFS-e XMLs | `is_valid`, `defect_codes`, `tax_exposure_brl` |
| **T6** | `transition_calc` | LC 214/2025 art. 12 § 2º mixed *por dentro*/*por fora*, art. 348 waiver vs highlight, art. 47 split-payment credit | `highlighted_tax_brl`, `net_cash_payable_brl`, `recoverable_credit_brl`, `total_invoice_brl` |
| **T7** | `temporal_trajectories` | 5-date statutory trajectories (`2025-06-15`, `2026-06-15`, `2027-06-15`, `2030-06-15`, `2033-06-15`) + null-flip controls: exports (gold 0.00) and era-held controls priced at five dates inside one era (non-zero gold; `DECISIONS.md` D034) | Per-date `net_cash_payable_brl`, `highlighted_tax_brl`, `regime_label` + 4-way error metrics (`SLP`, `RFL`, `FFO`, `SEF`) |
| **Anchor A** *(suspended, in no split; D006)* | `cfc_anchor` | Requires real public CFC items paired with isomorphic perturbed twins; none ingested | `choice`, `delta_contam` |

T6 and T7 gold also carries the amount paid per tax (`DECISIONS.md` D032): `legacy_icms_iss_brl`, `legacy_pis_cofins_brl`, `legacy_ipi_brl`, `cbs_cash_brl`, `ibs_cash_brl`, `is_brl` (`TRANSITION_COMPONENT_FIELDS` in `src/contabench/schema.py`). `net_cash_payable_brl` equals the larger of zero and their sum less `pis_cofins_compensation_2026_brl` and `recoverable_credit_brl`. No item prompt (`prompt_pt`) asks for these fields, they are not in `TARGET_FIELDS`, and `score_predictions` does not read them: the loss, the accuracy and the field score are unchanged by them. One reading does use them: the component-level part of the T7 decomposition (`decompose_temporal_errors` in `src/contabench/eval/loss.py`; the `stale_component_*` and `anticipation_component_*` keys and `stale_minus_anticipation`, D033) compares them with the amounts an answer puts in `fields` under the same names. That reading is in every run summary and is not registered in `PRE-REGISTRATION.md`. Because a score reads the six amounts, the review pack has them reviewed (§10). The draft wave-2 rehearsal conditions that ask a model for them by name (D053) are system prompts and second turns outside `prompt_pt`; none is approved (`DECISIONS.md` D059).

---

### Conventions That Are Not Law

Five items below are choices made for this benchmark. They are inputs, scoring conventions or modelling assumptions, not statements of what the law charges. Gold that depends on one of them is conditional on it. `tests/test_conventions_and_agents.py` ties the last two to the engine and to the statute corpus.

- **T6 `legacy_ipi_rate`.** The item gives the IPI rate as a fact (`0.0975` on about 40% of goods items, otherwise `0.00`). No NCM is attached, so the rate is not checked against the TIPI; the task is to apply a given rate, not to find it.
- **T1 `aliquota_ipi` and `tipi_ex`.** The item gives the IPI rate as a fact: the rate printed on the TIPI row of the code on 2025-06-15, read from `data/tipi/tipi_rates.json` (`src/contabench/rules/tipi.py`, D046). `tipi_ex` is `"none"` on every item, so the row is the base row; that no "Ex" row fits is stated by the item, not derived from the description. No Nota Complementar is applied. The 2025 target charges that rate on the invoiced value, which is a simplification of the IPI base. T1 does not use `2402.20.00` (cigarettes), whose IPI is charged on a share of the retail price or under a per-pack regime (Lei 12.546/2011 arts. 14 to 17), and refuses any 2025 date for which the table has no priced base row.
- **T5 `tax_exposure_brl`.** Each defect adds an amount to the exposure. Three come from the gold ISS: a wrong situs and a wrong withholding flag each add the full ISS due, and a wrong rate or amount adds the absolute difference between the ISS due and the ISS declared. Three are fixed fractions chosen here: a missing Grupo UB adds 8.8% of the service value, ISS left inside the IBS/CBS base adds 20% of the base difference, and a wrong `CST` adds 10% of the expected base. Defects are summed without a cap, so one document can carry the ISS twice.
- **T6, T7: IBS rate in 2029–2032.** The engine charges IBS at the 2033 reference rate of the item's `RateSchedule` times a factor fixed in `_ibs_ramp_factor` (`src/contabench/rules/transition.py`): `0.10` in 2029, `0.20` in 2030, `0.30` in 2031, `0.40` in 2032. The factor is applied to the state and the municipal share alike, and CBS is charged at its full reference rate in those years. No excerpt in `data/statutes/corpus.json` states this factor. The proof step that carries the factor (`ibs_ramp`) cites `LC214_ART12_POR_FORA`, which is about the base. The only committed text on 2029–2032 rates is ADCT art. 128, under `EC132_ADCT128_STEPDOWN_2029_2032`; it fixes the ICMS and ISS proportions and does not mention IBS. The factor is the complement of those proportions, chosen here. It is not in `RateSchedule`, so the counterfactual schedules do not vary it. T6 and T7 prompts print it as `ibs_fator_transicao` and call it an assumption of this benchmark, so the task is to apply a stated factor. (T1 has no item dated 2029–2032.) The registry summary of `EC132_ADCT128_STEPDOWN_2029_2032` still words the ramp as part of that rule (`DECISIONS.md` D027).
- **T6, T7: CBS and IBS stay out of the ICMS and ISS base, 2026–2032.** The engine grosses up ICMS or ISS (and, through 2026, PIS/COFINS) from `net_price_ex_tax_brl` alone and takes IPI on that grossed-up price, so no CBS or IBS amount enters a legacy base in any year in which both systems are charged. The corpus settles the other direction only: the excerpt under `LC214_ART12_POR_FORA` takes the legacy taxes out of the CBS/IBS base. The excerpts under `LC87_ART13_ICMS_POR_DENTRO` and `LC116_ART7_ISS_BASE` name neither CBS nor IBS, so whether the new taxes enter the ICMS or ISS base in those years is not answered by the committed excerpts that define those bases. The engine takes the answer to be no. No tax professional has reviewed this, and the RFB calculator does not compute legacy taxes (Guard G-a), so it is no evidence either way. The T6/T7 prompt glossary does not state the assumption, and the registry summary of `LC214_ART12_POR_FORA` words it as part of art. 12 (`DECISIONS.md` D027).

## 4. Statutory Asymmetric Fiscal Loss Profiles (`src/contabench/eval/loss.py`)

One coefficient of this table is read from **Lei 9.430/1996 art. 44**: the 75% of item I, in `audit_strict` and `audit_strict_selic`. The rest is listed under the table (`DECISIONS.md` D110).

$$\ell_\phi(\hat{T}, T^*) = \begin{cases} c_{\text{under}}(\phi)(T^* - \hat{T}) + c_{\text{fixed}}(\phi)\mathbb{I}[\hat{T} < T^*] & \hat{T} < T^* \\ c_{\text{over}}(\phi)(\hat{T} - T^*) & \hat{T} > T^* \\ 0 & \hat{T} = T^* \end{cases}$$

| Profile | $c_{\text{under}}$ | $c_{\text{over}}$ | $c_{\text{fixed}}$ | Asymmetry $\gamma$ | Newsvendor $q^*$ |
|---|---:|---:|---:|---:|---:|
| `audit_strict` *(primary)* | `1.75` | `1.00` | `0.00` | `1.75` | `0.6364` |
| `audit_strict_selic` | `2.05` | `1.00` | `0.00` | `2.05` | `0.6721` |
| `self_correction` | `1.20` | `0.35` | `0.00` | `3.43` | `0.7742` |
| `risk_adjusted` | `0.60` | `0.35` | `0.00` | `1.71` | `0.6316` |
| `symmetric_l1` *(floor)* | `1.00` | `1.00` | `0.00` | `1.00` | `0.5000` |

- **What each coefficient rests on** (`docs/LOSS_PROFILES.md`, `data/manifests/loss_profile_derivation.json`, `make loss-profile-derivation-check`; D110, which changed no value). Statute, found in an archived excerpt: the `0.75` of art. 44, I, and the `0.20` of `self_correction`, which is the ceiling of the late-payment fine of art. 61, § 2 of the same law and not art. 44. Conventions of this benchmark, set by no statute: the `1.00` of the tax itself inside every `c_under`, so that a profile prices the amount assessed and not the amount an error adds; that every underpayment is assessed, without the reductions art. 44, § 3 refers to; the `0.30` of interest in `audit_strict_selic`, a round figure that no 24-month window of the archived SELIC series has reached in recent years; and the `1.00` of `c_over`, the case in which the right to a refund is never used. Without a source of any kind: the `0.35` of `c_over` and the audit probability behind `risk_adjusted`, whose `0.60` is not the product its citation names. The profiles other than `audit_strict` are conventions until an entry settles the questions listed in that document (`ISSUES.md` issue 31).
- A transaction value $V$ of zero or less is refused: `efl_bps_item` and the selective rows raise, and nothing is scored (D110). Before, such an item's loss read as zero basis points.
- Scale-normalized primary metric: $\text{EFL}_{\text{bps}}(\phi) = 10^4 \cdot \mathbb{E}[\ell_\phi(\hat{T}, T^*) / V]$.
- Selective prediction CPA review cost grid: $c_{\text{CPA}} \in \{\text{R\$ 50}, \text{R\$ 150}, \text{R\$ 300}\}$ (primary: `150.00`).
- Net Economic Value: $\text{NEV} = \min(\text{EL}(\text{never\_abstain}), \text{EL}(\text{always\_abstain})) - \text{EL}(\text{policy})$.
- An answer is read as written (`DECISIONS.md` D067, `src/contabench/harness/strict_json.py`). Unparseable (Guard G-e): a key written twice at any depth; `NaN` or an infinity; an amount that is not a plain decimal string (optional sign, ASCII digits, optional fraction) or a finite JSON number, a number being read from its own text and not through a binary float (D077); `cited_rule_ids` that is not a list of strings; `fields` that is not an object. `null` for `cited_rule_ids` or `fields` reads as absent. Nothing is dropped, coerced or chosen for the model.
- The T1-Real reader and the rehearsal second-turn reader use the same loader (D077). T1-Real, a diagnostic outside the EFL families, differs in one way: it takes the object from the first `{` to the last `}` of the text, with prose around it. Its `abstain` must be a JSON boolean and its `ncm_8` a string of eight ASCII digits once dots and spaces are removed.
- A stored answer row is trusted for the model's text only (D067): `contabench replay` re-derives the scored fields of every row of every arm from `raw_text` and fails on a difference (the rows of `results/t1_real` since `DECISIONS.md` D075, with the reader that diagnostic has, which since D077 loads strictly and still takes an object with prose around it; `ISSUES.md` 25), and the runner refuses a cached row of another arm, model, seed or prompt variant.
- `confidence` is read as written (`DECISIONS.md` D050): a JSON number from 0 to 1, or absent, or `null`. A string, a boolean, NaN, an infinity or a number outside that range makes the whole answer unparseable (Guard G-e); nothing is coerced or clamped. An answer with no confidence is kept, with no confidence.
- Selective prediction has one definition, `src/contabench/analysis/selective.py` (`DECISIONS.md` D050, D068). `score_predictions` calls it for its `nev`, `selective` and `calibration` blocks; the functions it had of its own are deleted. `data/manifests/selective_figures.json` lists every figure, its function, its status (`registered`, `secondary`, `diagnostic`) and the committed files that carry it.
  - A self-abstention carries no amount, so $\text{EL}(\text{never\_abstain})$ is not known on it. The reference is given as a low value (the dropped answer was right) and a high value (a zero declaration), and NEV as the range between them; `nev_identified` is false when any answer abstained. The `nev` block of `score_predictions` is the policy `as_answered`: the model's own abstentions and no other review.
  - An answer with no confidence is ranked last and escalated by a threshold or Chow policy. It is not given 0.5, in the scorer, in the curve or in the Chow fit. With no stated confidence at all, `calibration.metrics` is null.
  - "NEV above zero" is read by an intersection-union test: the policy must beat never-abstain and always-abstain, each on a one-sided cluster-t test, cluster as the unit. H4 reads it as `PRE-REGISTRATION.md` states (`h4_model_reading`, `h4_reading`).
  - Four choices in that reading are open until the tag (`DECISIONS.md` D068 (a) to (d), `ISSUES.md` issue 18). `data/manifests/h4_sensitivity_matrix.json` (`scripts/h4_sensitivity.py`, D081) gives H4 under every combination of them on scripted answers. It is a diagnostic: no cell but the draft one is a registered reading, and no figure of it is about a model.
  - The operator's signature on those four choices is `data/manifests/h4_signoff.json`, committed `unsigned` (D099). A signed record names one level per choice and a disposition of the control whose confidence carries nothing, and `make h4-signoff-check` holds it to the matrix, to `docs/H4_SIGNOFF_PACKET.md`'s packet, to H4's block of `PRE-REGISTRATION.md` and to a signing line in a dated `DECISIONS.md` entry. A signed record also carries, in `attestation`, an OpenSSH signature of its own bytes by the one `ssh-ed25519` key enrolled in `data/manifests/h4_operator_key.json`, which is committed with no key; a record signed by another key, or by the public key the rehearsal of `docs/H4_SIGNOFF_REHEARSAL.md` uses, is refused (D109). Until it is signed, the reading of H4 is the draft's and is nobody's decision.
  - Risk-coverage averages over tied confidences. Self-abstentions are outside the curve and counted.
  - The Chow fit (`src/contabench/calibration/calibrator.py`) reads `val_cal` answers with an amount and a stated confidence, and records how many it left out. With no wrong answer among them the severity is 0 and nothing is escalated on confidence. Temperature scaling moves a stated confidence of exactly 0 or 1 inside the open interval by `1e-6` (`LOGIT_EPS`); that is arithmetic of the fit, and the parser still clamps nothing.
  - T7: `slp_rate` (registered, H1 and H2) divides the stale answers by every answer dated 2026 or later on a treated trajectory; an abstention is in the denominator and is not stale. It is not another error either: `sef_count` leaves it out and `n_post_shift_abstained` counts it. `slp_under_abstention` reports the same stale events over the dated answers whose gold differs from the 2025 gold, with abstained, unparseable and missing answers set apart and a low/high range over them; those readings are diagnostic.

---

## 5. Data Splits & Contamination Rules

| Split | Seed | Purpose | Single-Use Rule |
|---|---:|---|---|
| `dev` | `42` | Rule development, prompt engineering, debugging | Unrestricted |
| `val_cal` | `137` | Post-hoc confidence recalibration & Chow threshold fitting | Never evaluated for headline scores |
| `test_frozen` | `999` | Confirmatory evaluation | Signatures committed before scoring; scored once |

- **Leakage gate (Guard G-b):** Zero signature overlap and zero overlap of the decision tuple (family, date, rate schedule, every fact except names and document identifiers) between (`dev` $\cup$ `val_cal`) and `test_frozen`. The share of test items whose non-monetary configuration also occurs in dev/calibration, and the MinHash similarity of rendered prompts, are reported in `data/manifests/leak_probe.json` and not gated: all prompts share one template (`DECISIONS.md` D007).

### Access to `test_frozen` and the G-b Evidence (added by `DECISIONS.md` D058)

The G-b sentence above and the G-b row of §7 are not edited. This is how they are measured.

- **An access** is any construction of a `test_frozen` item, in memory or on disk, at any seed. `generate_full_split` refuses the split unless it is handed an access issued by `contabench.frozen.authorize`, which requires the line `AUTHORIZES-TEST-FROZEN-ACCESS: <entry id> <purpose>` inside the `DECISIONS.md` entry named, as a line of its own (a list dash, the label `**Access:**` and one pair of backticks may surround it; a sentence that contains it grants nothing, `DECISIONS.md` D075). Purposes: `leak_probe`, `freeze_generation`, `confirmatory_run`. The guard prevents an access nobody decided on; it is not secrecy, since the seed is printed in the table above.
- **The probe** (`make leak-probe DECISION=D0NN`) is the only measurement of G-b. It builds the split in memory, writes counts and shares to `data/manifests/leak_probe.json`, writes no item, and appends a record to `data/manifests/leak_probe_access.json`: the authorizing entry, the SHA-256 of the evidence file, and the binding (whole-engine fingerprint, hashes of the generator and probe sources, per-family `items_sha256` of `dev` and `val_cal`).
- **The check** (`make leak-probe-check`, a step of `make validate`) builds no `test_frozen` item and writes nothing. It fails when the evidence file is not the one the last record names, when the evidence did not pass, when the log is malformed or names an entry that grants nothing, or when `val_cal` repeats a signature or decision tuple of `dev`. It prints `current` when the engine fingerprint equals the recorded one and `stale` otherwise. `stale` does not fail `make validate`; it fails the freeze item `leak-evidence-current`.
- **What `stale` means.** The G-b counts in the tree are of the engine recorded, not of the tree. No statement that G-b holds on a tree is made from stale evidence.
- **`dev` against `val_cal`** is now gated on the two counts G-b gates (D052 reported them only). It is not a measurement of `test_frozen`.
- **Records before D058** are not complete: runs of `make validate` and of the test suite built the split and were not logged. The first record adopts the evidence file as committed, names the entry that asserted it, and is marked not reproduced.
- **Since D076.** The authorization line grants only as a line of its own in the entry it names: optionally a list bullet and one bold label, then the text, optionally in backticks. A sentence, a block quote or a fenced block that holds the text grants nothing, and neither does an id that heads two entries. A line of the same shape with the marker `REVOKES-TEST-FROZEN-ACCESS` withdraws a grant from anywhere in the file and is not undone. One entry authorizes one probe. The probe refuses before the split is built when the ledger is malformed, the evidence file is not the recorded one, the grant is absent from the tree, withdrawn or used, `data/manifests/gold_hashes.json` is of another engine, or `dev` and `val_cal` as generated are not the ones it names; `make leak-probe-preflight` lists those reasons and builds no `test_frozen` item. No mode of the probe builds the split without appending a record. A record is never edited or removed (`ledger_extends`, held against the clone's history by a test). The check prints `revoked` when the entry behind the last record was withdrawn; like `stale`, `revoked` does not fail `make validate` and fails `leak-evidence-current`, which also fails when the recorded probe did not pass. `data/manifests/leak_probe_rehearsal.json` is a rehearsal of all this on a stand-in split and is not evidence for G-b.
- **Since D094.** A grant is read on the page as well as on its line. It starts at the first column, with at most a list bullet and one space, the label `**Access:**` and one space, and one pair of backticks. It follows a blank line, its entry's heading or, as a list item, an unbroken run of list items; the line below it is blank, a list item or the next entry's heading. It grants nothing inside a fenced block, an HTML comment or an HTML element left open, below a fence-like line the reader cannot follow, after a line separator that is not a newline, with an id in digits that are not ASCII, or in an entry whose heading is not a heading on the page. Every grant of this reading is a grant of D076's. A withdrawal is read as D076 read it, in any of these contexts. No committed entry granted before or grants now.
- **Since D095.** Every family generator refuses `test_frozen` by itself, not only `generate_full_split`, and `make leak-probe-check` and the probe's preflight fail on a tree where one does not (`src/contabench/audit/frozen_guards.py`). An access builds the split only when it was issued from this tree's `DECISIONS.md`; an access for `leak_probe` builds it only inside the probe that appends the record. How an authorization or withdrawal line is read inside an HTML comment or on an indented line is D094's rule above, not this entry's (D102). The check names each reason the evidence is not usable at the freeze; evidence is usable only when it was measured by an authorized access on the engine of the tree and passed. A stale state names what moved, and no kind of staleness is usable. The G-b sentence and the G-b row of §7 are not edited.
- **Since D107.** A grant is refused below any line of `DECISIONS.md`, outside a fenced block, that leaves an inline code span open (a run of backticks with no closing run of the same length on that line) or that holds two dollar signs in a row outside a code span, to the end of the file: a page that lets a code span or a math block run past a blank line does not show the lines after it as lines of their own. A single dollar sign refuses nothing. Every grant of this reading is a grant of D094's. A withdrawal is read as D076 read it, in these contexts too. No committed entry granted before or grants now, and no committed line is of either kind.

### Population, Item Subsets and Held-Out Levels (added by `DECISIONS.md` D052)

- **Population.** The population of a split is `generate_full_split(split, n_per_family=100)` at the split's seed. The sampling unit is the item in T1–T6 and the trajectory (five items) in T7. It is a population of generator draws; nothing in it is weighted by a real frequency.
- **Item subsets** (`src/contabench/generators/item_subsets.py`, `data/manifests/item_subsets.json`). `first10` is the first 10 units per family (what `--limit-per-family 10` gives). `r1`–`r5` are disjoint seeded replicates of 10 units per family drawn from the units outside `first10`, stratified by `as_of` year (trajectory kind in T7). They are defined on `dev` and `val_cal` only. No subset of `test_frozen` is defined; the confirmatory split is scored whole.
- **Held-out levels** (`src/contabench/audit/heldout.py`), for an item against a reference split: `repeat` (decision tuple occurs in the reference), `new_amounts` (the tuple is new, its non-monetary configuration occurs), `new_configuration` (the configuration does not occur). G-b gates `repeat` against `test_frozen` only. The levels between `dev` and `val_cal` are in `data/manifests/heldout_dev_val_cal.json` and are reported, not gated.
- **Not held out:** the family text of the prompt (`ALVO`, the keys of `DADOS`), the engine, and the cluster identifiers of T1–T6, which name a kind of case and recur across splits.
- **The split frame.** "One template" above and in D007 means the family text. The opening line, document prefix, sales channels, closing request and company names are fixed per split (`SPLIT_NARRATIVE_FRAMING`), so a prompt names its split and the request sentence differs between `val_cal` and `test_frozen`. This is a property of the generator, measured in the same manifest; it is not a held-out guarantee.

---

## 6. Five-Arm Capability Ladder & Floors

- **Floors:** `majority_class`, `stale_law` (2025 engine applied unconditionally), `never_abstain`, `always_abstain`, `flag_everything` (T5), `schema_only` (T5), `oracle_engine` (upper bound).
  - Implemented in `src/contabench/harness/floors.py` and run by `contabench baselines`: `oracle_engine`, `stale_law`, `schema_only`, `flag_everything`, `always_abstain`, `zero_tax_floor` (answers zero tax; not in the list above). `majority_class` and `never_abstain` are specified here and not implemented as arms; `never_abstain` exists only as the reference loss inside the NEV computation (`DECISIONS.md` D027). Since D050, `never_abstain` and `always_abstain` are also policies in `src/contabench/analysis/selective.py`, applied to any answer set; neither is a floor arm of `contabench baselines`.
  - Number-only floor (`DECISIONS.md` D078; `src/contabench/harness/number_only.py`, `results/number_only_floor.json`): `number_only`, `number_only_scaled` and their controls `number_blind_copy`, `number_blind_scaled` answer one public split from the gold of the other by the item number the prompt prints (`ISSUES.md` issue 26). They are defined on `dev` and `val_cal` only, are not run by `contabench baselines`, are not in `MEASUREMENT_CARD.json`, and are not registered in `PRE-REGISTRATION.md`; whether one is registered is open.
- **Arm 0:** Closed-book parametric (facts + `as_of` + provisional `rate_schedule`).
- **Arm 1a:** Realistic Statute RAG (BM25 over versioned legal corpus). Contract (`DECISIONS.md` D048, `docs/ARMS.md`): the query is the item's own prompt; the pool is every excerpt of `data/statutes/corpus.json`, for every family, cut into chunks; no validity-date filter; no rule id in the context; `Decimal` scores, ties broken by chunk id. Parameters are in `RetrievalConfig` and were not tuned on model output.
- **Arm 1b:** Oracle-Statute Context: Planalto compiled text of every rule the task family can need (`data/statutes/corpus.json`), the same for all items of a family, so it includes rules that do not apply to a given item or date.
- **Arm 2:** the Arm 1b prompt plus a `Decimal` calculator tool over a whitelisted arithmetic grammar, in a bounded conversation under one completion budget (`DECISIONS.md` D048, D059; `docs/ARMS.md`). The tool is not a sandbox and executes no code of any language: an expression outside the grammar is refused. There is no Arm 1a variant. The arm name `arm2_code_tool` is a label kept for cache keys and replay; it does not describe the tool. The harness never copies a tool result into the answer.
- **Arm 3:** Neuro-Symbolic Typed Rule-API (model extracts typed predicates and invokes `evaluate(facts, as_of)`). The answer is the engine's or it is empty; the model's own amount is never a fallback (`DECISIONS.md` D048). A script that copies `DADOS` into the facts reproduces gold in every family that has a rule API, and T1 has none (`data/manifests/arm_harness.json`).

---

## 7. Guard Conditions (G-a through G-f)

| Guard | Requirement |
|---|---|
| **G-a** | 0.00 BRL discrepancy on CBS, IBS and Imposto Seletivo (`vBC`, `vIS`, `vCBS`, `vIBS`, `pRedAliq`) across 10,000 live differential-fuzz vectors vs the pinned RFB MIT `calculadora-rtc-regime-regular`, with a negative control that must be caught (`data/manifests/rfb_diff_fuzz_receipt.json`, bound to the engine source by `tests/test_rfb_receipt.py`). The RFB calculators do not compute legacy ICMS/ISS/PIS/COFINS/IPI, the Simples Nacional DAS, ISS situs/withholding or credit appropriation; for those the only fidelity evidence is the blinded 200-item Brazilian CPA audit (error rate $< 2\%$) plus worked statutory examples. |
| **G-b** | Zero signature overlap and zero overlap of the decision tuple (family, date, rate schedule, every fact except names and document identifiers) between (`dev` $\cup$ `val_cal`) and `test_frozen`. The share of test items whose non-monetary configuration also occurs in dev/calibration, and the MinHash similarity of rendered prompts, are reported in `data/manifests/leak_probe.json` and not gated: all prompts share one template (`DECISIONS.md` D007). |
| **G-c** | Trivial floors (`flag_everything`, `stale_law`) never beat oracle/valid reference on `audit_strict`. |
| **G-d** | $\ge 95\%$ of Arm 1b/3 legal citations resolve to valid `rule_id`/statutory articles. |
| **G-e** | Unparseable JSON scored strictly wrong/empty; raw parse-failure rate reported per model. |
| **G-f** | Phase 2 OpenEnv extension passes `assay audit` with zero unresolved `CRITICAL` defects. |

---

## 8. Reproducibility Artifacts (added by `DECISIONS.md` D026)

| Artifact | Written by | Checked by | What it binds |
|---|---|---|---|
| `uv.lock` | `uv lock` | `uv sync --locked` in CI | Resolved dependency versions; also part of the engine fingerprint. |
| `data/manifests/gold_hashes.json` | `make manifests` | `make gold-check`, `tests/test_provenance.py` | `engine`: SHA-256 per file over `src/contabench/**/*.py`, the data files the package reads at run time and `uv.lock`, plus one combined digest. `splits`: for `dev` and `val_cal` at 100 items per family, the SHA-256 of `tasks.jsonl` and `trajectories.jsonl` as `contabench generate` writes them and, per family, `items_sha256` (whole items), `gold_sha256` (`task_id`, `family`, `as_of`, `cluster_id`, `transaction_value_brl`, `ground_truth`, `proof_dag`, `is_null_flip_control`) and `inputs_sha256` (`task_id`, `as_of`, `facts`, `rate_schedule`, `prompt_pt`, `statute_context`). `test_frozen` is listed under `not_hashed`. |
| `data/manifests/replay_receipt.json` | `make manifests` | `make replay`, `tests/test_replay.py` | Every result artifact (`results/dev_baselines.json`, `MEASUREMENT_CARD.json`, each `*_summary.json`) with its SHA-256 and the SHA-256 of the raw rows it is rebuilt from. |
| `data/manifests/ci_receipt.json` | `make ci-receipt-fetch SHA=<commit>`, then `make ci-receipt` | `make ci-receipt-check`, `tests/test_ci_receipt.py` | For each commit it names: the GitHub Actions run of `.github/workflows/validate.yml`, one job per interpreter of that commit's matrix, each step's conclusion, and what each job's log shows (the commit checked out, the interpreter, every `validate` sub-target of that commit entered and left in order, the pytest progress, an empty `git status --porcelain`). Evidence (job records and logs as returned, the run record without account names, a ledger of every run of the workflow with failures) is under `data/manifests/ci_evidence/`. It binds no commit it does not name (`DECISIONS.md` D062). From `DECISIONS.md` D091 an observation may be not green, and `all_observations_green` is about the observations only: a ledger row, a typed claim about a run (`prose_claims.json`) and the commit that holds the receipt are counted apart under `coverage`, the same receipt is rendered as `docs/CI_OBSERVATIONS.md`, and `make ci-head-status` places a commit against the observed ones without observing it (`docs/CI_RECEIPT.md`). |

Rules:

- A change to any fingerprinted file requires `make manifests`. A change in a `gold_sha256` requires a `DECISIONS.md` entry naming the families that moved.
- Replay calls no model and reads no key. An answer that is not in the committed rows for the prompt the tree renders is an error, never a request.
- Every file under `results/` is a result artifact with a rebuild rule in `src/contabench/audit/replay.py` or an input of one. Anything else fails `make replay`.
- `validators.rfb_diff_fuzz.engine_fingerprint` (four files) remains the fingerprint bound to the RFB receipt of Guard G-a; the wider one does not replace it.

## 9. Raw Model Rows & Call Provenance (`src/contabench/harness/provenance.py`)

Added by `DECISIONS.md` D028. An answer file (`results/llm_runs/*.jsonl`, `results/t1_real/*.jsonl`) is append-only, one JSON object per model response. Each row written by the harness carries a `provenance` object next to the scored fields:

| Field | Source | Meaning |
|---|---|---|
| `provider_model` | response `model` | Model string the provider returned; may differ from the alias requested |
| `response_id` | response `id` | Provider's identifier for the response |
| `provider_created_unix` | response `created` | Provider clock, Unix seconds |
| `system_fingerprint` | response `system_fingerprint` | Backend configuration tag, where the provider sends one |
| `finish_reason` | response `choices[0]` | `stop`, `length`, ... |
| `requested_model`, `endpoint`, `request_seed`, `temperature`, `max_tokens` | request | What was asked; `endpoint` is scheme, host and path without credentials or query |
| `request_started_utc`, `response_received_utc` | client clock | ISO-8601 UTC with `Z`, for the attempt that returned the response |
| `attempts` | harness | Transport attempts up to and including the successful one |
| `response_body_sha256`, `raw_text_sha256` | harness | SHA-256 of the response body bytes as received and of the stored `raw_text` |
| `schema_version` | harness | `1` |

- A field the provider does not return, or returns with another type, is stored as `null`. Nothing is inferred; the requested alias is never copied into `provider_model`.
- `provenance` is `null` on rows written before D028 and on rows produced by an injected completion function (tests, offline replays).
- The usage sidecar (`*.usage.jsonl`) carries the same object for every call, including calls whose answers were later superseded.
- The scored fields of a row are a function of `raw_text` and the item alone; provenance never enters a score.
- `contabench audit-provenance` (`make audit-provenance`) checks every row that has a `provenance` object: `provider_model` and `response_id` present, `raw_text_sha256` equal to the hash of `raw_text`, requested model and seed equal to the row's, timestamps well-formed and ordered, response ids unique within a file, and one matching sidecar row. Rows without provenance are counted. `--strict` fails if any audited row lacks it; `--only test_frozen --strict` is the check for the confirmatory run. The audit of the committed files is `data/manifests/raw_row_provenance_audit.json`, kept current by `tests/test_provenance.py`.

---

## 10. Blinded Professional Review (`src/contabench/validators/review_pack.py`, `review_score.py`, `error_bound.py`)

Added by the `DECISIONS.md` entry "Blinded Review Pack Rebuilt on the Hashed Dev Split". It says how the professional review named in Guard G-a is run and counted. The G-a row is not edited; where that row says "200-item" and "error rate < 2%", this section is the reading in force. No review has been done: the pack holds no reviewer answer.

| Item | Rule |
|---|---|
| Population | `dev` at the size `data/manifests/gold_hashes.json` hashes. The pack manifest carries the same per-family gold hashes; a pack whose hashes differ from the tree's is stale and is not scored. `test_frozen` is never drawn from. |
| Random part | `N_RANDOM` items, allocated to families in proportion to the population, chosen by a keyed SHA-256 rank under `PACK_SEED`. It is the only part a rate or a bound is computed on. |
| Coverage part | Items added on purpose until each cell of family × (rule cited by the proof, year, subtask, difficulty, gold class of each reviewed field) holds `MIN_PER_CELL` items or all the population has. Reported as counts, never as a rate. |
| Fields reviewed | `primary_tax_brl`, the family's `TARGET_FIELDS`, and for T6 and T7 the six amounts in `TEMPORAL_COMPONENT_FIELDS`, which the T7 temporal decomposition reads. Gold fields no score reads are listed in the manifest as not reviewed. |
| Blinding | A reviewer receives `review_id`, the date, the prompt a model is shown, and the names of the fields. Family, subtask, difficulty, rule ids, proof, statute context and gold stay in `key.jsonl`, which is not sent. Each reviewer gets a different order. |
| Reviewers | At least `MIN_PROFESSIONAL_REVIEWERS`, each declaring `reviewer_kind: professional` and attesting blind and independent work. A file declaring `scripted_test_fixture` yields a report marked `not_a_professional_review` whose gate is closed. |
| Parsing | Strict. A response with a malformed amount, a code without its leading zero, an unknown or missing key or item is returned to the reviewer with the list of problems; nothing is repaired. |
| Import | `review-import` reads no gold. It takes a file only if it is UTF-8 without BOM, passes the strict parse, lists the items in the order of its slot's kit, declares `professional`, and carries a pseudonym that is not an e-mail address or registration number and differs from the other slot's. Pseudonyms are compared without case, character width or spacing; a pseudonym that is a long number with its separators removed is refused; and no free text of the file (an objection, a legal basis, a note, a convention's basis) may carry an e-mail address, a CRC or OAB registration number or a number written as a CPF. Bytes are copied unchanged, never over an existing response and never after the worksheet or report exists. `import_receipt.json` is rebuilt from the response files. |
| Orders and kits | `randomization_audit.json` and `kits.json` are pack files: the reviewer orders compared with reference permutations under the pack seed, and the SHA-256 of every kit file and of a byte-stable kit archive. `review-pack-check` fails if an order is flagged. A kit archive is the kit only if its bytes are the ones the tree writes; the same files under another date, compressed, with a comment or with an entry stored twice are not. |
| Agreement | Amounts within `ACCURACY_TOLERANCE_BRL`; other fields equal after the scorer's `_norm_field`. |
| Open item | Any item on which a reviewer differs from gold in a field, the reviewers differ from each other, a field has no answer, or a reviewer objects. |
| Resolution | The adjudication file is written after both responses are fixed and names their hashes. A verdict is `gold_right`, `gold_wrong` or `item_defective`, with a rationale, a legal basis, and a `DECISIONS.md` entry. | The file must be the worksheet the scorer rebuilds from the responses with only the verdict keys filled; each verdict carries each reviewer's own position and the file names its adjudicators. |
| Gold error | An open item not adjudicated `gold_right`; an item adjudicated `gold_right` on which a reviewer's own position is not `gold_right`; and any item fewer than the required reviewers examined blind, whatever its verdict. |
| Gate | One-sided 95% Clopper–Pearson upper bound on the random part's error share below `0.02`, computed in exact integer arithmetic and rounded up; and every open item and every convention a reviewer disputed resolved in a decision entry. No per-family value is registered. No reviewer free text names a rule id of the key, a subtask label, a task id or a repository file; nor a family, difficulty or cluster label of the key that no item prints, in any letter case. Every response the scorer reads meets the content rules of the Import row, read again by the scorer. The bound before resolution (`pooled_before_resolution`) and the finite-population reading are reported and are not the gate. |
| Conventions | Each reviewer is asked the two T6/T7 conventions of §3 (IBS rate in 2029–2032; CBS and IBS out of the ICMS and ISS base). A `discordo` blocks the gate until a decision entry resolves it. |

The values of the named constants and the bounds they imply are in `data/manifests/review_pack/manifest.json` (`sample`, `error_bound_design`); `tests/test_review_pack.py` rebuilds the pack and compares bytes. Reviewer answers, the adjudication and the report go under `data/review/` and nowhere else; the same test fails if a report is committed without the answers that rebuild it. The six T6/T7 per-tax amounts are reviewed because the T7 component-level decomposition reads them (§3).

The rows Import and Orders and kits, and the additions to Resolution, Gold error and Gate, were added by the `DECISIONS.md` entry D065 before any reviewer answered; `tests/test_review_hardening.py` checks them, and `data/manifests/review_dry_run.json` records negative controls on scripted files, which are not a review.

The sentences on pseudonym comparison and identifiers in the Import row, on archive bytes in Orders and kits, and on the other key labels and the content rules in Gate were added by `DECISIONS.md` D079, also before any reviewer answered. The same entry makes three things of the Resolution row exact and changes none: a `decision_ref` is the number in an entry's own heading, the worksheet comparison does not let a number stand for a boolean, and an adjudicator's pseudonym and the resolution's free texts are held to the Import row's identifier rules. The report's `gate.not_gated`, `resolution` and `intake` blocks are readings beside the gate; only `intake` enters it, through the check named above. Whether a report with a gold fix owed, an error in the coverage part or a split may be called passed is not registered (`ISSUES.md` issue 1). `tests/test_review_negative_controls.py` checks these.

## 11. Wave-2 Rehearsal Records (`src/contabench/rehearsal/`)

Added by `DECISIONS.md` D053. Nothing in this package sends a call.

- **Configuration** (`data/rehearsal/wave2_config.json`, `Wave2Config`): `split` is `val_cal` and cannot be another split. A provider record carries the name of the environment variable that holds its key, never a key, and a base URL without credentials or query. A model record carries the alias requested, `provider_model_allowed` (the exact strings the provider may return), `max_tokens`, `seeds`, `role` (`frontier` models enter a verdict, `reported` models do not) and a list price with an `https` source and the date it was read, or `null`. A budget is given with its source or not at all. Unknown keys are refused.
- **Plan** (`data/manifests/wave2_rehearsal_plan.json`, `make wave2-plan`): stages, calls per stage and path, the six prompt conditions with the hash of their wording, the C1 design, the next stage for every outcome of the decision function, the wording of NG4, NG5, NG6 and NG9, and the token readings. `make wave2-plan-check` and `tests/test_wave2_rehearsal.py` fail when it is stale.
- **Rehearsal row:** `model_id`, `condition`, `turn`, `seed`, `task_id`, `trajectory_id`, `wording_sha256`, `messages_sha256`, `raw_text`, `parent_response_id` (the first-turn response id on a second turn, else `null`), `mock`, and the `provenance` object of section 9. `checks.audit_rehearsal_rows` holds the rows to the configuration and the plan; a failed audit means no decision is read.
- **Dry run:** rows with `mock: true` are answers of a scripted function. They are never written under `results/`, are not result artifacts, and support no statement about a model.
- **Synthetic rehearsal** (`synthetic.py`, `data/manifests/wave2_synthetic_rehearsal.json`, `make wave2-synthetic`; added by `DECISIONS.md` D066): answers written from planted behaviours and read by the same parser, scorer, coverage gate, decision function and wording, with the total-level stale range under abstention, the era-held control reading and the calls walked beside them. Its rows are `mock: true`; the file states `calls_no_model` and is not a result artifact. The sum-every-listed-tax behaviour is the null control of stale minus anticipation and must end without a claim.
