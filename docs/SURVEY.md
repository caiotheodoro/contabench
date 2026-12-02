# Survey skeleton: prior art and where contabench sits

**Status: skeleton, not a related-work section.** It fixes which works are on the table, what
each is known to say, and which claims contabench may and may not make against them. Nothing
here is a result. The paper's related-work section is written from this file after the gates
in `docs/CLAIMS.md` pass; `DECISIONS.md` D031 records why it exists before the freeze.

## How this file is built

- `data/prior_art/sources.json` is the hand-kept list of identifiers, with an area, an optional
  short name and optional verbatim quotes.
- `scripts/build_prior_art.py --fetch` asks the arXiv API and the Crossref API for every
  identifier and writes `data/prior_art/registry.json`. Titles, authors, dates, arXiv comment
  fields and abstracts in this file come from that registry; none is typed.
- A short name must occur in the fetched title or abstract, and a quote must be a substring of
  the fetched abstract. `tests/test_positioning.py` fails otherwise.
- The blocks between `BEGIN GENERATED` and `END GENERATED` are rewritten by
  `scripts/build_prior_art.py`; do not edit them.

<!-- BEGIN GENERATED: retrieval-stamp -->
Metadata retrieved 2026-12-01 from https://export.arxiv.org/api/query and https://api.crossref.org/works.
<!-- END GENERATED: retrieval-stamp -->

## Limits of the evidence

- **Read depth.** Every work is registered at read depth `abstract`. No statement in this file
  rests on a full text. A fact taken from a full text later needs `read_depth: full_text` and a
  page or section locator in `sources.json`.
- **Numbers.** This file's hand-written text carries no figure from another paper. A figure
  quoted later must sit inside a verbatim abstract quote or come with a full-text locator.
- **Venues.** The register prints each arXiv comment field as the authors wrote it. No venue
  was checked against proceedings, so hand-written text names none.
- **How the list was assembled.** The candidate identifiers came from an exploratory search
  whose queries and hit lists are not in this tree. This build verified that each identifier
  resolves and fetched its metadata. The list is therefore a set of confirmed works, not a
  documented systematic review.
- **Absence.** A statement that something was not found means exactly the recorded queries in
  the table below returned nothing on the retrieval date. Proceedings, preprint servers other
  than arXiv, Portuguese-language venues and code repositories were not searched.
- **One source unread.** Crossref returns no abstract for DOI 10.1007/978-3-031-79029-4_32; its
  tasks are unknown here, which is one reason [C-RET-FIRST-BRAZILIAN] is retired.

## Register of works

<!-- BEGIN GENERATED: prior-art-register -->
#### Temporal validity of law: which version governs at a date

| Work | Authors | Title | First posted | Read | Venue note in the arXiv comment (unverified) |
|---|---|---|---|---|---|
| arXiv:2605.23497 | Max Prior, Andreas Schultz, Matthias Grabmair | Asking For An Old Friend: Diagnosing and Mitigating Temporal Failure Modes in LLM-based Statutory Question Answering | 2026-05-22 | abstract | Accepted as full paper at ICAIL 2026. Nominated for the Best Paper Award |
| LegalSearch-R1 (arXiv:2605.25920) | Wei Fan and 10 others | Can LLMs Time Travel? Enhancing Temporal Consistency in Legal Agentic Search through Reinforcement Learning | 2026-05-25 | abstract | Accepted by EMNLP NLLP 2026 |
| TIDE (arXiv:2608.08512) | Mahbub E Sobhani and 6 others | Time Present and Time Past: Benchmarking Large Language Models on Temporally Evolving Document Understanding | 2026-08-09 | abstract | none |
| LexKairos (arXiv:2608.09106) | Chenyang Li and 4 others | LexKairos: Benchmarking Legal Temporal Capabilities in LLMs | 2026-08-10 | abstract | 15 pages, 5 figures |
| FiscalQA Pro (arXiv:2608.09393) | Rose Cymbler, Daniel Guez, Laurent Fabre | Temporal Misgrounding in Legal RAG: A Versioned-Corpus Benchmark for French Tax Law | 2026-08-10 | abstract | 13 pages, 1 figure, 4 tables. Accepted at the ICML 2026 Workshop on AI for Law (AI4Law), Seoul. Code and data: https://github.com/rosecymbler/fiscal-fr-bench |
| TALD-Bench (arXiv:2608.14610) | Yiqian Huang and 9 others | When Do LLMs Apply the Wrong Law? Diagnosing LLM Failures in Temporal Legal Reasoning | 2026-07-08 | abstract | none |
| arXiv:2608.21409 | Lorenzo Molfetta and 5 others | Sycophants in the Courtroom: Are LLMs Fragile to Juridical Authority and Evolving Legal Standards? | 2026-08-10 | abstract | Please cite the definitive, peer-reviewed version of this article published in the Proceedings of the 64th Annual Meeting of the Association for Computational Linguistics (Volume 1: Long Papers), edited by Maria Liakata et al., Association for Computational Linguistics, pp. 10865-10886, 2026. DOI: https://doi.org/10.18653/v1/2026.acl-long.497 |
| NitiBench+ (arXiv:2611.03576) | Pawitsapak Akarajaradwong, Sarana Nutanong, Chompakorn Chaksangchaichot | NitiBench+: A Temporal Thai Legal Question Answering Benchmark Across 17 Domains | 2026-11-02 | abstract | Under review |

#### Temporal knowledge and conflict between parametric and supplied knowledge, outside law

| Work | Authors | Title | First posted | Read | Venue note in the arXiv comment (unverified) |
|---|---|---|---|---|---|
| arXiv:2106.15110 | Bhuwan Dhingra and 5 others | Time-Aware Language Models as Temporal Knowledge Bases | 2021-06-29 | abstract | Version accepted to TACL |
| arXiv:2109.05052 | Shayne Longpre and 5 others | Entity-Based Knowledge Conflicts in Question Answering | 2021-09-10 | abstract | Accepted to Empirical Methods in Natural Language Processing (EMNLP) 2021 |
| arXiv:2403.12958 | Jeffrey Cheng and 5 others | Dated Data: Tracing Knowledge Cutoffs in Large Language Models | 2024-03-19 | abstract | none |
| ClashEval (arXiv:2404.10198) | Kevin Wu, Eric Wu, James Zou | ClashEval: Quantifying the tug-of-war between an LLM's internal prior and external evidence | 2024-04-16 | abstract | Revised June 9 2024 |
| arXiv:2408.12076 | Zhaochen Su and 8 others | ConflictBank: A Benchmark for Evaluating the Influence of Knowledge Conflicts in LLM | 2024-08-22 | abstract | Under Review |
| evolveQA (arXiv:2510.19172) | Nishanth Sridhar Nakshatri and 5 others | When Facts Change: Probing LLMs on Evolving Knowledge with evolveQA | 2025-10-22 | abstract | Under submission |

#### Priced error, abstention and uncertainty reporting

| Work | Authors | Title | First posted | Read | Venue note in the arXiv comment (unverified) |
|---|---|---|---|---|---|
| arXiv:2407.18418 | Bingbing Wen and 6 others | Know Your Limits: A Survey of Abstention in Large Language Models | 2024-07-25 | abstract | TACL 2024 |
| arXiv:2409.18645 | T. Y. S. S. Santosh and 3 others | The Craft of Selective Prediction: Towards Reliable Case Outcome Classification -- An Empirical Study on European Court of Human Rights Cases | 2024-09-27 | abstract | Accepted to EMNLP Findings |
| arXiv:2411.00640 | Evan Miller | Adding Error Bars to Evals: A Statistical Approach to Language Model Evaluations | 2024-11-01 | abstract | 14 pages |
| AbstentionBench (arXiv:2506.09038) | Polina Kirichenko and 3 others | AbstentionBench: Reasoning LLMs Fail on Unanswerable Questions | 2025-06-10 | abstract | none |
| arXiv:2508.21051 | William Jurayj, Nils Holzenberger, Benjamin Van Durme | Language Models and Logic Programs for Trustworthy Tax Reasoning | 2025-08-28 | abstract | Accepted to AAAI 2026 |
| evalci (arXiv:2607.04429) | Shreyas K Chandrahas | evalci: A Python Library for Statistically Rigorous Comparison of Language Model Evaluations | 2026-07-05 | abstract | 7 pages, 1 figure. Software: https://pypi.org/project/evalci/ (source: https://github.com/Shreyaskc/evalci, Zenodo DOI: 10.5281/zenodo.21201815) |
| arXiv:2609.05928 | Albert Sadowski, Jarosław A. Chudziak | Solving versus Verifying: Catching Contradictions in Tax Reasoning Systems | 2026-09-05 | abstract | Accepted for the 38th IEEE International Conference on Tools with Artificial Intelligence (ICTAI 2026) |

#### Executable law, statutory-reasoning benchmarks and testing of legal software

| Work | Authors | Title | First posted | Read | Venue note in the arXiv comment (unverified) |
|---|---|---|---|---|---|
| arXiv:2005.05257 | Nils Holzenberger, Andrew Blair-Stanek, Benjamin Van Durme | A Dataset for Statutory Reasoning in Tax Law Entailment and Question Answering | 2020-05-11 | abstract | none |
| Mlang (arXiv:2011.07966) | Denis Merigoux, Raphaël Monat, Jonathan Protzenko | A Modern Compiler for the French Tax Code | 2020-11-16 | abstract | none |
| Catala (arXiv:2103.03198) | Denis Merigoux, Nicolas Chataing, Jonathan Protzenko | Catala: A Programming Language for the Law | 2021-03-04 | abstract | none |
| arXiv:2105.07903 | Nils Holzenberger, Benjamin Van Durme | Factoring Statutory Reasoning as Language Understanding Challenges | 2021-05-17 | abstract | 18 pages, 3 figures. To appear in ACL 2021 |
| arXiv:2205.04998 | Saeid Tizpaz-Niari and 5 others | Metamorphic Testing and Debugging of Tax Preparation Software | 2022-05-10 | abstract | 2023 IEEE/ACM 45th International Conference on Software Engineering: Software Engineering in Society (ICSE-SEIS) |
| arXiv:2302.06100 | Andrew Blair-Stanek, Nils Holzenberger, Benjamin Van Durme | Can GPT-3 Perform Statutory Reasoning? | 2023-02-13 | abstract | 10 pages |
| arXiv:2309.09992 | Andrew Blair-Stanek, Nils Holzenberger, Benjamin Van Durme | OpenAI Cribbed Our Tax Example, But Can GPT-4 Really Do Tax? | 2023-09-15 | abstract | 5 pages |
| arXiv:2311.11979 | Dananjay Srinivas and 4 others | On the Potential and Limitations of Few-Shot In-Context Learning to Generate Metamorphic Specifications for Tax Preparation Software | 2023-11-20 | abstract | Accepted to the Proceedings of the Natural Legal Language Processing Workshop, EMNLP 2023 |
| arXiv:2403.08935 | Raphaël Monat, Aymeric Fromherz, Denis Merigoux | Formalizing Date Arithmetic and Statically Detecting Ambiguities for the Law | 2024-03-13 | abstract | 30 pages |
| arXiv:2409.16140 | Saeid Tizpaz-Niari, Shiva Darian, Ashutosh Trivedi | Metamorphic Debugging for Accountable Software | 2024-09-24 | abstract | In the 3rd International Workshop on Programming Languages and the Law (ProLaLa'24) |
| CUTECat (arXiv:2410.18212) | Pierre Goutagny, Aymeric Fromherz, Raphaël Monat | CUTECat: Concolic Execution for Computational Law | 2024-10-23 | abstract | none |
| RuleArena (arXiv:2412.08972) | Ruiwen Zhou and 6 others | RuleArena: A Benchmark for Rule-Guided Reasoning with LLMs in Real-World Scenarios | 2024-12-12 | abstract | ACL 2025 Main Conference |
| arXiv:2504.18693 | Sina Gogani-Khiabani and 4 others | Technical Challenges in Maintaining Tax Prep Software with Large Language Models | 2025-04-25 | abstract | Accepted to 14th Annual IRS/TPC Joint Research Conference on Tax Administration (IRS-TPC 2024) |
| arXiv:2505.00039 | Hudson de Martim | An Ontology-Driven Graph RAG for Legal Norms: A Structural, Temporal, and Deterministic Approach | 2025-04-29 | abstract | Major revision for clarity and academic precision. Updated title and abstract. Refined core terminology, contributions, related work, and shifted the implementation to a conceptual architecture. Added new arguments to strengthen the paper's thesis |
| arXiv:2506.07853 | Hudson de Martim | Modeling the Diachronic Evolution of Legal Norms: An LRMoo-Based, Component-Level, Event-Centric Approach to Legal Knowledge Graphs | 2025-06-09 | abstract | Revised version. Refined ontological modeling of legislative events (adopted F27/E64 joint typing over E11). Introduced technical distinctions for bitemporal modeling in legal knowledge graphs and enriched the critical analysis of related standards in Section 2 |
| TaxCalcBench (arXiv:2507.16126) | Michael R. Bock and 3 others | TaxCalcBench: Evaluating Frontier Models on the Tax Calculation Task | 2025-07-22 | abstract | none |
| arXiv:2509.13471 | Sina Gogani-Khiabani and 3 others | An LLM Agentic Approach for Legal-Critical Software: A Case Study for Tax Prep Software | 2025-09-16 | abstract | To appear at ICSE 26. 12 pages |
| arXiv:2510.06002 | Hudson de Martim | Deterministic Legal Agents: A Canonical Primitive API for Auditable Reasoning over Temporal Knowledge Graphs | 2025-10-07 | abstract | Substantially revised version consolidating the paper as a formal SAT-Graph API specification: clarifies Probability Isolation and post-anchoring determinism, broadens semantic anchoring to open and thematic legal queries, refines the data models and temporal primitives, and strengthens the use cases, limitations, and bibliography |
| arXiv:2511.11954 | Borchuluun Yadamsuren, Steven Keith Platt, Miguel Diaz | LLM-Assisted Formalization Enables Deterministic Detection of Statutory Inconsistency in the Internal Revenue Code | 2025-11-15 | abstract | 29 pages, 3 appendices with Prolog code and full codebase available at: https://github.com/borchuluun/section121-inconsistency-detection |
| DeonticBench (arXiv:2604.04443) | Guangyao Dou and 6 others | DeonticBench: A Benchmark for Reasoning over Rules | 2026-04-06 | abstract | none |
| arXiv:2605.16052 | Parisa Kordjamshidi and 4 others | Reasoners or Translators? Contamination-aware Evaluation and Neuro-Symbolic Robustness in Tax Law | 2026-05-15 | abstract | none |
| arXiv:2606.23913 | Armin Heydari, Torben Leowald | Closing the Loop: Formally Verified Law as a Reward Signal for Self-Improving Legal AI | 2026-06-22 | abstract | 14 pages, no figures |
| Law&Order (arXiv:2610.02792) | Sophia Simeng Han and 4 others | Law And Order: Tax Law Autoformalization | 2026-10-02 | abstract | none |

#### Brazilian and Portuguese-language legal and tax work

| Work | Authors | Title | First posted | Read | Venue note in the arXiv comment (unverified) |
|---|---|---|---|---|---|
| SLIM-RAFT (arXiv:2408.03936) | Vinícius Di Oliveira and 4 others | SLIM-RAFT: A Novel Fine-Tuning Approach to Improve Cross-Linguistic Performance for Mercosur Common Nomenclature | 2024-08-07 | abstract | 13 pages, 1 figure, to be publish in International Conference on Web Information Systems and Technologies - WEBIST 2024 proceedings |
| LegalBench.PT (arXiv:2502.16357) | Beatriz Canaverde and 3 others | LegalBench.PT: A Benchmark for Portuguese Law | 2025-02-22 | abstract | none |
| JurisTCU (arXiv:2503.08379) | Leandro Carísio Fernandes and 4 others | JurisTCU: A Brazilian Portuguese Information Retrieval Dataset with Query Relevance Judgments | 2025-03-11 | abstract | 23 pages |
| BR-TaxQA-R (arXiv:2505.15916) | Juvenal Domingos Júnior and 8 others | BR-TaxQA-R: A Dataset for Question Answering with References for Brazilian Personal Income Tax Law, including case law | 2025-05-21 | abstract | none |
| LegalBench-BR (arXiv:2604.18878) | Pedro Barbosa de Carvalho Neto | LegalBench-BR: A Benchmark for Evaluating Large Language Models on Brazilian Legal Decision Classification | 2026-04-20 | abstract | 8 pages, 1 figure. Preprint. First public benchmark for Brazilian legal text classification. Dataset and model available on Hugging Face |
| DOI 10.1007/978-3-031-79029-4_32 | João Paulo Cavalcante Presa, Celso Gonçalves Camilo Junior, Sávio Salvarino Teles de Oliveira | Evaluating Large Language Models for Tax Law Reasoning | 2025 | abstract | Lecture Notes in Computer Science Intelligent Systems |
| DOI 10.16930/2237-7662202435251 | Crislaine de Fátima Gonçalves Godke and 4 others | Sucesso ou Fracasso? desempenho do ChatGPT nas habilidades conceituais, procedimentais e atitudinais do exame de suficiência do CFC | 2024-11-22 | abstract | Revista Catarinense da Ciência Contábil |
| DOI 10.3390/bdcc6010008 | Roberta Rodrigues de Lima and 5 others | An Empirical Comparison of Portuguese and Multilingual BERT Models for Auto-Classification of NCM Codes in International Trade | 2022-01-10 | abstract | Big Data and Cognitive Computing |

#### Tariff and product-code classification

| Work | Authors | Title | First posted | Read | Venue note in the arXiv comment (unverified) |
|---|---|---|---|---|---|
| arXiv:2507.10880 | Souvik Nath, Sumit Wadhwa, Luis Perez | Domain-Adaptive Small Language Models for Structured Tax Code Prediction | 2025-07-15 | abstract | 8 pages, 3 figures, 4 tables. v3: added related work, ablation study, and cost analysis. This work has been submitted to the IEEE for possible publication |
| ATLAS (arXiv:2509.18400) | Pritish Yuvraj, Siva Devarakonda | ATLAS: Benchmarking and Adapting LLMs for Global Trade via Harmonized Tariff Code Classification | 2025-09-22 | abstract | none |
| HSCodeComp (arXiv:2510.19631) | Yiqian Yang and 8 others | HSCodeComp: A Realistic and Expert-level Benchmark for Deep Search Agents in Hierarchical Rule Application | 2025-10-22 | abstract | none |
| Taxon (arXiv:2601.08418) | Jihang Li and 6 others | Taxon: Hierarchical Tax Code Prediction with Semantically Aligned LLM Expert Guidance | 2026-01-13 | abstract | none |
| arXiv:2606.16987 | Truong Thanh Hung Nguyen and 7 others | Consensus-based Agentic Large Language Model Framework for Harmonized Tariff Schedule Code Classification | 2026-06-15 | abstract | Accepted at the 3rd International Conference of Resilience by Technology and Design (RTD 2026) |
| arXiv:2607.10588 | Siyu Wang, Wei Tan, Lulu Chen | Constraint-Aware Hierarchical Search for Regulation-Driven Fine-Grained Classification | 2026-07-12 | abstract | none |
| arXiv:2608.04464 | Minseop Kim and 3 others | Trie Constraints and Hierarchy-Aware Semantic Alignment for HS Code Prediction with Small Language Models | 2026-08-05 | abstract | none |

#### Tax benchmarks and studies in other jurisdictions

| Work | Authors | Title | First posted | Read | Venue note in the arXiv comment (unverified) |
|---|---|---|---|---|---|
| arXiv:2306.07075 | John J. Nay and 8 others | Large Language Models as Tax Attorneys: A Case Study in Legal Capabilities Emergence | 2023-06-12 | abstract | none |
| arXiv:2503.03444 | Eunkyung Choi and 7 others | Taxation Perspectives from Large Language Models: A Case Study on Additional Tax Penalties | 2025-03-05 | abstract | 9 pages |
| arXiv:2507.08468 | Marina Luketina, Andrea Benkel, Christoph G. Schuetz | Using Large Language Models for Legal Decision-Making in Austrian Value-Added Tax Law: A Comparative Study | 2025-07-11 | abstract | 43 pages, 5 figures, 6 tables. Published open access in Journal of Business Analytics under a CC BY-NC-ND 4.0 license. Author's accepted manuscript (incorporating peer-review changes) |
| arXiv:2508.20097 | Andrew Blair-Stanek, Nils Holzenberger, Benjamin Van Durme | Can LLMs Identify Tax Abuse? | 2025-08-10 | abstract | 9 pages |
| SteuerLLM (arXiv:2602.11081) | Sebastian Wind and 10 others | SteuerLLM: Local specialized large language model for German tax law analysis | 2026-02-11 | abstract | none |
| TaxPraBen (arXiv:2604.08948) | Gang Hu and 7 others | TaxPraBen: A Scalable Benchmark for Structured Evaluation of LLMs in Chinese Real-World Tax Practice | 2026-04-10 | abstract | none |

#### Terminology check: existing uses of 'newsvendor' with language models

| Work | Authors | Title | First posted | Read | Venue note in the arXiv comment (unverified) |
|---|---|---|---|---|---|
| arXiv:2508.15926 | Yuanjun Feng, Vivek Choudhary, Yash Raj Shrestha | Noise, Adaptation, and Strategy: Assessing LLM Fidelity in Decision-Making | 2025-08-21 | abstract | Accepted to EMNLP 2025 (Main Conference) |
| arXiv:2512.12552 | Jifei Liu, Zhi Chen, Yuanguang Zhong | Large Language Newsvendor: Decision Biases and Cognitive Mechanisms | 2025-12-14 | abstract | none |
<!-- END GENERATED: prior-art-register -->

## What the abstracts say, verbatim

<!-- BEGIN GENERATED: abstract-quotes -->
- FiscalQA Pro (arXiv:2608.09393), abstract: "the systematic retrieval and citation of the currently in-force version of a legal article when the applicable version is an earlier or future one"
- FiscalQA Pro (arXiv:2608.09393), abstract: "Answers are scored deterministically via atomic ground-truth "nuggets" (regex and numeric-with-tolerance), never LLM-as-judge"
- Asking For An Old Friend: Diagnosing and Mitigating Temporal Failure Modes in LLM-based Statutory Question Answering (arXiv:2605.23497), abstract: "post-cutoff staleness, where models apply superseded rules after legislative amendments, and recency bias, where models prefer newer provisions even when a historical version governs the fact pattern"
- Asking For An Old Friend: Diagnosing and Mitigating Temporal Failure Modes in LLM-based Statutory Question Answering (arXiv:2605.23497), abstract: "Both RAG approaches substantially improve performance across all question types"
- TIDE (arXiv:2608.08512), abstract: "The central challenge is therefore version resolution, that is, identifying the version in force on the queried date."
- TIDE (arXiv:2608.08512), abstract: "they tend to follow a confident parametric answer over the supplied authoritative text"
- TALD-Bench (arXiv:2608.14610), abstract: "models exhibit a strong bias toward newer law"
- NitiBench+ (arXiv:2611.03576), abstract: "For each cited section it holds both the text in force on the decision date and the current text"
- Language Models and Logic Programs for Trustworthy Tax Reasoning (arXiv:2508.21051), abstract: "a novel method for estimating the cost of deploying such a system based on real-world penalties for tax errors"
- Solving versus Verifying: Catching Contradictions in Tax Reasoning Systems (arXiv:2609.05928), abstract: "does a model asked to solve a case abstain when the input is defective"
- The Craft of Selective Prediction: Towards Reliable Case Outcome Classification -- An Empirical Study on European Court of Human Rights Cases (arXiv:2409.18645), abstract: "To our knowledge, this is the first systematic exploration of selective prediction in legal NLP."
- A Dataset for Statutory Reasoning in Tax Law Entailment and Question Answering (arXiv:2005.05257), abstract: "We contrast this with a hand-constructed Prolog-based system, designed to fully solve the task."
- DeonticBench (arXiv:2604.04443), abstract: "We release reference Prolog programs for all instances."
- RuleArena (arXiv:2412.08972), abstract: "We also observe a significant performance boost when LLMs are provided with external tools for oracle math and logic operations."
- Law&Order (arXiv:2610.02792), abstract: "cell-level verification and iterative localized error repair using human-written OpenTaxSolver tax returns"
- Reasoners or Translators? Contamination-aware Evaluation and Neuro-Symbolic Robustness in Tax Law (arXiv:2605.16052), abstract: "comparing monolithic LLMs with hybrid systems that translate statutory text into formal representations and delegate inference to symbolic solvers"
- Mlang (arXiv:2011.07966), abstract: "has been thoroughly validated against the private DGFiP test suite"
- Deterministic Legal Agents: A Canonical Primitive API for Auditable Reasoning over Temporal Knowledge Graphs (arXiv:2510.06002), abstract: "The result is a formal architectural specification, not an empirical benchmark"
- BR-TaxQA-R (arXiv:2505.15916), abstract: "question answering with references in the context of Brazilian personal income tax law"
<!-- END GENERATED: abstract-quotes -->

## Positioning by contribution

Each paragraph names the claim it supports in `data/claims/claims.json`. A slot marked
*to fill* is filled only from a full-text reading with a locator.

### Temporal validity of law

Several registered works already measure whether a model applies the version of a rule in force
at a date, and already name both directions of error: applying superseded law, and applying
newer law where older law governs (arXiv:2605.23497, arXiv:2608.14610). One of them covers tax
law with versions whose effect lies in the future and scores without a model judge
(arXiv:2608.09393). Two report that supplying the correct version in context removes most of
the error (arXiv:2605.23497, arXiv:2608.09393), and one reports models following their own
answer over supplied text (arXiv:2608.08512). Consequences for contabench:

- The temporal error labels are an adaptation [C-EXT-TEMPORAL-TAXONOMY]. The one added cell is
  a false change on a matched control whose law does not change; the nearest registered
  analogue is the wording-only split of arXiv:2611.03576.
- A null result with statute text in context would repeat what these abstracts report. It is
  reportable and not new.
- What these works do not describe in their abstracts is the same transaction re-evaluated
  along a dated phase-in [C-TRAJECTORIES]. *To fill:* whether any of them pairs items across
  dates in the full text.
- Any behavioural statement stays closed until the confirmatory run [C-TEMPORAL-FINDING], and
  the endpoint must first pass the scripted policies [C-ENDPOINT-DIRECTIONAL].
- The reform was enacted before the pilot models were trained. The construct is enacted law
  not yet in force [C-RET-CONTAMINATION-FREE].

### Priced error and abstention

Pricing tax errors by real penalties is published (arXiv:2508.21051). contabench's loss
profiles extend that construction and must cite it as the origin [C-EXT-PRICED-LOSS]. Abstention
on tax cases and selective prediction in legal text are also published (arXiv:2609.05928,
arXiv:2409.18645). Cluster-aware uncertainty for model evaluations is published guidance
(arXiv:2411.00640, arXiv:2607.04429); applying it is not a contribution [C-EXT-CLUSTER-CI].
The loss is not described by an inventory-theory name [C-RET-NEWSVENDOR]. *To fill:* the exact
cost model, baselines and interval method of arXiv:2508.21051, from its full text.

### Executable oracle and its validation

Executable statutory oracles, reference programs with traces, tool-assisted arms and
verification against a tax engine's returns are all published (arXiv:2005.05257,
arXiv:2604.04443, arXiv:2412.08972, arXiv:2507.16126, arXiv:2610.02792, arXiv:2605.16052), so the
oracle and its trace are an extension [C-EXT-EXECUTABLE-ORACLE]. Validating a re-implementation
against a tax authority's own test suite has a precedent in compiler work (arXiv:2011.07966).
The surviving delta is narrow: gating a benchmark's gold on a live differential test against
the authority's open calculator, with a receipt bound to the engine source and a negative
control [C-DELTA-AUTHORITY-GATE], [C-RFB-AGREE], [C-RFB-NEGCTRL]. Its limit is stated wherever
it is claimed [C-GOLD-COVERAGE], [C-GOLD-REVIEW]. The registry is not described through
arXiv:2103.03198 [C-RET-CATALA-LINEAGE], and the time model is described by one axis
[C-RET-BITEMPORAL]; the Brazilian temporal-graph line (arXiv:2505.00039, arXiv:2506.07853,
arXiv:2510.06002) is the place to discuss the second axis.

### Brazilian and Portuguese-language work

Brazilian tax question answering exists (arXiv:2505.15916, DOI 10.1007/978-3-031-79029-4_32),
as do Portuguese-language legal benchmarks and product-code classifiers. The delta contabench
may state is the recorded absence of work on the consumption-tax reform and on Simples Nacional
[C-DELTA-BRAZIL-REFORM], with its search scope, and nothing broader [C-RET-FIRST-BRAZILIAN].

### What competitors have that contabench lacks

Stated so the paper cannot omit it: expert-reviewed items, frontier models, real versioned
corpora and released model responses appear in the registered abstracts. contabench has no
model-arm result at all (the pilot is withdrawn, `DECISIONS.md` D043), synthetic items, and
gold no professional has read [C-GOLD-COVERAGE],
[C-PILOT-NO-STALE], [C-FLOORS], [C-LEAK].

## Recorded absence queries

<!-- BEGIN GENERATED: absence-queries -->
| arXiv API query | Hits | Identifiers returned |
|---|---:|---|
| `all:"reforma tributária"` | 0 | none |
| `all:IBS AND all:CBS AND all:Brazil` | 0 | none |
| `all:"Simples Nacional"` | 0 | none |
| `all:"Exame de Suficiência"` | 0 | none |
| `all:SPED AND all:Brazil` | 0 | none |
| `all:Brazil AND all:tax AND all:"large language model"` | 0 | none |
| `all:ContaBench` | 0 | none |
| `all:tax AND all:"differential testing"` | 0 | none |
| `all:OpenFisca` | 0 | none |
| `all:TaxCalcBench` (positive control) | 3 | not listed |
| `all:"tax law" AND all:LLM` (positive control) | 14 | not listed |
<!-- END GENERATED: absence-queries -->

## Named but not verified: not citable yet

These labels were recalled, not looked up. None may enter a bibliography or hand-written text
until an identifier is added to `sources.json` and fetched.

<!-- BEGIN GENERATED: unverified-references -->
| Label | Why it is wanted |
|---|---|
| Chow 1970 | reject option; the escalation rule in src/contabench/calibration is named after it |
| El-Yaniv and Wiener 2010 | risk-coverage trade-off for selective prediction |
| Geifman and El-Yaniv 2017 | area under the risk-coverage curve |
| Elkan 2001 | cost-sensitive learning |
| Mozannar and Sontag 2020 | learning to defer to an expert |
| Koenker and Bassett 1978 | asymmetric linear loss and its quantile minimiser |
| Granger 1969 | prediction under asymmetric loss |
| Christoffersen and Diebold 1997 | prediction under asymmetric loss |
| Snodgrass | database meaning of bitemporal: valid time and transaction time |
| Jensen and Snodgrass | database meaning of bitemporal: valid time and transaction time |
| OpenFisca | rules-as-code tax and benefit engine; no publication identified |
<!-- END GENERATED: unverified-references -->

## Before this becomes a related-work section

- Refetch (`scripts/build_prior_art.py --fetch`); the closest works are recent.
- Search what was not searched, record each query the same way, and widen or retire the deltas.
- Read the full text of every work cited for a specific fact; record locators.
- Verify venues against proceedings or keep citing the preprint.
- Resolve every label in the unverified table or drop it.
