# Brand

The README's mark, hero and results figure. One script writes all six SVGs in `docs/assets/`
and none is edited by hand.

## Palette

| role | light file | dark file | used for |
|---|---|---|---|
| ink | `#111111` | `#fffff5` | the staircase, the blocks, figure marks and labels |
| accent, sky blue | `#1790e0` | `#62c6ff` | one tread: the regime under test |
| muted | `#666660` | `#9a9a90` | the stale-law line, axis and gridlines |

The files carry no ground. They are drawn for `#ffffff` and `#0d1117`, where the two accents
measure 3.44:1 and 9.95:1. One accent only, on the mark and hero. No gradients or shadows.

## The mark

A staircase drawn as one stroke with right-angle steps, going down. A tread is a tax regime and
a riser is a rule change. The treads are uneven because the reform phases in unevenly. One tread
is the accent, and a square block stands on it: the transaction, asked under that regime.
Canvas `0 0 75 50`, stroke 6, block 10. No letters.

## The hero and the figure

The hero is the same staircase at full length on `0 0 880 300`, stroke 10, block 22. One year is
80 units wide, so tread widths follow the engine's regimes in
`src/contabench/rules/transition.py`: up to 2025, 2026, 2027 to 2028, each year of 2029 to 2032,
and 2033 on. Riser heights are drawn, not data. The five blocks stand at the T7 trajectory
dates. The dotted line carries the first tread on, and the hollow blocks on it are where the
`stale_law` floor leaves the same transaction. The two labels are Satoshi Medium, lowercase,
stored as outlines in the script. The font is not in this repository.

The figure is a plain chart of every arm in `MEASUREMENT_CARD.json`, in a system font stack.
Every number on it is read from the card and printed to the two decimals the README table uses.

## Regenerate

`python scripts/make_readme_figure.py`, standard library only. Run it after `make baselines` or
`make card` changes the card, and commit the six SVGs.
