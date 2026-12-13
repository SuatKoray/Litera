"""
Build litera/data/tr_freq.txt.gz: how often Turkish word forms are used.

Source: FrequencyWords by Hermit Dave (github.com/hermitdave/FrequencyWords,
content/2018/tr/tr_full.txt), word counts from the OpenSubtitles 2018 corpus,
CC BY-SA 4.0. Kept: words of letters only used 20 times or more (the speller
corrects a misread word to one of these: "zoman" -> "zaman"), and those used 10
times or more that share their unaccented form with another spelling or carry
Turkish letters, since the letter restorer chooses between them ("sise" or
"şişe", "acil" or "açıl").

Format: words from the most to the least used; a line "#n" starts the words
used about 2^(n/2) times.

    python tools/build_freq.py path/to/tr_full.txt
"""

from __future__ import annotations

import argparse
import collections
import gzip
import math
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from litera.core.turkish import DATA, fold  # noqa: E402

MIN_COUNT, MIN_COUNT_ALL = 10, 20


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("counts", type=pathlib.Path, help="tr_full.txt (word count per line)")
    ap.add_argument("--out", type=pathlib.Path, default=DATA.with_name("tr_freq.txt.gz"))
    args = ap.parse_args()

    letters = re.compile(r"^[a-zçğıöşüâîû]+$")
    counts: dict[str, int] = {}
    with open(args.counts, encoding="utf-8") as f:
        for line in f:
            word, _, n = line.rstrip("\n").rpartition(" ")
            if n.isdigit() and int(n) >= MIN_COUNT and letters.match(word):
                counts[word] = int(n)
    with gzip.open(DATA, "rt", encoding="utf-8") as f:
        lexicon = set(f.read().split())
    groups: dict[str, int] = collections.Counter(fold(w) for w in set(counts) | lexicon)
    kept = sorted((w for w in counts if counts[w] >= MIN_COUNT_ALL or groups[fold(w)] > 1 or fold(w) != w),
                  key=lambda w: (-counts[w], w))
    lines, level = [], None
    for w in kept:
        b = int(2 * math.log2(counts[w]))
        if b != level:
            lines.append(f"#{b}")
            level = b
        lines.append(w)
    args.out.write_bytes(gzip.compress("\n".join(lines).encode("utf-8"), 9, mtime=0))
    print(f"{args.out}: {len(kept)} words, {args.out.stat().st_size / 1e3:.0f} kB")


if __name__ == "__main__":
    main()
