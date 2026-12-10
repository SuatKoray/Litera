"""
Restoring Turkish letters (ç ğ ı ö ş ü) in text read without them.

The neural recogniser reads handwriting very well but writes "Yarin" for
"Yarın" and "slaytlari" for "slaytları": its alphabet lacks some Turkish
letters. This module puts them back using two pieces of Turkish knowledge:

1. A word list of ~220,000 Turkish word forms, extracted from Tesseract's own
   Turkish model (`tur.traineddata`, lstm-word-dawg). If a word is not in the
   list but exactly one Turkish spelling of it is, that spelling is used.
2. Vowel harmony. Turkish suffixes follow the last vowel of the stem: after a
   back vowel (a ı o u) the suffix vowel is back (ı, u), after a front vowel
   (e i ö ü) it is front (i, ü). For unknown forms the longest known stem is
   found and the suffix vowels are corrected to agree with it.

Words that already are valid Turkish, and ambiguous cases (kas / kaş), are
left unchanged.
"""

from __future__ import annotations

import functools
import gzip
import pathlib
import re

DATA = pathlib.Path(__file__).resolve().parent.parent / "data" / "tr_words.txt.gz"

_FOLD = str.maketrans("çğıöşüâîû", "cgiosuaiu")
_WORD = re.compile(r"[A-Za-zÇĞİÖŞÜçğıöşüÂÎÛâîû]+")
BACK, FRONT = set("aıou"), set("eiöü")
MIN_STEM = 3


def fold(word: str) -> str:
    return word.translate(_FOLD)


def lower_tr(word: str) -> str:
    return word.replace("I", "ı").replace("İ", "i").lower()


def upper_tr(word: str) -> str:
    return word.replace("i", "İ").replace("ı", "I").upper()


@functools.lru_cache(maxsize=1)
def _lexicon() -> tuple[frozenset[str], dict[str, str]]:
    """(all words, folded form -> the single Turkish spelling, when unambiguous)."""
    try:
        with gzip.open(DATA, "rt", encoding="utf-8") as f:
            words = frozenset(f.read().split())
    except OSError:
        return frozenset(), {}
    # folded form -> its spelling with Turkish letters.
    #   unique: the only Turkish spelling of that form;
    #   best:   among several, the one that follows vowel harmony (then the one
    #           with the most Turkish letters). The list, built from web text,
    #           also holds half-accented forms ("çalismada" next to "çalışmada").
    variants: dict[str, list[str]] = {}
    for w in words:
        key = fold(w)
        if key != w:
            variants.setdefault(key, []).append(w)
    unique: dict[str, str] = {}
    best: dict[str, str] = {}
    for key, forms in variants.items():
        if len(forms) == 1:
            unique[key] = best[key] = forms[0]
            continue
        ranked = sorted(forms, key=lambda f: (_disharmony(f), -_turkish_count(f)))
        a, b = ranked[0], ranked[1]
        if (_disharmony(a), -_turkish_count(a)) < (_disharmony(b), -_turkish_count(b)):
            best[key] = a
    _BEST.update(best)
    return words, unique


_BEST: dict[str, str] = {}


def available() -> bool:
    return bool(_lexicon()[0])


def _harmonize(stem: str, suffix: str) -> str:
    """Correct i/ı and u/ü in a suffix so they agree with the vowels before them."""
    out = []
    last = next((ch for ch in reversed(stem) if ch in BACK | FRONT), None)
    for ch in suffix:
        if ch in "iı" and last is not None:
            ch = "ı" if last in BACK else "i"
        elif ch in "uü" and last is not None:
            ch = "u" if last in BACK else "ü"
        if ch in BACK | FRONT:
            last = ch
        out.append(ch)
    return "".join(out)


def _turkish_count(word: str) -> int:
    return sum(ch in "çğıöşü" for ch in word)


def _disharmony(word: str) -> int:
    """Number of back/front vowel switches. Native words have none; "yarin" has one."""
    vowels = [ch for ch in word if ch in BACK | FRONT]
    return sum((a in BACK) != (b in BACK) for a, b in zip(vowels, vowels[1:]))


# Frequent words whose unaccented spelling also appears in the word list (it
# was built from web text, which is full of them). Their Turkish spelling wins.
PREFER = {fold(w): w for w in """
    için çok şey şeyi şeyler şu şunu şimdi şöyle böyle işte iş işler işleme değil değiliz çünkü
    artık sıra şarj şehir kişi kişiler başka başladı aşk şekil şekilde düşün düşünce
    güzel gün günü bugün yarın dün hiç hiçbir niçin neşe kış yaş yaşam doğru doğal
    ağaç öğrenci öğretmen ödev sınav sınıf soru sorun okul kitap yazı yazılı ışık karşı
    teşekkür lütfen hoşça hoş geldiniz görüşürüz merhaba sevgi şarkı müzik çalış çalışma
    """.split()}


def restore_word(word: str, keep_known: bool = False) -> str:
    """
    Turkish spelling of one word, or the word unchanged. With keep_known, words
    in the word list are never changed (for readers that rarely drop letters).
    """
    words, unique = _lexicon()
    if not words or len(word) < 2:
        return word
    low = lower_tr(word)
    if keep_known and low in words:
        return word
    key = fold(low)
    restored = PREFER.get(key) if key in PREFER and PREFER[key] != low else None
    if restored is None and low in words:
        # The word list also contains common unaccented spellings ("yarin").
        # Switch only when the Turkish spelling is unambiguous and follows vowel
        # harmony better; real pairs such as kas / kaş stay as written.
        # A valid-looking word changes only when it is badly out of vowel harmony
        # ("calismalar", half-accented "çalismada") and a harmonious Turkish
        # spelling exists. One switch is not enough evidence: loanwords and names
        # have it (aktif, kalite, Ali); frequent short cases are in PREFER.
        variant = unique.get(key) or _BEST.get(key)
        better = variant and variant != low and _disharmony(variant) == 0 and (
            _disharmony(low) >= 2
            # One switch, but the harmonious spelling has two or more Turkish letters
            # the reading lacks ("yapilmistir" -> "yapılmıştır"; not "Ali" -> "Alı").
            or (_disharmony(low) == 1 and _turkish_count(variant) - _turkish_count(low) >= 2))
        if not better and _disharmony(low) == 1:
            # A harmonious stem of 4+ letters with a suffix that breaks harmony
            # ("unutma" + "yin"): the harmonised form, if it is a known word.
            for cut in range(len(low) - 1, 3, -1):
                stem = low[:cut]
                if stem in words and _disharmony(stem) == 0:
                    candidate = stem + _harmonize(stem, low[cut:])
                    if candidate != low and candidate in words and _disharmony(candidate) == 0:
                        variant, better = candidate, True
                    break
        if not better:
            return word
        restored = variant
    if restored is None:
        restored = unique.get(key) or _BEST.get(key)
    if restored is None:
        # Longest known stem, then vowel harmony for the rest.
        for cut in range(len(key) - 1, MIN_STEM - 1, -1):
            stem = unique.get(key[:cut]) if key[:cut] not in words else key[:cut]
            if stem is not None:
                restored = stem + _harmonize(stem, low[cut:])
                break
    if restored is None or restored == low:
        return word
    if any(a in "çğıöşüÇĞİÖŞÜ" and lower_tr(a) != b for a, b in zip(word, restored)):
        return word  # Turkish letters the reader did write are never taken away (a capital I may be İ)
    # Keep the original capitalisation.
    if word.isupper():
        return upper_tr(restored)
    if word[0].isupper():
        return upper_tr(restored[0]) + restored[1:]
    return restored


def restore(text: str, keep_known: bool = False) -> str:
    """Restore Turkish letters in every word of `text`, keeping everything else."""
    if not available():
        return text
    return _WORD.sub(lambda m: restore_word(m.group(0), keep_known), text)


# Letters of other Latin alphabets the neural recogniser writes in Turkish words
# ("Deșifreleme", "FELSEFÍ"), with the Turkish letters they can stand for (the
# first is the default). Same table as the phone app (web/static/local/words.js).
_FOREIGN = {
    "ș": "ş", "Ș": "Ş", "ţ": "t", "ț": "t", "Ț": "T", "ə": "ae", "Ə": "AE", "í": "iı", "Í": "İI", "ì": "iı",
    "Ì": "İI", "ú": "üu", "Ú": "ÜU", "ù": "üu", "Ù": "ÜU", "û": "üu", "ó": "öo", "Ó": "ÖO", "ò": "öo", "õ": "öo",
    "á": "a", "à": "a", "ä": "a", "ã": "a", "é": "e", "è": "e", "ë": "e", "ê": "e", "ñ": "n", "ś": "ş", "Ś": "Ş",
    "ź": "z", "ł": "l", "ū": "üu", "ō": "öo", "ā": "a",
}
_FOREIGN_RE = re.compile("[" + "".join(_FOREIGN) + "]")
_TOKEN = re.compile(r"\$?[^\W\d_]+")


def knows(word: str) -> bool:
    """Is this a Turkish word, possibly written without its Turkish letters?"""
    words, unique = _lexicon()
    low = lower_tr(word)
    return low in words or fold(low) in unique or fold(low) in _BEST


def fix_letters(text: str) -> str:
    """Letters of other alphabets in Turkish words, put back as the Turkish letter that makes a word."""
    def fix(m: re.Match) -> str:
        w = m.group(0)
        if w.startswith("$") and len(w) > 1 and w[1].islower():
            w = "Ş" + w[1:]  # "$iir": a handwritten Ş
        if not _FOREIGN_RE.search(w):
            return w
        options = [""]
        for ch in w:
            options = [o + a for o in options for a in _FOREIGN.get(ch, ch)][:16]
        return next((o for o in options if knows(o)), options[0])
    return _TOKEN.sub(fix, text)
