"""Tables: read a cell, find the row with the biggest value in a column, add up a row."""
import copy

from PIL import Image, ImageDraw

from ..common import font, text_size

NAME = "table"
QTYPES = ["cell", "argmax_col", "row_sum"]
ROWS = ["Asha", "Bilal", "Chen", "Divya", "Elena", "Farid", "Gita", "Hiro", "Isla", "Jonas"]
COLS = ["Q1", "Q2", "Q3", "Q4", "Q5"]
LEVEL = {"easy": dict(r=3, c=3, hi=50), "medium": dict(r=5, c=4, hi=200), "hard": dict(r=8, c=5, hi=999)}
MIN_FONT_PX = 12  # legibility gate


def make_scene(rng, diff):
    cfg = LEVEL[diff]
    rows = rng.sample(ROWS, cfg["r"])
    cols = COLS[:cfg["c"]]
    vals = [[rng.randint(1, cfg["hi"]) for _ in cols] for _ in rows]
    return dict(rows=rows, cols=cols, vals=vals, title=rng.choice(["Points per quarter", "Units by quarter"]))


def make_question(scene, qtype, rng, diff):
    R, C, V = scene["rows"], scene["cols"], scene["vals"]
    if qtype == "cell":
        i, j = rng.randrange(len(R)), rng.randrange(len(C))
        return dict(question=f"In the table, what is the value for {R[i]} in {C[j]}?", answer=V[i][j],
                    answer_type="number", tol=0, i=i, j=j), None
    if qtype == "argmax_col":
        j = rng.randrange(len(C))
        col = [V[i][j] for i in range(len(R))]
        if sorted(col)[-1] == sorted(col)[-2]:
            return None, "tie for the highest value"
        return dict(question=f"Who has the highest value in {C[j]}?", answer=R[col.index(max(col))],
                    answer_type="label", choices=list(R), j=j), None
    if qtype == "row_sum":
        i = rng.randrange(len(R))
        return dict(question=f"What is the total of all values in {R[i]}'s row?", answer=sum(V[i]),
                    answer_type="number", tol=0, i=i), None
    raise ValueError(qtype)


def render(scene, style):
    t, s = style.t, style.font_scale
    R, C, V = scene["rows"], scene["cols"], scene["vals"]
    fs = 17 * s
    cw, rh = 96, int(34 * s) + 4
    W = 40 + 110 + cw * len(C) + 40
    H = 80 + rh * (len(R) + 1) + 30
    img = Image.new("RGB", (W, H), t["bg"])
    d = ImageDraw.Draw(img)
    d.text((40, 24), scene["title"], font=font(20 * s), fill=t["fg"])
    x0, y0 = 40, 70
    fits = True
    xs = [x0, x0 + 110] + [x0 + 110 + cw * (j + 1) for j in range(len(C))]
    for r in range(len(R) + 2):
        d.line([(x0, y0 + rh * r), (xs[-1], y0 + rh * r)], fill=t["axis"], width=1)
    for x in xs:
        d.line([(x, y0), (x, y0 + rh * (len(R) + 1))], fill=t["axis"], width=1)
    cells = [["", *C]] + [[R[i], *map(str, V[i])] for i in range(len(R))]
    for r, row in enumerate(cells):
        for c, txt in enumerate(row):
            f = font(fs)
            tw, th = text_size(d, txt, f)
            cell_w = xs[c + 1] - xs[c]
            fits &= tw + 8 <= cell_w and th + 4 <= rh
            d.text((xs[c] + 8, y0 + rh * r + (rh - th) / 2 - 3), txt, font=f, fill=t["fg"])
    return img, dict(fits=bool(fits), font_px=fs)


def verify(arr, layout, q, qtype):
    # Text cannot be read back without OCR, so the check here is a legibility gate:
    # every value fits inside its cell and the font is large enough. The answer itself
    # comes from the table data, which is exactly what is printed.
    if layout["fits"] and layout["font_px"] >= MIN_FONT_PX:
        return "LEGIBLE"
    return None


def counterfactual(scene, q, qtype, rng, diff):
    s = copy.deepcopy(scene)
    V, hi = s["vals"], LEVEL[diff]["hi"]
    if qtype == "cell":
        i, j = q["i"], q["j"]
        V[i][j] = rng.choice([v for v in range(1, hi + 1) if v != V[i][j]])
        return s, V[i][j]
    if qtype == "argmax_col":
        j = q["j"]
        col = [V[i][j] for i in range(len(V))]
        top = col.index(max(col))
        i = rng.choice([x for x in range(len(V)) if x != top])
        V[i][j] = max(col) + rng.randint(1, max(2, hi // 10))
        return s, s["rows"][i]
    if qtype == "row_sum":
        i = q["i"]
        j = rng.randrange(len(V[i]))
        V[i][j] = rng.choice([v for v in range(1, hi + 1) if v != V[i][j]])
        return s, sum(V[i])
