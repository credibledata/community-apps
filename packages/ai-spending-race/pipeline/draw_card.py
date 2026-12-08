"""Draw card.svg: the Big Five's capex as a skyline of server racks, one rack per third quarter from 2021,
each as tall as that quarter's capex.

    python3 -I pipeline/draw_card.py <big_five_cash_by_quarter.csv> card.svg

The CSV is the big_five source's cash_by_quarter view, exported (qtr, quarter_label, capex_bn, ocf_bn, fcf_bn).
Colours are the graphite theme's light tokens in public/themes.css.
"""
import csv
import sys

INK, INK_2, MUTED = "#111820", "#2c3743", "#57636f"
ACCENT, ACCENT_DARK, ACCENT_LIGHT = "#2457d6", "#1f3f99", "#6f92e2"
LED, LED_HOT = "#6f92e2", "#d0dcf7"

FRONT_W, DEPTH, RISE, GAP = 28, 6, 5, 4
BASE, MAX_H, FOOT = 101, 82, 3
INSET, SLOT_H, SLOT_GAP = 3, 4, 2.5

rows = {r["quarter_label"]: float(r["capex_bn"]) for r in csv.DictReader(open(sys.argv[1]))}
racks = [(y, rows[f"{y}-Q3"]) for y in range(2021, 2027)]
top = max(v for _, v in racks)
pitch = FRONT_W + DEPTH + GAP
x0 = (240 - (len(racks) * pitch - GAP)) / 2


def poly(pts):
    return " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)


parts = {k: [] for k in ("front", "side", "lid", "slot", "led", "hot_front", "hot_side", "hot_lid", "hot_slot", "hot_led")}
for i, (year, v) in enumerate(racks):
    hot = i == len(racks) - 1
    p = "hot_" if hot else ""
    x = x0 + i * pitch
    h = MAX_H * v / top
    t = BASE - FOOT - h
    parts[p + "front"].append(f"M{x:.1f},{t:.1f}h{FRONT_W}v{h:.1f}h{-FRONT_W}z")
    parts[p + "side"].append(f"M{x + 2:.1f},{BASE - FOOT:.1f}h6v{FOOT}h-6zM{x + FRONT_W - 8:.1f},{BASE - FOOT:.1f}h6v{FOOT}h-6z")
    parts[p + "side"].append("M" + poly([(x + FRONT_W, t), (x + FRONT_W + DEPTH, t - RISE), (x + FRONT_W + DEPTH, BASE - FOOT - RISE), (x + FRONT_W, BASE - FOOT)]) + "z")
    parts[p + "lid"].append("M" + poly([(x, t), (x + DEPTH, t - RISE), (x + FRONT_W + DEPTH, t - RISE), (x + FRONT_W, t)]) + "z")
    n = int((h - INSET + SLOT_GAP - INSET) // (SLOT_H + SLOT_GAP))
    for s in range(n):
        sy = t + INSET + s * (SLOT_H + SLOT_GAP)
        parts[p + "slot"].append(f"M{x + INSET:.1f},{sy:.1f}h{FRONT_W - 2 * INSET - 8}v{SLOT_H}h{-(FRONT_W - 2 * INSET - 8)}z")
        parts[p + "led"].append(f"M{x + FRONT_W - INSET - 6:.1f},{sy:.1f}h6v{SLOT_H}h-6z")
    print(f"{year}-Q3 capex {v:.1f}bn -> rack {h:.1f} units, {n} slots", file=sys.stderr)

fills = [("front", INK_2), ("side", INK), ("lid", MUTED), ("slot", MUTED), ("led", LED),
         ("hot_front", ACCENT), ("hot_side", ACCENT_DARK), ("hot_lid", ACCENT_LIGHT), ("hot_slot", ACCENT_DARK), ("hot_led", LED_HOT)]
span = len(racks) * pitch - GAP
out = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 110">',
       f'<ellipse cx="120" cy="{BASE + 0.5}" rx="{span / 2 + 4:.1f}" ry="3.5" fill="{INK}" fill-opacity="0.14"/>']
for key, colour in fills:
    if parts[key]:
        out.append(f'<path fill="{colour}" stroke-linejoin="round" d="{"".join(parts[key])}"/>')
out.append("</svg>")
open(sys.argv[2], "w").write("\n".join(out) + "\n")
