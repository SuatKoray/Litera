"""
Input documents: single images and multi-page PDFs.

PDF pages are rasterised with pypdfium2 (pure wheel, works on Windows without
extra system libraries). pdf2image/poppler is used as a fallback.
"""

from __future__ import annotations

import io

import cv2
import numpy as np

from .preprocess import load_image

MAX_PDF_PAGES = 50
PDF_DPI = 300


def is_pdf(data: bytes) -> bool:
    return data[:1024].lstrip().startswith(b"%PDF-")


def _pages_pdfium(data: bytes, dpi: int) -> list[np.ndarray]:
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(data)
    try:
        if len(pdf) > MAX_PDF_PAGES:
            raise ValueError("pdf_too_long")
        pages = []
        for i in range(len(pdf)):
            pil = pdf[i].render(scale=dpi / 72).to_pil().convert("RGB")
            pages.append(cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2BGR))
        return pages
    finally:
        pdf.close()


def _pages_poppler(data: bytes, dpi: int) -> list[np.ndarray]:
    from pdf2image import convert_from_bytes, pdfinfo_from_bytes

    if int(pdfinfo_from_bytes(data).get("Pages", 0)) > MAX_PDF_PAGES:
        raise ValueError("pdf_too_long")
    return [cv2.cvtColor(np.array(p.convert("RGB")), cv2.COLOR_RGB2BGR) for p in convert_from_bytes(data, dpi=dpi)]


def pdf_pages(data: bytes, dpi: int = PDF_DPI) -> list[np.ndarray]:
    errors = []
    for loader in (_pages_pdfium, _pages_poppler):
        try:
            return loader(data, dpi)
        except ValueError:
            raise
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)
    raise ValueError("unreadable_pdf") from errors[-1]


def load_pages(data: bytes) -> list[np.ndarray]:
    """Decode an upload into one or more BGR page images."""
    if is_pdf(data):
        pages = pdf_pages(data)
        if not pages:
            raise ValueError("unreadable_pdf")
        return pages
    return [load_image(data)]


def encode_png(img: np.ndarray) -> bytes:
    ok, buf = cv2.imencode(".png", img)
    if not ok:
        raise RuntimeError("encode failed")
    return io.BytesIO(buf.tobytes()).getvalue()
