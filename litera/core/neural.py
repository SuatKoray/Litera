"""
Neural OCR engine: PaddleOCR's PP-OCR models run through ONNX Runtime (RapidOCR).

Tesseract was designed for printed pages. Handwriting, text photographed by a
webcam, signs and labels are read far better by a neural pipeline: a DBNet
text detector that finds text regions anywhere in a photo, and a CRNN/SVTR
recogniser trained on printed and handwritten lines. Litera runs both engines
and keeps the more confident reading (see pipeline.py).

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

from .engines import OcrOutput, Word

log = logging.getLogger("litera.neural")

# Tesseract language code -> recognition language of the neural model.
# PP-OCRv6 has one multilingual recogniser that is told which language to
# decode; older generations have one model per alphabet ("latin", "cyrillic").
TESS_TO_NEURAL: dict[str, str] = {
    "tur": "tr", "eng": "en", "deu": "de", "fra": "fr", "spa": "es", "por": "pt", "ita": "it", "nld": "nl",
    "pol": "pl", "ces": "cs", "slk": "sk", "ron": "ro", "hun": "hu", "swe": "sv", "dan": "da", "nor": "no",
    "fin": "fi", "ind": "id", "vie": "vi", "aze": "az", "cat": "ca", "hrv": "hr", "lat": "la", "uzb": "uz",
    "est": "et", "lav": "lv", "lit": "lt", "sqi": "sq", "slv": "sl", "msa": "ms", "bos": "bs", "isl": "is",
    "gle": "ga", "cym": "cy", "eus": "eu", "glg": "gl", "mlt": "mt", "swa": "sw", "fil": "tl",
    "chi_sim": "ch", "chi_tra": "chinese_cht", "jpn": "japan", "kor": "korean",
    "rus": "ru", "ukr": "uk", "bel": "be", "bul": "bg", "srp": "rs_cyrillic", "ara": "ar", "fas": "fa",
    "hin": "hi", "mar": "mr", "nep": "ne", "tha": "th", "ell": "el", "tam": "ta", "tel": "te", "kan": "ka",
}

DEFAULT_LATIN = "tr"  # Turkish covers ç ğ ı ö ş ü plus every basic Latin letter

# Writing system (as reported by OSD) -> RapidOCR recognition model names to try.
SCRIPT_MODELS: dict[str | None, list[str]] = {
    None: [DEFAULT_LATIN, "latin", "ch"],
    "Latin": [DEFAULT_LATIN, "latin", "en", "ch"],
    "Cyrillic": ["cyrillic", "eslav", "ru"],
    "Arabic": ["arabic", "ar"],
    "Devanagari": ["devanagari", "hi"],
    "Han": ["ch", "chinese_cht"],
    "Japanese": ["japan", "ch"],
    "Katakana": ["japan"],
    "Hiragana": ["japan"],
    "Hangul": ["korean"],
    "Korean": ["korean"],
    "Greek": ["el", "greek"],
    "Thai": ["th", "thai"],
    "Tamil": ["ta", "tamil"],
    "Telugu": ["te", "telugu"],
    "Kannada": ["ka", "kannada"],
    "Georgian": ["georgian"],
}

# Newest first. Some languages only exist in older model generations.
DEFAULT_VERSIONS = ("PPOCRV6", "PPOCRV5", "PPOCRV4")
PREFERRED_VERSIONS: dict[str, tuple[str, ...]] = {}

_lock = threading.Lock()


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


@functools.lru_cache(maxsize=32)
def _engine(model: str, version_name: str | None = None, size: str | None = None):
    """Build (and cache) a RapidOCR engine for one recognition model, newest version first."""
    mod = _module()
    if mod is None:
        return None
    RapidOCR = mod.RapidOCR
    LangRec = getattr(mod, "LangRec", None)
    OCRVersion = getattr(mod, "OCRVersion", None)
    ModelType = getattr(mod, "ModelType", None)
    # Older model families are named by the LangRec enum ("latin", "cyrillic");
    # PP-OCRv6's multilingual recogniser takes plain language codes ("tr", "de").
    lang = model
    if LangRec is not None:
        lang = next((m for m in LangRec if str(getattr(m, "value", m)).lower() == model), model)
    probe = np.full((64, 320, 3), 255, np.uint8)
    cv2.putText(probe, "Test 123", (12, 46), cv2.FONT_HERSHEY_SIMPLEX, 1.3, (0, 0, 0), 3)

    versions = []
    if OCRVersion is not None:
        names = [version_name] if version_name else list(PREFERRED_VERSIONS.get(model, DEFAULT_VERSIONS))
        for name in names:
            if hasattr(OCRVersion, name):
                versions.append(getattr(OCRVersion, name))
    attempts = []
    for version in versions or [None]:
        params = {"Global.log_level": "warning", "Rec.lang_type": lang}
        if version is not None:
            params["Rec.ocr_version"] = version
        if size and ModelType is not None and hasattr(ModelType, size.upper()):
            params["Rec.model_type"] = getattr(ModelType, size.upper())
        attempts.append(params)
    if model == "ch":
        attempts.append({})  # library defaults

    for params in attempts:
        try:
            engine = RapidOCR(params=params) if params else RapidOCR()
            engine(probe)  # runs detection and recognition: downloads models, rejects unsupported languages
            log.info("neural model ready: %s %s", model, {k: str(v) for k, v in params.items()})
            return engine
        except Exception as exc:  # noqa: BLE001
            log.info("neural model %s with %s failed: %s", model, params, exc)
    return None


def status() -> NeuralStatus:
    if not available():
        return NeuralStatus(False, "rapidocr not installed", [])
    ready = [m for m in (DEFAULT_LATIN, "en", "ch") if _engine(m) is not None]
    return NeuralStatus(bool(ready), "ok" if ready else "models could not be loaded", ready)


def warm_up() -> None:
    """Load the default models in the background so the first photo is fast."""
    def run():
        for model in (DEFAULT_LATIN, "ch"):
            try:
                _engine(model)
            except Exception:  # noqa: BLE001
                pass
    if available():
        threading.Thread(target=run, daemon=True, name="neural-warmup").start()


def _read(engine, image: np.ndarray):
    with _lock:  # ONNX sessions are thread-safe, but this keeps CPU use predictable
        return engine(image)


def diagnose(image: np.ndarray, model: str, version: str | None, size: str | None = None) -> dict:
    """Read one image with one specific model/version/size (used to compare models during development)."""
    engine = _engine(model, version, size)
    if engine is None:
        return {"available": False}
    bgr = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR) if image.ndim == 2 else image
    t0 = time.perf_counter()
    result = _read(engine, bgr)
    out = _to_output(result, model, "diagnose")
    return {"available": True, "text": out.text, "mean_conf": out.mean_conf,
            "ms": round((time.perf_counter() - t0) * 1000),
            "engine_params": str(getattr(engine, "cfg", ""))[:300]}


def models_for(script: str | None, lang_hint: str | None) -> list[str]:
    """
    Recognition languages to try, best guess first. OSD often misjudges the
    script of handwriting (Latin read as Cyrillic or Fraktur), so the default
    Latin model is always tried as well; the most confident reading wins.
    """
    models: list[str] = []
    if lang_hint:
        for part in lang_hint.split("+"):
            if part in TESS_TO_NEURAL:
                models.append(TESS_TO_NEURAL[part])
    models += SCRIPT_MODELS.get(script, SCRIPT_MODELS[None])
    models = list(dict.fromkeys(models))
    if script not in ("Han", "Japanese", "Katakana", "Hiragana", "Hangul", "Korean"):
        # Second place at the latest, so it is always among the models tried.
        if DEFAULT_LATIN not in models[:2]:
            if DEFAULT_LATIN in models:
                models.remove(DEFAULT_LATIN)
            models.insert(min(1, len(models)), DEFAULT_LATIN)
    return models


def run_neural(image: np.ndarray, script: str | None = None, variant: str = "neural",
               lang_hint: str | None = None, max_models: int = 3) -> OcrOutput | None:
    """
    Read `image` (gray or BGR) with the neural pipeline. Tries the recognition
    languages that suit the detected script and language and keeps the most
    confident. Returns None when the engine is not available.
    """
    if not available():
        return None
    bgr = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR) if image.ndim == 2 else image
    best: OcrOutput | None = None
    tried = 0
    for model in models_for(script, lang_hint):
        if tried >= max_models:
            break
        engine = _engine(model)
        if engine is None:
            continue
        tried += 1
        t0 = time.perf_counter()
        try:
            result = _read(engine, bgr)
        except Exception as exc:  # noqa: BLE001
            log.warning("neural read failed (%s): %s", model, exc)
            continue
        out = _to_output(result, model, variant)
        log.info("neural %s: %d lines, conf %.1f, %.0f ms", model, len(out.words), out.mean_conf,
                 (time.perf_counter() - t0) * 1000)
        if best is None or out.score > best.score:
            best = out
        if out.mean_conf >= 93 and len(out.words) >= 1:
            break  # confident enough; skip the remaining languages
    return best


def _to_output(result, model: str, variant: str) -> OcrOutput:
    boxes = getattr(result, "boxes", None)
    txts = getattr(result, "txts", None) or ()
    scores = getattr(result, "scores", None) or ()
    words: list[Word] = []
    if boxes is not None and len(txts):
        items = []
        for box, txt, score in zip(boxes, txts, scores):
            txt = str(txt).strip()
            if not txt:
                continue
            pts = np.asarray(box, dtype=np.float32).reshape(-1, 2)
            x0, y0 = pts.min(axis=0)
            x1, y1 = pts.max(axis=0)
            items.append((float(y0), float(x0), float(x1), float(y1), txt, float(score)))
        # Reading order: group boxes into lines by vertical overlap, then left to right.
        items.sort(key=lambda it: (it[0], it[1]))
        line_no, last_bottom, last_top = 0, None, None
        for y0, x0, x1, y1, txt, score in items:
            if last_bottom is None or y0 > (last_top + last_bottom) / 2:
                line_no += 1
                last_top, last_bottom = y0, y1
            else:
                last_bottom = max(last_bottom, y1)
            words.append(Word(txt, round(score * 100, 1), int(x0), int(y0), int(x1 - x0), int(y1 - y0), f"n.1.{line_no}"))
        words.sort(key=lambda w: (int(w.line_id.split(".")[2]), w.x))

    lines: dict[str, list[str]] = {}
    for w in words:
        lines.setdefault(w.line_id, []).append(w.text)
    text = "\n".join(" ".join(parts) for parts in lines.values())
    mean = float(np.mean([w.conf for w in words])) if words else 0.0
    # Each neural "word" is a whole text line, so the word-count part of the
    # score uses the number of space-separated tokens instead.
    out = OcrOutput("neural", variant, f"neural/{model}", text, words, round(mean, 1))
    return out
