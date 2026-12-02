<p align="center">
  <img src="web/static/icons/icon-192.png" width="96" alt="Litera icon">
</p>

<h1 align="center">Litera</h1>

<p align="center">
  Photo to text in 120+ languages. Litera cleans up the photo with OpenCV, finds which way is up
  and which writing system it is, then reads it with Tesseract. Runs offline on Windows, and phones
  can use it over Wi-Fi.
</p>

<p align="center">
  <img src="docs/screenshot-desktop.png" alt="Litera on Windows: recognised words highlighted on the image, editable text on the right, processing steps below">
</p>

## Why

Most OCR demos work on clean scans. Real photos have shadows, glare, a tilted phone, a dark-mode
screen or a page held upside down. Litera puts the effort into **preprocessing** and shows every step,
so you can see why the result is right (or why it is not).

On 40 deliberately degraded test images, preprocessing raises character accuracy from **76.1 % to 98.9 %**:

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
- **Any orientation.** Upside-down and sideways photos are turned upright automatically.
- **Hard conditions.** Shadow removal, adaptive noise reduction, CLAHE contrast, skew correction,
  page detection with perspective correction, dark-background inversion.
- **Images and PDFs.** JPG, PNG, WEBP, HEIC (iPhone), TIFF, BMP and PDFs up to 50 pages.
- **See what was read.** Every word is highlighted on the image and coloured by confidence;
  click one to select it in the text.
- **Every step visible.** The intermediate image of each preprocessing step, with its timing.
- **Desktop app.** `Litera.exe` opens in its own window and closes cleanly. Turkish and English
  interface, light and dark theme, history, keyboard shortcuts.
- **Private.** Nothing leaves your computer. History stores text only, never images.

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

Start the server so other devices on the network can reach it, then open the printed address on the
phone (same Wi-Fi):

```powershell
runtime\env\python.exe -m litera.server --host 0.0.0.0
```

On Android choose *Add to Home screen*, on iPhone *Share → Add to Home Screen*. The camera button
takes a photo directly.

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
       ─► grayscale (invert dark backgrounds) ─► noise estimate ─► non-local means
       ─► shadow removal ─► CLAHE ─► orientation + script detection (Tesseract OSD)
       ─► skew estimate ─► adaptive ∪ Otsu threshold, speck removal
       ─► Tesseract LSTM on 3 candidate images ─► most confident result
```

| Step | Method | Why |
|---|---|---|
| Page detection | Canny edges, largest convex quadrilateral (`approxPolyDP`), `warpPerspective` | Flattens a page photographed at an angle |
| Noise | Immerkær noise estimate, Non-Local Means with strength tied to it | Cleans noisy photos without blurring clean ones |
| Shadows | Background estimated by dilation + median blur, then divided out | Removes shadows and one-sided light |
| Contrast | CLAHE | Brings out faint and dim text |
| Orientation | Tesseract OSD | Turns 90° / 180° / 270° photos upright, reports the script |
| Skew | Projection-profile variance, coarse 1° then fine 0.1° search | Makes text lines horizontal |
| Threshold | Gaussian adaptive ∪ Otsu, connected-component filter | Clean black text on white |
| Recognition | Tesseract 5 LSTM on cleaned, binary and geometry-only images | Each candidate fails differently; the most confident wins |

In automatic mode:

1. Tesseract OSD names the writing system; that script's languages read the page
   (`rus+ukr` for Cyrillic, `ell` for Greek, …).
2. When OSD cannot tell (Arabic and Devanagari often defeat it), the common writing systems are
   probed on a small copy and the most confident one wins.
3. Chinese and Japanese share characters, so both compete when either is detected.
4. Latin text is read with Turkish + English first. Function words and letters in that first pass
   (`die`, `und`, `ß`, `le`, `œ`, `ł`, …) shortlist the real language
   ([`langid.py`](litera/core/langid.py)); its own model re-reads the page and the most confident
   result is kept.

## Project layout

```
litera/
├── core/
│   ├── preprocess.py   OpenCV pipeline, one function per step
│   ├── engines.py      Tesseract: locating it, languages, OSD, recognition
│   ├── pipeline.py     end-to-end flow and candidate selection
│   ├── documents.py    images and PDF pages
│   ├── languages.py    language and script catalogue (EN / TR names)
│   ├── langid.py       language guess for Latin-script text
│   └── metrics.py      CER / WER
├── bench/              synthetic degradations and the benchmark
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

The response has the full text and, per page, words with boxes and confidence, the language used,
timings and the image of every preprocessing step. `GET /api/languages` lists installed models,
`GET /api/health` reports the engine.

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest
python -m litera.bench.benchmark                       # synthetic scenarios
python -m litera.bench.benchmark --dir path/to/photos  # your photos, each with a .txt of the true text
```

## Roadmap

- Handwriting with a neural recogniser alongside Tesseract
- Read aloud (text to speech)
- Translation of the recognised text

## Türkçe

Litera, fotoğraftaki yazıyı 120'den fazla dilde metne çeviren bir OCR uygulamasıdır. Görüntü İşleme
dersi için geliştirildi. Fotoğraf önce OpenCV ile iyileştirilir (gölge, ışık, gürültü, eğiklik, ters
çekim, açılı kâğıt), sonra Tesseract ile okunur. Her adım arayüzde görülebilir.

**Kurulum:** `Litera.exe`'ye çift tıklayın. İlk açılışta gerekli her şey yalnızca `Litera` klasörünün
içine indirilir. Kaldırmak için klasörü silmeniz yeterlidir.

**Ekip:** Suat Koray Ölmez, Abdulsamet Küçük, Oğuzhan Okumuş

## License

[MIT](LICENSE)
