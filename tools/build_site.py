"""
Build the phone app: Litera's web interface with the on-device engine, as a
static site (GitHub Pages).

    python tools/build_site.py --out _site --ort <onnxruntime-web dist> --models <dir>
    python tools/build_site.py --download <dir>     # fetch the models (checked by SHA-256)
    python tools/build_site.py --data-only          # engine data as JSON (tests)

The site is the same interface as the desktop app (web/) with
`data-mode="local"`: web/static/local/local.js answers the interface's /api
requests in the browser, with the models below run by ONNX Runtime Web.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import shutil
import sys
import time
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from litera.core import scripts  # noqa: E402
from litera.core.langid import _BOTH_CASES, STOPWORDS  # noqa: E402
from litera.core.languages import LANGUAGES  # noqa: E402

BASE = "https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/"
# name -> (path under BASE, SHA-256). The desktop app uses the same files (rapidocr 3.10).
MODELS = {
    "det": ("PP-OCRv6/det/PP-OCRv6_det_small.onnx", "090f04abcd9d9a7498bc4ebf677e4cb9bdce1fe4197ddb7e529f1ef44e1ff94f"),
    "cls": ("PP-OCRv4/cls/ch_ppocr_mobile_v2.0_cls_mobile.onnx",
            "e47acedf663230f8863ff1ab0e64dd2d82b838fceb5957146dab185a89d6215c"),
    "rec-multi": ("PP-OCRv6/rec/PP-OCRv6_rec_small.onnx", "6f327246b50388f3c176ae304bd95767ea6dc0c9ae92153ef8cbe210b3c14884"),
    "rec-cyrillic": ("PP-OCRv5/rec/cyrillic_PP-OCRv5_rec_mobile.onnx",
                     "90f761b4bfcce0c8c561c0cb5c887b0971d3ec01c32164bdf7374a35b0982711"),
    "rec-arabic": ("PP-OCRv5/rec/arabic_PP-OCRv5_rec_mobile.onnx",
                   "c1192e632d0baa9146ae5b756a0e635e3dc63c1733737ebfd1629e87144e9295"),
    "rec-korean": ("PP-OCRv5/rec/korean_PP-OCRv5_rec_mobile.onnx",
                   "cd6e2ea50f6943ca7271eb8c56a877a5a90720b7047fe9c41a2e541a25773c9b"),
    "rec-th": ("PP-OCRv5/rec/th_PP-OCRv5_rec_mobile.onnx", "de541dd83161c241ff426f7ecfd602a0ba77d686cf3ab9a6c255ea82fd08006e"),
    "rec-el": ("PP-OCRv5/rec/el_PP-OCRv5_rec_mobile.onnx", "b4368bccd557123c702b7549fee6cd1e94b581337d1c9b65310f109131542b7f"),
    "rec-devanagari": ("PP-OCRv5/rec/devanagari_PP-OCRv5_rec_mobile.onnx",
                       "d6f0a906580e3fa6b324a318718f1f31f268b6ea8ef985f91c2012a37f52c91e"),
    "rec-ta": ("PP-OCRv5/rec/ta_PP-OCRv5_rec_mobile.onnx", "a42448808b7dea87597336f12438935f40353f1949e8360acd9e06b4da21bfe1"),
    "rec-te": ("PP-OCRv5/rec/te_PP-OCRv5_rec_mobile.onnx", "a3690451b50028a09a3316a1274f7c05728151ea3f8fd392696397a7fefcbd92"),
    # Larger and Latin-only readers, measured against the ones above on real handwriting and signs.
    "rec-latin": ("PP-OCRv5/rec/latin_PP-OCRv5_rec_mobile.onnx",
                  "b20bd37c168a570f583afbc8cd7925603890efbcdc000a59e22c269d160b5f5a"),
    "rec-multi-medium": ("PP-OCRv6/rec/PP-OCRv6_rec_medium.onnx",
                         "eef444829dbbe18d7fea59a3f6eb75647518d2b3a9568d27c92e42940204894b"),
    "det-medium": ("PP-OCRv6/det/PP-OCRv6_det_medium.onnx",
                   "92078b7355007ccfffcd4c8cd441a3afd4538904d06881b29a155e1e679907c2"),
}

# Languages offered on the phone, by the recogniser that reads them.
PHONE_LANGUAGES = {
    "multi": "tur eng deu fra spa por ita nld pol ces slk ron hun swe dan nor fin est lav lit hrv slv sqi bos "
             "cat glg eus isl gle cym mlt lat ind msa tgl vie aze uzb afr swa chi_sim chi_tra jpn",
    "cyrillic": "rus ukr bel bul srp mkd kaz kir",
    "arabic": "ara fas urd uig",
    "korean": "kor",
    "th": "tha",
    "el": "ell",
    "devanagari": "hin mar nep san",
    "ta": "tam",
    "te": "tel",
}
POPULAR = ["tur", "eng", "deu", "fra", "spa", "ara", "rus", "chi_sim", "jpn", "kor"]

ENGINE_FILES = ["engine.js", "turkish.js", "words.js", "local.js"]


def engine_data() -> dict:
    """Word lists, letters and names the engine and the interface need."""
    languages = []
    for model, codes in PHONE_LANGUAGES.items():
        for code in codes.split():
            en, tr = LANGUAGES.get(code, (code, code))
            languages.append({"code": code, "en": en, "tr": tr, "kind": "language", "model": model})
    return {
        "stopwords": {lang: sorted(words) for lang, words in STOPWORDS.items()},
        "letters": dict(_BOTH_CASES),
        "languages": languages,
        "popular": POPULAR,
        "scripts": {name: list(pair) for name, pair in scripts.NAMES.items()},
        "names": {code: list(pair) for code, pair in LANGUAGES.items()},
    }


def download(dest: pathlib.Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    for name, (path, sha) in MODELS.items():
        target = dest / f"{name}.onnx"
        if target.exists() and hashlib.sha256(target.read_bytes()).hexdigest() == sha:
            continue
        for attempt in range(4):
            try:
                with urllib.request.urlopen(BASE + path, timeout=120) as r:
                    data = r.read()
                if hashlib.sha256(data).hexdigest() != sha:
                    raise ValueError(f"{name}: checksum mismatch")
                target.write_bytes(data)
                print(f"  {name}: {len(data) / 1e6:.1f} MB")
                break
            except Exception as exc:  # noqa: BLE001
                if attempt == 3:
                    raise
                print(f"  {name}: retrying ({exc})")
                time.sleep(5 * (attempt + 1))


def characters(model: pathlib.Path) -> list[str]:
    """A recogniser's characters (stored in the model), with CTC's blank first and the space last."""
    import onnxruntime as ort

    meta = ort.InferenceSession(str(model), providers=["CPUExecutionProvider"]).get_modelmeta().custom_metadata_map
    return ["", *meta["character"].splitlines(), " "]


def build(out: pathlib.Path, ort_dist: pathlib.Path, models: pathlib.Path, url: str) -> None:
    web = ROOT / "web"
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(web / "static", out / "static", ignore=shutil.ignore_patterns("*.map"))
    shutil.copy(web / "manifest.webmanifest", out)
    shutil.copy(web / "sw.js", out)

    index = (web / "index.html").read_text(encoding="utf-8")
    index = index.replace('<html lang="tr">', '<html lang="tr" data-mode="local">', 1)
    scripts_html = "".join(f'  <script src="{src}" defer></script>\n' for src in
                           ["ort/ort.wasm.min.js", *(f"static/local/{f}" for f in ENGINE_FILES)])
    index = index.replace('  <script src="static/app.js" defer></script>', scripts_html + '  <script src="static/app.js" defer></script>')
    if "static/local/local.js" not in index:
        raise SystemExit("index.html: could not add the engine scripts")
    (out / "index.html").write_text(index, encoding="utf-8")

    # ONNX Runtime Web, the WebAssembly build only (no WebGPU/WebNN code).
    (out / "ort").mkdir()
    wanted = ["ort.wasm.min.js", "ort-wasm-simd-threaded.wasm", "ort-wasm-simd-threaded.mjs"]
    missing = [f for f in wanted if not (ort_dist / f).exists()]
    if missing:
        raise SystemExit(f"onnxruntime-web: {missing} not in {ort_dist}: {sorted(p.name for p in ort_dist.iterdir())}")
    for f in wanted:
        shutil.copy(ort_dist / f, out / "ort" / f)

    # Models (versioned by content, so phones fetch a changed model again) and their characters.
    (out / "models").mkdir()
    manifest = {}
    for name in MODELS:
        src = models / f"{name}.onnx"
        data = src.read_bytes()
        tag = hashlib.sha256(data).hexdigest()[:10]
        file = f"{name}.{tag}.onnx"
        (out / "models" / file).write_bytes(data)
        entry = {"file": f"models/{file}", "bytes": len(data)}
        if name.startswith("rec-"):
            chars = f"models/{name}.{tag}.json"
            (out / chars).write_text(json.dumps(characters(src), ensure_ascii=False), encoding="utf-8")
            entry["chars"] = chars
        manifest[name] = entry
    (out / "static" / "local" / "models.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    # Word lists (gzip; served under a neutral name so no server re-encodes them).
    shutil.copy(ROOT / "litera" / "data" / "tr_words.txt.gz", out / "static" / "local" / "tr_words.dat")
    shutil.copy(ROOT / "litera" / "data" / "en_words.txt.gz", out / "static" / "local" / "en_words.dat")
    shutil.copy(ROOT / "litera" / "data" / "tr_freq.txt.gz", out / "static" / "local" / "tr_freq.dat")
    (out / "static" / "local" / "data.json").write_text(json.dumps(engine_data(), ensure_ascii=False), encoding="utf-8")

    # Sample images (not PDFs: the phone engine reads images).
    (out / "samples").mkdir()
    items = []
    for p in sorted((ROOT / "samples").iterdir()):
        if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}:
            shutil.copy(p, out / "samples" / p.name)
            items.append({"name": p.name, "url": f"samples/{p.name}"})
    (out / "samples" / "index.json").write_text(json.dumps({"items": items}, ensure_ascii=False), encoding="utf-8")

    # QR code of the site's address, for the "use on a phone" dialog.
    import segno

    segno.make(url, error="m").save(str(out / "static" / "local" / "qr.png"), scale=10, border=4,
                                    dark="#000000", light="#ffffff")
    (out / "static" / "local" / "site.json").write_text(json.dumps({"url": url, "built": time.strftime("%Y-%m-%d %H:%M")}),
                                                         encoding="utf-8")
    (out / ".nojekyll").write_text("")

    sw = (out / "sw.js").read_text(encoding="utf-8")
    version = hashlib.sha256(b"".join(p.read_bytes() for p in sorted(out.rglob("*")) if p.is_file()
                                      and p.suffix in {".js", ".css", ".html", ".json"})).hexdigest()[:10]
    (out / "sw.js").write_text(re.sub(r'const CACHE = "[^"]+";', f'const CACHE = "litera-{version}";', sw), encoding="utf-8")
    total = sum(p.stat().st_size for p in out.rglob("*") if p.is_file())
    print(f"site: {out} ({total / 1e6:.1f} MB, {len(manifest)} models)")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=pathlib.Path)
    ap.add_argument("--ort", type=pathlib.Path, help="onnxruntime-web's dist folder")
    ap.add_argument("--models", type=pathlib.Path, help="folder with the models (see --download)")
    ap.add_argument("--download", type=pathlib.Path, help="download the models into this folder")
    ap.add_argument("--url", default="https://suatkoray.github.io/Litera/")
    ap.add_argument("--data-only", action="store_true")
    args = ap.parse_args()
    if args.data_only:
        print(json.dumps(engine_data(), ensure_ascii=False))
        return
    if args.download:
        download(args.download)
    if args.out:
        build(args.out, args.ort, args.models or args.download, args.url)


if __name__ == "__main__":
    main()
