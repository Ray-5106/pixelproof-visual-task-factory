"""Coloured grids: count cells of a colour, count in one row, which colour is most common."""
import copy

from PIL import Image, ImageDraw

from ..common import NAMED_COLOURS, colour_mask

NAME = "grid"
QTYPES = ["count_colour", "count_in_row", "most_common"]
LEVEL = {"easy": dict(n=4, k=2, fill=0.6), "medium": dict(n=6, k=3, fill=0.65), "hard": dict(n=9, k=4, fill=0.7)}
ORD = ["first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth"]


def make_scene(rng, diff):
    cfg = LEVEL[diff]
    cols = rng.sample(["red", "blue", "green", "yellow", "purple", "orange"], cfg["k"])
    n = cfg["n"]
    cells = [[rng.choice(cols) if rng.random() < cfg["fill"] else None for _ in range(n)] for _ in range(n)]
    return dict(n=n, colours=cols, cells=cells)


def make_question(scene, qtype, rng, diff):
    cells, cols = scene["cells"], scene["colours"]
    flat = [c for row in cells for c in row]
    if qtype == "count_colour":
        c = rng.choice(cols)
        return dict(question=f"How many {c} squares are in the grid?", answer=flat.count(c),
                    answer_type="int", colour=c), None
    if qtype == "count_in_row":
        r, c = rng.randrange(scene["n"]), rng.choice(cols)
        return dict(question=f"How many {c} squares are in the {ORD[r]} row from the top?",
                    answer=cells[r].count(c), answer_type="int", colour=c, row=r), None
    if qtype == "most_common":
        counts = sorted(((flat.count(c), c) for c in cols), reverse=True)
        if counts[0][0] - counts[1][0] < 2:
            return None, "no clear most common colour"
        return dict(question="Which colour appears most often in the grid?", answer=counts[0][1],
                    answer_type="label", choices=list(cols)), None
    raise ValueError(qtype)


def render(scene, style):
    n = scene["n"]
    cs, pad = 48 if n <= 6 else 40, 30
    W = H = pad * 2 + cs * n
    img = Image.new("RGB", (W, H), style.t["bg"])
    d = ImageDraw.Draw(img)
    for r in range(n):
        for c in range(n):
            x, y = pad + c * cs, pad + r * cs
            col = scene["cells"][r][c]
            if col:
                d.rectangle([x + 3, y + 3, x + cs - 3, y + cs - 3], fill=NAMED_COLOURS[col])
            d.rectangle([x, y, x + cs, y + cs], outline=style.t["grid"], width=1)
    return img, dict(n=n, cs=cs, pad=pad, colours=scene["colours"])


def _read(arr, layout):
    n, cs, pad = layout["n"], layout["cs"], layout["pad"]
    out = []
    for r in range(n):
        row = []
        for c in range(n):
            y, x = pad + r * cs + cs // 2, pad + c * cs + cs // 2
            px = tuple(int(v) for v in arr[y, x])
            row.append(next((k for k in layout["colours"] if NAMED_COLOURS[k] == px), None))
        out.append(row)
    return out


def verify(arr, layout, q, qtype):
    g = _read(arr, layout)
    flat = [c for row in g for c in row]
    if qtype == "count_colour":
        return flat.count(q["colour"])
    if qtype == "count_in_row":
        return g[q["row"]].count(q["colour"])
    if qtype == "most_common":
        return max(layout["colours"], key=flat.count)


def counterfactual(scene, q, qtype, rng, diff):
    s = copy.deepcopy(scene)
    cells, n = s["cells"], s["n"]
    if qtype in ("count_colour", "count_in_row"):
        c = q["colour"]
        rows = [q["row"]] if qtype == "count_in_row" else range(n)
        spots = [(r, k) for r in rows for k in range(n)]
        have = [p for p in spots if cells[p[0]][p[1]] == c]
        free = [p for p in spots if cells[p[0]][p[1]] != c]
        if have and (not free or rng.random() < 0.5):
            r, k = rng.choice(have)
            cells[r][k] = None
        elif free:
            r, k = rng.choice(free)
            cells[r][k] = c
        else:
            return None
        if qtype == "count_in_row":
            return s, cells[q["row"]].count(c)
        return s, sum(row.count(c) for row in cells)
    if qtype == "most_common":
        flat = [c for row in cells for c in row]
        o = sorted(s["colours"], key=flat.count)
        top, second = o[-1], o[-2]
        spots = [(r, k) for r in range(n) for k in range(n) if cells[r][k] == top]
        rng.shuffle(spots)
        while flat.count(second) - flat.count(top) < 2 and spots:
            r, k = spots.pop()
            cells[r][k] = second
            flat = [c for row in cells for c in row]
        counts = sorted((flat.count(c) for c in s["colours"]), reverse=True)
        if counts[0] - counts[1] < 2:
            return None
        return s, max(s["colours"], key=flat.count)
