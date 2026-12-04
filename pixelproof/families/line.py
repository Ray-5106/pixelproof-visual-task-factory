"""Line charts: which series is highest at a point, when does a series peak, does it end higher."""
import copy

import numpy as np
from PIL import Image, ImageDraw

from ..common import colour_mask, draw_centered, font, text_size

NAME = "line_chart"
QTYPES = ["highest_at", "peak_of", "ends_higher"]

SERIES = ["North", "South", "East", "West", "Online", "Retail", "Alpha", "Beta"]
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
TITLES = ["Monthly sales", "Daily users", "Temperature trend", "Orders per month"]

LEVEL = {"easy": dict(k=2, m=5, w=4), "medium": dict(k=3, m=7, w=3), "hard": dict(k=4, m=10, w=2)}
GAP = 6


def make_scene(rng, diff):
    cfg = LEVEL[diff]
    names = rng.sample(SERIES, cfg["k"])
    start = rng.randrange(0, 12 - cfg["m"] + 1)
    xs = MONTHS[start:start + cfg["m"]]
    series = []
    for _ in names:
        v = rng.uniform(20, 80)
        vals = []
        for _ in xs:
            v = min(95, max(5, v + rng.uniform(-18, 18)))
            vals.append(round(v, 1))
        series.append(vals)
    return dict(names=names, xs=xs, series=series, title=rng.choice(TITLES), width=cfg["w"])


def make_question(scene, qtype, rng, diff):
    N, X, S = scene["names"], scene["xs"], scene["series"]
    if qtype == "highest_at":
        j = rng.randrange(len(X))
        col = sorted(((S[k][j], N[k]) for k in range(len(N))), reverse=True)
        if col[0][0] - col[1][0] < GAP:
            return None, "series too close at that point"
        return dict(question=f"Which series has the highest value in {X[j]}?", answer=col[0][1],
                    answer_type="label", choices=list(N), at=j), None
    if qtype == "peak_of":
        k = rng.randrange(len(N))
        vals = sorted(S[k], reverse=True)
        if vals[0] - vals[1] < GAP:
            return None, "peak not clear"
        j = S[k].index(vals[0])
        return dict(question=f"In which month does the {N[k]} series reach its highest value?",
                    answer=X[j], answer_type="label", choices=list(X), series=N[k]), None
    if qtype == "ends_higher":
        k = rng.randrange(len(N))
        diffv = S[k][-1] - S[k][0]
        if abs(diffv) < 2 * GAP:
            return None, "start and end too close"
        return dict(question=f"Does the {N[k]} series end higher than it starts?",
                    answer="yes" if diffv > 0 else "no", answer_type="yesno", series=N[k]), None
    raise ValueError(qtype)


def render(scene, style):
    t, s = style.t, style.font_scale
    W, H = 640, 440
    img = Image.new("RGB", (W, H), t["bg"])
    d = ImageDraw.Draw(img)
    x0, y0, x1, y1 = 64, 56, W - 150, H - 60
    draw_centered(d, (x0 + x1) / 2, 26, scene["title"], font(20 * s), t["fg"])
    py = lambda v: y1 - (y1 - y0) * v / 100.0
    for g in range(0, 101, 20):
        d.line([(x0, py(g)), (x1, py(g))], fill=t["grid"], width=1)
        tw, th = text_size(d, str(g), font(13 * s))
        d.text((x0 - 8 - tw, py(g) - th / 2 - 2), str(g), font=font(13 * s), fill=t["fg"])
    m = len(scene["xs"])
    px = [x0 + 16 + (x1 - x0 - 32) * j / (m - 1) for j in range(m)]
    for j, lab in enumerate(scene["xs"]):
        draw_centered(d, px[j], y1 + 16, lab, font(13 * s), t["fg"])
    d.line([(x0, y0), (x0, y1), (x1, y1)], fill=t["axis"], width=2)
    cols = style.colours[:len(scene["names"])]
    for k, vals in enumerate(scene["series"]):
        pts = [(px[j], py(v)) for j, v in enumerate(vals)]
        d.line(pts, fill=cols[k], width=scene["width"], joint="curve")
        for (x, y) in pts:
            r = scene["width"] + 2
            d.ellipse([x - r, y - r, x + r, y + r], fill=cols[k])
    # legend outside the plot, on the right
    lx, ly = x1 + 18, y0 + 10
    for k, name in enumerate(scene["names"]):
        d.rectangle([lx, ly + 26 * k, lx + 18, ly + 26 * k + 12], fill=cols[k])
        d.text((lx + 26, ly + 26 * k - 3), name, font=font(14 * s), fill=t["fg"])
    layout = dict(plot=[x0, y0, x1, y1], px=px, colours=[list(c) for c in cols],
                  names=list(scene["names"]), xs=list(scene["xs"]))
    return img, layout


def _value_at(arr, layout, k, j):
    """Centre of the series' marker at column j, read from pixels, as a 0-100 value."""
    x0, y0, x1, y1 = layout["plot"]
    m = colour_mask(arr, layout["colours"][k])
    x = int(round(layout["px"][j]))
    win = m[y0:y1 + 1, x - 2:x + 3]
    rows = np.nonzero(win.any(axis=1))[0]
    if len(rows) == 0:
        return None  # hidden under another series: cannot be verified from pixels
    # take the longest run of rows (the marker), not stray line pixels
    runs, cur = [], [rows[0]]
    for r in rows[1:]:
        if r == cur[-1] + 1:
            cur.append(r)
        else:
            runs.append(cur)
            cur = [r]
    runs.append(cur)
    best = max(runs, key=len)
    yc = y0 + (best[0] + best[-1]) / 2.0
    return (y1 - yc) / (y1 - y0) * 100.0


def verify(arr, layout, q, qtype):
    N = layout["names"]
    if qtype == "highest_at":
        vals = [_value_at(arr, layout, k, q["at"]) for k in range(len(N))]
        if None in vals:
            return None
        return N[int(np.argmax(vals))]
    k = N.index(q["series"])
    vals = [_value_at(arr, layout, k, j) for j in range(len(layout["xs"]))]
    if qtype == "peak_of":
        if None in vals:
            return None
        return layout["xs"][int(np.argmax(vals))]
    if qtype == "ends_higher":
        if vals[0] is None or vals[-1] is None:
            return None
        return "yes" if vals[-1] > vals[0] else "no"


def counterfactual(scene, q, qtype, rng, diff):
    s = copy.deepcopy(scene)
    N, X, S = s["names"], s["xs"], s["series"]
    if qtype == "highest_at":
        j = q["at"]
        o = sorted(range(len(N)), key=lambda k: S[k][j])
        S[o[-1]][j], S[o[-2]][j] = S[o[-2]][j], S[o[-1]][j]
        return s, N[o[-2]]
    k = N.index(q["series"])
    if qtype == "peak_of":
        p = S[k].index(max(S[k]))
        j = rng.choice([x for x in range(len(X)) if x != p])
        S[k][p], S[k][j] = S[k][j], S[k][p]
        return s, X[j]
    if qtype == "ends_higher":
        S[k][0], S[k][-1] = S[k][-1], S[k][0]
        return s, "yes" if S[k][-1] > S[k][0] else "no"
