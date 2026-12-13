"""Core tests. Run with:  python -m pytest -q"""

import cv2
import numpy as np
import pytest

from litera.bench.synth import SAMPLE_TEXT, add_noise, add_shadow, dark_mode, render_text, rotate_img
from litera.core import preprocess as pp
from litera.core.documents import is_pdf, load_pages
from litera.core.engines import detect_orientation, installed_languages, tesseract_info, usable_lang
from litera.core.languages import LANGUAGES, display_name
from litera.core.metrics import accuracy, cer, wer
from litera.core.pipeline import OcrOptions, run_document, run_ocr

needs_tesseract = pytest.mark.skipif(not tesseract_info()["available"], reason="Tesseract is not installed")


@pytest.fixture(scope="module")
def base():
    return render_text(SAMPLE_TEXT)


# --- Metrics --------------------------------------------------------------- #
def test_metrics_identical():
    assert cer("merhaba dünya", "merhaba dünya") == 0
    assert wer("merhaba dünya", "merhaba  dünya") == 0
    assert accuracy("abc", "abc") == 100


def test_metrics_errors():
    assert cer("abcd", "abxd") == pytest.approx(0.25)
    assert wer("bir iki üç", "bir iki dört") == pytest.approx(1 / 3)
    assert accuracy("abc", "") == 0


# --- Languages ------------------------------------------------------------- #
def test_language_names():
    assert display_name("tur+eng", "tr") == "Türkçe + İngilizce"
    assert display_name("script/Latin", "en").startswith("Latin script")
    assert len(LANGUAGES) > 100


@needs_tesseract
def test_usable_lang_drops_missing_parts():
    assert usable_lang("tur+xxx") == "tur"
    assert usable_lang("xxx") in ("tur+eng", "eng")  # falls back to the default


# --- Preprocessing steps --------------------------------------------------- #
def test_load_image_rejects_garbage():
    with pytest.raises(ValueError):
        pp.load_image(b"this is not an image")


def test_load_image_flattens_transparency():
    rgba = np.zeros((50, 80, 4), np.uint8)  # fully transparent
    ok, buf = cv2.imencode(".png", rgba)
    img = pp.load_image(buf.tobytes())
    assert img.shape == (50, 80, 3) and img.min() == 255


def test_normalize_size_limits():
    big = np.zeros((5000, 4000, 3), np.uint8)
    small = np.zeros((200, 300, 3), np.uint8)
    assert max(pp.normalize_size(big).shape[:2]) == pp.MAX_SIDE
    assert min(pp.normalize_size(small).shape[:2]) >= 200 * 2.9


@pytest.mark.parametrize("angle", [-10, -4, 0, 6, 12])
def test_skew_estimation(base, angle):
    est = pp.estimate_skew(pp.binarize(pp.to_gray(rotate_img(base, angle))))
    assert abs(est + angle) < 1.0  # correction angle is the opposite of the applied one


def test_dark_background_detected(base):
    assert pp.is_dark_background(pp.to_gray(dark_mode(base)))
    assert not pp.is_dark_background(pp.to_gray(base))


def test_shadow_removal_flattens_background(base):
    shadowed = pp.to_gray(add_shadow(base))
    flat = pp.remove_shadows(shadowed)
    assert np.std(flat[flat > 128]) < np.std(shadowed[shadowed > 40]) * 0.5


def test_noise_estimate_increases_with_noise(base):
    assert pp.estimate_noise(pp.to_gray(add_noise(base, 20))) > pp.estimate_noise(pp.to_gray(base)) + 5


def test_binarize_is_binary_and_mostly_white(base):
    b = pp.binarize(pp.to_gray(add_noise(add_shadow(base), 12)))
    assert set(np.unique(b)) <= {0, 255}
    assert (b == 255).mean() > 0.8


def test_document_detection_and_warp():
    canvas = np.full((900, 1200, 3), 60, np.uint8)  # dark desk
    pts = np.array([[200, 120], [1000, 180], [950, 820], [180, 760]], np.int32)
    cv2.fillConvexPoly(canvas, pts, (245, 245, 245))  # sheet of paper
    corners = pp.find_document(canvas)
    assert corners is not None
    assert pp.warp_document(canvas, corners).mean() > 200


def test_preprocess_records_steps(base):
    keys = [s.key for s in pp.preprocess(add_shadow(base)).steps]
    assert keys[0] == "original" and keys[-1] == "binary"
    assert "shadow" in keys and "contrast" in keys


@needs_tesseract
@pytest.mark.parametrize("code,expected", [(cv2.ROTATE_90_CLOCKWISE, 270), (cv2.ROTATE_180, 180),
                                           (cv2.ROTATE_90_COUNTERCLOCKWISE, 90)])
def test_orientation_detection(code, expected):
    img = pp.to_gray(render_text(SAMPLE_TEXT, size=40))
    osd = detect_orientation(cv2.rotate(img, code))
    assert osd is not None and osd.rotate == expected and osd.script == "Latin"


# --- End to end ------------------------------------------------------------ #
@needs_tesseract
def test_ocr_clean_turkish(base):
    out = run_ocr(base, OcrOptions(include_images=False))
    assert accuracy(SAMPLE_TEXT, out["text"]) > 95
    assert "Çağdaş" in out["text"]


@needs_tesseract
def test_ocr_hard_case_beats_raw(base):
    hard = add_noise(add_shadow(rotate_img(base, -5), 0.6), 12)
    # Tesseract alone, with and without preprocessing (the neural engine reads
    # colour photos well either way, so it is left out of this comparison).
    raw = run_ocr(hard, OcrOptions(preprocess=False, engine="classic", include_images=False))
    pro = run_ocr(hard, OcrOptions(engine="classic", include_images=False))
    assert accuracy(SAMPLE_TEXT, pro["text"]) > 90
    assert accuracy(SAMPLE_TEXT, pro["text"]) > accuracy(SAMPLE_TEXT, raw["text"]) + 20


@needs_tesseract
def test_upside_down_photo_is_turned(base):
    out = run_ocr(cv2.rotate(base, cv2.ROTATE_180), OcrOptions(include_images=False))
    assert out["preprocess"]["rotation"] == 180
    assert accuracy(SAMPLE_TEXT, out["text"]) > 95


@needs_tesseract
@pytest.mark.skipif("rus" not in installed_languages(), reason="Russian model missing")
def test_auto_language_cyrillic():
    text = "Распознавание текста на фотографиях\nработает даже при плохом освещении."
    out = run_ocr(render_text(text, size=40), OcrOptions(include_images=False))
    assert out["preprocess"]["script"] == "Cyrillic"
    assert "rus" in out["language"] or "Cyrillic" in out["language"]
    assert accuracy(text, out["text"]) > 90


@needs_tesseract
def test_response_shape(base):
    ok, buf = cv2.imencode(".jpg", base)
    doc = run_document(buf.tobytes())
    assert doc["page_count"] == 1 and doc["text"]
    page = doc["pages"][0]
    for key in ("text", "words", "mean_confidence", "steps", "view_image", "timings_ms", "candidates", "language_name"):
        assert key in page
    assert {"text", "conf", "x", "y", "w", "h"} <= page["words"][0].keys()
    assert page["view_image"].startswith("data:image/jpeg;base64,")


@needs_tesseract
def test_blank_image_returns_empty_text():
    out = run_ocr(np.full((600, 800, 3), 255, np.uint8), OcrOptions(include_images=False))
    assert out["text"] == "" and out["word_count"] == 0


# --- PDF ------------------------------------------------------------------- #
def _make_pdf(pages: int) -> bytes:
    from PIL import Image

    imgs = [Image.fromarray(cv2.cvtColor(render_text(f"Sayfa {i + 1}: {SAMPLE_TEXT}"), cv2.COLOR_BGR2RGB))
            for i in range(pages)]
    import io

    buf = io.BytesIO()
    imgs[0].save(buf, "PDF", resolution=150, save_all=True, append_images=imgs[1:])
    return buf.getvalue()


def test_pdf_detection():
    assert is_pdf(_make_pdf(1))
    assert not is_pdf(b"\x89PNG....")


def test_pdf_pages_load():
    try:
        pages = load_pages(_make_pdf(2))
    except ValueError:
        pytest.skip("no PDF renderer available")
    assert len(pages) == 2 and pages[0].ndim == 3


@needs_tesseract
def test_pdf_end_to_end():
    try:
        doc = run_document(_make_pdf(2), OcrOptions(include_images=False))
    except ValueError:
        pytest.skip("no PDF renderer available")
    assert doc["page_count"] == 2
    assert "Sayfa 1" in doc["text"] and "Sayfa 2" in doc["text"]


# --- Coloured ink ----------------------------------------------------------- #
def test_contrast_gray_keeps_light_coloured_ink():
    img = np.full((200, 600, 3), 255, np.uint8)
    cv2.putText(img, "yellow ink", (20, 120), cv2.FONT_HERSHEY_SIMPLEX, 2, (0, 230, 255), 6)  # BGR yellow
    lum, smart = pp.to_gray(img), pp.to_gray_contrast(img)
    ink = img[..., 0] < 128
    assert (255 - smart[ink].mean()) > 3 * (255 - lum[ink].mean())


def test_contrast_gray_keeps_coloured_paper_light():
    img = np.full((200, 600, 3), (0, 220, 255), np.uint8)  # yellow paper
    cv2.putText(img, "black ink", (20, 120), cv2.FONT_HERSHEY_SIMPLEX, 2, (0, 0, 0), 6)
    smart = pp.to_gray_contrast(img)
    paper = img[..., 1] > 100
    assert smart[paper].mean() > 150  # the paper must not turn dark


@needs_tesseract
def test_live_mode_keeps_frame_coordinates(base):
    from litera.core.pipeline import read_live

    frame = cv2.copyMakeBorder(base, 80, 80, 120, 120, cv2.BORDER_CONSTANT, value=(40, 40, 40))
    out = read_live(frame, OcrOptions(engine="classic", live=True))
    assert out["word_count"] > 10 and accuracy(SAMPLE_TEXT, out["text"]) > 80
    h, w = frame.shape[:2]
    scale = out["image_size"]["width"] / w
    first = out["words"][0]
    assert abs(first["x"] / scale - (120 + 60)) < 40  # box sits on the text inside the border


@needs_tesseract
def test_restore_turkish_letters_from_tesseract(base):
    """Neural output without ı/ş/ğ gets them back where Tesseract agrees on the word."""
    from litera.core.engines import OcrOutput, Word, run_tesseract
    from litera.core.pipeline import _FOLD, _restore_letters

    gray = pp.to_gray(base)
    tess = run_tesseract(gray, lang="tur+eng")
    lines = {}
    for w in tess.words:
        lines.setdefault(w.line_id, []).append(w)
    words = []
    for i, ws in enumerate(lines.values()):
        x0, y0 = min(w.x for w in ws), min(w.y for w in ws)
        x1, y1 = max(w.x + w.w for w in ws), max(w.y + w.h for w in ws)
        ascii_text = " ".join(w.text for w in ws).translate(_FOLD)
        words.append(Word(ascii_text, 95.0, x0, y0, x1 - x0, y1 - y0, f"n.1.{i}"))
    fake = OcrOutput("neural", "light", "neural/latin", "\n".join(w.text for w in words), words, 95.0)
    assert "ı" not in fake.text
    restored = _restore_letters(fake, gray)
    assert accuracy(SAMPLE_TEXT, restored.text) > accuracy(SAMPLE_TEXT, fake.text) + 5
    assert "işleme" in restored.text and "yazıları" in restored.text


def test_neural_layout_rows_and_paragraphs():
    from litera.core.neural import layout_lines

    items = [  # (x0, y0, x1, y1, text, score), deliberately out of order
        (220, 12, 400, 40, "dünya", 0.97),
        (10, 10, 200, 40, "Merhaba", 0.99),
        (10, 50, 300, 80, "ikinci satır", 0.9),
        (10, 160, 260, 190, "yeni paragraf", 0.8),
    ]
    out = layout_lines(items, "neural/multi", "light")
    assert out.text == "Merhaba dünya\nikinci satır\n\nyeni paragraf"
    assert out.engine == "neural" and len(out.words) == 4


def test_compose_text_keeps_paragraphs():
    from litera.core.engines import Word
    from litera.core.pipeline import compose_text

    words = [Word("a", 90, 0, 0, 1, 1, "1.1.1"), Word("b", 90, 0, 0, 1, 1, "1.1.1"),
             Word("c", 90, 0, 0, 1, 1, "1.1.2"), Word("d", 90, 0, 0, 1, 1, "1.2.3")]
    assert compose_text(words) == "a b\nc\n\nd"


@pytest.mark.parametrize("text, expected", [
    ("Bugün hava çok güzel ve biz de dışarı çıkacağız", "tur"),
    ("The quick brown fox jumps over the lazy dog and the cat", "eng"),
    ("Привет, как дела? Это проверка.", "rus"),
    ("日本語のテキストです", "jpn"),
    ("한국어 텍스트입니다", "kor"),
])
def test_neural_reading_gets_a_language_name(text, expected):
    from litera.core.engines import OcrOutput
    from litera.core.pipeline import _name_language

    out = _name_language(OcrOutput("neural", "light", "neural/multi", text, [], 95.0), None)
    assert out.lang == expected
    assert display_name(out.lang, "tr")


def test_neural_language_respects_explicit_choice():
    from litera.core.engines import OcrOutput
    from litera.core.pipeline import _name_language

    out = _name_language(OcrOutput("neural", "light", "neural/multi", "hello there", [], 95.0), "deu")
    assert out.lang == "deu"


@pytest.mark.parametrize("text, script", [
    ("Merhaba dünya", "Latin"), ("Привет мир", "Cyrillic"), ("Γειά σου κόσμε", "Greek"),
    ("مرحبا بالعالم", "Arabic"), ("שלום עולם", "Hebrew"), ("नमस्ते दुनिया", "Devanagari"),
    ("สวัสดีชาวโลก", "Thai"), ("გამარჯობა", "Georgian"), ("Բարեւ աշխարհ", "Armenian"),
    ("你好世界", "Han"), ("こんにちは世界", "Japanese"), ("안녕하세요", "Hangul"), ("1234 !?", None),
])
def test_writing_system_detection(text, script):
    from litera.core import scripts

    assert scripts.detect(text)[0] == script


@pytest.mark.parametrize("text, model, expected", [
    ("Bugün hava çok güzel ve biz de dışarı çıkacağız", "tur+eng", "tur"),
    ("Усі люди народжуються вільними і рівними", "rus+ukr", "ukr"),
    ("Все люди рождаются свободными и равными", "rus+ukr", "rus"),
    ("این یک آزمایش است و پایان", "ara+fas", "fas"),
    ("Alle Menschen sind frei", "deu", "deu"),
])
def test_language_identified_from_text(text, model, expected):
    from litera.core import scripts
    from litera.core.pipeline import identify_language

    assert identify_language(text, model, scripts.detect(text)[0]) == expected


@pytest.mark.parametrize("joined, expected", [
    ("Yazarlarbukoşulların", "Yazarlar bu koşulların"),
    ("hedeflerdoğrultusunda", "hedefler doğrultusunda"),
    ("dikkatedilmesi", "dikkat edilmesi"),
    ("merhabadünya", "merhaba dünya"),
    ("kitaplarımızdakiler", "kitaplarımızdakiler"),     # one inflected word: not split
    ("karşılaştırılmıştır", "karşılaştırılmıştır"),
    ("değerlendirilmiştir", "değerlendirilmiştir"),
])
def test_lost_word_gaps_are_restored(joined, expected):
    from litera.core.wordsplit import split_text

    assert split_text(joined, "tur") == expected


def test_english_word_gaps():
    from litera.core.wordsplit import evidence, split_text

    assert split_text("Sendtheslidesto everyone", "eng") == "Send the slides to everyone"
    assert split_text("photographs", "eng") == "photographs"
    assert evidence("Please bring two copies of the finalreport") == "eng"
    assert evidence("Sendtheslidesto everyoneby") is None  # no evidence: nothing is split


def test_cjk_noise_removed_from_latin_text():
    from litera.core.pipeline import _latin_cleanup

    assert _latin_cleanup("önle一 mektedir。 tamam") == "önle- mektedir. tamam"
    assert _latin_cleanup("x 日本 y") == "x 日本 y"  # real CJK words stay


def test_dim_photo_of_white_paper_is_not_inverted():
    from litera.bench import camera

    font = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    if not __import__("os").path.exists(font):
        pytest.skip("font not available")
    rng = np.random.default_rng(7)
    photo = camera.printed_photo("Merhaba dünya, bu bir deneme.\nIşık az ama yazı okunmalı.", font, rng,
                                 condition="dim")
    assert not pp.is_dark_background(pp.to_gray_contrast(pp.normalize_size(photo)))
    assert pp.is_dark_background(pp.to_gray_contrast(dark_mode(render_text(SAMPLE_TEXT))))


def test_probe_view_keeps_print_at_full_size():
    from litera.core.pipeline import _probe_view

    page = np.full((3000, 2000), 255, np.uint8)
    cv2.putText(page, "TEXT HERE", (900, 2000), cv2.FONT_HERSHEY_SIMPLEX, 3, 0, 6)
    view = _probe_view(page)
    assert view.shape == (1100, 1100) and view.min() == 0  # the window with the ink, not a shrunk page


def test_neural_layout_reads_columns_in_order():
    from litera.core.neural import layout_lines

    items = []
    for i in range(5):  # two columns of five lines, side by side
        items.append((10, 60 + 30 * i, 300, 80 + 30 * i, f"L{i}", 0.9))
        items.append((420, 60 + 30 * i, 700, 80 + 30 * i, f"R{i}", 0.9))
    items.append((10, 10, 700, 30, "Title", 0.9))  # a title across both
    text = layout_lines(items, "neural/multi", "light").text
    assert text.split() == ["Title", "L0", "L1", "L2", "L3", "L4", "R0", "R1", "R2", "R3", "R4"]


def test_neural_layout_keeps_table_rows():
    from litera.core.neural import layout_lines

    items = []
    for i in range(5):  # a table: narrow cells, read row by row
        items.append((10, 10 + 30 * i, 90, 30 + 30 * i, f"a{i}", 0.9))
        items.append((400, 10 + 30 * i, 460, 30 + 30 * i, f"b{i}", 0.9))
        items.append((620, 10 + 30 * i, 700, 30 + 30 * i, f"c{i}", 0.9))
    lines = layout_lines(items, "neural/multi", "light").text.split("\n")
    assert lines[0] == "a0 b0 c0" and lines[4] == "a4 b4 c4"


@pytest.mark.parametrize("read, expected", [
    ("BISIKLET GIRIŞ IÇIN", "BİSİKLET GİRİŞ İÇİN"),       # capital I's that were İ
    ("sise yillar kasirganin", "şişe yıllar kasırganın"),  # the more common spelling
    ("Acil cikis", "Acil çıkış"),                          # "acil" is a word: kept
    ("SU MALZEMELERI", "SU MALZEMELERİ"),                 # "su" (water) kept, though "şu" is commoner
    ("STATION ACTIVE", "STATION ACTIVE"),                  # English in capitals keeps its I
    ("Generative Recurrent", "Generative Recurrent"),      # English terms in Turkish text
    ("zoman dinya olorak", "zaman dünya olarak"),          # one letter away from a common word
    ("çalışmalarımızdan kitaplarımızdakiler", "çalışmalarımızdan kitaplarımızdakiler"),
])
def test_turkish_words_restored_by_use(read, expected):
    from litera.core import turkish

    assert turkish.restore(read) == expected


def test_turkish_letter_misreads():
    from litera.core import turkish

    fixed = turkish.restore(turkish.fix_letters("DOČAL DESTEČi İNGİLİ2 GiRişi SANDViÇ"))
    assert fixed == "DOĞAL DESTEĞİ İNGİLİZ GİRİŞİ SANDVİÇ"


@pytest.mark.parametrize("text, expected", [
    ("Yapay zekâ a ve görüntüu\nişleme birlikte çaligir", "tur"),   # "a", "ve" are Czech too
    ("GÖRÜNTÜ İŞLEME ÖDEVİ\nSON GECEYE KALDI", "tur"),            # "son" is French too
    ("No smoking", "eng"),                                          # "no" is Spanish too
    ("Stay strong", "eng"),
    ("Can you help me", "eng"),
    ("oldugu blede butip hich yer sarsatloa olduk", "tur"),         # handwriting read badly
    ("Die Katze sitzt auf dem Tisch und schläft", "deu"),
    ("O sol nasce para todos", "por"),
])
def test_language_from_common_words(text, expected):
    from litera.core.pipeline import identify_language

    assert identify_language(text, "neural/multi", "Latin") == expected
