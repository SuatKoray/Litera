"""
Build the labelled benchmark sets used to measure Litera on camera-like images.

    python -m litera.bench.make_sets --out data/bench --fonts path/to/google-fonts \
        --ocrturk path/to/ocrturk

Sets (every image has <name>.txt with the exact text and <name>.json with
the condition, language and writing system):

  docs_tr   real Turkish document pages from the OCRTurk benchmark
            (github.com/metunlp/ocrturk); ground truth is each PDF's own text
            layer. Conditions: scan, phone on a desk, dim, hand shadow, blur.
  hand_tr   Turkish handwriting (14 handwriting fonts with ı ş ğ) on white,
            lined, squared, coloured and kraft paper in 8 ink colours.
  hand_en   the same for English, 19 fonts.
  scene     signs and posters on busy backgrounds; dark and light screens.
  scripts   16 languages in 12 writing systems, printed and photographed.
  lowres    some of the above as a cheap webcam sees them: 640 px wide,
            noisy, heavily compressed.
  real      real photos and scans (optional sources): receipts from ICDAR
            2019 SROIE (github.com/zzzDavid/ICDAR-2019-SROIE), Tesseract's
            test pages (github.com/tesseract-ocr/test) and street signs in
            six languages (github.com/JaidedAI/EasyOCR, examples/).
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import textwrap
import unicodedata

import cv2
import numpy as np

from . import camera
from .texts import ENGLISH, HAND_FONTS_EN, HAND_FONTS_TR, SCRIPT_FONTS, SCRIPTS, SIGNS

SYSTEM_FONT_DIRS = ["/usr/share/fonts", "/usr/local/share/fonts", r"C:\Windows\Fonts"]
SIGN_FONTS = ["DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf", "Montserrat[wght].ttf", "NotoSans[wdth,wght].ttf"]
TR_OK = re.compile(r"^[A-Za-zÇĞİÖŞÜçğıöşüÂâÎîÛû0-9 ,.;:!?'()%\-]+$")


class Fonts:
    def __init__(self, dirs: list[str]):
        self.index: dict[str, str] = {}
        for d in dirs + SYSTEM_FONT_DIRS:
            for root, _, files in os.walk(d):
                for f in files:
                    if f.lower().endswith((".ttf", ".otf", ".ttc")):
                        self.index.setdefault(f, os.path.join(root, f))

    def get(self, names: list[str]) -> list[str]:
        return [self.index[n] for n in names if n in self.index]


def save(folder: pathlib.Path, name: str, img: np.ndarray, text: str, meta: dict) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(folder / f"{name}.jpg"), img, [cv2.IMWRITE_JPEG_QUALITY, 92])
    (folder / f"{name}.txt").write_text(text.strip() + "\n", encoding="utf-8")
    (folder / f"{name}.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")


# --------------------------------------------------------------------------- #
# Turkish text from OCRTurk
# --------------------------------------------------------------------------- #
def _pdf_text(pdf_path: pathlib.Path) -> str:
    import pypdfium2 as pdfium

    page = pdfium.PdfDocument(str(pdf_path))[0]
    text = page.get_textpage().get_text_range()
    text = unicodedata.normalize("NFKC", text).replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    return "\n".join(l.strip() for l in text.split("\n") if l.strip())


def turkish_sentences(ocrturk: pathlib.Path) -> list[str]:
    out = []
    for pdf in sorted(ocrturk.glob("data/*/*.pdf")):
        flat = " ".join(_pdf_text(pdf).split("\n"))
        for s in re.split(r"(?<=[.!?])\s+", flat):
            s = s.strip()
            if 28 <= len(s) <= 90 and TR_OK.match(s) and re.search("[çğıöşüÇĞİÖŞÜ]", s) \
                    and sum(ch.isalpha() for ch in s) > 0.75 * len(s):
                out.append(s)
    return list(dict.fromkeys(out))


def docs_tr(ocrturk: pathlib.Path, out: pathlib.Path, rng: np.random.Generator, count: int) -> None:
    import pypdfium2 as pdfium

    pages = []
    for pdf in sorted(ocrturk.glob("data/*/*.pdf")):
        text = _pdf_text(pdf)
        words = text.split()
        letters = sum(ch.isalpha() for ch in text)
        if len(words) >= 120 and letters > 0.7 * len(text.replace(" ", "")) and re.search("[ğışİ]", text):
            pages.append((pdf, text))
    rng.shuffle(pages)
    conditions = ["scan", "desk", "dim", "shadow", "blur"]
    for i, (pdf, text) in enumerate(pages[:count]):
        bitmap = pdfium.PdfDocument(str(pdf))[0].render(scale=2.2).to_numpy()[..., :3]
        cond = conditions[i % len(conditions)]
        img = camera.document_photo(bitmap, rng, cond)
        save(out / "docs_tr", f"{pdf.stem}_{cond}", img, text,
             {"set": "docs_tr", "condition": cond, "lang": "tur", "script": "Latin", "source": f"OCRTurk {pdf.stem}"})


# --------------------------------------------------------------------------- #
# Handwriting, scenes, scripts
# --------------------------------------------------------------------------- #
def _paragraph(sentences: list[str], rng: np.random.Generator, width: int, lines: int) -> str:
    picked = [sentences[int(j)] for j in rng.choice(len(sentences), size=3, replace=False)]
    wrapped = textwrap.wrap(" ".join(picked), width=width, break_long_words=False)
    return "\n".join(wrapped[:lines])


def handwriting(name: str, sentences: list[str], fonts: list[str], out: pathlib.Path,
                rng: np.random.Generator, count: int, lang: str) -> None:
    conditions = ["normal", "normal", "dim", "shadow", "blur", "harsh"]
    inks = list(camera.INKS)
    for i in range(count):
        font = fonts[i % len(fonts)]
        paper = camera.PAPERS[int(rng.integers(len(camera.PAPERS)))]
        ink = inks[int(rng.integers(len(inks)))]
        if paper == "kraft" and ink in ("pencil", "brown"):
            ink = "black"
        cond = conditions[i % len(conditions)]
        text = _paragraph(sentences, rng, width=int(rng.integers(24, 36)), lines=int(rng.integers(2, 5)))
        img = camera.handwritten_photo(text, font, rng, paper_kind=paper, ink=ink,
                                       size=int(rng.integers(40, 60)), condition=cond)
        save(out / name, f"{i:03d}_{pathlib.Path(font).stem.split('[')[0]}_{paper}_{ink}_{cond}", img, text,
             {"set": name, "condition": cond, "paper": paper, "ink": ink, "font": pathlib.Path(font).name,
              "lang": lang, "script": "Latin"})


def scenes(tr: list[str], fonts: list[str], body_fonts: list[str], out: pathlib.Path,
           rng: np.random.Generator, count: int) -> None:
    for i in range(count):
        english = i % 3 == 2
        src = ENGLISH if english else tr
        text = "\n".join(textwrap.wrap(src[int(rng.integers(len(src)))], width=int(rng.integers(16, 26)))[:3])
        if i % 4 == 3:
            dark = bool(i % 8 == 3)
            img = camera.screen_photo(text, body_fonts[i % len(body_fonts)], rng, dark=dark)
            cond = "screen_dark" if dark else "screen_light"
        else:
            style = i % len(camera.SIGN_STYLES)
            img = camera.scene_photo(text, fonts[i % len(fonts)], rng, style=style)
            cond = f"sign_{style}"
        save(out / "scene", f"{i:03d}_{cond}", img, text,
             {"set": "scene", "condition": cond, "lang": "eng" if english else "tur", "script": "Latin"})


def scripts(font_index: Fonts, out: pathlib.Path, rng: np.random.Generator) -> None:
    for code, script, rtl, text in SCRIPTS:
        for k, font in enumerate(font_index.get(SCRIPT_FONTS[script])[:2]):
            cond = "normal" if k == 0 else "dim"
            img = camera.printed_photo(text, font, rng, size=int(rng.integers(34, 46)), rtl=rtl, condition=cond)
            save(out / "scripts", f"{code}_{k}", img, text,
                 {"set": "scripts", "condition": cond, "lang": code, "script": script, "font": pathlib.Path(font).name})


def lowres(out: pathlib.Path, rng: np.random.Generator) -> None:
    """Derived set: VGA webcam quality (640 px, sensor noise, JPEG 45-60)."""
    picks = [("hand_tr", 16), ("hand_en", 8), ("scene", 8), ("scripts", 8)]
    for name, count in picks:
        for img_path in sorted((out / name).glob("*.jpg"))[:count]:
            img = cv2.imread(str(img_path))
            scale = 640 / max(img.shape[:2])
            small = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA).astype(np.float32)
            small += rng.normal(0, 4, small.shape).astype(np.float32)
            ok, enc = cv2.imencode(".jpg", np.clip(small, 0, 255).astype(np.uint8),
                                   [cv2.IMWRITE_JPEG_QUALITY, int(rng.integers(45, 61))])
            meta = json.loads(img_path.with_suffix(".json").read_text(encoding="utf-8"))
            meta.update(set="lowres", condition=f"vga_{name}")
            save(out / "lowres", f"{name}_{img_path.stem[:40]}", cv2.imdecode(enc, cv2.IMREAD_COLOR),
                 img_path.with_suffix(".txt").read_text(encoding="utf-8"), meta)


def real(out: pathlib.Path, sroie: pathlib.Path | None, tess: pathlib.Path | None,
         easyocr: pathlib.Path | None, receipts: int = 30) -> None:
    """Real images with known text, from the checkouts given."""
    def copy(name: str, src: pathlib.Path, text: str, meta: dict) -> None:
        save(out / "real", name, cv2.imread(str(src)), text, {"set": "real", **meta})

    if sroie:
        for img in sorted((sroie / "data" / "img").glob("*.jpg"))[:receipts]:
            rows = (sroie / "data" / "box" / f"{img.stem}.csv").read_text(encoding="utf-8", errors="ignore")
            lines = [r.split(",", 8)[8].strip() for r in rows.splitlines() if len(r.split(",", 8)) == 9]
            copy(f"receipt_{img.stem}", img, "\n".join(l for l in lines if l),
                 {"condition": "receipt", "lang": "eng", "script": "Latin", "source": f"SROIE {img.stem}"})
    if tess:
        t = tess / "testing"
        copy("book_eurotext", t / "eurotext.tif", (t / "eurotext.txt").read_text(encoding="utf-8"),
             {"condition": "book", "script": "Latin", "source": "tesseract-ocr/test eurotext"})
        copy("book_phototest", t / "phototest.tif", (t / "phototest.gold.txt").read_text(encoding="utf-8"),
             {"condition": "book", "lang": "eng", "script": "Latin", "source": "tesseract-ocr/test phototest"})
    if easyocr:
        for f, (lang, script, text) in SIGNS.items():
            meta = {"condition": "sign", "source": f"EasyOCR examples/{f}"}
            meta.update({k: v for k, v in (("lang", lang), ("script", script)) if v})
            copy(f"sign_{pathlib.Path(f).stem}", easyocr / "examples" / f, text, meta)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=pathlib.Path, default=pathlib.Path("data/bench"))
    ap.add_argument("--fonts", action="append", default=[], help="folder with font files (repeatable)")
    ap.add_argument("--ocrturk", type=pathlib.Path, required=True, help="checkout of github.com/metunlp/ocrturk")
    ap.add_argument("--sroie", type=pathlib.Path, help="checkout of github.com/zzzDavid/ICDAR-2019-SROIE")
    ap.add_argument("--tesseract-test", type=pathlib.Path, help="checkout of github.com/tesseract-ocr/test")
    ap.add_argument("--easyocr", type=pathlib.Path, help="checkout of github.com/JaidedAI/EasyOCR")
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--docs", type=int, default=30)
    ap.add_argument("--hand", type=int, default=48)
    args = ap.parse_args()

    rng = np.random.default_rng(args.seed)
    fonts = Fonts(args.fonts)
    tr = turkish_sentences(args.ocrturk)
    print(f"{len(tr)} Turkish sentences from OCRTurk")
    docs_tr(args.ocrturk, args.out, rng, args.docs)
    handwriting("hand_tr", tr, fonts.get(HAND_FONTS_TR), args.out, rng, args.hand, "tur")
    handwriting("hand_en", ENGLISH, fonts.get(HAND_FONTS_EN), args.out, rng, args.hand // 2, "eng")
    scenes(tr, fonts.get(SIGN_FONTS), fonts.get(["NotoSans[wdth,wght].ttf", "DejaVuSans.ttf"]), args.out, rng, 32)
    scripts(fonts, args.out, rng)
    lowres(args.out, rng)
    real(args.out, args.sroie, args.tesseract_test, args.easyocr)
    for d in sorted(p for p in args.out.iterdir() if p.is_dir()):
        print(f"{d.name:10} {len(list(d.glob('*.jpg')))} images")


if __name__ == "__main__":
    main()
