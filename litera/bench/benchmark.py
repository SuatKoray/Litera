"""
Benchmark: how much does preprocessing help?

    python -m litera.bench.benchmark                  # synthetic scenarios
    python -m litera.bench.benchmark --dir testler    # photos reported as "read wrong" in the app
    python -m litera.bench.benchmark --json results/bench.json

For your own photos, put the true text of every `photo.jpg` next to it in
`photo.txt` (UTF-8). Accuracy is character accuracy, 100 - CER.
"""

from __future__ import annotations

import argparse
import json
import pathlib
from collections import defaultdict


import time

from litera.core import scripts
from litera.core.engines import run_tesseract, usable_lang
from litera.core.metrics import accuracy, bag_f1, bag_recall, cer, wer
from litera.core.pipeline import OcrOptions, run_ocr
from litera.core.preprocess import load_image

from .synth import SAMPLE_TEXT, available_fonts, render_text, scenarios

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}


def evaluate(name: str, img, truth: str, lang: str = "auto") -> dict:
    raw = run_ocr(img, OcrOptions(lang=lang, preprocess=False, include_images=False))
    pro = run_ocr(img, OcrOptions(lang=lang, preprocess=True, include_images=False))
    return {
        "case": name,
        "raw_accuracy": round(accuracy(truth, raw["text"]), 1),
        "litera_accuracy": round(accuracy(truth, pro["text"]), 1),
        "raw_cer": round(cer(truth, raw["text"]), 4),
        "litera_cer": round(cer(truth, pro["text"]), 4),
        "raw_wer": round(wer(truth, raw["text"]), 4),
        "litera_wer": round(wer(truth, pro["text"]), 4),
        "language": pro["language"],
        "ms": pro["timings_ms"]["total"],
    }


UNSPACED = {"Han", "Japanese", "Thai", "Lao", "Khmer", "Myanmar", "Tibetan"}


def evaluate_labelled(name: str, img, truth: str, meta: dict, engine: str = "auto", lang: str = "auto") -> dict:
    """One labelled image, read the way the app reads it. Scores text, writing system and language."""
    t0 = time.perf_counter()
    if engine == "baseline":
        # What a plain Tesseract app does: the photo as it is, Turkish + English.
        r = run_tesseract(img, lang=usable_lang("tur+eng"), psm=3)
        out = {"text": r.text, "engine": "tesseract", "model": r.lang, "language": r.lang,
               "script": scripts.detect(r.text)[0], "mean_confidence": r.mean_conf, "candidates": []}
    else:
        out = run_ocr(img, OcrOptions(lang=lang, engine=engine, include_images=False))
    ms = round((time.perf_counter() - t0) * 1000)
    script = meta.get("script")
    chars = script in UNSPACED
    ref, hyp = truth, out["text"]
    if chars:  # spacing in unspaced scripts is not an error
        ref, hyp = "".join(ref.split()), "".join(hyp.split())
    return {
        "case": name, "set": meta.get("set", ""), "condition": meta.get("condition", ""),
        "accuracy": round(accuracy(ref, hyp), 1), "word_f1": round(bag_f1(truth, out["text"], chars), 1),
        "word_recall": round(bag_recall(truth, out["text"], chars), 1),
        "engine": out["engine"], "model": out.get("model", ""), "language": out["language"],
        "script": out.get("script"), "script_ok": None if not script else out.get("script") == script,
        "language_ok": None if not meta.get("lang") else out["language"] == meta["lang"],
        "confidence": out["mean_confidence"], "ms": ms, "text": out["text"],
        "osd_script": (out.get("preprocess") or {}).get("script"), "inverted": (out.get("preprocess") or {}).get("inverted"),
        "candidates": [[c["engine"], c["language"], c["mean_confidence"], c["word_count"]] for c in out.get("candidates", [])],
    }


def labelled_cases(folder: pathlib.Path):
    """Images with <name>.txt (truth) and optionally <name>.json (set, condition, lang, script)."""
    for p in sorted(folder.rglob("*")):
        if p.suffix.lower() in IMAGE_EXT and p.with_suffix(".txt").exists():
            meta_file = p.with_suffix(".json")
            meta = json.loads(meta_file.read_text(encoding="utf-8")) if meta_file.exists() else {}
            meta.setdefault("set", p.parent.name)
            yield (str(p.relative_to(folder)).replace("\\", "/"), p,
                   p.with_suffix(".txt").read_text(encoding="utf-8-sig"), meta)


def summarize_labelled(rows: list[dict]) -> dict:
    """Averages per set and per condition."""
    def avg(items, key):
        vals = [r[key] for r in items if r.get(key) is not None]
        return round(sum(vals) / len(vals), 1) if vals else None

    def rate(items, key):
        vals = [r[key] for r in items if r.get(key) is not None]
        return round(100 * sum(vals) / len(vals), 1) if vals else None

    groups: dict[str, list] = defaultdict(list)
    for r in rows:
        groups[r["set"]].append(r)
        groups[f'{r["set"]}/{r["condition"]}'].append(r)
    table = {k: {"n": len(v), "accuracy": avg(v, "accuracy"), "word_f1": avg(v, "word_f1"),
                 "word_recall": avg(v, "word_recall"),
                 "script_ok": rate(v, "script_ok"), "language_ok": rate(v, "language_ok"),
                 "neural_share": round(100 * sum(r["engine"] == "neural" for r in v) / len(v)),
                 "ms": avg(v, "ms")} for k, v in sorted(groups.items())}
    table["ALL"] = {"n": len(rows), "accuracy": avg(rows, "accuracy"), "word_f1": avg(rows, "word_f1"),
                    "word_recall": avg(rows, "word_recall"),
                    "script_ok": rate(rows, "script_ok"), "language_ok": rate(rows, "language_ok"),
                    "ms": avg(rows, "ms")}
    return table


def synthetic_cases():
    for font in available_fonts():
        base = render_text(SAMPLE_TEXT, font)
        for scen, img in scenarios(base).items():
            yield f"{pathlib.Path(font).stem}/{scen}", img, SAMPLE_TEXT


def folder_cases(folder: pathlib.Path):
    for p in sorted(folder.rglob("*")):
        if p.suffix.lower() in IMAGE_EXT and p.with_suffix(".txt").exists():
            # load_image (not cv2.imread) so that folder names with Turkish letters work on Windows
            yield str(p.relative_to(folder)), load_image(p.read_bytes()), p.with_suffix(".txt").read_text(encoding="utf-8-sig")


def summarize(rows: list[dict]) -> None:
    print(f'{"Case":44} {"Raw %":>7} {"Litera %":>9} {"Gain":>7} {"ms":>6}')
    print("-" * 78)
    for r in rows:
        gain = r["litera_accuracy"] - r["raw_accuracy"]
        print(f'{r["case"]:44} {r["raw_accuracy"]:7.1f} {r["litera_accuracy"]:9.1f} {gain:+7.1f} {r["ms"]:6d}')
    if not rows:
        return
    groups = defaultdict(list)
    for r in rows:
        groups[r["case"].split("/")[-1].rsplit(".", 1)[0] if "/" in r["case"] else "all"].append(r)
    print("\nBy scenario")
    for k, v in groups.items():
        raw = sum(x["raw_accuracy"] for x in v) / len(v)
        pro = sum(x["litera_accuracy"] for x in v) / len(v)
        print(f"  {k:24} {raw:6.1f} -> {pro:6.1f}")
    raw = sum(r["raw_accuracy"] for r in rows) / len(rows)
    pro = sum(r["litera_accuracy"] for r in rows) / len(rows)
    print(f"\nAVERAGE over {len(rows)} images: raw {raw:.1f}%  ->  Litera {pro:.1f}%  ({pro - raw:+.1f})")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", type=pathlib.Path, help="folder of labelled photos")
    ap.add_argument("--lang", default="auto")
    ap.add_argument("--json", type=pathlib.Path, help="save rows as JSON")
    ap.add_argument("--sets", type=pathlib.Path, help="folder of sets made by litera.bench.make_sets")
    ap.add_argument("--engine", default="auto", choices=["auto", "classic", "neural", "baseline"])
    args = ap.parse_args()

    if args.sets:
        rows = [evaluate_labelled(name, load_image(path.read_bytes()), truth, meta, args.engine, args.lang)
                for name, path, truth, meta in labelled_cases(args.sets)]
        for k, v in summarize_labelled(rows).items():
            print(f"{k:28} {v}")
        if args.json:
            args.json.parent.mkdir(parents=True, exist_ok=True)
            args.json.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
        return
    cases = folder_cases(args.dir) if args.dir else synthetic_cases()
    rows = [evaluate(name, img, truth, args.lang) for name, img, truth in cases]
    summarize(rows)
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
