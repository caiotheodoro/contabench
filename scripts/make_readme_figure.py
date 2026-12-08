"""Write the README's six SVGs: mark, hero and the dev-floors figure, light and dark.

    python scripts/make_readme_figure.py

Standard library only. The figure reads MEASUREMENT_CARD.json and no number in it is typed
here. The mark and hero are fixed geometry. The two hero labels are stored as outlines, so no
font file is needed to rebuild them.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CARD = ROOT / "MEASUREMENT_CARD.json"
OUT = ROOT / "docs" / "assets"

INK = {"light": "#111111", "dark": "#fffff5"}
ACCENT = {"light": "#1790e0", "dark": "#62c6ff"}
MUTED = {"light": "#666660", "dark": "#9a9a90"}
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
    """The hero's first four treads on a 75 by 50 canvas."""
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


# Hero geometry. One year is 80 units wide. The treads are the engine's regimes
# (rules/transition.py): up to 2025, 2026, 2027 to 2028, each year of 2029 to 2032, 2033 on.
# Riser heights are drawn, not data. The blocks stand at the five T7 trajectory dates.
HERO_W, HERO_H = 880, 300
HERO_XS = [0.0, 150.0, 230.0, 390.0, 470.0, 550.0, 630.0, 710.0, 880.0]
HERO_YS = [70.0, 104.0, 160.0, 180.0, 200.0, 220.0, 240.0, 284.0]
HERO_DATES = [(110.0, 0), (190.0, 1), (270.0, 2), (510.0, 4), (750.0, 7)]  # (x, tread index)
HERO_UNDER_TEST = 2


def hero(theme: str) -> str:
    stroke, size = 10.0, 22.0
    ink, accent, muted = INK[theme], ACCENT[theme], MUTED[theme]
    stale_y = HERO_YS[0]
    out = SVG.format(
        w=HERO_W,
        h=HERO_H,
        title="One transaction on a staircase of tax regimes, with the stale-law line above it",
    )
    # The stale-law line: the first tread carried on as if the law never changed.
    out += (
        f'<path d="M{n(HERO_XS[1] + 12)} {n(stale_y)}H{HERO_W}" fill="none" stroke="{muted}" '
        f'stroke-width="3" stroke-dasharray="3 9"/>\n'
    )
    ghost = size - 3
    ghosts = "".join(
        f"M{n(x - ghost / 2)} {n(stale_y - 3 - ghost)}h{n(ghost)}v{n(ghost)}h{n(-ghost)}Z"
        for x, tread in HERO_DATES
        if tread
    )
    out += f'<path d="{ghosts}" fill="none" stroke="{muted}" stroke-width="3"/>\n'
    out += (
        f'<path d="{staircase(HERO_XS, HERO_YS)}" fill="none" stroke="{ink}" '
        f'stroke-width="{n(stroke)}"/>\n'
    )
    t = HERO_UNDER_TEST
    out += f'<path d="{slab(HERO_XS[t], HERO_XS[t + 1], HERO_YS[t], stroke)}" fill="{accent}"/>\n'
    blocks = "".join(block(x, HERO_YS[tread], stroke, size) for x, tread in HERO_DATES)
    out += f'<path d="{blocks}" fill="{ink}"/>\n'
    out += f'<path transform="translate(4 {n(stale_y + 12)})" fill="{ink}" d="{LABEL_LAW_IN_FORCE}"/>\n'
    out += (
        f'<path transform="translate({n(HERO_W - 4 - LABEL_STALE_LAW_WIDTH)} {n(stale_y + 12)})" '
        f'fill="{muted}" d="{LABEL_STALE_LAW}"/>\n</svg>\n'
    )
    return out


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
    ink, muted = INK[theme], MUTED[theme]
    arms = sorted(card["arms"].items(), key=lambda kv: kv[1]["efl_bps_audit_strict"])
    top = max(m["efl_bps_ci_high"] for _, m in arms)
    step = nice_step(top)
    ticks = [step * i for i in range(int(-(-top // step)) + 1)]
    x0, x1, row, pad = 236.0, 742.0, 42.0, 6.0
    bottom = pad + row * len(arms)

    def x(value: float) -> float:
        return x0 + (x1 - x0) * value / ticks[-1]

    out = SVG.format(
        w=880,
        h=n(bottom + 78),
        title="audit_strict EFL in basis points for each dev floor arm, with its cluster interval",
    )
    out += f'<g font-family="{FONT}" font-size="23">\n'
    for tick in ticks:
        out += (
            f'<path d="M{n(x(tick))} {n(pad)}V{n(bottom)}" stroke="{muted}" '
            f'stroke-opacity="0.35" stroke-width="1.5"/>\n'
            f'<text x="{n(x(tick))}" y="{n(bottom + 28)}" text-anchor="middle" '
            f'fill="{muted}">{tick:g}</text>\n'
        )
    for i, (arm, m) in enumerate(arms):
        y = pad + row * i + row / 2
        mean, low, high = m["efl_bps_audit_strict"], m["efl_bps_ci_low"], m["efl_bps_ci_high"]
        out += f'<text x="0" y="{n(y + 8)}" fill="{ink}">{arm}</text>\n'
        if high > low:
            out += (
                f'<path d="M{n(x(low))} {n(y)}H{n(x(high))}M{n(x(low))} {n(y - 9)}v18'
                f'M{n(x(high))} {n(y - 9)}v18" stroke="{ink}" stroke-width="3" fill="none"/>\n'
            )
        out += f'<circle cx="{n(x(mean))}" cy="{n(y)}" r="6.5" fill="{ink}"/>\n'
        out += f'<text x="880" y="{n(y + 8)}" text-anchor="end" fill="{ink}">{mean:.2f}</text>\n'
    out += (
        f'<text x="{n((x0 + x1) / 2)}" y="{n(bottom + 66)}" text-anchor="middle" fill="{muted}">'
        f"audit_strict EFL (bps), {card['split']} split, {card['n_items']} items. "
        f"Lower is better.</text>\n</g>\n</svg>\n"
    )
    return out


LABEL_LAW_IN_FORCE = (
    "M4.26 26.26H1.83V7.12H4.26ZM10.52 26.58Q8.5 26.58 7.35 25.52Q6.2 24.45 6.2 22.73Q6.2 20.98 "
    "7.44 19.93Q8.68 18.88 10.93 18.69L14.94 18.38V18.03Q14.94 16.95 14.55 16.32Q14.15 15.69 "
    "13.48 15.42Q12.8 15.14 11.93 15.14Q10.39 15.14 9.55 15.78Q8.71 16.41 8.71 17.57H6.58Q6.58 "
    "16.24 7.25 15.26Q7.93 14.27 9.17 13.73Q10.4 13.19 12.03 13.19Q13.62 13.19 14.81 13.75Q15.99 "
    "14.3 16.66 15.43Q17.32 16.56 17.32 18.29V26.26H15.23L14.98 24.19Q14.48 25.3 13.27 "
    "25.94Q12.07 26.58 10.52 26.58ZM11.23 24.68Q12.97 24.68 13.96 23.62Q14.95 22.56 14.95 "
    "20.79V20.1L11.71 20.37Q10.08 20.5 9.37 21.11Q8.66 21.72 8.66 22.63Q8.66 23.66 9.35 "
    "24.17Q10.04 24.68 11.23 24.68ZM22 26.26 17.83 13.55H20.37L22.47 20.16Q22.69 20.85 22.88 "
    "21.59Q23.07 22.33 23.24 23.17Q23.36 22.6 23.5 22.07Q23.64 21.54 23.79 21.06Q23.94 20.58 "
    "24.06 20.16L26.22 13.55H28.71L30.82 20.16Q30.9 20.39 31.01 20.76Q31.11 21.13 31.23 "
    "21.55Q31.35 21.97 31.45 22.39Q31.55 22.81 31.63 23.16Q31.75 22.64 31.87 22.16Q31.98 21.68 "
    "32.13 21.2Q32.27 20.72 32.44 20.16L34.58 13.55H37.13L32.78 26.26H30.46L28.25 19.45Q27.95 "
    "18.49 27.75 17.75Q27.56 17.01 27.46 16.47Q27.35 16.96 27.16 17.65Q26.97 18.33 26.61 "
    "19.48L24.4 26.26ZM44.25 26.26V13.55H46.69V26.26ZM45.46 10.52Q44.79 10.52 44.31 10.04Q43.84 "
    "9.57 43.84 8.91Q43.84 8.24 44.31 7.77Q44.79 7.29 45.46 7.29Q46.12 7.29 46.59 7.77Q47.07 8.24 "
    "47.07 8.91Q47.07 9.57 46.59 10.04Q46.12 10.52 45.46 10.52ZM51.63 "
    "26.26H49.19V13.55H51.39L51.65 15.5Q52.26 14.41 53.4 13.8Q54.53 13.19 55.88 13.19Q58.38 13.19 "
    "59.57 14.62Q60.75 16.04 60.75 18.47V26.26H58.32V19.03Q58.32 17.11 57.48 16.26Q56.65 15.41 "
    "55.24 15.41Q53.52 15.41 52.58 16.53Q51.63 17.65 51.63 19.51ZM67.81 "
    "13.55H75.14V15.6H67.81ZM75.21 7.23V9.33Q74.99 9.33 74.71 9.33Q74.43 9.33 74.12 9.33Q72.93 "
    "9.33 72.53 9.91Q72.12 10.49 72.12 11.52V26.26H69.69V11.52Q69.69 9.95 70.22 8.98Q70.74 8.02 "
    "71.65 7.57Q72.55 7.12 73.71 7.12Q74.07 7.12 74.46 7.15Q74.86 7.17 75.21 7.23ZM75.14 "
    "19.89Q75.14 17.93 76 16.42Q76.86 14.92 78.36 14.06Q79.86 13.2 81.76 13.2Q83.68 13.2 85.17 "
    "14.06Q86.66 14.92 87.52 16.42Q88.38 17.93 88.38 19.89Q88.38 21.85 87.52 23.35Q86.66 24.86 "
    "85.17 25.71Q83.68 26.57 81.76 26.57Q79.86 26.57 78.36 25.71Q76.86 24.86 76 23.35Q75.14 21.85 "
    "75.14 19.89ZM77.6 19.88Q77.6 21.21 78.13 22.22Q78.67 23.24 79.6 23.81Q80.54 24.38 81.76 "
    "24.38Q82.99 24.38 83.93 23.81Q84.86 23.24 85.39 22.22Q85.92 21.21 85.92 19.88Q85.92 18.55 "
    "85.39 17.54Q84.86 16.54 83.93 15.97Q82.99 15.4 81.76 15.4Q80.54 15.4 79.6 15.97Q78.67 16.54 "
    "78.13 17.54Q77.6 18.55 77.6 19.88ZM97.31 13.45V15.69H96.22Q94.49 15.69 93.48 16.69Q92.47 "
    "17.69 92.47 19.53V26.26H90.04V13.56H92.32L92.54 16.13H92.3Q92.56 14.87 93.54 14.08Q94.52 "
    "13.3 96.02 13.3Q96.34 13.3 96.65 13.33Q96.95 13.36 97.31 13.45ZM97.27 19.91Q97.27 17.92 "
    "98.06 16.41Q98.85 14.9 100.25 14.05Q101.65 13.19 103.52 13.19Q105.91 13.19 107.49 "
    "14.46Q109.07 15.72 109.39 17.83H106.93Q106.62 16.63 105.72 16Q104.81 15.37 103.58 "
    "15.37Q102.45 15.37 101.56 15.93Q100.68 16.48 100.19 17.49Q99.7 18.5 99.7 19.9Q99.7 21.26 "
    "100.16 22.27Q100.62 23.28 101.47 23.84Q102.32 24.39 103.47 24.39Q104.79 24.39 105.72 "
    "23.74Q106.64 23.1 106.96 21.96H109.41Q109.17 23.34 108.35 24.37Q107.53 25.41 106.27 "
    "26Q105.02 26.58 103.47 26.58Q101.61 26.58 100.21 25.75Q98.81 24.91 98.04 23.42Q97.27 21.92 "
    "97.27 19.91ZM116.44 26.58Q114.57 26.58 113.15 25.74Q111.72 24.89 110.92 23.38Q110.11 21.88 "
    "110.11 19.91Q110.11 17.92 110.9 16.41Q111.68 14.9 113.08 14.05Q114.48 13.19 116.32 "
    "13.19Q118.14 13.19 119.48 13.97Q120.82 14.75 121.56 16.15Q122.31 17.56 122.31 "
    "19.45V20.37L111.42 20.39L111.47 18.75H119.87Q119.87 17.16 118.91 16.2Q117.94 15.23 116.33 "
    "15.23Q115.11 15.23 114.24 15.77Q113.37 16.31 112.9 17.33Q112.44 18.35 112.44 19.79Q112.44 "
    "22.09 113.48 23.31Q114.52 24.54 116.47 24.54Q117.91 24.54 118.82 23.97Q119.74 23.4 120.03 "
    "22.32H122.33Q121.87 24.34 120.33 25.46Q118.8 26.58 116.44 26.58Z"
)
LABEL_STALE_LAW = (
    "M0.73 22.56H3.06Q3.08 23.53 3.77 24.09Q4.46 24.66 5.66 24.66Q6.96 24.66 7.67 24.15Q8.37 "
    "23.64 8.37 22.78Q8.37 22.15 8 21.73Q7.62 21.31 6.62 21.07L4.39 20.53Q2.71 20.13 1.88 "
    "19.27Q1.06 18.4 1.06 17.01Q1.06 15.83 1.67 14.97Q2.28 14.12 3.37 13.66Q4.45 13.19 5.85 "
    "13.19Q7.24 13.19 8.28 13.68Q9.31 14.17 9.89 15.06Q10.48 15.94 10.49 17.17H8.17Q8.14 16.18 "
    "7.51 15.63Q6.88 15.09 5.77 15.09Q4.63 15.09 4.01 15.57Q3.39 16.06 3.39 16.93Q3.39 18.21 5.26 "
    "18.67L7.48 19.2Q9.11 19.58 9.91 20.39Q10.7 21.21 10.7 22.62Q10.7 23.82 10.06 24.72Q9.42 "
    "25.62 8.28 26.1Q7.14 26.58 5.62 26.58Q3.38 26.58 2.06 25.48Q0.73 24.38 0.73 22.56ZM11.03 "
    "13.55H18.45V15.6H11.03ZM15.96 26.26H13.52V9.56H15.96ZM23.16 26.58Q21.13 26.58 19.98 "
    "25.52Q18.83 24.45 18.83 22.73Q18.83 20.98 20.07 19.93Q21.32 18.88 23.57 18.69L27.57 "
    "18.38V18.03Q27.57 16.95 27.18 16.32Q26.79 15.69 26.11 15.42Q25.44 15.14 24.56 15.14Q23.03 "
    "15.14 22.19 15.78Q21.35 16.41 21.35 17.57H19.22Q19.22 16.24 19.89 15.26Q20.56 14.27 21.8 "
    "13.73Q23.04 13.19 24.67 13.19Q26.26 13.19 27.44 13.75Q28.62 14.3 29.29 15.43Q29.96 16.56 "
    "29.96 18.29V26.26H27.86L27.62 24.19Q27.12 25.3 25.91 25.94Q24.7 26.58 23.16 26.58ZM23.86 "
    "24.68Q25.6 24.68 26.59 23.62Q27.58 22.56 27.58 20.79V20.1L24.35 20.37Q22.71 20.5 22 "
    "21.11Q21.3 21.72 21.3 22.63Q21.3 23.66 21.99 24.17Q22.68 24.68 23.86 24.68ZM34.78 "
    "26.26H32.35V7.12H34.78ZM42.83 26.58Q40.97 26.58 39.54 25.74Q38.12 24.89 37.31 23.38Q36.51 "
    "21.88 36.51 19.91Q36.51 17.92 37.29 16.41Q38.08 14.9 39.48 14.05Q40.88 13.19 42.71 "
    "13.19Q44.53 13.19 45.87 13.97Q47.22 14.75 47.96 16.15Q48.7 17.56 48.7 19.45V20.37L37.81 "
    "20.39L37.86 18.75H46.26Q46.26 17.16 45.3 16.2Q44.34 15.23 42.72 15.23Q41.5 15.23 40.63 "
    "15.77Q39.76 16.31 39.3 17.33Q38.83 18.35 38.83 19.79Q38.83 22.09 39.87 23.31Q40.91 24.54 "
    "42.87 24.54Q44.3 24.54 45.22 23.97Q46.13 23.4 46.42 22.32H48.72Q48.27 24.34 46.73 "
    "25.46Q45.19 26.58 42.83 26.58ZM58.94 26.26H56.51V7.12H58.94ZM65.2 26.58Q63.17 26.58 62.02 "
    "25.52Q60.87 24.45 60.87 22.73Q60.87 20.98 62.12 19.93Q63.36 18.88 65.61 18.69L69.61 "
    "18.38V18.03Q69.61 16.95 69.22 16.32Q68.83 15.69 68.15 15.42Q67.48 15.14 66.6 15.14Q65.07 "
    "15.14 64.23 15.78Q63.39 16.41 63.39 17.57H61.26Q61.26 16.24 61.93 15.26Q62.61 14.27 63.84 "
    "13.73Q65.08 13.19 66.71 13.19Q68.3 13.19 69.48 13.75Q70.67 14.3 71.33 15.43Q72 16.56 72 "
    "18.29V26.26H69.91L69.66 24.19Q69.16 25.3 67.95 25.94Q66.74 26.58 65.2 26.58ZM65.9 "
    "24.68Q67.65 24.68 68.64 23.62Q69.63 22.56 69.63 20.79V20.1L66.39 20.37Q64.75 20.5 64.05 "
    "21.11Q63.34 21.72 63.34 22.63Q63.34 23.66 64.03 24.17Q64.72 24.68 65.9 24.68ZM76.68 26.26 "
    "72.51 13.55H75.05L77.15 20.16Q77.36 20.85 77.56 21.59Q77.75 22.33 77.92 23.17Q78.04 22.6 "
    "78.18 22.07Q78.32 21.54 78.47 21.06Q78.62 20.58 78.74 20.16L80.9 13.55H83.39L85.5 "
    "20.16Q85.58 20.39 85.68 20.76Q85.79 21.13 85.91 21.55Q86.02 21.97 86.13 22.39Q86.23 22.81 "
    "86.31 23.16Q86.43 22.64 86.55 22.16Q86.66 21.68 86.81 21.2Q86.95 20.72 87.12 20.16L89.25 "
    "13.55H91.8L87.46 26.26H85.14L82.93 19.45Q82.62 18.49 82.43 17.75Q82.23 17.01 82.14 "
    "16.47Q82.03 16.96 81.84 17.65Q81.65 18.33 81.29 19.48L79.08 26.26Z"
)
LABEL_STALE_LAW_WIDTH = 92.14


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
