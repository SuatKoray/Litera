"""
Searchable PDF: the cleaned page image with an invisible text layer.

Every page goes through the same preprocessing as a reading (turned upright,
paper found and flattened, shadows removed, deskewed), so the PDF looks like
a scan. Tesseract then writes the page into a PDF with its recognised text
placed invisibly over each word: the file can be searched, selected and
copied in any PDF reader. Pages are joined with pypdfium2.
"""

from __future__ import annotations

import io

import numpy as np
import pytesseract

from .documents import load_pages
from .engines import configure_tesseract, detect_orientation, usable_lang
from .preprocess import preprocess

PDF_TIMEOUT = 90  # seconds per page


def page_pdf(image: np.ndarray, lang: str, clean: bool = True) -> bytes:
    """One page as a single-page searchable PDF."""
    if clean:
        from .pipeline import _rotation_helps  # late import: pipeline imports this package's modules

        pre = preprocess(image, orientation=detect_orientation, verify_rotation=_rotation_helps)
        image = pre.light
    configure_tesseract()
    return pytesseract.image_to_pdf_or_hocr(image, lang=usable_lang(lang), extension="pdf",
                                            config="--oem 1 --psm 3", timeout=PDF_TIMEOUT)


def searchable_pdf(data: bytes, lang: str, clean: bool = True) -> bytes:
    """An uploaded image or PDF as one searchable PDF, page by page."""
    import pypdfium2 as pdfium

    pages = [page_pdf(img, lang, clean) for img in load_pages(data)]
    if len(pages) == 1:
        return pages[0]
    merged = pdfium.PdfDocument.new()
    for blob in pages:
        merged.import_pages(pdfium.PdfDocument(blob))
    out = io.BytesIO()
    merged.save(out)
    return out.getvalue()
