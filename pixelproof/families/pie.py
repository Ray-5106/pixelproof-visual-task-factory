"""Pie charts: largest slice, share of a slice, compare two slices."""
import copy

from PIL import Image, ImageDraw

from ..common import colour_mask, draw_centered, font

NAME = "pie_chart"
QTYPES = ["largest", "percent_of", "compare"]

CATS = ["Rent", "Food", "Travel", "Fuel", "Books", "Phone", "Gym", "Savings", "Gifts", "Power"]
TITLES = ["Monthly budget", "Market share", "Time spent per task", "Energy mix"]
LEVEL = {"easy": dict(k=(3, 4), show=True), "medium": dict(k=(5, 6), show=False),
         "hard": dict(k=(7, 8), show=False)}
GAP = 4
PCT_TOL = {"easy": 0, "medium": 4, "hard": 4}


def _split(rng, k):
    while True:
        cuts = sorted(rng.sample(range(1, 100), k - 1))
        parts = [b - a for a, b in zip([0] + cuts, cuts + [100])]
        if min(parts) >= 4:
            return parts


def make_scene(rng, diff):
    cfg = LEVEL[diff]
    k = rng.randint(*cfg["k"])
    return dict(labels=rng.sample(CATS, k), pct=_split(rng, k), start=rng.randrange(0, 360, 15),
                show=cfg["show"], title=rng.choice(TITLES))


def make_question(scene, qtype, rng, diff):
    L, P = scene["labels"], scene["pct"]
    o = sorted(range(len(P)), key=lambda i: P[i])
    if qtype == "largest":
        if P[o[-1]] - P[o[-2]] < GAP:
            return None, "two largest slices too close"
        return dict(question="Which category has the largest slice?", answer=L[o[-1]],
                    answer_type="label", choices=list(L)), None
    if qtype == "percent_of":
        i = rng.randrange(len(L))
        return dict(question=f"Roughly what percentage of the pie is '{L[i]}'?", answer=P[i],
                    answer_type="number", tol=PCT_TOL[diff], target=L[i]), None
    if qtype == "compare":
        i, j = rng.sample(range(len(L)), 2)
        if abs(P[i] - P[j]) < GAP:
            return None, "slices too close"
        return dict(question=f"Is the '{L[i]}' slice bigger than the '{L[j]}' slice?",
                    answer="yes" if P[i] > P[j] else "no", answer_type="yesno",
                    pair=[L[i], L[j]]), None
    raise ValueError(qtype)


def render(scene, style):
    t, s = style.t, style.font_scale
    W, H = 640, 440
    img = Image.new("RGB", (W, H), t["bg"])
    d = ImageDraw.Draw(img)
    draw_centered(d, W / 2, 26, scene["title"], font(20 * s), t["fg"])
    cx, cy, r = 220, 240, 160
    cols = style.colours[:len(scene["pct"])]
    a = scene["start"]
    for p, c in zip(scene["pct"], cols):
        d.pieslice([cx - r, cy - r, cx + r, cy + r], a, a + p * 3.6, fill=c)
        a += p * 3.6
    lx, ly = 420, 120
    for k, (lab, p) in enumerate(zip(scene["labels"], scene["pct"])):
        d.rectangle([lx, ly + 30 * k, lx + 18, ly + 30 * k + 16], fill=cols[k])
        txt = f"{lab} ({p}%)" if scene["show"] else lab
        d.text((lx + 28, ly + 30 * k - 1), txt, font=font(15 * s), fill=t["fg"])
    layout = dict(box=[cx - r, cy - r, cx + r, cy + r], colours=[list(c) for c in cols],
                  labels=list(scene["labels"]))
    return img, layout


def _shares(arr, layout):
    x0, y0, x1, y1 = layout["box"]
    sub = arr[y0:y1 + 1, x0:x1 + 1]
    counts = [int(colour_mask(sub, c).sum()) for c in layout["colours"]]
    tot = sum(counts)
    return [100.0 * c / tot for c in counts]


def verify(arr, layout, q, qtype):
    sh, L = _shares(arr, layout), layout["labels"]
    if qtype == "largest":
        return L[max(range(len(sh)), key=lambda i: sh[i])]
    if qtype == "percent_of":
        return round(sh[L.index(q["target"])], 1)
    if qtype == "compare":
        a, b = (sh[L.index(x)] for x in q["pair"])
        return "yes" if a > b else "no"


def counterfactual(scene, q, qtype, rng, diff):
    s = copy.deepcopy(scene)
    L, P = s["labels"], s["pct"]
    o = sorted(range(len(P)), key=lambda i: P[i])
    if qtype == "largest":
        P[o[-1]], P[o[-2]] = P[o[-2]], P[o[-1]]
        return s, L[o[-2]]
    if qtype == "compare":
        i, j = L.index(q["pair"][0]), L.index(q["pair"][1])
        P[i], P[j] = P[j], P[i]
        return s, "yes" if P[i] > P[j] else "no"
    if qtype == "percent_of":
        i = L.index(q["target"])
        far = [j for j in range(len(P)) if abs(P[j] - P[i]) >= PCT_TOL[diff] + 5]
        if not far:
            return None
        j = rng.choice(far)
        P[i], P[j] = P[j], P[i]
        return s, P[i]
