"""
Benchmark: how much does preprocessing help?

    python -m litera.bench.benchmark                  # synthetic scenarios
    python -m litera.bench.benchmark --dir data/test  # your own labelled photos
    python -m litera.bench.benchmark --json results/bench.json

For your own photos, put the true text of every `photo.jpg` next to it in
`photo.txt` (UTF-8). Accuracy is character accuracy, 100 - CER.
"""

from __future__ import annotations

import argparse
import json
import pathlib
from collections import defaultdict

import cv2

from litera.core.metrics import accuracy, cer, wer
from litera.core.pipeline import OcrOptions, run_ocr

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


def synthetic_cases():
    for font in available_fonts():
        base = render_text(SAMPLE_TEXT, font)
        for scen, img in scenarios(base).items():
            yield f"{pathlib.Path(font).stem}/{scen}", img, SAMPLE_TEXT


def folder_cases(folder: pathlib.Path):
    for p in sorted(folder.rglob("*")):
        if p.suffix.lower() in IMAGE_EXT and p.with_suffix(".txt").exists():
            yield str(p.relative_to(folder)), cv2.imread(str(p)), p.with_suffix(".txt").read_text(encoding="utf-8")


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
    args = ap.parse_args()

    cases = folder_cases(args.dir) if args.dir else synthetic_cases()
    rows = [evaluate(name, img, truth, args.lang) for name, img, truth in cases]
    summarize(rows)
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
