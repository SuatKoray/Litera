"""
End-to-end OCR pipeline.

    upload ─► pages (image or PDF) ─► preprocessing ─► orientation + script (OSD)
           ─► language choice ─► Tesseract on 3 candidate images ─► best result

Candidate images: cleaned grayscale, binarised, and a "light" version with
only geometric fixes. Each has failure modes the others do not, so reading
all three and keeping the most confident result is more robust than any one.
"""

from __future__ import annotations

import base64
import time
from dataclasses import dataclass

import cv2
import numpy as np

from .documents import load_pages
from .engines import (OcrOutput, detect_orientation, is_installed, lang_for_script,
                      run_tesseract, usable_lang)
from .languages import DEFAULT_LANG, display_name
from .preprocess import PreprocessResult, load_image, normalize_size, preprocess

AUTO = "auto"
LATIN_MARGIN = 1.02  # the Latin script model must beat the language model by 2% to win


@dataclass
class OcrOptions:
    lang: str = AUTO
    preprocess: bool = True        # False: read the photo as-is (for comparison)
    detect_document: bool = True
    psm: int = 3                   # 3 auto layout, 4 columns, 6 block, 7 line, 11 sparse
    include_images: bool = True    # step images and view image in the response


def encode_image(img: np.ndarray, max_side: int = 1000, quality: int = 82) -> str:
    """Downscaled JPEG data URL for the interface."""
    h, w = img.shape[:2]
    scale = min(1.0, max_side / max(h, w))
    if scale < 1:
        img = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise RuntimeError("image encode failed")
    return "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode()


def conf_color(conf: float) -> tuple[int, int, int]:
    """BGR colour by confidence: green (high), amber, red (low)."""
    if conf >= 80:
        return (60, 170, 40)
    if conf >= 55:
        return (0, 180, 230)
    return (50, 50, 220)


def draw_boxes(base: np.ndarray, result: OcrOutput) -> np.ndarray:
    canvas = cv2.cvtColor(base, cv2.COLOR_GRAY2BGR) if base.ndim == 2 else base.copy()
    overlay = canvas.copy()
    thickness = max(1, round(max(canvas.shape[:2]) / 800))
    for w in result.words:
        color = conf_color(w.conf)
        cv2.rectangle(overlay, (w.x, w.y), (w.x + w.w, w.y + w.h), color, -1)
        cv2.rectangle(canvas, (w.x, w.y), (w.x + w.w, w.y + w.h), color, thickness)
    return cv2.addWeighted(overlay, 0.18, canvas, 0.82, 0)


def _choose_lang(requested: str, pre: PreprocessResult | None) -> tuple[str, bool]:
    """Return (language spec, was it auto-detected)."""
    if requested != AUTO:
        return usable_lang(requested), False
    if pre is not None and pre.script:
        lang = lang_for_script(pre.script)
        if lang:
            return lang, True
    return usable_lang(DEFAULT_LANG), True


def read_page(img: np.ndarray, opts: OcrOptions) -> dict:
    """OCR one page image. Returns a JSON-ready dict."""
    t0 = time.perf_counter()
    pre: PreprocessResult | None = None
    if opts.preprocess:
        pre = preprocess(img, detect_document=opts.detect_document,
                         orientation=detect_orientation if opts.lang == AUTO or opts.psm != 7 else None)
        candidates = {"gray": pre.gray, "binary": pre.binary, "light": pre.light}
    else:
        candidates = {"raw": cv2.cvtColor(normalize_size(img), cv2.COLOR_BGR2GRAY)}
    t_pre = time.perf_counter()

    lang, auto = _choose_lang(opts.lang, pre)
    results = [run_tesseract(im, lang=lang, psm=opts.psm, variant=name) for name, im in candidates.items()]
    best = max(results, key=lambda r: r.score)

    # Auto mode on Latin text: Turkish+English dictionaries miss letters such as
    # German ß or French œ. The Latin script model knows every Latin-alphabet
    # language, so it is tried too; Turkish+English keeps ties.
    if auto and lang != "script/Latin" and (pre is None or pre.script in (None, "Latin")) \
            and is_installed("script/Latin"):
        alt = run_tesseract(candidates[best.variant], lang="script/Latin", psm=opts.psm, variant=best.variant)
        results.append(alt)
        if alt.score > best.score * LATIN_MARGIN:
            best = alt
    t_ocr = time.perf_counter()

    page = {
        "text": best.text,
        "language": best.lang,
        "language_name": {"tr": display_name(best.lang, "tr"), "en": display_name(best.lang, "en")},
        "auto_language": auto,
        "variant": best.variant,
        "mean_confidence": best.mean_conf,
        "word_count": len(best.words),
        "words": [w.to_dict() for w in best.words],
        "candidates": [
            {"variant": r.variant, "language": r.lang, "mean_confidence": r.mean_conf,
             "word_count": len(r.words), "score": round(r.score, 1)}
            for r in results
        ],
        "image_size": {"width": int(candidates[best.variant].shape[1]), "height": int(candidates[best.variant].shape[0])},
        "timings_ms": {
            "preprocess": round((t_pre - t0) * 1000),
            "ocr": round((t_ocr - t_pre) * 1000),
            "total": round((time.perf_counter() - t0) * 1000),
        },
    }
    if pre is not None:
        page["preprocess"] = {
            "skew_angle": pre.skew_angle,
            "rotation": pre.rotation,
            "script": pre.script,
            "document_found": pre.document_found,
            "inverted": pre.inverted,
            "noise_sigma": pre.noise_sigma,
        }
    if opts.include_images:
        page["view_image"] = encode_image(candidates[best.variant], max_side=1600)
        page["steps"] = [] if pre is None else [
            {"key": s.key, "ms": round(s.ms), "params": s.params, "image": encode_image(s.image)}
            for s in pre.steps
        ]
    return page


def run_document(data: bytes, options: OcrOptions | None = None) -> dict:
    """OCR an uploaded image or PDF (all pages)."""
    opts = options or OcrOptions()
    t0 = time.perf_counter()
    pages_img = load_pages(data)
    pages = []
    for i, img in enumerate(pages_img):
        page = read_page(img, opts)
        if i > 0:
            page.pop("steps", None)  # step images are kept for the first page only
        page["page"] = i + 1
        pages.append(page)

    words = sum(p["word_count"] for p in pages)
    mean = (sum(p["mean_confidence"] * p["word_count"] for p in pages) / words) if words else 0.0
    if len(pages) == 1:
        text = pages[0]["text"]
    else:
        text = "\n\n".join(f"— {p['page']} —\n\n{p['text']}" if p["text"] else f"— {p['page']} —" for p in pages)
    return {
        "text": text,
        "page_count": len(pages),
        "word_count": words,
        "mean_confidence": round(mean, 1),
        "language": pages[0]["language"],
        "language_name": pages[0]["language_name"],
        "auto_language": pages[0]["auto_language"],
        "timings_ms": {"total": round((time.perf_counter() - t0) * 1000)},
        "pages": pages,
    }


def run_ocr(image: bytes | np.ndarray, options: OcrOptions | None = None) -> dict:
    """Single image convenience wrapper (used by tests and the benchmark)."""
    img = load_image(image) if isinstance(image, (bytes, bytearray)) else image
    return read_page(img, options or OcrOptions())
