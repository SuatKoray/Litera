"""
Camera photo simulator.

Turns text into something that looks like a phone or webcam photo of it:
handwriting with an uneven baseline on notebook paper, a sign on a street,
a dark-mode screen, a whiteboard. The paper lies on a desk at an angle, the
light is uneven, there may be a hand shadow, blur, sensor noise and JPEG
compression. The text that was drawn is known exactly, so readings of these
images can be scored.

Every function takes a numpy random generator, so a set built with the same
seed is the same set.
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

# Ink colours (RGB) as they look on paper: ballpoint blue is never pure blue.
INKS = {
    "black": (25, 25, 30),
    "blue": (20, 45, 150),
    "light_blue": (40, 100, 200),
    "red": (180, 25, 30),
    "green": (20, 110, 50),
    "purple": (95, 40, 140),
    "pencil": (95, 95, 100),
    "brown": (110, 60, 25),
}

PAPERS = ("white", "cream", "lined", "squared", "sticky_yellow", "sticky_pink", "sticky_green",
          "kraft", "grey_recycled")


@dataclass
class Layout:
    size: int          # font size in px
    line_h: int        # baseline-to-baseline distance
    margin: int


# --------------------------------------------------------------------------- #
# Text
# --------------------------------------------------------------------------- #
def _font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size, layout_engine=ImageFont.Layout.RAQM)


def text_layer(text: str, font_path: str, layout: Layout, rng: np.random.Generator, *,
               hand: bool = True, rtl: bool = False) -> tuple[np.ndarray, int, int]:
    """
    Alpha mask (0..1, float32) of the text. With hand=True each word gets its
    own small size change, rotation and baseline shift, like handwriting.
    Returns (mask, width, height).
    """
    lines = text.split("\n")
    probe = _font(font_path, layout.size)
    draw = ImageDraw.Draw(Image.new("L", (8, 8)))
    space = max(4, int(draw.textlength(" ", font=probe)))
    width = int(max(draw.textlength(l, font=probe) for l in lines) * (1.12 if hand else 1.0)) + 2 * layout.margin
    height = layout.line_h * len(lines) + 2 * layout.margin
    canvas = Image.new("L", (width, height), 0)

    for i, line in enumerate(lines):
        baseline = layout.margin + int(layout.line_h * (i + 0.72))
        if not hand or rtl:
            # Whole line at once: keeps complex scripts (Arabic joining, Devanagari) intact.
            font = _font(font_path, layout.size)
            x = layout.margin + (int(rng.integers(0, layout.size)) if hand else 0)
            if rtl:
                x = width - layout.margin - int(draw.textlength(line, font=font))
            ImageDraw.Draw(canvas).text((x, baseline), line, font=font, fill=255, anchor="ls")
            continue
        x = layout.margin + int(rng.integers(0, max(1, layout.size // 2)))
        drift = rng.normal(0, 0.012)  # the whole line rises or falls a little
        for word in line.split(" "):
            if not word:
                x += space
                continue
            size = max(8, int(layout.size * rng.uniform(0.93, 1.07)))
            font = _font(font_path, size)
            w = int(draw.textlength(word, font=font)) + size
            h = int(size * 2.0)
            tile = Image.new("L", (w, h), 0)
            ImageDraw.Draw(tile).text((size // 2, int(h * 0.68)), word, font=font, fill=255, anchor="ls")
            tile = tile.rotate(rng.normal(0, 1.6), resample=Image.BICUBIC, expand=False)
            y = baseline - int(h * 0.68) + int(rng.normal(0, layout.size * 0.04) + drift * (x - layout.margin))
            canvas.paste(tile, (x - size // 2, y), tile)
            x += w - size + int(space * rng.uniform(0.85, 1.35))
    mask = np.asarray(canvas, np.float32) / 255.0
    return mask, width, height


def ink_texture(mask: np.ndarray, rng: np.random.Generator, pressure: float = 0.85) -> np.ndarray:
    """Uneven pen pressure: the stroke is lighter in places."""
    h, w = mask.shape
    noise = cv2.resize(rng.uniform(pressure, 1.0, (max(2, h // 12), max(2, w // 12))).astype(np.float32), (w, h))
    return mask * noise


# --------------------------------------------------------------------------- #
# Surfaces
# --------------------------------------------------------------------------- #
def _noise(h: int, w: int, rng: np.random.Generator, scale: int, amp: float) -> np.ndarray:
    small = rng.normal(0, amp, (max(2, h // scale), max(2, w // scale))).astype(np.float32)
    return cv2.resize(small, (w, h), interpolation=cv2.INTER_CUBIC)


def paper(h: int, w: int, kind: str, rng: np.random.Generator, line_h: int, margin: int) -> np.ndarray:
    """Paper surface as float32 RGB 0..255."""
    base = {
        "white": (246, 246, 242), "cream": (243, 236, 214), "lined": (247, 247, 244),
        "squared": (247, 247, 244), "sticky_yellow": (250, 236, 120), "sticky_pink": (247, 180, 205),
        "sticky_green": (190, 236, 160), "kraft": (196, 160, 118), "grey_recycled": (214, 212, 205),
    }[kind]
    img = np.empty((h, w, 3), np.float32)
    img[:] = base
    img += _noise(h, w, rng, 3, 2.5)[..., None] + _noise(h, w, rng, 40, 4)[..., None]
    if kind in ("lined", "squared"):
        blue = np.array((150, 185, 225), np.float32)
        step = line_h if kind == "lined" else max(18, line_h // 2)
        offset = margin + int(line_h * 0.72) + 3 if kind == "lined" else margin % step
        for y in range(offset % step, h, step):
            img[y:y + 2] = img[y:y + 2] * 0.35 + blue * 0.65
        if kind == "squared":
            for x in range(margin % step, w, step):
                img[:, x:x + 1] = img[:, x:x + 1] * 0.45 + blue * 0.55
        else:
            red_x = max(6, margin // 2)
            img[:, red_x:red_x + 2] = img[:, red_x:red_x + 2] * 0.3 + np.array((225, 120, 120), np.float32) * 0.7
    if kind == "kraft":
        img += _noise(h, w, rng, 2, 6)[..., None]
    return img


def desk(h: int, w: int, rng: np.random.Generator) -> np.ndarray:
    """A surface under the paper: wood, dark desk, fabric or a plain table."""
    kind = rng.choice(["wood", "dark", "fabric", "plain", "white_table"])
    img = np.empty((h, w, 3), np.float32)
    if kind == "wood":
        xx = np.arange(w, dtype=np.float32)[None, :]
        yy = np.arange(h, dtype=np.float32)[:, None]
        grain = np.sin(xx / rng.uniform(6, 14) + 4 * np.sin(yy / rng.uniform(40, 90))) * 14
        img[:] = (150, 105, 65)
        img += grain[..., None] + _noise(h, w, rng, 8, 8)[..., None]
    elif kind == "dark":
        img[:] = (45, 45, 50)
        img += _noise(h, w, rng, 4, 6)[..., None]
    elif kind == "fabric":
        img[:] = rng.integers(40, 200, 3)
        img += _noise(h, w, rng, 1, 10)[..., None]
    elif kind == "white_table":
        img[:] = (225, 225, 228)
        img += _noise(h, w, rng, 20, 5)[..., None]
    else:
        img[:] = rng.integers(60, 220, 3)
        img += _noise(h, w, rng, 30, 8)[..., None]
    return img


# --------------------------------------------------------------------------- #
# Camera
# --------------------------------------------------------------------------- #
def place_on_desk(page: np.ndarray, rng: np.random.Generator, tilt: float = 0.08,
                  out_long_side: int = 1600) -> np.ndarray:
    """Put the page on a desk, seen at an angle (perspective), with some desk around it."""
    ph, pw = page.shape[:2]
    pad = int(max(ph, pw) * rng.uniform(0.06, 0.18))
    H, W = ph + 2 * pad, pw + 2 * pad
    scene = desk(H, W, rng)
    src = np.float32([[0, 0], [pw, 0], [pw, ph], [0, ph]])
    jitter = rng.uniform(-tilt, tilt, (4, 2)) * np.float32([pw, ph])
    dst = src + pad + jitter
    m = cv2.getPerspectiveTransform(src, dst.astype(np.float32))
    warped = cv2.warpPerspective(page, m, (W, H), flags=cv2.INTER_LINEAR)
    alpha = cv2.warpPerspective(np.ones((ph, pw), np.float32), m, (W, H), flags=cv2.INTER_LINEAR)
    scene = scene * (1 - alpha[..., None]) + warped * alpha[..., None]
    # A small rotation of the whole photo (the phone is not held straight).
    angle = rng.normal(0, 3)
    r = cv2.getRotationMatrix2D((W / 2, H / 2), angle, 1.0)
    scene = cv2.warpAffine(scene, r, (W, H), borderMode=cv2.BORDER_REFLECT)
    scale = out_long_side / max(H, W)
    return cv2.resize(scene, (int(W * scale), int(H * scale)), interpolation=cv2.INTER_AREA)


def lighting(img: np.ndarray, rng: np.random.Generator, *, dim: float = 1.0, shadow: bool = False,
             glare: bool = False) -> np.ndarray:
    """Uneven light, colour cast, optional hand shadow and glare."""
    h, w = img.shape[:2]
    xx, yy = np.meshgrid(np.linspace(-1, 1, w, dtype=np.float32), np.linspace(-1, 1, h, dtype=np.float32))
    ang = rng.uniform(0, 2 * np.pi)
    grad = 1 - rng.uniform(0.05, 0.4) * (0.5 + 0.5 * (np.cos(ang) * xx + np.sin(ang) * yy))
    vignette = 1 - rng.uniform(0.05, 0.3) * (xx ** 2 + yy ** 2) / 2
    light = grad * vignette * dim
    if shadow:
        # Soft-edged shadow of a hand or phone over one part of the page.
        poly = np.int32([[rng.integers(0, w), 0], [w, 0], [w, rng.integers(h // 3, h)],
                         [rng.integers(w // 3, w), h], [rng.integers(0, w // 2), h]])
        m = np.zeros((h, w), np.float32)
        cv2.fillPoly(m, [poly], 1.0)
        m = cv2.GaussianBlur(m, (0, 0), max(h, w) / 60)
        light = light * (1 - rng.uniform(0.35, 0.6) * m)
    cast = {"neutral": (1, 1, 1), "warm": (1.06, 1.0, 0.82), "cool": (0.92, 0.98, 1.08),
            "green": (0.97, 1.04, 0.95)}[rng.choice(["neutral", "neutral", "warm", "cool", "green"])]
    out = img * light[..., None] * np.float32(cast)
    if glare:
        cx, cy = rng.uniform(0.2, 0.8) * w, rng.uniform(0.2, 0.8) * h
        r = rng.uniform(0.08, 0.2) * max(h, w)
        spot = np.exp(-(((xx + 1) * w / 2 - cx) ** 2 + ((yy + 1) * h / 2 - cy) ** 2) / (2 * r * r))
        out = out + spot[..., None] * rng.uniform(60, 140)
    return out


def sensor(img: np.ndarray, rng: np.random.Generator, *, blur: float = 0.0, motion: int = 0,
           noise: float = 3.0, jpeg: int = 85) -> np.ndarray:
    """Optics and sensor: defocus or motion blur, noise, JPEG. Returns uint8 BGR."""
    out = img
    if blur > 0:
        out = cv2.GaussianBlur(out, (0, 0), blur)
    if motion > 1:
        k = np.zeros((motion, motion), np.float32)
        k[motion // 2, :] = 1.0 / motion
        rot = cv2.getRotationMatrix2D((motion / 2 - 0.5, motion / 2 - 0.5), rng.uniform(0, 180), 1.0)
        k = cv2.warpAffine(k, rot, (motion, motion))
        out = cv2.filter2D(out, -1, k / max(k.sum(), 1e-6))
    if noise > 0:
        lum = rng.normal(0, noise, out.shape[:2]).astype(np.float32)[..., None]
        chroma = rng.normal(0, noise * 0.4, out.shape).astype(np.float32)
        out = out + lum + chroma
    bgr = cv2.cvtColor(np.clip(out, 0, 255).astype(np.uint8), cv2.COLOR_RGB2BGR)
    ok, enc = cv2.imencode(".jpg", bgr, [cv2.IMWRITE_JPEG_QUALITY, int(jpeg)])
    return cv2.imdecode(enc, cv2.IMREAD_COLOR)


# --------------------------------------------------------------------------- #
# Whole scenes
# --------------------------------------------------------------------------- #
def handwritten_photo(text: str, font_path: str, rng: np.random.Generator, *, paper_kind: str, ink: str,
                      size: int = 46, condition: str = "normal") -> np.ndarray:
    """Handwriting on paper, photographed. condition: normal, dim, shadow, blur, harsh."""
    layout = Layout(size=size, line_h=int(size * 1.55), margin=int(size * 1.4))
    mask, w, h = text_layer(text, font_path, layout, rng, hand=True)
    mask = ink_texture(cv2.GaussianBlur(mask, (0, 0), 0.6), rng, 0.75 if ink == "pencil" else 0.88)
    surface = paper(h, w, paper_kind, rng, layout.line_h, layout.margin)
    colour = np.float32(INKS[ink])
    opacity = 0.75 if ink == "pencil" else 0.96
    page = surface * (1 - opacity * mask[..., None]) + colour * opacity * mask[..., None]
    photo = place_on_desk(page, rng, tilt=0.05 if condition == "normal" else 0.09,
                          out_long_side=int(rng.choice([1280, 1600, 2000])))
    dim = {"dim": rng.uniform(0.35, 0.55), "harsh": rng.uniform(0.5, 0.7)}.get(condition, rng.uniform(0.85, 1.05))
    photo = lighting(photo, rng, dim=dim, shadow=condition in ("shadow", "harsh"))
    return sensor(photo, rng,
                  blur=rng.uniform(1.0, 1.8) if condition in ("blur", "harsh") else rng.uniform(0, 0.7),
                  motion=int(rng.integers(5, 10)) if condition == "blur" and rng.random() < 0.5 else 0,
                  noise=rng.uniform(6, 11) if condition in ("dim", "harsh") else rng.uniform(1.5, 4),
                  jpeg=int(rng.integers(60, 92)))


SIGN_STYLES = [  # (panel RGB, text RGB)
    ((20, 70, 160), (250, 250, 250)), ((20, 110, 60), (250, 250, 250)), ((190, 30, 35), (250, 250, 250)),
    ((250, 205, 30), (20, 20, 20)), ((20, 20, 20), (250, 210, 40)), ((245, 245, 245), (200, 30, 30)),
    ((90, 40, 120), (250, 240, 200)), ((230, 120, 20), (255, 255, 255)), ((200, 200, 200), (120, 120, 120)),
]


def scene_photo(text: str, font_path: str, rng: np.random.Generator, style: int | None = None,
                size: int = 64) -> np.ndarray:
    """A sign or poster: coloured panel, contrasting text, photographed outdoors."""
    panel, ink = SIGN_STYLES[int(rng.integers(len(SIGN_STYLES))) if style is None else style]
    layout = Layout(size=size, line_h=int(size * 1.35), margin=int(size * 0.8))
    mask, w, h = text_layer(text, font_path, layout, rng, hand=False)
    surface = np.empty((h, w, 3), np.float32)
    surface[:] = panel
    surface += _noise(h, w, rng, 10, 5)[..., None]
    page = surface * (1 - mask[..., None]) + np.float32(ink) * mask[..., None]
    # Background: a busy outdoor scene (blurred shapes and colours).
    H, W = int(h * rng.uniform(1.6, 2.4)), int(w * rng.uniform(1.3, 1.8))
    bg = np.empty((H, W, 3), np.float32)
    bg[:] = rng.integers(60, 200, 3)
    for _ in range(25):
        c = tuple(int(v) for v in rng.integers(0, 255, 3))
        p1 = (int(rng.integers(0, W)), int(rng.integers(0, H)))
        p2 = (int(p1[0] + rng.integers(-W // 3, W // 3)), int(p1[1] + rng.integers(-H // 3, H // 3)))
        cv2.rectangle(bg, p1, p2, c, -1)
    bg = cv2.GaussianBlur(bg, (0, 0), rng.uniform(3, 9))
    y0, x0 = int(rng.integers(0, H - h)), int(rng.integers(0, W - w))
    src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    dst = src + np.float32([x0, y0]) + rng.uniform(-0.07, 0.07, (4, 2)).astype(np.float32) * np.float32([w, h])
    m = cv2.getPerspectiveTransform(src, dst)
    warped = cv2.warpPerspective(page, m, (W, H))
    alpha = cv2.warpPerspective(np.ones((h, w), np.float32), m, (W, H))
    photo = bg * (1 - alpha[..., None]) + warped * alpha[..., None]
    scale = 1600 / max(H, W)
    photo = cv2.resize(photo, (int(W * scale), int(H * scale)), interpolation=cv2.INTER_AREA)
    photo = lighting(photo, rng, dim=rng.uniform(0.7, 1.1), glare=rng.random() < 0.3)
    return sensor(photo, rng, blur=rng.uniform(0, 1.2), noise=rng.uniform(2, 6), jpeg=int(rng.integers(65, 90)))


def screen_photo(text: str, font_path: str, rng: np.random.Generator, dark: bool = True,
                 size: int = 40) -> np.ndarray:
    """A monitor or phone screen photographed (dark or light mode)."""
    layout = Layout(size=size, line_h=int(size * 1.5), margin=size)
    mask, w, h = text_layer(text, font_path, layout, rng, hand=False)
    bg, ink = ((30, 31, 36), (220, 222, 226)) if dark else ((252, 252, 252), (30, 30, 30))
    page = np.empty((h, w, 3), np.float32)
    page[:] = bg
    page = page * (1 - mask[..., None]) + np.float32(ink) * mask[..., None]
    # Screen door / moire pattern
    yy = np.arange(h, dtype=np.float32)[:, None]
    page = page * (1 - 0.04 * (0.5 + 0.5 * np.sin(yy * rng.uniform(1.0, 2.0))))[..., None]
    photo = place_on_desk(page, rng, tilt=0.05, out_long_side=1600)
    photo = lighting(photo, rng, dim=rng.uniform(0.8, 1.0), glare=rng.random() < 0.5)
    return sensor(photo, rng, blur=rng.uniform(0.3, 1.0), noise=rng.uniform(2, 5), jpeg=int(rng.integers(70, 90)))


def printed_photo(text: str, font_path: str, rng: np.random.Generator, *, size: int = 40, rtl: bool = False,
                  condition: str = "normal") -> np.ndarray:
    """Printed text on white paper, photographed."""
    layout = Layout(size=size, line_h=int(size * 1.7), margin=size)
    mask, w, h = text_layer(text, font_path, layout, rng, hand=False, rtl=rtl)
    surface = paper(h, w, "white", rng, layout.line_h, layout.margin)
    page = surface * (1 - mask[..., None]) + np.float32((20, 20, 25)) * mask[..., None]
    photo = place_on_desk(page, rng, tilt=0.05, out_long_side=1600)
    photo = lighting(photo, rng, dim=rng.uniform(0.55, 0.75) if condition == "dim" else rng.uniform(0.85, 1.05),
                     shadow=condition == "shadow")
    return sensor(photo, rng, blur=rng.uniform(0, 0.8), noise=rng.uniform(1.5, 5), jpeg=int(rng.integers(70, 92)))


def document_photo(page_rgb: np.ndarray, rng: np.random.Generator, condition: str) -> np.ndarray:
    """A rendered document page photographed: clean scan, phone on a desk, dim, shadow, blur."""
    page = page_rgb.astype(np.float32)
    if condition == "scan":
        return sensor(page, rng, blur=0.0, noise=1.0, jpeg=92)
    photo = place_on_desk(page, rng, tilt=0.06, out_long_side=int(rng.choice([2000, 2400])))
    dim = rng.uniform(0.4, 0.6) if condition == "dim" else rng.uniform(0.85, 1.05)
    photo = lighting(photo, rng, dim=dim, shadow=condition == "shadow")
    return sensor(photo, rng, blur=rng.uniform(0.9, 1.4) if condition == "blur" else rng.uniform(0, 0.6),
                  noise=rng.uniform(5, 9) if condition == "dim" else rng.uniform(1.5, 4), jpeg=int(rng.integers(70, 90)))
