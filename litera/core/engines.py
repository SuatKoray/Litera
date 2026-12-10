"""
OCR engine layer.

Currently backed by Tesseract 5 (LSTM). The engine is located in this order:
  1. LITERA_TESSERACT / TESSERACT_CMD environment variable
  2. the portable copy inside the Litera folder (runtime/tesseract)
  3. tesseract on PATH
  4. the usual Windows install locations

Language data is read from LITERA_TESSDATA, then <litera>/runtime/tessdata,
then Tesseract's own default location.
"""

from __future__ import annotations

import functools
import logging
import os
import pathlib
import shutil
from dataclasses import asdict, dataclass

import numpy as np
import pytesseract

from .languages import DEFAULT_LANG, OSD_SCRIPT_TO_LANG

ROOT = pathlib.Path(__file__).resolve().parents[2]
RUNTIME = ROOT / "runtime"


@dataclass
class Word:
    text: str
    conf: float  # 0-100
    x: int
    y: int
    w: int
    h: int
    line_id: str

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class OcrOutput:
    engine: str
    variant: str  # which preprocessed image was read
    lang: str
    text: str
    words: list[Word]
    mean_conf: float

    @property
    def score(self) -> float:
        """Ranking score for candidate selection: confidence weighted by log(word count)."""
        n = len(self.words)
        return float(self.mean_conf * np.log1p(n)) if n else 0.0


# --------------------------------------------------------------------------- #
# Locating Tesseract and its language data
# --------------------------------------------------------------------------- #
def _tesseract_candidates() -> list[pathlib.Path | str]:
    found: list[pathlib.Path | str] = []
    for var in ("LITERA_TESSERACT", "TESSERACT_CMD"):
        if os.environ.get(var):
            found.append(pathlib.Path(os.environ[var]))
    found.append(RUNTIME / "tesseract" / "tesseract.exe")  # portable copy set up by Litera.exe
    on_path = shutil.which("tesseract")
    if on_path:
        found.append(on_path)
    found += [
        pathlib.Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
        pathlib.Path(r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"),
        pathlib.Path(os.path.expandvars(r"%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe")),
    ]
    return found


def tessdata_dir() -> pathlib.Path | None:
    for candidate in (os.environ.get("LITERA_TESSDATA"), RUNTIME / "tessdata"):
        if candidate and pathlib.Path(candidate, "osd.traineddata").exists():
            return pathlib.Path(candidate)
    return None


@functools.lru_cache(maxsize=1)
def configure_tesseract() -> str | None:
    """Point pytesseract at the right binary and language folder. Returns the binary path."""
    for cand in _tesseract_candidates():
        if pathlib.Path(cand).exists():
            pytesseract.pytesseract.tesseract_cmd = str(cand)
            break
    else:
        return None
    data = tessdata_dir()
    if data is not None:
        # Tesseract 4+ expects TESSDATA_PREFIX to be the tessdata folder itself.
        os.environ["TESSDATA_PREFIX"] = str(data)
    # Litera runs several Tesseract processes at once; one thread each avoids
    # oversubscribing the CPU (OpenMP would otherwise start one per core in each).
    os.environ.setdefault("OMP_THREAD_LIMIT", "1")
    return pytesseract.pytesseract.tesseract_cmd


@functools.lru_cache(maxsize=1)
def installed_languages() -> tuple[str, ...]:
    """All installed models, including script models as 'script/Latin'."""
    configure_tesseract()
    data = tessdata_dir()
    if data is not None:
        # Files of a few bytes are unresolved symlinks from the language archive.
        real = lambda p: p.stat().st_size > 1024  # noqa: E731
        langs = [p.stem for p in data.glob("*.traineddata") if real(p)]
        langs += [f"script/{p.stem}" for p in (data / "script").glob("*.traineddata") if real(p)]
    else:
        try:
            langs = pytesseract.get_languages(config="")
        except Exception:  # noqa: BLE001
            langs = []
    return tuple(sorted(set(langs) - {"osd"}))  # osd only detects orientation, it cannot read


def tesseract_info() -> dict:
    cmd = configure_tesseract()
    try:
        version = str(pytesseract.get_tesseract_version())
    except Exception as exc:  # noqa: BLE001
        return {"available": False, "error": str(exc), "searched": [str(c) for c in _tesseract_candidates()]}
    data = tessdata_dir()
    return {
        "available": True,
        "version": version,
        "binary": cmd,
        "tessdata": str(data) if data else "default",
        "languages": list(installed_languages()),
    }


def is_installed(lang: str) -> bool:
    have = set(installed_languages())
    return all(part in have for part in lang.split("+"))


def usable_lang(requested: str) -> str:
    """Drop parts of a language spec that are not installed; never return an empty spec."""
    have = set(installed_languages())
    parts = [p for p in requested.split("+") if p in have]
    if parts:
        return "+".join(parts)
    for fallback in (DEFAULT_LANG, "eng"):
        if is_installed(fallback):
            return fallback
    return next(iter(have), "eng")


# --------------------------------------------------------------------------- #
# Orientation and script detection (Tesseract OSD)
# --------------------------------------------------------------------------- #
@dataclass
class Osd:
    rotate: int          # clockwise degrees needed to make the text upright
    orientation_conf: float
    script: str
    script_conf: float


def detect_orientation(image: np.ndarray) -> Osd | None:
    """Run OSD. Returns None when there is too little text to decide."""
    configure_tesseract()
    if "osd" not in set(_raw_models()):
        return None
    try:
        d = pytesseract.image_to_osd(image, config="--psm 0 -c min_characters_to_try=20",
                                     output_type=pytesseract.Output.DICT)
    except Exception:  # noqa: BLE001  (Tesseract raises on "too few characters")
        return None
    return Osd(int(d["rotate"]), float(d["orientation_conf"]), str(d["script"]), float(d["script_conf"]))


@functools.lru_cache(maxsize=1)
def _raw_models() -> tuple[str, ...]:
    data = tessdata_dir()
    if data is not None:
        return tuple(p.stem for p in data.glob("*.traineddata"))
    try:
        return tuple(pytesseract.get_languages(config=""))
    except Exception:  # noqa: BLE001
        return ()


def lang_for_script(script: str) -> str | None:
    for cand in OSD_SCRIPT_TO_LANG.get(script, []):
        if is_installed(cand):
            return cand
    model = f"script/{script}"
    return model if is_installed(model) else None


# --------------------------------------------------------------------------- #
# Recognition
# --------------------------------------------------------------------------- #
log = logging.getLogger("litera.engines")

# A wrong-script model on a large, noisy photo can take tens of seconds and is
# never the reading that wins; such runs are stopped.
TESSERACT_TIMEOUT = 12


def run_tesseract(image: np.ndarray, *, lang: str = DEFAULT_LANG, psm: int = 3, variant: str = "") -> OcrOutput:
    """
    Run Tesseract and collect words, boxes and confidences, then rebuild the
    text keeping Tesseract's block / paragraph / line structure.
    """
    configure_tesseract()
    config = f"--oem 1 --psm {psm} -c preserve_interword_spaces=1"
    try:
        data = pytesseract.image_to_data(image, lang=lang, config=config, output_type=pytesseract.Output.DICT,
                                         timeout=TESSERACT_TIMEOUT)
    except RuntimeError as exc:  # pytesseract raises RuntimeError when the time limit is hit
        if "timeout" not in str(exc).lower():
            raise
        log.warning("Tesseract (%s) stopped after %ss", lang, TESSERACT_TIMEOUT)
        return OcrOutput("tesseract", variant, lang, "", [], 0.0)

    words: list[Word] = []
    lines: dict[str, list[Word]] = {}
    order: list[str] = []
    for i, raw in enumerate(data["text"]):
        token = (raw or "").strip()
        conf = float(data["conf"][i])
        if not token or conf < 0:
            continue
        # Low-confidence single punctuation marks are almost always specks, and a
        # lone "|" is usually the edge of a sign, a table rule or the page.
        if (len(token) == 1 and not token.isalnum() and (conf < 30 or token in "|¦‖[]")) or set(token) <= set("|¦‖"):
            continue
        line_id = f'{data["block_num"][i]}.{data["par_num"][i]}.{data["line_num"][i]}'
        word = Word(token, round(conf, 1), int(data["left"][i]), int(data["top"][i]),
                    int(data["width"][i]), int(data["height"][i]), line_id)
        words.append(word)
        if line_id not in lines:
            lines[line_id] = []
            order.append(line_id)
        lines[line_id].append(word)

    out_lines: list[str] = []
    prev_par = None
    for lid in order:
        block, par, _ = lid.split(".")
        if prev_par is not None and (block, par) != prev_par:
            out_lines.append("")  # blank line between paragraphs
        out_lines.append(" ".join(w.text for w in lines[lid]))
        prev_par = (block, par)

    mean_conf = float(np.mean([w.conf for w in words])) if words else 0.0
    return OcrOutput("tesseract", variant, lang, "\n".join(out_lines).strip(), words, round(mean_conf, 1))
