"""
Accuracy metrics.

CER (character error rate) and WER (word error rate) are the standard OCR
metrics:  error = (insertions + deletions + substitutions) / reference length
"""

from __future__ import annotations

import re
import unicodedata


def _levenshtein(a: list | str, b: list | str) -> int:
    if len(a) < len(b):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def normalize_text(text: str) -> str:
    """Collapse whitespace and normalise Unicode (case is kept)."""
    text = unicodedata.normalize("NFC", text)
    return re.sub(r"\s+", " ", text).strip()


def cer(reference: str, hypothesis: str) -> float:
    ref, hyp = normalize_text(reference), normalize_text(hypothesis)
    if not ref:
        return 0.0 if not hyp else 1.0
    return _levenshtein(ref, hyp) / len(ref)


def wer(reference: str, hypothesis: str) -> float:
    ref, hyp = normalize_text(reference).split(), normalize_text(hypothesis).split()
    if not ref:
        return 0.0 if not hyp else 1.0
    return _levenshtein(ref, hyp) / len(ref)


def accuracy(reference: str, hypothesis: str) -> float:
    """Character accuracy in percent (100 - CER%), floored at 0."""
    return max(0.0, 1.0 - cer(reference, hypothesis)) * 100
