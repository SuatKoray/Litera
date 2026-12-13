"""
Neural OCR engine: PaddleOCR's PP-OCR models run with ONNX Runtime.

Tesseract was designed for printed pages. Handwriting, text photographed by a
webcam, signs and labels are read far better by a neural pipeline: a DBNet
text detector that finds text regions anywhere in a photo, and an SVTR
recogniser trained on printed and handwritten lines. Litera runs both engines
and keeps the better reading (see pipeline.py).

The reading itself is ppocr.py, the same algorithm as the phone app's engine
(web/static/local/engine.js), so a photo reads alike on both. Models:
  * PP-OCRv6 detector and multilingual recogniser (~18,700 characters: Latin
    alphabets with all Turkish letters, Chinese, Japanese).
  * PP-OCRv5 single-alphabet recognisers for the lines the multilingual one
    cannot read: Cyrillic, Arabic, Korean, Thai, Greek, Devanagari, Tamil,
    Telugu.

The ONNX files are the ones RapidOCR downloads (once, during setup); RapidOCR
itself is only used to fetch them. LITERA_NEURAL_MODELS can point to a folder
holding them instead. Without the models Litera simply uses Tesseract.
"""

from __future__ import annotations

import functools
import logging
import os
import pathlib
import threading
import time
from dataclasses import dataclass

import cv2
import numpy as np

from . import ppocr, scripts
from .engines import OcrOutput, Word

log = logging.getLogger("litera.neural")


@dataclass(frozen=True)
class Model:
    """One recogniser: the language code RapidOCR routes on, its generation and size."""

    lang: str
    version: str = "PPOCRV6"
    size: str | None = None   # "small" / "medium" for v6, None = library default
    label: str = ""

    @property
    def name(self) -> str:
        return self.label or self.lang


MULTI_SMALL = Model("tr", "PPOCRV6", "small", "multi")
MULTI_MEDIUM = Model("tr", "PPOCRV6", "medium", "multi")
MULTI = (MULTI_SMALL, MULTI_MEDIUM)

# Writing system (from Tesseract OSD) -> dedicated models tried before the multilingual one.
SCRIPT_MODELS: dict[str, list[Model]] = {
    "Cyrillic": [Model("cyrillic", "PPOCRV5", "mobile")],
    "Arabic": [Model("arabic", "PPOCRV5", "mobile")],
    "Hangul": [Model("korean", "PPOCRV5", "mobile")],
    "Korean": [Model("korean", "PPOCRV5", "mobile")],
    "Thai": [Model("th", "PPOCRV5", "mobile")],
    "Greek": [Model("el", "PPOCRV5", "mobile")],
    "Devanagari": [Model("devanagari", "PPOCRV5", "mobile")],
    "Tamil": [Model("ta", "PPOCRV5", "mobile")],
    "Telugu": [Model("te", "PPOCRV5", "mobile")],
}
# The writing system each dedicated model writes (litera.core.scripts names).
_MODEL_SCRIPT = {"cyrillic": "Cyrillic", "eslav": "Cyrillic", "arabic": "Arabic", "korean": "Hangul", "th": "Thai",
                 "el": "Greek", "devanagari": "Devanagari", "ta": "Tamil", "te": "Telugu"}
# Scripts the multilingual model reads itself (no dedicated model needed).
MULTI_SCRIPTS = {None, "Latin", "Han", "Japanese", "Katakana", "Hiragana", "Fraktur"}
# Writing systems of recognised text (litera.core.scripts) the neural engine can produce.
READABLE = {"Latin", "Han", "Japanese", "Greek"} | {s for s in SCRIPT_MODELS if s != "Korean"}


def dedicated_models(script: str | None) -> list[Model]:
    """Models made for one writing system (empty when only the multilingual model applies)."""
    return list(SCRIPT_MODELS.get(script, [])) if script not in MULTI_SCRIPTS else []

_lock = threading.Lock()
MAX_SIDE = 2400  # longest side the neural engine is given


@dataclass
class NeuralStatus:
    available: bool
    detail: str
    models: list[str]


@functools.lru_cache(maxsize=1)
def _module():
    try:
        import rapidocr  # noqa: F401

        return rapidocr
    except Exception as exc:  # noqa: BLE001
        log.info("rapidocr unavailable (models cannot be downloaded): %s", exc)
        return None


# Model files, named as RapidOCR stores them.
DET_FILE = "PP-OCRv6_det_small.onnx"
CLS_FILE = "ch_ppocr_mobile_v2.0_cls_mobile.onnx"
REC_FILES = {"multi": "PP-OCRv6_rec_small.onnx", "multi-medium": "PP-OCRv6_rec_medium.onnx",
             **{m: f"{m}_PP-OCRv5_rec_mobile.onnx" for m in ppocr.MODEL_SCRIPT}}


def _model_dirs() -> list[pathlib.Path]:
    dirs = [pathlib.Path(os.environ["LITERA_NEURAL_MODELS"])] if os.environ.get("LITERA_NEURAL_MODELS") else []
    if _module() is not None:
        dirs.append(pathlib.Path(_module().__file__).parent / "models")
    return dirs


# The same files as the phone app's build names them (tools/build_site.py --download).
_SITE_NAMES = {DET_FILE: "det.onnx", CLS_FILE: "cls.onnx", REC_FILES["multi"]: "rec-multi.onnx",
               **{REC_FILES[m]: f"rec-{m}.onnx" for m in ppocr.MODEL_SCRIPT}}


def _model_file(name: str) -> pathlib.Path | None:
    for d in _model_dirs():
        for f in (name, _SITE_NAMES.get(name)):
            if f and (d / f).exists():
                return d / f
    return None


def available() -> bool:
    return _model_file(DET_FILE) is not None and _model_file(REC_FILES["multi"]) is not None


@functools.lru_cache(maxsize=1)
def _reader() -> ppocr.Reader | None:
    if not available():
        return None
    cls = _model_file(CLS_FILE)
    return ppocr.Reader(ppocr.Session(str(_model_file(DET_FILE))), ppocr.Session(str(cls)) if cls else None, _recognizer)


@functools.lru_cache(maxsize=16)
def _recognizer(name: str) -> tuple | None:
    path = _model_file(REC_FILES.get(name, "-"))
    if path is None:
        return None
    session = ppocr.Session(str(path))
    log.info("neural model ready: %s", name)
    return session, session.characters()


def has_model(name: str) -> bool:
    return _model_file(REC_FILES.get(name, "-")) is not None


def _probe_image() -> np.ndarray:
    img = np.full((64, 320, 3), 255, np.uint8)
    cv2.putText(img, "Test 123", (12, 46), cv2.FONT_HERSHEY_SIMPLEX, 1.3, (0, 0, 0), 3)
    return img


def _params(model: Model) -> dict | None:
    mod = _module()
    if mod is None:
        return None
    LangRec = getattr(mod, "LangRec", None)
    OCRVersion = getattr(mod, "OCRVersion", None)
    ModelType = getattr(mod, "ModelType", None)
    # Older families are named by the LangRec enum ("latin", "eslav"); PP-OCRv6
    # takes plain language codes ("tr"). RapidOCR accepts either form.
    lang = model.lang
    if LangRec is not None:
        lang = next((m for m in LangRec if str(getattr(m, "value", m)).lower() == model.lang), model.lang)
    params = {"Global.log_level": "warning", "Rec.lang_type": lang}
    if OCRVersion is not None and hasattr(OCRVersion, model.version):
        params["Rec.ocr_version"] = getattr(OCRVersion, model.version)
    if model.size and ModelType is not None and hasattr(ModelType, model.size.upper()):
        params["Rec.model_type"] = getattr(ModelType, model.size.upper())
    return params


def _download(model: Model) -> bool:
    """Make sure a model's files are on disk, without keeping it in memory."""
    params = _params(model)
    if params is None:
        return False
    try:
        _module().RapidOCR(params=params)
        return True
    except Exception:  # noqa: BLE001
        return False


def status() -> NeuralStatus:
    if not available():
        return NeuralStatus(False, "models not found (setup downloads them)", [])
    ready = [name for name in REC_FILES if has_model(name)]
    return NeuralStatus(True, "ok", ready)


def _all_models() -> list[Model]:
    return [*MULTI, *dict.fromkeys(m for models in SCRIPT_MODELS.values() for m in models)]


def prefetch() -> list[str]:
    """Download every model (setup runs this while it has internet). Returns the ones on disk."""
    return [f"{m.name}-{m.size or m.version}" for m in _all_models() if _download(m)]


def warm_up() -> None:
    """
    Load the main models in the background so the first photo is fast, then
    make sure the models for other writing systems are on disk (they are
    downloaded once, the first time Litera runs with internet).
    """
    def run():
        if available():
            _reader()
            _recognizer("multi")
        if _module() is not None:
            for model in _all_models():
                _download(model)
    threading.Thread(target=run, daemon=True, name="neural-warmup").start()


def run_neural(image: np.ndarray, script: str | None = None, variant: str = "neural",
               fast: bool = False, models: list[Model] | None = None) -> OcrOutput | None:
    """
    Read a BGR or gray image. `fast` reads a camera frame (smaller detector
    input). `models`: single-alphabet models to read with instead of the
    multilingual one (the page's alphabet is known); `script`, a guess at it,
    puts its model first among the ones tried on lines the multilingual model
    cannot read. Returns None when the engine is not available.
    """
    reader = _reader()
    if reader is None:
        return None
    bgr = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR) if image.ndim == 2 else image
    # Past ~2400 px a photo only costs time. Boxes are scaled back to the caller's coordinates.
    shrink = min(1.0, MAX_SIDE / max(bgr.shape[:2]))
    if shrink < 1.0:
        bgr = cv2.resize(bgr, None, fx=shrink, fy=shrink, interpolation=cv2.INTER_AREA)
    explicit = next((ppocr.SCRIPT_MODEL.get(_MODEL_SCRIPT.get(m.lang)) for m in models or []
                     if has_model(ppocr.SCRIPT_MODEL.get(_MODEL_SCRIPT.get(m.lang), "-"))), None)
    hint = ppocr.SCRIPT_MODEL.get(script) if script not in MULTI_SCRIPTS else None
    probe = [m for m in ([hint] if hint else []) + ppocr.PROBE if m and has_model(m)]
    probe = list(dict.fromkeys(probe))
    t0 = time.perf_counter()
    try:
        with _lock:
            reading = reader.read(bgr, model=explicit or "multi", explicit=bool(explicit), probe=probe,
                                  can_use=lambda m, download: has_model(m), max_side=1024 if fast else 1600)
        # Hairline letters and some large lettering only show at a smaller detector
        # scale: a weak reading gets another look at 1280 and then 1024 px, and the
        # one that reads clearly more is kept.
        for side in (() if fast else RETRY_SIDES):
            if not _weak(reading, bgr.shape):
                break
            with _lock:
                again = reader.read(bgr, model=explicit or "multi", explicit=bool(explicit), probe=probe,
                                    can_use=lambda m, download: has_model(m), max_side=side)
            if _quality(again) > 1.2 * _quality(reading):
                reading = again
    except Exception as exc:  # noqa: BLE001
        log.warning("neural read failed: %s", exc)
        return None
    out = reading_output(reading, variant, 1.0 / shrink)
    out.shown = (bgr, reading)  # for the steps panel: what the detector saw and the lines it cut out
    log.info("neural %s: %d lines, conf %.1f, turn %d, %.0f ms", reading.model, len(reading.lines), out.mean_conf,
             reading.rotation, (time.perf_counter() - t0) * 1000)
    return out


RETRY_SIDES = (1280, 1024)


def _quality(reading: ppocr.Reading) -> float:
    """Letters read, each counted by the reader's confidence in its line."""
    return sum(ln.conf * sum(ch.isalnum() for ch in ln.text) for ln in reading.lines)


def _weak(reading: ppocr.Reading, shape: tuple) -> bool:
    """Nothing read, read unsure, or a 'line' as big as the picture (the detector lost the letters)."""
    if not reading.lines:
        return True
    letters = sum(sum(ch.isalnum() for ch in ln.text) for ln in reading.lines)
    if letters == 0 or _quality(reading) / letters < 0.75:
        return True
    area = shape[0] * shape[1]
    return any(cv2.contourArea(ln.quad.astype(np.float32)) > 0.6 * area for ln in reading.lines)


def step_pictures(out: OcrOutput) -> list[tuple[str, int, dict, np.ndarray]]:
    """
    The detector's text map and the lines cut out of the photo, as (key, ms,
    params, picture), to show how the reading was made: text found -> line
    regions cut out (ROI) -> each line read.
    """
    shown = getattr(out, "shown", None)
    if shown is None or shown[1].prob is None:
        return []
    bgr, reading = shown
    prob = np.clip(reading.prob, 0, 1)
    if reading.pad:  # leave out the rows added above and below a single-line strip
        cut = int(round(reading.pad * prob.shape[0] / (bgr.shape[0] + 2 * reading.pad)))
        prob = prob[cut:prob.shape[0] - cut] if prob.shape[0] > 2 * cut else prob
    heat = np.dstack([56 * (1 - prob), 28 + 160 * prob ** 2, 20 + 235 * prob]).astype(np.uint8)  # as the phone app
    s = min(1.0, 900 / max(bgr.shape[:2]))
    lines = cv2.resize(bgr, None, fx=s, fy=s, interpolation=cv2.INTER_AREA) if s < 1 else bgr.copy()
    thick = max(2, round(lines.shape[1] / 400))
    for ln in reading.lines:
        colour = (111, 163, 26) if ln.conf >= 0.8 else (0, 161, 224)  # sure: green, unsure: amber
        cv2.polylines(lines, [np.round(ln.quad * s).astype(np.int32)], True, colour, thick, cv2.LINE_AA)
    t = reading.timings
    return [("detect", t.get("detect", 0), {"boxes": len(reading.lines)}, heat),
            ("lines", t.get("crop", 0) + t.get("recognize", 0), {"lines": len(reading.lines), "model": reading.model},
             lines)]


def reading_output(reading: ppocr.Reading, variant: str, scale: float = 1.0) -> OcrOutput:
    """A ppocr reading as an OcrOutput: words with boxes, lines in reading order of the upright page."""
    items = []
    for ln in reading.lines:
        pts = [reading.upright(float(x), float(y)) for x, y in ln.quad]
        xs, ys = [p[0] * scale for p in pts], [p[1] * scale for p in pts]
        words = [(t, c, x0 * scale, y0 * scale, x1 * scale, y1 * scale) for t, c, x0, y0, x1, y1 in ln.words]
        items.append((min(xs), min(ys), max(xs), max(ys), ln.text, ln.conf, words))
    model = reading.model.split("+")[0]
    return layout_lines(items, f"neural/{model}", variant)


def diagnose(image: np.ndarray, lang: str, version: str | None = None, size: str | None = None) -> dict:
    """Read one image with one recogniser only ("multi", "cyrillic", ...), to compare models."""
    reader = _reader()
    name = lang if lang in REC_FILES else "multi"
    if reader is None or not has_model(name):
        return {"available": False}
    bgr = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR) if image.ndim == 2 else image
    t0 = time.perf_counter()
    with _lock:
        out = reading_output(reader.read(bgr, model=name, explicit=True), "diagnose")
    return {"available": True, "text": out.text, "mean_conf": out.mean_conf,
            "ms": round((time.perf_counter() - t0) * 1000)}


def _columns(items: list[tuple], typical_h: float, depth: int = 0) -> list[list[tuple]]:
    """
    Split text boxes into blocks in reading order (recursive XY-cut).

    A vertical gap that no box crosses splits columns, but only when both
    sides hold real text columns (3+ lines, each side at least a fifth of the
    width): table cells and stray numbers keep being read row by row. Without
    such a gap, a horizontal gap of a blank line splits the region top to
    bottom, so a title over two columns is read first.
    """
    if len(items) < 6 or depth > 12:
        return [items]
    x0, x1 = min(it[0] for it in items), max(it[2] for it in items)
    width = x1 - x0

    def gaps(lo_i: int, hi_i: int, min_gap: float) -> list[tuple[float, float]]:
        spans = sorted((it[lo_i], it[hi_i]) for it in items)
        out, reach = [], spans[0][1]
        for lo, hi in spans[1:]:
            if lo - reach >= min_gap:
                out.append((reach, lo))
            reach = max(reach, hi)
        return out

    for a, b in sorted(gaps(0, 2, 1.5 * typical_h), key=lambda g: g[0] - g[1]):  # widest first
        cut = (a + b) / 2
        left = [it for it in items if it[2] <= cut]
        right = [it for it in items if it[0] >= cut]

        def column_like(side: list[tuple]) -> bool:
            rows = len({round((it[1] + it[3]) / 2 / typical_h) for it in side})
            return rows >= 3 and (max(it[2] for it in side) - min(it[0] for it in side)) >= 0.2 * width
        if column_like(left) and column_like(right):
            return _columns(left, typical_h, depth + 1) + _columns(right, typical_h, depth + 1)
    cuts = [(a + b) / 2 for a, b in gaps(1, 3, 1.0 * typical_h)]  # blank lines across the region
    if not cuts:
        return [items]
    bands: list[list[tuple]] = [[] for _ in range(len(cuts) + 1)]
    for it in items:
        bands[sum(it[1] >= c for c in cuts)].append(it)
    return [block for band in bands if band for block in _columns(band, typical_h, depth + 1)]


def _rows(items: list[tuple]) -> list[list[tuple]]:
    """Boxes of one block grouped into text lines, top to bottom."""
    items = sorted(items, key=lambda it: ((it[1] + it[3]) / 2, it[0]))
    rows: list[list[tuple]] = []
    for it in items:
        cy, h = (it[1] + it[3]) / 2, it[3] - it[1]
        if rows:
            top = min(r[1] for r in rows[-1])
            bottom = max(r[3] for r in rows[-1])
            # Same row if the centre falls inside the row's band ...
            if top + 0.15 * h <= cy <= bottom - 0.15 * h:
                rows[-1].append(it)
                continue
            # ... or if it carries the row on to the left or right, next to its end
            # word and level with it: a handwritten line climbing or falling, cut in
            # two pieces. (The next line of a page is a line height lower.)
            left = min(r[0] for r in rows[-1])
            right = max(r[2] for r in rows[-1])
            if it[0] >= right - 0.2 * h:
                end = max(rows[-1], key=lambda r: r[2])
                gap = it[0] - end[2]
            elif it[2] <= left + 0.2 * h:
                end = min(rows[-1], key=lambda r: r[0])
                gap = end[0] - it[2]
            else:
                end = None
            if end is not None and gap <= 1.5 * h and \
                    abs(cy - (end[1] + end[3]) / 2) <= 0.35 * max(h, end[3] - end[1]):
                rows[-1].append(it)
                continue
        rows.append([it])
    return rows


def layout_lines(items: list[tuple], lang: str, variant: str) -> OcrOutput:
    """
    (x0, y0, x1, y1, text, score 0-1[, words]) boxes -> OcrOutput with lines,
    paragraphs and columns in reading order (a two-column page is read column
    by column). Optional words: (text, conf 0-1, x0, y0, x1, y1) in the line.
    """
    words: list[Word] = []
    lines_text: list[str] = []
    typical_h = float(np.median([it[3] - it[1] for it in items])) if items else 1.0
    rows = [row for block in _columns(list(items), typical_h) for row in _rows(block) + [None]]
    prev_bottom = None
    paragraph = 1
    n = 0
    for row in rows:
        if row is None:  # end of a block: the next one starts a new paragraph
            prev_bottom = float("-inf")
            continue
        n += 1
        row.sort(key=lambda it: it[0])
        top = min(it[1] for it in row)
        if prev_bottom is not None and (prev_bottom == float("-inf") or top - prev_bottom > 1.2 * typical_h):
            paragraph += 1
            lines_text.append("")  # blank line between paragraphs
        prev_bottom = max(it[3] for it in row)
        for it in row:
            x0, y0, x1, y1, txt, score = it[:6]
            # Items may carry their words with boxes (text, conf, x0, y0, x1, y1).
            parts = it[6] if len(it) > 6 and it[6] else [(txt, score, x0, y0, x1, y1)]
            for wt, wc, a, b, c, d in parts:
                words.append(Word(wt, round(wc * 100, 1), int(a), int(b), max(1, int(c - a)), max(1, int(d - b)),
                                  f"n.{paragraph}.{n}"))
        lines_text.append(" ".join(it[4] for it in row))

    mean = float(np.mean([w.conf for w in words])) if words else 0.0
    return OcrOutput("neural", variant, lang, "\n".join(lines_text).strip(), words, round(mean, 1))
