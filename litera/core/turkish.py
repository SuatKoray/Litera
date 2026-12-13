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

FREQ = DATA.with_name("tr_freq.txt.gz")
ENGLISH = DATA.with_name("en_words.txt.gz")
# A spelling wins over the one read when it is used this many times as often,
# and over one with Turkish letters the reader wrote (öldü / oldu) only by far.
SWITCH, SWITCH_AWAY, MIN_USE = 5, 20, 20
SWITCH_SHORT = 8  # two-letter words: "su" (water) stays, though "şu" is used 5.7 times as often


@functools.lru_cache(maxsize=1)
def _frequency() -> tuple[dict[str, float], dict[str, list[str]]]:
    """(word -> how often it is used, folded form -> its spellings), from tr_freq.txt.gz."""
    try:
        with gzip.open(FREQ, "rt", encoding="utf-8") as f:
            tokens = f.read().split()
    except OSError:
        return {}, {}
    freq: dict[str, float] = {}
    forms: dict[str, list[str]] = {}
    level = 0.0
    for t in tokens:
        if t[0] == "#":
            level = 2 ** (int(t[1:]) / 2)
            continue
        freq[t] = level
        forms.setdefault(fold(t), []).append(t)
    return freq, forms


@functools.lru_cache(maxsize=1)
def _english() -> frozenset[str]:
    try:
        with gzip.open(ENGLISH, "rt", encoding="utf-8") as f:
            return frozenset(f.read().split())
    except OSError:
        return frozenset()


# The speller: an unknown word one letter away from a common one ("zoman" ->
# "zaman", "dinya" -> "dünya"), when that one is used this often and this many
# times as often as any other one letter away.
SPELL_MIN, SPELL_LEAD, SPELL_LEN = 30, 3, 4
_ALPHABET = "abcdefghijklmnopqrstuvwxyz"


def _edits(key: str) -> set[str]:
    """Unaccented forms one deletion, insertion, change or swap away."""
    out = set()
    for i in range(len(key) + 1):
        a, b = key[:i], key[i:]
        if b:
            out.add(a + b[1:])
            out.update(a + c + b[1:] for c in _ALPHABET)
        if len(b) > 1:
            out.add(a + b[1] + b[0] + b[2:])
        out.update(a + c + b for c in _ALPHABET)
    out.discard(key)
    return out


def _spell(key: str) -> str | None:
    """The common word one letter away from an unknown one, or None."""
    if len(key) < SPELL_LEN:
        return None
    freq, forms = _frequency()
    best: dict[str, tuple[float, str]] = {}
    for e in _edits(key):
        for f in forms.get(e, ()):
            if e not in best or (freq[f], f) > best[e]:
                best[e] = (freq[f], f)
    if not best:
        return None
    ranked = sorted(best.values(), reverse=True)
    if ranked[0][0] < SPELL_MIN or (len(ranked) > 1 and ranked[0][0] < SPELL_LEAD * ranked[1][0]):
        return None
    return ranked[0][1]


# A word in common Turkish use (OpenSubtitles counts), for naming the language.
# An English word ("stay", "never") may still turn up in Turkish subtitles a few hundred times.
COMMON_USE, VERY_COMMON_USE, ENGLISH_MAX_USE = 100, 5000, 2000
_LETTERS = re.compile(r"[^\W\d_]+")


def word_shares(text: str) -> tuple[float, float]:
    """
    Shares of the letters (in words of 3+ letters) in common Turkish words, and
    in English words rare in Turkish: "Ödev teslim tarihi" (1, 0), "Never
    give up" (0, 1). Short words ("son", "a", "Sie") say little: function words
    of other languages are Turkish words too.
    """
    from .langid import STOPWORDS  # English function words are common in Turkish subtitles too ("you")

    freq, forms = _frequency()
    english = _english()
    en_only = STOPWORDS["eng"] - STOPWORDS["tur"]
    tr = en = total = 0
    for t in _LETTERS.findall(text):
        if len(t) < 3:
            continue
        low = lower_tr(t)
        use = max((freq[f] for f in forms.get(fold(low), ())), default=0.0)
        total += len(t)
        if low in en_only:
            en += len(t)
        elif use >= COMMON_USE and (low not in english or use >= VERY_COMMON_USE):
            tr += len(t)
        elif low in english and use < ENGLISH_MAX_USE:
            en += len(t)
    return (tr / total, en / total) if total else (0.0, 0.0)


def _takes_away(word: str, candidate: str) -> bool:
    """Would the candidate take away a Turkish letter the reader wrote? (A capital I may be İ or I.)"""
    return any(a in "çğıöşüÇĞİÖŞÜ" and lower_tr(a) != b for a, b in zip(word, candidate))


def _by_use(word: str, low: str, key: str) -> str | None:
    """
    The spelling of a word chosen by how often each spelling is used: the one
    read, a more common one ("sise" -> "şişe", "IÇIN" -> "için"), or None when
    no spelling of it is common enough to tell.
    """
    freq, forms = _frequency()
    spellings = forms.get(key)
    if not spellings:
        return None
    best = max(spellings, key=lambda f: (freq[f], f == low))
    used, best_used = freq.get(low, 0.0), freq[best]
    if best == low:
        return low
    need = SWITCH_AWAY if _takes_away(word, best) else SWITCH if len(low) > 2 else SWITCH_SHORT
    if best_used >= max(need * used, MIN_USE):
        if _english_in_capitals(word, low, best):
            return low
        return best
    return low if used else None


def available() -> bool:
    return bool(_lexicon()[0])


def _harmonize(stem: str, suffix: str) -> str:
    """Correct i/ı and u/ü in a suffix so they agree with the vowels before them."""
    out = []
    last = next((ch for ch in reversed(stem) if ch in BACK | FRONT), None)
    for ch in suffix:
        whole = stem + "".join(out)
        if ch in "iı" and whole[-3:-1] in ("da", "de", "ta", "te") and whole[-1:] == "k":
            ch = "i"  # "-daki" keeps its i: "kitaplarımızdakiler"
        elif ch in "iı" and last is not None:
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
    için çok şey şeyi şeyler şunu şimdi şöyle böyle işte iş işler işleme değil değiliz çünkü
    artık sıra şarj şehir kişi kişiler başka başladı aşk şekil şekilde düşün düşünce
    güzel gün günü bugün yarın dün hiç hiçbir niçin neşe kış yaşam doğru doğal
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
    if restored is None:
        chosen = _by_use(word, low, key)
        if chosen == low:
            return word
        if chosen is not None:
            return _cased(word, chosen)
        if low in _english():
            return word  # an English word ("generative"), and no Turkish spelling of it in use
        if SPELLER and key not in _frequency()[1] and low not in words and key not in words and \
                key not in unique and not _inflected(low, words):
            spelled = _spell(key)
            if spelled is not None:
                return _cased(word, spelled)
    if restored is None and low not in words and key in words:
        restored = key  # "BISIKLET": the capital I's were İ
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
    if _english_in_capitals(word, low, restored):
        return word
    return _cased(word, restored)


# Turkish suffixes after a known stem: "kitap|larımızdan".
_SUFFIX_RUN = re.compile(r"^(?:l[ae]r|[iı]m[iı]z|[uü]m[uü]z|s[iı]n[iı]z|[iıuü]n|[iıuü]m|[iıuü]n[iıuü]z|[dt][ae]n?|"
                         r"[nyşs]?[iıuü]|[nys]?[ae]|[dt][iıuü][rk]?|[ln][ae]|c[iıuü]|ç[iıuü]|l[iıuü]k|s[iıuü]z|"
                         r"m[ae]k|y[ae]n|k[iıuü]|y[iıuü]|[dt][iıuü]ğ[iıuü]|y[oö]r|m[iıuü]ş|c[ae]k|ken|"
                         r"[iıuü]r|[ae]r|m[ae]|y[ae]|y[ae]c[ae]k|[iıuü]yor|yl[ae]|[dt][iıuü]r)+$")
SPELLER = True


def _inflected(low: str, words: frozenset[str]) -> bool:
    """A known stem of 4+ letters followed only by Turkish suffixes: a word, if a rare one."""
    freq, forms = _frequency()
    for cut in range(len(low) - 1, 3, -1):
        stem = low[:cut]
        if (stem in words or stem in freq) and _SUFFIX_RUN.match(low[cut:]):
            return True
    return False


def _english_in_capitals(word: str, low: str, restored: str) -> bool:
    """An English word in capitals on a Turkish sign ("STATION", "ACTIVE") keeps its I."""
    if "I" not in word or len(restored) != len(low) or restored not in _english():
        return False
    only_dots = all(a == b or (a == "ı" and b == "i") for a, b in zip(low, restored))
    return only_dots and _frequency()[0].get(restored, 0.0) < 1000


def _cased(word: str, restored: str) -> str:
    """The restored spelling with the capitalisation of the word as read."""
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
    # The breve of ğ read as a caron or an accent ("DOČAL", "AYIŞIĆI"), and ş read as §.
    "Č": "ĞÇ", "č": "ğç", "Ć": "ĞÇ", "ć": "ğç", "Ǧ": "Ğ", "ǧ": "ğ", "Ĝ": "Ğ", "ĝ": "ğ", "§": "şŞ",
    "ô": "öo", "Ô": "ÖO", "ê": "e", "ï": "iı", "Ï": "İI",
}
# Digits read inside a word ("İNGİLİ2", "bayram1mız"): the letters they resemble.
_DIGIT_LETTERS = {"0": "oO", "1": "ıiIİl", "2": "zZ", "3": "eE", "4": "aA", "5": "sşSŞ", "6": "ğG", "8": "bB", "9": "gğ"}
_MIXED = re.compile(r"[^\W_]*(?:[^\W\d_][\d§]|[\d§][^\W\d_])[^\W_]*")
_FOREIGN_RE = re.compile("[" + "".join(_FOREIGN) + "]")
_TOKEN = re.compile(r"\$?[^\W\d_]+")


def knows(word: str) -> bool:
    """Is this a Turkish word, possibly written without its Turkish letters?"""
    words, unique = _lexicon()
    low = lower_tr(word)
    return low in words or fold(low) in unique or fold(low) in _BEST


def fix_letters(text: str) -> str:
    """Letters of other alphabets in Turkish words, put back as the Turkish letter that makes a word."""
    def digits(m: re.Match) -> str:
        w = m.group(0)
        letters = sum(ch.isalpha() for ch in w)
        if letters < 3 or letters < len(w) - 2:
            return w  # a code or a number with a unit ("A101", "5kg"), not a misread word
        options = [""]
        for ch in w:
            options = [o + a for o in options for a in _DIGIT_LETTERS.get(ch, _FOREIGN.get(ch, ch))][:64]
        found = next((o for o in options if knows(o)), None)
        if found is None:
            return w
        return upper_tr(found) if all(ch.isupper() for ch in w if ch.isalpha()) else found

    def capitals(m: re.Match) -> str:
        # A sign in capitals with dotted capitals read as small i ("GiRişi", "SANDViÇ").
        w = m.group(0)
        upper = sum(ch.isupper() for ch in w)
        small = {ch for ch in w if ch.islower()}
        if upper >= 2 and any(ch.isupper() for ch in w[1:]) and small <= set("iışçöüğ") and knows(upper_tr(w)):
            return upper_tr(w)
        return w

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
    text = _MIXED.sub(digits, text)
    text = _TOKEN.sub(fix, text)
    return _TOKEN.sub(capitals, text)
