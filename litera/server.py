"""
Litera web server (Starlette + Uvicorn).

    python -m litera.server                   # http://localhost:8000
    python -m litera.server --host 0.0.0.0    # reachable from phones on the same Wi-Fi
    python -m litera.server --managed         # started by Litera.exe: quits when the window closes
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import pathlib
import socket
import time

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from litera import __version__
from litera.core.engines import installed_languages, tesseract_info
from litera.core.languages import LANGUAGES, POPULAR, SCRIPTS
from litera.core.pipeline import AUTO, OcrOptions, run_document

WEB_DIR = pathlib.Path(__file__).resolve().parent.parent / "web"
MAX_UPLOAD_MB = 40
ALLOWED_PSM = {3, 4, 6, 7, 11}

log = logging.getLogger("litera")

ERRORS = {
    "no_file": ("Görsel ya da PDF seçilmedi.", "No image or PDF was sent."),
    "empty_file": ("Gönderilen dosya boş.", "The file is empty."),
    "too_large": (f"Dosya {MAX_UPLOAD_MB} MB sınırını aşıyor.", f"The file is larger than {MAX_UPLOAD_MB} MB."),
    "unsupported_image": ("Bu dosya açılamadı. JPG, PNG, WEBP, BMP, TIFF, HEIC ya da PDF deneyin.",
                          "This file could not be opened. Try JPG, PNG, WEBP, BMP, TIFF, HEIC or PDF."),
    "unreadable_pdf": ("PDF açılamadı. Dosya bozuk ya da şifreli olabilir.",
                       "The PDF could not be opened. It may be damaged or password protected."),
    "pdf_too_long": ("PDF en fazla 50 sayfa olabilir.", "PDFs can have at most 50 pages."),
    "bad_language": ("Seçilen dil yüklü değil.", "The selected language is not installed."),
    "bad_psm": ("Geçersiz sayfa düzeni.", "Invalid page layout."),
    "engine_missing": ("OCR motoru bulunamadı. Litera.exe'yi yeniden çalıştırıp kurulumu tamamlayın.",
                       "The OCR engine was not found. Run Litera.exe again to finish setup."),
    "internal": ("Görüntü işlenirken beklenmeyen bir hata oluştu.", "Something went wrong while processing the image."),
}


def error(code: str, status: int) -> JSONResponse:
    tr, en = ERRORS[code]
    return JSONResponse({"error": {"code": code, "tr": tr, "en": en}}, status_code=status)


def _flag(value, default: bool) -> bool:
    if value is None:
        return default
    return str(value).lower() in {"1", "true", "on", "yes"}


# --------------------------------------------------------------------------- #
# Window lifetime (managed mode)
# --------------------------------------------------------------------------- #
class Lifetime:
    """
    When started by Litera.exe the server should stop as soon as the app
    window closes. The page reports `open` on load and `close` on unload; when
    no page has been open for a few seconds the server shuts down. A reload
    sends close + open within milliseconds, so it never triggers a shutdown.
    """

    GRACE_SECONDS = 4.0

    def __init__(self) -> None:
        self.managed = False
        self.server = None
        self.pages: set[str] = set()
        self.seen_any = False
        self.empty_since: float | None = None

    def opened(self, page_id: str) -> None:
        self.pages.add(page_id)
        self.seen_any = True
        self.empty_since = None

    def closed(self, page_id: str) -> None:
        self.pages.discard(page_id)
        if not self.pages:
            self.empty_since = time.monotonic()

    async def watch(self) -> None:
        while True:
            await asyncio.sleep(1.0)
            if (self.managed and self.seen_any and not self.pages and self.empty_since
                    and time.monotonic() - self.empty_since > self.GRACE_SECONDS and self.server):
                log.info("Window closed, shutting down")
                self.server.should_exit = True
                return


lifetime = Lifetime()


# --------------------------------------------------------------------------- #
# Endpoints
# --------------------------------------------------------------------------- #
async def health(_: Request) -> JSONResponse:
    info = await run_in_threadpool(tesseract_info)
    return JSONResponse({"status": "ok" if info.get("available") else "engine-missing",
                         "version": __version__, "engine": info})


async def languages(_: Request) -> JSONResponse:
    have = set(await run_in_threadpool(installed_languages))
    items = []
    for code in sorted(c for c in have if not c.startswith("script/")):
        en, tr = LANGUAGES.get(code, (code, code))
        items.append({"code": code, "en": en, "tr": tr, "kind": "language"})
    for code in sorted(c for c in have if c.startswith("script/")):
        name = code.split("/", 1)[1]
        en, tr = SCRIPTS.get(name, (name, name))
        items.append({"code": code, "en": en, "tr": tr, "kind": "script"})
    popular = [c for c in POPULAR if all(p in have for p in c.split("+"))]
    return JSONResponse({"auto": AUTO, "popular": popular, "items": items, "count": len(items)})


async def ocr(request: Request) -> JSONResponse:
    try:
        form = await request.form(max_files=1, max_fields=20, max_part_size=MAX_UPLOAD_MB * 1024 * 1024)
    except Exception:  # noqa: BLE001
        return error("too_large", 413)

    upload = form.get("file") or form.get("image")
    if upload is None or not hasattr(upload, "read"):
        return error("no_file", 400)
    data = await upload.read()
    if not data:
        return error("empty_file", 400)
    if len(data) > MAX_UPLOAD_MB * 1024 * 1024:
        return error("too_large", 413)

    lang = str(form.get("lang", AUTO))
    have = set(installed_languages())
    if lang != AUTO and not all(part in have for part in lang.split("+")):
        return error("bad_language", 400)
    try:
        psm = int(form.get("psm", 3))
    except ValueError:
        return error("bad_psm", 400)
    if psm not in ALLOWED_PSM:
        return error("bad_psm", 400)

    options = OcrOptions(
        lang=lang,
        preprocess=_flag(form.get("preprocess"), True),
        detect_document=_flag(form.get("detect_document"), True),
        psm=psm,
    )
    if not tesseract_info().get("available"):
        return error("engine_missing", 503)
    try:
        result = await run_in_threadpool(run_document, data, options)
    except ValueError as exc:
        code = str(exc) if str(exc) in ERRORS else "unsupported_image"
        return error(code, 415)
    except Exception:  # noqa: BLE001
        log.exception("OCR failed")
        return error("internal", 500)
    return JSONResponse(result)


async def session(request: Request) -> Response:
    """navigator.sendBeacon target: {open|close}/<page id>."""
    action, page_id = request.path_params["action"], request.path_params["page_id"][:64]
    if action == "open":
        lifetime.opened(page_id)
    elif action == "close":
        lifetime.closed(page_id)
    return Response(status_code=204)


def _static(name: str, media_type: str | None = None):
    async def endpoint(_: Request):
        return FileResponse(WEB_DIR / name, media_type=media_type, headers={"Cache-Control": "no-cache"})
    return endpoint


routes = [
    Route("/", _static("index.html")),
    Route("/manifest.webmanifest", _static("manifest.webmanifest", "application/manifest+json")),
    Route("/sw.js", _static("sw.js", "text/javascript")),
    Route("/api/health", health),
    Route("/api/languages", languages),
    Route("/api/ocr", ocr, methods=["POST"]),
    Route("/api/session/{action:str}/{page_id:str}", session, methods=["POST"]),
    Mount("/static", StaticFiles(directory=WEB_DIR / "static"), name="static"),
]

app = Starlette(routes=routes)


# --------------------------------------------------------------------------- #
# Entry point
# --------------------------------------------------------------------------- #
def lan_ip() -> str | None:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 80))  # no packet is sent; picks the outgoing interface
            return s.getsockname()[0]
    except OSError:
        return None


def main() -> None:
    import uvicorn

    ap = argparse.ArgumentParser(description="Litera OCR server")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--managed", action="store_true", help="exit when the app window closes")
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    print(f"\n  Litera {__version__}")
    print(f"  This computer:  http://localhost:{args.port}")
    if args.host == "0.0.0.0" and (ip := lan_ip()):
        print(f"  Phones on the same Wi-Fi:  http://{ip}:{args.port}")
    print(flush=True)

    config = uvicorn.Config(app, host=args.host, port=args.port, log_level="warning", access_log=False)
    server = uvicorn.Server(config)
    lifetime.managed = args.managed
    lifetime.server = server

    async def serve() -> None:
        watcher = asyncio.create_task(lifetime.watch())
        try:
            await server.serve()
        finally:
            watcher.cancel()

    asyncio.run(serve())


if __name__ == "__main__":
    main()
