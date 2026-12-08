"""
Model inference for testing the phone engine (web/static/local/engine.js) in Node.

The browser runs the models with ONNX Runtime Web; tests run the very same
.onnx files with ONNX Runtime for Python. Node talks to this process over
stdin/stdout, one framed message each way:

    request:  u32 header length, JSON header, u32 payload length, payload
    response: the same shape

Requests: {"op": "run", "model": "det" | "cls" | "rec:<name>", "dims": [...]}
with float32 data; {"op": "dict", "model": "rec:<name>"}; {"op": "image",
"path": ...} -> RGBA bytes.
"""

from __future__ import annotations

import json
import pathlib
import struct
import sys

import cv2
import numpy as np
import onnxruntime as ort

# Model -> file name, as the site build names it (tools/build_site.py --download)
# or as RapidOCR does.
FILES = {
    "det": ["det.onnx", "PP-OCRv6_det_small.onnx"],
    "cls": ["cls.onnx", "ch_ppocr_mobile_v2.0_cls_mobile.onnx"],
    "rec:multi": ["rec-multi.onnx", "PP-OCRv6_rec_small.onnx"],
    **{f"rec:{m}": [f"rec-{m}.onnx", f"{m}_PP-OCRv5_rec_mobile.onnx"]
       for m in ("cyrillic", "arabic", "korean", "th", "el", "devanagari", "ta", "te")},
}


def find(models: pathlib.Path, name: str) -> pathlib.Path | None:
    return next((models / f for f in FILES.get(name, []) if (models / f).exists()), None)


def main() -> None:
    models = pathlib.Path(sys.argv[1])
    sessions: dict[str, ort.InferenceSession] = {}

    def session(name: str) -> ort.InferenceSession:
        if name not in sessions:
            opts = ort.SessionOptions()
            opts.log_severity_level = 3
            sessions[name] = ort.InferenceSession(str(find(models, name)), opts, providers=["CPUExecutionProvider"])
        return sessions[name]

    inp, out = sys.stdin.buffer, sys.stdout.buffer

    def read_exact(n: int) -> bytes:
        buf = b""
        while len(buf) < n:
            chunk = inp.read(n - len(buf))
            if not chunk:
                raise EOFError
            buf += chunk
        return buf

    def reply(header: dict, payload: bytes = b"") -> None:
        h = json.dumps(header).encode()
        out.write(struct.pack("<I", len(h)) + h + struct.pack("<I", len(payload)) + payload)
        out.flush()

    while True:
        try:
            header = json.loads(read_exact(struct.unpack("<I", read_exact(4))[0]))
            payload = read_exact(struct.unpack("<I", read_exact(4))[0])
        except EOFError:
            return
        op = header["op"]
        if op == "run":
            s = session(header["model"])
            x = np.frombuffer(payload, dtype=np.float32).reshape(header["dims"])
            y = s.run(None, {s.get_inputs()[0].name: x})[0].astype(np.float32)
            reply({"dims": list(y.shape)}, y.tobytes())
        elif op == "dict":
            meta = session(header["model"]).get_modelmeta().custom_metadata_map
            reply({"chars": ["blank", *meta["character"].splitlines(), " "]})
        elif op == "image":
            img = cv2.imdecode(np.fromfile(header["path"], np.uint8), cv2.IMREAD_COLOR)
            rgba = cv2.cvtColor(img, cv2.COLOR_BGR2RGBA)
            reply({"dims": [rgba.shape[0], rgba.shape[1]]}, rgba.tobytes())
        elif op == "has":
            reply({"ok": find(models, header["model"]) is not None})


if __name__ == "__main__":
    main()
