<p align="center">
  <img src="web/static/icons/icon-192.png" width="96" alt="Litera icon">
</p>

<h1 align="center">Litera</h1>

<p align="center">
  Photo and live camera to text in 120+ languages. Litera cleans up the image with OpenCV, finds
  which way is up and which writing system it is, then reads it with two engines: Tesseract 5 for
  printed text and a PP-OCRv6 neural network for handwriting, camera frames and signs. Runs offline
  on Windows, and on phones as an app that reads on the phone itself:
  <a href="https://suatkoray.github.io/Litera/"><b>suatkoray.github.io/Litera</b></a>
</p>

<p align="center">
  <img src="docs/screenshot-desktop.png" alt="Litera on Windows: recognised words highlighted on the image, editable text on the right, processing steps below">
</p>

<p align="center">
  Project report (Turkish): <a href="docs/Litera_Proje_Raporu.pdf">docs/Litera_Proje_Raporu.pdf</a>
</p>

## Why

Most OCR demos work on clean scans. Real photos have shadows, glare, a tilted phone, a dark-mode
screen or a page held upside down. Litera puts the effort into **preprocessing** and shows every step,
so you can see why the result is right (or why it is not).

### Measured on camera-like photos

201 labelled images that look like phone and webcam photos, each with its exact text, built by
[`litera/bench/make_sets.py`](litera/bench/make_sets.py): handwriting in 8 ink colours on white,
lined, squared, sticky-note and kraft paper, under dim light, hand shadows and blur; signs and screens;
a cheap 640 px webcam; 16 languages in 12 writing systems; and real Turkish document pages from the
[OCRTurk](https://github.com/metunlp/ocrturk) benchmark photographed on a desk. Language on automatic.

| Set | Images | Plain Tesseract | Litera, computer | Litera, phone |
|---|---:|---:|---:|---:|
| Turkish handwriting: 14 fonts, 8 inks, 9 papers, dim / shadow / blur | 48 | 42.0 % | **98.5 %** | 98.1 % |
| English handwriting: 19 fonts | 24 | 37.0 % | **99.5 %** | 99.4 % |
| Signs and screens on busy backgrounds | 32 | 58.5 % | **99.6 %** | 99.5 % |
| Whiteboards, blackboards, walls, road signs, memes, slides (Turkish and English) | 87 | — | 98.4 % | **98.5 %** |
| Cheap webcam: 640 px, noisy, heavily compressed | 40 | 52.7 % | **99.5 %** | 99.0 % |
| 16 languages in 12 writing systems | 27 | 30.0 % | **94.0 %** ¹ | 87.2 % ² |
| Real Turkish document pages (OCRTurk), photographed | 30 | 58.3 % | **81.9 %** | 77.7 % ³ |

Character accuracy (100 − CER). *Plain Tesseract* reads the photo as it is with Turkish + English.
On the boards set the language was named right on 98.9 % of the images, in 3.1 s on the computer
and 2.0 s with the phone engine on average (2-core test machine). The
writing system was named right on every image of the first four sets, the language on 98–100 %.
On document pages the order-free word score is 89.6 %: most of the remaining gap is reading order in
tables and multi-column layouts, not misread words.
¹ Measured on Windows, whose Tesseract has the Armenian, Georgian and Greek data. ² The phone has no
models for Hebrew, Armenian and Georgian. ³ The phone also reads figure labels the reference text leaves out.
**Real photos.** Generated pictures show where the reader is weak; real ones show how good it is:

| Real set | Images | Litera, computer | Litera, phone |
|---|---:|---:|---:|
| Turkish handwriting by 51 writers ([turkish-handwriting-dataset](https://github.com/firatkizilirmakk/turkish-handwriting-dataset), line scans and photographed pages): characters | 126 | 80.4 % | 80.4 % |
| Turkish street signs, shop fronts and posters photographed with phones ([MTST 200](https://github.com/mubastan/mtst200)): labelled words found | 100 | 85.0 % | **85.4 %** |

The sign photos label only the main words of each picture (not the small print), so for them the
share of labelled words read exactly right is the fair measure.

Reproduce with `python -m litera.bench.make_sets`, `python -m litera.bench.benchmark --sets data/bench`
(computer) and `python tests/phone/bench.py <models> data/bench` (phone).

### What preprocessing alone does

On 40 deliberately degraded test images, preprocessing raises Tesseract's character accuracy from
**76.1 % to 98.9 %**:

| Scenario | Tesseract alone | Litera |
|---|---:|---:|
| Clean | 98.7 % | 98.7 % |
| Shadow across the page | 88.0 % | 99.3 % |
| Low light | 98.0 % | 98.0 % |
| Tilted 7° | 65.4 % | 98.9 % |
| Sensor noise | 98.7 % | 98.7 % |
| Blur | 99.5 % | 99.8 % |
| Dark-mode screen | 99.0 % | 99.0 % |
| Upside down | 0.0 % | 99.0 % |
| Sideways | 98.8 % | 99.0 % |
| Shadow + noise + tilt together | 14.7 % | 98.8 % |

Four fonts per scenario, Turkish text with ç ğ ı ö ş ü. Reproduce with `python -m litera.bench.benchmark`.

With the language left on **automatic**, Litera works out the language by itself:

| Text | Detected | Accuracy |
|---|---|---:|
| Turkish | Turkish + English | 100 % |
| German | German | 96 % |
| French | French | 100 % |
| Spanish | Spanish | 98 % |
| Polish | Polish | 100 % |
| Russian, photographed sideways | Russian (turned 90°) | 100 % |
| Arabic | Arabic | 98 % |
| Hindi | Hindi | 100 % |
| Chinese | Chinese (Simplified) | 95 % |
| Japanese | Japanese | 100 % |
| Korean | Korean | 100 % |

These cases run in the test suite (`tests/test_languages.py`). Real-photo results are added as the test set grows.

## Features

- **120+ languages and 35+ writing systems.** Pick a language, or let Litera detect the script
  (Latin, Cyrillic, Arabic, Han, Devanagari, Greek, Hangul, …) and choose the model itself.
  Script models read every language written in that alphabet.
- **Two engines.** Tesseract 5 with language dictionaries for print; PP-OCRv6 (ONNX Runtime) for
  handwriting, coloured ink, webcam frames and signs. Both read in parallel and the more confident
  reading is kept. Turkish letters the neural reading misses (ı, ş, ğ) are restored by how often
  each spelling is used in Turkish (313,572-word frequency list).
- **On the phone, by itself.** The phone app runs the same neural models in the browser (ONNX
  Runtime Web): no Wi-Fi or computer needed, photos never leave the phone, and after the first visit it
  works offline. Live camera scan, upside-down and sideways pages, other alphabets and the Turkish
  letter restorer included.
- **Live camera scan.** Point the camera at text and it is read continuously, Google Lens style.
  The sharpest recent frame is the one read, so text is read even while the hand moves, and a weaker
  reading of the same view never replaces a better one. A view that has been read well is not read
  again until the camera moves, which saves CPU and battery. *Freeze and read in detail* runs the full
  pipeline on the sharpest frame.
- **Names the alphabet and the language.** Every reading says which writing system it is in (Latin,
  Cyrillic, Greek, Arabic, Hebrew, Devanagari, Thai, Georgian, Armenian, Chinese, Japanese, Korean, …)
  and which language, also live in the camera view.
- **Read aloud.** The text, or the selected part of it, is spoken with the most natural voice the
  device has for its language (in Edge: Microsoft Emel / Ahmet for Turkish).
- **Any orientation.** Upside-down and sideways photos are turned upright automatically.
- **Hard conditions.** Shadow removal, adaptive noise reduction, CLAHE contrast, skew correction,
  page detection with perspective correction, dark-background inversion.
- **Images and PDFs.** JPG, PNG, WEBP, HEIC (iPhone), TIFF, BMP and PDFs up to 50 pages.
- **See what was read.** Every word is highlighted on the image and coloured by confidence;
  click one to select it in the text.
- **Every step visible.** The intermediate image of each preprocessing step, with its timing.
- **Desktop app.** `Litera.exe` opens in its own window and closes cleanly. Turkish and English
  interface, light and dark theme, history, keyboard shortcuts.
- **Searchable PDF.** *Save PDF* turns a photo or scan into a clean, upright page with the recognised
  text invisibly on top, so it can be searched and copied in any PDF reader.
- **Tap a word.** Tapping a box on the picture shows how sure Litera is and copies that whole line.
- **"Read something wrong?"** Correct the text and the image is saved with it in `testler/` on this
  computer, ready for `python -m litera.bench.benchmark --dir testler`.
- **Private.** OCR runs on your computer. History stores text only, never images. (Natural voices
  for reading aloud use the browser's online speech service.)

## Install on Windows

1. Download or clone this repository.
2. Double-click **`Litera.exe`**.

The first start sets up a private runtime in `Litera\runtime` (about 3–10 minutes, once):
portable Python from the official python.org NuGet package, Tesseract 5 (an existing installation is
reused; otherwise the UB Mannheim build is installed and copied into the folder) and every language
model. After that Litera runs entirely from its own folder.

`Litera.exe` is built from [`launcher/`](launcher) and attached to each [release](../../releases).
To build it yourself: `tools/build_launcher.sh` (Go 1.22+, works from any OS).

### Use it on a phone

Open **[suatkoray.github.io/Litera](https://suatkoray.github.io/Litera/)** on the phone, or scan the QR
code behind the phone button in the desktop app. On Android choose *Install app* or *Add to Home
screen*, on iPhone *Share → Add to Home Screen*.

The phone app is Litera's interface with the neural engine running on the phone: the PP-OCR pipeline
of the desktop app ported to JavaScript ([`web/static/local/engine.js`](web/static/local/engine.js))
with the same ONNX models, run by ONNX Runtime Web. The first visit downloads about 32 MB of models,
which stay on the phone; models for other alphabets (8–13 MB each) are fetched the first time they
are needed. It works on any network, offline after that, and nothing is uploaded.

The desktop app can also open itself to the local network (phone button → *Read with this computer's
power*), so a phone on the same Wi-Fi uses the computer's full pipeline with Tesseract. School and
café networks often keep devices from seeing each other; the phone app has no such limit.

### macOS / Linux

```bash
brew install tesseract tesseract-lang                      # macOS
sudo apt install tesseract-ocr tesseract-ocr-all           # Debian / Ubuntu

python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m litera.server
```

## How it works

```
upload ─► pages (image or PDF) ─► resize ─► page detection + perspective warp
       ─► grayscale (ink polarity decides inversion) ─► noise estimate ─► non-local means
       ─► shadow removal ─► CLAHE ─► orientation + script (Tesseract OSD, turn verified)
       ─► skew estimate ─► adaptive ∪ Otsu threshold, speck removal
       ─► PP-OCRv6: text map ─► line regions cut out (ROI) ─► each line read ─┐
          (a confident reading of a board, sign, slide or note is final)       │
       ─► Tesseract LSTM on 3 candidate images ─► writing system verified ─────┴► engine choice
       ─► word gaps, Turkish letters and misread words restored ─► writing system + language named
```

| Step | Method | Why |
|---|---|---|
| Page detection | Canny edges, largest convex quadrilateral (`approxPolyDP`), `warpPerspective` | Flattens a page photographed at an angle |
| Noise | Immerkær noise estimate, Non-Local Means with strength tied to it | Cleans noisy photos without blurring clean ones |
| Polarity | Sign of the pixels > 1.5 local σ from the local mean | Light-on-dark text is inverted; a white page in a dim room is not |
| Shadows | Background estimated by dilation + median blur, then divided out | Removes shadows and one-sided light |
| Contrast | CLAHE | Brings out faint and dim text |
| Orientation | Tesseract OSD; an unsure turn is checked by reading both ways | Turns 90° / 180° / 270° photos upright, reports the script |
| Skew | Projection-profile variance, coarse 1° then fine 0.1° search | Makes text lines horizontal |
| Threshold | Gaussian adaptive ∪ Otsu, connected-component filter | Clean black text on white |
| Recognition | Tesseract 5 LSTM on cleaned, binary and geometry-only images | Each candidate fails differently; the most confident wins |
| Neural recognition | PP-OCRv6 DBNet text detection (minimum-area boxes, unclip), perspective-straightened lines, orientation classifier, multilingual SVTR recogniser (18,707 characters) with CTC; single-alphabet models and turned lines tried on lines it cannot read ([`ppocr.py`](litera/core/ppocr.py), the same as the phone's [`engine.js`](web/static/local/engine.js)) | Handwriting, coloured ink, signs, low-quality camera frames; one box per word |
| Line order | Lines levelled by their common slant before the reading order is worked out; a handwritten line that climbs or falls is joined back into one row; one- and two-letter specks next to real text dropped | A page photographed askew or a slanted line is still read line by line |
| Second look | A weak reading (unsure, or a "line" as big as the picture) is read again at a smaller detector scale and kept when it reads clearly more | Hairline lettering, very large letters |
| Fast path | A confident neural reading (≥ 90 %, up to 600 letters, real words) is final and Tesseract is not run | Boards, signs and notes in about 3 s instead of up to 25 s |
| Engine choice | A very confident neural reading that covers the text wins; Tesseract kept at ≥ 90 % confidence; otherwise the clearly more confident engine | Dictionaries win on dense print, the network on photos and handwriting |
| Turkish letters | Each word's spelling chosen by how often it is used (2 million words of Turkish subtitles, [`tr_freq.txt.gz`](litera/data/tr_freq.txt.gz)): "sise" → "şişe", "BISIKLET" → "BİSİKLET", "acil" stays | The network often drops ş, ğ, ı and the dot of İ |
| Speller | An unknown word one letter away from one common word ("zoman" → "zaman", "dinya" → "dünya"); never a known word or a known stem with suffixes | Handwriting misreads |
| Language | Distinctive letters and function words; the share of common Turkish or English words; no name rather than a guess | "Yapay zekâ a ve görüntü" is not Czech, "No smoking" not Spanish |

In automatic mode:

1. Tesseract OSD names the writing system; that script's languages read the page
   (`rus+ukr` for Cyrillic, `ell` for Greek, …).
2. The writing system is verified, because OSD misjudges small print, photos and handwriting
   (on the Turkish document set it named Cyrillic or Arabic for a third of the pages). The
   inkiest part of the page is also read with the Latin model and, when the first reading is
   unsure, with every common writing system; a clearly more confident model takes over. Readings
   in which one letter makes up over 30 % of the text (a model inventing letters) are ignored.
3. Chinese and Japanese share characters, so both compete when either is detected.
4. Latin text is read with Turkish + English first. Function words and letters in that first pass
   (`die`, `und`, `ß`, `le`, `œ`, `ł`, …) shortlist the real language
   ([`langid.py`](litera/core/langid.py)); its own model re-reads the page and the most confident
   result is kept.
5. The neural reading must be in the same writing system. If Tesseract confidently read Cyrillic,
   Arabic, Korean, Thai, Greek or Devanagari, the network re-reads with its model for that script;
   for scripts it has no model for (Armenian, Georgian, Hebrew, …) its reading is dropped.
6. The result reports the writing system (from the Unicode blocks of the letters read) and a single
   language (function words for Latin text, letters only one language uses for Cyrillic and Arabic).

## Project layout

```
litera/
├── core/
│   ├── preprocess.py   OpenCV pipeline, one function per step
│   ├── engines.py      Tesseract: locating it, languages, OSD, recognition
│   ├── neural.py       PP-OCRv6 neural engine (RapidOCR + ONNX Runtime), line layout
│   ├── turkish.py      Turkish letter restoration (lexicon + vowel harmony)
│   ├── wordsplit.py    lost word gaps put back (word lists + Turkish morphology)
│   ├── scripts.py      writing system of a text from its Unicode blocks
│   ├── export.py       searchable PDF (cleaned page + invisible text layer)
│   ├── pipeline.py     end-to-end flow and candidate selection
│   ├── documents.py    images and PDF pages
│   ├── languages.py    language and script catalogue (EN / TR names)
│   ├── langid.py       language guess for Latin-script text
│   └── metrics.py      CER / WER
├── data/               Turkish and English word lists (from Tesseract's dictionaries), Turkish word frequencies
├── bench/              camera simulator, labelled sets and the benchmark
└── server.py           Starlette app and REST API
web/                    interface (HTML, CSS, JS), no build step
web/static/local/       phone app: engine.js (PP-OCR in JavaScript), turkish.js, local.js (answers /api on the phone)
tools/build_site.py     builds the phone app for GitHub Pages (models checked by SHA-256)
launcher/               Litera.exe (Go): setup, window, clean shutdown
scripts/setup.ps1       first-run setup, everything inside the folder
tests/                  pytest suite; tests/phone runs the phone engine in Node and in headless Chromium
```

## API

`POST /api/ocr` with `multipart/form-data`:

| Field | Values | Default |
|---|---|---|
| `file` | image or PDF, up to 40 MB | required |
| `lang` | `auto`, any installed code (`tur`, `deu+fra`, `script/Cyrillic`, …) | `auto` |
| `psm` | `3` auto, `4` columns, `6` block, `7` line, `11` sparse | `3` |
| `preprocess` | `true` / `false` | `true` |
| `detect_document` | `true` / `false` | `true` |
| `engine` | `auto`, `classic` (Tesseract), `neural` | `auto` |

The response has the full text and, per page, words with boxes and confidence, the language used,
timings and the image of every preprocessing step. `POST /api/live` reads one camera frame fast
(boxes in frame coordinates). `POST /api/feedback` stores an image with its correct text in `testler/`. `POST /api/pdf` returns a
searchable PDF.
`GET /api/languages` lists installed models, `GET /api/health` reports both engines.

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest
python -m litera.bench.benchmark                       # synthetic scenarios
python -m litera.bench.benchmark --dir testler         # photos reported in the app, each with a .txt of the true text

# phone engine (needs node): models once, then the engine in Node and the built app in a browser
python tools/build_site.py --download build/models
LITERA_PHONE_MODELS=build/models python -m pytest tests/phone
python tests/phone/bench.py build/models <labelled sets folder>
```

## Roadmap

- Translation of the recognised text

## Türkçe

Litera, fotoğraftaki ya da kameradaki yazıyı 120'den fazla dilde metne çeviren bir OCR uygulamasıdır.
Görüntü İşleme dersi için geliştirildi. Görüntü önce OpenCV ile iyileştirilir (gölge, ışık, gürültü,
eğiklik, ters çekim, açılı kâğıt), sonra iki motorla okunur: basılı yazı için Tesseract 5, el yazısı,
renkli kalem ve kamera görüntüsü için PP-OCRv6 yapay sinir ağı. Daha emin olan okuma seçilir. Her adım
arayüzde görülebilir.

- **Canlı tara:** Kamerayı yazıya tut, yazı sürekli okunur. Son anlardaki en net kare okunduğu için el
  kıpırdasa da yazı okunur.
- **Sesli oku:** Metni ya da seçili kısmı, cihazdaki en doğal sesle okur (Edge'de Emel / Ahmet).
- **Yanlış mı okudu?:** Doğrusunu yazınca görsel ve metin `testler` klasörüne kaydedilir; bu
  kayıtlarla Litera ölçülüp iyileştirilir.
- **Telefonda kendi başına:** [suatkoray.github.io/Litera](https://suatkoray.github.io/Litera/)
  adresini aç ya da bilgisayardaki telefon düğmesinin QR kodunu okut. Yapay zekâ modelleri telefonda
  çalışır: Wi-Fi ya da bilgisayar gerekmez, fotoğraflar telefondan çıkmaz, ilk açılıştan sonra
  internetsiz de okur. Canlı tarama telefonda da çalışır; "Ana ekrana ekle" ile uygulama olur.
- **Alfabeyi ve dili söyler:** Okunan metnin yazı sistemi (Latin, Kiril, Arap, Çin, Korece...) ve dili
  metnin üstünde görünür.
- **Aranabilir PDF:** "PDF kaydet", fotoğrafı düzeltilmiş, temiz bir sayfaya çevirir; içindeki metin
  aranabilir ve kopyalanabilir.

Kamera fotoğrafına benzeyen etiketli test görüntülerinde (el yazısı, tabela, ucuz webcam) Litera'nın bilgisayardaki karakter doğruluğu Türkçe el yazısında %98,5, İngilizce el
yazısında %99,5, tabelalarda %99,6, düşük çözünürlüklü kamerada %99,5'tir; yalnız Tesseract bu
görüntülerde %37–58,5 arasında kalır. Telefon uygulaması aynı görüntülerde %98,1 / %99,4 / %99,5 /
%99,0 doğruluğa ulaşır. Tahta, duvar ve tabela setinde doğruluk %98,4, 51 kişinin gerçek Türkçe el
yazısında %80,4'tür. Telefon deneme sürümü aynı yapay zekâ modellerini kullanır; OpenCV ön işleme hattı ve
Tesseract yalnızca bilgisayar sürümündedir.

**Kurulum:** Depoyu indirip bir klasöre çıkarın, [Releases](https://github.com/SuatKoray/Litera/releases)
bölümündeki `Litera.exe`'yi aynı klasöre koyup çift tıklayın. İlk açılışta gerekli her şey yalnızca `Litera` klasörünün
içine indirilir. Kaldırmak için klasörü silmeniz yeterlidir.

**Proje raporu:** [docs/Litera_Proje_Raporu.pdf](docs/Litera_Proje_Raporu.pdf): yöntemlerin konu
anlatımı, sistem tasarımı, kodun kritik bölümleri, kullanım kılavuzu ve test sonuçları.

**Ekip:** Suat Koray Ölmez, Abdulsamet Küçük, Oğuzhan Okumuş

## License

[MIT](LICENSE)

`litera/data/tr_freq.txt.gz` is built by `tools/build_freq.py` from [FrequencyWords](https://github.com/hermitdave/FrequencyWords) by Hermit Dave (OpenSubtitles 2018 word counts), licensed CC BY-SA 4.0.
