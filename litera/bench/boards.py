"""
Photos of text where a class demo puts it: a whiteboard written with a
marker, a blackboard written with chalk, a wall, a street sign, and pictures
from the internet (memes, slides, small web images).

Like camera.py, the text drawn is known exactly, so readings can be scored.
Every function takes a numpy random generator: the same seed gives the same set.
"""

from __future__ import annotations

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .camera import Layout, _font, _noise, ink_texture, lighting, sensor, text_layer

MARKERS = {"black": (30, 32, 38), "blue": (25, 55, 165), "red": (185, 30, 40), "green": (25, 115, 60)}
CHALKS = {"white": (236, 236, 228), "yellow": (240, 226, 140), "pink": (240, 170, 190)}
SPRAYS = [(20, 20, 22), (200, 25, 35), (25, 70, 190), (245, 245, 245), (30, 140, 70), (240, 200, 30)]


def _place(scene: np.ndarray, page: np.ndarray, rng: np.random.Generator, tilt: float,
           where: tuple[float, float, float, float]) -> np.ndarray:
    """Paste `page` into `scene` inside the box `where` (fractions x0, y0, x1, y1), seen at an angle."""
    H, W = scene.shape[:2]
    ph, pw = page.shape[:2]
    x0, y0, x1, y1 = where[0] * W, where[1] * H, where[2] * W, where[3] * H
    s = min((x1 - x0) / pw, (y1 - y0) / ph) * (1 - 2 * tilt)  # the tilted corners stay inside the box
    w, h = pw * s, ph * s
    ox, oy = x0 + ((x1 - x0) - w) / 2, y0 + ((y1 - y0) - h) / 2
    dst = np.float32([[ox, oy], [ox + w, oy], [ox + w, oy + h], [ox, oy + h]])
    dst += rng.uniform(-tilt, tilt, (4, 2)).astype(np.float32) * np.float32([w, h])
    src = np.float32([[0, 0], [pw, 0], [pw, ph], [0, ph]])
    m = cv2.getPerspectiveTransform(src, dst)
    warped = cv2.warpPerspective(page, m, (W, H), flags=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR)
    alpha = cv2.warpPerspective(np.ones((ph, pw), np.float32), m, (W, H))
    return scene * (1 - alpha[..., None]) + warped * alpha[..., None]


def _room(h: int, w: int, rng: np.random.Generator) -> np.ndarray:
    """A classroom wall around a board."""
    img = np.empty((h, w, 3), np.float32)
    img[:] = rng.choice([(222, 214, 196), (200, 205, 210), (235, 232, 225), (190, 200, 180)])
    return img + _noise(h, w, rng, 30, 6)[..., None]


def _ghost(h: int, w: int, font: str, rng: np.random.Generator, words: str) -> np.ndarray:
    """Faint traces of erased writing."""
    size = int(rng.integers(50, 90))
    mask, mw, mh = text_layer(words, font, Layout(size, int(size * 1.5), size), rng, hand=True)
    mask = cv2.GaussianBlur(mask, (0, 0), 2.5)
    out = np.zeros((h, w), np.float32)
    y, x = int(rng.integers(0, max(1, h - mh))), int(rng.integers(0, max(1, w - mw)))
    hh, ww = min(mh, h - y), min(mw, w - x)
    out[y:y + hh, x:x + ww] = mask[:hh, :ww]
    return out


def _board_text(text: str, font: str, rng: np.random.Generator, size: int) -> tuple[np.ndarray, int, int]:
    layout = Layout(size=size, line_h=int(size * 1.55), margin=int(size * 0.9))
    return text_layer(text, font, layout, rng, hand=True)


def whiteboard_photo(text: str, font: str, rng: np.random.Generator, *, ink: str, far: bool = False) -> np.ndarray:
    """Marker on a whiteboard: glossy reflections of the ceiling lights, erased traces, an angle from a seat."""
    mask, w, h = _board_text(text, font, rng, int(rng.integers(62, 92)))
    mask = cv2.dilate(mask, np.ones((3, 3), np.uint8))  # a marker's stroke is broad
    mask = ink_texture(cv2.GaussianBlur(mask, (0, 0), 0.8), rng, 0.8)
    bw, bh = int(w * rng.uniform(1.15, 1.5)), int(max(h * rng.uniform(1.3, 1.8), w * 0.5))
    board = np.empty((bh, bw, 3), np.float32)
    board[:] = rng.choice([(246, 247, 248), (240, 243, 246), (236, 238, 236)])
    board += _noise(bh, bw, rng, 50, 3)[..., None]
    ghost = _ghost(bh, bw, font, rng, "eski ders notu\nf(x) = 2x + 1") * rng.uniform(0.06, 0.16)
    board = board * (1 - ghost[..., None]) + np.float32((120, 125, 140)) * ghost[..., None]
    y, x = int(rng.uniform(0.05, 0.25) * (bh - h)), int(rng.uniform(0.05, 0.6) * (bw - w))
    colour = np.float32(MARKERS[ink])
    region = board[y:y + h, x:x + w]
    board[y:y + h, x:x + w] = region * (1 - 0.94 * mask[..., None]) + colour * 0.94 * mask[..., None]
    f = max(6, bw // 80)  # aluminium frame
    framed = np.empty((bh + 2 * f, bw + 2 * f, 3), np.float32)
    framed[:] = (178, 180, 184)
    framed[f:-f, f:-f] = board
    out_w = int(rng.choice([1600, 1920, 2000]))
    scene = _room(int(out_w * 0.66), out_w, rng)
    span = (0.25, 0.2, 0.75, 0.7) if far else (0.04, 0.05, 0.96, 0.95)
    photo = _place(scene, framed, rng, 0.1, span)
    photo = lighting(photo, rng, dim=rng.uniform(0.8, 1.05))
    # Ceiling lights mirrored in the glossy surface: bright, soft-edged bands.
    hh, ww = photo.shape[:2]
    yy, xx = np.mgrid[0:hh, 0:ww].astype(np.float32)
    for _ in range(int(rng.integers(1, 3))):
        cx, cy = rng.uniform(0.2, 0.8) * ww, rng.uniform(0.15, 0.6) * hh
        rx, ry = rng.uniform(0.08, 0.2) * ww, rng.uniform(0.04, 0.1) * hh
        spot = np.exp(-(((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2))
        photo = photo + spot[..., None] * rng.uniform(40, 110)
    return sensor(photo, rng, blur=rng.uniform(0.4, 1.3), noise=rng.uniform(2, 6), jpeg=int(rng.integers(70, 90)))


def blackboard_photo(text: str, font: str, rng: np.random.Generator, *, chalk: str) -> np.ndarray:
    """Chalk on a green or black board: grainy strokes, dusty erased smears."""
    mask, w, h = _board_text(text, font, rng, int(rng.integers(62, 92)))
    mask = cv2.dilate(mask, np.ones((2, 2), np.uint8))
    grain = (rng.random(mask.shape) > rng.uniform(0.2, 0.4)).astype(np.float32)
    mask = cv2.GaussianBlur(mask * grain, (0, 0), 0.7) * rng.uniform(0.75, 0.95)
    bw, bh = int(w * rng.uniform(1.15, 1.5)), int(max(h * rng.uniform(1.3, 1.8), w * 0.5))
    board = np.empty((bh, bw, 3), np.float32)
    board[:] = rng.choice([(40, 72, 56), (34, 60, 48), (38, 40, 42)])
    board += _noise(bh, bw, rng, 6, 4)[..., None]
    dust = np.clip(_noise(bh, bw, rng, 60, 0.6), 0, None) * rng.uniform(0.15, 0.35)
    dust += _ghost(bh, bw, font, rng, "dünkü konu\nözet") * rng.uniform(0.15, 0.3)
    board = board * (1 - dust[..., None]) + np.float32((200, 205, 200)) * dust[..., None]
    y, x = int(rng.uniform(0.05, 0.25) * (bh - h)), int(rng.uniform(0.05, 0.6) * (bw - w))
    region = board[y:y + h, x:x + w]
    board[y:y + h, x:x + w] = region * (1 - mask[..., None]) + np.float32(CHALKS[chalk]) * mask[..., None]
    f = max(8, bw // 60)  # wooden frame
    framed = np.empty((bh + 2 * f, bw + 2 * f, 3), np.float32)
    framed[:] = (120, 82, 48)
    framed[f:-f, f:-f] = board
    out_w = int(rng.choice([1600, 1920, 2000]))
    scene = _room(int(out_w * 0.66), out_w, rng)
    photo = _place(scene, framed, rng, 0.1, (0.04, 0.05, 0.96, 0.95))
    photo = lighting(photo, rng, dim=rng.uniform(0.7, 1.0), glare=rng.random() < 0.4)
    return sensor(photo, rng, blur=rng.uniform(0.4, 1.3), noise=rng.uniform(3, 7), jpeg=int(rng.integers(70, 90)))


def _brick(h: int, w: int, rng: np.random.Generator) -> np.ndarray:
    img = np.empty((h, w, 3), np.float32)
    img[:] = (188, 182, 170)  # mortar
    bh, bw = int(rng.integers(38, 60)), int(rng.integers(100, 160))
    base = np.float32(rng.choice([(150, 70, 52), (170, 95, 70), (125, 60, 45), (190, 150, 110)]))
    for r, y in enumerate(range(0, h, bh)):
        off = (bw // 2) * (r % 2)
        for x in range(-off, w, bw):
            c = base + rng.normal(0, 12, 3)
            cv2.rectangle(img, (x + 3, y + 3), (x + bw - 3, y + bh - 3), tuple(float(v) for v in c), -1)
    return img + _noise(h, w, rng, 2, 7)[..., None] + _noise(h, w, rng, 25, 8)[..., None]


def _concrete(h: int, w: int, rng: np.random.Generator) -> np.ndarray:
    img = np.empty((h, w, 3), np.float32)
    img[:] = rng.choice([(165, 165, 160), (190, 186, 178), (140, 145, 150)])
    return img + _noise(h, w, rng, 2, 8)[..., None] + _noise(h, w, rng, 15, 10)[..., None] \
        + _noise(h, w, rng, 80, 12)[..., None]


def _painted(h: int, w: int, rng: np.random.Generator) -> np.ndarray:
    img = np.empty((h, w, 3), np.float32)
    img[:] = rng.choice([(235, 220, 180), (200, 225, 235), (240, 240, 235), (60, 80, 110), (180, 60, 60)])
    return img + _noise(h, w, rng, 3, 5)[..., None] + _noise(h, w, rng, 40, 9)[..., None]


def wall_photo(text: str, font: str, rng: np.random.Generator, *, wall: str) -> np.ndarray:
    """Painted or sprayed letters on brick, concrete or a painted wall, photographed outdoors."""
    size = int(rng.integers(90, 140))
    layout = Layout(size=size, line_h=int(size * 1.35), margin=int(size * 0.8))
    mask, w, h = text_layer(text, font, layout, rng, hand=True)
    W, H = int(w * rng.uniform(1.2, 1.5)), int(h * rng.uniform(1.4, 1.9))
    surface = {"brick": _brick, "concrete": _concrete, "painted": _painted}[wall](H, W, rng)
    lum = surface.mean(axis=2)
    colour = np.float32(SPRAYS[int(rng.integers(len(SPRAYS)))])
    if abs(float(colour.mean()) - float(lum.mean())) < 70:  # keep the paint visible on this wall
        colour = np.float32((20, 20, 22)) if lum.mean() > 128 else np.float32((245, 245, 245))
    soft = cv2.GaussianBlur(mask, (0, 0), rng.uniform(1.0, 2.2))
    halo = cv2.GaussianBlur(mask, (0, 0), 7) * 0.25  # overspray
    paint = np.clip(np.maximum(soft, halo), 0, 1)
    y, x = int(rng.uniform(0.1, 0.9) * (H - h)), int(rng.uniform(0.1, 0.9) * (W - w))
    # Paint on a rough surface: the texture shows through.
    tex = 0.85 + 0.15 * (lum[y:y + h, x:x + w] / 255.0)
    region = surface[y:y + h, x:x + w]
    surface[y:y + h, x:x + w] = region * (1 - paint[..., None]) + colour * tex[..., None] * paint[..., None]
    out_w = int(rng.choice([1600, 2000]))
    scene = _concrete(int(out_w * 0.7), out_w, rng) * 0.8
    photo = _place(scene, surface, rng, 0.12, (0.0, 0.0, 1.0, 1.0))
    photo = lighting(photo, rng, dim=rng.uniform(0.7, 1.1), shadow=rng.random() < 0.3)
    return sensor(photo, rng, blur=rng.uniform(0.3, 1.2), noise=rng.uniform(2, 6), jpeg=int(rng.integers(65, 90)))


SIGN_PLATES = [  # (plate, text, border)
    ((25, 70, 160), (250, 250, 250), (250, 250, 250)),   # street name
    ((20, 110, 60), (250, 250, 250), (250, 250, 250)),   # road direction
    ((110, 65, 35), (250, 245, 230), (250, 245, 230)),   # tourist sign
    ((250, 250, 250), (200, 25, 35), (200, 25, 35)),     # warning
    ((250, 205, 30), (20, 20, 20), (20, 20, 20)),        # caution
    ((20, 120, 70), (250, 250, 250), (20, 120, 70)),     # emergency exit
    ((245, 245, 245), (25, 25, 30), (60, 60, 60)),       # door plate
]


def sign_photo(text: str, font: str, rng: np.random.Generator, *, plate: int) -> np.ndarray:
    """A street, door or warning sign with a border, on a pole or a wall, photographed at an angle."""
    bg, ink, border = SIGN_PLATES[plate]
    size = int(rng.integers(60, 100))
    layout = Layout(size=size, line_h=int(size * 1.3), margin=int(size * 0.7))
    mask, w, h = text_layer(text, font, layout, rng, hand=False)
    page = np.empty((h, w, 3), np.float32)
    page[:] = bg
    page += _noise(h, w, rng, 20, 4)[..., None]
    t = max(6, size // 8)
    cv2.rectangle(page, (t, t), (w - t, h - t), tuple(float(c) for c in border), t // 2 + 2)
    page = page * (1 - mask[..., None]) + np.float32(ink) * mask[..., None]
    out_w = int(rng.choice([1280, 1600, 2000]))
    H = int(out_w * 0.7)
    sky = np.linspace(rng.uniform(150, 210), rng.uniform(200, 240), H, dtype=np.float32)[:, None, None]
    scene = np.repeat(np.repeat(sky, out_w, axis=1), 3, axis=2) * np.float32((0.8, 0.9, 1.0))
    for _ in range(30):  # buildings, trees, cars: blurred shapes
        c = tuple(float(v) for v in rng.integers(30, 220, 3))
        p1 = (int(rng.integers(0, out_w)), int(rng.integers(H // 3, H)))
        p2 = (int(p1[0] + rng.integers(-out_w // 4, out_w // 4)), int(rng.integers(H // 4, H)))
        cv2.rectangle(scene, p1, p2, c, -1)
    scene = cv2.GaussianBlur(scene, (0, 0), rng.uniform(2, 6))
    span = rng.uniform(0.35, 0.85)
    cx = rng.uniform(0.02 + span / 2, 0.98 - span / 2)
    cv2.rectangle(scene, (int(cx * out_w) - 8, int(0.4 * H)), (int(cx * out_w) + 8, H), (120, 120, 125), -1)  # pole
    photo = _place(scene, page, rng, 0.1, (cx - span / 2, 0.05, cx + span / 2, 0.05 + span * 0.85))
    photo = lighting(photo, rng, dim=rng.uniform(0.75, 1.1), glare=rng.random() < 0.3)
    return sensor(photo, rng, blur=rng.uniform(0.3, 1.2), noise=rng.uniform(2, 5), jpeg=int(rng.integers(65, 90)))


# --------------------------------------------------------------------------- #
# Pictures from the internet
# --------------------------------------------------------------------------- #
def _picture(h: int, w: int, rng: np.random.Generator) -> np.ndarray:
    """A stand-in photo: big blurred colour shapes."""
    img = np.empty((h, w, 3), np.float32)
    img[:] = rng.integers(40, 200, 3)
    for _ in range(40):
        c = tuple(float(v) for v in rng.integers(0, 255, 3))
        cv2.circle(img, (int(rng.integers(0, w)), int(rng.integers(0, h))), int(rng.integers(20, w // 3)), c, -1)
    return cv2.GaussianBlur(img, (0, 0), rng.uniform(6, 16))


def _outlined(canvas: Image.Image, xy: tuple[int, int], line: str, font: ImageFont.FreeTypeFont) -> None:
    ImageDraw.Draw(canvas).text(xy, line, font=font, fill=(255, 255, 255), anchor="mm",
                                stroke_width=max(2, font.size // 12), stroke_fill=(0, 0, 0))


def meme_image(top: str, bottom: str, font: str, rng: np.random.Generator) -> np.ndarray:
    """White capitals with a black outline over a picture, as memes are made."""
    w = int(rng.choice([700, 900, 1080]))
    h = int(w * rng.uniform(0.8, 1.1))
    canvas = Image.fromarray(np.clip(_picture(h, w, rng), 0, 255).astype(np.uint8))
    for text, y in ((top, 0.12), (bottom, 0.88)):
        size = int(w * 0.085)
        f = _font(font, size)
        while ImageDraw.Draw(canvas).textlength(text, font=f) > w * 0.94 and size > 20:
            size -= 2
            f = _font(font, size)
        _outlined(canvas, (w // 2, int(h * y)), text, f)
    img = cv2.cvtColor(np.asarray(canvas), cv2.COLOR_RGB2BGR)
    return cv2.imdecode(cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, int(rng.integers(55, 85))])[1],
                        cv2.IMREAD_COLOR)


def slide_image(title: str, bullets: list[str], title_font: str, body_font: str, rng: np.random.Generator,
                *, width: int = 1280) -> np.ndarray:
    """A presentation slide or web graphic, saved small and compressed as images on the web are."""
    h = int(width * 9 / 16)
    bg, ink, accent = [((255, 255, 255), (30, 30, 35), (30, 80, 170)), ((24, 32, 48), (235, 238, 245), (250, 190, 60)),
                       ((245, 240, 230), (40, 35, 30), (180, 60, 40))][int(rng.integers(3))]
    canvas = Image.new("RGB", (width, h), bg)
    d = ImageDraw.Draw(canvas)
    d.text((int(width * 0.06), int(h * 0.12)), title, font=_font(title_font, int(h * 0.09)), fill=accent, anchor="ls")
    body = _font(body_font, int(h * 0.055))
    for i, b in enumerate(bullets):
        y = int(h * (0.3 + i * 0.13))
        d.ellipse((int(width * 0.07), y - int(h * 0.03), int(width * 0.07) + 10, y - int(h * 0.03) + 10), fill=accent)
        d.text((int(width * 0.1), y), b, font=body, fill=ink, anchor="ls")
    img = cv2.cvtColor(np.asarray(canvas), cv2.COLOR_RGB2BGR)
    return cv2.imdecode(cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, int(rng.integers(60, 85))])[1],
                        cv2.IMREAD_COLOR)
