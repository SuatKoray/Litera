"""
The neural engine (litera/core/ppocr.py) reading Litera's sample images.

Needs the models: LITERA_NEURAL_MODELS=<folder> (RapidOCR's model files, or
tools/build_site.py --download). Without them Litera uses Tesseract alone.
"""

from __future__ import annotations

import os
import pathlib

import cv2
import numpy as np
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]

pytestmark = pytest.mark.skipif(not os.environ.get("LITERA_NEURAL_MODELS"), reason="needs LITERA_NEURAL_MODELS")


def read(name: str):
    from litera.core import neural

    img = cv2.imdecode(np.fromfile(str(ROOT / "samples" / name), np.uint8), cv2.IMREAD_COLOR)
    return neural.run_neural(img)


def test_reads_a_shadowed_page():
    out = read("Gölgeli ve eğik sayfa.jpg")
    assert out.engine == "neural" and "dijital metne çevirir" in out.text
    assert len(out.words) > 20  # one box per word, not per line


def test_upside_down_page_in_order():
    assert read("Ters çekilmiş sayfa.jpg").text.startswith("Görüntü işleme dersi")


def test_sideways_russian_with_its_own_model():
    out = read("Rusça, yan çekilmiş.png")
    assert out.text.startswith("Распознавание текста")


def test_whole_pipeline_names_the_language():
    from litera.core.pipeline import OcrOptions, run_document

    doc = run_document((ROOT / "samples" / "Mavi kalem, defter.jpg").read_bytes(), OcrOptions())
    assert doc["language"] == "tur" and "şarj etsin" in doc["text"]
