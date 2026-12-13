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


_EDGE_PUNCT = re.compile(r"^[\W_]+|[\W_]+$")


def tokens(text: str, chars: bool = False) -> list[str]:
    """Words without surrounding punctuation (NFKC, case kept), or letters for unspaced scripts."""
    text = unicodedata.normalize("NFKC", text)
    if chars:
        return [ch for ch in text if ch.isalnum()]
    return [w for w in (_EDGE_PUNCT.sub("", t) for t in text.split()) if w]


def bag_f1(reference: str, hypothesis: str, chars: bool = False) -> float:
    """
    F1 of matching words (order ignored), in percent.

    Reading order differs between OCR engines on multi-column pages and tables,
    which makes CER punish correct text; this counts how many words were read
    exactly right and how many extra words appeared.
    """
    from collections import Counter

    ref, hyp = Counter(tokens(reference, chars)), Counter(tokens(hypothesis, chars))
    if not ref and not hyp:
        return 100.0
    match = sum((ref & hyp).values())
    if not match:
        return 0.0
    p, r = match / sum(hyp.values()), match / sum(ref.values())
    return 200 * p * r / (p + r)


def bag_recall(reference: str, hypothesis: str, chars: bool = False) -> float:
    """
    Share of the reference words read exactly right (order ignored), in percent.
    For pictures whose reference names only some of the text (the big words of
    a shop sign, not the small print): extra text read is not counted against.
    """
    from collections import Counter

    ref, hyp = Counter(tokens(reference, chars)), Counter(tokens(hypothesis, chars))
    if not ref:
        return 100.0
    return 100 * sum((ref & hyp).values()) / sum(ref.values())
