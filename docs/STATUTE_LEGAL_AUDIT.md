# Legal and source audit of the statute corpus and the transition rules (wave 5)

Recorded by `DECISIONS.md` D116 and `ISSUES.md` issue 32; finding L5 was narrowed by D131. Every count below is in
`data/manifests/statute_legal_audit.json`, written by `scripts/statute_legal_audit.py`
(`make statute-legal-audit`) and held to the tree by `tests/test_statute_legal_audit.py`. The
script reads the committed corpus, the committed Planalto archive, the registry and the engine,
and generates `dev` and `val_cal`. It builds no `test_frozen` item, calls no model and fetches
nothing.

This is a reading by an engineer of committed text, not a professional review (`ISSUES.md`
issue 1). **The audit changed no excerpt, rule, date, citation or gold value.** Finding L1 was
corrected later by `DECISIONS.md` D130, which rebuilt six excerpts, and D131 narrowed the
registry wordings of L5, as that finding says below; L2 to L4 stand as recorded. No statute text was
typed: every wording quoted in the manifest is read from `data/statutes/corpus.json` or from a
page under `data/planalto_archive/`.

## What was read

The excerpts of the fifteen rules in the T6/T7 context and of
`LC87_ART13_IS_IN_ICMS_BASE_2027`, against `src/contabench/rules/transition.py` and the
registry rows that cite them; the archived EC 132/2023 page for constitutional wording the
corpus does not excerpt; every excerpt for lines that carry an editorial note and no wording.

## Checked and consistent

`constants_against_excerpts` in the manifest: each transition figure the engine fixes is stated
by a phrase of the excerpt printed under the rule that cites it (the 2026 test rates and the
waiver, the 2027–2028 IBS rates and the CBS reduction, the four ADCT art. 128 proportions, the
2033 extinction, the Imposto Seletivo inside the ICMS base from 2027 and ICMS outside the
Imposto Seletivo base through 2032, the legacy taxes and IPI outside the IBS/CBS base, the
PIS/COFINS rates, the ICMS exclusion). The inciso numbers in the citation of
`STF_TEMA69_ICMS_EX_PIS_COFINS` are the ones the compiled pages print. The two declared
conventions (`CONTRACTS.md` §3) are as declared: no excerpt states the 2029–2032 IBS factor.

## Findings

**L1. A note of lapsed wording is printed above wording in force (excerpt quality; T6, T7
context).** The compiled pages of Lei 10.637/2002 and Lei 10.833/2003 print the struck-through
wording of a lapsed provisional measure followed by the link "Vigência encerrada". The builder
drops the struck wording and keeps the link, so in the excerpt of
`STF_TEMA69_ICMS_EX_PIS_COFINS` the note stands alone on the line above three incisos in force
in each law, one of them the exclusion of ICMS from the base, which is the rule the excerpt is
there for. A reader of the context can take the note as saying the exclusion ended.
`note_only_lines` counts these lines, names the line under each, and checks that each has a
struck origin in the archived page. The same block counts revoked provisions kept as a note
without their number (`(Revogado pela ...)`), which include the lines after the caput of
Lei 9.718/1998 art. 8 under a locator that says "caput".

*Corrected by `DECISIONS.md` D130.* `scripts/statute_text.py` now leaves out a line of the page
when struck-through wording was removed from it and no letter or digit is left outside a link:
the paragraph is the struck wording and its note. The rule reads the markup and never the words
of a note. `note_only_lines.dropped_by_the_builder` counts the lines left out of each archived
page and prints every distinct text, and `tests/test_statute_struck_notes.py` holds that the
text of each page is the earlier text less those lines and that no article boundary moved. The
corpus was rebuilt from the two committed archives (`scripts/build_statute_corpus.py
--from-archive`) and the same bytes came out of the raw caches; six excerpts lost lines and
nothing else in the corpus changed. `note_only_lines.excerpts` now lists what is left: a
`(Revogado pela ...)` line whose paragraph in the page has no struck wording of its own (it
closes the Anexo V excerpt of LC 123/2006, printed under two rules). The rule does not reach
it, by design: a note with nothing struck on its line cannot be tied to struck wording by the
markup alone, and the wider rule that would reach it also removes a note of a table in force
from the LC 214/2025 page.

**L2. IPI and Imposto Seletivo are both charged on one operation from 2033 (engine; no
generated item).** ADCT art. 126, III, "b", printed under `LC214_2027_CBS_FULL_PIS_EXTINCT`,
says IPI does not apply cumulatively with the Imposto Seletivo. With `is_zfm_protected_ipi`
true and a selective category, the engine refuses the pair in 2027–2032 when ICMS is due and
charges both when no ICMS is due. `engine_against_text.ipi_and_imposto_seletivo_together_2033`
has the amounts; `generated_items` shows no item of `dev` or `val_cal` has the pair (T6 and T7
fix the flag to false).

**L3. An exported good in the extraction category pays no Imposto Seletivo (engine; no
generated item; wording not in the corpus).** The export branch returns zero for every tax
before the selective category is read. The archived EC 132/2023 page has art. 153 § 6º, VII:
on extraction the tax is charged whatever the destination. `mineral_extraction` is a category
of the default `RateSchedule`. No item of `dev` or `val_cal` is an export with a selective
category, and `EXPORT_IMMUNITY_ALL_REGIMES` cites nothing on the Imposto Seletivo.

**L4. Through 2026 a personal-consumption purchase loses its legacy credit with no rule cited
(gold; T6).** `LC214_ART57_PERSONAL_CONSUMPTION` is valid from 2027-01-01. In 2025 and 2026 the
engine also sets `recoverable_credit_brl` to zero when `is_personal_consumption` is true, and
adds no proof step. `generated_items` counts, per split, the T6 items where the gold credit
moves with the flag and no step cites a rule for it. Whether the legacy non-cumulative regimes
deny that credit is a legal question no excerpt in the corpus answers; it goes to the
professional review.

After D129: the Planalto archive was read as well as the corpus. `docs/L4_REVIEW_PACKET.md`
names each item, prints the archived lines on a legacy credit, and lists the owner's options.
No citation was added and no gold moved; the finding stands.

**L5. Registry wording wider than the excerpt (metadata; narrowed by D131).** As D116 found
it: the summary of `EC132_ADCT128_STEPDOWN_2029_2032` worded the IBS ramp as part of what ADCT
art. 128 says, and the excerpt does not name IBS; the citation of `EC132_2033_FULL_DUAL_VAT`
named LC 214/2025 without an article; the citation of `LC214_REDUCED_RATES_ANNEXES` ran over
arts. 125–148 and fifteen annexes, and the corpus holds arts. 125–128 under the rule and
annexes only in the T1 context. `DECISIONS.md` D131 narrowed the three, the summary of
`EC132_2033_FULL_DUAL_VAT` and the citation of `LC214_ART47_SPLIT_PAYMENT_CREDIT` (which named
arts. 31–35, not in the corpus, and not the excerpted art. 27). The wordings before and after,
and what moved in `dev` and `val_cal` (citation strings of proof steps and item context lines;
no gold value, fact or prompt), are in `data/manifests/l5_citation_gold_diff.json`. A citation
is printed in a statute-arm context as the heading of its rule and is part of every proof step,
so the gold hashes moved; a rule summary is a line of an item's `statute_context` and is not
printed in a prompt.

`registry_against_excerpts.citation_coverage` in the manifest reads every citation of the
registry against the locators of its excerpts (`scripts/citation_coverage.py`,
`tests/test_citation_coverage.py`). Still open, by its count: four rules outside the transition
cite text that no excerpt of their context holds, and the citation of
`LC214_ART409_IMPOSTO_SELETIVO` names one paragraph excerpted under another rule of the same
contexts. Also open: in a T6 or T7 item dated 2033 or later, the step that carries the citation
of `EC132_2033_FULL_DUAL_VAT` outputs the CBS and IBS amounts, and its excerpt states the
extinction of ICMS and ISS only. The reader compares locators, not wording.

## L2 and L3 since D128

The two engine pairs are put to the operator in `docs/SELECTIVE_PAIRS_OPERATOR_PACKET.md`, with
the archived wording, every policy the engine could take and what each returns
(`data/manifests/selective_pair_decision_packages.json`). One correction to L2 as worded above:
the engine also charges both taxes in 2027–2032 when the item's ICMS rate is zero. Neither
finding is decided or corrected there.

## Not read

The Simples, ISS, T1 and T2 excerpts beyond the note-line scan; the documents that are not
Planalto pages (no committed source bytes); LC 214/2025 outside the articles the corpus
excerpts; any source outside the tree.
