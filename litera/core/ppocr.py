"""
PP-OCR reading with ONNX Runtime: the neural engine's pipeline.

The same algorithm as the phone app's engine (web/static/local/engine.js), so
a photo reads alike on the computer and on the phone:

  1. Detection (DBNet): a "text here" probability for every pixel; connected
     regions above 0.3 become minimum-area rectangles, scored by their mean
     probability and grown by the DB unclip ratio (area x 1.6 / perimeter).
  2. Each line is cut out with a perspective warp, so slanted lines come out
     straight; tall lines are turned a quarter; a classifier finds
     upside-down lines, and the lines of a page share its orientation.
  3. Recognition (SVTR + CTC): the most likely character at every step,
     repeats and blanks removed; character positions give word boxes.
  4. Lines the multilingual model could not read, or read in an alphabet
     with a model of its own, are read again with the single-alphabet models
     (each line also turned around); the best reading in the model's own
     script wins, line by line.

Models are the ONNX files RapidOCR downloads (PP-OCRv6 detector and
multilingual recogniser, PP-OCRv5 single-alphabet recognisers).
"""

from __future__ import annotations

import math
import re
import time
from dataclasses import dataclass, field
from typing import Callable

import cv2
import numpy as np

from . import scripts

DET_THRESH, BOX_THRESH, UNCLIP, MIN_SIZE, MAX_CANDIDATES, LIMIT_MIN = 0.3, 0.5, 1.6, 3, 1000, 736
BOX_THRESH_LONG = 0.4
REC_H = 48
REC_MIN_RATIO = 320 / 48
REC_BATCH_PIXELS = 48 * 2400
CLS_W = 192
CLS_THRESH = 0.9
TEXT_SCORE = 0.5

# The writing system each single-alphabet model writes.
MODEL_SCRIPT = {"cyrillic": "Cyrillic", "arabic": "Arabic", "korean": "Hangul", "th": "Thai", "el": "Greek",
                "devanagari": "Devanagari", "ta": "Tamil", "te": "Telugu"}
SCRIPT_MODEL = {s: m for m, s in MODEL_SCRIPT.items()}
PROBE = ["cyrillic", "arabic", "korean", "th", "el", "devanagari", "ta", "te"]


@dataclass
class Line:
    quad: np.ndarray          # 4 x 2, image coordinates: top-left, top-right, bottom-right, bottom-left
    text: str
    conf: float               # 0-1
    model: str
    words: list[tuple] = field(default_factory=list)  # (text, conf 0-1, x0, y0, x1, y1)


@dataclass
class Reading:
    lines: list[Line]
    model: str                # "multi", or "multi+korean" when lines were read by other models
    rotation: int             # clockwise turn of the photo: 0, 90, 180, 270
    upright: Callable         # image point -> point on the upright page (for reading order)
    timings: dict
    prob: np.ndarray | None = None  # the detector's text probability map (for showing the steps)
    pad: int = 0                    # rows added above and below a single-line strip before detection


class Session:
    """One ONNX model."""

    def __init__(self, path: str, threads: int = 0):
        import onnxruntime as ort

        opts = ort.SessionOptions()
        opts.log_severity_level = 3
        if threads:
            opts.intra_op_num_threads = threads
        self.session = ort.InferenceSession(path, opts, providers=["CPUExecutionProvider"])
        self.input = self.session.get_inputs()[0].name

    def __call__(self, x: np.ndarray) -> np.ndarray:
        return self.session.run(None, {self.input: x})[0]

    def characters(self) -> list[str]:
        """A recogniser's characters (stored in the model): CTC's blank first, the space last."""
        meta = self.session.get_modelmeta().custom_metadata_map
        return ["", *meta["character"].splitlines(), " "]


# --------------------------------------------------------------------------- #
# Images
# --------------------------------------------------------------------------- #
def _resize(img: np.ndarray, w: int, h: int) -> np.ndarray:
    if (img.shape[1], img.shape[0]) == (w, h):
        return img
    area = w < img.shape[1] / 2 or h < img.shape[0] / 2
    return cv2.resize(img, (w, h), interpolation=cv2.INTER_AREA if area else cv2.INTER_LINEAR)


def _chw(img: np.ndarray) -> np.ndarray:
    """BGR uint8 -> planar float, scaled to -1..1."""
    return (img.astype(np.float32) / 127.5 - 1.0).transpose(2, 0, 1)


# --------------------------------------------------------------------------- #
# Detection
# --------------------------------------------------------------------------- #
def _mini_box(rect) -> np.ndarray:
    """Corners as top-left, top-right, bottom-right, bottom-left (DBNet's get_mini_boxes)."""
    p = sorted(cv2.boxPoints(rect).tolist(), key=lambda q: q[0])
    i1, i4 = (0, 1) if p[1][1] > p[0][1] else (1, 0)
    i2, i3 = (2, 3) if p[3][1] > p[2][1] else (3, 2)
    return np.array([p[i1], p[i2], p[i3], p[i4]], np.float32)


def _box_score(prob: np.ndarray, box: np.ndarray) -> float:
    h, w = prob.shape
    xmin = int(np.clip(np.floor(box[:, 0].min()), 0, w - 1))
    xmax = int(np.clip(np.ceil(box[:, 0].max()), 0, w - 1))
    ymin = int(np.clip(np.floor(box[:, 1].min()), 0, h - 1))
    ymax = int(np.clip(np.ceil(box[:, 1].max()), 0, h - 1))
    mask = np.zeros((ymax - ymin + 1, xmax - xmin + 1), np.uint8)
    pts = (box - [xmin, ymin]).astype(np.int32)
    cv2.fillPoly(mask, [pts], 1)
    return float(cv2.mean(prob[ymin:ymax + 1, xmin:xmax + 1], mask)[0])


def _order_clockwise(q: np.ndarray) -> np.ndarray:
    s = q[np.argsort(q[:, 0], kind="stable")]
    left = s[:2][np.argsort(s[:2, 1], kind="stable")]
    right = s[2:][np.argsort(s[2:, 1], kind="stable")]
    return np.array([left[0], right[0], right[1], left[1]])


def db_boxes(prob: np.ndarray, dest_w: int, dest_h: int) -> list[tuple[np.ndarray, float]]:
    """DBNet probability map -> line boxes (quad, score) in image coordinates, in reading order."""
    H, W = prob.shape
    mask = cv2.dilate((prob > DET_THRESH).astype(np.uint8), np.ones((2, 2), np.uint8))
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    boxes = []
    for contour in contours[:MAX_CANDIDATES]:
        if len(contour) < 3:
            continue
        rect = cv2.minAreaRect(contour)
        (cx, cy), (rw, rh), angle = rect
        if min(rw, rh) < MIN_SIZE:
            continue
        score = _box_score(prob, _mini_box(rect))
        # A long line of handwriting is one region with gaps between its words,
        # which lower its mean score: a long box needs less.
        if score < (BOX_THRESH_LONG if max(rw, rh) >= 4 * min(rw, rh) else BOX_THRESH):
            continue
        d = rw * rh * UNCLIP / (2 * (rw + rh))  # DB unclip: grow by area * ratio / perimeter
        if min(rw, rh) + 2 * d < MIN_SIZE + 2:
            continue
        box = _mini_box(((cx, cy), (rw + 2 * d, rh + 2 * d), angle))
        box[:, 0] = np.clip(np.round(box[:, 0] / W * dest_w), 0, dest_w)
        box[:, 1] = np.clip(np.round(box[:, 1] / H * dest_h), 0, dest_h)
        quad = _order_clockwise(box)
        quad[:, 0] = np.clip(quad[:, 0], 0, dest_w - 1)
        quad[:, 1] = np.clip(quad[:, 1], 0, dest_h - 1)
        quad = quad.astype(np.int32)
        if int(np.linalg.norm(quad[0] - quad[1])) <= 3 or int(np.linalg.norm(quad[0] - quad[3])) <= 3:
            continue
        boxes.append((quad, score))
    # Top to bottom, then left to right within a line (boxes within 10 px share a line).
    boxes.sort(key=lambda b: b[0][0][1])
    line, keyed = 0, []
    for k, b in enumerate(boxes):
        if k and b[0][0][1] - boxes[k - 1][0][0][1] >= 10:
            line += 1
        keyed.append((line, b[0][0][0], k, b))
    return [b for *_, b in sorted(keyed, key=lambda t: t[:3])]


def _line_height(quad: np.ndarray) -> float:
    q = quad.astype(np.float32)
    return float(min(np.linalg.norm(q[0] - q[3]), np.linalg.norm(q[1] - q[2]),
                     np.linalg.norm(q[0] - q[1]), np.linalg.norm(q[2] - q[3])))


def _drop_specks(lines: list) -> list:
    """
    Lines of one or two characters that are small next to the page's text, or
    unsure: the edge of a sign's border, a pole, a scratch read as "-J" or "TF".
    A page of nothing else keeps them.
    """
    def chars(ln) -> int:
        return sum(ch.isalnum() for ch in ln.text)
    heights = [_line_height(ln.quad) for ln in lines if chars(ln) >= 3]
    if not heights:
        return lines
    typical = float(np.median(heights))
    return [ln for ln in lines
            if chars(ln) >= 3 or (ln.conf >= 0.8 and _line_height(ln.quad) >= 0.6 * typical)]


def _crop(img: np.ndarray, quad: np.ndarray) -> np.ndarray | None:
    """Cut a line out and straighten it (get_rotate_crop_image)."""
    q = quad.astype(np.float32)
    w = int(max(np.linalg.norm(q[0] - q[1]), np.linalg.norm(q[2] - q[3])))
    h = int(max(np.linalg.norm(q[0] - q[3]), np.linalg.norm(q[1] - q[2])))
    if w < 2 or h < 2:
        return None
    m = cv2.getPerspectiveTransform(q, np.float32([[0, 0], [w, 0], [w, h], [0, h]]))
    return cv2.warpPerspective(img, m, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


# --------------------------------------------------------------------------- #
# Recognition
# --------------------------------------------------------------------------- #
def _line_quality(r: dict | None, crop: np.ndarray) -> float:
    """
    How well a line was read: confidence, lowered when it came out much shorter
    than its shape suggests (a model that does not know the alphabet often
    writes nothing, or one confident dot, for a whole line).
    """
    n = len(r["text"].strip()) if r else 0
    expected = crop.shape[1] / crop.shape[0]
    return r["conf"] * min(1.0, n / max(1.0, expected)) if n else 0.0


def _word_spans(chars: list[tuple], steps: float) -> list[tuple]:
    words, cur = [], None
    for ch, p, t in chars:
        if ch.isspace():
            if cur:
                words.append(cur)
                cur = None
            continue
        if cur is None:
            cur = [ch, p, 1, t, t]
        else:
            cur[0] += ch
            cur[1] += p
            cur[2] += 1
            cur[4] = t
    if cur:
        words.append(cur)
    return [(w[0], w[1] / w[2], min(max(w[3] / steps, 0.0), 1.0), min(max((w[4] + 1) / steps, 0.0), 1.0))
            for w in words]


_LTR_RUN = re.compile(r"[0-9A-Za-zÀ-ɏ][0-9A-Za-zÀ-ɏ.,:%/+-]*"
                      r"(?:\s+[0-9A-Za-zÀ-ɏ][0-9A-Za-zÀ-ɏ.,:%/+-]*)*")


def visual_to_logical(text: str) -> str:
    """Right-to-left text comes out of the recogniser in visual order: reverse it, keeping Latin runs."""
    return _LTR_RUN.sub(lambda m: m.group(0)[::-1], text[::-1])


class Reader:
    """
    The neural reader. det, cls: Sessions; rec(name) -> (Session, characters)
    or None when that recogniser is not available.
    """

    def __init__(self, det: Session, cls: Session | None, rec: Callable[[str], tuple | None]):
        self.det, self.cls, self.rec = det, cls, rec

    def detect(self, img: np.ndarray, max_side: int) -> list[tuple[np.ndarray, float]]:
        h, w = img.shape[:2]
        r = min(1.0, max_side / max(w, h))
        if min(w, h) * r < LIMIT_MIN:
            r = min(LIMIT_MIN / min(w, h), 2400 / max(w, h))
        rw, rh = max(32, round(w * r / 32) * 32), max(32, round(h * r / 32) * 32)
        prob = self.det(_chw(_resize(img, rw, rh))[None])[0, 0]
        self.last_prob = prob
        return db_boxes(prob, w, h)

    def classify(self, crops: list[np.ndarray]) -> list[bool]:
        flips = []
        for s in range(0, len(crops), 16):
            part = crops[s:s + 16]
            x = np.zeros((len(part), 3, REC_H, CLS_W), np.float32)
            for k, c in enumerate(part):
                rw = max(1, min(CLS_W, math.ceil(REC_H * c.shape[1] / c.shape[0])))
                x[k, :, :, :rw] = _chw(_resize(c, rw, REC_H))
            out = self.cls(x)
            flips += [bool(o[1] > o[0] and o[1] > CLS_THRESH) for o in out]
        return flips

    def recognize(self, crops: list[np.ndarray], model: str) -> list[dict]:
        session, chars = self.rec(model)
        order = sorted(range(len(crops)), key=lambda i: crops[i].shape[1] / crops[i].shape[0])
        results: list[dict | None] = [None] * len(crops)
        k = 0
        while k < len(order):
            # Batches of up to 6 lines of similar length, within a memory budget.
            n, max_ratio = 0, REC_MIN_RATIO
            while k + n < len(order) and n < 6:
                c = crops[order[k + n]]
                r = max(max_ratio, c.shape[1] / c.shape[0])
                if n and (n + 1) * int(REC_H * r) * REC_H > REC_BATCH_PIXELS:
                    break
                max_ratio, n = r, n + 1
            batch = order[k:k + n]
            W = int(REC_H * max_ratio)
            x = np.zeros((n, 3, REC_H, W), np.float32)
            used = []
            for j, i in enumerate(batch):
                c = crops[i]
                rw = max(1, min(W, math.ceil(REC_H * c.shape[1] / c.shape[0])))
                x[j, :, :, :rw] = _chw(_resize(c, rw, REC_H))
                used.append(rw / W)
            out = session(x)
            T = out.shape[1]
            idx, prob = out.argmax(axis=2), out.max(axis=2)
            for j, i in enumerate(batch):
                kept, prev = [], -1
                for t in range(T):
                    c = int(idx[j, t])
                    if c and c != prev and c < len(chars):
                        kept.append((chars[c], float(prob[j, t]), t))
                    prev = c
                conf = sum(p for _, p, _ in kept) / len(kept) if kept else 0.0
                results[i] = {"text": "".join(ch for ch, _, _ in kept), "conf": conf, "chars": kept,
                              "words": _word_spans(kept, T * used[j])}
            k += n
        return results

    def read(self, img: np.ndarray, model: str = "multi", explicit: bool = False, probe: list[str] | None = None,
             can_use: Callable[[str, bool], bool] = lambda m, download: True, max_side: int = 1600,
             cls: bool = True) -> Reading:
        """Read a BGR image. explicit: use `model` only; otherwise lines it cannot read try `probe`."""
        t0 = time.perf_counter()
        timings = {}
        pad = 0
        h0, w0 = img.shape[:2]
        if h0 <= 30 or w0 / h0 > 8:  # a single-line strip: padded to a normal page shape
            pad = abs(max(int(w0 / 8), 30) * 2 - h0) // 2
            # In the colour of its edges: black would end up in the cut-out line.
            edge = np.median(np.concatenate([img[0], img[-1]]), axis=0)
            img = cv2.copyMakeBorder(img, pad, pad, 0, 0, cv2.BORDER_CONSTANT, value=[float(v) for v in edge])
        boxes = self.detect(img, max_side)
        timings["detect"] = round((time.perf_counter() - t0) * 1000)
        crops, quads, rot = [], [], []
        for quad, _ in boxes:
            if pad:
                # A box found in a padded strip stays inside the strip: the padding holds
                # no text, and a taller cut-out would shrink thin pen strokes away.
                quad = quad.copy()
                quad[:, 1] = np.clip(quad[:, 1], pad, pad + h0 - 1)
            c = _crop(img, quad)
            if c is None:
                continue
            r90 = c.shape[0] / c.shape[1] >= 1.5
            crops.append(np.ascontiguousarray(np.rot90(c)) if r90 else c)
            quads.append(quad)
            rot.append({"r90": r90, "r180": False})
        if crops and cls and self.cls is not None:
            flips = self.classify(crops)
            # Lines of one photo share its orientation: when most of the text (by
            # length) is upside down, so is the rest; otherwise none is.
            for vertical in (False, True):
                idx = [i for i in range(len(crops)) if rot[i]["r90"] == vertical]
                total = sum(crops[i].shape[1] for i in idx)
                flipped = sum(crops[i].shape[1] for i in idx if flips[i])
                for i in idx:
                    flips[i] = total > 0 and flipped >= 0.6 * total
            for i, f in enumerate(flips):
                if f:
                    crops[i] = cv2.rotate(crops[i], cv2.ROTATE_180)
                    rot[i]["r180"] = True
        t2 = time.perf_counter()
        recs = self.recognize(crops, model) if crops else []
        for r in recs:
            r["model"] = model
        if not explicit and probe and crops:
            self._probe(crops, recs, rot, model, probe, can_use)
        timings["recognize"] = round((time.perf_counter() - t2) * 1000)

        upright, rotation = _page_orientation(rot, crops, w0, h0)
        upright = _level(upright, [q.astype(np.float32) - [0, pad] for q in quads])
        lines = []
        for i, r in enumerate(recs):
            if r["conf"] < TEXT_SCORE or not r["text"].strip():
                continue
            q = quads[i].astype(np.float32) - [0, pad]
            text = r["text"].strip()
            rtl = MODEL_SCRIPT.get(r["model"]) == "Arabic"
            x0, y0 = q.min(axis=0)
            x1, y1 = q.max(axis=0)
            if rtl or not r["words"]:
                words = [(visual_to_logical(text) if rtl else text, r["conf"], x0, y0, x1, y1)]
            else:
                words = [(t, c, *_span_box(q, u0, u1, rot[i])) for t, c, u0, u1 in r["words"]]
            lines.append(Line(q, visual_to_logical(text) if rtl else text, r["conf"], r["model"], words))
        lines = _drop_specks(lines)
        used = sorted({ln.model for ln in lines} - {model})
        timings["total"] = round((time.perf_counter() - t0) * 1000)
        return Reading(lines, "+".join([model, *used]), rotation, upright, timings,
                       getattr(self, "last_prob", None), pad)

    def _probe(self, crops, recs, rot, model, probe, can_use) -> None:
        """Read again, with other alphabets and turned around, the lines the first model could not read."""
        def script_of(r):
            return scripts.detect(r["text"])[0] if r and r["text"].strip() else None

        cand = [i for i, r in enumerate(recs)
                if r["conf"] < 0.6 or len(r["text"].strip()) < 0.35 * crops[i].shape[1] / crops[i].shape[0]
                or script_of(r) in SCRIPT_MODEL]
        if not cand:
            return
        # Many such lines suggest another alphabet; a few among many good ones, a blurred line.
        download = len(cand) >= max(1, 0.3 * len(crops))
        # On a page read well in Latin letters, a weak line (a logo, a stamp) needs a
        # clearly good reading to be taken as another alphabet.
        strong = [scripts.detect(recs[i]["text"])[0] for i in range(len(recs)) if i not in cand]
        latin_page = len(strong) >= 2 and sum(s in (None, "Latin") for s in strong) >= 0.6 * len(strong)
        bar = 0.85 if latin_page else 0.0
        cand = sorted(cand, key=lambda i: -crops[i].shape[0] * crops[i].shape[1])[:12]
        hinted = list(dict.fromkeys(SCRIPT_MODEL[s] for s in (script_of(recs[i]) for i in cand) if s in SCRIPT_MODEL))
        order = [m for m in hinted if m in probe] + [m for m in probe if m not in hinted]
        turned = {i: cv2.rotate(crops[i], cv2.ROTATE_180) for i in cand}

        def attempt(m: str) -> list[int]:
            r = self.recognize([crops[i] for i in cand] + [turned[i] for i in cand], m)
            for k, i in enumerate(cand):
                for res, flip in ((r[k], False), (r[k + len(cand)], True)):
                    if not res["text"].strip():
                        continue
                    if m != model and (scripts.detect(res["text"])[0] != MODEL_SCRIPT.get(m)
                                       or _line_quality(res, crops[i]) < bar):
                        continue
                    if _line_quality(res, crops[i]) > _line_quality(recs[i], crops[i]) + 0.1:
                        recs[i] = {**res, "model": m, "flip": flip}
            return [i for i in cand if _line_quality(recs[i], crops[i]) < 0.9]  # read well: settled

        cand = attempt(model)
        for m in order:
            if not cand:
                break
            if can_use(m, download):
                cand = attempt(m)
        for i, r in enumerate(recs):
            if r.get("flip"):
                crops[i] = cv2.rotate(crops[i], cv2.ROTATE_180)
                rot[i]["r180"] = not rot[i]["r180"]


def _page_orientation(rot, crops, W, H):
    """The photo's turn from its lines (by length), and a map from image points to the upright page."""
    weight = {0: 0, 90: 0, 180: 0, 270: 0}
    for r, c in zip(rot, crops):
        weight[(270 if r["r180"] else 90) if r["r90"] else (180 if r["r180"] else 0)] += c.shape[1]
    angle = max(weight, key=lambda a: (weight[a], -a))
    f = {
        0: lambda x, y: (x, y),
        90: lambda x, y: (y, W - x),     # text runs top to bottom
        180: lambda x, y: (W - x, H - y),
        270: lambda x, y: (H - y, x),    # text runs bottom to top
    }[angle]
    return f, angle


def _level(f, quads: list[np.ndarray]):
    """
    The upright map, also turned by the lines' common slant (a page photographed
    a little askew), so that the lines are level when the reading order is worked
    out: the box around a slanted line would reach into the lines above and below.
    """
    angles, weights = [], []
    for q in quads:
        pts = np.array([f(float(x), float(y)) for x, y in q])
        e1, e2 = pts[1] - pts[0], pts[3] - pts[0]
        n1, n2 = float(np.hypot(*e1)), float(np.hypot(*e2))
        run, length, height = (e1, n1, n2) if n1 >= n2 else (e2, n2, n1)
        if length < 3 * max(height, 1.0):
            continue
        a = (math.degrees(math.atan2(run[1], run[0])) + 90) % 180 - 90
        if abs(a) <= 30:
            angles.append(a)
            weights.append(length)
    if not angles:
        return f
    order = np.argsort(angles)
    cum = np.cumsum(np.asarray(weights)[order])
    slant = angles[order[int(np.searchsorted(cum, cum[-1] / 2))]]  # median by length
    if abs(slant) < 1:
        return f
    c, s = math.cos(math.radians(-slant)), math.sin(math.radians(-slant))

    def g(x, y):
        u, v = f(x, y)
        return (u * c - v * s, u * s + v * c)
    return g


def _span_box(q: np.ndarray, u0: float, u1: float, rot: dict) -> tuple[float, float, float, float]:
    """Box of the part u0..u1 of a line, in image coordinates."""
    p0, p1, p2, p3 = q
    if rot["r180"]:
        u0, u1 = 1 - u1, 1 - u0
    ea, eb, ec, ed = (p0, p3, p1, p2) if rot["r90"] else (p0, p1, p3, p2)
    pts = np.array([ea + (eb - ea) * u0, ea + (eb - ea) * u1, ec + (ed - ec) * u0, ec + (ed - ec) * u1])
    return (float(pts[:, 0].min()), float(pts[:, 1].min()), float(pts[:, 0].max()), float(pts[:, 1].max()))
