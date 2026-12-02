# Item subsets, population and what "held out" means

Decided in `DECISIONS.md` D052. Every figure here is read from `data/manifests/item_subsets.json` (`make item-subsets`) or `data/manifests/heldout_dev_val_cal.json` (`make heldout`), and `tests/test_heldout.py` fails if a quoted figure differs from its file. Nothing here was measured on `test_frozen`, and no model was called.

## Population

The population of a split is what `generate_full_split(split, n_per_family=100)` returns at the split's own seed. It is the population `data/manifests/gold_hashes.json` hashes. The sampling unit is the item in T1 to T6 and the trajectory (five items) in T7.

This is a population of generator draws. It is not a sample of Brazilian transactions, filings or taxpayers, and no weight in it comes from a real frequency. A statement about it is a statement about the generator at that seed and size.

## Subsets

| Subset | Rule |
|---|---|
| `first10` | The first 10 units of every family, in generation order. This is the subset `--limit-per-family 10` gives and the one every withdrawn pilot run answered. |
| `r1` to `r5` | Five replicates of 10 units per family, drawn from the units `first10` does not hold. |

For a replicate, the units of a family outside `first10` are ordered by stratum (the `as_of` year in T1 to T6, the trajectory kind in T7) and shuffled inside each stratum by a generator seeded with the design seed, the split, the family and the stratum. Replicate `j` takes every `step`-th unit from offset `j - 1`, where `step` is the pool size divided by 10, rounded down. The replicates of a family therefore share no unit with each other or with `first10`, hold exactly 10 units, and take from each stratum its share of the pool, give or take one unit.

The selection reads identifiers, family, date, trajectory kind and trajectory membership. It reads no fact, prompt or gold value and no model output (`tests/test_item_subsets.py` blanks them and gets the same subsets).

A model-arm run on a replicate is `contabench eval-llm --item-subset r1` on `dev` or `val_cal`. Its files carry `_sub-r1` in the name and its summary carries `item_subset`. `--item-subset` is refused on `test_frozen`, with `--limit-per-family`, at a population size other than 100, and for `first10` (which `--limit-per-family 10` already names). No such run exists yet.

## What the choice of 10 units does to a fixed policy

The floor arms are programs, so their scores on the six subsets differ only through the items chosen. `EFL_bps`, profile `audit_strict`, mean over items:

| Split | Arm | Population | `first10` | Lowest replicate | Highest replicate |
|---|---|---:|---:|---:|---:|
| `dev` | `oracle_engine` | `0.00` | `0.00` | `0.00` | `0.00` |
| `dev` | `stale_law` | `387.22` | `317.31` | `309.59` | `493.74` |
| `dev` | `schema_only` | `1214.38` | `1105.06` | `1106.78` | `1564.39` |
| `dev` | `flag_everything` | `1650.19` | `1603.10` | `1557.98` | `1605.60` |
| `dev` | `always_abstain` | `624.52` | `726.74` | `459.60` | `758.71` |
| `dev` | `zero_tax_floor` | `2028.23` | `1817.32` | `1975.27` | `2439.32` |
| `val_cal` | `oracle_engine` | `0.00` | `0.00` | `0.00` | `0.00` |
| `val_cal` | `stale_law` | `349.79` | `374.33` | `304.76` | `395.07` |
| `val_cal` | `schema_only` | `1161.94` | `1192.23` | `1016.66` | `1583.95` |
| `val_cal` | `flag_everything` | `1614.52` | `1682.75` | `1426.37` | `1573.53` |
| `val_cal` | `always_abstain` | `610.68` | `647.45` | `447.19` | `785.11` |
| `val_cal` | `zero_tax_floor` | `1978.76` | `1922.81` | `1965.12` | `2531.80` |

Limits. Five replicates give a range, not an interval; the manifest reports the minimum and maximum and no standard error. The replicates are disjoint, so they vary less than independent samples of the same size would. The spread of a model need not match the spread of a floor. Accuracy and the per-subset bootstrap intervals are in the manifest.

## What is held out between two splits

Measured for `val_cal` against `dev`. The same definitions apply to `test_frozen` against the other two; that measurement belongs to the freeze and is not made here.

| Level | Definition | Gate |
|---|---|---|
| `repeat` | The decision tuple (family, date, rate schedule, every fact except names and document identifiers) occurs in the reference split. | Guard G-b forbids it against `test_frozen`. Nothing gates `dev` against `val_cal`. |
| `new_amounts` | The tuple is new; the tuple without its monetary facts (the configuration) occurs in the reference. | Reported. |
| `new_configuration` | The configuration does not occur in the reference. | Reported. |

`0` of `910` `val_cal` items repeat a `dev` decision tuple, `502` are a `dev` configuration with new amounts and `408` are a new configuration. On the lane's tree, before D046 drew T1 amounts on a grid that is disjoint by split, one T1 item repeated. In T7, `24` of `37` treated `val_cal` trajectories fall in a fact-pattern cell that `dev` also holds.

Not held out at any level:

- **The family text.** `ALVO` and the keys of `DADOS` are the same in every split.
- **The kind of case.** `577` of `910` `val_cal` items sit in a cluster identifier that `dev` also uses. In T1 to T6 a cluster names a kind of case (an NCM chapter, a service code), not a draw. T7 clusters are trajectories and are never shared.
- **The engine and the rules.** One engine prices every split.

## The frame is one for every split (D058)

Until `DECISIONS.md` D058 the opening line, the document prefix, the sales channels, the closing request and the company-name lists were fixed per split, and every prompt named its split (D052; the manifest at commit `f0e8fd4` has the count). The frame is now one (`src/contabench/generators/prompt_frame.py`, version `2`), the renderer takes no split, and the CNPJ digits, the T1 lot code and the T7 document reference no longer carry the split. The closing request is the same sentence in `dev`, `val_cal` and `test_frozen`.

What `data/manifests/heldout_dev_val_cal.json` (`split_markers`) measures on `dev` and `val_cal`:

- `0` of `1820` prompts carry a word or phrase that names a split. Gated at zero by `tests/test_prompt_frame.py`.
- `0` shingles are constant in one split's family and not in the other's. Gated at zero.
- A guess of the split from the prompt alone, by two-fold cross-validation over tokens only one split's training half uses, is right on `516`, wrong on `378` and undecided on `926` of the `1820` prompts. Reported, not gated.

| Family | Guess right | Guess wrong | Undecided |
|---|---:|---:|---:|
| `T1_ncm_rgi` | `71` | `36` | `93` |
| `T2_fiscal_coding` | `57` | `56` | `87` |
| `T3_simples_nacional` | `32` | `46` | `122` |
| `T4_iss_lc116` | `56` | `48` | `96` |
| `T5_nfse_audit` | `66` | `56` | `78` |
| `T6_transition_calc` | `64` | `56` | `80` |
| `T7_temporal_trajectories` | `170` | `80` | `370` |

Reading. Nothing constant separates the splits. The guess is a program with no fitted parameter; it is not a model and has no test of significance attached. In T1 it is right more often than wrong by design: T1 amounts sit on a grid that is disjoint by split (D046), which is what keeps a T1 case from repeating across splits. In T7 the five prompts of a trajectory share their tokens and are guessed together, so the T7 counts are of 5-prompt groups counted five times; right exceeds wrong there and the cause is not established. The variable part of a prompt can still differ between splits through what the seeds happened to draw.

## Prompt similarity

Nearest-neighbour Jaccard over 3-word shingles of the rendered prompt, median over the items of `val_cal` (across) and of `dev` with the item itself, or in T7 its trajectory, left out (inside). The variable part is the prompt less the shingles every prompt of its own split and family carries.

| Family | Whole prompt, across | Whole prompt, inside `dev` | Variable part, across | Variable part, inside `dev` |
|---|---:|---:|---:|---:|
| `T1_ncm_rgi` | `0.8357` | `0.8264` | `0.3718` | `0.3521` |
| `T2_fiscal_coding` | `0.8105` | `0.8046` | `0.2564` | `0.2405` |
| `T3_simples_nacional` | `0.7162` | `0.6605` | `0.2286` | `0.1918` |
| `T4_iss_lc116` | `0.6310` | `0.6066` | `0.4107` | `0.3750` |
| `T5_nfse_audit` | `0.7336` | `0.7366` | `0.3524` | `0.3524` |
| `T6_transition_calc` | `0.8745` | `0.8766` | `0.3958` | `0.4062` |
| `T7_temporal_trajectories` | `0.9117` | `0.9097` | `0.4203` | `0.4143` |

The share of items whose nearest MinHash neighbour is at or above `0.5000`, with the leak probe's signature, is `1.0000` across the splits and `0.9989` inside `dev`.

Reading. Under the one frame the constant text of a family is the same in both splits, and on the whole prompt and on the variable part the figure across the splits is close to the figure inside `dev`. Under frame version 1 the whole-prompt figure across was lower than inside, and that distance was the frame (the manifest at `f0e8fd4`). The MinHash share measures the family text in either case, and a threshold on it separates nothing. `data/manifests/leak_probe.json` was written under frame version 1 and its two MinHash fields are stale until `make leak-probe` is run (D058); its gate counts depend on decision content, which did not move.

## Not done

- No subset of `test_frozen` is defined, and the split is not generated by any code added under D052.
- The frame was changed by D058; every prompt and every `inputs_sha256` of `dev` and `val_cal` moved and no `gold_sha256` did (`data/manifests/prompt_frame_migration.json`).
- `test_frozen` was not generated under the new frame. That its prompts carry the same frame follows from the code (the renderer takes no split), not from a measurement.
- Nothing gates `dev` against `val_cal`; that no item repeats on this tree is a count, not a guarantee.
- No paraphrase-robust or embedding similarity was computed; the measure is lexical.
