"""
Image preprocessing pipeline (OpenCV).

Goal: turn photos taken under bad light, with shadows, at an angle, sideways,
low in contrast or noisy into an image the OCR engine reads well.

Every step is a separate function. The pipeline records the output of each
step so the interface can show exactly what was done to the image.
"""

from __future__ import annotations

import io
import time
from dataclasses import dataclass, field
from typing import Callable

import cv2
import numpy as np
from PIL import Image, ImageOps

# Phone photos (12-50 MP) are far larger than OCR needs.
MAX_SIDE = 2400
# Tiny text is unreadable for Tesseract; small images are upscaled.
MIN_SIDE = 900

try:  # HEIC/HEIF photos from iPhones, when pillow-heif is installed
    from pillow_heif import register_heif_opener

    register_heif_opener()
except Exception:  # noqa: BLE001
    pass


# --------------------------------------------------------------------------- #
# Data structures
# --------------------------------------------------------------------------- #
@dataclass
class Step:
    """One recorded pipeline step, shown in the interface."""

    key: str
    image: np.ndarray
    ms: float
    params: dict = field(default_factory=dict)


@dataclass
class PreprocessResult:
    original: np.ndarray            # EXIF-corrected, resized colour image
    gray: np.ndarray                # cleaned, illumination-corrected grayscale
    binary: np.ndarray              # black text on white background
    light: np.ndarray | None = None  # geometry fixes only (safety-net candidate)
    color: np.ndarray | None = None  # colour image with the same geometry (for the neural engine)
    steps: list[Step] = field(default_factory=list)
    skew_angle: float = 0.0
    rotation: int = 0               # 0 / 90 / 180 / 270, from orientation detection
    script: str | None = None       # writing system reported by OSD
    script_conf: float = 0.0
    document_found: bool = False
    inverted: bool = False
    noise_sigma: float = 0.0


# --------------------------------------------------------------------------- #
# Loading
# --------------------------------------------------------------------------- #
def load_image(data: bytes) -> np.ndarray:
    """Decode bytes, apply the camera's EXIF orientation, return BGR."""
    try:
        pil = Image.open(io.BytesIO(data))
        pil = ImageOps.exif_transpose(pil)
        if pil.mode in ("RGBA", "LA", "P"):
            # Transparent PNGs (screenshots, stickers): put them on white.
            pil = pil.convert("RGBA")
            background = Image.new("RGBA", pil.size, (255, 255, 255, 255))
            pil = Image.alpha_composite(background, pil)
        pil = pil.convert("RGB")
    except Exception as exc:  # noqa: BLE001
        raise ValueError("unsupported_image") from exc
    return cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2BGR)


def normalize_size(img: np.ndarray) -> np.ndarray:
    """Bring the image to a scale where text is large enough but processing stays fast."""
    h, w = img.shape[:2]
    longest, shortest = max(h, w), min(h, w)
    if longest > MAX_SIDE:
        scale = MAX_SIDE / longest
        return cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    if shortest < MIN_SIDE:
        scale = min(MIN_SIDE / shortest, MAX_SIDE / longest, 3.0)
        if scale > 1.05:
            return cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    return img


# --------------------------------------------------------------------------- #
# Document detection and perspective correction
# --------------------------------------------------------------------------- #
def _order_points(pts: np.ndarray) -> np.ndarray:
    rect = np.zeros((4, 2), dtype="float32")
    s = pts.sum(axis=1)
    d = np.diff(pts, axis=1).ravel()
    rect[0] = pts[np.argmin(s)]   # top-left
    rect[2] = pts[np.argmax(s)]   # bottom-right
    rect[1] = pts[np.argmin(d)]   # top-right
    rect[3] = pts[np.argmax(d)]   # bottom-left
    return rect


def find_document(img: np.ndarray, min_area_ratio: float = 0.25) -> np.ndarray | None:
    """Find a quadrilateral page / screen in the photo and return its corners."""
    h, w = img.shape[:2]
    scale = min(1.0, 600.0 / max(h, w))
    small = cv2.resize(img, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA) if scale < 1 else img

    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY) if small.ndim == 3 else small
    gray = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(gray, 50, 150)
    edges = cv2.dilate(edges, np.ones((3, 3), np.uint8), iterations=2)

    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    area_total = small.shape[0] * small.shape[1]
    for c in sorted(contours, key=cv2.contourArea, reverse=True)[:5]:
        area = cv2.contourArea(c)
        if area < min_area_ratio * area_total:
            break
        if area > 0.97 * area_total:  # the page already fills the frame
            return None
        approx = cv2.approxPolyDP(c, 0.02 * cv2.arcLength(c, True), True)
        if len(approx) == 4 and cv2.isContourConvex(approx):
            return approx.reshape(4, 2).astype("float32") / scale
    return None


def warp_document(img: np.ndarray, corners: np.ndarray) -> np.ndarray:
    """Produce a flat, top-down view of the page from its four corners."""
    rect = _order_points(corners)
    tl, tr, br, bl = rect
    width = int(max(np.linalg.norm(br - bl), np.linalg.norm(tr - tl)))
    height = int(max(np.linalg.norm(tr - br), np.linalg.norm(tl - bl)))
    dst = np.array([[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]], dtype="float32")
    m = cv2.getPerspectiveTransform(rect, dst)
    return cv2.warpPerspective(img, m, (width, height), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


# --------------------------------------------------------------------------- #
# Light, contrast, noise
# --------------------------------------------------------------------------- #
def to_gray(img: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img


def _ink_contrast(gray: np.ndarray) -> float:
    """
    How clearly ink stands out from the background: the brightness difference
    between Otsu's two classes, weighted by how cleanly they separate.
    """
    small = cv2.resize(gray, (320, 320), interpolation=cv2.INTER_AREA) if max(gray.shape[:2]) > 320 else gray
    t, mask = cv2.threshold(small, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    dark, light = small[mask == 0], small[mask == 255]
    if dark.size == 0 or light.size == 0:
        return 0.0
    var_total = float(small.var())
    if var_total < 1e-6:
        return 0.0
    w0, w1 = dark.size / small.size, light.size / small.size
    separability = w0 * w1 * (float(light.mean()) - float(dark.mean())) ** 2 / var_total
    return separability * (float(light.mean()) - float(dark.mean()))


def to_gray_contrast(img: np.ndarray) -> np.ndarray:
    """
    Colour to gray that keeps coloured ink readable.

    Standard luminance turns light ink (yellow, light blue, pink) into nearly
    the same gray as white paper. The darkest channel keeps any coloured ink
    dark, but it also darkens coloured paper. Both are computed and the one in
    which ink stands out most clearly from the background is used.
    """
    if img.ndim == 2:
        return img
    luminance = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    darkest = img.min(axis=2)
    return darkest if _ink_contrast(darkest) > _ink_contrast(luminance) * 1.15 else luminance


def is_dark_background(gray: np.ndarray) -> bool:
    """
    Light text on a dark background (dark-mode screens, blackboards, signs)?

    Decided by the polarity of the strokes, not by overall brightness: a white
    page photographed in a dim room on a dark desk is dark overall but its text
    is still darker than the paper around it. Ink is the minority of pixels in
    any neighbourhood, so its pixels lie far from the local mean (here > 1.5
    local standard deviations), while background pixels lie close to it. The
    sign of those far deviations gives the polarity.
    """
    scale = 800 / max(gray.shape[:2])
    small = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA) if scale < 1 else gray
    g = small.astype(np.float32)
    win = max(15, (max(small.shape[:2]) // 25) | 1)
    mean = cv2.boxFilter(g, -1, (win, win))
    sq = cv2.boxFilter(g * g, -1, (win, win))
    std = np.sqrt(np.maximum(sq - mean * mean, 0))
    dev = g - mean
    textured = std > 8  # flat areas carry no text
    dark_ink = int(np.count_nonzero(textured & (dev < -1.5 * std)))
    light_ink = int(np.count_nonzero(textured & (dev > 1.5 * std)))
    if dark_ink + light_ink < 0.001 * g.size:  # no clear strokes: fall back to brightness
        return float(np.median(g)) < 90
    return light_ink > 1.25 * dark_ink


def estimate_noise(gray: np.ndarray) -> float:
    """
    Noise standard deviation, Immerkær (1996). The kernel cancels smooth image
    structure, so on flat regions it responds to noise only.
    """
    kernel = np.array([[1, -2, 1], [-2, 4, -2], [1, -2, 1]], dtype=np.float64)
    h, w = gray.shape[:2]
    conv = cv2.filter2D(gray.astype(np.float64), -1, kernel)
    return float(np.sqrt(np.pi / 2) * np.abs(conv[1:-1, 1:-1]).sum() / (6 * (w - 2) * (h - 2)))


def denoise(gray: np.ndarray, sigma: float | None = None) -> np.ndarray:
    """
    Non-local means denoising, with strength tied to the measured noise:
    clean images are left alone, noisy ones are cleaned as much as needed.
    """
    sigma = estimate_noise(gray) if sigma is None else sigma
    if sigma < 2.5:
        return gray
    h = float(np.clip(sigma * 1.1, 5, 30))
    return cv2.fastNlMeansDenoising(gray, None, h=h, templateWindowSize=7, searchWindowSize=21)


def remove_shadows(gray: np.ndarray) -> np.ndarray:
    """
    Estimate the background illumination and divide it out. Removes shadows,
    one-sided light and paper colour differences.
    """
    k = max(15, (min(gray.shape[:2]) // 25) | 1)  # odd, larger than stroke width
    background = cv2.dilate(gray, cv2.getStructuringElement(cv2.MORPH_RECT, (7, 7)))
    background = cv2.medianBlur(background, min(k, 255))
    norm = cv2.divide(gray, background, scale=255)
    return cv2.normalize(norm, None, 0, 255, cv2.NORM_MINMAX)


def enhance_contrast(gray: np.ndarray) -> np.ndarray:
    """CLAHE: local contrast boost that brings out faint or dim text."""
    return cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)


def brighten_colour(img: np.ndarray) -> np.ndarray:
    """
    Colour image for the neural engine, with dim or washed-out light corrected.

    The network reads colour, so the grayscale fixes above do not reach it. A
    dark or low-contrast photo (dim room, faint pencil) gets CLAHE on the
    lightness channel only; colours stay. Well-lit photos are returned as they are.
    """
    if img.ndim != 3:
        return img
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
    lightness = lab[..., 0]
    lo, mid, hi, top = np.percentile(lightness[::4, ::4], (5, 50, 95, 99))
    if hi >= 150 and hi - lo >= 60:  # some part of the picture is well lit, with contrast
        return img
    if top >= 150 and top - mid >= 90:
        # Bright writing on a dark board: already clear, and CLAHE would bring up
        # the half-wiped chalk of earlier lessons as text.
        return img
    lab[..., 0] = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8)).apply(lightness)
    return cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)


def remove_specks(binary: np.ndarray) -> np.ndarray:
    """Remove connected components far smaller than a letter (dust, noise)."""
    ink = (binary < 128).astype(np.uint8)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
    if n <= 1:
        return binary
    areas = stats[1:, cv2.CC_STAT_AREA]
    heights = stats[1:, cv2.CC_STAT_HEIGHT]
    typical_h = np.median(heights[areas > 20]) if np.any(areas > 20) else 10
    # Small enough to keep the dots of i, ü, ş.
    min_area = max(4, int(0.012 * typical_h * typical_h))
    keep = np.zeros(n, dtype=bool)
    keep[1:] = areas >= min_area
    return np.where(keep[labels], 0, 255).astype(np.uint8)


def binarize(gray: np.ndarray) -> np.ndarray:
    """
    Black text on white. After illumination correction the background is
    mostly flat, so Otsu (global) and Gaussian adaptive thresholding are
    combined: a pixel is ink only if both agree. Otsu suppresses the noise
    adaptive thresholding creates in empty areas; adaptive thresholding keeps
    faint strokes Otsu would lose.
    """
    block = max(15, (min(gray.shape[:2]) // 40) | 1)
    adaptive = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, block, 10)
    _, otsu = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return remove_specks(cv2.bitwise_or(adaptive, otsu))


# --------------------------------------------------------------------------- #
# Orientation and skew
# --------------------------------------------------------------------------- #
_ROTATE_CODES = {90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180, 270: cv2.ROTATE_90_COUNTERCLOCKWISE}


def rotate_upright(img: np.ndarray, degrees_cw: int) -> np.ndarray:
    code = _ROTATE_CODES.get(degrees_cw % 360)
    return img if code is None else cv2.rotate(img, code)


def estimate_skew(binary: np.ndarray, max_angle: float = 15.0) -> float:
    """
    Projection-profile method: rotate by small angles; the angle at which the
    row sums vary the most is the one where text lines are horizontal.
    Runs on a downscaled copy for speed (coarse 1° pass, then 0.1° pass).
    """
    ink = 255 - binary
    scale = 800.0 / max(ink.shape[:2])
    if scale < 1:
        ink = cv2.resize(ink, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    if np.count_nonzero(ink > 128) < 50:
        return 0.0
    h, w = ink.shape
    center = (w // 2, h // 2)

    def score(angle: float) -> float:
        m = cv2.getRotationMatrix2D(center, angle, 1.0)
        rot = cv2.warpAffine(ink, m, (w, h), flags=cv2.INTER_NEAREST, borderValue=0)
        return float(np.var(rot.sum(axis=1, dtype=np.float64)))

    best = max(np.arange(-max_angle, max_angle + 0.01, 1.0), key=score)
    best = max(np.arange(best - 1.0, best + 1.01, 0.1), key=score)
    return float(round(best, 2))


def rotate(img: np.ndarray, angle: float) -> np.ndarray:
    if abs(angle) < 0.1:
        return img
    h, w = img.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    cos, sin = abs(m[0, 0]), abs(m[0, 1])
    nw, nh = int(h * sin + w * cos), int(h * cos + w * sin)
    m[0, 2] += nw / 2 - w / 2
    m[1, 2] += nh / 2 - h / 2
    border = 255 if img.ndim == 2 else (255, 255, 255)
    return cv2.warpAffine(img, m, (nw, nh), flags=cv2.INTER_CUBIC, borderValue=border)


# --------------------------------------------------------------------------- #
# Pipeline
# --------------------------------------------------------------------------- #
OrientationDetector = Callable[[np.ndarray], object]


def preprocess(
    img: np.ndarray,
    *,
    detect_document: bool = True,
    do_denoise: bool = True,
    orientation: OrientationDetector | None = None,
    deskew: bool = True,
    verify_rotation=None,
) -> PreprocessResult:
    """
    Run the full pipeline and record every step.

    `orientation` is an optional callable (Tesseract OSD) returning an object
    with `rotate`, `orientation_conf`, `script` and `script_conf`.
    `verify_rotation(rotated, original, script) -> bool` double-checks a turn
    OSD is not sure of (dim photos can fool it into turning an upright page).
    """
    steps: list[Step] = []

    def record(key: str, image: np.ndarray, t0: float, **params) -> None:
        steps.append(Step(key, image, (time.perf_counter() - t0) * 1000, params))

    t = time.perf_counter()
    noise_sigma = estimate_noise(to_gray(img))  # measured before resizing smooths it away
    img = normalize_size(img)
    record("original", img, t)

    document_found = False
    if detect_document:
        t = time.perf_counter()
        corners = find_document(img)
        if corners is not None:
            img = normalize_size(warp_document(img, corners))
            document_found = True
            record("document", img, t)

    color = img  # every geometric fix below is applied to this copy too
    t = time.perf_counter()
    gray = to_gray_contrast(img)
    inverted = is_dark_background(gray)
    if inverted:
        gray = 255 - gray
    light = gray.copy()
    record("gray", gray, t, inverted=inverted)

    # Noise is removed before light/contrast correction would amplify it.
    if do_denoise and noise_sigma >= 2.5:
        t = time.perf_counter()
        gray = denoise(gray, noise_sigma)
        record("denoise", gray, t, sigma=round(noise_sigma, 1))

    t = time.perf_counter()
    gray = remove_shadows(gray)
    record("shadow", gray, t)

    t = time.perf_counter()
    gray = enhance_contrast(gray)
    record("contrast", gray, t)

    rotation, script, script_conf = 0, None, 0.0
    if orientation is not None:
        t = time.perf_counter()
        osd = orientation(gray)
        if osd is not None:
            script, script_conf = osd.script, osd.script_conf
            turn = osd.rotate in (90, 180, 270) and osd.orientation_conf >= 1.5
            if turn and verify_rotation is not None and osd.orientation_conf < 10:
                turn = verify_rotation(rotate_upright(gray, osd.rotate), gray, osd.script)
            if turn:
                rotation = osd.rotate
                gray = rotate_upright(gray, rotation)
                light = rotate_upright(light, rotation)
                color = rotate_upright(color, rotation)
                record("orientation", gray, t, rotation=rotation)

    t = time.perf_counter()
    binary = binarize(gray)
    angle = estimate_skew(binary) if deskew else 0.0
    if abs(angle) >= 0.1:
        gray = rotate(gray, angle)
        light = rotate(light, angle)
        color = rotate(color, angle)
        binary = binarize(gray)
    record("deskew", gray, t, angle=angle)

    t = time.perf_counter()
    record("binary", binary, t)

    return PreprocessResult(
        original=steps[0].image,
        gray=gray,
        binary=binary,
        light=light,
        color=color,
        steps=steps,
        skew_angle=angle,
        rotation=rotation,
        script=script,
        script_conf=round(script_conf, 2),
        document_found=document_found,
        inverted=inverted,
        noise_sigma=round(noise_sigma, 2),
    )
