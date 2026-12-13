"""
Putting back spaces that a reading lost.

Handwriting is often written with tight word gaps, and the neural recogniser
then returns "Yazarlarbukoşulların" for "Yazarlar bu koşulların". A long token
that is not a word, but splits completely into known words, is split.

Turkish and English are handled, with word lists taken from Tesseract's own
models (about 222,000 Turkish and 166,000 English forms). A Turkish list cannot
hold every form of an agglutinative language, so a Turkish token is also checked
against morphology first: a known stem followed only by suffixes
("kitap+lar+ımız+da+ki+ler") is a word and is never split. Among the possible
splits the one with the fewest pieces wins ("merhabadünya" is "merhaba dünya",
not "merhaba dün ya"), then the one with longer pieces.
"""

from __future__ import annotations

import functools
import gzip
import pathlib
import re

from . import turkish

DATA = pathlib.Path(__file__).resolve().parent.parent / "data"
FILES = {"tur": "tr_words.txt.gz", "eng": "en_words.txt.gz"}
WORD_LISTS = FILES
# Short words a piece may be; any other piece must have at least 3 letters,
# which keeps "split into fragments" from ever being the easy answer.
SHORT = {
    "tur": {"bu", "şu", "ve", "de", "da", "ki", "mi", "mı", "mu", "mü", "ne", "en", "ya", "ile", "bir", "her",
            "ben", "sen", "biz", "siz", "onu", "ona", "var", "yok", "çok", "az", "iki", "üç", "beş", "on", "yüz",
            "bin", "gün", "yıl", "ay", "su", "iş", "ev", "yer", "şey", "sağ", "sol", "ön", "son", "ilk", "tek",
            "ama", "hem", "hiç", "pek", "göz", "yol", "kim", "dün", "ise", "yeni", "eski", "olan", "gibi"},
    "eng": {"a", "i", "an", "of", "to", "in", "on", "at", "by", "is", "it", "be", "we", "he", "me", "my", "no",
            "so", "do", "go", "up", "us", "or", "as", "if", "am", "the", "and", "for", "you", "are", "was", "his",
            "her", "our", "its", "not", "but", "all", "can", "has", "had", "one", "two", "few", "new", "with"},
}
MIN_LEN = 10     # shorter tokens are left alone
# Turkish suffixes (with the vowel and consonant variants of each), any chain of them.
_SUFFIXES = re.compile(r"""(?:
    l[ae]r | [ıiuü]?n?[ıiuü]n | n?[dt][ae]n? | n?[dt][ae]ki | [yn]?[ae] | [ys]?[ıiuü] | [ıiuü]?m[ıiuü]z | [ıiuü]n[ıiuü]z
    | [ıiuü]?m | s[ıiuü] | m[ıiuü]ş | [dt][ıiuü]r | [ıiuü]l | [ıiuü]n | m[ae]k? | m[ae]s[ıiuü] | [dt][ıiuü]k?
    | [ıiuü]?yor | [ya]?[ae]c[ae]k | [ae]r | [ıiuü]r | l[ae] | [cç][ae] | l[ıiuü]k | s[ıiuü]z | [cç][ıiuü]
    | ken | [ıiuü]?p | [ae]r[ae]k | y?[ae]n | [ıiuü]ş | [ıiuü]?ş | [cç][ıiuü]k | l[ıiuü] | m[ae]z | [ıiuü]?k
    | [ıiuü]?l[ae]r | sin | s[ıiuü]n | y[ıiuü]z | d[ıiuü]m | t[ıiuü] | [ıiuü]t | t
)+$""", re.VERBOSE)
_TOKEN = re.compile(r"[^\W\d_]+", re.UNICODE)
_VOWEL = re.compile(r"[aeıioöuüyâîû]")


def _lower(word: str, lang: str) -> str:
    return turkish.lower_tr(word) if lang == "tur" else word.lower()


@functools.lru_cache(maxsize=4)
def lexicon(lang: str) -> frozenset[str]:
    try:
        with gzip.open(DATA / WORD_LISTS[lang], "rt", encoding="utf-8") as f:
            words = {_lower(w, lang) for w in f.read().split()}
    except (KeyError, OSError):
        return frozenset()
    return frozenset(words)


def _glued(piece: str, lang: str) -> bool:
    """Two function words written together ("atthe", "afew"): web word lists are full of them."""
    short = SHORT[lang]
    return any(piece[:i] in short and piece[i:] in short for i in range(1, len(piece)))


def _known(piece: str, lang: str, words: frozenset[str]) -> bool:
    # Turkish word lists hold many 3-letter fragments ("sma", "plm"); a piece
    # shorter than 4 letters must be a known short word.
    if len(piece) < (4 if lang == "tur" else 3) and piece not in SHORT[lang]:
        return False
    if lang == "eng" and piece not in SHORT[lang] and len(piece) <= 6 and _glued(piece, lang):
        return False
    if piece not in SHORT[lang] and not _VOWEL.search(piece):  # "plm", "dst": fragments, not words
        return False
    if piece in words:
        return True
    # Turkish pieces may still lack ı ş ğ (restored afterwards).
    return lang == "tur" and turkish.fold(piece) in turkish._lexicon()[1]


def is_inflected(low: str, words: frozenset[str]) -> bool:
    """A known stem (4+ letters) followed only by Turkish suffixes."""
    folded = turkish.fold(low)
    for cut in range(len(low) - 1, 3, -1):
        stem, rest = low[:cut], folded[cut:]
        if (stem in words or turkish.fold(stem) in turkish._lexicon()[1]) and _SUFFIXES.match(rest):
            return True
    return False


def split_word(word: str, lang: str) -> str:
    """The word with spaces put back, or unchanged when no complete split exists."""
    words = lexicon(lang)
    low = _lower(word, lang)
    if len(word) < MIN_LEN or not words or len(low) != len(word) or _known(low, lang, words):
        return word
    if lang == "tur" and (turkish.fold(low) in turkish._lexicon()[1] or is_inflected(low, words)
                          or word.lower() in lexicon("eng")):  # an English term in Turkish text
        return word
    n = len(low)
    # best[i] = (cost, pieces, cut positions) of the cheapest split of low[:i]
    best: list[tuple[tuple[int, int], int, list[int]] | None] = [None] * (n + 1)
    best[0] = ((0, 0), 0, [])
    for i in range(1, n + 1):
        for j in range(max(0, i - 24), i):
            piece = low[j:i]
            if best[j] is None or not _known(piece, lang, words):
                continue
            # Fewest pieces wins; among equal splits, the one with longer, more even
            # pieces (sum of squared lengths): "send the slides to", not "send thes lid esto".
            cost = (best[j][0][0] + 1, best[j][0][1] - len(piece) ** 2)
            if best[i] is None or cost < best[i][0]:
                best[i] = (cost, best[j][1] + 1, best[j][2] + [i])
    if best[n] is None or best[n][1] < 2 or best[n][1] > max(2, n // 3):
        return word
    cuts = [0] + best[n][2]
    return " ".join(word[a:b] for a, b in zip(cuts, cuts[1:]))


def split_text(text: str, lang: str) -> str:
    if lang not in FILES or not lexicon(lang):
        return text
    return _TOKEN.sub(lambda m: split_word(m.group(0), lang), text)


def word_share(text: str) -> float:
    """
    Share of the letters in words (3+ letters) that are Turkish or English words. A real
    reading, even one with mistakes, scores well above 0.3; letters invented
    for a script the reader does not know ("nL hnuynluputnny") score near 0.
    """
    tokens = [t for t in _TOKEN.findall(text) if len(t) >= 3]  # the lists hold many 2-letter fragments
    if not tokens:
        return 0.0
    tr, en = lexicon("tur"), lexicon("eng")
    folded = turkish._lexicon()[1]
    known = sum(len(t) for t in tokens if turkish.lower_tr(t) in tr or t.lower() in en
                or turkish.fold(turkish.lower_tr(t)) in folded)
    return known / sum(len(t) for t in tokens)


_EN_SPELLING = re.compile(r"[qwx]|th|sh|ch|ph|gh|ck|ee|oo|ou|ea|(?:ing|ed|ly|ry|tion|ness|ment|ous|ght)$"
                          r"|[bcdfghklmnprstvz]y$")
_TR_SPELLING = re.compile(r"[çğıöşüâî]|(?:lar|ler|dır|dir|dur|dür|yor|mak|mek|sız|siz|lık|lik)$")


def evidence(text: str) -> str | None:
    """
    "tur" or "eng" when the correctly spaced words of the text clearly belong
    to that language (by letters in known words), otherwise None.
    """
    tokens = [t for t in _TOKEN.findall(text) if 3 <= len(t) < MIN_LEN]
    if not tokens or (len(tokens) == 1 and len(tokens[0]) < 4):
        return None  # a single word of 4+ letters can tell ("ÇIKIŞ", "EXIT"), when only one list has it
    tr, en = lexicon("tur"), lexicon("eng")
    folded = turkish._lexicon()[1]  # Turkish words written without their Turkish letters count too
    tr_hits = sum(len(t) for t in tokens
                  if turkish.lower_tr(t) in tr or turkish.fold(turkish.lower_tr(t)) in folded)
    en_hits = sum(len(t) for t in tokens if t.lower() in en)
    total = sum(len(t) for t in tokens)
    if tr_hits >= 0.5 * total and tr_hits > 1.2 * en_hits:
        return "tur"
    if en_hits >= 0.5 * total and en_hits > 1.2 * tr_hits:
        return "eng"
    # Both lists know the words (the Turkish one is from the web and holds many
    # English words): spelling decides. Turkish has no q, w, x, no th/sh/ch/ee/oo,
    # and English words do not end in -lar or -yor.
    en_o = sum(1 for t in tokens if _EN_SPELLING.search(t.lower()))
    tr_o = sum(1 for t in tokens if _TR_SPELLING.search(turkish.lower_tr(t)))
    if en_hits >= 0.5 * total and en_o > tr_o:
        return "eng"
    if tr_hits >= 0.5 * total and tr_o > en_o:
        return "tur"
    return None
