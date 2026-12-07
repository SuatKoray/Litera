<p align="center">
  <img src="web/static/icons/icon-192.png" width="96" alt="Litera icon">
</p>

<h1 align="center">Litera</h1>

<p align="center">
  Photo and live camera to text in 120+ languages. Litera cleans up the image with OpenCV, finds
  which way is up and which writing system it is, then reads it with two engines: Tesseract 5 for
  printed text and a PP-OCRv6 neural network for handwriting, camera frames and signs. Runs offline
  on Windows, and phones can use it over Wi-Fi.
</p>

<p align="center">
  <img src="docs/screenshot-desktop.png" alt="Litera on Windows: recognised words highlighted on the image, editable text on the right, processing steps below">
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
[OCRTurk](https://github.com/metunlp/ocrturk) benchmark photographed on a desk. Language on automatic,
measured on a Windows laptop.

| Set | Images | Plain Tesseract | Litera | Alphabet named right | Time |
|---|---:|---:|---:|---:|---:|
| Turkish handwriting: 14 fonts, 8 inks, 9 papers, dim / shadow / blur | 48 | 42.0 % | **96.5 %** | 100 % | 3.3 s |
| English handwriting: 19 fonts | 24 | 37.0 % | **85.6 %** | 96 % | 2.9 s |
| Signs and screens on busy backgrounds | 32 | 58.5 % | **98.1 %** | 100 % | 2.3 s |
| Cheap webcam: 640 px, noisy, heavily compressed | 40 | 52.7 % | **98.2 %** | 100 % | 2.3 s |
| 16 languages in 12 writing systems | 27 | 30.0 % | **94.0 %** | 96 % | 2.7 s |
| Real Turkish document pages (OCRTurk), photographed | 30 | 58.3 % | **83.4 %** | 100 % | 8 s |

Character accuracy (100 − CER). *Plain Tesseract* reads the photo as it is with Turkish + English.
On document pages the order-free word score is 87.5 %: most of the remaining gap is reading order in
tables and multi-column layouts, not misread words.
Reproduce with `python -m litera.bench.make_sets` and `python -m litera.bench.benchmark --sets data/bench`.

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
  reading is kept. Turkish letters the neural reading misses (ı, ş, ğ) are restored with a
  222,000-word Turkish lexicon.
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

### Use it from a phone

Click the phone button in the toolbar, switch on *Open to devices on the network* and scan the QR code
with the phone (same Wi-Fi; allow Windows' firewall prompt once). On Android choose *Add to Home
screen*, on iPhone *Share → Add to Home Screen*. *Take photo* opens the phone camera and the photo is
read at once. Browsers allow a live camera stream only on secure (HTTPS) pages, so the continuous
live scan runs on the computer.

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
       ─► Tesseract LSTM on 3 candidate images ─► writing system verified ─┐
       ─► PP-OCRv6 on the colour image (in parallel), script model if needed ─┴► engine choice
       ─► word gaps and Turkish letters restored ─► writing system + language named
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
| Neural recognition | PP-OCRv6 DBNet text detection + multilingual recogniser (18,707 characters) | Handwriting, coloured ink, low-quality camera frames |
| Engine choice | Tesseract kept at ≥ 90 % confidence; otherwise the clearly more confident engine | Dictionaries win on print, the network on handwriting |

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
├── data/               Turkish and English word lists (from Tesseract's dictionaries)
├── bench/              camera simulator, labelled sets and the benchmark
└── server.py           Starlette app and REST API
web/                    interface (HTML, CSS, JS), no build step
launcher/               Litera.exe (Go): setup, window, clean shutdown
scripts/setup.ps1       first-run setup, everything inside the folder
tests/                  pytest suite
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
```

## Roadmap

- Translation of the recognised text
- Live camera scan on phones through a local HTTPS certificate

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
- **Telefondan kullan:** Araç çubuğundaki telefon düğmesi → ağa aç → QR kodu okut.
- **Alfabeyi ve dili söyler:** Okunan metnin yazı sistemi (Latin, Kiril, Arap, Çin, Korece...) ve dili
  metnin üstünde görünür.
- **Aranabilir PDF:** "PDF kaydet", fotoğrafı düzeltilmiş, temiz bir sayfaya çevirir; içindeki metin
  aranabilir ve kopyalanabilir.

Kamera fotoğrafına benzeyen 201 etiketli görüntüde (el yazısı, tabela, ucuz webcam, 16 dil, gerçek
Türkçe belgeler) Litera'nın karakter doğruluğu el yazısında %96,5, tabelalarda %98,1, düşük
çözünürlüklü kamerada %98,2'dir; yalnız Tesseract bu görüntülerde %30–58 arasında kalır.

**Kurulum:** `Litera.exe`'ye çift tıklayın. İlk açılışta gerekli her şey yalnızca `Litera` klasörünün
içine indirilir. Kaldırmak için klasörü silmeniz yeterlidir.

**Ekip:** Suat Koray Ölmez, Abdulsamet Küçük, Oğuzhan Okumuş

## License

[MIT](LICENSE)
