"""Analogue clocks: read the time. A known weak spot for vision models."""
import copy
import math

import numpy as np
from PIL import Image, ImageDraw

from ..common import colour_mask, draw_centered, font

NAME = "clock"
QTYPES = ["time"]
LEVEL = {"easy": dict(step=15, numerals=True), "medium": dict(step=5, numerals=True),
         "hard": dict(step=1, numerals=False)}
TOL = {"easy": 0, "medium": 0, "hard": 2}
HANDS = {"light": (25, 25, 120), "paper": (25, 25, 120), "dark": (250, 215, 90)}  # own colour so the verifier can find them


def make_scene(rng, diff):
    cfg = LEVEL[diff]
    return dict(h=rng.randint(1, 12), m=rng.randrange(0, 60, cfg["step"]), numerals=cfg["numerals"])


def _angles(h, m):
    return (30 * (h % 12) + 0.5 * m) % 360, 6 * m  # hour, minute (degrees clockwise from 12)


def make_question(scene, qtype, rng, diff):
    ah, am = _angles(scene["h"], scene["m"])
    sep = abs((ah - am + 180) % 360 - 180)
    if sep < 15:
        return None, "hands overlap"
    return dict(question="What time does the clock show?", answer=f"{scene['h']}:{scene['m']:02d}",
                answer_type="time", tol=TOL[diff]), None


def render(scene, style):
    t, s = style.t, style.font_scale
    W = H = 480
    img = Image.new("RGB", (W, H), t["bg"])
    d = ImageDraw.Draw(img)
    cx, cy, R = 240, 240, 200
    d.ellipse([cx - R, cy - R, cx + R, cy + R], outline=t["axis"], width=6)
    for k in range(60):
        a = math.radians(6 * k)
        r0 = R - (22 if k % 5 == 0 else 10)
        d.line([(cx + r0 * math.sin(a), cy - r0 * math.cos(a)),
                (cx + (R - 6) * math.sin(a), cy - (R - 6) * math.cos(a))],
               fill=t["axis"], width=4 if k % 5 == 0 else 1)
    if scene["numerals"]:
        for n in range(1, 13):
            a = math.radians(30 * n)
            draw_centered(d, cx + (R - 46) * math.sin(a), cy - (R - 46) * math.cos(a) - 2,
                          str(n), font(26 * s), t["fg"])
    ah, am = _angles(scene["h"], scene["m"])
    HAND = HANDS[style.theme]
    for ang, length, width in ((ah, 0.5 * R, 16), (am, 0.78 * R, 8)):
        a = math.radians(ang)
        ux, uy = math.sin(a), -math.cos(a)
        px, py = -uy, ux
        hw = width / 2
        d.polygon([(cx + px * hw - ux * 14, cy + py * hw - uy * 14),
                   (cx - px * hw - ux * 14, cy - py * hw - uy * 14),
                   (cx - px * hw * 0.5 + ux * length, cy - py * hw * 0.5 + uy * length),
                   (cx + px * hw * 0.5 + ux * length, cy + py * hw * 0.5 + uy * length)], fill=HAND)
    d.ellipse([cx - 12, cy - 12, cx + 12, cy + 12], fill=HAND)
    return img, dict(c=[cx, cy], R=R, hand=list(HAND))


def _ring_angles(mask, cx, cy, r0, r1):
    ys, xs = np.nonzero(mask)
    dx, dy = xs - cx, ys - cy
    rr = np.hypot(dx, dy)
    sel = (rr >= r0) & (rr <= r1)
    return (np.degrees(np.arctan2(dx[sel], -dy[sel])) + 360) % 360


def _circ_mean(a):
    r = np.radians(a)
    return (math.degrees(math.atan2(np.sin(r).mean(), np.cos(r).mean())) + 360) % 360


def verify(arr, layout, q, qtype):
    cx, cy = layout["c"]
    R = layout["R"]
    m = colour_mask(arr, layout["hand"])
    mins = _ring_angles(m, cx, cy, 0.58 * R, 0.74 * R)   # only the long hand reaches here
    if len(mins) == 0:
        return None
    am = _circ_mean(mins)
    hrs = _ring_angles(m, cx, cy, 0.22 * R, 0.44 * R)
    off = np.abs((hrs - am + 180) % 360 - 180)
    hrs = hrs[off > 10]                                   # drop the minute hand's pixels
    if len(hrs) == 0:
        return None
    ah = _circ_mean(hrs)
    minute = int(round(am / 6.0)) % 60
    hour = int(round((ah - 0.5 * minute) / 30.0)) % 12
    return f"{hour or 12}:{minute:02d}"


def counterfactual(scene, q, qtype, rng, diff):
    s = copy.deepcopy(scene)
    step = LEVEL[diff]["step"]
    for _ in range(20):
        add = rng.choice([v for v in range(step, 60, step) if 10 <= v <= 50])
        tot = (scene["h"] % 12) * 60 + scene["m"] + add
        h, m = (tot // 60) % 12 or 12, tot % 60
        ah, am = _angles(h, m)
        if abs((ah - am + 180) % 360 - 180) >= 15:
            s["h"], s["m"] = h, m
            return s, f"{h}:{m:02d}"
    return None
