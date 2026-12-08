# Brand

The README's mark, hero and results figure. One script writes all six SVGs in `docs/assets/`
and none is edited by hand.

## Palette

| role | light file | dark file | used for |
|---|---|---|---|
| ink | `#111111` | `#fffff5` | the staircase line, the label on it, figure marks and text |
| accent, sky blue | `#1790e0` | `#62c6ff` | the transaction in the hero, one tread in the mark |
| muted | `#666660` | `#9a9a90` | the stale-law line and label, the years, axis text |
| mid | `#b9b8ab` | `#4d5662` | the blocks the stale law leaves behind |
| mass | `#ecebe0` | `#212830` | the ground under the staircase |
| rule | `#d9d8cb` | `#2f3742` | figure gridlines |

No ground is drawn. The files sit on `#ffffff` and `#0d1117`, where the accents measure 3.44:1
and 9.95:1. A shape keeps its role in both files. Stroke weights are 5 and 2, 4.5 and 1.8 on dark.

## The mark

A staircase drawn as one stroke with right-angle steps, going down. A tread is a tax regime and
a riser is a rule change. The treads are uneven because the reform phases in unevenly. One tread
is the accent, and a square block stands on it: the transaction, asked under that regime.
Canvas `0 0 75 50`, stroke 6, block 10. No letters.

## The hero and the figure

The hero is the same staircase on `0 0 880 300`, read left to right in time. One year is 74
units wide, so tread widths follow the engine's regimes in `src/contabench/rules/transition.py`.
Riser heights are drawn, not data. The five accent blocks stand at the T7 trajectory dates. The
dashed line carries the first tread on, and the mid blocks on it are where the `stale_law` floor
leaves the same transaction. Each line is named at its right end. The four labels are Satoshi
Medium, lowercase, size 24, stored as outlines in the script. The font is not in this repository.

The figure is a plain chart of every arm in `MEASUREMENT_CARD.json`, in a system font stack.
Every number on it is read from the card and printed to the two decimals the README table uses.

Regenerate: `python scripts/make_readme_figure.py`, standard library only, after `make baselines`
or `make card` changes the card. Commit the six SVGs.
