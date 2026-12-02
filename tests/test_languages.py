"""Multilingual end-to-end tests: automatic language and script detection."""

import re

import cv2
import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont, features

from litera.core.engines import installed_languages, tesseract_info
from litera.core.langid import guess_latin
from litera.core.metrics import accuracy
from litera.core.pipeline import OcrOptions, _tidy, run_ocr

FONTS = {
    "serif": "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
    "free": "/usr/share/fonts/truetype/freefont/FreeSerif.ttf",
    "cjk": "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
}


def render(text: str, font: str, rtl: bool = False, size: int = 44) -> np.ndarray:
    f = ImageFont.truetype(font, size)
    lines = text.split("\n")
    measure = ImageDraw.Draw(Image.new("L", (10, 10)))
    w = int(max(measure.textlength(line, font=f) for line in lines)) + 120
    h = int(len(lines) * size * 1.7) + 100
    img = Image.new("L", (w, h), 255)
    draw = ImageDraw.Draw(img)
    for i, line in enumerate(lines):
        x = w - 60 - draw.textlength(line, font=f) if rtl else 60
        draw.text((x, 50 + i * size * 1.7), line, font=f, fill=0, direction="rtl" if rtl else None)
    return cv2.cvtColor(np.array(img), cv2.COLOR_GRAY2BGR)


CASES = [
    ("deu", "Die Größe der Bäume überrascht\nfünf Jäger im Gebirge.", "serif", False, 90),
    ("fra", "Où est passé le cœur de l'été ?\nÇa coûte très cher à Noël.", "serif", False, 95),
    ("spa", "El pingüino comió ñoquis en España\ny bebió café con azúcar.", "serif", False, 95),
    ("pol", "Zażółć gęślą jaźń w łódzkim\nżłobku pełnym słońca.", "serif", False, 95),
    ("ara", "التعرف على النصوص في الصور\nيعمل بلغات كثيرة", "free", True, 90),
    ("hin", "यह कार्यक्रम चित्रों से\nपाठ पढ़ता है", "free", False, 90),
    ("chi_sim", "图像处理课程项目\n可以识别多种语言的文字", "cjk", False, 85),
    ("jpn", "画像から文字を読み取る\nアプリケーションです", "cjk", False, 90),
    ("kor", "이미지에서 텍스트를 인식하는\n프로그램입니다", "cjk", False, 85),
]


@pytest.mark.skipif(not tesseract_info()["available"], reason="Tesseract is not installed")
@pytest.mark.parametrize("lang,text,font,rtl,minimum", CASES, ids=[c[0] for c in CASES])
def test_automatic_language(lang, text, font, rtl, minimum):
    if lang not in installed_languages():
        pytest.skip(f"{lang} model not installed")
    if not __import__("os").path.exists(FONTS[font]) or (rtl and not features.check("raqm")):
        pytest.skip("font or text shaping not available")
    out = run_ocr(render(text, FONTS[font], rtl), OcrOptions(include_images=False))
    cjk = re.search(r"[぀-ヿ一-鿿가-힯]", text)
    ref, hyp = (re.sub(r"\s+", "", text), re.sub(r"\s+", "", out["text"])) if cjk else (text, out["text"])
    assert lang in out["language"]
    assert accuracy(ref, hyp) >= minimum


def test_language_guess():
    assert guess_latin("Die Grolse der Baume uberrascht funf Jager im Gebirge")[0] == "deu"
    assert guess_latin("Ou est passe le coeur de l'ete ? Ca coute tres cher")[0] == "fra"
    assert guess_latin("Bu proje ve bir uygulama için çok güzel")[0] == "tur"


def test_tidy_joins_cjk_and_hangul():
    assert _tidy("图 像 处 理", "chi_sim") == "图像处理"
    assert _tidy("프 로 그 램 입니다", "kor") == "프로그램 입니다"
    assert _tidy("Latin text stays", "eng") == "Latin text stays"


def test_turkish_letters_restored():
    from litera.core import turkish

    if not turkish.available():
        pytest.skip("word list missing")
    assert turkish.restore("Yarin sabah dokuzda sunum var, slaytlari ve demoyu unutmayin.") == \
        "Yarın sabah dokuzda sunum var, slaytları ve demoyu unutmayın."
    assert turkish.restore("Litera her seyi okuyor, telefonu sarj et") == "Litera her şeyi okuyor, telefonu şarj et"
    assert turkish.restore("kalite kas Ali") == "kalite kas Ali"  # valid words stay


def test_turkish_restore_only_for_turkish_text():
    from litera.core.engines import OcrOutput, Word
    from litera.core.pipeline import _turkish_letters

    english = "The quick brown fox jumps over the lazy dog"
    out = OcrOutput("neural", "x", "neural/tr", english, [Word(english, 95, 0, 0, 10, 10, "n.1.1")], 95)
    assert _turkish_letters(out, None).text == english
    turkish_text = "Yarin sabah sunum var ve slaytlari unutmayin"
    out = OcrOutput("neural", "x", "neural/tr", turkish_text, [Word(turkish_text, 95, 0, 0, 10, 10, "n.1.1")], 95)
    assert "Yarın" in _turkish_letters(out, None).text
