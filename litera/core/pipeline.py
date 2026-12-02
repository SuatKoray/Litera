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
import re
import time
from dataclasses import dataclass

import cv2
import numpy as np

from .documents import load_pages
from .engines import (OcrOutput, detect_orientation, installed_languages, is_installed,
                      lang_for_script, run_tesseract, usable_lang)
from .langid import latin_scores
from .languages import DEFAULT_LANG, display_name
from .preprocess import PreprocessResult, load_image, normalize_size, preprocess

AUTO = "auto"
DEFAULT_MARGIN = 1.02    # another model must beat Turkish+English by 2% to replace it
UNSURE_CONF = 70.0       # below this, OSD's "no script" verdict is double-checked
STRONG_GUESS = 1.5       # language-ID evidence at which a guessed model is trusted
GUESS_TOLERANCE = 0.85   # ...as long as its OCR score is within 15% of the first pass
SHORT_TEXT_WORDS = 40    # short texts are also read as a single block
CJK_SCRIPTS = {"Han", "Japanese", "Katakana", "Hiragana"}
CJK_LANGS = ["jpn", "chi_sim", "chi_tra"]
# Writing systems tried when OSD cannot tell (too little text, connected scripts).
PROBE_SCRIPTS = ["Arabic", "Devanagari", "Cyrillic", "Han", "Japanese", "Hangul", "Greek",
                 "Hebrew", "Thai", "Bengali", "Tamil", "Georgian", "Armenian", "Ethiopic"]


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


def _best(results: list[OcrOutput]) -> OcrOutput:
    return max(results, key=lambda r: r.score)


def _downscale(img: np.ndarray, max_side: int = 1200) -> np.ndarray:
    scale = max_side / max(img.shape[:2])
    return cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA) if scale < 1 else img


def _try_languages(image: np.ndarray, langs: list[str], current: OcrOutput, psm: int,
                   tried: list[OcrOutput], margin: float = 1.0) -> OcrOutput:
    """Re-read one image with other models; keep whichever is most confident."""
    best = current
    for lang in dict.fromkeys(langs):
        if lang == current.lang or not is_installed(lang):
            continue
        r = run_tesseract(image, lang=lang, psm=psm, variant=current.variant)
        tried.append(r)
        if r.score > best.score * (margin if best is current else 1.0):
            best = r
    return best


def _auto_language(candidates: dict[str, np.ndarray], pre: PreprocessResult | None, psm: int,
                   tried: list[OcrOutput]) -> OcrOutput:
    """
    Automatic language choice:
      1. OSD named a script -> read with that script's languages.
      2. Han / Japanese     -> Japanese and both Chinese models compete.
      3. No script, or weak -> probe the common writing systems on a small copy.
      4. Latin              -> guess the language from the first pass, re-read
                               with the top guesses, keep the most confident.
    """
    script = pre.script if pre is not None else None
    first_lang = (lang_for_script(script) if script else None) or usable_lang(DEFAULT_LANG)
    results = [run_tesseract(im, lang=first_lang, psm=psm, variant=name) for name, im in candidates.items()]
    tried.extend(results)
    best = _best(results)
    image = candidates[best.variant]

    if script in CJK_SCRIPTS:
        return _try_languages(image, CJK_LANGS, best, psm, tried)

    if script is None and (best.mean_conf < UNSURE_CONF or len(best.words) < 3):
        small = _downscale(image)
        probes = []
        for name in PROBE_SCRIPTS:
            lang = lang_for_script(name)
            if lang:
                r = run_tesseract(small, lang=lang, psm=psm, variant=best.variant)
                tried.append(r)
                probes.append(r)
        probes = [r for r in probes if len(r.words) >= 2]
        if probes:
            # Mean confidence, not the usual score: a wrong script model turns one
            # word into many one-letter "words", which inflates a count-based score.
            winner = max(probes, key=lambda r: r.mean_conf)
            baseline = run_tesseract(small, lang=best.lang, psm=psm, variant=best.variant)
            if winner.mean_conf > baseline.mean_conf + 10:
                best = _best([best, run_tesseract(image, lang=winner.lang, psm=psm, variant=best.variant)])
                tried.append(best)
                if best.lang in CJK_LANGS:
                    return _try_languages(image, CJK_LANGS, best, psm, tried)
                return best

    if script in (None, "Latin") and best.words:
        best = _refine_latin(candidates, best, psm, tried)
    return best


def _refine_latin(candidates: dict[str, np.ndarray], first: OcrOutput, psm: int,
                  tried: list[OcrOutput]) -> OcrOutput:
    """
    Re-read Latin text with the languages the first pass points to.

    Tesseract is often just as confident in a wrong reading ("Grolse") as in the
    right one ("Größe"), so confidence alone cannot pick the language. A guess
    is accepted when its own output shows clearer evidence of that language
    (its function words and letters) than the first pass showed for Turkish /
    English, and its OCR score stays close. Among accepted guesses the most
    confident reading wins. The top guess is read on every candidate image,
    because the best image for one model is not always the best for another.
    """
    current = first.lang.split("+")
    first_scores = latin_scores(first.text)
    ranked = [lang for lang, _ in first_scores.most_common(3) if lang not in current and is_installed(lang)]
    # The guess has to out-argue the languages already used: Turkish text is full
    # of ö and ü, which alone must not turn it into German.
    baseline = max((first_scores.get(lang, 0.0) for lang in current), default=0.0)
    confirmed: list[OcrOutput] = []
    better: list[OcrOutput] = []
    for i, lang in enumerate(ranked):
        images = candidates.items() if i == 0 else [(first.variant, candidates[first.variant])]
        readings = [run_tesseract(im, lang=lang, psm=psm, variant=name) for name, im in images]
        tried.extend(readings)
        r = _best(readings)
        evidence = latin_scores(r.text).get(lang, 0.0)
        if evidence >= STRONG_GUESS and evidence > baseline + 0.5 and r.score >= first.score * GUESS_TOLERANCE:
            confirmed.append(r)
        elif r.score > first.score * DEFAULT_MARGIN:
            better.append(r)
    if confirmed:
        return _best(confirmed)
    best = _best([first, *better])
    if "script/Latin" in installed_languages() and best is first:
        best = _try_languages(candidates[first.variant], ["script/Latin"], best, psm, tried, margin=DEFAULT_MARGIN)
    return best


def _refine_layout(candidates: dict[str, np.ndarray], best: OcrOutput, psm: int,
                   tried: list[OcrOutput]) -> OcrOutput:
    """Automatic layout sometimes splits short texts oddly; compare with a single block."""
    if psm != 3 or not best.words or len(best.words) > SHORT_TEXT_WORDS:
        return best
    r = run_tesseract(candidates[best.variant], lang=best.lang, psm=6, variant=best.variant)
    tried.append(r)
    return r if r.score > best.score * 1.03 else best


_HANGUL_SYLLABLES = re.compile(r"(?<![\uac00-\ud7a3])[\uac00-\ud7a3](?: [\uac00-\ud7a3](?![\uac00-\ud7a3])){2,}")
_THAI_GAP = re.compile(r"(?<=[\u0e00-\u0e7f]) +(?=[\u0e00-\u0e7f])")
_CJK_GAP = re.compile(r"(?<=[\u3040-\u30ff\u3400-\u9fff\uff00-\uffef]) +(?=[\u3040-\u30ff\u3400-\u9fff\uff00-\uffef])")


def _tidy(text: str, lang: str) -> str:
    """Language-specific clean-up of Tesseract output."""
    if any(code in lang for code in ("jpn", "chi_", "HanS", "HanT", "Japanese")):
        text = _CJK_GAP.sub("", text)  # Chinese and Japanese do not separate words with spaces
    if "kor" in lang or "Hangul" in lang:
        # Tesseract splits Korean words into single syllables ("프 로 그 램");
        # runs of three or more lone syllables are joined back into a word.
        text = _HANGUL_SYLLABLES.sub(lambda m: m.group(0).replace(" ", ""), text)
    if "tha" in lang or "Thai" in lang:
        text = _THAI_GAP.sub("", text)  # Thai is written without spaces between words
    if "ell" in lang or "Greek" in lang:
        text = text.replace("\u00b5", "\u03bc")  # micro sign -> Greek mu
    return text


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

    auto = opts.lang == AUTO
    results: list[OcrOutput] = []
    if auto:
        best = _auto_language(candidates, pre, opts.psm, results)
        best = _refine_layout(candidates, best, opts.psm, results)
    else:
        lang = usable_lang(opts.lang)
        results = [run_tesseract(im, lang=lang, psm=opts.psm, variant=name) for name, im in candidates.items()]
        best = _refine_layout(candidates, _best(results), opts.psm, results)
    best.text = _tidy(best.text, best.lang)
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
