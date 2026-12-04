"""Bar charts: tallest, shortest, read a value, count above a line, compare two bars."""
import copy

import numpy as np
from PIL import Image, ImageDraw

from ..common import colour_mask, draw_centered, font, text_size

NAME = "bar_chart"
QTYPES = ["tallest", "shortest", "value_of", "count_above", "compare"]

WORDS = ["Apex", "Birch", "Cedar", "Delta", "Ember", "Flint", "Grove", "Haven",
         "Iris", "Jade", "Kite", "Lumen", "Maple", "Nova", "Onyx", "Pike"]
TITLES = ["Units sold by store", "Rainfall by town (mm)", "Votes per option",
          "Scores by team", "Visitors by site", "Output by line"]

LEVEL = {
    "easy": dict(n=(4, 5), step=10, grid=10, value_labels=True),
    "medium": dict(n=(6, 8), step=5, grid=20, value_labels=False),
    "hard": dict(n=(9, 12), step=1, grid=25, value_labels=False),
}
MIN_GAP = 4      # units; anything closer is too close to judge by eye, so it is rejected
VALUE_TOL = {"easy": 0, "medium": 2.5, "hard": 4}


def make_scene(rng, diff):
    cfg = LEVEL[diff]
    n = rng.randint(*cfg["n"])
    labels = rng.sample(WORDS, n) if rng.random() < 0.6 else [chr(65 + i) for i in range(n)]
    step = cfg["step"]
    values = [rng.randrange(step if step > 1 else 3, 96, step) for _ in range(n)]
    return dict(labels=labels, values=values, ymax=100, title=rng.choice(TITLES),
                grid=cfg["grid"], value_labels=cfg["value_labels"], threshold=None)


def make_question(scene, qtype, rng, diff):
    L, V = scene["labels"], scene["values"]
    order = sorted(range(len(V)), key=lambda i: V[i])
    if qtype == "tallest":
        if V[order[-1]] - V[order[-2]] < MIN_GAP:
            return None, "top two bars too close"
        return dict(question="Which bar is the tallest?", answer=L[order[-1]],
                    answer_type="label", choices=list(L)), None
    if qtype == "shortest":
        if V[order[1]] - V[order[0]] < MIN_GAP:
            return None, "bottom two bars too close"
        return dict(question="Which bar is the shortest?", answer=L[order[0]],
                    answer_type="label", choices=list(L)), None
    if qtype == "value_of":
        i = rng.randrange(len(L))
        return dict(question=f"What is the value of the bar labelled '{L[i]}'?",
                    answer=V[i], answer_type="number", tol=VALUE_TOL[diff],
                    target=L[i]), None
    if qtype == "count_above":
        t = rng.randrange(20, 81, 5)
        if any(abs(v - t) < MIN_GAP for v in V):
            return None, "a bar ends too close to the dashed line"
        scene["threshold"] = t
        return dict(question="How many bars rise above the dashed line?",
                    answer=sum(v > t for v in V), answer_type="int", threshold=t), None
    if qtype == "compare":
        i, j = rng.sample(range(len(L)), 2)
        if abs(V[i] - V[j]) < MIN_GAP:
            return None, "the two bars are too close"
        return dict(question=f"Is the bar '{L[i]}' taller than the bar '{L[j]}'?",
                    answer="yes" if V[i] > V[j] else "no", answer_type="yesno",
                    pair=[L[i], L[j]]), None
    raise ValueError(qtype)


def render(scene, style):
    t, s = style.t, style.font_scale
    W, H = 640, 440
    img = Image.new("RGB", (W, H), t["bg"])
    d = ImageDraw.Draw(img)
    x0, y0, x1, y1 = 70, 56, W - 24, H - 70
    ymax = scene["ymax"]
    py = lambda v: y1 - (y1 - y0) * v / ymax
    draw_centered(d, W / 2, 26, scene["title"], font(20 * s), t["fg"])
    for g in range(0, ymax + 1, scene["grid"]):
        y = py(g)
        d.line([(x0, y), (x1, y)], fill=t["grid"], width=1)
        tw, th = text_size(d, str(g), font(13 * s))
        d.text((x0 - 8 - tw, y - th / 2 - 2), str(g), font=font(13 * s), fill=t["fg"])
    d.line([(x0, y0), (x0, y1)], fill=t["axis"], width=2)
    n = len(scene["values"])
    slot = (x1 - x0) / n
    bw = int(slot * 0.62)
    colour = style.colours[1]
    lab_font = font((13 if n <= 8 else 11) * s)
    for i, (lab, v) in enumerate(zip(scene["labels"], scene["values"])):
        cx = x0 + slot * (i + 0.5)
        bx0, bx1 = int(round(cx - bw / 2)), int(round(cx + bw / 2))
        d.rectangle([bx0, int(round(py(v))), bx1, y1 - 1], fill=colour)
        draw_centered(d, cx, y1 + 16, lab, lab_font, t["fg"])
        if scene["value_labels"]:
            draw_centered(d, cx, py(v) - 12, str(v), font(13 * s), t["fg"])
    d.line([(x0, y1), (x1, y1)], fill=t["axis"], width=2)
    if scene.get("threshold") is not None:
        y = int(round(py(scene["threshold"])))
        for xs in range(x0, x1, 14):
            d.line([(xs, y), (min(xs + 8, x1), y)], fill=t["axis"], width=2)
    layout = dict(plot=[x0, y0, x1, y1], ymax=ymax, colour=list(colour),
                  labels=list(scene["labels"]))
    return img, layout


def _measure(arr, layout):
    """Read bar heights straight from the pixels: find each run of bar-coloured columns."""
    x0, y0, x1, y1 = layout["plot"]
    m = colour_mask(arr, layout["colour"])[:, :]
    cols = m[y0:y1, :].any(axis=0)
    runs, start = [], None
    for x in range(arr.shape[1]):
        if cols[x] and start is None:
            start = x
        if not cols[x] and start is not None:
            runs.append((start, x))
            start = None
    vals = []
    for a, b in runs:
        mid = (a + b) // 2
        rows = np.nonzero(m[:, a + 2:b - 2].any(axis=1))[0]
        top = rows.min()
        vals.append((y1 - top) / (y1 - y0) * layout["ymax"])
    return vals


def verify(arr, layout, q, qtype):
    vals = _measure(arr, layout)
    L = layout["labels"]
    if len(vals) != len(L):
        return None
    if qtype == "tallest":
        return L[int(np.argmax(vals))]
    if qtype == "shortest":
        return L[int(np.argmin(vals))]
    if qtype == "value_of":
        return round(vals[L.index(q["target"])], 1)
    if qtype == "count_above":
        return int(sum(v > q["threshold"] for v in vals))
    if qtype == "compare":
        a, b = (vals[L.index(x)] for x in q["pair"])
        return "yes" if a > b else "no"


def counterfactual(scene, q, qtype, rng, diff):
    """Smallest edit that changes the right answer. Returns (new scene, new answer) or None."""
    s = copy.deepcopy(scene)
    L, V = s["labels"], s["values"]
    o = sorted(range(len(V)), key=lambda i: V[i])
    if qtype == "tallest":
        V[o[-1]], V[o[-2]] = V[o[-2]], V[o[-1]]
        return s, L[o[-2]]
    if qtype == "shortest":
        V[o[0]], V[o[1]] = V[o[1]], V[o[0]]
        return s, L[o[1]]
    if qtype == "compare":
        i, j = L.index(q["pair"][0]), L.index(q["pair"][1])
        V[i], V[j] = V[j], V[i]
        return s, "yes" if V[i] > V[j] else "no"
    if qtype == "value_of":
        i = L.index(q["target"])
        far = [j for j in range(len(V)) if abs(V[j] - V[i]) >= VALUE_TOL[diff] + 6]
        if not far:
            return None
        j = rng.choice(far)
        V[i], V[j] = V[j], V[i]
        return s, V[i]
    if qtype == "count_above":
        t, step = q["threshold"], max(1, LEVEL[diff]["step"])
        above = [i for i in range(len(V)) if V[i] > t]
        below = [v for v in range(step, 96, step) if v < t - MIN_GAP]
        upper = [v for v in range(step, 96, step) if v > t + MIN_GAP]
        if above and below:
            V[rng.choice(above)] = rng.choice(below)
        elif upper:
            V[rng.choice(range(len(V)))] = rng.choice(upper)
        else:
            return None
        if any(abs(v - t) < MIN_GAP for v in V):
            return None
        return s, sum(v > t for v in V)
