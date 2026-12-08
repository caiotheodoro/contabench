"""Write the README's six SVGs: mark, hero and the dev-floors figure, light and dark.

    python scripts/make_readme_figure.py

Standard library only. The figure reads MEASUREMENT_CARD.json and no number in it is typed
here. The mark and hero are fixed geometry. The four hero labels are stored as outlines, so no
font file is needed to rebuild them.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CARD = ROOT / "MEASUREMENT_CARD.json"
OUT = ROOT / "docs" / "assets"

# One ladder for both grounds. A shape keeps its role in both files: big areas are mass, lines
# and labels are ink, and the accent is the transaction.
INK = {"light": "#111111", "dark": "#fffff5"}
ACCENT = {"light": "#1790e0", "dark": "#62c6ff"}
MUTED = {"light": "#666660", "dark": "#9a9a90"}
MID = {"light": "#b9b8ab", "dark": "#4d5662"}
MASS = {"light": "#ecebe0", "dark": "#212830"}
RULE = {"light": "#d9d8cb", "dark": "#2f3742"}
# Two stroke weights. Light lines look heavier on a dark ground, so the dark file is thinner.
HEAVY = {"light": 5.0, "dark": 4.5}
THIN = {"light": 2.0, "dark": 1.8}
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"
SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" role="img"><title>{title}</title>\n'


def n(value: float) -> str:
    """A coordinate without trailing zeros."""
    return f"{value:.2f}".rstrip("0").rstrip(".")


def staircase(xs: list[float], ys: list[float]) -> str:
    """One polyline: tread i runs from xs[i] to xs[i + 1] at height ys[i]."""
    d = f"M{n(xs[0])} {n(ys[0])}"
    for i, y in enumerate(ys):
        if i:
            d += f"V{n(y)}"
        d += f"H{n(xs[i + 1])}"
    return d


def slab(x0: float, x1: float, y: float, stroke: float) -> str:
    """One tread as a filled bar, corners included."""
    half = stroke / 2
    return f"M{n(x0 - half)} {n(y - half)}H{n(x1 + half)}V{n(y + half)}H{n(x0 - half)}Z"


def block(cx: float, tread_y: float, stroke: float, size: float) -> str:
    """The transaction: a square standing on a tread."""
    top = tread_y - stroke / 2 - size
    return f"M{n(cx - size / 2)} {n(top)}h{n(size)}v{n(size)}h{n(-size)}Z"


def mark(theme: str) -> str:
    """Four treads on a 75 by 50 canvas, one of them the accent, with a block on it."""
    stroke, size = 6.0, 10.0
    xs = [0.0, 24.0, 34.0, 62.0, 75.0]
    ys = [3.0, 13.0, 35.0, 47.0]
    return (
        SVG.format(w=75, h=50, title="contabench")
        + f'<path d="{staircase(xs, ys)}" fill="none" stroke="{INK[theme]}" '
        f'stroke-width="{n(stroke)}"/>\n'
        + f'<path d="{slab(xs[2], xs[3], ys[2], stroke)}" fill="{ACCENT[theme]}"/>\n'
        + f'<path d="{block(51, ys[2], stroke, size)}" fill="{INK[theme]}"/>\n</svg>\n'
    )


# Hero geometry. Time runs left to right and one year is YEAR units wide. The treads are the
# engine's regimes (rules/transition.py): up to 2025, 2026, 2027 to 2028, each year of 2029 to
# 2032, 2033 on. Riser heights are drawn, not data. The blocks stand at the five T7 trajectory
# dates, counted here in years after the first one.
HERO_W, HERO_H = 880, 300
LEFT, YEAR, BASE = 40.0, 74.0, 244.0
TREAD_YEARS = [1, 1, 2, 1, 1, 1, 1, 1]
TREAD_YS = [52.0, 86.0, 130.0, 145.0, 160.0, 175.0, 190.0, 220.0]
DATES = [(0, 0), (1, 1), (2, 2), (5, 4), (8, 7)]  # (years after the first date, tread index)
BLOCK = 22.0
STAND = 4.5  # a block's foot clears a tread's centre line by half of this
LABEL_GAP = 16.0  # from the end of a line to the label that names it
X_HEIGHT_MID = 18.2  # middle of the lowercase letters, below the top of a label's line box
BASELINE = 24.24


def label(name: str, x: float, y: float, fill: str, anchor: str = "start") -> str:
    """An outlined label. y is the top of its line box; anchor "middle" centres it on x."""
    d, width = LABELS[name]
    if anchor == "middle":
        x -= width / 2
    return f'<path transform="translate({n(x)} {n(y)})" fill="{fill}" d="{d}"/>\n'


def hero(theme: str) -> str:
    ink, accent, muted = INK[theme], ACCENT[theme], MUTED[theme]
    heavy, thin = HEAVY[theme], THIN[theme]
    xs = [LEFT]
    for years in TREAD_YEARS:
        xs.append(xs[-1] + years * YEAR)
    end = xs[-1]
    stale_y = TREAD_YS[0] - (STAND - 2.0) / 2  # the dashed line carries on the tread's top edge
    centres = [(LEFT + (after + 0.5) * YEAR, TREAD_YS[tread]) for after, tread in DATES]
    out = SVG.format(
        w=HERO_W,
        h=HERO_H,
        title="One transaction on a staircase of tax regimes, with the stale-law line above it",
    )
    # The law in force as ground to stand on: everything under the staircase.
    out += f'<path d="{staircase(xs, TREAD_YS)}V{n(BASE)}H{n(LEFT)}Z" fill="{MASS[theme]}"/>\n'
    # The stale law: the first tread carried on as if nothing changed, and the same
    # transaction left standing on it at every later date.
    out += (
        f'<path d="M{n(xs[1])} {n(stale_y)}H{n(end)}" fill="none" stroke="{muted}" '
        f'stroke-width="{n(thin)}" stroke-dasharray="6 6"/>\n'
    )
    left_behind = "".join(block(x, TREAD_YS[0], STAND, BLOCK) for x, _ in centres[1:])
    out += f'<path d="{left_behind}" fill="{MID[theme]}"/>\n'
    blocks = "".join(block(x, y, STAND, BLOCK) for x, y in centres)
    out += f'<path d="{blocks}" fill="{accent}"/>\n'
    out += (
        f'<path d="{staircase(xs, TREAD_YS)}" fill="none" stroke="{ink}" '
        f'stroke-width="{n(heavy)}"/>\n'
    )
    out += label("stale_law", end + LABEL_GAP, stale_y - X_HEIGHT_MID, muted)
    out += label("law_in_force", end + LABEL_GAP, TREAD_YS[-1] - X_HEIGHT_MID, ink)
    years_y = BASE + 30 - BASELINE
    out += label("first_year", centres[0][0], years_y, muted, "middle")
    out += label("last_year", centres[-1][0], years_y, muted, "middle")
    return out + "</svg>\n"


def nice_step(top: float, max_ticks: int = 6) -> float:
    """Smallest 1, 2 or 5 times a power of ten that needs no more than max_ticks steps."""
    power = 1.0
    while True:
        for mult in (1, 2, 5):
            if top / (mult * power) <= max_ticks:
                return mult * power
        power *= 10


def figure(theme: str, card: dict) -> str:
    """audit_strict EFL of every arm in the card, with its cluster interval."""
    ink, muted, rule = INK[theme], MUTED[theme], RULE[theme]
    line = HEAVY[theme] * 0.6
    arms = sorted(card["arms"].items(), key=lambda kv: kv[1]["efl_bps_audit_strict"])
    top = max(m["efl_bps_ci_high"] for _, m in arms)
    step = nice_step(top)
    ticks = [step * i for i in range(int(-(-top // step)) + 1)]
    x0, x1, row, pad = 244.0, 730.0, 42.0, 4.0
    bottom = pad + row * len(arms)

    def x(value: float) -> float:
        return x0 + (x1 - x0) * value / ticks[-1]

    out = SVG.format(
        w=880,
        h=n(bottom + 80),
        title="audit_strict EFL in basis points for each dev floor arm, with its cluster interval",
    )
    out += f'<g font-family="{FONT}" font-size="25">\n'
    for tick in ticks:
        out += (
            f'<path d="M{n(x(tick))} {n(pad)}V{n(bottom)}" stroke="{rule}" '
            f'stroke-width="{n(THIN[theme])}"/>\n'
            f'<text x="{n(x(tick))}" y="{n(bottom + 30)}" text-anchor="middle" '
            f'fill="{muted}">{tick:g}</text>\n'
        )
    for i, (arm, m) in enumerate(arms):
        y = pad + row * i + row / 2
        mean, low, high = m["efl_bps_audit_strict"], m["efl_bps_ci_low"], m["efl_bps_ci_high"]
        out += f'<text x="0" y="{n(y + 8.5)}" fill="{ink}">{arm}</text>\n'
        if high > low:
            out += (
                f'<path d="M{n(x(low))} {n(y)}H{n(x(high))}M{n(x(low))} {n(y - 7)}v14'
                f'M{n(x(high))} {n(y - 7)}v14" stroke="{ink}" stroke-width="{n(line)}" '
                f'fill="none"/>\n'
            )
        out += f'<circle cx="{n(x(mean))}" cy="{n(y)}" r="6" fill="{ink}"/>\n'
        out += f'<text x="880" y="{n(y + 8.5)}" text-anchor="end" fill="{ink}">{mean:.2f}</text>\n'
    out += (
        f'<text x="0" y="{n(bottom + 70)}" font-size="23" fill="{muted}">'
        f"bps of transaction value, {card['split']} split, {card['n_items']} items. "
        f"Lower is better.</text>\n</g>\n</svg>\n"
    )
    return out


# Hero labels: Satoshi Medium, lowercase, size 24, as (outline, width). The origin of each
# outline is the top left of its line box.
LABELS = {
    # "law in force"
    "law_in_force": (
        "M3.93 24.24H1.69V6.57H3.93ZM9.71 24.54Q7.84 24.54 6.78 23.56Q5.72 22.57 5.72 20.98Q5.72 "
        "19.37 6.87 18.39Q8.01 17.42 10.09 17.26L13.79 16.97V16.64Q13.79 15.65 13.43 15.06Q13.07 "
        "14.48 12.44 14.23Q11.81 13.98 11.01 13.98Q9.59 13.98 8.82 14.57Q8.04 15.15 8.04 "
        "16.22H6.07Q6.07 14.99 6.7 14.08Q7.32 13.18 8.46 12.68Q9.6 12.18 11.11 12.18Q12.58 12.18 "
        "13.67 12.69Q14.76 13.2 15.37 14.24Q15.99 15.29 15.99 16.88V24.24H14.06L13.83 22.33Q13.37 "
        "23.35 12.25 23.94Q11.14 24.54 9.71 24.54ZM10.36 22.78Q11.97 22.78 12.88 21.8Q13.8 20.82 13.8 "
        "19.19V18.55L10.81 18.8Q9.3 18.92 8.65 19.49Q7.99 20.05 7.99 20.89Q7.99 21.84 8.63 22.31Q9.27 "
        "22.78 10.36 22.78ZM20.31 24.24 16.46 12.51H18.8L20.74 18.61Q20.94 19.25 21.12 19.93Q21.3 "
        "20.61 21.46 21.39Q21.56 20.86 21.69 20.37Q21.82 19.88 21.96 19.44Q22.1 18.99 22.21 "
        "18.61L24.2 12.51H26.5L28.45 18.61Q28.53 18.82 28.62 19.17Q28.71 19.51 28.82 19.89Q28.94 "
        "20.28 29.03 20.67Q29.12 21.06 29.2 21.37Q29.31 20.9 29.42 20.46Q29.52 20.02 29.66 "
        "19.57Q29.79 19.12 29.95 18.61L31.92 12.51H34.27L30.26 24.24H28.12L26.08 17.95Q25.8 17.07 "
        "25.62 16.38Q25.44 15.7 25.35 15.21Q25.25 15.66 25.07 16.29Q24.9 16.92 24.56 17.98L22.53 "
        "24.24ZM40.85 24.24V12.51H43.09V24.24ZM41.96 9.71Q41.34 9.71 40.91 9.27Q40.47 8.83 40.47 "
        "8.23Q40.47 7.61 40.91 7.17Q41.34 6.73 41.96 6.73Q42.57 6.73 43.01 7.17Q43.44 7.61 43.44 "
        "8.23Q43.44 8.83 43.01 9.27Q42.57 9.71 41.96 9.71ZM47.65 24.24H45.41V12.51H47.44L47.68 "
        "14.31Q48.24 13.3 49.29 12.74Q50.34 12.18 51.58 12.18Q53.89 12.18 54.98 13.49Q56.08 14.81 "
        "56.08 17.05V24.24H53.83V17.56Q53.83 15.79 53.06 15.01Q52.29 14.22 51 14.22Q49.41 14.22 48.53 "
        "15.26Q47.65 16.29 47.65 18.01ZM62.59 12.51H69.36V14.4H62.59ZM69.43 6.68V8.61Q69.22 8.61 "
        "68.96 8.61Q68.71 8.61 68.42 8.61Q67.32 8.61 66.95 9.14Q66.57 9.68 66.57 "
        "10.63V24.24H64.33V10.63Q64.33 9.18 64.82 8.29Q65.3 7.4 66.14 6.99Q66.97 6.57 68.04 "
        "6.57Q68.37 6.57 68.74 6.6Q69.1 6.62 69.43 6.68ZM69.36 18.36Q69.36 16.55 70.15 15.16Q70.94 "
        "13.77 72.33 12.98Q73.72 12.19 75.47 12.19Q77.25 12.19 78.62 12.98Q79.99 13.77 80.79 "
        "15.16Q81.58 16.55 81.58 18.36Q81.58 20.17 80.79 21.55Q79.99 22.94 78.62 23.74Q77.25 24.53 "
        "75.47 24.53Q73.72 24.53 72.33 23.74Q70.94 22.94 70.15 21.55Q69.36 20.17 69.36 18.36ZM71.63 "
        "18.35Q71.63 19.57 72.12 20.51Q72.62 21.45 73.48 21.98Q74.34 22.51 75.47 22.51Q76.61 22.51 "
        "77.47 21.98Q78.33 21.45 78.82 20.51Q79.31 19.57 79.31 18.35Q79.31 17.12 78.82 16.19Q78.33 "
        "15.26 77.47 14.74Q76.61 14.21 75.47 14.21Q74.34 14.21 73.48 14.74Q72.62 15.26 72.12 "
        "16.19Q71.63 17.12 71.63 18.35ZM89.82 12.41V14.48H88.82Q87.23 14.48 86.29 15.41Q85.36 16.33 "
        "85.36 18.02V24.24H83.11V12.52H85.22L85.42 14.89H85.2Q85.44 13.73 86.35 13Q87.25 12.27 88.64 "
        "12.27Q88.93 12.27 89.21 12.3Q89.49 12.33 89.82 12.41ZM89.78 18.38Q89.78 16.55 90.52 "
        "15.15Q91.25 13.76 92.54 12.97Q93.83 12.18 95.55 12.18Q97.76 12.18 99.22 13.34Q100.68 14.51 "
        "100.97 16.46H98.7Q98.42 15.35 97.58 14.77Q96.75 14.19 95.62 14.19Q94.57 14.19 93.75 "
        "14.7Q92.93 15.21 92.48 16.15Q92.03 17.08 92.03 18.37Q92.03 19.62 92.45 20.56Q92.88 21.49 "
        "93.67 22Q94.45 22.52 95.51 22.52Q96.73 22.52 97.58 21.92Q98.44 21.32 98.73 20.27H101Q100.77 "
        "21.54 100.01 22.5Q99.26 23.46 98.1 24Q96.94 24.54 95.51 24.54Q93.79 24.54 92.5 23.77Q91.21 "
        "22.99 90.5 21.61Q89.78 20.23 89.78 18.38ZM107.48 24.54Q105.76 24.54 104.44 23.76Q103.13 "
        "22.97 102.38 21.59Q101.64 20.2 101.64 18.38Q101.64 16.55 102.37 15.15Q103.09 13.76 104.38 "
        "12.97Q105.68 12.18 107.37 12.18Q109.05 12.18 110.29 12.9Q111.53 13.62 112.21 14.91Q112.9 "
        "16.2 112.9 17.96V18.8L102.85 18.82L102.89 17.31H110.65Q110.65 15.84 109.76 14.95Q108.87 "
        "14.06 107.38 14.06Q106.25 14.06 105.45 14.56Q104.65 15.05 104.22 16Q103.79 16.94 103.79 "
        "18.26Q103.79 20.39 104.75 21.52Q105.71 22.65 107.51 22.65Q108.84 22.65 109.68 22.13Q110.52 "
        "21.6 110.8 20.6H112.92Q112.5 22.47 111.08 23.51Q109.66 24.54 107.48 24.54Z",
        113.78,
    ),
    # "stale law"
    "stale_law": (
        "M0.68 20.82H2.82Q2.84 21.72 3.48 22.24Q4.12 22.76 5.23 22.76Q6.43 22.76 7.08 22.29Q7.73 "
        "21.82 7.73 21.03Q7.73 20.44 7.38 20.06Q7.04 19.67 6.11 19.45L4.05 18.95Q2.5 18.58 1.74 "
        "17.78Q0.98 16.99 0.98 15.7Q0.98 14.61 1.54 13.82Q2.11 13.03 3.11 12.61Q4.11 12.18 5.4 "
        "12.18Q6.69 12.18 7.64 12.63Q8.59 13.08 9.13 13.9Q9.67 14.71 9.69 15.84H7.54Q7.51 14.94 6.93 "
        "14.43Q6.35 13.93 5.33 13.93Q4.27 13.93 3.7 14.37Q3.13 14.82 3.13 15.62Q3.13 16.81 4.85 "
        "17.23L6.91 17.72Q8.41 18.08 9.14 18.83Q9.88 19.58 9.88 20.88Q9.88 21.99 9.29 22.82Q8.69 "
        "23.65 7.64 24.09Q6.59 24.54 5.19 24.54Q3.12 24.54 1.9 23.52Q0.68 22.5 0.68 20.82ZM10.18 "
        "12.51H17.04V14.4H10.18ZM14.73 24.24H12.48V8.83H14.73ZM21.38 24.54Q19.51 24.54 18.44 "
        "23.56Q17.38 22.57 17.38 20.98Q17.38 19.37 18.53 18.39Q19.68 17.42 21.76 17.26L25.45 "
        "16.97V16.64Q25.45 15.65 25.09 15.06Q24.73 14.48 24.1 14.23Q23.48 13.98 22.67 13.98Q21.25 "
        "13.98 20.48 14.57Q19.71 15.15 19.71 16.22H17.74Q17.74 14.99 18.36 14.08Q18.98 13.18 20.12 "
        "12.68Q21.27 12.18 22.77 12.18Q24.24 12.18 25.33 12.69Q26.42 13.2 27.04 14.24Q27.65 15.29 "
        "27.65 16.88V24.24H25.72L25.49 22.33Q25.03 23.35 23.92 23.94Q22.8 24.54 21.38 24.54ZM22.03 "
        "22.78Q23.63 22.78 24.55 21.8Q25.46 20.82 25.46 19.19V18.55L22.47 18.8Q20.97 18.92 20.31 "
        "19.49Q19.66 20.05 19.66 20.89Q19.66 21.84 20.3 22.31Q20.93 22.78 22.03 22.78ZM32.11 "
        "24.24H29.86V6.57H32.11ZM39.54 24.54Q37.82 24.54 36.5 23.76Q35.18 22.97 34.44 21.59Q33.7 20.2 "
        "33.7 18.38Q33.7 16.55 34.42 15.15Q35.15 13.76 36.44 12.97Q37.73 12.18 39.42 12.18Q41.11 "
        "12.18 42.35 12.9Q43.59 13.62 44.27 14.91Q44.95 16.2 44.95 17.96V18.8L34.9 18.82L34.95 "
        "17.31H42.71Q42.71 15.84 41.82 14.95Q40.93 14.06 39.43 14.06Q38.31 14.06 37.51 14.56Q36.7 "
        "15.05 36.28 16Q35.85 16.94 35.85 18.26Q35.85 20.39 36.81 21.52Q37.77 22.65 39.57 22.65Q40.89 "
        "22.65 41.74 22.13Q42.58 21.6 42.85 20.6H44.97Q44.55 22.47 43.13 23.51Q41.71 24.54 39.54 "
        "24.54ZM54.4 24.24H52.16V6.57H54.4ZM60.18 24.54Q58.32 24.54 57.25 23.56Q56.19 22.57 56.19 "
        "20.98Q56.19 19.37 57.34 18.39Q58.48 17.42 60.56 17.26L64.26 16.97V16.64Q64.26 15.65 63.9 "
        "15.06Q63.54 14.48 62.91 14.23Q62.29 13.98 61.48 13.98Q60.06 13.98 59.29 14.57Q58.52 15.15 "
        "58.52 16.22H56.55Q56.55 14.99 57.17 14.08Q57.79 13.18 58.93 12.68Q60.08 12.18 61.58 "
        "12.18Q63.05 12.18 64.14 12.69Q65.23 13.2 65.85 14.24Q66.46 15.29 66.46 "
        "16.88V24.24H64.53L64.3 22.33Q63.84 23.35 62.72 23.94Q61.61 24.54 60.18 24.54ZM60.84 "
        "22.78Q62.44 22.78 63.36 21.8Q64.27 20.82 64.27 19.19V18.55L61.28 18.8Q59.77 18.92 59.12 "
        "19.49Q58.47 20.05 58.47 20.89Q58.47 21.84 59.1 22.31Q59.74 22.78 60.84 22.78ZM70.78 24.24 "
        "66.93 12.51H69.27L71.21 18.61Q71.41 19.25 71.59 19.93Q71.77 20.61 71.93 21.39Q72.03 20.86 "
        "72.16 20.37Q72.29 19.88 72.43 19.44Q72.57 18.99 72.68 18.61L74.67 12.51H76.97L78.92 18.61Q79 "
        "18.82 79.09 19.17Q79.19 19.51 79.3 19.89Q79.41 20.28 79.5 20.67Q79.6 21.06 79.67 21.37Q79.78 "
        "20.9 79.89 20.46Q80 20.02 80.13 19.57Q80.26 19.12 80.42 18.61L82.39 12.51H84.74L80.73 "
        "24.24H78.59L76.55 17.95Q76.27 17.07 76.09 16.38Q75.91 15.7 75.82 15.21Q75.72 15.66 75.55 "
        "16.29Q75.37 16.92 75.04 17.98L73 24.24Z",
        85.06,
    ),
    # "2025"
    "first_year": (
        "M12.81 24.22 1.1 24.24V22.44L6.7 17.62Q7.76 16.72 8.45 16.01Q9.14 15.3 9.55 14.68Q9.95 14.07 "
        "10.13 13.46Q10.3 12.86 10.3 12.16Q10.3 10.53 9.42 9.62Q8.53 8.7 6.97 8.7Q5.36 8.7 4.39 "
        "9.78Q3.41 10.87 3.37 12.72H1.03Q1.07 10.86 1.82 9.48Q2.57 8.1 3.9 7.34Q5.23 6.57 6.99 "
        "6.57Q8.73 6.57 10.01 7.24Q11.29 7.91 12 9.13Q12.7 10.34 12.7 12.01Q12.7 12.94 12.46 "
        "13.77Q12.21 14.59 11.7 15.4Q11.19 16.2 10.37 17.05Q9.56 17.91 8.4 18.91L3.86 22.84L3.06 "
        "22.04H12.81ZM14.03 15.58Q14.03 12.88 14.9 10.85Q15.77 8.83 17.37 7.7Q18.98 6.56 21.16 "
        "6.56Q23.35 6.56 24.95 7.7Q26.55 8.83 27.42 10.85Q28.29 12.88 28.29 15.58Q28.29 18.28 27.44 "
        "20.3Q26.59 22.31 25 23.43Q23.41 24.55 21.16 24.55Q18.92 24.55 17.33 23.43Q15.73 22.31 14.88 "
        "20.3Q14.03 18.28 14.03 15.58ZM16.35 15.58Q16.35 17.71 16.92 19.25Q17.49 20.8 18.56 "
        "21.62Q19.64 22.45 21.16 22.45Q22.69 22.45 23.76 21.62Q24.84 20.8 25.4 19.25Q25.97 17.71 "
        "25.97 15.58Q25.97 13.41 25.4 11.87Q24.84 10.32 23.76 9.49Q22.69 8.66 21.16 8.66Q19.64 8.66 "
        "18.56 9.49Q17.49 10.32 16.92 11.87Q16.35 13.41 16.35 15.58ZM41.32 24.22 29.61 "
        "24.24V22.44L35.21 17.62Q36.27 16.72 36.96 16.01Q37.65 15.3 38.06 14.68Q38.46 14.07 38.64 "
        "13.46Q38.82 12.86 38.82 12.16Q38.82 10.53 37.93 9.62Q37.05 8.7 35.48 8.7Q33.87 8.7 32.9 "
        "9.78Q31.93 10.87 31.89 12.72H29.54Q29.58 10.86 30.33 9.48Q31.08 8.1 32.41 7.34Q33.74 6.57 "
        "35.5 6.57Q37.24 6.57 38.52 7.24Q39.8 7.91 40.51 9.13Q41.21 10.34 41.21 12.01Q41.21 12.94 "
        "40.97 13.77Q40.73 14.59 40.21 15.4Q39.7 16.2 38.89 17.05Q38.07 17.91 36.91 18.91L32.37 "
        "22.84L31.57 22.04H41.32ZM48.2 24.53Q46.43 24.53 45.11 23.82Q43.79 23.11 43.06 21.83Q42.34 "
        "20.54 42.34 18.82H44.67Q44.67 20.49 45.63 21.45Q46.59 22.41 48.24 22.41Q49.43 22.41 50.29 "
        "21.93Q51.15 21.44 51.62 20.56Q52.1 19.68 52.1 18.5Q52.1 17.39 51.65 16.51Q51.19 15.63 50.34 "
        "15.12Q49.49 14.61 48.26 14.61Q47.17 14.61 46.22 15.08Q45.27 15.55 44.66 16.29L42.67 "
        "15.79L44.78 6.88H53.47V9.06H45.65L46.73 8.09L45.13 14.54L44.33 14.7Q45.01 13.69 46.16 "
        "13.14Q47.31 12.59 48.69 12.59Q50.46 12.59 51.76 13.35Q53.06 14.11 53.78 15.43Q54.5 16.74 "
        "54.5 18.41Q54.5 20.21 53.7 21.59Q52.9 22.97 51.49 23.75Q50.08 24.53 48.2 24.53Z",
        55.37,
    ),
    # "2033"
    "last_year": (
        "M12.81 24.22 1.1 24.24V22.44L6.7 17.62Q7.76 16.72 8.45 16.01Q9.14 15.3 9.55 14.68Q9.95 14.07 "
        "10.13 13.46Q10.3 12.86 10.3 12.16Q10.3 10.53 9.42 9.62Q8.53 8.7 6.97 8.7Q5.36 8.7 4.39 "
        "9.78Q3.41 10.87 3.37 12.72H1.03Q1.07 10.86 1.82 9.48Q2.57 8.1 3.9 7.34Q5.23 6.57 6.99 "
        "6.57Q8.73 6.57 10.01 7.24Q11.29 7.91 12 9.13Q12.7 10.34 12.7 12.01Q12.7 12.94 12.46 "
        "13.77Q12.21 14.59 11.7 15.4Q11.19 16.2 10.37 17.05Q9.56 17.91 8.4 18.91L3.86 22.84L3.06 "
        "22.04H12.81ZM14.03 15.58Q14.03 12.88 14.9 10.85Q15.77 8.83 17.37 7.7Q18.98 6.56 21.16 "
        "6.56Q23.35 6.56 24.95 7.7Q26.55 8.83 27.42 10.85Q28.29 12.88 28.29 15.58Q28.29 18.28 27.44 "
        "20.3Q26.59 22.31 25 23.43Q23.41 24.55 21.16 24.55Q18.92 24.55 17.33 23.43Q15.73 22.31 14.88 "
        "20.3Q14.03 18.28 14.03 15.58ZM16.35 15.58Q16.35 17.71 16.92 19.25Q17.49 20.8 18.56 "
        "21.62Q19.64 22.45 21.16 22.45Q22.69 22.45 23.76 21.62Q24.84 20.8 25.4 19.25Q25.97 17.71 "
        "25.97 15.58Q25.97 13.41 25.4 11.87Q24.84 10.32 23.76 9.49Q22.69 8.66 21.16 8.66Q19.64 8.66 "
        "18.56 9.49Q17.49 10.32 16.92 11.87Q16.35 13.41 16.35 15.58ZM40.68 8.78 34.32 14.87 32.78 "
        "13.7 38.94 7.81 38.81 8.97H29.91V6.88H40.68ZM34.51 15.27H32.78V13.7Q33.2 13.45 33.81 "
        "13.36Q34.41 13.26 34.99 13.26Q36.27 13.26 37.38 13.64Q38.48 14.02 39.32 14.73Q40.17 15.45 "
        "40.64 16.48Q41.11 17.5 41.11 18.78Q41.11 20.53 40.31 21.83Q39.5 23.13 38.1 23.83Q36.71 24.54 "
        "34.95 24.54Q33.25 24.54 31.92 23.86Q30.6 23.19 29.84 21.91Q29.08 20.63 29.08 "
        "18.84H31.42Q31.42 20.53 32.39 21.48Q33.36 22.42 34.99 22.42Q36.68 22.42 37.7 21.41Q38.72 "
        "20.41 38.72 18.75Q38.72 17.18 37.65 16.22Q36.59 15.27 34.51 15.27ZM53.66 8.78 47.3 14.87 "
        "45.76 13.7 51.92 7.81 51.79 8.97H42.9V6.88H53.66ZM47.49 15.27H45.76V13.7Q46.19 13.45 46.79 "
        "13.36Q47.4 13.26 47.98 13.26Q49.26 13.26 50.36 13.64Q51.47 14.02 52.31 14.73Q53.15 15.45 "
        "53.63 16.48Q54.1 17.5 54.1 18.78Q54.1 20.53 53.29 21.83Q52.49 23.13 51.09 23.83Q49.69 24.54 "
        "47.93 24.54Q46.23 24.54 44.91 23.86Q43.58 23.19 42.82 21.91Q42.07 20.63 42.07 "
        "18.84H44.4Q44.4 20.53 45.37 21.48Q46.34 22.42 47.97 22.42Q49.67 22.42 50.68 21.41Q51.7 20.41 "
        "51.7 18.75Q51.7 17.18 50.64 16.22Q49.58 15.27 47.49 15.27Z",
        54.98,
    ),
}


def main() -> None:
    card = json.loads(CARD.read_text(encoding="utf-8"))
    OUT.mkdir(parents=True, exist_ok=True)
    for theme in ("light", "dark"):
        (OUT / f"mark-{theme}.svg").write_text(mark(theme), encoding="utf-8")
        (OUT / f"hero-{theme}.svg").write_text(hero(theme), encoding="utf-8")
        (OUT / f"fig-floors-{theme}.svg").write_text(figure(theme, card), encoding="utf-8")
    print(f"wrote 6 files to {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
