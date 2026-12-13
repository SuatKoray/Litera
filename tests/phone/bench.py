"""
Accuracy of the phone engine on Litera's labelled benchmark sets.

    python tests/phone/bench.py <models dir> <bench folder> [set ...] [--max-side 1600]

Runs web/static/local/engine.js in Node (tests/phone/read.js) and scores it
like the desktop benchmark (litera/bench/benchmark.py): character accuracy,
word F1, writing system and language.
"""

from __future__ import annotations

import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from litera.bench.benchmark import UNSPACED, labelled_cases, summarize_labelled  # noqa: E402
from litera.core.metrics import accuracy, bag_f1, bag_recall  # noqa: E402


def main() -> None:
    args = sys.argv[1:]
    max_side = "1600"
    if "--max-side" in args:
        i = args.index("--max-side")
        max_side = args[i + 1]
        del args[i:i + 2]
    models, folder, *sets = args
    folder = pathlib.Path(folder)
    cases = [c for c in labelled_cases(folder) if not sets or c[3].get("set") in sets or c[0].split("/")[0] in sets]
    proc = subprocess.run(["node", str(ROOT / "tests/phone/read.js"), models, *[str(c[1]) for c in cases], "--json",
                           "--max-side", max_side], capture_output=True, text=True, check=True)
    outs = {json.loads(line)["file"]: json.loads(line) for line in proc.stdout.splitlines() if line.startswith("{")}
    rows = []
    for name, path, truth, meta in cases:
        out = outs[str(path)]
        script = meta.get("script")
        ref, hyp = truth, out["text"]
        if script in UNSPACED:
            ref, hyp = "".join(ref.split()), "".join(hyp.split())
        rows.append({
            "case": name, "set": meta.get("set", ""), "condition": meta.get("condition", ""),
            "accuracy": round(accuracy(ref, hyp), 1), "word_f1": round(bag_f1(truth, out["text"], script in UNSPACED), 1),
            "word_recall": round(bag_recall(truth, out["text"], script in UNSPACED), 1),
            "engine": "neural", "language": out["language"], "script": out["script"],
            "script_ok": None if not script else out["script"] == script,
            "language_ok": None if not meta.get("lang") else out["language"] == meta["lang"],
            "ms": out["timings"]["total"], "model": out["model"], "text": out["text"],
        })
    table = summarize_labelled(rows)
    for key, v in table.items():
        if "/" not in key:
            print(f"{key:12} n={v['n']:3}  acc {v['accuracy']}  F1 {v['word_f1']}  recall {v['word_recall']}  script {v['script_ok']}  "
                  f"lang {v['language_ok']}  {v['ms']} ms")
    out = ROOT / "data" / "bench" / "phone-results.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"table": table, "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
