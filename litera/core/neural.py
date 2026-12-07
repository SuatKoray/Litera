"""
Neural OCR engine: PaddleOCR's PP-OCR models run through ONNX Runtime (RapidOCR).

Tesseract was designed for printed pages. Handwriting, text photographed by a
webcam, signs and labels are read far better by a neural pipeline: a DBNet
text detector that finds text regions anywhere in a photo, and an SVTR
recogniser trained on printed and handwritten lines. Litera runs both engines
and keeps the more confident reading (see pipeline.py).

Model families used:
  * PP-OCRv6 multilingual ("multi"): one recogniser with ~18,700 characters
    covering Latin alphabets (all Turkish letters included), Chinese and
    Japanese. "small" for live camera frames, "medium" for full reads.
  * PP-OCRv5 single-alphabet models for scripts v6 does not cover well:
    Cyrillic (eslav), Arabic, Korean, Thai, Greek, Devanagari.

Optional: if the `rapidocr` package is missing, Litera simply uses Tesseract.
Models are downloaded once (during setup) and then run offline.
"""

from __future__ import annotations

import functools
import logging
import threading
import time
from dataclasses import dataclass

import cv2
import numpy as np

from . import scripts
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
        log.info("neural engine unavailable: %s", exc)
        return None


def available() -> bool:
    return _module() is not None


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


@functools.lru_cache(maxsize=32)
def _engine(model: Model):
    """Build and cache a RapidOCR engine. Returns None if this model cannot be used."""
    params = _params(model)
    if params is None:
        return None
    try:
        engine = _module().RapidOCR(params=params)
        engine(_probe_image())  # runs detection + recognition: downloads, and rejects unsupported setups
    except Exception as exc:  # noqa: BLE001
        log.info("neural model %s/%s/%s unavailable: %s", model.lang, model.version, model.size,
                 str(exc).splitlines()[0][:160])
        return None
    log.info("neural model ready: %s/%s/%s", model.lang, model.version, model.size or "default")
    return engine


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
        return NeuralStatus(False, "rapidocr not installed", [])
    ready = [f"{m.name}-{m.size}" for m in MULTI if _engine(m) is not None]
    return NeuralStatus(bool(ready), "ok" if ready else "models could not be loaded", ready)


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
        for model in MULTI:
            _engine(model)
        for model in _all_models()[len(MULTI):]:
            _download(model)
    if available():
        threading.Thread(target=run, daemon=True, name="neural-warmup").start()


def models_for(script: str | None, fast: bool = False) -> list[Model]:
    """Models to try for a writing system, best first (at most one multilingual run)."""
    multi = MULTI_SMALL if fast else MULTI_MEDIUM
    if script in MULTI_SCRIPTS:
        return [multi]
    # OSD often misjudges the script of photos and handwriting (Turkish pages
    # taken for Cyrillic or Arabic), so the multilingual model reads first; the
    # script's own model follows only if that reading is not real Latin text.
    return [multi, *SCRIPT_MODELS.get(script, [])]


def run_neural(image: np.ndarray, script: str | None = None, variant: str = "neural",
               fast: bool = False, models: list[Model] | None = None) -> OcrOutput | None:
    """
    Read a BGR or gray image. `fast` uses the small model (camera frames);
    `models` overrides the choice made from `script`. Returns the most
    confident reading, or None when the engine is not available.
    """
    if not available():
        return None
    bgr = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR) if image.ndim == 2 else image
    # The detector works on the whole image at full size; past ~2400 px that only
    # costs time. Boxes are scaled back to the caller's coordinates.
    shrink = min(1.0, MAX_SIDE / max(bgr.shape[:2]))
    if shrink < 1.0:
        bgr = cv2.resize(bgr, None, fx=shrink, fy=shrink, interpolation=cv2.INTER_AREA)
    best: OcrOutput | None = None
    for model in (models if models is not None else models_for(script, fast)):
        if model not in MULTI and best is not None and _real_latin(best):
            break  # the multilingual model read real words: the script guess was wrong
        engine = _engine(model)
        if engine is None:
            continue
        t0 = time.perf_counter()
        try:
            with _lock:
                result = engine(bgr)
        except Exception as exc:  # noqa: BLE001
            log.warning("neural read failed (%s): %s", model.name, exc)
            continue
        out = _to_output(result, model, variant, 1.0 / shrink)
        own = _MODEL_SCRIPT.get(model.lang)
        if own and out.text and scripts.detect(out.text)[0] not in (own, None):
            # A script model "reading" text of another script (Latin handwriting
            # read by the Arabic model): its letters are guesses.
            log.info("neural %s read %s text; ignored", model.name, scripts.detect(out.text)[0])
            continue
        log.info("neural %s/%s: %d lines, conf %.1f, %.0f ms", model.name, model.size or model.version,
                 len(out.words), out.mean_conf, (time.perf_counter() - t0) * 1000)
        if best is None or out.score > best.score:
            best = out
    return best


def _real_latin(out: OcrOutput) -> bool:
    """A confident reading made of Turkish or English words."""
    from .wordsplit import word_share  # late import: wordsplit loads word lists

    return out.mean_conf >= 90 and scripts.detect(out.text)[0] == "Latin" and word_share(out.text) >= 0.5


def diagnose(image: np.ndarray, lang: str, version: str | None, size: str | None = None) -> dict:
    """Read one image with one specific model (used to compare models during development)."""
    model = Model(lang, version or "PPOCRV6", size)
    engine = _engine(model)
    if engine is None:
        return {"available": False}
    bgr = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR) if image.ndim == 2 else image
    t0 = time.perf_counter()
    with _lock:
        result = engine(bgr)
    out = _to_output(result, model, "diagnose")
    return {"available": True, "text": out.text, "mean_conf": out.mean_conf,
            "ms": round((time.perf_counter() - t0) * 1000)}


def _to_output(result, model: Model, variant: str, scale: float = 1.0) -> OcrOutput:
    """
    Convert RapidOCR's line boxes into Litera words (one per detected line) and
    text with Litera's line and paragraph structure: boxes on the same visual
    row become one line (left to right); a vertical gap clearly larger than the
    usual line spacing starts a new paragraph.
    """
    boxes = getattr(result, "boxes", None)
    txts = getattr(result, "txts", None) or ()
    scores = getattr(result, "scores", None) or ()
    items = []
    if boxes is not None:
        for box, txt, score in zip(boxes, txts, scores):
            txt = str(txt).strip()
            if not txt:
                continue
            pts = np.asarray(box, dtype=np.float32).reshape(-1, 2) * scale
            x0, y0 = pts.min(axis=0)
            x1, y1 = pts.max(axis=0)
            items.append((float(x0), float(y0), float(x1), float(y1), txt, float(score)))
    return layout_lines(items, f"neural/{model.name}", variant)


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
            # Same row if the centre falls inside the row's band.
            if top + 0.15 * h <= cy <= bottom - 0.15 * h:
                rows[-1].append(it)
                continue
        rows.append([it])
    return rows


def layout_lines(items: list[tuple], lang: str, variant: str) -> OcrOutput:
    """
    (x0, y0, x1, y1, text, score 0-1) boxes -> OcrOutput with lines, paragraphs
    and columns in reading order (a two-column page is read column by column).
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
        for x0, y0, x1, y1, txt, score in row:
            words.append(Word(txt, round(score * 100, 1), int(x0), int(y0), int(x1 - x0), int(y1 - y0),
                              f"n.{paragraph}.{n}"))
        lines_text.append(" ".join(it[4] for it in row))

    mean = float(np.mean([w.conf for w in words])) if words else 0.0
    return OcrOutput("neural", variant, lang, "\n".join(lines_text).strip(), words, round(mean, 1))
