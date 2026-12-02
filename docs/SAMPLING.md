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
| `dev` | `stale_law` | `387.22` | `317.47` | `309.50` | `493.74` |
| `dev` | `schema_only` | `1214.38` | `1104.97` | `1106.94` | `1564.55` |
| `dev` | `flag_everything` | `1650.13` | `1603.01` | `1557.98` | `1605.60` |
| `dev` | `always_abstain` | `624.52` | `726.74` | `459.60` | `758.71` |
| `dev` | `zero_tax_floor` | `2028.33` | `1817.47` | `1975.42` | `2439.48` |
| `val_cal` | `oracle_engine` | `0.00` | `0.00` | `0.00` | `0.00` |
| `val_cal` | `stale_law` | `349.78` | `374.49` | `304.76` | `395.07` |
| `val_cal` | `schema_only` | `1161.88` | `1192.14` | `1016.57` | `1583.95` |
| `val_cal` | `flag_everything` | `1614.45` | `1682.66` | `1426.37` | `1573.53` |
| `val_cal` | `always_abstain` | `610.68` | `647.45` | `447.19` | `785.11` |
| `val_cal` | `zero_tax_floor` | `1978.87` | `1922.97` | `1965.28` | `2531.80` |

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

Different in every split, and so a marker of the split and not held-out content:

- **The split frame.** The opening line, the document prefix, the sales channels, the closing request and the company-name lists are fixed per split in `src/contabench/generators/suite.py`. `1820` of `1820` prompts name their own split through the opening line and closing request, and none of the three compared frame fields is equal in `dev` and `val_cal`.

Two consequences. A model can tell from a prompt which split it is in. And the closing request differs by split, so a confidence threshold fitted on `val_cal` is fitted under one wording of the request and applied on `test_frozen` under another; the effect of that wording on answers or confidence has not been measured.

## Prompt similarity

Nearest-neighbour Jaccard over 3-word shingles of the rendered prompt, median over the items of `val_cal` (across) and of `dev` with the item itself, or in T7 its trajectory, left out (inside). The variable part is the prompt less the shingles every prompt of its own split and family carries.

| Family | Whole prompt, across | Whole prompt, inside `dev` | Variable part, across | Variable part, inside `dev` |
|---|---:|---:|---:|---:|
| `T1_ncm_rgi` | `0.7000` | `0.8362` | `0.3412` | `0.3623` |
| `T2_fiscal_coding` | `0.6775` | `0.8141` | `0.2099` | `0.2468` |
| `T3_simples_nacional` | `0.5466` | `0.6733` | `0.1806` | `0.1972` |
| `T4_iss_lc116` | `0.4605` | `0.6269` | `0.3932` | `0.3802` |
| `T5_nfse_audit` | `0.5993` | `0.7491` | `0.3426` | `0.3592` |
| `T6_transition_calc` | `0.7854` | `0.8803` | `0.3854` | `0.4105` |
| `T7_temporal_trajectories` | `0.8281` | `0.9125` | `0.3913` | `0.4203` |

The share of items whose nearest MinHash neighbour is at or above `0.5000`, with the leak probe's signature, is `0.8670` across the splits and `1.0000` inside `dev`.

Reading. On the whole prompt, a `val_cal` item is farther from `dev` than a `dev` item is from the rest of `dev`. On the variable part the two are close. So the distance between the splits on the whole prompt is mostly the frame. The high MinHash share that `data/manifests/leak_probe.json` reports for `test_frozen` is of the same kind as the figure inside one split: it measures the family text, and a threshold on it separates nothing. The variable part still includes the company names and channels, which are split-specific, so it is not a pure measure of content.

## Not done

- No subset of `test_frozen` is defined, and the split is not generated by any code added under D052.
- The frame was not changed. Changing it moves every prompt and every `inputs_sha256`.
- Nothing gates `dev` against `val_cal`; that no item repeats on this tree is a count, not a guarantee.
- No paraphrase-robust or embedding similarity was computed; the measure is lexical.
