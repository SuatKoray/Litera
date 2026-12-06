"""
Writing system of a text, from the Unicode blocks of its letters.

Tesseract's OSD guesses the script from the image before reading; this looks
at what was actually read, which also works for the neural engine and for
short texts where OSD has too little to go on.
"""

from __future__ import annotations

import bisect
from collections import Counter

# (first code point, last code point, script). Sorted by first code point.
_RANGES = sorted([
    (0x0041, 0x005A, "Latin"), (0x0061, 0x007A, "Latin"), (0x00C0, 0x024F, "Latin"),
    (0x1E00, 0x1EFF, "Latin"), (0x2C60, 0x2C7F, "Latin"), (0xA720, 0xA7FF, "Latin"), (0xFF21, 0xFF5A, "Latin"),
    (0x0370, 0x03FF, "Greek"), (0x1F00, 0x1FFF, "Greek"),
    (0x0400, 0x052F, "Cyrillic"), (0x2DE0, 0x2DFF, "Cyrillic"), (0xA640, 0xA69F, "Cyrillic"),
    (0x0530, 0x058F, "Armenian"),
    (0x0590, 0x05FF, "Hebrew"), (0xFB1D, 0xFB4F, "Hebrew"),
    (0x0600, 0x06FF, "Arabic"), (0x0750, 0x077F, "Arabic"), (0x08A0, 0x08FF, "Arabic"),
    (0xFB50, 0xFDFF, "Arabic"), (0xFE70, 0xFEFF, "Arabic"),
    (0x0700, 0x074F, "Syriac"), (0x0780, 0x07BF, "Thaana"),
    (0x0900, 0x097F, "Devanagari"), (0x0980, 0x09FF, "Bengali"), (0x0A00, 0x0A7F, "Gurmukhi"),
    (0x0A80, 0x0AFF, "Gujarati"), (0x0B00, 0x0B7F, "Oriya"), (0x0B80, 0x0BFF, "Tamil"),
    (0x0C00, 0x0C7F, "Telugu"), (0x0C80, 0x0CFF, "Kannada"), (0x0D00, 0x0D7F, "Malayalam"),
    (0x0D80, 0x0DFF, "Sinhala"), (0x0E00, 0x0E7F, "Thai"), (0x0E80, 0x0EFF, "Lao"),
    (0x0F00, 0x0FFF, "Tibetan"), (0x1000, 0x109F, "Myanmar"), (0x10A0, 0x10FF, "Georgian"),
    (0x1C90, 0x1CBF, "Georgian"), (0x1100, 0x11FF, "Hangul"), (0x3130, 0x318F, "Hangul"),
    (0xAC00, 0xD7AF, "Hangul"), (0x1200, 0x139F, "Ethiopic"), (0x13A0, 0x13FF, "Cherokee"),
    (0x1400, 0x167F, "Canadian_Aboriginal"), (0x1780, 0x17FF, "Khmer"), (0x1800, 0x18AF, "Mongolian"),
    (0x3040, 0x309F, "Hiragana"), (0x30A0, 0x30FF, "Katakana"), (0x31F0, 0x31FF, "Katakana"),
    (0xFF66, 0xFF9F, "Katakana"),
    (0x3400, 0x4DBF, "Han"), (0x4E00, 0x9FFF, "Han"), (0xF900, 0xFAFF, "Han"), (0x20000, 0x2FA1F, "Han"),
])
_STARTS = [r[0] for r in _RANGES]

# Short names for the interface (English, Turkish).
NAMES: dict[str, tuple[str, str]] = {
    "Latin": ("Latin", "Latin"),
    "Cyrillic": ("Cyrillic", "Kiril"),
    "Greek": ("Greek", "Yunan"),
    "Armenian": ("Armenian", "Ermeni"),
    "Georgian": ("Georgian", "Gürcü"),
    "Hebrew": ("Hebrew", "İbrani"),
    "Arabic": ("Arabic", "Arap"),
    "Syriac": ("Syriac", "Süryani"),
    "Thaana": ("Thaana", "Thaana"),
    "Devanagari": ("Devanagari", "Devanagari"),
    "Bengali": ("Bengali", "Bengal"),
    "Gurmukhi": ("Gurmukhi", "Gurmukhi"),
    "Gujarati": ("Gujarati", "Gucerat"),
    "Oriya": ("Odia", "Oriya"),
    "Tamil": ("Tamil", "Tamil"),
    "Telugu": ("Telugu", "Telugu"),
    "Kannada": ("Kannada", "Kannada"),
    "Malayalam": ("Malayalam", "Malayalam"),
    "Sinhala": ("Sinhala", "Sinhala"),
    "Thai": ("Thai", "Tay"),
    "Lao": ("Lao", "Lao"),
    "Tibetan": ("Tibetan", "Tibet"),
    "Myanmar": ("Myanmar", "Myanmar"),
    "Khmer": ("Khmer", "Khmer"),
    "Mongolian": ("Mongolian", "Moğol"),
    "Ethiopic": ("Ethiopic", "Etiyopya"),
    "Cherokee": ("Cherokee", "Çeroki"),
    "Canadian_Aboriginal": ("Canadian syllabics", "Kanada hece yazısı"),
    "Hangul": ("Korean Hangul", "Korece Hangıl"),
    "Japanese": ("Japanese (kana + kanji)", "Japonca (kana + kanji)"),
    "Han": ("Chinese characters", "Çin karakterleri"),
}


def char_script(ch: str) -> str | None:
    cp = ord(ch)
    i = bisect.bisect_right(_STARTS, cp) - 1
    if i >= 0 and _RANGES[i][0] <= cp <= _RANGES[i][1]:
        return _RANGES[i][2]
    return None


def script_counts(text: str) -> Counter:
    counts: Counter = Counter()
    for ch in text:
        if ch.isalpha():
            s = char_script(ch)
            if s:
                counts[s] += 1
    return counts


def detect(text: str) -> tuple[str | None, float, list[str]]:
    """
    Main writing system of `text`: (script, share 0-1, other scripts with at
    least 10 % of the letters). Japanese is kana mixed with Han; Han alone is
    Chinese. Returns (None, 0, []) when the text has no letters.
    """
    counts = script_counts(text)
    kana = counts.pop("Hiragana", 0) + counts.pop("Katakana", 0)
    if kana:
        counts["Japanese"] += kana + counts.pop("Han", 0)
    total = sum(counts.values())
    if not total:
        return None, 0.0, []
    (main, n), *rest = counts.most_common()
    others = [s for s, c in rest if c >= 0.1 * total]
    return main, round(n / total, 3), others


def display(script: str | None, lang: str = "tr") -> str:
    if not script:
        return ""
    return NAMES.get(script, (script, script))[1 if lang == "tr" else 0]
