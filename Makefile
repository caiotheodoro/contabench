# Targets are the table of contents. validate needs no API key and no GPU.
PYTHON ?= $(shell if [ -x .venv/bin/python ]; then echo .venv/bin/python; else echo python3; fi)
PYTEST ?= $(shell if [ -x .venv/bin/pytest ]; then echo .venv/bin/pytest; else echo pytest; fi)
RUFF ?= $(shell if [ -x .venv/bin/ruff ]; then echo .venv/bin/ruff; else echo ruff; fi)

.PHONY: help install lint test leak-probe leak-probe-check privacy-gate check-no-tbd diff-fuzz-offline diff-fuzz-live baselines card cpa-pack gold-check replay manifests confirmatory-planted t7-design validate

help: ## List targets.
	@grep -E '^[a-z0-9-]+:.*?## .*$$' $(MAKEFILE_LIST) | sed 's/:.*## /\t/'

install: ## Sync environment with dev extras from uv.lock (requires network or populated uv cache).
	uv sync --locked --extra dev

lint: ## Ruff lint and format check over src and tests.
	$(RUFF) check src tests
	$(RUFF) format --check src tests

PYTEST_WORKERS ?= 1
PYTEST_EXACT_AUDIT ?= 1
PYTEST_SKIP_AUDIT ?= 1
PYTEST_PARALLEL_ARGS = $(if $(filter-out 1,$(PYTEST_WORKERS)),-n $(PYTEST_WORKERS) --dist loadfile,)

test: ## Run full pytest suite and audit that its JUnit report covers every collected node exactly once.
	@echo "pytest-execution: workers=$(PYTEST_WORKERS) dist=$(if $(filter-out 1,$(PYTEST_WORKERS)),loadfile,serial) exact_coverage_audit=$(PYTEST_EXACT_AUDIT) skip_composition_audit=$(PYTEST_SKIP_AUDIT)"; \
	xml_file="$$(mktemp)"; \
	pytest_rc=0; \
	PYTHONPATH=src $(PYTEST) -q $(PYTEST_PARALLEL_ARGS) --junitxml="$$xml_file" || pytest_rc=$$?; \
	audit_rc=0; \
	if [ "$$pytest_rc" -eq 0 ] && [ "$(PYTEST_EXACT_AUDIT)" = "1" ]; then \
		$(PYTHON) scripts/pytest_exact_coverage.py audit --pytest "$(PYTEST)" --junit "$$xml_file" || audit_rc=$$?; \
	fi; \
	if [ "$$pytest_rc" -eq 0 ] && [ "$(PYTEST_SKIP_AUDIT)" = "1" ]; then \
		PYTHONPATH=src $(PYTHON) scripts/pytest_skip_composition.py audit --junit "$$xml_file" || audit_rc=$$?; \
	fi; \
	rm -f "$$xml_file"; \
	if [ "$$pytest_rc" -ne 0 ]; then exit "$$pytest_rc"; fi; \
	exit "$$audit_rc"

leak-probe-check: ## Guard G-b without building test_frozen: the committed evidence is the recorded one and passed, its state (current or stale) is printed, and dev against val_cal has no decision-content overlap. Writes nothing.
	PYTHONPATH=src $(PYTHON) -m typer contabench.cli run leak-probe-check

leak-probe: ## Guard G-b on test_frozen. Builds the split in memory and appends an access record: make leak-probe DECISION=D0NN, where the entry authorizes it (DECISIONS.md D058). Not a step of validate.
	@if [ -z "$(DECISION)" ]; then echo "leak-probe builds test_frozen and needs DECISION=<DECISIONS.md entry that authorizes it>; make validate runs leak-probe-check instead (DECISIONS.md D058)" >&2; exit 2; fi
	PYTHONPATH=src $(PYTHON) -m typer contabench.cli run leak-probe --frozen-access-decision $(DECISION)

diff-fuzz-offline: ## Internal algebraic invariants only; not a comparison with RFB.
	PYTHONPATH=src $(PYTHON) -m typer contabench.cli run diff-fuzz --mode offline --n 1000 --seed 11

diff-fuzz-live: ## Guard G-a live: 10,000 vectors vs the pinned RFB calculator on 127.0.0.1:18080 (see scripts/run_rfb_regular.sh).
	PYTHONPATH=src $(PYTHON) -m typer contabench.cli run diff-fuzz --mode live --n 10000 --seed 11 --receipt data/manifests/rfb_diff_fuzz_receipt.json > /dev/null

t7-design: ## Profile dev/val_cal draws and balanced T7 samples; writes data/manifests/t7_balanced_design.json.
	PYTHONPATH=src $(PYTHON) -m typer contabench.cli run t7-design --out data/manifests/t7_balanced_design.json

.PHONY: review-pack review-pack-check review-kit
review-pack: ## Build the blinded professional-review pack (items, key, coverage, error-bound design) under data/manifests/review_pack. No reviewer data.
	PYTHONPATH=src $(PYTHON) -m typer contabench.cli run review-pack

review-pack-check: ## The committed review pack is what this tree builds and nothing a reviewer receives names the key or gold.
	PYTHONPATH=src $(PYTHON) -m typer contabench.cli run review-pack --check

review-kit: ## Write one reviewer's files, checksums and zip: make review-kit REVIEWER=A OUT=/tmp/kit_A
	PYTHONPATH=src $(PYTHON) -m typer contabench.cli run review-kit --reviewer $(REVIEWER) --out $(OUT)

.PHONY: review-kit-verify review-check review-import review-status review-archive-round review-dry-run review-dry-run-check
review-kit-verify: ## Compare a kit directory, or the kit archive as bytes, with this tree's kit: make review-kit-verify REVIEWER=A KIT=/tmp/kit_A (or KIT=/tmp/kit_revisor_A.zip)
	PYTHONPATH=src $(PYTHON) -m typer contabench.cli run review-kit-verify --reviewer $(REVIEWER) --kit $(KIT)

review-check: ## Check one returned response file as review-import will, without reading gold or importing it: make review-check RESPONSE=path.
	PYTHONPATH=src $(PYTHON) -m typer contabench.cli run review-check $(RESPONSE)

review-import: ## Take a returned respostas.json into data/review unchanged: make review-import RESPONSE=path. Reads no gold; never overwrites.
	PYTHONPATH=src $(PYTHON) -m typer contabench.cli run review-import $(RESPONSE)

review-status: ## Which step of docs/REVIEW_PROTOCOL.md the review is at, from the files under data/review.
	PYTHONPATH=src $(PYTHON) -m typer contabench.cli run review-status

review-archive-round: ## Archive a complete review round before a gold fix: make review-archive-round TREE_COMMIT=<full commit whose tree rebuilds the report>.
	PYTHONPATH=src $(PYTHON) -m typer contabench.cli run review-archive-round --tree-commit $(TREE_COMMIT)

review-dry-run: ## Negative controls of the review workflow on scripted files; writes data/manifests/review_dry_run.json. Not a review.
	PYTHONPATH=src $(PYTHON) -m typer contabench.cli run review-dry-run

review-dry-run-check: ## The committed negative controls are what this tree gives and all held (also a test).
	PYTHONPATH=src $(PYTHON) -m typer contabench.cli run review-dry-run --check

.PHONY: review-kind-plantings review-kind-plantings-check
review-kind-plantings: ## Plant each defect of the reviewer-kind rule in a copy of the tree and record which review tests fail; writes data/manifests/review_kind_plantings.json (minutes, one pytest process at a time; four review test files, not the suite; not part of validate). Not a review.
	PYTHONPATH=src $(PYTHON) scripts/review_kind_plantings.py

review-kind-plantings-check: ## The committed planting record is of the plantings in the script and of the four review test files as they are (also a test); repeats no run.
	PYTHONPATH=src $(PYTHON) scripts/review_kind_plantings.py --check

.PHONY: review-evidence-gaps review-evidence-gaps-check
review-evidence-gaps: ## What the professional review owes, counted from the pack, beside the pilot's pending model answers, and hostile cases on scripted files; writes data/manifests/review_evidence_gaps.json and docs/REVIEW_EVIDENCE_GAPS.md. Not a review; no model call.
	PYTHONPATH=src $(PYTHON) scripts/review_evidence_gaps.py

review-evidence-gaps-check: ## The committed record and document are what this tree gives (also a test).
	PYTHONPATH=src $(PYTHON) scripts/review_evidence_gaps.py --check

.PHONY: review-blind-minimum review-blind-minimum-check
review-blind-minimum: ## Candidate rules for a smallest blind agreement, the adjudicators and a cited entry, read beside the registered review gate on scripted files, with what each asks of the pack; writes data/manifests/review_blind_minimum.json and docs/REVIEW_BLIND_MINIMUM_PACKET.md (DECISIONS.md D148). Registers nothing; not a review; no model call.
	PYTHONPATH=src $(PYTHON) scripts/review_blind_minimum.py

review-blind-minimum-check: ## The committed record and operator packet are what this tree gives (also a test).
	PYTHONPATH=src $(PYTHON) scripts/review_blind_minimum.py --check

.PHONY: review-production-path review-production-path-check review-production-status review-intake-line
review-production-path: ## The production-evidence path of the professional review: the packet by hash, what binds a returned file to it, the operator's intake line, every refusal, the operator checklist, and negative controls on scripted files in temporary git repositories; writes data/manifests/review_production_path.json and docs/REVIEW_PRODUCTION_PATH.md (DECISIONS.md D168). Registers nothing; not a review; no model call (under a minute).
	PYTHONPATH=src $(PYTHON) scripts/review_production_path.py

review-production-path-check: ## The committed record and document are what this tree gives (also a test).
	PYTHONPATH=src $(PYTHON) scripts/review_production_path.py --check

review-production-status: ## Whether the review under data/review may be called production evidence, with every reason it may not; exits 2 when refused. Performs nothing.
	PYTHONPATH=src $(PYTHON) scripts/review_production_path.py status

review-intake-line: ## Print the operator's intake line for a committed response: make review-intake-line SLOT=A SENT_FROM=<commit> DECISION=D<nnn>. Writes nothing; the line is the operator's statement.
	PYTHONPATH=src $(PYTHON) scripts/review_production_path.py intake-line --slot $(SLOT) --sent-from $(SENT_FROM) --decision $(DECISION)

.PHONY: review-operator-packet review-operator-packet-check review-operator-packet-fixedpoint
review-operator-packet: ## The executable operator/reviewer packet for the production review path: exact file set and hashes, runbook commands, intake-line construction, blind-minimum controls, refusal classes and rollback; writes data/manifests/review_operator_packet.json and docs/REVIEW_OPERATOR_PACKET.md (DECISIONS.md D179). Registers nothing; not a review; no model call (seconds).
	PYTHONPATH=src $(PYTHON) scripts/review_operator_packet.py

review-operator-packet-check: ## The committed operator/reviewer packet is what this tree gives (also a test). Writes nothing.
	PYTHONPATH=src $(PYTHON) scripts/review_operator_packet.py --check

review-operator-packet-fixedpoint: ## Rebuild the direct generated inputs of the professional-review operator packet in dependency order, then the packet itself. Reads and rewrites committed generated files only; no review evidence, model call or test_frozen item (under a minute).
	$(MAKE) review-pack
	$(MAKE) review-blind-minimum
	$(MAKE) operator-decisions
	$(MAKE) review-production-path
	$(MAKE) review-operator-packet
	$(MAKE) review-operator-packet-check

.PHONY: review-score
review-score: ## Score committed reviewer answers: make review-score RESPONSES="a.json b.json" [ADJUDICATION=f] [TEMPLATE=f] [OUT=f]
	PYTHONPATH=src $(PYTHON) -m typer contabench.cli run review-score $(RESPONSES) $(if $(ADJUDICATION),--adjudication $(ADJUDICATION)) $(if $(TEMPLATE),--template-out $(TEMPLATE)) $(if $(OUT),--out $(OUT))

cpa-pack: review-pack ## Former name of review-pack.

.PHONY: item-subsets heldout
item-subsets: ## Registered item subsets of dev and val_cal with the floor arms on each; writes data/manifests/item_subsets.json. No model call, no test_frozen.
	PYTHONPATH=src $(PYTHON) -m typer contabench.cli run item-subsets --out data/manifests/item_subsets.json

heldout: ## Held-out levels, split frame and prompt similarity of val_cal against dev; writes data/manifests/heldout_dev_val_cal.json. No test_frozen.
	PYTHONPATH=src $(PYTHON) -m typer contabench.cli run heldout --out data/manifests/heldout_dev_val_cal.json

.PHONY: audit-provenance
audit-provenance: ## Audit provider provenance in committed raw answer rows; writes data/manifests/raw_row_provenance_audit.json. Reads files only.
	PYTHONPATH=src $(PYTHON) -m typer contabench.cli run audit-provenance --results results --out data/manifests/raw_row_provenance_audit.json > /dev/null

.PHONY: named-defects named-defects-gate-check named-defects-resummarise
named-defects: ## Plant each named defect, and a comment line in each file a defect touches, in a copy of the tree and record which tests fail (the whole suite once per row, WORKERS=4 at a time; not part of validate). Exits 3 when the listed byte-change gates are not the tests that fail on a comment (docs/NAMED_DEFECTS_RERUN.md).
	PYTHONPATH=src $(PYTHON) scripts/named_defects.py --workers $(or $(WORKERS),4)

named-defects-gate-check: ## Run only the listed gates (byte-change and line-shift, D140) on a copy with a comment line added to each defect file and on a copy with a comment that adds no line; writes data/manifests/named_defects_gate_check.json (minutes; not part of validate). Does not show that no other test is a gate.
	PYTHONPATH=src $(PYTHON) scripts/named_defects.py --gate-check --workers $(or $(WORKERS),2)

named-defects-resummarise: ## Recompute the totals of data/manifests/named_defects_report.json from its committed rows after a change to the gate lists. Runs no test.
	PYTHONPATH=src $(PYTHON) scripts/named_defects.py --resummarise

.PHONY: named-defects-record named-defects-check
named-defects-record: ## After a full named-defects run: write the record of the commit its rows are of, the exit code and what it meant, the gate lists of the run and of the file, and the blob ids compared (COMMIT=, WORKERS=, EXIT= 0 or 3, PYVER=; optional LOG=, NOTES=; for an archived run REPORT= and OUT=, and DEPARTURE='text'). Refuses rows that are not a full run and a code the rows do not give (exit 4). Runs no test; never edits the report (D112, D123).
	PYTHONPATH=src $(PYTHON) scripts/named_defects_run.py record --commit $(COMMIT) --workers $(WORKERS) --exit-code $(EXIT) --python $(PYVER) $(if $(REPORT),--report $(REPORT),) $(if $(OUT),--out $(OUT),) $(if $(LOG),--log $(LOG),) $(if $(DEPARTURE),--departure '$(DEPARTURE)',) $(if $(NOTES),--notes $(NOTES),)

named-defects-check: ## Is the named-defect report of this tree (RECORD= for an archived run)? The script exits 0 current, 1 the tree is not the tree of the run, 2 no record, 3 the tree of the run and the lists not held, 4 the record is not what its inputs give; make prints 2 for any of them and the line `exit N:` names the code. Compares blob ids of src/contabench, tests and scripts/named_defects.py; scripts, data and documents are not compared. No test run; not part of validate.
	PYTHONPATH=src $(PYTHON) scripts/named_defects_run.py check $(if $(RECORD),--record $(RECORD),)

.PHONY: named-defects-harvest-status named-defects-harvest named-defects-harvest-check named-defects-harvest-compare named-defects-adopt
named-defects-harvest-status: ## Look at a full named-defect run another clone is making or has made (CLONE=, LOG=; optional PID=): the processes, the copies being run and the row each is, the clone's HEAD and status, what the log says. Exits 1 while the run has not ended. Reads only; starts and stops nothing (D141).
	PYTHONPATH=src $(PYTHON) scripts/named_defects_harvest.py status --clone $(CLONE) --log $(LOG) $(if $(PID),--pid $(PID),)

named-defects-harvest: ## Take up a run that ended in another clone (CLONE=, LOG=, COMMIT=, WORKERS=, PYVER=; optional PID=, LABEL=, WHO='text', DEPARTURE='text', DRY=1): copies its report and log byte for byte as an archived run, writes the record and the comparison. Refuses (exit 4, nothing written) a run still alive, a log without one rc=0 or rc=3 line, a clone that is not the commit, a report the log or the rows do not give. Never touches the tree's report; runs no test (D141).
	PYTHONPATH=src $(PYTHON) scripts/named_defects_harvest.py harvest --clone $(CLONE) --log $(LOG) --commit $(COMMIT) --workers $(WORKERS) --python $(PYVER) $(if $(PID),--pid $(PID),) $(if $(LABEL),--label $(LABEL),) $(if $(WHO),--who '$(WHO)',) $(if $(DEPARTURE),--departure '$(DEPARTURE)',) $(if $(DRY),--dry-run,)

named-defects-harvest-check: ## Is every archived run that has a comparison still held to its file, its log and this tree's gate lists? No test run; not part of validate (tests/test_named_defect_harvest.py holds the same).
	PYTHONPATH=src $(PYTHON) scripts/named_defects_harvest.py check

named-defects-harvest-compare: ## Write again the comparison of an archived run with this tree's gate lists and the other rows in the tree (RECORD=; without it, every comparison in the tree). Needed after a gate list changes, a run is archived or the report is replaced. Runs no test.
	PYTHONPATH=src $(PYTHON) scripts/named_defects_harvest.py compare $(if $(RECORD),--record $(RECORD),)

named-defects-adopt: ## Make an archived run the tree's report and write data/manifests/named_defects_run.json (RECORD=; DRY=1 writes nothing). Refuses a run that departed from its commit, rows whose defect files or script logic are not this tree's, and a tree that already has a record. Changes no gate list; `make named-defects-check` then says what the tree is against the run (D141).
	PYTHONPATH=src $(PYTHON) scripts/named_defects_harvest.py adopt --record $(RECORD) $(if $(DRY),--dry-run,)

.PHONY: named-defects-logged named-defects-preflight named-defects-journal
named-defects-logged: ## The controlled full named-defects run with a journal. Before writing a journal or starting a copy it refuses unless the checkout is clean, an exact green make-validate receipt of HEAD exists, CONTABENCH_NAMED_DEFECTS_HEAVY_COMMIT names that same HEAD, and the focused gate-check artifact is internally current and held. The run then writes one synced line to JOURNAL= (outside the working tree, or under .git) as each copy starts and as its row returns, so a stopped run leaves its rows. RESUME=1 takes the rows a stopped run journalled for the same script bytes, commit and interpreter and never the unmodified copy; a report made that way is a departure from a single run and is said to be one. The whole suite once per row; not part of validate (docs/NAMED_DEFECTS_RERUN.md).
	PYTHONPATH=src $(PYTHON) scripts/named_defects_logged_run.py --script scripts/named_defects.py --journal $(JOURNAL) --workers $(or $(WORKERS),4) $(if $(RESUME),--resume,) --require-clean-tree --require-validation-receipt --require-heavy-authorization --require-current-gate-check

named-defects-preflight: ## Print the controlled named-defects matrix launch preflight for JOURNAL= as JSON; writes no journal, starts no copy and runs no test. Exit 0 when the mechanical controls pass, 2 when one refuses; artifact consistency does not prove when the focused gate-check was last rerun.
	PYTHONPATH=src $(PYTHON) scripts/named_defects_logged_run.py --preflight --script scripts/named_defects.py --journal $(JOURNAL) $(if $(RESUME),--resume,) --require-clean-tree --require-validation-receipt --require-heavy-authorization --require-current-gate-check

named-defects-journal: ## What a journal holds (JOURNAL=): which copies have a row, which started and have none, whether the run ended and with what code. With REPORT= every row of the journal is compared with the row of the report; with LAUNCHER= the file is held to the bytes the journal's header names. Runs no test.
	PYTHONPATH=src $(PYTHON) scripts/named_defects_logged_run.py check --journal $(JOURNAL) $(if $(REPORT),--report $(REPORT),) $(if $(LAUNCHER),--launcher $(LAUNCHER),)

.PHONY: components-manifest
components-manifest: ## T6/T7 component identities and gold hashes on dev and val_cal; writes data/manifests/transition_components.json.
	PYTHONPATH=src $(PYTHON) -m contabench.validators.transition_components --out data/manifests/transition_components.json > /dev/null

privacy-gate: ## Fail if a key-shaped string appears in tracked or non-ignored files.
	@files="$$(git ls-files -co --exclude-standard)"; \
	if [ -z "$$files" ]; then echo "privacy-gate: no files"; exit 0; fi; \
	if echo "$$files" | xargs grep -nE '(sk-[A-Za-z0-9]{20,}|Bearer [A-Za-z0-9._-]{20,}|AKIA[0-9A-Z]{16})' -- 2>/dev/null; then \
	  echo "privacy-gate: secret-looking string found" >&2; exit 1; fi; \
	echo "privacy-gate: clean"

check-no-tbd: ## Fail on placeholder markers in markdown.
	@if grep -rnE '\b(TBD|TODO)\b' *.md 2>/dev/null; then \
	  echo "check-no-tbd: placeholder found" >&2; exit 1; fi
	@echo "check-no-tbd: clean"

baselines: ## Run all deterministic floor baselines on dev split and write MEASUREMENT_CARD.json.
	PYTHONPATH=src $(PYTHON) -m typer contabench.cli run baselines --split dev --seed 42 --n-per-family 100 --out results/dev_baselines.json
	PYTHONPATH=src $(PYTHON) -m typer contabench.cli run card --results results/dev_baselines.json --out MEASUREMENT_CARD.json

.PHONY: number-only-floor number-only-floor-check
number-only-floor: ## Number-only floor and its number-blind controls on dev and val_cal, each answered from the other (ISSUES.md issue 26); writes results/number_only_floor.json. No model call, no test_frozen. Then run make manifests.
	PYTHONPATH=src $(PYTHON) -m typer contabench.cli run number-only-floor --out results/number_only_floor.json

number-only-floor-check: ## The committed number-only floor is what this tree builds (make replay checks the same bytes).
	PYTHONPATH=src $(PYTHON) -m typer contabench.cli run number-only-floor --out results/number_only_floor.json --check

.PHONY: number-channel-redesign number-channel-redesign-check
number-channel-redesign: ## A redesign of the printed number prototyped in memory on dev and val_cal (ISSUES.md issue 26): every place that prints the position rewritten, copies and class policies beside the number-blind control, acceptance rules over keys; writes data/manifests/number_channel_redesign.json and the block of docs/NUMBER_CHANNEL_REDESIGN.md. No model call, no test_frozen, no prompt of the tree changed, decides nothing.
	PYTHONPATH=src $(PYTHON) scripts/number_channel_redesign.py --write

number-channel-redesign-check: ## The committed redesign manifest and document block are what this tree gives. Writes nothing; several minutes; not part of validate.
	PYTHONPATH=src $(PYTHON) scripts/number_channel_redesign.py --check

.PHONY: number-channel-loss-sensitivity number-channel-loss-sensitivity-check
number-channel-loss-sensitivity: ## Exact loss-profile sensitivity of the printed-number channel on dev and val_cal (ISSUES.md issues 26 and 31, D219/D228/D234): every copy and number-blind control sign total priced across the unweighted coefficient-pair enumeration and review-fee grid, with continuous-asymmetry, control-composition, reverse-calibration, prototype/carrier and cross-check robustness; writes data/manifests/number_channel_loss_sensitivity.json and the block of docs/NUMBER_CHANNEL_LOSS_SENSITIVITY.md. No model call, no test_frozen, no prompt or profile changed, decides nothing.
	PYTHONPATH=src $(PYTHON) scripts/number_channel_loss_sensitivity.py --write

number-channel-loss-sensitivity-check: ## The committed number-channel loss-sensitivity manifest and document block are what this tree gives. Writes nothing; minutes on a shared machine; not part of validate.
	PYTHONPATH=src $(PYTHON) scripts/number_channel_loss_sensitivity.py --check

.PHONY: number-only-positioning number-only-positioning-check
number-only-positioning: ## What the number-only floor supports for the decision on ISSUES.md issue 26: paired comparisons, routes, permuted numbers, reference rules on stand-ins; writes data/manifests/number_only_positioning.json and the block of docs/NUMBER_ONLY_POSITIONING.md. No model call, no test_frozen, decides nothing.
	PYTHONPATH=src $(PYTHON) scripts/number_only_positioning.py --write

number-only-positioning-check: ## The committed positioning manifest and document block are what this tree gives. Writes nothing; about a minute; not part of validate.
	PYTHONPATH=src $(PYTHON) scripts/number_only_positioning.py --check

card: ## Rebuild MEASUREMENT_CARD.json from committed results.
	PYTHONPATH=src $(PYTHON) -m typer contabench.cli run card --results results/dev_baselines.json --out MEASUREMENT_CARD.json

gold-check: ## Engine fingerprint and dev/val_cal gold hashes match data/manifests/gold_hashes.json.
	PYTHONPATH=src $(PYTHON) -m typer contabench.cli run gold-hashes

replay: ## Rebuild every committed result artifact from committed raw rows and compare bytes. No model call, no key.
	env -u OPENCODE_API_KEY -u CONTABENCH_API_KEY -u CONTABENCH_API_BASE_URL PYTHONPATH=src $(PYTHON) -m typer contabench.cli run replay

manifests: ## Rewrite gold_hashes.json and replay_receipt.json. A gold-hash change needs a DECISIONS.md entry.
	PYTHONPATH=src $(PYTHON) -m typer contabench.cli run gold-hashes --write
	env -u OPENCODE_API_KEY -u CONTABENCH_API_KEY -u CONTABENCH_API_BASE_URL PYTHONPATH=src $(PYTHON) -m typer contabench.cli run replay --write-receipt

confirmatory-planted: ## Rebuild the planted-effect check of the decision function (no model data).
	PYTHONPATH=src $(PYTHON) -m contabench.analysis.planted --out data/manifests/confirmatory_planted_effects.json

.PHONY: selective-figures
selective-figures: ## Registry of every selective-prediction figure, its definition, status and carrier; writes data/manifests/selective_figures.json. Reads committed files only.
	$(PYTHON) scripts/selective_figures.py --write

.PHONY: h4-sensitivity h4-sensitivity-check
h4-sensitivity: ## H4 under every combination of the four reading choices D068 left open, on scripted answers to dev and val_cal items; writes data/manifests/h4_sensitivity_matrix.json. No model call, no test_frozen (seconds; make test checks it is current).
	env -u OPENCODE_API_KEY -u CONTABENCH_API_KEY -u CONTABENCH_API_BASE_URL PYTHONPATH=src $(PYTHON) scripts/h4_sensitivity.py --write

h4-sensitivity-check: ## Fail if the committed H4 sensitivity matrix is not what the tree produces. Writes nothing.
	env -u OPENCODE_API_KEY -u CONTABENCH_API_KEY -u CONTABENCH_API_BASE_URL PYTHONPATH=src $(PYTHON) scripts/h4_sensitivity.py

.PHONY: h4-signoff-packet h4-signoff-check h4-signoff-template
h4-signoff-packet: ## What the operator reads before signing H4's reading (issue 18): the matrix level by level, further seeded draws, an enumeration; writes data/manifests/h4_signoff_packet.json and the generated block of docs/H4_SIGNOFF_PACKET.md. Chooses nothing. No model call, no test_frozen (about half a minute; make test checks it is current).
	env -u OPENCODE_API_KEY -u CONTABENCH_API_KEY -u CONTABENCH_API_BASE_URL PYTHONPATH=src $(PYTHON) scripts/h4_signoff.py packet --write

h4-signoff-check: ## Fail if the packet is stale or data/manifests/h4_signoff.json is not held by the matrix, the packet, PRE-REGISTRATION.md H4 and a signing line in DECISIONS.md. Passes on the unsigned record. Writes nothing.
	env -u OPENCODE_API_KEY -u CONTABENCH_API_KEY -u CONTABENCH_API_BASE_URL PYTHONPATH=src $(PYTHON) scripts/h4_signoff.py check

h4-signoff-template: ## Print the record and the DECISIONS.md line a signature for one cell would be: make h4-signoff-template ARGS="--choice recalibrated_scope=majority". Writes nothing and signs nothing.
	env -u OPENCODE_API_KEY -u CONTABENCH_API_KEY -u CONTABENCH_API_BASE_URL PYTHONPATH=src $(PYTHON) scripts/h4_signoff.py template $(ARGS)

.PHONY: h4-signoff-rehearsal h4-signoff-rehearsal-check h4-signoff-payload h4-signoff-anchor-check
h4-signoff-rehearsal: ## Every cell of the H4 matrix with each disposition of the control, signed with a public rehearsal key in a scratch copy outside the tree, taken through the gate and taken back; forgeries planted; writes data/manifests/h4_signoff_rehearsal.json and the generated block of docs/H4_SIGNOFF_REHEARSAL.md. Signs nothing. No model call, no test_frozen (about a minute; make test checks it is current).
	env -u OPENCODE_API_KEY -u CONTABENCH_API_KEY -u CONTABENCH_API_BASE_URL PYTHONPATH=src $(PYTHON) scripts/h4_signoff_rehearsal.py --write

h4-signoff-rehearsal-check: ## Fail if the committed rehearsal is not what the tree produces or one of its expectations does not hold. Writes nothing in the tree.
	env -u OPENCODE_API_KEY -u CONTABENCH_API_KEY -u CONTABENCH_API_BASE_URL PYTHONPATH=src $(PYTHON) scripts/h4_signoff_rehearsal.py

h4-signoff-payload: ## Print the bytes the operator's key signs for a filled-in data/manifests/h4_signoff.json. Writes nothing and signs nothing.
	env -u OPENCODE_API_KEY -u CONTABENCH_API_KEY -u CONTABENCH_API_BASE_URL PYTHONPATH=src $(PYTHON) scripts/h4_signoff.py payload

h4-signoff-anchor-check: ## NETWORK. Ask the operator's GitHub account whether it lists the key enrolled in data/manifests/h4_operator_key.json. Not a step of validate; fails while no key is enrolled.
	env -u OPENCODE_API_KEY -u CONTABENCH_API_KEY -u CONTABENCH_API_BASE_URL PYTHONPATH=src $(PYTHON) scripts/h4_signoff.py anchor-check

.PHONY: selective-planted
selective-planted: ## Rebuild the planted-effect check of the selective-prediction readings (no model data, no benchmark item; minutes; not part of validate).
	PYTHONPATH=src $(PYTHON) -m contabench.analysis.selective_planted --out data/manifests/selective_planted_effects.json

.PHONY: reproducibility-boundary reproducibility-boundary-check
reproducibility-boundary: ## Rewrite the static RFB/Guard G-b evidence boundary and operator-control validation. Runs no live RFB comparison, no probe, no model and no test_frozen construction.
	PYTHONPATH=src $(PYTHON) scripts/reproducibility_boundary.py --write

reproducibility-boundary-check: ## Static byte and operator-control check of the RFB/Guard G-b evidence boundary. Writes nothing and runs neither measurement; the byte equality is also held inside make test.
	PYTHONPATH=src $(PYTHON) scripts/reproducibility_boundary.py --check

validate: ## Exit condition.
	$(MAKE) lint
	$(MAKE) test
	$(MAKE) leak-probe-check
	$(MAKE) gold-check
	$(MAKE) review-pack-check
	$(MAKE) replay
	$(MAKE) diff-fuzz-offline
	$(MAKE) privacy-gate
	$(MAKE) check-no-tbd

.PHONY: prior-art claims-gate
prior-art: ## Rebuild the generated blocks of docs/SURVEY.md from data/prior_art (offline; --fetch refetches).
	$(PYTHON) scripts/build_prior_art.py

claims-gate: ## Claims gate over docs/SURVEY.md, docs/CLAIMS.md and the fallback outline (also run by make test).
	$(PYTHON) scripts/build_prior_art.py --check
	$(PYTHON) scripts/check_claims.py

.PHONY: recollection-inventory recollection-check
recollection-inventory: ## Which pilot rows the two gold-fix lanes invalidate and the calls needed; writes data/manifests/recollection_inventory.json and the block in docs/RECOLLECTION.md. No model call.
	env -u OPENCODE_API_KEY -u CONTABENCH_API_KEY -u CONTABENCH_API_BASE_URL $(PYTHON) scripts/recollection.py inventory

recollection-check: ## Rows eval-llm would send to a model in this tree; with STATE=both fails unless they are the inventory's plus data/manifests/pilot_pending_amendments.json. No model call.
	env -u OPENCODE_API_KEY -u CONTABENCH_API_KEY -u CONTABENCH_API_BASE_URL PYTHONPATH=src $(PYTHON) scripts/recollection.py check $(if $(STATE),--expect-state $(STATE),)

.PHONY: recollection-plan recollection-plan-check recollection-gate
recollection-plan: ## The pending-answer ledger checked against the tree, the units a recollection can take with call and token readings, and the reversal of the withdrawal rehearsed in a temporary copy with a scripted function for the model; writes data/manifests/recollection_plan.json and its block in docs/RECOLLECTION.md. Minutes; not part of validate. No model call.
	env -u OPENCODE_API_KEY -u CONTABENCH_API_KEY -u CONTABENCH_API_BASE_URL PYTHONPATH=src $(PYTHON) scripts/recollection_plan.py build

recollection-plan-check: ## Rebuild the plan, rehearsal included, and compare with the committed files. Minutes. No model call.
	env -u OPENCODE_API_KEY -u CONTABENCH_API_KEY -u CONTABENCH_API_BASE_URL PYTHONPATH=src $(PYTHON) scripts/recollection_plan.py build --check

recollection-gate: ## The programmatic reversal constraints of the withdrawal (D043) against this tree; DECISION=Dnnn names the entry that reverses it. Exits 1 until all are met; the manual ones are printed, never checked. No model call.
	env -u OPENCODE_API_KEY -u CONTABENCH_API_KEY -u CONTABENCH_API_BASE_URL PYTHONPATH=src $(PYTHON) scripts/recollection_plan.py gate $(if $(DECISION),--decision $(DECISION),)

.PHONY: arm-harness
arm-harness: ## Arm 1a retrieval counts, Arm 2 tool contract and scripted controls; writes data/manifests/arm_harness.json. No model call.
	env -u OPENCODE_API_KEY -u CONTABENCH_API_KEY -u CONTABENCH_API_BASE_URL PYTHONPATH=src $(PYTHON) -m typer contabench.cli run arm-harness

.PHONY: calc-grammar-comparison
calc-grammar-comparison: ## The Arm 2 calculator against the one it replaced, on seeded expressions; compares with data/manifests/calc_grammar_comparison.json (WRITE=1 rewrites). No model call.
	PYTHONPATH=src $(PYTHON) scripts/calc_grammar_comparison.py $(if $(WRITE),--write)

.PHONY: withdrawal-check
withdrawal-check: ## The withdrawn pilot (D043): rows unchanged outside results/, no summary in the tree, manifest equal to the inventory. No model call.
	$(PYTHON) scripts/pilot_withdrawal.py check

.PHONY: rfb-sqlite-manifest rfb-sqlite-check
rfb-sqlite-manifest: ## Build RFB's SQLite database from the pinned Flyway SQL and write data/manifests/rfb_sqlite_manifest.json. Needs external/rfb-calculators (scripts/pin_rfb_repos.sh); not part of validate.
	PYTHONPATH=src $(PYTHON) scripts/rfb_sqlite_manifest.py

rfb-sqlite-check: ## Rebuild that database and compare with the committed manifest and cClassTrib snapshot. Same requirement; writes nothing.
	PYTHONPATH=src $(PYTHON) scripts/rfb_sqlite_manifest.py --check

.PHONY: claims-mutation evidence-matrix freeze-check outside-rescore paper-infra
claims-mutation: ## Plant a wrong number at every value the claims gates read; writes data/manifests/claims_gate_mutation.json (about a minute; make test checks it is current).
	PYTHONPATH=src $(PYTHON) scripts/claims_mutation.py --write

evidence-matrix: ## Rewrite the generated tables of docs/EVIDENCE_MATRIX.md, docs/FREEZE.md and the fallback outline.
	PYTHONPATH=src $(PYTHON) scripts/build_evidence_matrix.py

freeze-check: ## Freeze readiness read from the tree, plus the tag checks of this clone. Creates no tag and never generates test_frozen.
	PYTHONPATH=src $(PYTHON) scripts/freeze_tools.py check --git

outside-rescore: ## Rehearse the outside re-score on a git-archive export of HEAD (PARTY=name). Prints the report; a rehearsal is not an outside reproduction.
	$(PYTHON) scripts/outside_rescore.py --rehearsal --party "$(or $(PARTY),project rehearsal)"

paper-infra: ## After a change to claims, README or the gated documents: rebuild every generated file of this group, in order, with the CI-receipt/paper follower fixed point last.
	PYTHONPATH=src $(PYTHON) scripts/claims_mutation.py --write
	PYTHONPATH=src $(PYTHON) scripts/freeze_tools.py check --write
	PYTHONPATH=src $(PYTHON) scripts/check_claims.py --write
	PYTHONPATH=src $(PYTHON) scripts/build_evidence_matrix.py
	PYTHONPATH=src $(PYTHON) scripts/ci_recording_followers.py build

.PHONY: paper paper-check paper-pdf paper-submission-check paper-choice-check
paper: ## Rebuild the CI receipt first, then paper/generated from the artifacts named in data/paper/paper_values.json, to a byte-stable fixed point, and run the paper gate.
	PYTHONPATH=src $(PYTHON) scripts/ci_recording_followers.py build

paper-check: ## Scaffold gate of the paper: generated files current, no typed number or placeholder, floors and withdrawn-pilot status included (also run by make test). Writes nothing. Not the submission gate.
	PYTHONPATH=src $(PYTHON) scripts/paper.py check

paper-pdf: ## Run the paper gate, then compile a copy outside the tree: make paper-pdf OUT=/tmp/contabench_paper. Needs pdflatex; not part of validate.
	PYTHONPATH=src $(PYTHON) scripts/paper.py pdf --out $(or $(OUT),/tmp/contabench_paper)

paper-submission-check: ## Submission gate of the paper, by stage: the scaffold gate, the choice of paper, the withdrawal, the freeze items, the open claims, then the tag, a clean tree and a clean compilation in this clone. Fails today. Not part of validate.
	PYTHONPATH=src $(PYTHON) scripts/paper.py check --submission

paper-choice-check: ## What DECISIONS.md records about the choice of paper, line by line, and whether data/paper/paper_values.json says the same (D108). Passes with no choice made. Writes nothing and makes no choice.
	PYTHONPATH=src $(PYTHON) scripts/paper.py choice

.PHONY: wave2-plan wave2-plan-check wave2-dry-run
wave2-plan: ## Staged wave-2 plan, call counts, token readings, C1 design and NG wording; writes data/manifests/wave2_rehearsal_plan.json. No model call.
	env -u OPENCODE_API_KEY -u CONTABENCH_API_KEY -u CONTABENCH_API_BASE_URL PYTHONPATH=src $(PYTHON) -m contabench.rehearsal plan --config data/rehearsal/wave2_config.json --usage-dir data/withdrawn/pilot_d043/llm_runs --out data/manifests/wave2_rehearsal_plan.json

wave2-plan-check: ## Fail if the committed wave-2 plan is not what the tree produces (also a test).
	env -u OPENCODE_API_KEY -u CONTABENCH_API_KEY -u CONTABENCH_API_BASE_URL PYTHONPATH=src $(PYTHON) -m contabench.rehearsal plan --config data/rehearsal/wave2_config.json --usage-dir data/withdrawn/pilot_d043/llm_runs --out data/manifests/wave2_rehearsal_plan.json --check

wave2-dry-run: ## Walk the staged plan with a scripted policy (POLICY=oracle|stale_law|stale_unless_dated|wording_artefact) on mock model records; writes /tmp/contabench_wave2_dry_run. Not a result.
	env -u OPENCODE_API_KEY -u CONTABENCH_API_KEY -u CONTABENCH_API_BASE_URL PYTHONPATH=src $(PYTHON) -m contabench.rehearsal dry-run --config data/rehearsal/wave2_config.mock.json --policy $(or $(POLICY),oracle) --out-dir /tmp/contabench_wave2_dry_run

.PHONY: statute-mutants statute-mutants-check statute-mutants-freshness statute-mutants-regeneration-only regeneration-only-exercise regeneration-only-exercise-check adversarial-audit
statute-mutants: ## Plant each statutory mutant in a copy of the tree and record which tests fail on behaviour (over an hour on a shared machine, one pytest process at a time, resumes if stopped; never runs the test that builds test_frozen; not part of validate). Rewrites the freshness file and deletes the origin file of an imported report.
	PYTHONPATH=src $(PYTHON) scripts/statute_mutants.py

statute-mutants-check: ## Is the committed mutation report of this tree? Compares the mutant list and every tracked file under src/contabench and tests with the hashes the run recorded, and names what changed; a change to a test file the run left out as a whole is named and not counted as stale (D105); scripts, data and documents are not compared. Also holds the freshness file to the tree and the origin file to the report. No test run. Exits 1 on a stale report or a freshness file that is not what the tree gives; not part of validate, because a new run takes over an hour.
	PYTHONPATH=src $(PYTHON) scripts/statute_mutants.py --check

statute-mutants-freshness: ## Write data/manifests/statute_mutants_freshness.json: the commit the report names and which hashed files of this tree differ from it. No mutant planted, no test run (seconds). Run it after a change under src/contabench or tests; not part of validate.
	PYTHONPATH=src $(PYTHON) scripts/statute_mutants.py --freshness

statute-mutants-regeneration-only: ## Plant again the mutants the report lists as killed only by a regeneration gate and record the tests that state a rule; engine test files only, gates deselected (minutes, one pytest process at a time; not a new mutation run; not part of validate). Writes data/manifests/statute_mutants_regeneration_only.json. The copies it runs in do not hold that file and the tests that check it are not run (D106).
	PYTHONPATH=src $(PYTHON) scripts/statute_mutants.py --regeneration-only

.PHONY: statute-report-adoption statute-report-adoption-check statute-report-adoption-status
statute-report-adoption: ## What the committed statute-mutant report is still evidence of on this tree, read from the files that differ from the run (syntax trees, added and changed tests, readers of a moved helper) and not from a hash; also reads every report the branch carried against the run that replaced it. Writes data/manifests/statute_report_adoption.json and statute_report_adoption_history.json (seconds; no mutant planted, no test run; decides nothing, D166). Run it after make statute-mutants-freshness.
	PYTHONPATH=src $(PYTHON) scripts/statute_report_adoption.py

statute-report-adoption-check: ## The two adoption records are what this tree gives, and no file that states the report's state (the freshness file, the origin file) is a stale typed claim. Exit 1 on either, 3 when the clone lacks the commit of a run. REQUIRE=<class> also exits 2 below that class; which class is enough is the owner's (issue 21), so validate does not run this. Writes nothing.
	PYTHONPATH=src $(PYTHON) scripts/statute_report_adoption.py --check $(if $(REQUIRE),--require $(REQUIRE),)

statute-report-adoption-status: ## One line: the class of the committed report on this tree, beside its state by hash. Writes nothing.
	PYTHONPATH=src $(PYTHON) scripts/statute_report_adoption.py --status

.PHONY: statute-control-evidence statute-control-evidence-check
statute-control-evidence: ## Write data/manifests/statute_control_reproducibility.json: whether the control list of the committed statute-mutant report can be derived again from files of the tree (journal, output of both control processes, command, environment, clocks), whether the run gave it twice, and whether a registered reproduction stands against it; also how the control list moved between the reports the branch carried. No mutant planted, no test run, no cause stated (seconds; not part of validate).
	PYTHONPATH=src $(PYTHON) scripts/statute_control_evidence.py

statute-control-evidence-check: ## The control-evidence record is what this tree gives (exit 1 otherwise, 3 when the clone lacks the history). REQUIRE_REPRODUCED=1 also exits 2 unless the control is adoptable: evidence retained, the same list twice in the run, no registered reproduction against it. Writes nothing; not part of validate.
	PYTHONPATH=src $(PYTHON) scripts/statute_control_evidence.py --check $(if $(REQUIRE_REPRODUCED),--require-reproduced,)

.PHONY: statute-mutant-rerun-readiness statute-mutant-rerun-readiness-check statute-mutant-rerun-preflight
statute-mutant-rerun-readiness: ## Write the exact-rerun readiness and owner-policy package for the statute-mutant report: byte identity versus kills_supported, completion versus outcome versus acceptance, integration quotation before a fresh full run, why no partial mode refreshes it, controlled commands and preflights. No mutant planted, no test run, no owner policy decided (seconds; not part of validate).
	PYTHONPATH=src $(PYTHON) scripts/statute_mutant_rerun_readiness.py --write

statute-mutant-rerun-readiness-check: ## Are the readiness manifest and document what this tree gives? No mutant planted, no test run; compares bytes only and decides no adoption policy. Not part of validate.
	PYTHONPATH=src $(PYTHON) scripts/statute_mutant_rerun_readiness.py

statute-mutant-rerun-preflight: ## Cheap local controls before a future full statute-mutant run; starts no pytest process and plants no mutant. Writes no tree file unless OUT=path is given.
	PYTHONPATH=src $(PYTHON) scripts/statute_mutant_rerun_readiness.py preflight $(if $(OUT),--out $(OUT),)

.PHONY: statute-freshness-endgame statute-freshness-endgame-check
statute-freshness-endgame: ## Write the exact freshness/adoption/regeneration endgame package: per-file gap decomposition, blast radius of the support rows rest on, the regeneration boundary of an empty regeneration-only row list, the precondition chain to byte identity and where it is blocked, owner-facing consequences and priced endgame paths. No mutant planted, no test run, no owner policy decided (seconds; not part of validate).
	PYTHONPATH=src $(PYTHON) scripts/statute_freshness_endgame.py --write

statute-freshness-endgame-check: ## Are the endgame manifest and document what this tree gives? No mutant planted, no test run; compares bytes only and decides nothing. Not part of validate.
	PYTHONPATH=src $(PYTHON) scripts/statute_freshness_endgame.py

regeneration-only-exercise: ## Start the regeneration-only mode as a command in scratch copies of the tree that hold a stand-in report listing mutants, with an old recheck file, a reader, a pytest exit, a collection error and forged outcome lines planted there; writes data/manifests/regeneration_only_exercise.json (minutes, one pytest process at a time; dev and val_cal only; the committed report is not changed and no recheck file is put in the tree; not part of validate; D124).
	PYTHONPATH=src $(PYTHON) scripts/regeneration_only_exercise.py

regeneration-only-exercise-check: ## Is the committed exercise record of the two scripts, the mutated files, the report and the test files the mode runs as they are now? Names what changed; no run. Not part of validate.
	PYTHONPATH=src $(PYTHON) scripts/regeneration_only_exercise.py --check

adversarial-audit: ## Recount the findings of docs/ADVERSARIAL_AUDIT.md on dev and val_cal; writes data/manifests/adversarial_statute_audit.json. No model call.
	PYTHONPATH=src $(PYTHON) scripts/adversarial_statute_audit.py > /dev/null

.PHONY: source-archive source-archive-check source-archive-live planalto-archive planalto-archive-check planalto-hashes planalto-hash-check planalto-hashes-live planalto-tipi-hashes planalto-tipi-hashes-live planalto-text-interpreters
.PHONY: statute-legal-audit statute-legal-audit-check
statute-legal-audit: ## Recount the findings of docs/STATUTE_LEGAL_AUDIT.md from the corpus, the Planalto archive, the registry and the engine on dev and val_cal; writes data/manifests/statute_legal_audit.json. No model call, no network, no test_frozen item.
	PYTHONPATH=src $(PYTHON) scripts/statute_legal_audit.py > /dev/null

statute-legal-audit-check: ## Is data/manifests/statute_legal_audit.json of this tree? Rebuilds and compares; changes nothing.
	PYTHONPATH=src $(PYTHON) scripts/statute_legal_audit.py --check

.PHONY: decision-scope decision-scope-check
decision-scope: ## Which tree each DECISIONS.md entry was written on (the line or a lane), and which gold hashes and engine fingerprint moved between a lane's base and the next entry written on the line; names the entries whose title reads as false of the integrated tree. Writes data/manifests/decision_scope.json and docs/DECISION_SCOPE.md from git history and committed manifests (DECISIONS.md D146). Edits no entry; no model call, no network, no test_frozen item.
	$(PYTHON) scripts/decision_scope.py --write

decision-scope-check: ## Are data/manifests/decision_scope.json and docs/DECISION_SCOPE.md of this tree, and is every entry that differs from the text it arrived with on record? Rebuilds and compares; changes nothing. Without git history it compares the entry list only and says so.
	$(PYTHON) scripts/decision_scope.py --check

.PHONY: l4-credit-evidence l4-credit-evidence-check
l4-credit-evidence: ## Evidence and review packet for finding L4 (credit denied on personal consumption through 2026, T6): every affected dev and val_cal item, the committed statute lines, the options. Writes data/manifests/l4_credit_evidence.json and docs/L4_REVIEW_PACKET.md (DECISIONS.md D129). No model call, no network, no test_frozen item; corrects nothing.
	PYTHONPATH=src $(PYTHON) scripts/l4_credit_evidence.py

l4-credit-evidence-check: ## Are the L4 manifest and packet of this tree? Rebuilds and compares; changes nothing.
	PYTHONPATH=src $(PYTHON) scripts/l4_credit_evidence.py --check

.PHONY: planalto-archive planalto-archive-check planalto-hashes planalto-hash-check planalto-hash-check-cached planalto-hashes-live planalto-tipi-hashes planalto-tipi-hashes-live planalto-text-interpreters
planalto-hashes: ## Token-stripped and text hashes of the Planalto pages, beside the raw-fetch record; writes data/manifests/planalto_source_hashes.json. Needs data/statutes/raw and the git history.
	$(PYTHON) scripts/planalto_source_hashes.py --write

planalto-hash-check: ## Both manifests agree with corpus.json and tipi_rates.json, with the raw caches when they are on disk, and with the committed archive of the pages. No network.
	$(PYTHON) scripts/planalto_source_hashes.py --check
	$(PYTHON) scripts/planalto_source_hashes.py --check --set tipi
	PYTHONPATH=src $(PYTHON) scripts/planalto_archive.py --check

planalto-hash-check-cached: ## The same comparison, refused (exit 4) unless every page of both manifests is in the raw cache on this machine: in a clean checkout planalto-hash-check compares no fetched page (D153). No network; needs data/statutes/raw and data/tipi/raw.
	$(PYTHON) scripts/planalto_source_hashes.py --check --require-cache
	$(PYTHON) scripts/planalto_source_hashes.py --check --set tipi --require-cache

planalto-archive: ## Write data/planalto_archive and data/manifests/planalto_archive.json: each Planalto page without its F5 element, as xz. Needs both raw caches; refuses a page its manifest does not pin.
	$(PYTHON) scripts/planalto_archive.py --write

planalto-archive-check: ## The archived pages are the bytes the manifests pin, carry no token, and give again every Planalto excerpt of corpus.json and every field verify_ipi_tipi.py took from its pages. No network, no cache.
	PYTHONPATH=src $(PYTHON) scripts/planalto_archive.py --check

source-archive: ## Write data/source_archive and data/manifests/source_archive.json: the SIJUT acts as fetched, the text extracted from each PDF and Word source, the rows of the TIPI spreadsheet. Needs both raw caches, pdftotext and catdoc; refuses a cached file whose SHA-256 is not the recorded one.
	PYTHONPATH=src $(PYTHON) scripts/source_archive.py --write

source-archive-check: ## Every excerpt of corpus.json that is not from a Planalto page is cut again from the archive, and tipi_rates.json is built again from the archived rows and pages. No network, no cache, no pdftotext, no catdoc.
	PYTHONPATH=src $(PYTHON) scripts/source_archive.py --check

source-archive-live: ## Fetch each of those sources once and compare its SHA-256 with the recorded one; writes data/manifests/source_archive_live_recheck.json and appends the run to data/manifests/source_archive_live_log.json (network; not part of validate).
	PYTHONPATH=src $(PYTHON) scripts/source_archive.py --live

planalto-hashes-live: ## Fetch every Planalto page twice and compare with the manifest; writes data/manifests/planalto_live_recheck.json and appends the run to data/manifests/planalto_live_log.json; a run with an unanswered fetch exits 3 and is logged only (network; not part of validate).
	$(PYTHON) scripts/planalto_source_hashes.py --live

planalto-tipi-hashes: ## The same hashes for the Planalto pages scripts/verify_ipi_tipi.py reads; writes data/manifests/planalto_tipi_source_hashes.json. Needs data/tipi/raw; does not touch tipi_rates.json.
	$(PYTHON) scripts/planalto_source_hashes.py --write --set tipi

planalto-tipi-hashes-live: ## Fetch those pages twice and compare with their manifest; writes data/manifests/planalto_tipi_live_recheck.json and appends the run to the same log (network; not part of validate).
	$(PYTHON) scripts/planalto_source_hashes.py --live --set tipi

planalto-text-interpreters: ## Hash the cached pages of both manifests under each interpreter in PYTHONS="path path ..."; writes data/manifests/planalto_text_hash_interpreters.json. Needs both raw caches; not part of validate.
	$(PYTHON) scripts/planalto_source_hashes.py --interpreters $(PYTHONS)

.PHONY: ci-receipt ci-recording-followers ci-receipt-fetch ci-ledger-refresh ci-prose-claim-record ci-red-green-pair-plan ci-red-green-pair-rehearsal ci-red-green-pair-fetch ci-red-green-conversion-candidates ci-red-green-conversion-plan ci-red-green-conversion-rehearsal ci-red-green-conversion-fetch ci-conversion-execution-plan ci-conversion-execution-check ci-recursive-conversion-readiness ci-recursive-conversion-readiness-check ci-recursive-conversion-candidate ci-wave15-run-classification ci-wave15-run-classification-check ci-wave15-write-justifications ci-conversion-rewrite integration-lane-provenance integration-lane-provenance-check integration-lane-provenance-verify ci-receipt-check ci-head-status ci-head-check ci-merged-runs-check
ci-receipt: ## Rebuild data/manifests/ci_receipt.json and docs/CI_OBSERVATIONS.md from the committed CI evidence (offline; make test checks both are current).
	$(PYTHON) scripts/ci_receipt.py build

ci-recording-followers: ## After CI evidence moves: rebuild the receipt first, then the undecided displacement input packet and generated paper files, then the reproducibility boundary (a recording commit's DECISIONS entry stales it), repeating the complete pass until no output byte moves; then run the paper gate (offline).
	PYTHONPATH=src $(PYTHON) scripts/ci_recording_followers.py build

ci-receipt-fetch: ## Record the GitHub Actions run of one pushed commit, green or not: make ci-receipt-fetch SHA=<commit> [RUN_ID=<run>] [NO_LEDGER=1]. Read-only `gh api`; needs network. Not part of validate.
	$(PYTHON) scripts/ci_receipt.py fetch --sha $(SHA) $(if $(RUN_ID),--run-id $(RUN_ID),) $(if $(NO_LEDGER),--no-ledger,)

ci-ledger-refresh: ## Refresh only the CI run ledger after every merged run has concluded; writes no exact evidence. Read-only `gh api` before one write; needs network. Not part of validate.
	$(PYTHON) scripts/ci_receipt.py refresh-ledger

ci-prose-claim-record: ## Append one typed completed-run claim: make ci-prose-claim-record SHA=<commit> RUN_ID=<run> CLAIMED_IN='DECISIONS.md D0NN'. Writes no ledger row or exact evidence; not part of validate.
	@if [ -z "$(SHA)" ] || [ -z "$(RUN_ID)" ] || [ -z "$(CLAIMED_IN)" ]; then echo "ci-prose-claim-record needs SHA=<commit> RUN_ID=<run> CLAIMED_IN='DECISIONS.md D0NN'" >&2; exit 2; fi
	$(PYTHON) scripts/ci_receipt.py record-prose-claim --sha $(SHA) --run-id $(RUN_ID) --claimed-in "$(CLAIMED_IN)"

ci-red-green-pair-plan: ## Print the exact acquisition/recording order of RED_SHA+RED_RUN_ID and GREEN_SHA [GREEN_RUN_ID]; writes nothing, never evidence.
	@if [ -z "$(RED_SHA)" ] || [ -z "$(RED_RUN_ID)" ]; then echo "ci-red-green-pair-plan needs RED_SHA=<commit> RED_RUN_ID=<run> [GREEN_SHA=<commit>] [GREEN_RUN_ID=<run>]" >&2; exit 2; fi
	$(PYTHON) scripts/ci_receipt.py pair-plan --red-sha $(RED_SHA) --red-run-id $(RED_RUN_ID) $(if $(GREEN_SHA),--green-sha $(GREEN_SHA),) $(if $(GREEN_RUN_ID),--green-run-id $(GREEN_RUN_ID),)

ci-red-green-pair-rehearsal: ## Rehearse exact red/green pair acquisition in memory; writes nothing and is not validation.
	$(PYTHON) scripts/ci_receipt.py pair-rehearsal

ci-red-green-pair-fetch: ## Acquire exact RED_SHA+RED_RUN_ID with GREEN_SHA [GREEN_RUN_ID] after the green run completed; every API read precedes every write. Network, GET only; not part of validate.
	@if [ -z "$(RED_SHA)" ] || [ -z "$(RED_RUN_ID)" ] || [ -z "$(GREEN_SHA)" ]; then echo "ci-red-green-pair-fetch needs RED_SHA=<commit> RED_RUN_ID=<run> GREEN_SHA=<commit> [GREEN_RUN_ID=<run>]" >&2; exit 2; fi
	$(PYTHON) scripts/ci_receipt.py pair-fetch --red-sha $(RED_SHA) --red-run-id $(RED_RUN_ID) --green-sha $(GREEN_SHA) $(if $(GREEN_RUN_ID),--green-run-id $(GREEN_RUN_ID),)

ci-red-green-conversion-candidates: ## Print the offline conversion rows and exact command for GREEN_SHA+GREEN_RUN_ID once that hosted run completed green; writes nothing, never evidence.
	@if [ -z "$(GREEN_SHA)" ] || [ -z "$(GREEN_RUN_ID)" ]; then echo "ci-red-green-conversion-candidates needs GREEN_SHA=<commit> GREEN_RUN_ID=<run>" >&2; exit 2; fi
	$(PYTHON) scripts/ci_merged_runs.py conversion-candidates --green-sha $(GREEN_SHA) --green-run-id $(GREEN_RUN_ID)

ci-red-green-conversion-plan: ## Print the controlled multi-red acquisition order for REDS="sha:run ..." and GREEN_SHA+GREEN_RUN_ID; writes nothing, never evidence.
	@if [ -z "$(REDS)" ] || [ -z "$(GREEN_SHA)" ] || [ -z "$(GREEN_RUN_ID)" ]; then echo "ci-red-green-conversion-plan needs REDS='<sha>:<run> ...' GREEN_SHA=<commit> GREEN_RUN_ID=<run>" >&2; exit 2; fi
	$(PYTHON) scripts/ci_receipt.py conversion-plan $(foreach spec,$(REDS),--red $(spec)) $(foreach spec,$(GREEN_EVIDENCE),--green-evidence $(spec)) --green-sha $(GREEN_SHA) --green-run-id $(GREEN_RUN_ID)

ci-red-green-conversion-rehearsal: ## Rehearse controlled multi-red conversion in memory; writes nothing and is not validation.
	$(PYTHON) scripts/ci_receipt.py conversion-rehearsal

ci-red-green-conversion-fetch: ## Acquire every exact REDS="sha:run ..." [GREEN_EVIDENCE="sha:run ..."] with exact GREEN_SHA+GREEN_RUN_ID after that green run completed; every API read precedes every write. Network, GET only; not part of validate.
	@if [ -z "$(REDS)" ] || [ -z "$(GREEN_SHA)" ] || [ -z "$(GREEN_RUN_ID)" ]; then echo "ci-red-green-conversion-fetch needs REDS='<sha>:<run> ...' GREEN_SHA=<commit> GREEN_RUN_ID=<run>" >&2; exit 2; fi
	$(PYTHON) scripts/ci_receipt.py conversion-fetch $(foreach spec,$(REDS),--red $(spec)) $(foreach spec,$(GREEN_EVIDENCE),--green-evidence $(spec)) --green-sha $(GREEN_SHA) --green-run-id $(GREEN_RUN_ID)

ci-conversion-execution-plan: ## Print the offline recursive-CI exact conversion execution plan for GREEN_SHA+GREEN_RUN_ID, including ancestor green evidence, reconciled wave-13/wave-14 rows and pending-row blocking; writes nothing, never evidence.
	@if [ -z "$(GREEN_SHA)" ] || [ -z "$(GREEN_RUN_ID)" ]; then echo "ci-conversion-execution-plan needs GREEN_SHA=<commit> GREEN_RUN_ID=<run>" >&2; exit 2; fi
	$(PYTHON) scripts/ci_conversion_execution.py plan --green-sha $(GREEN_SHA) --green-run-id $(GREEN_RUN_ID)

ci-conversion-execution-check: ## Offline structural self-check of the recursive-CI conversion execution machinery; synthetic/offline descendant shapes are used only by the check, never as green evidence.
	$(PYTHON) scripts/ci_conversion_execution.py check

ci-recursive-conversion-readiness: ## Rewrite the exact offline inventory/readiness artifact for current temporary recursive-CI rows; no hosted inspection, evidence write, validation or conversion.
	$(PYTHON) scripts/ci_recursive_conversion_readiness.py build --write

ci-recursive-conversion-readiness-check: ## The committed recursive-CI conversion inventory/readiness artifact is what the committed CI inputs give. Offline; not evidence.
	$(PYTHON) scripts/ci_recursive_conversion_readiness.py check

ci-recursive-conversion-candidate: ## Print offline candidate conversion rows for GREEN_SHA+GREEN_RUN_ID without calling either green; writes nothing, never evidence or permission.
	@if [ -z "$(GREEN_SHA)" ] || [ -z "$(GREEN_RUN_ID)" ]; then echo "ci-recursive-conversion-candidate needs GREEN_SHA=<commit> GREEN_RUN_ID=<run>" >&2; exit 2; fi
	$(PYTHON) scripts/ci_recursive_conversion_readiness.py candidate --green-sha $(GREEN_SHA) --green-run-id $(GREEN_RUN_ID)

ci-wave15-run-classification: ## Print the offline wave-15 lane-run recording classification and exact preparation rows; writes nothing, never evidence.
	$(PYTHON) scripts/ci_wave15_run_classification.py report

ci-wave15-run-classification-check: ## Fail on contradiction or actionable ledgered wave-15 recording debt; waiting-for-refresh rows are not failures. Offline; not part of validate.
	$(PYTHON) scripts/ci_wave15_run_classification.py check

ci-wave15-write-justifications: ## Dry-run controlled wave-15 justification appends. With WRITE=1 appends only rows whose exact ledger row and controlled prose claim already exist; never records claims or refreshes the ledger.
	$(PYTHON) scripts/ci_wave15_run_classification.py write-justifications $(if $(WRITE),--write,)

integration-lane-provenance: ## Rewrite data/integration/ci_wave18_lane_run_provenance.json (WAVE=<wave> for another): machine-derived run-id-to-lane-commit pairing and the only correct prose lines for downstream narratives. Offline; reads the committed ledger and git ancestry (D282).
	$(PYTHON) scripts/integration_lane_run_provenance.py build --wave $(if $(WAVE),$(WAVE),wave18)

integration-lane-provenance-check: ## The committed lane/run provenance is what this tree derives, the typed input carries no run id, ancestry and prose claims agree, and every lane-branch ledger run is accounted (also a test). Writes nothing; never evidence.
	$(PYTHON) scripts/integration_lane_run_provenance.py check --wave $(if $(WAVE),$(WAVE),wave18)

integration-lane-provenance-verify: ## Fail (exit 2) when FILE pairs a known wave lane run id with the wrong lane commit: the downstream integration-result control. TEXT=1 scans prose lines instead of JSON structure. Offline; writes nothing.
	@if [ -z "$(FILE)" ]; then echo "integration-lane-provenance-verify needs FILE=<path>" >&2; exit 2; fi
	$(PYTHON) scripts/integration_lane_run_provenance.py verify-pairing "$(FILE)" --wave $(if $(WAVE),$(WAVE),wave18) $(if $(TEXT),--text,)

ci-conversion-rewrite: ## After the receipt is rebuilt: remove only exact-observed temporary rows and convert only rows whose permanent cancellation condition holds. With WRITE=1 writes data/manifests/ci_merged_run_justifications.json; otherwise prints the controlled rewrite. Offline; not part of validate.
	$(PYTHON) scripts/ci_merged_runs.py conversion-rewrite $(if $(WRITE),--write,)

.PHONY: ci-temporary-rows-decision-packet ci-temporary-rows-decision-packet-check
ci-temporary-rows-decision-packet: ## Rewrite the undecided joined packet of every temporary recursive-CI row against every candidate run-displacement rule, and its generated document. Offline; decides, fetches and converts nothing.
	$(PYTHON) scripts/ci_temporary_rows_decision_packet.py build --write

ci-temporary-rows-decision-packet-check: ## The joined temporary-row/displacement packet and its document are what the committed CI inputs give; still undecided. Offline; not evidence.
	$(PYTHON) scripts/ci_temporary_rows_decision_packet.py check

.PHONY: ci-run-displacement-packet ci-run-displacement-packet-check
ci-run-displacement-packet: ## Rewrite the machine-readable undecided run-displacement owner/operator packet and its generated owner document from committed CI evidence. Offline; decides and fetches nothing.
	$(PYTHON) scripts/ci_run_displacement.py packet --write

ci-run-displacement-packet-check: ## The machine-readable run-displacement packet and owner document are what committed CI evidence gives; still undecided. Offline.
	$(PYTHON) scripts/ci_run_displacement.py packet

ci-receipt-check: ## The committed CI receipt/table are what the evidence gives, the ledger agrees with stored runs and latest listed runs, no typed claim is contradicted, and every red observation has a green observed descendant (offline; reads git).
	$(PYTHON) scripts/ci_receipt.py check

ci-head-status: ## Where HEAD stands against the observed commits (docs/CI_RECEIPT.md). Reads git and the receipt; writes nothing; never an observation of HEAD.
	$(PYTHON) scripts/ci_receipt.py head-status

ci-head-check: ## Gate before a tag or a run: HEAD is observed green, or differs from one green observed commit only in the receipt's own files. Not part of validate.
	$(PYTHON) scripts/ci_receipt.py head-check

ci-merged-runs-check: ## Every run in the history of HEAD that did not conclude success is an observation, or a row of data/manifests/ci_merged_run_justifications.json whose condition holds (offline; reads git; also a test).
	$(PYTHON) scripts/ci_merged_runs.py check

.PHONY: final-validation-chain-rehearsal final-validation-chain-status final-validation-run-status
final-validation-chain-rehearsal: ## Rehearse the local-validation/hosted-observation ordering in memory; writes nothing and is not validation (also a test).
	$(PYTHON) scripts/final_validation_chain.py rehearsal

final-validation-chain-status: ## Offline facts about the local receipt, committed CI evidence and recursive recording order of HEAD or REV; writes nothing, never an observation.
	$(PYTHON) scripts/final_validation_chain.py status $(if $(REV),--rev $(REV),)

final-validation-run-status: ## Read-only hosted status of SHA=<commit> [RUN_ID=<run>]; writes nothing and records no evidence. Needs network.
	@if [ -z "$(SHA)" ]; then echo "final-validation-run-status needs SHA=<commit>" >&2; exit 2; fi
	$(PYTHON) scripts/final_validation_chain.py run-status --sha $(SHA) $(if $(RUN_ID),--run-id $(RUN_ID),)

.PHONY: authorization-render-evidence
authorization-render-evidence: ## Ask GitHub's Markdown endpoint how it renders an authorization line in four contexts; writes data/manifests/authorization_render_evidence.json (read-only `gh api`; network; not part of validate). Grants nothing, reads no entry.
	$(PYTHON) scripts/authorization_render_evidence.py --write

.PHONY: wave2-synthetic wave2-synthetic-check
wave2-synthetic: ## Planted synthetic answers through the audit, scorer, decision function, wording, abstention and control readings and the call estimator; writes data/manifests/wave2_synthetic_rehearsal.json (minutes; not part of validate). No model call.
	env -u OPENCODE_API_KEY -u CONTABENCH_API_KEY -u CONTABENCH_API_BASE_URL PYTHONPATH=src $(PYTHON) -m contabench.rehearsal.synthetic --config data/rehearsal/wave2_config.mock.json --usage-dir data/withdrawn/pilot_d043/llm_runs --out data/manifests/wave2_synthetic_rehearsal.json

wave2-synthetic-check: ## Rebuild every scenario of the synthetic rehearsal and compare bytes (minutes). make test rebuilds three scenarios and checks the source hash.
	env -u OPENCODE_API_KEY -u CONTABENCH_API_KEY -u CONTABENCH_API_BASE_URL PYTHONPATH=src $(PYTHON) -m contabench.rehearsal.synthetic --config data/rehearsal/wave2_config.mock.json --usage-dir data/withdrawn/pilot_d043/llm_runs --out data/manifests/wave2_synthetic_rehearsal.json --check

.PHONY: index-leak-audit
index-leak-audit: ## Count val_cal answers reproduced from dev gold by the item number a prompt prints; writes data/manifests/index_leak_audit.json. No model call, no test_frozen.
	PYTHONPATH=src $(PYTHON) scripts/index_leak_audit.py > /dev/null

.PHONY: leak-probe-preflight leak-probe-rehearsal leak-probe-rehearsal-check
leak-probe-preflight: ## Why `make leak-probe` would be refused on this tree, decided before test_frozen exists (DECISION=D0NN also checks the entry). Builds dev and val_cal only; writes nothing (DECISIONS.md D076).
	PYTHONPATH=src $(PYTHON) -m typer contabench.cli run leak-probe-preflight $(if $(DECISION),--frozen-access-decision $(DECISION),)

leak-probe-rehearsal: ## Walk the authorized probe on a stand-in split in a temporary copy; writes data/manifests/leak_probe_rehearsal.json and the generated block of docs/LEAK_PROBE_OPERATOR_PACKET.md (about a minute; never builds test_frozen; not part of validate).
	PYTHONPATH=src $(PYTHON) scripts/leak_probe_rehearsal.py --write

leak-probe-rehearsal-check: ## Rerun that rehearsal and fail if the manifest or the packet block differ. Writes nothing.
	PYTHONPATH=src $(PYTHON) scripts/leak_probe_rehearsal.py --check

.PHONY: frozen-guard-controls frozen-guard-controls-check
frozen-guard-controls: ## Negative controls of the guards on test_frozen: refusals by every generator, defects planted in text, authorization lines that grant nothing; writes data/manifests/frozen_guard_controls.json. Never builds test_frozen (DECISIONS.md D095).
	PYTHONPATH=src $(PYTHON) scripts/frozen_guard_controls.py --write

frozen-guard-controls-check: ## Rerun those controls and fail if one does not hold or the manifest differs (also a test). Writes nothing.
	PYTHONPATH=src $(PYTHON) scripts/frozen_guard_controls.py --check

.PHONY: legal-l234-evidence legal-l234-evidence-check
legal-l234-evidence: ## Findings L2, L3 and L4 of issue 32 one level below their packets: acts and articles the quoted wording points at and the tree does not hold, each source-editing policy as a patch under data/legal_prototypes/ applied and reversed in a scratch copy with every moved dev and val_cal item, questions for a tax professional in Portuguese, and the policies each answer leaves standing; writes data/manifests/legal_l234_review_evidence.json, docs/LEGAL_L234_REVIEW_EVIDENCE.md and docs/LEGAL_L234_PERGUNTAS_AO_REVISOR.md (DECISIONS.md D151). Edits no source file, decides nothing; no model call, no network, no test_frozen item (about half a minute; make test checks it is current).
	PYTHONPATH=src $(PYTHON) scripts/legal_l234_review_evidence.py

legal-l234-evidence-check: ## Fail if the committed L2/L3/L4 evidence manifest or its two documents are not what the tree produces. Writes nothing.
	PYTHONPATH=src $(PYTHON) scripts/legal_l234_review_evidence.py --check

.PHONY: legal-source-acquisition legal-source-acquisition-check
legal-source-acquisition: ## The acts and veto messages the L2/L3/L4 wording points at and the tree does not hold: the address each archived Planalto page links for it (none requested), the fetch order, the offline execution packet, the provenance record a fetched page must carry with planted refusals, and questions in Portuguese about the sources; writes data/legal_archive/acquisition_plan.json, data/legal_archive/execution_packet.json, docs/LEGAL_L234_SOURCE_ACQUISITION_PLAN.md, docs/LEGAL_SOURCE_EXECUTION_PACKET.md and docs/LEGAL_L234_PERGUNTAS_SOBRE_FONTES.md (DECISIONS.md D170, D182). Fetches nothing, decides nothing; no model call, no test_frozen item.
	PYTHONPATH=src $(PYTHON) scripts/legal_source_acquisition.py

legal-source-acquisition-check: ## Fail if the acquisition plan, execution packet or their documents are not what the tree produces, if a planted record is not refused, or if a record of data/legal_archive/acquisition_ledger.json does not pin its page (DECISIONS.md D170, D182). Writes nothing, fetches nothing.
	PYTHONPATH=src $(PYTHON) scripts/legal_source_acquisition.py --check

.PHONY: reviewer-answer-intake reviewer-answer-intake-check
reviewer-answer-intake: ## The machine path an answer of the tax professional would travel: the question index of the D151/D170 evidence manifests cross-checked against the generated Portuguese documents, the answer-ledger schema and its refusals, the consequence engine over the survivorship matrix and the follows lines, planted controls in scratch, and the answer sheet in Portuguese laid out one-to-one with the record; writes data/manifests/reviewer_answer_intake.json, data/legal_archive/answer_ledger.json (empty), docs/REVIEWER_ANSWER_INTAKE.md and docs/LEGAL_L234_FOLHA_DE_RESPOSTAS.md (DECISIONS.md D201). Asks no professional, records no answer, fetches nothing, decides nothing; no model call, no test_frozen item (seconds).
	PYTHONPATH=src $(PYTHON) scripts/reviewer_answer_intake.py

reviewer-answer-intake-check: ## Fail if the committed intake packet, ledger or documents are not what the tree produces, if a planted answer is not refused, or if a record of data/legal_archive/answer_ledger.json is invalid (DECISIONS.md D201). Writes nothing, asks nothing (also a test).
	PYTHONPATH=src $(PYTHON) scripts/reviewer_answer_intake.py --check

.PHONY: legal-l234-prototype-tests legal-l234-prototype-tests-check
legal-l234-prototype-tests: ## Run a fixed list of test files against each patch under data/legal_prototypes/ in a scratch copy of the tracked files, and once with no patch; record the tests that fail with the patch and pass without in data/manifests/legal_l234_prototype_tests.json and docs/LEGAL_L234_PROTOTYPE_TESTS.md (DECISIONS.md D151). Not the full suite; one pytest process at a time; edits no source file, decides nothing (minutes per patch on a loaded machine; not a step of validate).
	PYTHONPATH=src $(PYTHON) scripts/legal_l234_prototype_tests.py

legal-l234-prototype-tests-check: ## Fail if a patch is not the one the recorded run was made on or the document is not what the manifest gives; print whether src/ or a listed test file moved since (stale, exit 0). Runs no test and writes nothing.
	PYTHONPATH=src $(PYTHON) scripts/legal_l234_prototype_tests.py --check

.PHONY: m15-offset-cap m15-offset-cap-check
m15-offset-cap: ## Statutory basis of the 2026 offset cap (mutant M15), where it binds, and the options and questions left open (D165); writes data/manifests/m15_offset_cap.json and docs/M15_OFFSET_CAP_PACKET.md. Seconds; dev and val_cal in memory, no test_frozen item.
	PYTHONPATH=src $(PYTHON) scripts/m15_offset_cap.py

m15-offset-cap-check: ## The committed M15 manifest and packet are what this tree gives (also a test). Writes nothing.
	PYTHONPATH=src $(PYTHON) scripts/m15_offset_cap.py --check

.PHONY: selective-pair-packages selective-pair-packages-check
selective-pair-packages: ## Findings L2 and L3 of issue 32 (IPI with Imposto Seletivo on a Zona Franca good; an exported extraction) under every policy, with the archived wording, the reach in source and on dev and val_cal; writes data/manifests/selective_pair_decision_packages.json and the block in docs/SELECTIVE_PAIRS_OPERATOR_PACKET.md (DECISIONS.md D128). Changes no engine file; no model call; no test_frozen (seconds; make test checks it is current).
	PYTHONPATH=src $(PYTHON) scripts/selective_pair_decision_packages.py --write

selective-pair-packages-check: ## Fail if the committed L2/L3 packages or the packet block are not what the tree produces. Writes nothing.
	PYTHONPATH=src $(PYTHON) scripts/selective_pair_decision_packages.py

.PHONY: strict-json-packages strict-json-packages-check
strict-json-packages: ## The two strict-parsing choices D077 left open (amount type; T1-Real envelope) read under every policy on committed rows and on dev and val_cal gold; writes data/manifests/strict_json_decision_packages.json and the block in docs/STRICT_JSON_OPERATOR_PACKET.md. Changes no parser; no model call; no test_frozen (seconds; make test checks it is current).
	env -u OPENCODE_API_KEY -u CONTABENCH_API_KEY -u CONTABENCH_API_BASE_URL PYTHONPATH=src $(PYTHON) scripts/strict_json_decision_packages.py --write

strict-json-packages-check: ## Fail if the committed strict-parsing packages or the packet block are not what the tree produces. Writes nothing.
	env -u OPENCODE_API_KEY -u CONTABENCH_API_KEY -u CONTABENCH_API_BASE_URL PYTHONPATH=src $(PYTHON) scripts/strict_json_decision_packages.py

.PHONY: prompt-frame-shadow prompt-frame-shadow-check
prompt-frame-shadow: ## Compare candidate prompt frames with the tree's on dev and val_cal, in memory; writes data/manifests/prompt_frame_shadow.json and the block in docs/PROMPT_FRAME_SHADOW.md. Changes no prompt; no model call; no test_frozen (DECISIONS.md D082).
	PYTHONPATH=src $(PYTHON) scripts/prompt_frame_shadow.py build --write

prompt-frame-shadow-check: ## The committed shadow comparison is what this tree gives, and the rewrite still equals the unmerged lane's hashes. Writes nothing; about a minute; not part of validate.
	PYTHONPATH=src $(PYTHON) scripts/prompt_frame_shadow.py build --check

.PHONY: loss-profile-derivation loss-profile-derivation-check loss-profile-evidence-fetch
loss-profile-derivation: ## What each coefficient of the loss profiles rests on (ISSUES.md issue 31): writes data/manifests/loss_profile_derivation.json and docs/LOSS_PROFILES.md from data/loss_evidence. No network, no model call, changes no profile.
	PYTHONPATH=src $(PYTHON) scripts/loss_profile_derivation.py build

loss-profile-derivation-check: ## The committed derivation manifest and document are what this tree gives, and the archived pages and series are the ones the fetch record names (also a test). Writes nothing.
	PYTHONPATH=src $(PYTHON) scripts/loss_profile_derivation.py check

loss-profile-evidence-fetch: ## Fetch again the three Planalto pages and the BCB SELIC series the derivation reads (network; each source twice); rewrites data/loss_evidence. Not part of validate. Run loss-profile-derivation after it.
	$(PYTHON) scripts/loss_profile_derivation.py fetch

.PHONY: loss-profile-sensitivity loss-profile-sensitivity-check
loss-profile-sensitivity: ## What each of the six open loss-profile choices moves (ISSUES.md issue 31, D127): prices floor, number-only and scripted answers on dev and val_cal under every level the derivation manifest holds; writes data/manifests/loss_profile_sensitivity.json and docs/LOSS_PROFILE_DECISION_PACKET.md. About a minute. No model call, no test_frozen, no profile changed. Run after loss-profile-derivation.
	PYTHONPATH=src $(PYTHON) scripts/loss_profile_sensitivity.py build

loss-profile-sensitivity-check: ## The committed sensitivity manifest and decision packet are what this tree gives (also a test). Writes nothing.
	PYTHONPATH=src $(PYTHON) scripts/loss_profile_sensitivity.py check

.PHONY: loss-profile-deepening loss-profile-deepening-check
loss-profile-deepening: ## The decision evidence of D127 read further (ISSUES.md issue 31, D149): choices taken together, the fee and the arm that abstains, every reading of H5 named there, the intervals under other draws, and what adopting or taking back each level changes; writes data/manifests/loss_profile_decision_deepening.json and docs/LOSS_PROFILE_DECISION_DEEPENING.md. About a minute. No model call, no test_frozen, no profile changed, nothing decided. Run after loss-profile-sensitivity.
	PYTHONPATH=src $(PYTHON) scripts/loss_profile_decision_deepening.py build

loss-profile-deepening-check: ## The committed deepening manifest and document are what this tree gives (also a test). Writes nothing.
	PYTHONPATH=src $(PYTHON) scripts/loss_profile_decision_deepening.py check

.PHONY: strict-json-consequences strict-json-consequences-check
strict-json-consequences: ## What each strict-parsing policy does one level below the packet: the rows that move and what they agreed with, where the two choices meet, what a walk back does not restore, the README rows, sentences and hash-holding files that follow, and hostile probes; writes data/manifests/strict_json_policy_consequences.json and the block in docs/STRICT_JSON_POLICY_CONSEQUENCES.md. Changes no parser, walks no migration; no model call; no test_frozen (seconds; make test checks it is current; DECISIONS.md D126).
	env -u OPENCODE_API_KEY -u CONTABENCH_API_KEY -u CONTABENCH_API_BASE_URL PYTHONPATH=src $(PYTHON) scripts/strict_json_policy_consequences.py --write

strict-json-consequences-check: ## Fail if the committed consequences manifest or its document block are not what the tree produces. Writes nothing.
	env -u OPENCODE_API_KEY -u CONTABENCH_API_KEY -u CONTABENCH_API_BASE_URL PYTHONPATH=src $(PYTHON) scripts/strict_json_policy_consequences.py

.PHONY: strict-json-evidence strict-json-evidence-check
strict-json-evidence: ## The committed prediction (strict-json-consequences) beside the committed walk (strict-json-rehearsal) for each strict-parsing policy and pair: files predicted stale against files moved, the walked pair against its single walks, what each stage restored, every source variant written and written back on a temporary copy of the two parser files and read in memory on hostile text, and the signature gate tried on a signature written nowhere; writes data/manifests/strict_json_decision_evidence.json and the block in docs/STRICT_JSON_DECISION_EVIDENCE.md. Chooses no policy, changes no parser, walks no migration; no model call; no test_frozen (about a minute; make test checks it is current; DECISIONS.md D150).
	env -u OPENCODE_API_KEY -u CONTABENCH_API_KEY -u CONTABENCH_API_BASE_URL PYTHONPATH=src $(PYTHON) scripts/strict_json_decision_evidence.py --write

strict-json-evidence-check: ## Fail if the committed decision evidence or its document block are not what the tree produces. Writes nothing.
	env -u OPENCODE_API_KEY -u CONTABENCH_API_KEY -u CONTABENCH_API_BASE_URL PYTHONPATH=src $(PYTHON) scripts/strict_json_decision_evidence.py

.PHONY: signing-reader-parity signing-reader-parity-check
signing-reader-parity: ## The four signing readers of DECISIONS.md (authorization, strict-parsing, H4, closure) on hostile text in memory, at the file and on one CommonMark page; withdrawals across gaps; candidate repairs applied in memory only; the committed files each reader edit would move. Writes data/signing_readers/reader_parity.json and the block in docs/SIGNING_READER_PARITY.md. Changes no reader, signs and authorizes nothing; no model call; no test_frozen (seconds; make test checks it is current; DECISIONS.md D167).
	env -u OPENCODE_API_KEY -u CONTABENCH_API_KEY -u CONTABENCH_API_BASE_URL PYTHONPATH=src $(PYTHON) scripts/signing_reader_parity.py --write

signing-reader-parity-check: ## Fail if the committed reader-parity manifest or its document block are not what the tree produces. Writes nothing.
	env -u OPENCODE_API_KEY -u CONTABENCH_API_KEY -u CONTABENCH_API_BASE_URL PYTHONPATH=src $(PYTHON) scripts/signing_reader_parity.py

.PHONY: strict-json-unwalked-pair-design strict-json-unwalked-pair-design-check
strict-json-unwalked-pair-design: ## A protocol for the strict-parsing pairs no scenario walks: the scenario each would add, what it is predicted to move, the runs (two interpreters, a second environment, a second machine) and conditions that would pass or reject its evidence, restoration routes and rollback; writes data/manifests/strict_json_unwalked_pair_design.json and the block in docs/STRICT_JSON_UNWALKED_PAIR_PROTOCOL.md. Runs nothing, edits no bound file, chooses no policy; no model call; no test_frozen (seconds; make test checks it is current; DECISIONS.md D169).
	env -u OPENCODE_API_KEY -u CONTABENCH_API_KEY -u CONTABENCH_API_BASE_URL PYTHONPATH=src $(PYTHON) scripts/strict_json_unwalked_pair_design.py --write

strict-json-unwalked-pair-design-check: ## Fail if the committed unwalked-pair design or its document block are not what the tree produces. Writes nothing.
	env -u OPENCODE_API_KEY -u CONTABENCH_API_KEY -u CONTABENCH_API_BASE_URL PYTHONPATH=src $(PYTHON) scripts/strict_json_unwalked_pair_design.py

.PHONY: strict-json-unwalked-pair-readiness strict-json-unwalked-pair-readiness-check
strict-json-unwalked-pair-readiness: ## The executable-readiness package for the strict-parsing pairs no scenario walks: exact command blocks, durable logs, machine/interpreter controls, pair-selection matrix, predicted consequences and the operator signature checklist; writes data/manifests/strict_json_unwalked_pair_execution_readiness.json and the block in docs/STRICT_JSON_UNWALKED_PAIR_EXECUTION_READINESS.md. Runs no rehearsal, edits no bound file, selects no pair and signs nothing; no model call; no test_frozen (seconds; make test checks it is current; DECISIONS.md D180).
	env -u OPENCODE_API_KEY -u CONTABENCH_API_KEY -u CONTABENCH_API_BASE_URL PYTHONPATH=src $(PYTHON) scripts/strict_json_unwalked_pair_execution_readiness.py --write

strict-json-unwalked-pair-readiness-check: ## Fail if the committed unwalked-pair readiness package or its document block are not what the tree produces. Writes nothing.
	env -u OPENCODE_API_KEY -u CONTABENCH_API_KEY -u CONTABENCH_API_BASE_URL PYTHONPATH=src $(PYTHON) scripts/strict_json_unwalked_pair_execution_readiness.py

.PHONY: strict-json-followers
strict-json-followers: ## Rebuild the coupled strict-parsing generated followers in explicit dependency order (consequences, evidence, unwalked-pair design, execution readiness), repeating the complete pass until no output byte moves and refusing oscillation. Every write is by the owning builder; no parser or rehearsal changes, no model call, no test_frozen (about a minute per pass on a shared machine; not part of validate; DECISIONS.md D212).
	env -u OPENCODE_API_KEY -u CONTABENCH_API_KEY -u CONTABENCH_API_BASE_URL PYTHONPATH=src $(PYTHON) scripts/strict_json_followers.py

.PHONY: strict-json-rehearsal strict-json-rehearsal-check strict-json-rehearsal-dry-run strict-json-rehearsal-dry-run-check strict-json-status strict-json-signoff-check strict-json-signoff-template
strict-json-rehearsal: ## Walk the migration each rehearsed strict-parsing policy needs on temporary copies of the tree, and its reversal; writes data/manifests/strict_json_migration_rehearsal.json, the block of docs/STRICT_JSON_MIGRATION.md, and the record and progress log of the run. Six stages, one child process at a time; a finished stage is kept outside the tree and the same command continues after it if stopped (ARGS="--work-dir DIR", "--only STAGE", "--redo STAGE", "--step-timeout SECONDS"). Changes no parser of the tree; no model call; no test_frozen (tens of minutes on a shared machine; not part of validate; DECISIONS.md D113, D119).
	env -u OPENCODE_API_KEY -u CONTABENCH_API_KEY -u CONTABENCH_API_BASE_URL PYTHONPATH=src $(PYTHON) scripts/strict_json_migration.py rehearse --write $(ARGS)

strict-json-rehearsal-dry-run: ## Before the rehearsal: its preconditions on one temporary copy, and planted defects the harness has to notice (a parser of another policy, a stray file, a moved row, a failing or hanging step, a checkpoint of another tree, a stopped stage). Walks no migration step; writes data/manifests/strict_json_rehearsal_dry_run.json (about a minute; no model call; no test_frozen; D119).
	env -u OPENCODE_API_KEY -u CONTABENCH_API_KEY -u CONTABENCH_API_BASE_URL PYTHONPATH=src $(PYTHON) scripts/strict_json_migration.py dry-run --write

strict-json-rehearsal-dry-run-check: ## Rerun the dry run and fail if a precondition does not hold, a planted defect goes unnoticed or the committed file differs. Writes nothing in the tree.
	env -u OPENCODE_API_KEY -u CONTABENCH_API_KEY -u CONTABENCH_API_BASE_URL PYTHONPATH=src $(PYTHON) scripts/strict_json_migration.py dry-run

strict-json-rehearsal-check: ## Is the committed rehearsal of this tree? Compares the files it depends on and the document block; reruns nothing (make test does the same).
	env -u OPENCODE_API_KEY -u CONTABENCH_API_KEY -u CONTABENCH_API_BASE_URL PYTHONPATH=src $(PYTHON) scripts/strict_json_migration.py check

strict-json-status: ## Which strict-parsing policy each parser of this tree implements, by its source and by what it reads on the packet's probes.
	PYTHONPATH=src $(PYTHON) scripts/strict_json_migration.py status

strict-json-signoff-check: ## Fail if data/manifests/strict_json_signoff.json is not held by the parsers, the packet, the rehearsal and a signing line in DECISIONS.md. Passes on the unsigned record while the parsers are the tree's. Writes nothing.
	PYTHONPATH=src $(PYTHON) scripts/strict_json_migration.py signoff-check

strict-json-signoff-template: ## Print the record and the DECISIONS.md line a signature would be: make strict-json-signoff-template ARGS="--amount-type string_only --t1-real-envelope one_object_bare_or_fenced". Writes nothing and signs nothing.
	PYTHONPATH=src $(PYTHON) scripts/strict_json_migration.py signoff-template $(ARGS)

.PHONY: evidence-completion-matrix evidence-completion-matrix-check evidence-completion-matrix-status
evidence-completion-matrix: ## Cross-domain conservative completion matrix and execution rehearsal map for professional review/minimum-blind, legal evidence, strict parsing and H4; writes data/manifests/evidence_completion_matrix.json and the generated block of docs/EVIDENCE_COMPLETION_MATRIX.md (DECISIONS.md D258). Reads committed files; chooses, signs, enrolls, fetches, contacts and authorizes nothing.
	PYTHONPATH=src $(PYTHON) scripts/evidence_completion_matrix.py build --write

evidence-completion-matrix-check: ## The committed evidence-completion matrix and document are what this tree gives, every tri-state completion control holds, and no open state is recolored (also a test). Writes nothing.
	PYTHONPATH=src $(PYTHON) scripts/evidence_completion_matrix.py build

evidence-completion-matrix-status: ## Print the blocked completion predicates by domain; exits 2 while any domain is incomplete. Performs nothing.
	PYTHONPATH=src $(PYTHON) scripts/evidence_completion_matrix.py status

.PHONY: operator-evidence-execution-matrix operator-evidence-execution-matrix-check operator-evidence-execution-matrix-status
operator-evidence-execution-matrix: ## Consolidated open-state execution matrix for professional-review, legal, strict-parsing, loss-profile and H4 obligations: executable packets, exact asks, acceptance criteria, consequence pricing, missing evidence and rehearsal gaps; writes data/manifests/operator_evidence_execution_matrix.json and the generated block of docs/OPERATOR_EVIDENCE_EXECUTION_MATRIX.md (DECISIONS.md D267). Reads committed files; executes, contacts, fetches, signs, enrolls and decides nothing.
	PYTHONPATH=src $(PYTHON) scripts/operator_evidence_execution_matrix.py build --write

operator-evidence-execution-matrix-check: ## The consolidated operator/professional evidence execution matrix is what this tree gives, with no open state recolored as evidence (also a test). Writes nothing.
	PYTHONPATH=src $(PYTHON) scripts/operator_evidence_execution_matrix.py build

operator-evidence-execution-matrix-status: ## Print the indexed open asks; exits 2 while evidence and decisions remain open. Performs nothing and authorizes nothing.
	PYTHONPATH=src $(PYTHON) scripts/operator_evidence_execution_matrix.py status

.PHONY: evidence-provenance evidence-provenance-check evidence-provenance-status review-kind-plantings-repeat
evidence-provenance: ## Label the committed records that are a stand-in, a planting record, a scripted control, an offline check or a live recheck, from the facts in each; writes data/manifests/evidence_provenance.json and the generated block of docs/EVIDENCE_PROVENANCE.md (D153). Committed files only; repeats no run. Rerun after any labelled record, the closure specification or a file under data/manifests changes.
	PYTHONPATH=src $(PYTHON) scripts/evidence_provenance.py build --write

evidence-provenance-check: ## The labels are what this tree gives and nothing refused: no stand-in report at the real path, no closure gate or paper file reading a labelled record outside the list (also a test). Writes nothing.
	PYTHONPATH=src $(PYTHON) scripts/evidence_provenance.py build

evidence-provenance-status: ## One line per labelled record and per claim; no record labelled is production evidence. Writes nothing.
	PYTHONPATH=src $(PYTHON) scripts/evidence_provenance.py status

review-kind-plantings-repeat: ## Run the reviewer-kind plantings once more in a temporary copy and set the rows against the committed record's; writes data/manifests/review_kind_plantings_repeat.json and leaves the committed record as it is (minutes, one pytest process at a time; not part of validate). Not a review. Then make evidence-provenance.
	PYTHONPATH=src $(PYTHON) scripts/evidence_provenance.py repeat-review-kind

.PHONY: closure-matrix closure-matrix-check closure-status closure-preflight closure-controls closure-controls-check
closure-matrix: ## Rewrite data/manifests/closure_matrix.json and the generated blocks of docs/CLOSURE_MATRIX.md and docs/CLOSURE_SIGNOFF_PACKETS.md: every open gate, its owner, what it waits on, the evidence missing (DECISIONS.md D117). Reads committed files; no model call, no test_frozen, decides nothing.
	PYTHONPATH=src $(PYTHON) scripts/closure_matrix.py build --write

closure-matrix-check: ## The committed closure matrix and its two documents are what this tree gives (also a test). Writes nothing.
	PYTHONPATH=src $(PYTHON) scripts/closure_matrix.py build

closure-status: ## The closure matrix with the hash-dependent gates (leak evidence, statute-mutants report, the tag) evaluated on this clone, and the entries of DECISIONS.md the spec has not ingested. One gate runs one test in a git archive export of HEAD under a temporary directory. Writes nothing in the tree.
	PYTHONPATH=src $(PYTHON) scripts/closure_matrix.py status

closure-preflight: ## Why an action would be refused today, per owner, with the step that moves each reason: make closure-preflight ACTION=tag|leak_probe|freeze_generation|confirmatory_run [OWNER=operator|owner|reviewers|outside_party|session] [FORMAT=json]. Exits 2 when refused. Performs nothing and authorizes nothing.
	PYTHONPATH=src $(PYTHON) scripts/closure_matrix.py preflight $(ACTION) $(if $(OWNER),--owner $(OWNER),) $(if $(filter json,$(FORMAT)),--json,)

closure-controls: ## Dry-run refusal controls of the closure matrix on scripted text, in memory; writes data/manifests/closure_controls.json.
	PYTHONPATH=src $(PYTHON) scripts/closure_matrix.py controls --write

closure-controls-check: ## The committed refusal controls are what this tree gives and all held (also a test). Writes nothing.
	PYTHONPATH=src $(PYTHON) scripts/closure_matrix.py controls

.PHONY: generated-map-check merge-staleness-check head-staleness-check generated-staleness-trace generated-staleness-history generated-staleness-records-check generated-staleness-supplementary-trace generated-staleness-retirement generated-staleness-retirement-check generated-staleness-coverage-boundary generated-staleness-coverage-boundary-check generated-staleness-controls generated-staleness-controls-check
generated-map-check: ## data/staleness/generated_file_map.json against the tree: every target ending in -check is the check of an entry or is set aside with a reason, and so is every tracked file under a directory the map calls generated (also a test; seconds). Runs no check.
	$(PYTHON) scripts/generated_staleness.py map-check

merge-staleness-check: ## After a merge commit and before the next: run, in a scratch clone of COMMIT (default HEAD), the check of every map entry whose inputs or outputs moved since SINCE (default the first parent). Exits 2 and names the entries when one fails. Reads the commit, not the working tree; one process; writes nothing in the tree (DECISIONS.md D147). ONLY="id id" limits it.
	$(PYTHON) scripts/generated_staleness.py audit --commit $(or $(COMMIT),HEAD) --since $(or $(SINCE),$(or $(COMMIT),HEAD)^1) $(if $(ONLY),--only $(ONLY),)

head-staleness-check: ## The same on every entry of the map, with nothing skipped: the audit of a final head. Tens of minutes on a shared machine; not part of validate.
	$(PYTHON) scripts/generated_staleness.py audit --commit $(or $(COMMIT),HEAD) $(if $(ONLY),--only $(ONLY),)

generated-staleness-trace: ## Every entry on HEAD with each Python process traced, then each output altered by one byte in turn; writes data/manifests/generated_file_trace.json and its block of docs/GENERATED_STALENESS.md. Exits 2 when a check opened a tracked file its entry does not name or did not notice an altered output. Tens of minutes; not part of validate.
	$(PYTHON) scripts/generated_staleness.py trace --write $(if $(ONLY),--only $(ONLY),)

generated-staleness-history: ## Read the first-parent chain from BASE to HEAD: which check fails at which commit, which commit first, whether it is a merge and what its second parent says; writes data/manifests/generated_staleness_history.json and its block of the document. make generated-staleness-history BASE=<commit>. Rewrites no commit. Long; not part of validate.
	@if [ -z "$(BASE)" ]; then echo "generated-staleness-history needs BASE=<commit the chain starts at>" >&2; exit 2; fi
	$(PYTHON) scripts/generated_staleness.py history --base $(BASE) --write

generated-staleness-records-check: ## Do the primary history/trace, the controlled supplementary endpoint trace and the openly retired unread-history scope together cover every map entry under the strict reader? Runs no check again. Not part of validate.
	$(PYTHON) scripts/generated_staleness.py history-check

generated-staleness-supplementary-trace: ## Heavy evidence regeneration, not part of validate: run the ordinary traced audit for exactly the hand-written retired scope at the fixed endpoint and write data/manifests/generated_file_trace_supplementary_wave14.json. Alters outputs only in a scratch clone; not history.
	$(PYTHON) scripts/generated_staleness.py supplementary-trace --commit 363b93d6e7a4d7b2abe6421dba21df3982e12ee7 --write

generated-staleness-retirement: ## Write the machine-readable open retirement of the exact unread generated-file history scope, carrying the supplementary endpoint trace hash and immutable git-only workload measurements. Runs no check and claims no retired-interval coverage.
	$(PYTHON) scripts/generated_staleness.py retirement --write

generated-staleness-retirement-check: ## The open retirement is exactly the hand-written scope, the original records still lack it, the supplementary endpoint trace is controlled, integration-step keeps the merge audit, and the artifact is regenerated bytes. Runs no check.
	$(PYTHON) scripts/generated_staleness.py retirement-check

generated-staleness-coverage-boundary: ## Write the D264 scoped coverage boundary: current-tree byte-identity surveillance of hand-written prose outside generated blocks for exactly the nine measured documentation outputs, plus the machine-explicit permanent limitation of the retired unread interval. Runs no owning check and reconstructs no history.
	$(PYTHON) scripts/generated_staleness.py coverage-boundary --write

generated-staleness-coverage-boundary-check: ## The D264 coverage boundary is regenerated bytes and stays narrow: prose surveillance is byte identity only, not semantic review or retroactive endpoint coverage; unread history remains permanently missing, never coverage. Runs no check.
	$(PYTHON) scripts/generated_staleness.py coverage-boundary-check

generated-staleness-controls: ## Planted cases on a scripted repository under a temporary directory (a merge of two current lanes, a merge that rebuilds, a lane already stale, an input the map lacks, defects of the map); writes data/manifests/generated_staleness_controls.json (seconds). Not a reading of this repository.
	$(PYTHON) scripts/generated_staleness.py controls --write

generated-staleness-controls-check: ## The committed planted cases are what this tree gives and all held (also a test). Writes nothing.
	$(PYTHON) scripts/generated_staleness.py controls

.PHONY: gb-renewal-design gb-renewal-design-check gb-renewal-record-check
gb-renewal-design: ## Renewal design of the Guard G-b evidence (ISSUES.md issue 22): what moved since the evidence commit, whose decision content a seed draws, the gated counts on stand-ins, instrument and record controls; writes data/manifests/gb_renewal_design.json and the block in docs/GB_RENEWAL_PROTOCOL.md. Builds dev and val_cal only, never test_frozen or its seed; no probe, no model call. Needs the evidence commit in the clone.
	PYTHONPATH=src $(PYTHON) scripts/gb_renewal_design.py --write

gb-renewal-design-check: ## The committed renewal design and its document block are what this tree gives (also a test). Writes nothing.
	PYTHONPATH=src $(PYTHON) scripts/gb_renewal_design.py --check

gb-renewal-record-check: ## data/manifests/gb_renewal_record.json against DECISIONS.md, the engine, the design manifest and the ledger. Passes on the undecided record; grants nothing. Not part of validate.
	PYTHONPATH=src $(PYTHON) scripts/gb_renewal_design.py --record-check

.PHONY: integration-lanes integration-step integration-chain integration-chain-check integration-chain-report integration-skip-list validate-receipt validate-receipt-harvest validate-receipt-status integration-adopt-receipts push-gate-install push-gate-status integration-gate-controls integration-gate-controls-check merge-validation-backfill merge-validation-backfill-check merge-validation-backfill-collect merge-validation-backfill-status merge-validation-structural-barrier merge-validation-structural-barrier-check validation-receipt-portability validation-receipt-portability-check validation-receipt-portability-verify
INTEGRATION_GATE = $(PYTHON) scripts/integration_gate.py --pytest $(PYTEST) --ruff $(RUFF)
integration-lanes: ## Before merging: does each lane tip in REFS="a b ..." collect its tests and pass lint, read in a scratch clone with the tip's own Makefile? Exits 2 naming the tips that do not (DECISIONS.md D160). Writes nothing.
	@if [ -z "$(REFS)" ]; then echo "integration-lanes needs REFS=\"<lane ref> ...\"" >&2; exit 2; fi
	$(INTEGRATION_GATE) lanes $(REFS)

integration-step: ## After each merge and before the next: COMMIT (default HEAD) read in a scratch clone: collection, lint, the test files in PROBE="tests/x.py ...", and the generated-file audit since the first parent (merge-staleness-check). Exits 2 naming what fails. Reads the commit, not the working tree; writes nothing (D160).
	$(INTEGRATION_GATE) step --commit $(or $(COMMIT),HEAD) $(if $(PROBE),--probe $(PROBE),)

integration-chain: ## Read the first-parent chain BASE..HEAD (or HEAD=...) commit by commit, collection, lint and PROBE files, and write data/integration/chains/NAME.json and its block of docs/INTEGRATION_ORDER.md. Rewrites no commit; minutes per commit; not part of validate (D160).
	@if [ -z "$(BASE)" ] || [ -z "$(NAME)" ]; then echo "integration-chain needs BASE=<commit> NAME=<record name>" >&2; exit 2; fi
	$(INTEGRATION_GATE) chain --base $(BASE) --head $(or $(HEAD),HEAD) --name $(NAME) $(if $(PROBE),--probe $(PROBE),) --write

integration-merge-validation: ## Derive the first-parent merge heads of BASE..HEAD (or HEAD=...) and their committed validate receipts and collection records into data/integration/merge_validation/NAME.json and the document block. Reruns nothing (D178).
	@if [ -z "$(BASE)" ] || [ -z "$(NAME)" ]; then echo "integration-merge-validation needs BASE=<commit> NAME=<record name>" >&2; exit 2; fi
	$(INTEGRATION_GATE) merge-validation --base $(BASE) --head $(or $(HEAD),HEAD) --name $(NAME) --write

integration-chain-check: ## The committed chain and merge-validation records against themselves and the history they name, the receipts in the tree against their commits, and the document blocks against them. Reruns nothing (also a test; seconds).
	$(INTEGRATION_GATE) chain-check

integration-merge-validation-check: ## The committed merge-validation records against the committed receipts, chain records and history they name. Same reader as integration-chain-check; separate so the generated-file map can name the merge-validation artifact. Reruns nothing.
	$(INTEGRATION_GATE) chain-check

merge-validation-backfill: ## Derive the exact merge-head validation backfill record of BASE..HEAD (or HEAD=...) into data/integration/merge_validation_backfill/NAME.json and the document block. Reads git and committed evidence; reruns no validation (D196).
	@if [ -z "$(BASE)" ] || [ -z "$(NAME)" ]; then echo "merge-validation-backfill needs BASE=<commit> NAME=<record name>" >&2; exit 2; fi
	$(PYTHON) scripts/merge_validation_backfill.py build --base $(BASE) --head $(or $(HEAD),HEAD) --name $(NAME) --write

merge-validation-backfill-check: ## The committed backfill records and document block are what git and the committed evidence give. Reruns nothing (also a test; seconds).
	$(PYTHON) scripts/merge_validation_backfill.py check

merge-validation-backfill-collect: ## Heavy integration step, deliberately not part of validate: sequentially collect exact validate receipts for merge heads of NAME. Optional COMMIT=<sha> selects one; LIMIT=<n> is diagnostic. Writes receipts outside the tree, preserves red receipts, never overwrites one.
	@if [ -z "$(NAME)" ]; then echo "merge-validation-backfill-collect needs NAME=<record name>" >&2; exit 2; fi
	$(PYTHON) scripts/merge_validation_backfill.py collect --name $(NAME) $(if $(COMMIT),--commit $(COMMIT),) $(if $(LIMIT),--limit $(LIMIT),) --python $(PYTHON) --pytest $(PYTEST) --ruff $(RUFF)

merge-validation-backfill-status: ## Print local and committed exact-receipt presence for merge heads of NAME. Reads receipts only; runs nothing.
	@if [ -z "$(NAME)" ]; then echo "merge-validation-backfill-status needs NAME=<record name>" >&2; exit 2; fi
	$(PYTHON) scripts/merge_validation_backfill.py status --name $(NAME)

merge-validation-structural-barrier: ## Write the owner/operator packet and controlled supplementary-record mechanism for the recursive merge-validation barrier, plus the push-gate installation boundary and scripted rehearsal. Reads committed artifacts; installs no hook, reruns no validation and decides nothing (D208, D217).
	$(PYTHON) scripts/merge_validation_structural_barrier.py --write

merge-validation-structural-barrier-check: ## The structural-barrier packet, push-gate installation boundary/rehearsal block, document block and planted controls are what the committed inputs give. Installs nothing, reruns nothing (also a test; seconds).
	$(PYTHON) scripts/merge_validation_structural_barrier.py

integration-chain-report: ## Beside each recorded commit: testable or not, a validate receipt in the tree, and what the ledger and the typed claims hold of its hosted runs, read now and stored nowhere. Writes nothing.
	$(INTEGRATION_GATE) chain-report

integration-skip-list: ## The commits the chain records name as not testable, one per line, for git bisect skip.
	@$(INTEGRATION_GATE) skip-list

validate-receipt: ## Run make validate on COMMIT (default HEAD) of a clean tree (SCRATCH=1: exact historic commits too, without moving this checkout) and write its receipt outside the tree; the push gate reads it. Exit 1 when validate failed or left the tree changed, 2 when the tree is not the commit (D160). Revision-2 receipts also carry controlled-environment capture and a portable companion with a compressed complete log; scratch remains non-sterile recorder-tool evidence. Durable progress is written before the command starts, with attempt-specific logs; VALIDATE_TIMEOUT=seconds is an explicit runner bound whose expiry is incomplete evidence, never a validation failure.
	$(INTEGRATION_GATE) record-validate $(if $(SCRATCH),--scratch,) --commit $(or $(COMMIT),HEAD) $(if $(VALIDATE_TIMEOUT),--validate-timeout $(VALIDATE_TIMEOUT),)

validate-receipt-harvest: ## Harvest durable validate-progress state of COMMIT (default HEAD) without rerunning validation: a dead running attempt becomes an unobserved interruption, never a failure or pass.
	$(INTEGRATION_GATE) harvest-validate-progress --commit $(or $(COMMIT),HEAD)

validate-receipt-status: ## Would the push gate let COMMIT (default HEAD) through? Reads the local receipt; runs nothing. If none exists, prints durable interrupted/timeout progress state when present.
	$(INTEGRATION_GATE) receipt-status --commit $(or $(COMMIT),HEAD)

integration-adopt-receipts: ## Copy the local validate receipts of ancestors of HEAD (never of HEAD), plus their schema-valid portable companions and digest-valid compressed complete logs, into data/integration/validate_receipts/ and rebuild the document block.
	$(INTEGRATION_GATE) adopt-receipts

validation-receipt-portability: ## Rebuild the committed validation-receipt portability manifest from committed raw receipts, portable companions and compressed logs. Offline; reruns no validation (D278).
	$(PYTHON) scripts/validation_receipt_portability.py build --write

validation-receipt-portability-check: ## The committed validation-receipt portability manifest is what this tree gives. Offline; reruns no validation (also a test).
	$(PYTHON) scripts/validation_receipt_portability.py build

validation-receipt-portability-verify: ## Independent-verifier consumption check of one portable package: make validation-receipt-portability-verify PACKAGE=<file>. Artifact integrity only, never a validation verdict or sterile/hosted evidence.
	@if [ -z "$(PACKAGE)" ]; then echo "validation-receipt-portability-verify needs PACKAGE=<portable receipt package>" >&2; exit 2; fi
	$(PYTHON) scripts/validation_receipt_portability.py verify-file "$(PACKAGE)"

push-gate-install: ## Install the pre-push hook of this clone: a push to a ref named in data/integration/push_gate.json is refused without a validate receipt of the commit pushed. Local only; git push --no-verify goes past it. Leaves another hook as it is.
	$(INTEGRATION_GATE) install-hook

push-gate-status: ## Is the hook installed in this clone, and which refs are gated?
	$(INTEGRATION_GATE) hook-status

.PHONY: author-email-history author-email-identity author-email-hooks-install author-email-hooks-status
AUTHOR_EMAIL_CONTROL = $(PYTHON) scripts/author_email_control.py
author-email-history: ## Every commit reachable from HEAD carries the author and committer e-mail of AGENTS.md rule 10, or is a row of the closed ledger data/integration/author_email_exceptions.json. Exit 2 names the commits; exit 3 is a clone whose history cannot be read, never a pass (also a test; seconds). Writes nothing and rewrites no commit.
	$(AUTHOR_EMAIL_CONTROL) check

author-email-identity: ## Before committing or merging: would the next commit of this clone carry the e-mail of AGENTS.md rule 10 as author and committer? Exit 2 prints the repo-local remedy. Changes no setting.
	$(AUTHOR_EMAIL_CONTROL) identity

author-email-hooks-install: ## Install pre-commit and pre-merge-commit hooks that run author-email-identity, so a commit or merge with another e-mail is refused before it exists. Local only; --no-verify, cherry-pick, rebase and am go past them. Leaves another hook as it is.
	$(AUTHOR_EMAIL_CONTROL) install-hooks

author-email-hooks-status: ## Are both author e-mail hooks installed in this clone? Exit 2 when one is not.
	$(AUTHOR_EMAIL_CONTROL) hook-status

integration-gate-controls: ## Planted cases on a scripted repository (a lane that does not collect, a merge chain with a defect inside it, git bisect run, receipts and the hook through git push); writes data/integration/controls.json (seconds).
	$(INTEGRATION_GATE) controls --write

.PHONY: segmented-validate segmented-validate-resume segmented-validate-harvest segmented-validate-status segmented-validate-audit
SEGMENT_SIZE ?= 25
segmented-validate: ## Supplementary resumable validation evidence on COMMIT (default HEAD) in a scratch clone: every validate step, with pytest split into resumable segments. Writes outside the tree; never a substitute for make validate or a push-gate receipt (D183; not part of validate).
	$(PYTHON) scripts/segmented_validate.py --python $(PYTHON) --pytest $(PYTEST) --ruff $(RUFF) run --scratch --commit $(or $(COMMIT),HEAD) --segment-size $(SEGMENT_SIZE) $(if $(STEP_TIMEOUT),--timeout-seconds $(STEP_TIMEOUT),)

segmented-validate-resume: ## Resume one segmented validation run: make segmented-validate-resume RUN_DIR=/path/to/run. Writes only inside that run directory; not part of validate.
	@if [ -z "$(RUN_DIR)" ]; then echo "segmented-validate-resume needs RUN_DIR=<run directory printed by segmented-validate>" >&2; exit 2; fi
	$(PYTHON) scripts/segmented_validate.py --python $(PYTHON) --pytest $(PYTEST) --ruff $(RUFF) resume $(RUN_DIR) $(if $(STEP_TIMEOUT),--timeout-seconds $(STEP_TIMEOUT),)

segmented-validate-harvest: ## Mark a dead segmented runner's partial state interrupted without rerunning anything: make segmented-validate-harvest RUN_DIR=/path/to/run. Never a failure or pass.
	@if [ -z "$(RUN_DIR)" ]; then echo "segmented-validate-harvest needs RUN_DIR=<run directory>" >&2; exit 2; fi
	$(PYTHON) scripts/segmented_validate.py harvest $(RUN_DIR)

segmented-validate-status: ## Print the honest state of one segmented validation run: make segmented-validate-status RUN_DIR=/path/to/run. Exits non-zero unless its limited proof_of_no_failure is true.
	@if [ -z "$(RUN_DIR)" ]; then echo "segmented-validate-status needs RUN_DIR=<run directory>" >&2; exit 2; fi
	$(PYTHON) scripts/segmented_validate.py status $(RUN_DIR)

segmented-validate-audit: ## Check the durable files of one segmented validation run against each other without rerunning anything: make segmented-validate-audit RUN_DIR=/path/to/run. Not part of validate.
	@if [ -z "$(RUN_DIR)" ]; then echo "segmented-validate-audit needs RUN_DIR=<run directory>" >&2; exit 2; fi
	$(PYTHON) scripts/segmented_validate.py check $(RUN_DIR)

integration-gate-controls-check: ## The committed planted cases are what this tree gives and all held (also a test). Writes nothing.
	$(INTEGRATION_GATE) controls

.PHONY: operator-decisions operator-decisions-check operator-decisions-status
operator-decisions: ## Rewrite data/manifests/operator_decision_register.json and the generated block of docs/OPERATOR_DECISION_REGISTER.md from data/operator/decision_register.json (DECISIONS.md D171). Reads committed files; decides nothing.
	PYTHONPATH=src $(PYTHON) scripts/operator_decisions.py build --write

operator-decisions-check: ## The operator decision register is what this tree gives and nothing is refused: no row decided without an entry and a moved state, no row undecided once its record moved, no listed question without a row, no sentence saying the operator decided (also a test). Writes nothing.
	PYTHONPATH=src $(PYTHON) scripts/operator_decisions.py build

operator-decisions-status: ## One line per row of the operator decision register and per refusal; exit 2 on a refusal. Writes nothing.
	PYTHONPATH=src $(PYTHON) scripts/operator_decisions.py status

.PHONY: operator-decision-agenda operator-decision-agenda-check operator-decision-agenda-status
operator-decision-agenda: ## Rewrite data/manifests/operator_decision_agenda.json and the generated block of docs/OPERATOR_DECISION_AGENDA.md from the committed register, closure matrix and evidence packets (DECISIONS.md D184). Reads committed files; decides nothing.
	PYTHONPATH=src $(PYTHON) scripts/operator_decision_agenda.py build --write

operator-decision-agenda-check: ## The owner/operator execution agenda is what this tree gives: dependencies, minimum decision subsets, exact evidence, no-decision consequences and prose-detection state; nothing decided (also a test). Writes nothing.
	PYTHONPATH=src $(PYTHON) scripts/operator_decision_agenda.py build

operator-decision-agenda-status: ## Print the agenda counts and per-milestone decision-subset sizes; exit 2 on a refusal. Writes nothing.
	PYTHONPATH=src $(PYTHON) scripts/operator_decision_agenda.py status

.PHONY: operator-execution-runbook operator-execution-runbook-check operator-execution-runbook-status
operator-execution-runbook: ## Rewrite data/manifests/operator_execution_runbook.json and docs/OPERATOR_EXECUTION_RUNBOOK.md from the committed professional, legal, strict, signing, H4, loss-profile, push-gate/merge-chain policy, paper-choice, closure-matrix and operator packages, including the unified machine-checked dependency agenda (DECISIONS.md D197, D227, D268). Reads committed files; decides, signs, authorizes and fetches nothing.
	PYTHONPATH=src $(PYTHON) scripts/operator_execution_runbook.py build --write

operator-execution-runbook-check: ## The consolidated operator execution runbook is what this tree gives: dependencies, blockers, hashes, commands, exact evidence, deferral consequences and machine-checked closure/operator rows; nothing decided (also a test). Writes nothing.
	PYTHONPATH=src $(PYTHON) scripts/operator_execution_runbook.py build

operator-execution-runbook-status: ## Print the consolidated runbook's current blockers; exits 2 while execution is blocked. Writes nothing and performs nothing.
	PYTHONPATH=src $(PYTHON) scripts/operator_execution_runbook.py status

.PHONY: operator-evidence-endgame operator-evidence-endgame-check operator-evidence-endgame-status
operator-evidence-endgame: ## Endgame machine-verifiable reader joining the professional-review, legal, strict-parsing, loss-profile and H4 evidence packets to current absence states, the 37 undecided operator rows and the 50 open before-tag gate consequences; writes data/manifests/operator_evidence_endgame.json and the generated block of docs/OPERATOR_EVIDENCE_ENDGAME.md (DECISIONS.md D276). Reads committed files; executes, contacts, fetches, signs, enrolls and decides nothing.
	PYTHONPATH=src $(PYTHON) scripts/operator_evidence_endgame.py build --write

operator-evidence-endgame-check: ## The operator evidence endgame reader is what this tree gives: input hashes, absence states, decision consequences and before-tag gate joins are current, with no open state recolored as evidence (also a test). Writes nothing.
	PYTHONPATH=src $(PYTHON) scripts/operator_evidence_endgame.py build

operator-evidence-endgame-status: ## Print the endgame absence/open blockers; exits 2 while evidence and decisions remain open. Performs nothing and authorizes nothing.
	PYTHONPATH=src $(PYTHON) scripts/operator_evidence_endgame.py status

.PHONY: operator-evidence-reversal-atlas operator-evidence-reversal-atlas-check operator-evidence-reversal-atlas-status
operator-evidence-reversal-atlas: ## Exact committed operator/professional questions, artifact dependency edges, machine-stated consequences and rehearsal/hard-stop reversal surfaces across professional review, legal, strict parsing and H4; writes data/manifests/operator_evidence_reversal_atlas.json and the generated block of docs/OPERATOR_EVIDENCE_REVERSAL_ATLAS.md (DECISIONS.md D298). Reads committed files; executes, contacts, fetches, signs, enrolls and decides nothing.
	PYTHONPATH=src $(PYTHON) scripts/operator_evidence_reversal_atlas.py build --write

operator-evidence-reversal-atlas-check: ## The reversal atlas is what this tree gives: exact questions, dependency edges, consequence joins and reversal surfaces current, with no open state recolored as evidence (also a test). Writes nothing.
	PYTHONPATH=src $(PYTHON) scripts/operator_evidence_reversal_atlas.py build

operator-evidence-reversal-atlas-status: ## Print the reversal atlas open inventory; exits 2 while questions remain undecided, unanswered or unsigned. Performs nothing and authorizes nothing.
	PYTHONPATH=src $(PYTHON) scripts/operator_evidence_reversal_atlas.py status

.PHONY: owner-operator-prerequisites owner-operator-prerequisites-check owner-operator-prerequisites-status
owner-operator-prerequisites: ## Consolidated machine-verifiable owner/operator evidence packets and executable prerequisites across RFB/Guard G-b, professional, legal, strict, H4, loss, paper-choice, operator rows and before-tag gates; writes data/manifests/owner_operator_prerequisites.json and docs/OWNER_OPERATOR_PREREQUISITES.md (DECISIONS.md D283). Reads committed files; executes, contacts, fetches, signs, enrolls, authorizes and decides nothing.
	PYTHONPATH=src $(PYTHON) scripts/owner_operator_prerequisites.py build --write

owner-operator-prerequisites-check: ## The consolidated owner/operator prerequisite binder is what this tree gives: input hashes, copied runbook/boundary commands, absence states and gate consequences current, with no prerequisite recolored as permission or evidence (also a test). Writes nothing.
	PYTHONPATH=src $(PYTHON) scripts/owner_operator_prerequisites.py build

owner-operator-prerequisites-status: ## Print the consolidated owner/operator evidence blockers; exits 2 while evidence and decisions remain open. Performs nothing and authorizes nothing.
	PYTHONPATH=src $(PYTHON) scripts/owner_operator_prerequisites.py status
