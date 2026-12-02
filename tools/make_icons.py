"""
Draws the Litera icon set: PNGs for the web app and a multi-size .ico for Litera.exe.

    python tools/make_icons.py

The icon: a scan frame (what OCR does) around a serif "L" (Litera) underlined
with a highlighter stroke (the text that was found). Small sizes drop the frame
so they stay legible.
"""

from __future__ import annotations

import pathlib

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "web" / "static" / "icons"
NAVY_TOP, NAVY_BOTTOM = (36, 54, 92), (20, 30, 52)
MARKER = (255, 216, 77)
WHITE = (255, 255, 255)

SERIF_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
    r"C:\Windows\Fonts\georgiab.ttf",
    r"C:\Windows\Fonts\timesbd.ttf",
]


def serif(size: int) -> ImageFont.FreeTypeFont:
    for path in SERIF_CANDIDATES:
        if pathlib.Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def draw_icon(size: int, *, detailed: bool = True, full_bleed: bool = False) -> Image.Image:
    S = 1024
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))

    # Background: rounded square with a soft vertical gradient.
    grad = Image.new("RGBA", (S, S))
    gd = ImageDraw.Draw(grad)
    for y in range(S):
        k = y / (S - 1)
        gd.line([(0, y), (S, y)], fill=tuple(int(a + (b - a) * k) for a, b in zip(NAVY_TOP, NAVY_BOTTOM)) + (255,))
    mask = Image.new("L", (S, S), 0)
    if full_bleed:
        mask.paste(255, (0, 0, S, S))
    else:
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, S - 1, S - 1], radius=int(S * 0.225), fill=255)
    img.paste(grad, (0, 0), mask)

    # Content scale: maskable icons keep everything inside the 80% safe zone.
    scale = (0.78 if full_bleed else 1.0) * (1.0 if detailed else 1.25)
    cx = cy = S / 2

    def sc(v: float) -> float:
        return cx + (v - cx) * scale

    d = ImageDraw.Draw(img)

    # Highlighter stroke, slightly tilted like a real pen mark.
    stroke = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    sd = ImageDraw.Draw(stroke)
    sd.rounded_rectangle([sc(268), sc(610), sc(768), sc(718)], radius=int(26 * scale), fill=MARKER + (255,))
    stroke = stroke.rotate(-3.5, resample=Image.BICUBIC, center=(cx, sc(664)))
    img.alpha_composite(stroke)

    # Serif "L"
    font = serif(int(600 * scale))
    d = ImageDraw.Draw(img)
    d.text((sc(512) + 18 * scale, sc(470)), "L", font=font, fill=WHITE, anchor="mm")

    if detailed:
        # Scan frame corners
        w = int(46 * scale)
        a, b, L = sc(150), sc(874), 150 * scale
        for (x, y, dx, dy) in [(a, a, 1, 1), (b, a, -1, 1), (a, b, 1, -1), (b, b, -1, -1)]:
            d.line([(x, y + dy * L), (x, y), (x + dx * L, y)], fill=WHITE + (235,), width=w, joint="curve")
            for px, py in [(x, y + dy * L), (x + dx * L, y)]:
                d.ellipse([px - w / 2, py - w / 2, px + w / 2, py + w / 2], fill=WHITE + (235,))

    # Re-apply the rounded mask so nothing leaks past the corners.
    out = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    out.paste(img, (0, 0), mask)
    return out.resize((size, size), Image.LANCZOS).filter(ImageFilter.UnsharpMask(radius=0.6, percent=60, threshold=2)) \
        if size <= 48 else out.resize((size, size), Image.LANCZOS)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    draw_icon(64, detailed=False).save(OUT / "icon-64.png")
    draw_icon(192).save(OUT / "icon-192.png")
    draw_icon(512).save(OUT / "icon-512.png")
    draw_icon(512, full_bleed=True).save(OUT / "icon-maskable-512.png")
    draw_icon(180, full_bleed=True).convert("RGB").save(OUT / "apple-touch-icon.png")

    # Windows .ico: detailed art from 48 px up, simplified art below.
    sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    frames = [draw_icon(s, detailed=s >= 48) for s in sizes]
    ico = ROOT / "launcher" / "litera.ico"
    frames[-1].save(ico, format="ICO", sizes=[(s, s) for s in sizes], append_images=frames[:-1], bitmap_format="bmp")
    print("icons written:", OUT, ico)


if __name__ == "__main__":
    main()
