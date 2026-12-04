"""Object scenes: counting shapes, and spatial relations between shapes."""
import copy
import math

import numpy as np
from PIL import Image, ImageDraw

from ..common import NAMED_COLOURS, colour_mask, components, shape_of_component

SHAPES = ["circle", "square", "triangle"]
W = H = 560


def draw_shape(d, shape, cx, cy, size, colour):
    h = size / 2.0
    if shape == "circle":
        d.ellipse([cx - h, cy - h, cx + h, cy + h], fill=colour)
    elif shape == "square":
        d.rectangle([cx - h, cy - h, cx + h, cy + h], fill=colour)
    else:
        d.polygon([(cx, cy - h), (cx - h, cy + h), (cx + h, cy + h)], fill=colour)


def place(rng, sizes, pad=10):
    """Non-overlapping centres for the given sizes, or None if it cannot be done."""
    pts = []
    for s in sizes:
        for _ in range(400):
            x = rng.uniform(20 + s / 2, W - 20 - s / 2)
            y = rng.uniform(20 + s / 2, H - 20 - s / 2)
            if all(abs(x - px) > (s + ps) / 2 + pad or abs(y - py) > (s + ps) / 2 + pad
                   for px, py, ps in pts):
                pts.append((x, y, s))
                break
        else:
            return None
    return pts


def render_objects(objs, style):
    img = Image.new("RGB", (W, H), style.t["bg"])
    d = ImageDraw.Draw(img)
    for o in objs:
        draw_shape(d, o["shape"], o["x"], o["y"], o["size"], NAMED_COLOURS[o["colour"]])
    return img


# ======================================================== counting

class Count:
    NAME = "count_shapes"
    QTYPES = ["count_target", "count_colour", "count_shape"]
    LEVEL = {"easy": dict(t=(1, 5), dis=(3, 6), size=(46, 60), colours=4),
             "medium": dict(t=(3, 9), dis=(8, 14), size=(32, 46), colours=5),
             "hard": dict(t=(6, 14), dis=(14, 24), size=(20, 34), colours=7)}

    @classmethod
    def make_scene(cls, rng, diff):
        cfg = cls.LEVEL[diff]
        palette = rng.sample(list(NAMED_COLOURS), cfg["colours"])
        tc, ts = palette[0], rng.choice(SHAPES)
        nt, nd = rng.randint(*cfg["t"]), rng.randint(*cfg["dis"])
        specs = [(tc, ts)] * nt
        for _ in range(nd):
            while True:
                c, s = rng.choice(palette), rng.choice(SHAPES)
                if (c, s) != (tc, ts):
                    break
            specs.append((c, s))
        sizes = [rng.randint(*cfg["size"]) for _ in specs]
        pts = place(rng, sizes)
        if pts is None:
            return None
        objs = [dict(colour=c, shape=s, x=x, y=y, size=sz)
                for (c, s), (x, y, sz) in zip(specs, pts)]
        return dict(objs=objs, target=[tc, ts], colours=palette)

    @staticmethod
    def make_question(scene, qtype, rng, diff):
        objs = scene["objs"]
        tc, ts = scene["target"]
        if qtype == "count_target":
            n = sum(o["colour"] == tc and o["shape"] == ts for o in objs)
            return dict(question=f"How many {tc} {ts}s are in the image?", answer=n,
                        answer_type="int", colour=tc, shape=ts), None
        if qtype == "count_colour":
            c = rng.choice(scene["colours"])
            n = sum(o["colour"] == c for o in objs)
            return dict(question=f"How many {c} shapes are in the image?", answer=n,
                        answer_type="int", colour=c), None
        if qtype == "count_shape":
            s = rng.choice(SHAPES)
            n = sum(o["shape"] == s for o in objs)
            return dict(question=f"How many {s}s are in the image, of any colour?", answer=n,
                        answer_type="int", shape=s), None
        raise ValueError(qtype)

    @staticmethod
    def render(scene, style):
        return render_objects(scene["objs"], style), dict(colours=scene["colours"])

    @staticmethod
    def counterfactual(scene, q, qtype, rng, diff):
        """Remove one matching object, so the count drops by exactly 1."""
        s = copy.deepcopy(scene)
        match = {"count_target": lambda o: (o["colour"], o["shape"]) == (q["colour"], q["shape"]),
                 "count_colour": lambda o: o["colour"] == q["colour"],
                 "count_shape": lambda o: o["shape"] == q["shape"]}[qtype]
        hits = [i for i, o in enumerate(s["objs"]) if match(o)]
        if not hits:
            return None
        s["objs"].pop(rng.choice(hits))
        return s, len(hits) - 1

    @staticmethod
    def verify(arr, layout, q, qtype):
        found = []
        for c in layout["colours"]:
            for ys, xs in components(colour_mask(arr, NAMED_COLOURS[c]), min_px=20):
                found.append((c, shape_of_component(ys, xs)))
        if qtype == "count_target":
            return sum(f == (q["colour"], q["shape"]) for f in found)
        if qtype == "count_colour":
            return sum(f[0] == q["colour"] for f in found)
        if qtype == "count_shape":
            return sum(f[1] == q["shape"] for f in found)


# ======================================================== spatial relations

class Spatial:
    NAME = "spatial"
    QTYPES = ["left_of", "above", "nearest", "count_left"]
    LEVEL = {"easy": dict(n=3), "medium": dict(n=5), "hard": dict(n=7)}
    MIN_D = 40  # pixels; closer than this and "left of" stops being obvious

    @classmethod
    def make_scene(cls, rng, diff):
        n = cls.LEVEL[diff]["n"]
        cols = rng.sample(list(NAMED_COLOURS), n)
        specs = [(c, rng.choice(SHAPES)) for c in cols]
        sizes = [rng.randint(40, 62) for _ in specs]
        pts = place(rng, sizes, pad=24)
        if pts is None:
            return None
        objs = [dict(colour=c, shape=s, x=x, y=y, size=sz)
                for (c, s), (x, y, sz) in zip(specs, pts)]
        return dict(objs=objs)

    @staticmethod
    def _name(o):
        return f"the {o['colour']} {o['shape']}"

    @classmethod
    def make_question(cls, scene, qtype, rng, diff):
        objs = scene["objs"]
        names = [cls._name(o) for o in objs]
        if qtype in ("left_of", "above"):
            a, b = rng.sample(objs, 2)
            key = "x" if qtype == "left_of" else "y"
            if abs(a[key] - b[key]) < cls.MIN_D:
                return None, "objects nearly aligned"
            word = "to the left of" if qtype == "left_of" else "above"
            return dict(question=f"Is {cls._name(a)} {word} {cls._name(b)}?",
                        answer="yes" if a[key] < b[key] else "no", answer_type="yesno",
                        a=a["colour"], b=b["colour"]), None
        if qtype == "nearest":
            a = rng.choice(objs)
            others = sorted((math.hypot(o["x"] - a["x"], o["y"] - a["y"]), i)
                            for i, o in enumerate(objs) if o is not a)
            if len(others) > 1 and others[1][0] / others[0][0] < 1.3:
                return None, "two objects almost equally close"
            near = objs[others[0][1]]
            ch = [n for n in names if n != cls._name(a)]
            return dict(question=f"Which shape is closest to {cls._name(a)}?",
                        answer=cls._name(near), answer_type="label", choices=ch,
                        a=a["colour"], colour_of={cls._name(o): o["colour"] for o in objs}), None
        if qtype == "count_left":
            a = rng.choice(objs)
            if any(o is not a and abs(o["x"] - a["x"]) < cls.MIN_D for o in objs):
                return None, "an object sits almost directly above or below"
            n = sum(o["x"] < a["x"] for o in objs if o is not a)
            return dict(question=f"How many shapes are to the left of {cls._name(a)}?",
                        answer=n, answer_type="int", a=a["colour"]), None
        raise ValueError(qtype)

    @staticmethod
    def render(scene, style):
        return render_objects(scene["objs"], style), dict(colours=[o["colour"] for o in scene["objs"]])

    @classmethod
    def counterfactual(cls, scene, q, qtype, rng, diff):
        """Mirror the scene (left/right or up/down) so the relation flips but nothing else changes."""
        s = copy.deepcopy(scene)
        if qtype in ("left_of", "count_left"):
            for o in s["objs"]:
                o["x"] = W - o["x"]
        elif qtype == "above":
            for o in s["objs"]:
                o["y"] = H - o["y"]
        else:  # nearest: swap the nearest object with the farthest one
            a = next(o for o in s["objs"] if o["colour"] == q["a"])
            others = sorted((math.hypot(o["x"] - a["x"], o["y"] - a["y"]), i)
                            for i, o in enumerate(s["objs"]) if o is not a)
            n, f = s["objs"][others[0][1]], s["objs"][others[-1][1]]
            n["x"], n["y"], f["x"], f["y"] = f["x"], f["y"], n["x"], n["y"]
            # sizes differ, so make sure the swap did not create an overlap
            for i, o in enumerate(s["objs"]):
                for p in s["objs"][i + 1:]:
                    if abs(o["x"] - p["x"]) < (o["size"] + p["size"]) / 2 + 8 and \
                       abs(o["y"] - p["y"]) < (o["size"] + p["size"]) / 2 + 8:
                        return None
        objs = s["objs"]
        a = next(o for o in objs if o["colour"] == q["a"])
        if qtype in ("left_of", "above"):
            b = next(o for o in objs if o["colour"] == q["b"])
            key = "x" if qtype == "left_of" else "y"
            return s, "yes" if a[key] < b[key] else "no"
        if qtype == "count_left":
            return s, sum(o["x"] < a["x"] for o in objs if o is not a)
        d = sorted((math.hypot(o["x"] - a["x"], o["y"] - a["y"]), i) for i, o in enumerate(objs) if o is not a)
        if len(d) > 1 and d[1][0] / d[0][0] < 1.3:
            return None
        return s, cls._name(objs[d[0][1]])

    @staticmethod
    def verify(arr, layout, q, qtype):
        cen = {}
        for c in layout["colours"]:
            comps = components(colour_mask(arr, NAMED_COLOURS[c]), min_px=20)
            if len(comps) != 1:
                return None
            ys, xs = comps[0]
            # centre of the bounding box, which is where the shape was placed
            cen[c] = ((xs.min() + xs.max()) / 2.0, (ys.min() + ys.max()) / 2.0)
        if qtype == "left_of":
            return "yes" if cen[q["a"]][0] < cen[q["b"]][0] else "no"
        if qtype == "above":
            return "yes" if cen[q["a"]][1] < cen[q["b"]][1] else "no"
        if qtype == "nearest":
            ax, ay = cen[q["a"]]
            best = min((math.hypot(cen[c][0] - ax, cen[c][1] - ay), n)
                       for n, c in q["colour_of"].items() if c != q["a"])
            return best[1]
        if qtype == "count_left":
            ax = cen[q["a"]][0]
            return sum(1 for c, (x, _) in cen.items() if c != q["a"] and x < ax)
