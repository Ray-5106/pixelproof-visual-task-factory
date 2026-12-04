"""Shared helpers: seeding, styles, fonts, pixel tools and the task record."""
import hashlib
import io
import random
from collections import deque
from dataclasses import dataclass, field

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

# ---------------------------------------------------------------- seeding

def sub_seed(*parts):
    """Stable integer seed from any parts (same on every machine and run)."""
    h = hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()
    return int(h[:15], 16)


def make_rng(*parts):
    return random.Random(sub_seed(*parts))


# ---------------------------------------------------------------- styles

THEMES = {
    "light": dict(bg=(255, 255, 255), fg=(20, 20, 20), grid=(226, 226, 226), axis=(70, 70, 70)),
    "dark": dict(bg=(28, 30, 36), fg=(236, 236, 236), grid=(66, 70, 80), axis=(190, 190, 195)),
    "paper": dict(bg=(246, 240, 228), fg=(45, 38, 30), grid=(222, 213, 198), axis=(95, 85, 72)),
}

# Saturated colours that never appear in any theme, so pixel masks are exact.
PALETTES = {
    "vivid": [(228, 26, 28), (31, 119, 205), (44, 160, 44), (255, 127, 0),
              (148, 70, 196), (0, 168, 168), (231, 41, 138), (166, 130, 0),
              (90, 90, 230), (120, 180, 0), (200, 80, 40), (0, 120, 90)],
    "muted": [(196, 78, 82), (76, 114, 176), (85, 168, 104), (221, 132, 82),
              (129, 114, 179), (100, 181, 205), (218, 139, 195), (147, 120, 96),
              (140, 140, 60), (60, 150, 140), (180, 100, 140), (110, 130, 200)],
}

# Named colours for object tasks (shapes, spatial, grid). Names are what the question uses.
NAMED_COLOURS = {
    "red": (220, 30, 30), "blue": (30, 90, 220), "green": (30, 160, 60),
    "yellow": (235, 200, 0), "purple": (140, 60, 190), "orange": (245, 130, 20),
    "pink": (235, 90, 170), "teal": (0, 150, 150), "brown": (130, 80, 40),
}
# Harder look-alikes used only as distractors at the hard level.
LOOKALIKES = {
    "red": (200, 60, 50), "blue": (60, 110, 200), "green": (60, 150, 80),
    "yellow": (220, 185, 40), "purple": (120, 70, 170), "orange": (230, 140, 50),
}


@dataclass
class Style:
    theme: str = "light"
    palette: str = "vivid"
    font_scale: float = 1.0
    stress: bool = False  # degrade the final image (noise, blur, jpeg)

    @property
    def t(self):
        return THEMES[self.theme]

    @property
    def colours(self):
        return PALETTES[self.palette]

    def as_dict(self):
        return dict(theme=self.theme, palette=self.palette,
                    font_scale=self.font_scale, stress=self.stress)


VARIANT_NAMES = ["base", "restyle", "stress", "edit"]


def style_for_variant(v, rng):
    """v0 base look, v1 a different look, v2 the v1 look plus degradation, v3 (edit) the base look."""
    if v in (0, 3):
        return Style("light", "vivid", 1.0, False)
    theme = rng.choice(["dark", "paper"])
    pal = rng.choice(["muted", "vivid"])
    scale = rng.choice([0.85, 1.15])
    return Style(theme, pal, scale, v >= 2)


_FONTS = {}


def font(size):
    size = max(8, int(round(size)))
    if size not in _FONTS:
        _FONTS[size] = ImageFont.load_default(size=size)
    return _FONTS[size]


def text_size(draw, txt, f):
    x0, y0, x1, y1 = draw.textbbox((0, 0), txt, font=f)
    return x1 - x0, y1 - y0


def draw_centered(draw, cx, cy, txt, f, fill):
    w, h = text_size(draw, txt, f)
    draw.text((cx - w / 2, cy - h / 2), txt, font=f, fill=fill)


def degrade(img, seed):
    """Deterministic stress transform: lose resolution, blur, add noise, then JPEG at quality 35."""
    rng = np.random.default_rng(seed % (2 ** 32))
    w, h = img.size
    im = img.resize((int(w * 0.6), int(h * 0.6)), Image.BILINEAR).resize((w, h), Image.BILINEAR)
    im = im.filter(ImageFilter.GaussianBlur(0.7))
    a = np.asarray(im).astype(np.int16)
    a = np.clip(a + rng.normal(0, 11, a.shape), 0, 255).astype(np.uint8)
    buf = io.BytesIO()
    Image.fromarray(a).save(buf, "JPEG", quality=35)
    buf.seek(0)
    return Image.open(buf).convert("RGB")


def png_bytes(img):
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=False, compress_level=6)
    return buf.getvalue()


def sha256(b):
    return hashlib.sha256(b).hexdigest()


def pixel_sha256(img):
    """Hash of the decoded pixels, so it does not depend on the PNG encoder's version."""
    img = img.convert("RGB")
    return hashlib.sha256(f"{img.size}".encode() + img.tobytes()).hexdigest()


# ---------------------------------------------------------------- pixel tools (for the verifiers)

def colour_mask(arr, rgb):
    return np.all(arr == np.array(rgb, dtype=arr.dtype), axis=-1)


def components(mask, min_px=12):
    """4-connected components of a boolean mask. Returns list of (ys, xs) arrays."""
    h, w = mask.shape
    seen = np.zeros_like(mask, dtype=bool)
    out = []
    ys, xs = np.nonzero(mask)
    for y0, x0 in zip(ys, xs):
        if seen[y0, x0]:
            continue
        q = deque([(y0, x0)])
        seen[y0, x0] = True
        py, px = [], []
        while q:
            y, x = q.popleft()
            py.append(y)
            px.append(x)
            for ny, nx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and not seen[ny, nx]:
                    seen[ny, nx] = True
                    q.append((ny, nx))
        if len(py) >= min_px:
            out.append((np.array(py), np.array(px)))
    return out


def shape_of_component(ys, xs):
    """Classify a filled blob as circle, square or triangle by how much of its box it fills."""
    h = ys.max() - ys.min() + 1
    w = xs.max() - xs.min() + 1
    fill = len(ys) / float(h * w)
    if fill > 0.9:
        return "square"
    if fill > 0.66:
        return "circle"
    return "triangle"


# ---------------------------------------------------------------- task record

@dataclass
class Task:
    id: str
    family: str
    qtype: str
    difficulty: str
    variant: str
    group: str
    question: str
    answer: object
    answer_type: str          # label | int | number | yesno | time
    choices: list = field(default_factory=list)
    tol: float = 0.0
    seed: int = 0
    params: dict = field(default_factory=dict)
    style: dict = field(default_factory=dict)
    verification: dict = field(default_factory=dict)
    image: str = ""
    image_sha256: str = ""

    def to_json(self):
        d = dict(self.__dict__)
        return d
