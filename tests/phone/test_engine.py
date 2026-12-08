"""
The phone engine (web/static/local/engine.js) reading Litera's sample images.

Runs in Node with the models run by ONNX Runtime for Python (tests/phone/bridge.py).
Needs node and the models: LITERA_PHONE_MODELS=<folder> (tools/build_site.py --download).
"""

from __future__ import annotations

import json
import os
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
MODELS = os.environ.get("LITERA_PHONE_MODELS")

pytestmark = pytest.mark.skipif(not MODELS or not shutil.which("node"), reason="needs node and LITERA_PHONE_MODELS")


def read(*names: str) -> dict:
    files = [str(ROOT / "samples" / n) for n in names]
    out = subprocess.run(["node", str(ROOT / "tests/phone/read.js"), MODELS, *files, "--json"],
                         capture_output=True, text=True, check=True, timeout=600).stdout
    return {pathlib.Path(r["file"]).name: r for r in map(json.loads, out.splitlines())}


def test_samples():
    r = read("Gölgeli ve eğik sayfa.jpg", "Ters çekilmiş sayfa.jpg", "Japonca.png", "Mavi kalem, defter.jpg",
             "Rusça, yan çekilmiş.png")
    page = r["Gölgeli ve eğik sayfa.jpg"]
    assert page["language"] == "tur" and "fotoğraflardaki yazıları dijital metne çevirir." in page["text"]
    upside = r["Ters çekilmiş sayfa.jpg"]
    assert upside["rotation"] == 180 and upside["text"].startswith("Görüntü işleme dersi")
    assert r["Japonca.png"]["script"] == "Japanese" and "文字を読み取る" in r["Japonca.png"]["text"]
    assert "Oğuzhan demo telefonunu şarj etsin" in r["Mavi kalem, defter.jpg"]["text"]
    russian = r["Rusça, yan çekilmiş.png"]
    assert russian["model"] == "cyrillic" and russian["language"] == "rus"
    assert russian["text"].startswith("Распознавание текста")
