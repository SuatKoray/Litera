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
from .engines import (OcrOutput, Word, detect_orientation, installed_languages, is_installed,
                      lang_for_script, run_tesseract, usable_lang)
from .langid import latin_scores
from . import neural, turkish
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


ENGINES = ("auto", "classic", "neural")
NEURAL_SKIP_CONF = 90.0  # Tesseract this confident on printed text: no need for the neural engine
NEURAL_MARGIN = 2.0      # otherwise the more confident engine wins; ties go to Tesseract


@dataclass
class OcrOptions:
    lang: str = AUTO
    preprocess: bool = True        # False: read the photo as-is (for comparison)
    detect_document: bool = True
    psm: int = 3                   # 3 auto layout, 4 columns, 6 block, 7 line, 11 sparse
    include_images: bool = True    # step images and view image in the response
    engine: str = "auto"           # auto: both engines, best wins; classic: Tesseract; neural: PP-OCR
    live: bool = False             # camera frames: fast path, coordinates stay in the frame
    script_hint: str | None = None # live mode: writing system seen in the previous frame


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


def _choose_engine(classic: OcrOutput | None, neural_out: OcrOutput | None) -> OcrOutput:
    """
    Pick between Tesseract and the neural engine.

    Tesseract with language dictionaries is the most accurate on printed text,
    so it is kept whenever it is confident. Handwriting, webcam frames and signs
    give Tesseract low confidence or few words; then the neural reading wins if
    it is clearly more confident or found clearly more text.
    """
    if neural_out is None or not neural_out.words:
        return classic
    if classic is None or not classic.words:
        return neural_out
    if classic.mean_conf >= NEURAL_SKIP_CONF and len(classic.words) >= 3:
        return classic
    # Measured on Windows with handwriting-style and printed fonts: whenever
    # Tesseract was below 90, the more confident engine was also the more
    # accurate one (Tesseract misreads handwriting as Hebrew, Fraktur, ...
    # with low confidence; the neural engine is confident when it is right).
    if neural_out.mean_conf >= classic.mean_conf + NEURAL_MARGIN:
        return neural_out
    return classic


_PUNCT_ONLY = re.compile(r"^[\W_]+$", re.UNICODE)


def _confident_only(result: OcrOutput, min_conf: float = 55) -> OcrOutput:
    """
    Camera frames contain paper edges, ruled lines and background clutter that
    Tesseract reads as fragments ("———", "ESS"). Keep words that are confident,
    and drop short or punctuation-only fragments unless they are very confident.
    """
    kept = [w for w in result.words
            if w.conf >= min_conf and not _PUNCT_ONLY.match(w.text) and (len(w.text) > 2 or w.conf >= 80)]
    lines: dict[str, list[str]] = {}
    for w in kept:
        lines.setdefault(w.line_id, []).append(w.text)
    mean = float(np.mean([w.conf for w in kept])) if kept else 0.0
    return OcrOutput(result.engine, result.variant, result.lang, "\n".join(" ".join(t) for t in lines.values()),
                     kept, round(mean, 1))


_FOLD = str.maketrans("ıİşŞğĞçÇöÖüÜâÂîÎûÛ", "iIsSgGcCoOuUaAiIuU")
_EDGE_PUNCT = re.compile(r"^[\W_]+|[\W_]+$", re.UNICODE)
MAX_RESTORE_LINES = 40


def _fold(word: str) -> str:
    """Compare words ignoring Turkish/accented letters, case and surrounding punctuation."""
    return _EDGE_PUNCT.sub("", word).translate(_FOLD).casefold()


def _restore_letters(neural_out: OcrOutput, image: np.ndarray, psm_lang: str | None = None) -> OcrOutput:
    """
    Put back letters the neural recogniser does not know.

    The neural model reads handwriting far better than Tesseract, but its
    character set lacks letters such as ı, ş and ğ ("Yarin" instead of
    "Yarın"). Each line it found is cropped and also read by Tesseract with
    the language's dictionary. Where both readings are the same word apart
    from those letters, Tesseract's spelling is used; everything else keeps
    the neural reading.
    """
    gray = image if image.ndim == 2 else cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    lang = psm_lang
    if lang is None:
        scores = latin_scores(neural_out.text)
        top = scores.most_common(1)
        lang = top[0][0] if top and top[0][1] >= STRONG_GUESS and is_installed(top[0][0]) else usable_lang(DEFAULT_LANG)
    h_img, w_img = gray.shape[:2]
    changed = False
    new_words: list[Word] = []
    for w in neural_out.words[:MAX_RESTORE_LINES]:
        pad = max(4, w.h // 4)
        crop = gray[max(0, w.y - pad):min(h_img, w.y + w.h + pad), max(0, w.x - pad):min(w_img, w.x + w.w + pad)]
        if crop.size == 0:
            new_words.append(w)
            continue
        if crop.shape[0] < 48:
            crop = cv2.resize(crop, None, fx=48 / crop.shape[0], fy=48 / crop.shape[0], interpolation=cv2.INTER_CUBIC)
        tess_tokens = run_tesseract(crop, lang=lang, psm=7).text.split()
        pool = {}
        for tok in tess_tokens:
            pool.setdefault(_fold(tok), []).append(tok)
        out_tokens = []
        for tok in w.text.split():
            key = _fold(tok)
            match = pool.get(key)
            if key and match:
                core = _EDGE_PUNCT.sub("", match.pop(0))
                restored = tok.replace(_EDGE_PUNCT.sub("", tok), core, 1) if core else tok
                changed |= restored != tok
                out_tokens.append(restored)
            else:
                out_tokens.append(tok)
        new_words.append(Word(" ".join(out_tokens), w.conf, w.x, w.y, w.w, w.h, w.line_id))
    new_words += neural_out.words[MAX_RESTORE_LINES:]
    if not changed:
        return neural_out
    lines: dict[str, list[str]] = {}
    for w in new_words:
        lines.setdefault(w.line_id, []).append(w.text)
    text = "\n".join(" ".join(t) for t in lines.values())
    return OcrOutput(neural_out.engine, neural_out.variant, neural_out.lang, text, new_words, neural_out.mean_conf)


def _looks_turkish(text: str, lang_hint: str | None) -> bool:
    """Is this (possibly unaccented) Latin text Turkish? Decides whether letters are restored."""
    if lang_hint and "tur" not in lang_hint.split("+") and lang_hint not in (AUTO, DEFAULT_LANG):
        return False
    scores = latin_scores(text)
    if not scores:
        return True  # no evidence either way: Litera's default language
    top, value = scores.most_common(1)[0]
    return top in ("tur", "aze") or scores.get("tur", 0.0) >= 0.8 * value


def _turkish_letters(result: OcrOutput, lang_hint: str | None) -> OcrOutput:
    """Apply the Turkish letter restorer to a neural reading of Turkish text."""
    if result.engine != "neural" or not turkish.available() or not _looks_turkish(result.text, lang_hint):
        return result
    words = [Word(turkish.restore(w.text), w.conf, w.x, w.y, w.w, w.h, w.line_id) for w in result.words]
    text = turkish.restore(result.text)
    if text == result.text:
        return result
    return OcrOutput(result.engine, result.variant, result.lang, text, words, result.mean_conf)


def read_live(img: np.ndarray, opts: OcrOptions) -> dict:
    """
    Fast path for camera frames (several per second are requested).

    No perspective warp, rotation or deskew, so word boxes stay exactly where
    the text is in the video frame and the interface can draw them live. The
    neural engine (fast and good with handwriting) reads first; Tesseract is
    used when the neural engine is unavailable or unsure.
    """
    t0 = time.perf_counter()
    pre = preprocess(img, detect_document=False, do_denoise=False, orientation=None, deskew=False)
    script = opts.script_hint
    # The neural models were trained on natural colour photos; dark-mode frames are
    # given to them inverted. Both images share the coordinates of `pre.gray`.
    candidate = pre.light if pre.inverted or img.ndim == 2 else normalize_size(img)
    best = None
    if opts.engine in ("auto", "neural"):
        hint = None if opts.lang == AUTO else usable_lang(opts.lang)
        best = neural.run_neural(candidate, script=script, variant="frame", lang_hint=hint, max_models=1)
    if opts.engine == "classic" or best is None or best.mean_conf < 75:
        lang = usable_lang(opts.lang) if opts.lang != AUTO else (
            (lang_for_script(script) if script else None) or usable_lang(DEFAULT_LANG))
        classic = _confident_only(run_tesseract(pre.binary, lang=lang, psm=opts.psm, variant="frame"))
        best = classic if opts.engine == "classic" else _choose_engine(classic, best)
    if best is not None and best.engine == "neural":
        best = _turkish_letters(_confident_only(best, min_conf=50), None if opts.lang == AUTO else opts.lang)
    text = _tidy(best.text, best.lang) if best else ""
    return {
        "text": text,
        "language": best.lang if best else "",
        "engine": best.engine if best else "",
        "mean_confidence": best.mean_conf if best else 0.0,
        "word_count": len(best.words) if best else 0,
        "words": [w.to_dict() for w in best.words] if best else [],
        "image_size": {"width": int(pre.gray.shape[1]), "height": int(pre.gray.shape[0])},
        "timings_ms": {"total": round((time.perf_counter() - t0) * 1000)},
    }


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
    best: OcrOutput | None = None
    if opts.engine != "neural":
        if auto:
            best = _auto_language(candidates, pre, opts.psm, results)
            best = _refine_layout(candidates, best, opts.psm, results)
        else:
            lang = usable_lang(opts.lang)
            results = [run_tesseract(im, lang=lang, psm=opts.psm, variant=name) for name, im in candidates.items()]
            best = _refine_layout(candidates, _best(results), opts.psm, results)
    if opts.engine != "classic" and neural.available():
        weak = best is None or best.mean_conf < NEURAL_SKIP_CONF or len(best.words) < 3
        if opts.engine == "neural" or weak:
            image = candidates.get("light", next(iter(candidates.values())))
            hint = best.lang if best is not None and not best.lang.startswith("script/") else (
                None if opts.lang == AUTO else usable_lang(opts.lang))
            n = neural.run_neural(image, script=pre.script if pre else None, lang_hint=hint,
                                  variant="light" if "light" in candidates else next(iter(candidates)))
            if n is not None:
                results.append(n)
                best = n if opts.engine == "neural" else _choose_engine(best, n)
                if best is n:
                    explicit = None if opts.lang == AUTO else usable_lang(opts.lang)
                    best = _restore_letters(n, image, explicit)
                    best = _turkish_letters(best, explicit)
    if best is None:  # neural-only request without the neural engine installed
        best = _best([run_tesseract(im, lang=usable_lang(DEFAULT_LANG), psm=opts.psm, variant=name)
                      for name, im in candidates.items()])
    best.text = _tidy(best.text, best.lang)
    t_ocr = time.perf_counter()

    page = {
        "text": best.text,
        "engine": best.engine,
        "language": best.lang,
        "language_name": {"tr": display_name(best.lang, "tr"), "en": display_name(best.lang, "en")},
        "auto_language": auto,
        "variant": best.variant,
        "mean_confidence": best.mean_conf,
        "word_count": len(best.words),
        "words": [w.to_dict() for w in best.words],
        "candidates": [
            {"engine": r.engine, "variant": r.variant, "language": r.lang, "mean_confidence": r.mean_conf,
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
