"""
Open the built phone app in a real browser (headless Chromium) and read images.

    python tests/phone/browser_check.py <site folder> <image>... [--mobile] [--camera <image>]

Serves the site under /litera/ (as on GitHub Pages), waits for the models,
reads each image through the interface (file picker) and prints the text,
the detected language and the timings. With --camera the image is shown to
a fake camera and read by the live scan.
"""

from __future__ import annotations

import functools
import http.server
import pathlib
import sys
import tempfile
import threading
import time

from playwright.sync_api import sync_playwright


class Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()


def serve(site: pathlib.Path) -> tuple[str, http.server.ThreadingHTTPServer]:
    root = pathlib.Path(tempfile.mkdtemp())
    (root / "litera").symlink_to(site.resolve())
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=str(root)))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{httpd.server_address[1]}/litera/", httpd


def camera_video(image: pathlib.Path) -> pathlib.Path:
    """A still image as a Motion-JPEG file for Chromium's fake camera (1280x720)."""
    import cv2
    import numpy as np

    img = cv2.imdecode(np.fromfile(str(image), np.uint8), cv2.IMREAD_COLOR)
    s = min(1280 / img.shape[1], 720 / img.shape[0])
    img = cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    frame = np.full((720, 1280, 3), 255, np.uint8)
    y, x = (720 - img.shape[0]) // 2, (1280 - img.shape[1]) // 2
    frame[y:y + img.shape[0], x:x + img.shape[1]] = img
    jpg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 90])[1].tobytes()
    out = pathlib.Path(tempfile.mkdtemp()) / "camera.mjpeg"
    out.write_bytes(jpg * 120)
    return out


def main() -> None:
    args = sys.argv[1:]
    mobile = "--mobile" in args
    camera = None
    if "--camera" in args:
        i = args.index("--camera")
        camera = pathlib.Path(args[i + 1])
        del args[i:i + 2]
    args = [a for a in args if a != "--mobile"]
    site, *images = args
    url, httpd = serve(pathlib.Path(site))
    launch = ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream"]
    if camera:
        launch.append(f"--use-file-for-fake-video-capture={camera_video(camera)}")
    with sync_playwright() as p:
        browser = p.chromium.launch(args=launch)
        ctx = browser.new_context(**(p.devices["Pixel 7"] if mobile else {}), locale="tr-TR")
        ctx.grant_permissions(["camera"])
        page = ctx.new_page()
        logs = []
        page.on("console", lambda m: logs.append(f"[{m.type}] {m.text}"))
        page.on("pageerror", lambda e: logs.append(f"[pageerror] {e}"))
        t0 = time.time()
        page.goto(url)
        try:
            page.wait_for_function("document.querySelector('#engine').dataset.state === 'ok' && "
                                   "document.querySelector('#engine-text').textContent.includes('Telefonda')",
                                   timeout=180_000)
        finally:
            print(f"models ready: {time.time() - t0:.1f} s  ({page.inner_text('#engine-text')!r})")
            for line in logs:
                print("  ", line)
        failures = 0
        for img in images:
            t1 = time.time()
            page.set_input_files("#file-pick", img)
            page.wait_for_function("!document.querySelector('#result').hidden || !document.querySelector('#alert').hidden",
                                   timeout=180_000)
            text = page.input_value("#text-out") if page.is_visible("#text-out") else page.inner_text("#alert")
            lang = page.inner_text("#detected-lang") if page.is_visible("#detected-lang") else ""
            print(f"== {pathlib.Path(img).name}: {time.time() - t1:.1f} s, {lang!r}, {page.inner_text('#status-items')!r}")
            print(text, "\n")
            failures += not text.strip() or page.is_visible("#alert")
            page.click("#new-scan")
        if camera:
            page.click("#camera-open")
            page.wait_for_timeout(9000)
            print("== camera:", page.inner_text(".camera-chip") if page.query_selector(".camera-chip") else "",
                  repr(page.inner_text("#camera-text")) if page.query_selector("#camera-text") else "")
        isolated = page.evaluate("self.crossOriginIsolated")
        print("cross-origin isolated:", isolated)
        for line in logs[-15:]:
            print("  ", line)
        browser.close()
    httpd.shutdown()
    if failures:
        sys.exit(f"{failures} image(s) gave no text")


if __name__ == "__main__":
    main()
