"""HTTP API tests against a real Uvicorn server on a free port."""

import json
import socket
import threading
import time
import urllib.error
import urllib.request
import uuid

import cv2
import pytest
import uvicorn

from litera.bench.synth import SAMPLE_TEXT, render_text
from litera.core.engines import tesseract_info
from litera.core.metrics import accuracy
from litera.server import app, lifetime


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def base_url():
    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=5)


def _get(url):
    with urllib.request.urlopen(url, timeout=30) as r:
        return r.status, json.loads(r.read())


def _post_file(url, data: bytes, filename: str, fields: dict | None = None):
    boundary = uuid.uuid4().hex
    body = b""
    for k, v in (fields or {}).items():
        body += f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
    body += (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\n'
             f"Content-Type: application/octet-stream\r\n\r\n").encode() + data + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(url, data=body, method="POST",
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_index_and_static(base_url):
    with urllib.request.urlopen(base_url + "/", timeout=10) as r:
        assert r.status == 200 and b"Litera" in r.read()
    with urllib.request.urlopen(base_url + "/static/app.js", timeout=10) as r:
        assert r.status == 200


def test_languages(base_url):
    status, data = _get(base_url + "/api/languages")
    assert status == 200
    codes = {i["code"] for i in data["items"]}
    if tesseract_info()["available"]:
        assert "eng" in codes and data["count"] == len(data["items"])
        assert all(i["tr"] and i["en"] for i in data["items"])


def test_rejects_non_images(base_url):
    status, data = _post_file(base_url + "/api/ocr", b"hello world", "note.txt")
    assert status == 415
    assert data["error"]["code"] == "unsupported_image" and data["error"]["tr"] and data["error"]["en"]


def test_rejects_unknown_language(base_url):
    ok, png = cv2.imencode(".png", render_text("abc"))
    status, data = _post_file(base_url + "/api/ocr", png.tobytes(), "a.png", {"lang": "klingon"})
    assert status == 400 and data["error"]["code"] == "bad_language"


@pytest.mark.skipif(not tesseract_info()["available"], reason="Tesseract is not installed")
def test_ocr_roundtrip(base_url):
    ok, png = cv2.imencode(".png", render_text(SAMPLE_TEXT))
    status, data = _post_file(base_url + "/api/ocr", png.tobytes(), "sample.png")
    assert status == 200
    assert data["page_count"] == 1 and accuracy(SAMPLE_TEXT, data["text"]) > 95
    assert data["pages"][0]["steps"][0]["key"] == "original"


def test_lifetime_shutdown_logic():
    class FakeServer:
        should_exit = False

    lifetime.managed, lifetime.server = True, FakeServer()
    lifetime.pages.clear()
    lifetime.opened("a")
    lifetime.closed("a")
    lifetime.opened("b")  # a reload: new page opens right after the old one closed
    assert lifetime.pages == {"b"} and lifetime.empty_since is None
    lifetime.closed("b")
    assert lifetime.empty_since is not None
    lifetime.managed, lifetime.server = False, None


def test_samples_listed_and_served(base_url):
    status, data = _get(base_url + "/api/samples")
    assert status == 200 and data["items"]
    url = base_url + urllib.request.quote(data["items"][0]["url"])
    with urllib.request.urlopen(url, timeout=10) as r:
        assert r.status == 200 and len(r.read()) > 1000


def test_network_info(base_url):
    status, data = _get(base_url + "/api/network")
    assert status == 200 and data["lan"] is False and data["url"] is None
    assert data["app_url"].startswith("https://")  # the phone app works without the local network
    assert data["app_qr"] is None or data["app_qr"].startswith("data:image/png")  # a picture, not styled SVG


@pytest.mark.skipif(not tesseract_info()["available"], reason="Tesseract is not installed")
def test_live_endpoint(base_url):
    ok, jpg = cv2.imencode(".jpg", render_text(SAMPLE_TEXT))
    status, data = _post_file(base_url + "/api/live", jpg.tobytes(), "frame.jpg", {"engine": "classic"})
    assert status == 200 and data["word_count"] > 10
    assert {"text", "words", "image_size", "engine"} <= data.keys()


def test_bad_engine_rejected(base_url):
    ok, png = cv2.imencode(".png", render_text("abc"))
    status, data = _post_file(base_url + "/api/ocr", png.tobytes(), "a.png", {"engine": "magic"})
    assert status == 400 and data["error"]["code"] == "bad_engine"


def test_static_files_are_revalidated(base_url):
    with urllib.request.urlopen(base_url + "/static/app.css", timeout=10) as r:
        assert r.headers.get("Cache-Control") == "no-cache"


def test_feedback_saved_locally(base_url, tmp_path, monkeypatch):
    import litera.server as server

    monkeypatch.setattr(server, "FEEDBACK_DIR", tmp_path / "testler")
    ok, jpg = cv2.imencode(".jpg", render_text("Yarın görüşürüz"))
    status, data = _post_file(base_url + "/api/feedback", jpg.tobytes(), "photo.jpg",
                              {"truth": "Yarın görüşürüz", "read": "Yarin gorusuruz", "engine": "neural"})
    assert status == 200 and data["saved"]
    folder = tmp_path / "testler"
    assert (folder / f"{data['saved']}.txt").read_text(encoding="utf-8").strip() == "Yarın görüşürüz"
    meta = json.loads((folder / f"{data['saved']}.json").read_text(encoding="utf-8"))
    assert meta["read"] == "Yarin gorusuruz" and meta["client"] == "this computer"
    assert cv2.imread(str(folder / f"{data['saved']}.jpg")) is not None


def test_feedback_rejects_bad_input(base_url, tmp_path, monkeypatch):
    import litera.server as server

    monkeypatch.setattr(server, "FEEDBACK_DIR", tmp_path / "testler")
    ok, jpg = cv2.imencode(".jpg", render_text("abc"))
    status, data = _post_file(base_url + "/api/feedback", jpg.tobytes(), "a.jpg", {"truth": "   "})
    assert status == 400 and data["error"]["code"] == "no_truth"
    status, data = _post_file(base_url + "/api/feedback", b"<script>", "a.jpg", {"truth": "abc"})
    assert status == 415
    assert not (tmp_path / "testler").exists() or not any((tmp_path / "testler").iterdir())


def test_searchable_pdf(base_url):
    import pypdfium2 as pdfium

    ok, png = cv2.imencode(".png", render_text("Litera aranabilir PDF denemesi"))
    boundary = uuid.uuid4().hex
    body = (f'--{boundary}\r\nContent-Disposition: form-data; name="lang"\r\n\r\ntur\r\n'
            f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="a.png"\r\n'
            f'Content-Type: image/png\r\n\r\n').encode() + png.tobytes() + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(base_url + "/api/pdf", data=body, method="POST")
    req.add_header("Content-Type", f"multipart/form-data; boundary={boundary}")
    with urllib.request.urlopen(req, timeout=120) as r:
        assert r.headers["Content-Type"] == "application/pdf"
        data = r.read()
    doc = pdfium.PdfDocument(data)
    assert len(doc) == 1 and "aranabilir" in doc[0].get_textpage().get_text_range()
