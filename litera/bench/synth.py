"""
Synthetic test image generator.

Renders text with known ground truth and applies real-world degradations:
shadow, low light, skew, sensor noise, blur, dark-mode screens. Used to
measure accuracy under controlled conditions, next to real photos.
"""

from __future__ import annotations

import os

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

SAMPLE_TEXT = (
    "Görüntü işleme dersi için hazırlanan bu proje,\n"
    "fotoğraflardaki yazıları dijital metne çevirir.\n"
    "Çağdaş ışık koşullarında ğüşıöç harfleri doğru okunmalı.\n"
    "Telefon kamerasıyla çekilen belgeler 2026 yılında test edildi."
)

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    r"C:\Windows\Fonts\arial.ttf",
    r"C:\Windows\Fonts\times.ttf",
    r"C:\Windows\Fonts\calibri.ttf",
]


def available_fonts() -> list[str]:
    return [f for f in FONT_CANDIDATES if os.path.exists(f)]


def render_text(text: str = SAMPLE_TEXT, font_path: str | None = None, size: int = 34) -> np.ndarray:
    font_path = font_path or available_fonts()[0]
    font = ImageFont.truetype(font_path, size)
    lines = text.split("\n")
    dummy = ImageDraw.Draw(Image.new("L", (10, 10)))
    width = max(int(dummy.textlength(l, font=font)) for l in lines) + 120
    line_h = int(size * 1.6)
    height = line_h * len(lines) + 120
    img = Image.new("L", (width, height), 255)
    draw = ImageDraw.Draw(img)
    for i, line in enumerate(lines):
        draw.text((60, 60 + i * line_h), line, font=font, fill=0)
    return cv2.cvtColor(np.array(img), cv2.COLOR_GRAY2BGR)


# --- Degradations ------------------------------------------------------------ #
def add_shadow(img: np.ndarray, strength: float = 0.75) -> np.ndarray:
    """Shadow darkening from top-left to bottom-right (one-sided light)."""
    h, w = img.shape[:2]
    xx, yy = np.meshgrid(np.linspace(0, 1, w), np.linspace(0, 1, h))
    mask = 1 - strength * np.clip((xx + yy) / 2, 0, 1) ** 1.2
    return np.clip(img.astype(np.float32) * mask[..., None], 0, 255).astype(np.uint8)


def low_light(img: np.ndarray) -> np.ndarray:
    """Dim room: low brightness, low contrast, sensor noise."""
    dark = img.astype(np.float32) * 0.35 + 25
    return add_noise(np.clip(dark, 0, 255).astype(np.uint8), 10)


def add_noise(img: np.ndarray, sigma: float = 18) -> np.ndarray:
    rng = np.random.default_rng(42)
    noisy = img.astype(np.float32) + rng.normal(0, sigma, img.shape)
    return np.clip(noisy, 0, 255).astype(np.uint8)


def rotate_img(img: np.ndarray, angle: float = 7) -> np.ndarray:
    h, w = img.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    return cv2.warpAffine(img, m, (w, h), borderValue=(255, 255, 255))


def blur(img: np.ndarray) -> np.ndarray:
    return cv2.GaussianBlur(img, (5, 5), 1.4)


def dark_mode(img: np.ndarray) -> np.ndarray:
    """Dark-mode screen: light text on a dark background."""
    return (255 - img) // 2 + 20 + (255 - img) // 3


def scenarios(base: np.ndarray) -> dict[str, np.ndarray]:
    return {
        "clean": base,
        "shadow": add_shadow(base),
        "low_light": low_light(base),
        "skewed_7deg": rotate_img(base, 7),
        "noise": add_noise(base),
        "blur": blur(base),
        "dark_mode": dark_mode(base),
        "upside_down": cv2.rotate(base, cv2.ROTATE_180),
        "sideways": cv2.rotate(base, cv2.ROTATE_90_CLOCKWISE),
        "everything": add_noise(add_shadow(rotate_img(base, -5), 0.6), 12),
    }
