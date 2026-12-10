"""
Lightweight language identification for Latin-script OCR output.

After a first OCR pass with Turkish + English, the text already contains the
document's most frequent words and letters even when some characters are
wrong. Counting common function words ("die", "und", "le", "est", "el", ...)
and distinctive letters (ß, ñ, ł, ő, ...) is enough to shortlist the likely
language. The shortlist is then re-read with each language's own model and
the most confident result wins, so a wrong guess costs time, not accuracy.
"""

from __future__ import annotations

import re
from collections import Counter

# Frequent function words. Short, common, and rarely shared between languages.
STOPWORDS: dict[str, set[str]] = {
    "tur": set((
        "ve bir bu da de için ile ne çok daha gibi olan mi mı ama değil kadar sonra ben sen biz onlar şu "
        "o her hem ki ya en az var yok ise mu mü olarak veya ancak çünkü nasıl neden bana sana ona onu "
        "benim senin onun bizim siz hiç şey bunu bunlar"
    ).split()),
    "eng": set((
        "the and of to in is that it for was with as on are be this by not or from at have you he she we "
        "they his her their an but all can will would there what which your my our has had been were do "
        "if so about into"
    ).split()),
    "deu": set((
        "der die das und ist nicht ein eine zu den mit sich des auf für im dem von auch es sie wir sind "
        "alle ich du er wie aber oder wenn nur noch bei nach aus so man was wird werden hat haben kann "
        "einen einem einer zum zur als dass um über"
    ).split()),
    "fra": set((
        "le la les et est un une des du que qui pas en dans pour sur au avec ce il elle nous vous je tu "
        "ne se son sa ses mais ou plus tout été sont ont aux cette comme leur"
    ).split()),
    "spa": set((
        "el la los las y es un una que de en por con para del se no al lo como pero más su sus le les "
        "este esta son fue muy ya hay todo también entre cuando sin sobre yo"
    ).split()),
    "por": set((
        "o os a as e é um uma que de em não do da dos das para com se ao mais na no ele ela eles você seu "
        "sua mas ou como muito também foi são está isso este esta pelo pela tudo bem"
    ).split()),
    "ita": set((
        "il lo la gli le e è un una che di in non per con del della dei sono anche si ma io lui lei noi "
        "voi ci nel nella alla come più questo questa molto tutto"
    ).split()),
    "nld": set((
        "de het een en is van in dat niet op te zijn met voor ook als aan er maar ik je hij zij wij we "
        "dit die of om naar bij uit was wordt worden heeft hebben kan nog al wat"
    ).split()),
    "pol": set("i w z na nie się to jest że do o jak ale co po tak od za przez".split()),
    "ces": set("a je v se na to že s z do o jsou by jak ale pro ve tak jako".split()),
    "slk": set("a je v sa na to že s z do o sú by ako ale pre vo tak".split()),
    "ron": set("și în de la nu este o un cu pe care se din ce mai sau pentru".split()),
    "hun": set("a az és egy hogy nem is van de meg el ez azt mint csak".split()),
    "swe": set("och är att det en som på för med av inte till den har jag".split()),
    "dan": set("og er at det en som på for med af ikke til den har jeg".split()),
    "nor": set("og er at det en som på for med av ikke til den har jeg".split()),
    "fin": set("ja on ei se että hän oli kun mutta niin tai myös kanssa".split()),
    "ind": set("dan yang di ini itu dengan untuk tidak dari dalam akan pada adalah".split()),
    "vie": set("và của là có không được cho người những một trong với các".split()),
    "aze": set("və bir bu da ilə üçün çox daha amma deyil olan mən sən".split()),
    "cat": set("el la els les i és un una que de en per amb del no al".split()),
    "hrv": set("i je u na da se za su s od kao ali ne to".split()),
    "lat": set("et est in non ad cum quod qui quae sed ut ex per".split()),
    "uzb": set("va bu bir uchun bilan ham emas edi lekin men sen".split()),
}

# Letters that strongly suggest a language when they appear at all.
LETTERS: dict[str, str] = {
    "tur": "ğışİ",
    "deu": "ßäöü",
    "fra": "œàâçèêëîïôùûÿ",
    "spa": "ñ¿¡áéíóú",
    "por": "ãõâêôç",
    "ita": "àèéìòù",
    "pol": "ąćęłńśźż",
    "ces": "ěřůčšž",
    "slk": "ľĺŕôäčšž",
    "ron": "ăâîșțşţ",
    "hun": "őű",
    "swe": "åäö",
    "dan": "æøå",
    "nor": "æøå",
    "vie": "ăâđêôơưạảấầẩẫậắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộớờởỡợụủứừửữựỳỵỷỹ",
    "aze": "əğış",
    "cat": "ç·",
    "fin": "äö",
    "est": "õäöü",
    "lav": "āčēģīķļņšūž",
    "lit": "ąčęėįšųūž",
}

_WORD = re.compile(r"[^\W\d_]+", re.UNICODE)


def guess_latin(text: str, top: int = 3) -> list[str]:
    """Return up to `top` likely language codes for Latin-script text, best first."""
    return [lang for lang, _ in latin_scores(text).most_common(top)]


def latin_scores(text: str) -> Counter[str]:
    """Evidence per language: share of function words (x10) plus distinctive letters."""
    words = [w.lower() for w in _WORD.findall(text)]
    if not words:
        return Counter()
    scores: Counter[str] = Counter()
    for lang, stop in STOPWORDS.items():
        hits = sum(1 for w in words if w in stop)
        if hits:
            scores[lang] += hits / len(words) * 10
    for lang, letters in LETTERS.items():
        n = sum(text.count(ch) for ch in _BOTH_CASES[lang])
        if n:
            scores[lang] += min(n, 10) * 0.4
    return scores


def function_words(text: str) -> Counter[str]:
    """Share of function words per language (x10): the word half of latin_scores."""
    words = [w.lower() for w in _WORD.findall(text)]
    scores: Counter[str] = Counter()
    for lang, stop in STOPWORDS.items():
        hits = sum(1 for w in words if w in stop)
        if hits:
            scores[lang] += hits / len(words) * 10
    return scores


def _both_cases(letters: str) -> str:
    # Each distinctive letter in both cases, one character each. (Python lowers
    # "İ" to "i" + a combining dot, which would make every "i" count as Turkish.)
    out = set()
    for ch in letters:
        for form in (ch, ch.lower(), ch.upper()):
            if len(form) == 1 and form not in "iI":
                out.add(form)
    return "".join(sorted(out))


_BOTH_CASES = {lang: _both_cases(letters) for lang, letters in LETTERS.items()}
