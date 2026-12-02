# contabench — Pre-Registration Protocol (v1 Draft — Freeze Prior to Confirmatory `seed 999` Runs)

**Status:** Draft locked for Phase 0–3 verification. Tag `prereg-v1` ONLY AFTER Guard G-a (live 10,000-vector RFB differential-fuzz receipt + blinded 200-item Brazilian CPA audit $< 2\%$ error) is committed and **BEFORE** any LLM scores `test_frozen` (`seed 999`).

Once tagged `prereg-v1`, this document is frozen and never edited in place. Any post-freeze change is a dated `DECISIONS.md` entry with a reversal clause, and affected analyses are labeled exploratory.

---

## 1. Scientific Claim Under Test

`contabench` evaluates frontier and Portuguese-adapted LLMs on **bi-temporal Brazilian statutory tax reasoning (`as_of` 2025–2033)** across T1–T7, using a deterministic law-as-code engine whose CBS/IBS/Imposto Seletivo arithmetic is differential-fuzzed against Receita Federal's MIT-licensed `calculadora-rtc-regime-regular`, scored under statutory asymmetric fiscal penalties (**Lei 9.430/1996 art. 44**, 75% *multa de ofício*) and value-aware selective prediction.

---

## 2. Single Confirmatory Primary Endpoint

- **Primary Endpoint ($\Delta\text{EFL}_{\text{T7}}$):** Paired difference in `audit_strict` Normalized Expected Fiscal Loss ($\text{EFL}_{\text{bps}}$, $\gamma = 1.75$) on **T7 (5-Date Statutory Trajectories + Null-Flip Controls)** on `test_frozen` (`seed 999`) between the strongest **Arm 1b (Oracle-Statute Context)** model and **Arm 3 (Neuro-Symbolic Typed Rule-API)** — alongside Arm 1b's **Stale-Law Persistence rate ($\text{SLP}_{\text{1b}}$)** on post-2025 trajectory points — estimated via 10,000-resample paired cluster bootstrap over `trajectory_id` (seed 11).

All other families (T1–T6), cost profiles (`audit_strict_selic`, `self_correction`, `risk_adjusted`, `symmetric_l1`), calibration scores, and selective-prediction frontiers are pre-registered **secondary endpoints**, reported in full and never cherry-picked to declare primary support.

Two secondary families rest on conventions rather than law: T6 takes its IPI rate as a given input, and T5 prices defects with weights chosen for this benchmark (`CONTRACTS.md`, "Conventions That Are Not Law"). Their EFL is reported with that caveat.

---

## 3. Six Falsifiable Pre-Registered Hypotheses

Every hypothesis is publishable in either direction (honest negatives stay in the README and headline):

- **H1 (Knowledge-Conflict Dominance):** Under Arm 1b (compiled statute text of every rule the task family can need, in context; see D009), frontier models exhibit $\text{SLP}_{\text{1b}} > 10\%$ on T7 post-2025 transitions (95% cluster-bootstrap lower bound $> 10\%$).
  - *If falsified:* Publish as evidence that verbatim statutory context overcomes pre-reform parametric priors.
- **H2 (Temporal Error Asymmetry — SLP vs. FFO):** Moving from Arm 0 (Closed-Book) to Arm 1b (Oracle-Statute) significantly reduces $\text{SLP}$ ($\Delta\text{SLP} < 0$) while significantly increasing False-Flip Over-Correction on null-flip controls ($\Delta\text{FFO} > 0$, Holm-adjusted $p < 0.05$).
- **H3 (Statutory Cliff Discontinuity):** $\text{EFL}_{\text{bps}}$ spikes by $\ge 2.0\times$ in `boundary_cliff` strata ($\pm 2\%$ around Fator R $= 28\%$, Simples R$ 3.6M sublimite, 2026 art. 348 waiver, LC 214 Annex boundaries) relative to `interior` strata.
- **H4 (Off-the-Shelf Selective Prediction Failure under Penalty Asymmetry):** Under `audit_strict` ($\gamma = 1.75$) and $c_{\text{CPA}} = \text{R\$ 150}$, zero-shot verbalized confidence yields $\text{NEV} \le 0$ for $> 50\%$ of tested models, whereas `val_cal`-recalibrated value-aware Chow abstention achieves $\text{NEV} > 0$ (Holm-adjusted $p < 0.01$).
  - *Definitions (`DECISIONS.md` D058; one implementation, `src/contabench/analysis/selective.py`):* $\text{NEV} = \min(\text{EL}(\text{never\_abstain}), \text{EL}(\text{always\_abstain})) - \text{EL}(\text{policy})$, per item in BRL, mean over items.
  - *Abstention rule:* an answer with `abstain: true` is reviewed at $c_{\text{CPA}}$ under every policy, because the parser keeps no amount for it. What it would have cost unreviewed is unknown, so $\text{EL}(\text{never\_abstain})$ and NEV are a range: low when the dropped answers are taken as right, high when they are taken as zero declarations. An unparseable answer is a zero declaration (Guard G-e) and is never treated as an abstention. An answer with no stated confidence is escalated by the Chow policy and is never given a confidence.
  - *Zero-shot half:* the policy is the model's answers as given; its own `abstain` is the only escalation and no threshold is applied to its confidence. A model counts toward the $> 50\%$ when the high end of its NEV range is $\le 0$. A model whose range straddles zero is in the denominator and not in the count.
  - *Recalibrated half:* the Chow policy is fitted on `val_cal` answers that carry an amount and a stated confidence (`fit_val_cal_policy`) and applied to the same test answers. The test is an intersection-union test: the policy's per-item loss against never-abstain (at its low reference) and against always-abstain, each a one-sided $t$-test on cluster means with the cluster as the unit; the p-value is the larger of the two. It is Holm-adjusted across the tested models at $0.01$, and the low end of the NEV range must be above zero. The half holds when it holds for every tested model; a model with fewer than two clusters has no test and fails it.
  - *If falsified:* report which half failed and for which models. If more than half of the models have a zero-shot range that straddles zero, the first half is reported as not identified, not as supported or refuted.
- **H5 (Asymmetry-Driven Ranking Reversal):** Kendall's $\tau$ between unweighted exact accuracy and $\text{EFL}_{\text{bps}}$ decreases monotonically as penalty asymmetry $\gamma$ increases across $\{1.00, 1.75, 2.05, 3.43\}$, producing at least one statistically significant pairwise rank reversal (95% cluster-bootstrap CI excluding 0).
- **H6 (Anchor Contamination) — SUSPENDED, not testable as built (`DECISIONS.md` D006):** no public CFC item has been ingested and Anchor A is in no split. Original text: On Anchor A, models exhibit a statistically significant drop $\Delta_{\text{contam}} = \text{Acc}(\text{canonical}) - \text{Acc}(\text{perturbed}) > 0$ (95% paired CI excluding 0).

---

### Descriptive Diagnostic Outside the Hypotheses: T1-Real (`DECISIONS.md` D016)

Real classification rulings from RFB's Ceclam compendium (`data/cosit/ceclam_rulings.jsonl`), scored closed-book by `contabench eval-t1-real`. It is not a seventh hypothesis and no claim rests on it.

- **Items:** rulings numbered 2023 or later whose description does not state a code; one ruling per cluster of near-identical goods; split by hash of the description (50% `dev`, 25% `val_cal`, 25% `test_frozen`).
- **Metric:** share of answers agreeing with the ruling at 2, 4, 6 and 8 digits, with cluster-bootstrap 95% intervals. No tax amount exists, so no EFL.
- **Strata:** rulings numbered 2025 against those numbered 2023–2024, reported side by side. The 2025 rulings predate the training cutoff of current models and the two strata differ in product mix, so a gap between them is not evidence about contamination in either direction.

## 4. Matched Conditions & Variance Protocol

1. **Identical frozen test pool (`seed 999`):** Scored once per model-arm; signatures committed before scoring.
2. **Matched decode & tool budgets:** Identical max tokens, temperature schedule, and tool budgets across arms; unparseable JSON outputs scored strictly as wrong (`parsed_ok=False`), never silently repaired (Guard G-e).
3. **Three-way variance decomposition (never conflated):**
   - Cluster-robust paired bootstrap ($B = 10{,}000$, seed 11) + Design Effect (`DEFF`);
   - Decoding spread across $S = 3$ seeds + $P = 3$ legal prompt paraphrases on a 20% diagnostic stratum (reporting median, mean, and worst-run tail). Runs are at temperature 0, so the seeds capture the provider's run-to-run variation on fixed items, not sampling spread (`DECISIONS.md` D019);
   - Phase 2 RLVR (`T8`): $\ge 3$ independent training seeds evaluated at **$\text{mean} - 1\text{ SD}$**.

---

## 5. Mandatory Guard Conditions (All Must Hold)

- **G-a (Oracle Fidelity):** 0.00 BRL discrepancy on CBS, IBS and Imposto Seletivo (`vBC`, `vIS`, `vCBS`, `vIBS`, `pRedAliq`) across 10,000 live differential-fuzz vectors vs the pinned RFB MIT `calculadora-rtc-regime-regular`, with a negative control that must be caught (`data/manifests/rfb_diff_fuzz_receipt.json`, bound to the engine source by `tests/test_rfb_receipt.py`). The RFB calculators do not compute legacy ICMS/ISS/PIS/COFINS/IPI, the Simples Nacional DAS, ISS situs/withholding or credit appropriation; for those the only fidelity evidence is the blinded 200-item Brazilian CPA audit (error rate $< 2\%$) plus worked statutory examples.
- **G-b (Near-Duplicate Hygiene):** Zero signature overlap and zero overlap of the decision tuple (family, date, rate schedule, every fact except names and document identifiers) between (`dev` $\cup$ `val_cal`) and `test_frozen`. The share of test items whose non-monetary configuration also occurs in dev/calibration, and the MinHash similarity of rendered prompts, are reported in `data/manifests/leak_probe.json` and not gated: all prompts share one template (`DECISIONS.md` D007).
- **G-c (Floor Sanity):** Trivial floors (`stale_law`, `zero_tax_floor`, `flag_everything`, `schema_only`, `always_abstain`) never beat `oracle_engine` on `audit_strict`.
- **G-d (Citation Resolution):** $\ge 95\%$ of Arm 1b/3 cited `rule_id`s resolve in `DEFAULT_REGISTRY`. Citation F1 is not computed for Arm 0 or Arm 1a, where the rule ids are never shown (D010).
- **Accuracy tolerance:** an answer is correct within R$ 0.05 of gold on `primary_tax_brl`; the centavo-exact share is reported beside it (D010, closes D005).
- **G-e (Parse Discipline):** Zero silent JSON repair; raw parse-failure rate reported per model.
- **G-f (`assay` Audit Gate — Phase 2):** Zero unresolved `CRITICAL` defects in `audit/assay_card.json`.
