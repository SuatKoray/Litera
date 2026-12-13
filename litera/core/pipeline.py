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
from collections import Counter
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import cv2
import numpy as np

from .documents import load_pages
from .engines import (OcrOutput, Word, detect_orientation, installed_languages, is_installed,
                      lang_for_script, run_tesseract, usable_lang)
from .langid import function_words, latin_scores
from . import neural, scripts, turkish, wordsplit
from .languages import DEFAULT_LANG, OSD_SCRIPT_TO_LANG, display_name
from .preprocess import PreprocessResult, brighten_colour, load_image, normalize_size, preprocess

AUTO = "auto"
DEFAULT_MARGIN = 1.02    # another model must beat Turkish+English by 2% to replace it
UNSURE_CONF = 70.0       # below this, OSD's "no script" verdict is double-checked
STRONG_GUESS = 1.5       # language-ID evidence at which a guessed model is trusted
WORDS = re.compile(r"[^\W\d_]+")
GUESS_TOLERANCE = 0.85   # ...as long as its OCR score is within 15% of the first pass
SHORT_TEXT_WORDS = 40    # short texts are also read as a single block
LARGE_PAGE = 2_500_000   # pixels above which decisions are made on a part of the page
CJK_SCRIPTS = {"Han", "Japanese", "Katakana", "Hiragana"}
CJK_LANGS = ["jpn", "chi_sim", "chi_tra"]
# Writing systems tried when OSD cannot tell (too little text, connected scripts).
# Thai, Bengali, Tamil and Ethiopic are left out: OSD recognises them reliably, and
# their models give confident nonsense on handwriting in other scripts.
PROBE_SCRIPTS = ["Arabic", "Devanagari", "Cyrillic", "Han", "Japanese", "Hangul", "Greek",
                 "Hebrew", "Georgian", "Armenian"]


ENGINES = ("auto", "classic", "neural")

# Tesseract runs as separate processes, so candidate images and language checks
# can be read in parallel; the neural engine reads alongside them.
_POOL = ThreadPoolExecutor(max_workers=max(3, min(8, (os.cpu_count() or 4))), thread_name_prefix="ocr")


def _pmap(fn, items):
    return list(_POOL.map(fn, items))
PHOTO = "photo"           # variant name of the photo as taken (read by the neural engine)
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


def _plausible(text: str) -> bool:
    """
    Could this be real text? A model of the wrong writing system often repeats
    one letter over and over (Armenian read as Thai: "นนเนพนท"). In real text of
    any script no single letter makes up more than about a fifth of the letters.
    """
    letters = [ch for ch in text if ch.isalpha()]
    if len(letters) < 15:
        return True
    return Counter(letters).most_common(1)[0][1] / len(letters) <= 0.3


def _probe_window(img: np.ndarray, side: int = 1100) -> tuple[int, int, int, int]:
    """
    (y, x, height, width) of a part of the page to make decisions on: the whole
    image when it is small, otherwise the full-resolution window with the most
    ink (shrinking a page would make its print too small to read).
    """
    h, w = img.shape[:2]
    if max(h, w) <= side * 1.3:
        return 0, 0, h, w
    ch, cw = min(h, side), min(w, side)
    f = 8
    small = cv2.resize(img, (max(1, w // f), max(1, h // f)), interpolation=cv2.INTER_AREA).astype(np.float32)
    ink = (small < cv2.GaussianBlur(small, (0, 0), 6) - 10).astype(np.float32)
    integral = cv2.integral(ink)
    sh, sw = max(1, ch // f), max(1, cw // f)
    sums = integral[sh:, sw:] - integral[:-sh, sw:] - integral[sh:, :-sw] + integral[:-sh, :-sw]
    y, x = np.unravel_index(int(np.argmax(sums)), sums.shape)
    return min(y * f, h - ch), min(x * f, w - cw), ch, cw


def _probe_view(img: np.ndarray, side: int = 1100) -> np.ndarray:
    y, x, h, w = _probe_window(img, side)
    return img[y:y + h, x:x + w]


def _rotation_helps(rotated: np.ndarray, original: np.ndarray, script: str | None) -> bool:
    """Is the page really easier to read turned? Both are read; OSD wins unless clearly worse."""
    lang = (lang_for_script(script) if script else None) or usable_lang(DEFAULT_LANG)
    turned, as_is = _pmap(lambda im: run_tesseract(_probe_view(im), lang=lang, psm=3), [rotated, original])
    if len(as_is.words) < 3 and len(turned.words) >= 3:
        return True
    if max(turned.mean_conf, as_is.mean_conf) < 60:
        return False  # neither way reads well (handwriting, poor light): most photos are taken upright
    return turned.mean_conf + 5 >= as_is.mean_conf


def _script_of_lang(lang: str) -> str | None:
    for script in OSD_SCRIPT_TO_LANG:
        if lang_for_script(script) == lang:
            return script
    return "Latin" if lang == usable_lang(DEFAULT_LANG) else None


def _neural_settles(job, wait: float = 2.0) -> bool:
    """
    Is the neural reading (running in parallel) ready, very confident and made
    of real words in Latin, Chinese or Japanese? Then Tesseract need not probe
    other writing systems or refine its language: the network's reading will
    be chosen. Waits briefly for it, as probing would take longer.
    """
    if job is None:
        return False
    try:
        n = job.result(timeout=wait)
    except Exception:  # noqa: BLE001  (timeout or failure: decide without it)
        return False
    if n is None or not n.words or n.mean_conf < 92:
        return False
    script = scripts.detect(n.text)[0]
    if script == "Latin":
        return wordsplit.word_share(n.text) >= 0.5 or max(latin_scores(n.text).values(), default=0) >= 3
    return script in ("Han", "Japanese")


# A confident neural reading with no more text than this (a sign, a board, a
# slide, a note) is final: Tesseract is not run at all. Longer printed pages
# still go to Tesseract, whose dictionaries may read them better.
NEURAL_FINAL_CONF, NEURAL_FINAL_LETTERS = 90, 600


def _neural_suffices(n: OcrOutput | None) -> bool:
    """
    Is the neural reading final? On photos of boards, walls, signs and screens
    it was chosen over Tesseract 92-100% of the time when this confident, and
    running Tesseract as well (with every writing system tried when its script
    detection fails on a photo) took up to 25 s more.
    """
    if n is None or not n.words or n.mean_conf < NEURAL_FINAL_CONF:
        return False
    if sum(ch.isalnum() for ch in n.text) > NEURAL_FINAL_LETTERS:
        return False
    script = scripts.detect(n.text)[0]
    if script == "Latin":
        return wordsplit.word_share(n.text) >= 0.5 or max(latin_scores(n.text).values(), default=0) >= 3
    return script in ("Han", "Japanese") or n.mean_conf >= 95


def _language_from_neural(n: OcrOutput | None) -> str | None:
    """
    Tesseract's language for a page the network read confidently in Latin script
    and whose words name the language ("tur+eng" for Turkish or English), or None.
    """
    if n is None or n.mean_conf < NEURAL_FINAL_CONF or scripts.detect(n.text)[0] != "Latin":
        return None
    name = identify_language(n.text, n.lang, "Latin")
    if name in ("tur", "eng"):
        return usable_lang(DEFAULT_LANG)
    return name if name and is_installed(name) else None


def _auto_language(candidates: dict[str, np.ndarray], pre: PreprocessResult | None, psm: int,
                   tried: list[OcrOutput], neural_job=None) -> OcrOutput:
    """
    Automatic language choice:
      1. OSD names a script -> read with that script's languages.
      2. The writing system is verified: OSD misjudges small print, photos and
         handwriting (Turkish pages taken for Cyrillic or Arabic). Unless the
         first reading is Latin and confident, a part of the page is also read
         with the default Latin model (and, when unsure, with every common
         writing system); a clearly more confident model takes over.
      3. Han / Japanese -> Japanese and both Chinese models compete.
      4. Latin -> guess the language from the text, re-read with the top
         guesses, keep the most confident.
    """
    script = pre.script if pre is not None else None
    first_lang = (lang_for_script(script) if script else None) or usable_lang(DEFAULT_LANG)
    results = _pmap(lambda kv: run_tesseract(kv[1], lang=first_lang, psm=psm, variant=kv[0]), candidates.items())
    tried.extend(results)
    best = _best(results)
    image = candidates[best.variant]

    unsure = best.mean_conf < UNSURE_CONF or len(best.words) < 3
    settled = (unsure or script not in (None, "Latin")) and best.mean_conf < NEURAL_SKIP_CONF \
        and _neural_settles(neural_job)
    neural_latin = settled and scripts.detect(neural_job.result().text)[0] == "Latin"
    if neural_latin and script not in (None, "Latin"):
        # OSD named another script but the network read real Latin words: the
        # Latin model reads the page (no need to probe every writing system).
        reread = _pmap(lambda kv: run_tesseract(kv[1], lang=usable_lang(DEFAULT_LANG), psm=psm, variant=kv[0]),
                       candidates.items())
        tried.extend(reread)
        challenger = _best(reread)
        if challenger.mean_conf > best.mean_conf:
            best, script = challenger, "Latin"
            image = candidates[best.variant]
    if (script not in (None, "Latin") or unsure) and not settled:
        view = _probe_view(image)
        langs = [best.lang, usable_lang(DEFAULT_LANG)]
        if unsure:
            langs += [lang_for_script(n) for n in PROBE_SCRIPTS]
        langs = list(dict.fromkeys(l for l in langs if l))
        probes = _pmap(lambda lang: run_tesseract(view, lang=lang, psm=psm, variant=best.variant), langs)
        tried.extend(probes[1:])
        current = probes[0]
        # Mean confidence, not the usual score: a wrong script model turns one
        # word into many one-letter "words", which inflates a count-based score.
        viable = [r for r in probes if len(r.words) >= 2 and _plausible(r.text)]
        winner = max(viable, key=lambda r: r.mean_conf) if viable else current
        margin = 8 if current.mean_conf >= 60 else 5
        if winner.lang != best.lang and winner.mean_conf > current.mean_conf + margin:
            reread = _pmap(lambda kv: run_tesseract(kv[1], lang=winner.lang, psm=psm, variant=kv[0]),
                           candidates.items())
            tried.extend(reread)
            challenger = _best(reread)
            if challenger.mean_conf > best.mean_conf + 5 or challenger.score > best.score:
                best, script = challenger, _script_of_lang(winner.lang)
                image = candidates[best.variant]

    if script in CJK_SCRIPTS or best.lang in CJK_LANGS:
        return _try_languages(image, CJK_LANGS, best, psm, tried)
    # Refining the Latin language only matters if Tesseract's reading may be kept.
    if script in (None, "Latin") and best.words and (not settled or best.mean_conf >= 75):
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
        readings = _pmap(lambda kv, lang=lang: run_tesseract(kv[1], lang=lang, psm=psm, variant=kv[0]), list(images))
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
    # Coverage: a confident Tesseract reading that found only part of the text
    # (one line of three, typical for right-to-left and coloured text) loses to
    # a confident neural reading of all of it.
    def letters(r: OcrOutput) -> int:
        return sum(ch.isalnum() for ch in r.text)
    if neural_out.mean_conf >= 85 and letters(neural_out) >= 1.6 * letters(classic) + 10:
        return neural_out
    # A very confident neural reading that covers the text at least as fully is
    # kept over an equally sure Tesseract one: on photos (signs, screens, notes)
    # Tesseract's misses are cut-off words and lost Turkish letters.
    if neural_out.mean_conf >= 95 and neural_out.mean_conf >= classic.mean_conf \
            and letters(neural_out) >= letters(classic):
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
    mean = float(np.mean([w.conf for w in kept])) if kept else 0.0
    return OcrOutput(result.engine, result.variant, result.lang, compose_text(kept), kept, round(mean, 1))


_FOLD = str.maketrans("ıİşŞğĞçÇöÖüÜâÂîÎûÛ", "iIsSgGcCoOuUaAiIuU")
_EDGE_PUNCT = re.compile(r"^[\W_]+|[\W_]+$", re.UNICODE)
MAX_RESTORE_LINES = 40


def _fold(word: str) -> str:
    """Compare words ignoring Turkish/accented letters, case and surrounding punctuation."""
    return _EDGE_PUNCT.sub("", word).translate(_FOLD).casefold()


def compose_text(words: list[Word]) -> str:
    """Words -> text: one line per line id, a blank line between paragraphs ("block.par.line")."""
    lines: dict[str, list[str]] = {}
    for w in words:
        lines.setdefault(w.line_id, []).append(w.text)
    out: list[str] = []
    prev_par = None
    for line_id, parts in lines.items():
        par = line_id.rsplit(".", 1)[0]
        if prev_par is not None and par != prev_par:
            out.append("")
        out.append(" ".join(parts))
        prev_par = par
    return "\n".join(out).strip()


def _match_script(classic: OcrOutput | None, n: OcrOutput | None, colour: np.ndarray,
                  view: str) -> OcrOutput | None:
    """
    Keep the neural reading only if it is in the writing system the page is in.

    The multilingual network knows Latin, Greek, Chinese and Japanese. Shown
    Armenian or Georgian it still "reads" something, in Latin letters and with
    a confident score. When Tesseract read the page confidently in another
    writing system, the network gets a second chance with a model made for
    that script (Cyrillic, Arabic, Korean, Thai, Devanagari, ...); if there is
    none, its reading is dropped.
    """
    if classic is None or n is None or classic.mean_conf < 35:
        return n
    s_classic, share, _ = scripts.detect(classic.text)
    s_neural = scripts.detect(n.text)[0]
    if not s_classic or s_classic == s_neural or share < 0.6 or s_classic in ("Latin", "Han", "Japanese"):
        return n
    # The network read real words in Latin letters while Tesseract is only moderately
    # sure of another script: the page is Latin (OSD is often fooled by handwriting).
    real_words = s_neural == "Latin" and (wordsplit.word_share(n.text) >= 0.35
                                          or max(latin_scores(n.text).values(), default=0) >= 3)
    if real_words and n.mean_conf >= 80 and classic.mean_conf < 80:
        return n
    dedicated = neural.dedicated_models(s_classic)
    if dedicated:
        own = neural.run_neural(colour, variant=view, models=dedicated)
        if own is not None and (own.mean_conf >= 60 or not real_words):
            return own
    if s_classic in neural.READABLE or real_words:
        return n
    return None


def _read_neural(colour: np.ndarray | None, photo: np.ndarray | None, script: str | None, view: str) -> OcrOutput | None:
    """The neural reading of the preprocessed image, or of the photo as taken when that reads clearly more."""
    if colour is None:
        return neural.run_neural(photo, script, PHOTO)
    first = neural.run_neural(colour, script, view)
    if photo is None:
        return first
    second = neural.run_neural(photo, script, PHOTO)
    if second is not None and (first is None or second.score > 1.1 * first.score):
        return second
    return first


def _restore_letters(neural_out: OcrOutput, image: np.ndarray, psm_lang: str | None = None) -> OcrOutput:
    """
    Put back letters the neural recogniser does not know.

    The neural model reads handwriting far better than Tesseract, but it often
    takes a dotless ı for i ("Yarin" instead of "Yarın"). Each line it found
    is cropped and also read by Tesseract with the language's dictionary.
    Where both readings are the same word apart from such letters, Tesseract's
    spelling is used; everything else keeps the neural reading. The crops are
    read in parallel.
    """
    gray = image if image.ndim == 2 else cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    lang = psm_lang
    if lang is None:
        scores = latin_scores(neural_out.text)
        top = scores.most_common(1)
        lang = top[0][0] if top and top[0][1] >= STRONG_GUESS and is_installed(top[0][0]) else usable_lang(DEFAULT_LANG)
    h_img, w_img = gray.shape[:2]

    def crop_read(w: Word) -> list[str]:
        pad = max(4, w.h // 4)
        crop = gray[max(0, w.y - pad):min(h_img, w.y + w.h + pad), max(0, w.x - pad):min(w_img, w.x + w.w + pad)]
        if crop.size == 0:
            return []
        if crop.shape[0] < 48:
            crop = cv2.resize(crop, None, fx=48 / crop.shape[0], fy=48 / crop.shape[0], interpolation=cv2.INTER_CUBIC)
        return run_tesseract(crop, lang=lang, psm=7).text.split()

    # One Tesseract read per line (the box around the line's words).
    by_line: dict[str, list[int]] = {}
    for i, w in enumerate(neural_out.words):
        by_line.setdefault(w.line_id, []).append(i)
    groups = list(by_line.values())[:MAX_RESTORE_LINES]

    def line_box(idx: list[int]) -> Word:
        ws = [neural_out.words[i] for i in idx]
        x0, y0 = min(w.x for w in ws), min(w.y for w in ws)
        x1, y1 = max(w.x + w.w for w in ws), max(w.y + w.h for w in ws)
        return Word("", 0, x0, y0, x1 - x0, y1 - y0, ws[0].line_id)

    readings = _pmap(lambda idx: crop_read(line_box(idx)), groups)
    changed = False
    new_words = list(neural_out.words)
    for idx, tess_tokens in zip(groups, readings):
        pool: dict[str, list[str]] = {}
        for tok in tess_tokens:
            pool.setdefault(_fold(tok), []).append(tok)
        for i in idx:
            w = new_words[i]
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
            new_words[i] = Word(" ".join(out_tokens), w.conf, w.x, w.y, w.w, w.h, w.line_id)
    if not changed:
        return neural_out
    return OcrOutput(neural_out.engine, neural_out.variant, neural_out.lang, compose_text(new_words),
                     new_words, neural_out.mean_conf)


# Writing system -> the language to name when the text itself gives no better clue.
SCRIPT_LANGUAGE = {
    "Cyrillic": "rus", "Arabic": "ara", "Greek": "ell", "Hebrew": "heb", "Devanagari": "hin",
    "Bengali": "ben", "Thai": "tha", "Georgian": "kat", "Armenian": "hye", "Han": "chi_sim",
    "Japanese": "jpn", "Hangul": "kor", "Tamil": "tam", "Telugu": "tel", "Kannada": "kan",
    "Malayalam": "mal", "Gujarati": "guj", "Gurmukhi": "pan", "Oriya": "ori", "Sinhala": "sin",
    "Lao": "lao", "Khmer": "khm", "Myanmar": "mya", "Tibetan": "bod", "Ethiopic": "amh",
    "Syriac": "syr", "Thaana": "div", "Mongolian": "mon", "Cherokee": "chr",
}


def identify_language(text: str, model: str, script: str | None, explicit: bool = False) -> str | None:
    """
    The language of the text, as a single code.

    A reading made with one language model ("deu") is that language. Readings
    made with several ("tur+eng"), a script model or the neural engine are
    named from the text: letters and function words for Latin text, letters
    that only one language uses for Cyrillic and Arabic script.
    """
    plain = [p for p in model.split("+") if p and "/" not in p]
    single = plain[0] if len(plain) == 1 and not model.startswith(("neural/", "script/")) else None
    if single and (explicit or script not in (None, "Latin")):
        return single
    if script in (None, "Latin"):
        # Automatic mode picks the Latin model by OCR confidence, which can favour a
        # neighbour ("por" for a Turkish sign); the words themselves decide the name.
        top = latin_scores(text).most_common(1)
        top_lang, top_score = top[0] if top else (None, 0.0)
        evidence = wordsplit.evidence(text)
        # Two letters only Turkish writes; or Turkish words, unless another
        # language has more function words (ü and ö alone say nothing: German
        # and Swedish have them too).
        if top_lang in ("tur", "aze") and top_score >= 0.8:
            return "tur"
        fw = function_words(text)
        # Mostly common Turkish (or English) words, and fewer than two function words
        # of another language: "Yapay zekâ a ve görüntü" is not Czech, "No smoking" not Spanish.
        tr_share, en_share = turkish.word_shares(turkish.fix_letters(text))  # "ECZANESÍ" counts as "ECZANESİ"
        others = fw.get(top_lang, 0) * len(WORDS.findall(text)) / 10 if top_lang else 0
        if tr_share >= 0.5 and others <= 2:
            return "tur"
        if evidence == "tur" and fw.get(top_lang, 0) <= fw.get("tur", 0):
            return "tur"
        if en_share >= 0.6 and tr_share < 0.2 and (top_lang == "eng" or others < 2):
            return "eng"
        # Some Turkish words and nothing that names another language: Turkish read
        # badly (handwriting), which the letter restorer and speller then help.
        if tr_share >= 0.15 and tr_share > en_share and others < 2:
            return "tur"
        if top_score >= STRONG_GUESS:
            return top_lang
        # Too little to tell: Turkish or English words, else no name rather than a guess.
        return evidence
    if script == "Cyrillic":
        if re.search("[іїєґІЇЄҐ]", text):
            return "ukr"
        if re.search("[ўЎ]", text):
            return "bel"
        if re.search("[ђћџљњЂЋЏЉЊ]", text):
            return "srp"
        if re.search("[ңәғқөұүһҢӘҒҚӨҰҮҺ]", text):
            return "kaz"
        return "bul" if "bul" in plain and not re.search("[ыэЫЭ]", text) else "rus"
    if script == "Arabic":
        if re.search("[ٹڈڑںےۓ]", text):
            return "urd"
        if re.search("[پچژگ]", text) or "fas" in plain and not re.search("[ةى]", text):
            return "fas"
        return "ara"
    if script == "Han" and "chi_tra" in plain:
        return "chi_tra"
    return SCRIPT_LANGUAGE.get(script)


def _name_language(result: OcrOutput, explicit: str | None) -> OcrOutput:
    """Give a neural reading (lang "neural/...") the name of the language it read."""
    if result.engine != "neural" or not result.lang.startswith("neural/"):
        return result
    lang = explicit or identify_language(result.text, result.lang, scripts.detect(result.text)[0])
    if not lang:
        return result
    return OcrOutput(result.engine, result.variant, lang, result.text, result.words, result.mean_conf)


def script_info(text: str, model: str, explicit: bool = False) -> dict:
    """Writing system and language of a reading, for the response."""
    script, share, others = scripts.detect(text)
    lang = identify_language(text, model, script, explicit) or (model if explicit else "")
    return {
        "script": script,
        "script_name": {"tr": scripts.display(script, "tr"), "en": scripts.display(script, "en")},
        "other_scripts": others,
        "language": lang,
        "language_name": {"tr": display_name(lang, "tr"), "en": display_name(lang, "en")},
    }


def _looks_turkish(text: str, lang_hint: str | None) -> bool:
    """Is this (possibly unaccented) Latin text Turkish? Decides whether letters are restored."""
    if lang_hint and "tur" not in lang_hint.split("+") and lang_hint not in (AUTO, DEFAULT_LANG):
        return False
    if lang_hint == "tur":
        return True
    named = identify_language(text, "neural/multi", "Latin")  # the name the result will carry
    if named:
        return named == "tur"
    scores = latin_scores(text)
    if not scores:
        return wordsplit.evidence(text) != "eng"  # no evidence either way: Litera's default language
    top, value = scores.most_common(1)[0]
    return top in ("tur", "aze") or scores.get("tur", 0.0) >= 0.8 * value


# CJK punctuation the multilingual network sometimes writes inside Latin text.
_CJK_PUNCT = str.maketrans({"一": "-", "—": "-", "。": ".", "，": ",", "：": ":", "；": ";", "（": "(", "）": ")",
                            "！": "!", "？": "?", "「": '"', "」": '"', "、": ","})
_LONE_CJK = re.compile(r"(?<![\u3040-\u30ff\u4e00-\u9fff])[\u3040-\u30ff\u4e00-\u9fff](?![\u3040-\u30ff\u4e00-\u9fff])")


def _latin_cleanup(text: str) -> str:
    """In Latin text: CJK punctuation to its Latin form, lone CJK characters (noise) removed."""
    return re.sub(r"  +", " ", _LONE_CJK.sub("", text.translate(_CJK_PUNCT)))


def _turkish_letters(result: OcrOutput, lang_hint: str | None) -> OcrOutput:
    """
    Polish a neural reading of Latin text: CJK punctuation noise is cleaned,
    and for Turkish, lost word gaps are put back and ı ş ğ restored.
    """
    if result.engine != "neural" or scripts.detect(result.text)[0] not in (None, "Latin"):
        return result
    turkish_text = turkish.available() and _looks_turkish(result.text, lang_hint)
    # Word gaps are only put back with positive evidence of the language: words
    # of it in the text, or the language chosen in the interface.
    split_lang = lang_hint if lang_hint in ("tur", "eng") else wordsplit.evidence(result.text)
    if split_lang is None and turkish_text:
        top = latin_scores(result.text).most_common(1)  # Turkish letters (ı ş ğ) are evidence too
        split_lang = "tur" if top and top[0][0] in ("tur", "aze") and top[0][1] >= STRONG_GUESS else None

    def polish(t: str) -> str:
        t = _latin_cleanup(t)
        if turkish_text:
            t = turkish.fix_letters(t)
        if split_lang:
            t = wordsplit.split_text(t, split_lang)
        return turkish.restore(t) if turkish_text else t

    words = [Word(polish(w.text), w.conf, w.x, w.y, w.w, w.h, w.line_id) for w in result.words]
    words = [w for w in words if w.text.strip()]
    text = compose_text(words)
    if text == result.text:
        return result
    return OcrOutput(result.engine, result.variant, result.lang, text, words, result.mean_conf)


def _reading_order(result: OcrOutput) -> OcrOutput:
    """
    Lines top to bottom when the text is a single column.

    On signs and photos Tesseract's layout analysis sometimes makes the first
    line a block of its own and lists it last. When every line overlaps the
    others horizontally (no columns), lines are put in order of their height
    on the image. Multi-column pages keep Tesseract's order.
    """
    if result.engine != "tesseract" or len(result.words) < 2:
        return result
    boxes: dict[str, list[int]] = {}
    for w in result.words:
        b = boxes.setdefault(w.line_id, [w.x, w.y, w.x + w.w, w.y + w.h])
        b[0], b[1], b[2], b[3] = min(b[0], w.x), min(b[1], w.y), max(b[2], w.x + w.w), max(b[3], w.y + w.h)
    lines = list(boxes)
    if len(lines) < 2 or len(lines) > 60:
        return result
    for i, a in enumerate(lines):
        for b in lines[i + 1:]:
            ba, bb = boxes[a], boxes[b]
            overlap = min(ba[2], bb[2]) - max(ba[0], bb[0])
            if overlap < 0.3 * min(ba[2] - ba[0], bb[2] - bb[0]):
                return result  # side by side: columns or a table
    order = sorted(lines, key=lambda lid: boxes[lid][1])
    if order == lines:
        return result
    rank = {lid: i for i, lid in enumerate(order)}
    words = sorted(result.words, key=lambda w: rank[w.line_id])
    return OcrOutput(result.engine, result.variant, result.lang, compose_text(words), words, result.mean_conf)


def _turkish_tesseract(result: OcrOutput, auto: bool) -> OcrOutput:
    """Tesseract's Turkish model still drops a letter now and then ("yerustunde")."""
    if result.engine != "tesseract" or not turkish.available() or "tur" not in result.lang.split("+"):
        return result
    if auto:
        top = latin_scores(result.text).most_common(1)
        if not top or top[0][0] not in ("tur", "aze") or top[0][1] < STRONG_GUESS:
            return result
    words = [Word(turkish.restore(w.text, keep_known=True), w.conf, w.x, w.y, w.w, w.h, w.line_id)
             for w in result.words]
    if all(a.text == b.text for a, b in zip(words, result.words)):
        return result
    return OcrOutput(result.engine, result.variant, result.lang, compose_text(words), words, result.mean_conf)


_TR_ONLY = str.maketrans({"İ": "I", "ı": "i"})


def _drop_turkish_dots(result: OcrOutput, language: str | None) -> OcrOutput:
    """
    "TERMİNAL" in an English receipt: the Turkish model that reads alongside
    English sometimes writes İ or ı for I and i. When the text is not Turkish
    (or Azerbaijani) and has no other Turkish letters, they are put back.
    """
    if language in ("tur", "aze") or not re.search("[İı]", result.text) or re.search("[ğĞşŞ]", result.text):
        return result
    words = [Word(w.text.translate(_TR_ONLY), w.conf, w.x, w.y, w.w, w.h, w.line_id) for w in result.words]
    return OcrOutput(result.engine, result.variant, result.lang, result.text.translate(_TR_ONLY), words,
                     result.mean_conf)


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
    candidate = pre.light if pre.inverted or img.ndim == 2 else brighten_colour(pre.color)
    best = None
    if opts.engine in ("auto", "neural"):
        best = neural.run_neural(candidate, script=script, variant="frame", fast=True)
    if opts.lang == AUTO and script is None and (best is None or best.mean_conf < 75):
        # Not Latin, Chinese or Japanese? OSD names the writing system of the frame,
        # and that script's own models read it. The client then sends it as a hint.
        osd = detect_orientation(pre.gray)
        if osd is not None and osd.script not in (None, "Latin") and osd.script_conf >= 0.5:
            script = osd.script
            dedicated = neural.dedicated_models(script) if opts.engine != "classic" else []
            alt = neural.run_neural(candidate, variant="frame", models=dedicated) if dedicated else None
            if alt is not None and (best is None or alt.score > best.score):
                best = alt
    if opts.engine == "classic" or best is None or best.mean_conf < 75:
        lang = usable_lang(opts.lang) if opts.lang != AUTO else (
            (lang_for_script(script) if script else None) or usable_lang(DEFAULT_LANG))
        classic = _confident_only(run_tesseract(pre.binary, lang=lang, psm=opts.psm, variant="frame"))
        best = classic if opts.engine == "classic" else _choose_engine(classic, best)
    if best is not None and best.engine == "neural":
        explicit = None if opts.lang == AUTO else usable_lang(opts.lang)
        best = _name_language(_turkish_letters(_confident_only(best, min_conf=50), explicit), explicit)
    text = _tidy(best.text, best.lang) if best else ""
    info = script_info(text, best.lang, explicit=opts.lang != AUTO) if best and text else {}
    if info:
        best = _drop_turkish_dots(OcrOutput(best.engine, best.variant, best.lang, text, best.words, best.mean_conf),
                                  info["language"])
        text = best.text
    return {
        "text": text,
        "language": info.get("language", ""),
        "language_name": info.get("language_name", {}),
        "script": info.get("script"),
        "script_name": info.get("script_name", {}),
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
                         orientation=detect_orientation if opts.lang == AUTO or opts.psm != 7 else None,
                         verify_rotation=_rotation_helps)
        candidates = {"gray": pre.gray, "binary": pre.binary, "light": pre.light}
    else:
        candidates = {"raw": cv2.cvtColor(normalize_size(img), cv2.COLOR_BGR2GRAY)}
    t_pre = time.perf_counter()

    auto = opts.lang == AUTO
    results: list[OcrOutput] = []
    best: OcrOutput | None = None
    view = "light" if "light" in candidates else next(iter(candidates))

    # The neural engine reads the colour image (same geometry as the
    # candidates) in the background while Tesseract works.
    neural_job = None
    colour = brighten_colour(pre.color if pre is not None and pre.color is not None else normalize_size(img))
    # The network finds and straightens each line itself. When preprocessing
    # cropped or turned the photo, it also reads the photo as it was taken: a
    # wrong page outline or skew (a shadow edge taken for the paper's) then costs nothing.
    photo = None
    if pre is not None and (pre.document_found or abs(pre.skew_angle) > 0.5 or pre.rotation):
        photo = brighten_colour(normalize_size(img))
    # Only straightened, not cropped or turned: the network straightens each line
    # itself, so it reads just the photo as taken (one reading instead of two).
    photo_only = photo is not None and not pre.document_found and not pre.rotation
    if opts.engine != "classic" and neural.available():
        neural_job = _POOL.submit(_read_neural, None if photo_only else colour, photo,
                                  pre.script if pre else None, view)

    # The network reads first: when its reading is final, Tesseract is not run.
    final = opts.engine == "auto" and neural_job is not None and _neural_suffices(neural_job.result())
    if opts.engine != "neural" and not final:
        known = _language_from_neural(neural_job.result()) if auto and neural_job is not None else None
        if known:
            # The network read the page confidently and its words name the language:
            # Tesseract reads with that language at once, without trying others first.
            results = _pmap(lambda kv: run_tesseract(kv[1], lang=known, psm=opts.psm, variant=kv[0]),
                            candidates.items())
            best = _refine_layout(candidates, _best(results), opts.psm, results)
        elif auto and candidates[view].size > LARGE_PAGE:
            # A full page: language and image variant are decided on its inkiest
            # part, then the page is read once per the two best variants. Same
            # decisions, a fraction of the Tesseract runs.
            y, x, h, w = _probe_window(candidates[view])
            crops = {k: v[y:y + h, x:x + w] for k, v in candidates.items()}
            decided = _auto_language(crops, pre, opts.psm, results, neural_job)
            ranked = sorted(candidates, key=lambda k: k != decided.variant)[:2]
            finals = _pmap(lambda k: run_tesseract(candidates[k], lang=decided.lang, psm=opts.psm, variant=k),
                           ranked)
            results.extend(finals)
            best = _refine_layout(candidates, _best(finals), opts.psm, results)
        elif auto:
            best = _auto_language(candidates, pre, opts.psm, results, neural_job)
            best = _refine_layout(candidates, best, opts.psm, results)
        else:
            lang = usable_lang(opts.lang)
            results = _pmap(lambda kv: run_tesseract(kv[1], lang=lang, psm=opts.psm, variant=kv[0]),
                            candidates.items())
            best = _refine_layout(candidates, _best(results), opts.psm, results)

    n = neural_job.result() if neural_job is not None else None
    views = {**candidates, PHOTO: photo if photo is not None else colour}
    if opts.engine == "auto":
        n = _match_script(best, n, views[n.variant] if n is not None else colour, n.variant if n is not None else view)
    if n is not None:
        results.append(n)
        best = n if opts.engine == "neural" else _choose_engine(best, n)
        if best is n:
            explicit = None if auto else usable_lang(opts.lang)
            if _looks_turkish(n.text, explicit):
                best = _restore_letters(n, views[n.variant], explicit or usable_lang(DEFAULT_LANG))
            best = _name_language(_turkish_letters(best, explicit), explicit)
    if best is None:  # neural-only request without the neural engine installed
        best = _best(_pmap(lambda kv: run_tesseract(kv[1], lang=usable_lang(DEFAULT_LANG), psm=opts.psm,
                                                    variant=kv[0]), candidates.items()))
    if best.engine == "tesseract":
        best = _turkish_tesseract(_reading_order(best), auto)
    best.text = _tidy(best.text, best.lang)
    t_ocr = time.perf_counter()

    info = script_info(best.text, best.lang, explicit=not auto)
    best = _drop_turkish_dots(best, info["language"])
    page = {
        "text": best.text,
        "engine": best.engine,
        "model": best.lang,
        **info,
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
        "image_size": {"width": int(views[best.variant].shape[1]), "height": int(views[best.variant].shape[0])},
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
        page["view_image"] = encode_image(views[best.variant], max_side=1600)
        page["steps"] = [] if pre is None else [
            {"key": s.key, "ms": round(s.ms), "params": s.params, "image": encode_image(s.image)}
            for s in pre.steps
        ]
        # How the network read it: text found, line regions cut out, lines read.
        page["steps"] += [{"key": key, "ms": round(ms), "params": params, "image": encode_image(picture, max_side=900)}
                          for key, ms, params, picture in (neural.step_pictures(n) if n is not None else [])]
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
    info = script_info(text, pages[0]["model"], explicit=not pages[0]["auto_language"]) if len(pages) > 1 else {
        k: pages[0][k] for k in ("script", "script_name", "other_scripts", "language", "language_name")}
    return {
        "text": text,
        "page_count": len(pages),
        "word_count": words,
        "mean_confidence": round(mean, 1),
        **info,
        "auto_language": pages[0]["auto_language"],
        "timings_ms": {"total": round((time.perf_counter() - t0) * 1000)},
        "pages": pages,
    }


def run_ocr(image: bytes | np.ndarray, options: OcrOptions | None = None) -> dict:
    """Single image convenience wrapper (used by tests and the benchmark)."""
    img = load_image(image) if isinstance(image, (bytes, bytearray)) else image
    return read_page(img, options or OcrOptions())
