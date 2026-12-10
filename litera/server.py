"""
Litera web server (Starlette + Uvicorn).

    python -m litera.server                   # http://localhost:8000
    python -m litera.server --host 0.0.0.0    # reachable from phones on the same Wi-Fi
    python -m litera.server --managed         # started by Litera.exe: quits when the window closes
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import pathlib
import re
import secrets
import socket
import sys
import threading
import time

import cv2
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from litera import __version__
from litera.core import neural
from litera.core.engines import installed_languages, tesseract_info
from litera.core.export import searchable_pdf
from litera.core.languages import LANGUAGES, POPULAR, SCRIPTS
from litera.core.pipeline import AUTO, ENGINES, OcrOptions, read_live, run_document
from litera.core.preprocess import load_image

ROOT = pathlib.Path(__file__).resolve().parent.parent
WEB_DIR = ROOT / "web"
SAMPLES_DIR = ROOT / "samples"
HOME = pathlib.Path(os.environ.get("LITERA_HOME", ROOT))
SETTINGS_FILE = HOME / "data" / "settings.json"
FEEDBACK_DIR = HOME / "testler"  # "read wrong" reports: image + correct text, kept on this computer only
MAX_FEEDBACK = 2000
MAX_FEEDBACK_TEXT = 20_000
BENCH_DIR = HOME / "data" / "bench"  # labelled sets made by litera.bench.make_sets
RESTART_EXIT_CODE = 3  # tells Litera.exe to start the server again, keeping the window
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
    "bad_engine": ("Geçersiz OCR motoru.", "Invalid OCR engine."),
    "local_only": ("Bu işlem yalnızca bu bilgisayardan yapılabilir.", "This can only be done on this computer."),
    "engine_missing": ("OCR motoru bulunamadı. Litera.exe'yi yeniden çalıştırıp kurulumu tamamlayın.",
                       "The OCR engine was not found. Run Litera.exe again to finish setup."),
    "internal": ("Görüntü işlenirken beklenmeyen bir hata oluştu.", "Something went wrong while processing the image."),
    "no_truth": ("Doğru metni yazın.", "Type the correct text."),
    "feedback_full": ("testler klasörü dolu. Eski kayıtları silip tekrar deneyin.",
                      "The testler folder is full. Delete old reports and try again."),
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
def load_settings() -> dict:
    try:
        return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def save_settings(values: dict) -> None:
    SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS_FILE.write_text(json.dumps({**load_settings(), **values}, indent=2), encoding="utf-8")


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
        self.restart = False
        self.port = 0
        self.lan = False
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
    n = await run_in_threadpool(neural.status) if neural.available() else neural.NeuralStatus(False, "not installed", [])
    return JSONResponse({"status": "ok" if info.get("available") else "engine-missing",
                         "version": __version__, "engine": info,
                         "neural": {"available": n.available, "detail": n.detail, "models": n.models}})


def _is_local(request: Request) -> bool:
    host = request.client.host if request.client else ""
    return host in ("127.0.0.1", "::1", "localhost")


def _options_from(form) -> OcrOptions | JSONResponse:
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
    engine = str(form.get("engine", "auto"))
    if engine not in ENGINES:
        return error("bad_engine", 400)
    script = form.get("script")
    return OcrOptions(
        lang=lang,
        preprocess=_flag(form.get("preprocess"), True),
        detect_document=_flag(form.get("detect_document"), True),
        psm=psm,
        engine=engine,
        script_hint=str(script) if script else None,
    )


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

    options = _options_from(form)
    if isinstance(options, JSONResponse):
        return options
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
    first = result["pages"][0] if result.get("pages") else {}
    log.info("read %s: %d page(s), engine=%s lang=%s conf=%.1f words=%d %d ms",
             options.lang, result.get("page_count", 0), first.get("engine"), first.get("language"),
             result.get("mean_confidence", 0.0), result.get("word_count", 0),
             result.get("timings_ms", {}).get("total", 0))
    return JSONResponse(result)


async def live(request: Request) -> JSONResponse:
    """One camera frame -> words and boxes, as fast as possible (no step images)."""
    try:
        form = await request.form(max_files=1, max_fields=20, max_part_size=MAX_UPLOAD_MB * 1024 * 1024)
    except Exception:  # noqa: BLE001
        return error("too_large", 413)
    upload = form.get("file")
    if upload is None or not hasattr(upload, "read"):
        return error("no_file", 400)
    options = _options_from(form)
    if isinstance(options, JSONResponse):
        return options
    options.live = True
    data = await upload.read()
    try:
        img = await run_in_threadpool(load_image, data)
        result = await run_in_threadpool(read_live, img, options)
    except ValueError:
        return error("unsupported_image", 415)
    except Exception:  # noqa: BLE001
        log.exception("live OCR failed")
        return error("internal", 500)
    log.debug("live: engine=%s lang=%s conf=%.1f words=%d %d ms", result["engine"], result["language"],
              result["mean_confidence"], result["word_count"], result["timings_ms"]["total"])
    return JSONResponse(result)


async def pdf(request: Request) -> Response:
    """
    POST file (+ lang): the image or PDF as a searchable PDF, the cleaned page
    with an invisible text layer. `lang` is the language the reading found.
    """
    try:
        form = await request.form(max_files=1, max_fields=6, max_part_size=MAX_UPLOAD_MB * 1024 * 1024)
    except Exception:  # noqa: BLE001
        return error("too_large", 413)
    upload = form.get("file")
    if upload is None or not hasattr(upload, "read"):
        return error("no_file", 400)
    data = await upload.read()
    if not data:
        return error("empty_file", 400)
    if not tesseract_info().get("available"):
        return error("engine_missing", 503)
    # Only language codes go to Tesseract; anything else falls back to the default.
    lang = str(form.get("lang", ""))[:64]
    lang = lang if re.fullmatch(r"[a-z_]+(\+[a-z_]+)*", lang) else "tur+eng"
    try:
        body = await run_in_threadpool(searchable_pdf, data, lang, str(form.get("clean", "true")) != "false")
    except ValueError as exc:
        code = str(exc) if str(exc) in ERRORS else "unsupported_image"
        return error(code, 415)
    except Exception:  # noqa: BLE001
        log.exception("PDF export failed")
        return error("internal", 500)
    log.info("searchable PDF: %d bytes, lang=%s", len(body), lang)
    return Response(body, media_type="application/pdf",
                    headers={"Content-Disposition": 'attachment; filename="litera.pdf"'})


def _save_feedback(img, truth: str, meta: dict) -> str:
    """Write <stamp>.jpg, <stamp>.txt (the correct text) and <stamp>.json into testler/."""
    FEEDBACK_DIR.mkdir(parents=True, exist_ok=True)
    if sum(1 for _ in FEEDBACK_DIR.glob("*.txt")) >= MAX_FEEDBACK:
        raise OverflowError
    name = time.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(2)
    # The image is decoded and encoded again, so only pixels are written, never the uploaded bytes.
    ok, jpg = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 96])
    if not ok:
        raise ValueError("unsupported_image")
    (FEEDBACK_DIR / f"{name}.jpg").write_bytes(jpg.tobytes())
    (FEEDBACK_DIR / f"{name}.txt").write_text(truth.strip() + "\n", encoding="utf-8")
    (FEEDBACK_DIR / f"{name}.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return name


async def feedback(request: Request) -> JSONResponse:
    """
    "Read wrong" report: the image and the correct text are kept in testler/ so
    that `python -m litera.bench.benchmark --dir testler` can measure and
    improve Litera on real photos. Nothing leaves this computer.
    """
    try:
        form = await request.form(max_files=1, max_fields=12, max_part_size=MAX_UPLOAD_MB * 1024 * 1024)
    except Exception:  # noqa: BLE001
        return error("too_large", 413)
    upload = form.get("file")
    if upload is None or not hasattr(upload, "read"):
        return error("no_file", 400)
    truth = str(form.get("truth", ""))[:MAX_FEEDBACK_TEXT].strip()
    if not truth:
        return error("no_truth", 400)
    data = await upload.read()
    if not data:
        return error("empty_file", 400)
    meta = {
        "read": str(form.get("read", ""))[:MAX_FEEDBACK_TEXT],
        "language": str(form.get("language", ""))[:64],
        "engine": str(form.get("engine", ""))[:16],
        "options": {k: str(form.get(k, ""))[:16] for k in ("lang", "psm", "preprocess", "detect_document", "engine_choice")},
        "source": "camera" if str(form.get("source", "")) == "camera" else "file",
        "client": "this computer" if _is_local(request) else "network",
        "version": __version__,
        "saved_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    try:
        img = await run_in_threadpool(load_image, data)
        name = await run_in_threadpool(_save_feedback, img, truth, meta)
    except ValueError:
        return error("unsupported_image", 415)
    except OverflowError:
        return error("feedback_full", 507)
    except OSError:
        log.exception("saving feedback failed")
        return error("internal", 500)
    log.info("feedback saved: %s", name)
    body = {"saved": name}
    if _is_local(request):
        body["folder"] = str(FEEDBACK_DIR)
    return JSONResponse(body)


async def samples(_: Request) -> JSONResponse:
    items = sorted(p.name for p in SAMPLES_DIR.glob("*") if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp", ".pdf"})
    return JSONResponse({"items": [{"name": n, "url": f"/samples/{n}"} for n in items]})


# The phone app: the same interface with the engine running on the phone itself
# (web/static/local, published by .github/workflows/pages.yml).
PHONE_APP_URL = "https://suatkoray.github.io/Litera/"


def _qr_png(text: str) -> str | None:
    """
    QR code as a PNG data URI: pure black on white, the standard four-module
    quiet zone, crisp square modules. (A picture rather than inline SVG, which
    the page's icon styles would redraw with thick round strokes.)
    """
    try:
        import segno

        return segno.make(text, error="m").png_data_uri(scale=10, border=4, dark="#000000", light="#ffffff")
    except Exception:  # noqa: BLE001
        return None


async def network(request: Request) -> JSONResponse:
    """GET: phone access state. POST {lan: bool}: turn it on/off (restarts the server)."""
    if request.method == "POST":
        if not _is_local(request):
            return error("local_only", 403)
        body = await request.json()
        save_settings({"lan": bool(body.get("lan"))})
        _schedule_restart()
        return JSONResponse({"restarting": True})
    ip = lan_ip()
    url = f"http://{ip}:{lifetime.port}/" if (lifetime.lan and ip) else None
    return JSONResponse({"lan": lifetime.lan, "url": url, "qr": _qr_png(url) if url else None,
                         "managed": lifetime.managed, "app_url": PHONE_APP_URL, "app_qr": _qr_png(PHONE_APP_URL)})


def _schedule_restart() -> None:
    """Exit with RESTART_EXIT_CODE shortly after the response is sent; Litera.exe starts us again."""
    if lifetime.server is not None:
        lifetime.restart = True
        asyncio.get_event_loop().call_later(0.3, lambda: setattr(lifetime.server, "should_exit", True))


async def neural_diagnose(request: Request) -> JSONResponse:
    """Local only: read an image with a chosen neural model/version, to compare models."""
    if not _is_local(request):
        return error("local_only", 403)
    form = await request.form(max_files=1, max_part_size=MAX_UPLOAD_MB * 1024 * 1024)
    data = await form["file"].read()
    img = await run_in_threadpool(load_image, data)
    result = await run_in_threadpool(neural.diagnose, img, str(form.get("lang") or form.get("model") or "tr"),
                                     form.get("version") or None, form.get("size") or None)
    return JSONResponse(result)


_bench: dict = {"running": False, "done": 0, "total": 0, "set": "", "engine": "", "rows": [], "summary": None}


def _run_bench(folder: pathlib.Path, engine: str, limit: int, match: str) -> None:
    from litera.bench.benchmark import evaluate_labelled, labelled_cases, summarize_labelled

    cases = [c for c in labelled_cases(folder) if match in c[0]]
    cases = cases[:limit] if limit else cases
    _bench.update(total=len(cases), done=0, rows=[], summary=None, started=time.time())
    for name, path, truth, meta in cases:
        if _bench.get("stop"):
            break
        try:
            row = evaluate_labelled(name, load_image(path.read_bytes()), truth, meta, engine)
        except Exception as exc:  # noqa: BLE001
            log.exception("benchmark case %s failed", name)
            row = {"case": name, "error": str(exc)[:300]}
        _bench["rows"].append(row)
        _bench["done"] += 1
    ok = [r for r in _bench["rows"] if "error" not in r]
    _bench["summary"] = summarize_labelled(ok) if ok else None
    out = BENCH_DIR / "results" / f"{_bench['set'].replace('/', '_') or 'all'}-{engine}-{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"summary": _bench["summary"], "rows": _bench["rows"]}, ensure_ascii=False, indent=1),
                   encoding="utf-8")
    log.info("benchmark %s/%s finished: %s", _bench["set"], engine, (_bench["summary"] or {}).get("ALL"))
    _bench.update(running=False, stop=False, file=str(out))


async def bench(request: Request) -> JSONResponse:
    """
    Local only. POST {set, engine, limit, match}: score Litera on a labelled set
    in data/bench (runs in the background). GET: progress and summary (?rows=1
    adds every case). POST {stop: 1}: stop after the current image.
    """
    if not _is_local(request):
        return error("local_only", 403)
    if request.method == "GET":
        body = {k: v for k, v in _bench.items() if k != "rows"}
        if request.query_params.get("rows"):
            body["rows"] = _bench["rows"]
        return JSONResponse(body)
    form = await request.form()
    if form.get("stop"):
        _bench["stop"] = True
        return JSONResponse({"stopping": True})
    if _bench["running"]:
        return JSONResponse({"running": True}, status_code=409)
    name = str(form.get("set", "")).strip().strip("/\\")
    root = BENCH_DIR.resolve()
    folder = (root / name).resolve()
    if not folder.is_dir() or (folder != root and root not in folder.parents):
        return JSONResponse({"error": "no such set", "sets": sorted(p.name for p in root.iterdir() if p.is_dir())
                             if root.is_dir() else []}, status_code=404)
    engine = str(form.get("engine", "auto"))
    if engine not in (*ENGINES, "baseline"):
        return error("bad_engine", 400)
    _bench.update(running=True, stop=False, set=name, engine=engine, file=None)
    threading.Thread(target=_run_bench, args=(folder, engine, int(form.get("limit") or 0), str(form.get("match", ""))),
                     daemon=True, name="bench").start()
    return JSONResponse({"started": True})


async def restart(request: Request) -> JSONResponse:
    if not _is_local(request) or not lifetime.managed:
        return error("local_only", 403)
    _schedule_restart()
    return JSONResponse({"restarting": True})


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


class _RevalidatedStatic(StaticFiles):
    """Static files that the browser re-checks (cheap 304s), so an updated app.js is never stale."""

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"
        return response


routes = [
    Route("/", _static("index.html")),
    Route("/manifest.webmanifest", _static("manifest.webmanifest", "application/manifest+json")),
    Route("/sw.js", _static("sw.js", "text/javascript")),
    Route("/api/health", health),
    Route("/api/languages", languages),
    Route("/api/ocr", ocr, methods=["POST"]),
    Route("/api/live", live, methods=["POST"]),
    Route("/api/samples", samples),
    Route("/api/network", network, methods=["GET", "POST"]),
    Route("/api/admin/restart", restart, methods=["POST"]),
    Route("/api/admin/neural", neural_diagnose, methods=["POST"]),
    Route("/api/feedback", feedback, methods=["POST"]),
    Route("/api/pdf", pdf, methods=["POST"]),
    Route("/api/admin/bench", bench, methods=["GET", "POST"]),
    Mount("/samples", StaticFiles(directory=SAMPLES_DIR, check_dir=False), name="samples"),
    Route("/api/session/{action:str}/{page_id:str}", session, methods=["POST"]),
    Mount("/static", _RevalidatedStatic(directory=WEB_DIR / "static"), name="static"),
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
    if args.managed and load_settings().get("lan"):
        args.host = "0.0.0.0"  # phone access was switched on in the app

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
    lifetime.port = args.port
    lifetime.lan = args.host == "0.0.0.0"
    neural.warm_up()

    async def serve() -> None:
        watcher = asyncio.create_task(lifetime.watch())
        try:
            await server.serve()
        finally:
            watcher.cancel()

    asyncio.run(serve())
    if lifetime.restart:
        sys.exit(RESTART_EXIT_CODE)


if __name__ == "__main__":
    main()
