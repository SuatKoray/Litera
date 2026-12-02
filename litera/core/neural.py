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

# Writing system (as reported by OSD) -> RapidOCR recognition model names to try.
SCRIPT_MODELS: dict[str | None, list[str]] = {
    None: ["latin", "ch"],
    "Latin": ["latin", "en", "ch"],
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


@functools.lru_cache(maxsize=16)
def _engine(model: str):
    """Build (and cache) a RapidOCR engine for one recognition model, newest version first."""
    mod = _module()
    if mod is None:
        return None
    RapidOCR = mod.RapidOCR
    LangRec = getattr(mod, "LangRec", None)
    OCRVersion = getattr(mod, "OCRVersion", None)
    lang = None
    if LangRec is not None:
        lang = next((m for m in LangRec if str(getattr(m, "value", m)).lower() == model), None)
        if lang is None:
            lang = getattr(LangRec, model.upper(), None)
    if model not in ("ch", "en") and lang is None:
        return None  # this RapidOCR build has no such model

    versions = []
    if OCRVersion is not None:
        for name in ("PPOCRV6", "PPOCRV5", "PPOCRV4"):
            if hasattr(OCRVersion, name):
                versions.append(getattr(OCRVersion, name))
    attempts = []
    for version in versions or [None]:
        params = {"Global.log_level": "warning"}
        if lang is not None:
            params["Rec.lang_type"] = lang
        if version is not None:
            params["Rec.ocr_version"] = version
        attempts.append(params)
    if model == "ch":
        attempts.append({})  # library defaults

    for params in attempts:
        try:
            engine = RapidOCR(params=params) if params else RapidOCR()
            engine(np.full((32, 96, 3), 255, np.uint8))  # forces model download / load now
            log.info("neural model ready: %s %s", model, {k: str(v) for k, v in params.items()})
            return engine
        except Exception as exc:  # noqa: BLE001
            log.info("neural model %s with %s failed: %s", model, params, exc)
    return None


def status() -> NeuralStatus:
    if not available():
        return NeuralStatus(False, "rapidocr not installed", [])
    ready = [m for m in ("latin", "ch") if _engine(m) is not None]
    return NeuralStatus(bool(ready), "ok" if ready else "models could not be loaded", ready)


def warm_up() -> None:
    """Load the default models in the background so the first photo is fast."""
    def run():
        for model in ("latin", "ch"):
            try:
                _engine(model)
            except Exception:  # noqa: BLE001
                pass
    if available():
        threading.Thread(target=run, daemon=True, name="neural-warmup").start()


def _read(engine, image: np.ndarray):
    with _lock:  # ONNX sessions are thread-safe, but this keeps CPU use predictable
        return engine(image)


def run_neural(image: np.ndarray, script: str | None = None, variant: str = "neural") -> OcrOutput | None:
    """
    Read `image` (gray or BGR) with the neural pipeline. Tries the recognition
    models that suit the detected writing system and keeps the most confident.
    Returns None when the engine is not available.
    """
    if not available():
        return None
    bgr = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR) if image.ndim == 2 else image
    best: OcrOutput | None = None
    for model in SCRIPT_MODELS.get(script, SCRIPT_MODELS[None]):
        engine = _engine(model)
        if engine is None:
            continue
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
        if model == "latin" and out.mean_conf >= 90:
            break  # confident enough; skip the slower fallbacks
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
