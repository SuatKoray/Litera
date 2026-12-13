/*
 * Litera on-device OCR engine.
 *
 * The models of the desktop app's neural engine (PaddleOCR PP-OCRv6 and the
 * PP-OCRv5 single-alphabet recognisers, as packaged by RapidOCR) run here in
 * the browser through ONNX Runtime Web, so a phone reads text by itself:
 *
 *   1. Detection (DBNet): the network gives a "text here" probability for every
 *      pixel. Connected regions above 0.3 become rotated rectangles (minimum
 *      area, found with rotating calipers), scored by their mean probability
 *      and grown by the DB unclip ratio to cover the whole line.
 *   2. Each line is cut out with a perspective warp, so slanted or photographed
 *      lines come out straight; a small classifier turns upside-down lines.
 *   3. Recognition (SVTR + CTC): the most likely character at every step,
 *      repeats and blanks removed. The step positions of the characters give
 *      the word boxes.
 *   4. Lines are put in reading order (columns, rows, paragraphs), the writing
 *      system is read from the Unicode blocks of the letters and the language
 *      from distinctive letters and function words.
 *
 * Plain JavaScript without the DOM: runs in a page, a worker or Node (tests).
 * Inference is injected: run(model, Float32Array, dims) -> {data, dims}.
 */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.LiteraEngine = api;
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  const DET = { thresh: 0.3, boxThresh: 0.5, unclip: 1.6, minSize: 3, maxCandidates: 1000, limitMin: 736 };
  const REC_H = 48;
  const REC_MIN_RATIO = 320 / 48;
  const REC_BATCH_PIXELS = 48 * 2400;  // input width of one batch (memory on phones)
  const CLS_W = 192;
  const CLS_THRESH = 0.9;
  const TEXT_SCORE = 0.5;
  const now = () => (typeof performance !== "undefined" ? performance.now() : Date.now());

  /* ------------------------------------------------------------ images */
  // An image is {width, height, data: RGBA bytes}, like ImageData.
  function makeImage(width, height) {
    return { width, height, data: new Uint8ClampedArray(width * height * 4) };
  }

  /** Average k x k blocks: a clean first step for large downscales. */
  function decimate(img, k) {
    const w = Math.max(1, Math.floor(img.width / k)), h = Math.max(1, Math.floor(img.height / k));
    const out = makeImage(w, h), src = img.data, dst = out.data, sw = img.width, n = k * k;
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) {
        let r = 0, g = 0, b = 0;
        for (let j = 0; j < k; j++) {
          let p = ((y * k + j) * sw + x * k) * 4;
          for (let i = 0; i < k; i++, p += 4) { r += src[p]; g += src[p + 1]; b += src[p + 2]; }
        }
        const o = (y * w + x) * 4;
        dst[o] = r / n; dst[o + 1] = g / n; dst[o + 2] = b / n; dst[o + 3] = 255;
      }
    }
    return out;
  }

  /** Bilinear resize with pixel-centre alignment (OpenCV's INTER_LINEAR). */
  function resize(img, w, h) {
    if (w === img.width && h === img.height) return img;
    const k = Math.floor(Math.min(img.width / w, img.height / h) / 2);
    if (k >= 2) img = decimate(img, k);
    const out = makeImage(w, h), src = img.data, dst = out.data, sw = img.width, sh = img.height;
    const fx = sw / w, fy = sh / h;
    const xa = new Int32Array(w), xb = new Int32Array(w), wx = new Float32Array(w);
    for (let x = 0; x < w; x++) {
      const sx = Math.max(0, (x + 0.5) * fx - 0.5);
      const i = Math.min(Math.floor(sx), sw - 1);
      xa[x] = i * 4; xb[x] = Math.min(i + 1, sw - 1) * 4; wx[x] = Math.min(1, sx - i);
    }
    for (let y = 0; y < h; y++) {
      const sy = Math.max(0, (y + 0.5) * fy - 0.5);
      const j = Math.min(Math.floor(sy), sh - 1), wy = Math.min(1, sy - j);
      const r0 = j * sw * 4, r1 = Math.min(j + 1, sh - 1) * sw * 4;
      let o = y * w * 4;
      for (let x = 0; x < w; x++, o += 4) {
        const a = r0 + xa[x], b = r0 + xb[x], c = r1 + xa[x], d = r1 + xb[x], f = wx[x];
        for (let ch = 0; ch < 3; ch++) {
          const top = src[a + ch] + (src[b + ch] - src[a + ch]) * f;
          const bot = src[c + ch] + (src[d + ch] - src[c + ch]) * f;
          dst[o + ch] = top + (bot - top) * wy;
        }
        dst[o + 3] = 255;
      }
    }
    return out;
  }

  function rotate90ccw(img) {  // numpy's rot90
    const { width: w, height: h, data: src } = img;
    const out = makeImage(h, w), dst = out.data;
    for (let y = 0; y < w; y++) {
      for (let x = 0; x < h; x++) {
        const s = (x * w + (w - 1 - y)) * 4, d = (y * h + x) * 4;
        dst[d] = src[s]; dst[d + 1] = src[s + 1]; dst[d + 2] = src[s + 2]; dst[d + 3] = 255;
      }
    }
    return out;
  }

  function rotate180(img) {
    const out = makeImage(img.width, img.height), src = img.data, dst = out.data, n = img.width * img.height;
    for (let i = 0; i < n; i++) {
      const s = i * 4, d = (n - 1 - i) * 4;
      dst[d] = src[s]; dst[d + 1] = src[s + 1]; dst[d + 2] = src[s + 2]; dst[d + 3] = 255;
    }
    return out;
  }

  /**
   * Pad top and bottom of a single-line strip with the colour of its edges (black,
   * as RapidOCR pads, would end up in the cut-out line and spoil its reading).
   */
  function padVertical(img, pad) {
    const out = makeImage(img.width, img.height + 2 * pad);
    const W = img.width, rowBytes = W * 4, last = (img.height - 1) * rowBytes;
    const colour = [0, 1, 2].map((c) => {
      const v = [];
      for (let x = 0; x < W; x++) v.push(img.data[x * 4 + c], img.data[last + x * 4 + c]);
      v.sort((a, b) => a - b);
      return v[v.length >> 1];
    });
    for (let i = 0; i < out.data.length; i += 4) {
      out.data[i] = colour[0]; out.data[i + 1] = colour[1]; out.data[i + 2] = colour[2]; out.data[i + 3] = 255;
    }
    out.data.set(img.data, pad * rowBytes);
    return out;
  }

  /** Planar BGR, scaled to -1..1, into `data` (plane width planeW: the rest stays 0 = padding). */
  function fillCHW(img, data, offset, planeW, planeH) {
    const { width: w, height: h, data: px } = img;
    const plane = planeW * planeH;
    for (let y = 0; y < h; y++) {
      let p = y * w * 4, q = offset + y * planeW;
      for (let x = 0; x < w; x++, p += 4, q++) {
        data[q] = px[p + 2] / 127.5 - 1;
        data[q + plane] = px[p + 1] / 127.5 - 1;
        data[q + 2 * plane] = px[p] / 127.5 - 1;
      }
    }
  }

  /* --------------------------------------------------------- geometry */
  const clip = (v, lo, hi) => (v < lo ? lo : v > hi ? hi : v);
  const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);

  function convexHull(points) {  // Andrew's monotone chain; points [[x, y], ...]
    const pts = points.slice().sort((a, b) => a[0] - b[0] || a[1] - b[1]);
    if (pts.length < 3) return pts;
    const cross = (o, a, b) => (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0]);
    const lower = [], upper = [];
    for (const p of pts) {
      while (lower.length >= 2 && cross(lower[lower.length - 2], lower[lower.length - 1], p) <= 0) lower.pop();
      lower.push(p);
    }
    for (let i = pts.length - 1; i >= 0; i--) {
      const p = pts[i];
      while (upper.length >= 2 && cross(upper[upper.length - 2], upper[upper.length - 1], p) <= 0) upper.pop();
      upper.push(p);
    }
    upper.pop(); lower.pop();
    return lower.concat(upper);
  }

  /** Minimum-area rectangle of a convex hull (rotating calipers). */
  function minAreaRect(hull) {
    let best = null;
    for (let i = 0; i < hull.length; i++) {
      const a = hull[i], b = hull[(i + 1) % hull.length];
      let ux = b[0] - a[0], uy = b[1] - a[1];
      const len = Math.hypot(ux, uy);
      if (!len) continue;
      ux /= len; uy /= len;
      const vx = -uy, vy = ux;
      let u0 = Infinity, u1 = -Infinity, v0 = Infinity, v1 = -Infinity;
      for (const p of hull) {
        const u = p[0] * ux + p[1] * uy, v = p[0] * vx + p[1] * vy;
        if (u < u0) u0 = u; if (u > u1) u1 = u; if (v < v0) v0 = v; if (v > v1) v1 = v;
      }
      const area = (u1 - u0) * (v1 - v0);
      if (!best || area < best.area) best = { area, ux, uy, vx, vy, u0, u1, v0, v1 };
    }
    return best;
  }

  function rectCorners(r) {
    return [[r.u0, r.v0], [r.u1, r.v0], [r.u1, r.v1], [r.u0, r.v1]]
      .map(([u, v]) => [u * r.ux + v * r.vx, u * r.uy + v * r.vy]);
  }

  /** Corners as top-left, top-right, bottom-right, bottom-left (DBNet's get_mini_boxes). */
  function miniBox(corners) {
    const p = corners.slice().sort((a, b) => a[0] - b[0]);
    const [i1, i4] = p[1][1] > p[0][1] ? [0, 1] : [1, 0];
    const [i2, i3] = p[3][1] > p[2][1] ? [2, 3] : [3, 2];
    return [p[i1], p[i2], p[i3], p[i4]];
  }

  function insideConvex(poly, x, y) {
    let pos = false, neg = false;
    for (let i = 0; i < poly.length; i++) {
      const a = poly[i], b = poly[(i + 1) % poly.length];
      const c = (b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0]);
      if (c > 0) pos = true; else if (c < 0) neg = true;
      if (pos && neg) return false;
    }
    return true;
  }

  function boxScore(prob, W, H, quad) {
    const xs = quad.map((p) => p[0]), ys = quad.map((p) => p[1]);
    const xmin = clip(Math.floor(Math.min(...xs)), 0, W - 1), xmax = clip(Math.ceil(Math.max(...xs)), 0, W - 1);
    const ymin = clip(Math.floor(Math.min(...ys)), 0, H - 1), ymax = clip(Math.ceil(Math.max(...ys)), 0, H - 1);
    const poly = quad.map(([x, y]) => [Math.trunc(x - xmin), Math.trunc(y - ymin)]);
    let sum = 0, n = 0;
    for (let y = ymin; y <= ymax; y++) {
      for (let x = xmin; x <= xmax; x++) {
        if (insideConvex(poly, x - xmin, y - ymin)) { sum += prob[y * W + x]; n++; }
      }
    }
    return n ? sum / n : 0;
  }

  function orderClockwise(q) {
    const s = q.slice().sort((a, b) => a[0] - b[0]);
    const left = s.slice(0, 2).sort((a, b) => a[1] - b[1]);
    const right = s.slice(2).sort((a, b) => a[1] - b[1]);
    return [left[0], right[0], right[1], left[1]];
  }

  /** Homography taking the 4 points `from` to the 4 points `to` (8x8 linear solve). */
  function homography(from, to) {
    const A = [], b = [];
    for (let i = 0; i < 4; i++) {
      const [x, y] = from[i], [X, Y] = to[i];
      A.push([x, y, 1, 0, 0, 0, -x * X, -y * X]); b.push(X);
      A.push([0, 0, 0, x, y, 1, -x * Y, -y * Y]); b.push(Y);
    }
    for (let c = 0; c < 8; c++) {  // Gaussian elimination with partial pivoting
      let p = c;
      for (let r = c + 1; r < 8; r++) if (Math.abs(A[r][c]) > Math.abs(A[p][c])) p = r;
      [A[c], A[p]] = [A[p], A[c]]; [b[c], b[p]] = [b[p], b[c]];
      const d = A[c][c] || 1e-12;
      for (let r = 0; r < 8; r++) {
        if (r === c) continue;
        const f = A[r][c] / d;
        if (!f) continue;
        for (let k = c; k < 8; k++) A[r][k] -= f * A[c][k];
        b[r] -= f * b[c];
      }
    }
    return b.map((v, i) => v / (A[i][i] || 1e-12));
  }

  /** Cut a line out of the image and straighten it (get_rotate_crop_image). */
  function warpCrop(img, quad) {
    const [p0, p1, p2, p3] = quad;
    const w = Math.trunc(Math.max(dist(p0, p1), dist(p2, p3)));
    const h = Math.trunc(Math.max(dist(p0, p3), dist(p1, p2)));
    if (w < 2 || h < 2) return null;
    const m = homography([[0, 0], [w, 0], [w, h], [0, h]], quad);
    const out = makeImage(w, h), src = img.data, dst = out.data, sw = img.width, sh = img.height;
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) {
        const z = m[6] * x + m[7] * y + 1;
        const X = clip((m[0] * x + m[1] * y + m[2]) / z, 0, sw - 1);
        const Y = clip((m[3] * x + m[4] * y + m[5]) / z, 0, sh - 1);
        const x0 = Math.floor(X), y0 = Math.floor(Y), x1 = Math.min(x0 + 1, sw - 1), y1 = Math.min(y0 + 1, sh - 1);
        const fx = X - x0, fy = Y - y0;
        const a = (y0 * sw + x0) * 4, b = (y0 * sw + x1) * 4, c = (y1 * sw + x0) * 4, d = (y1 * sw + x1) * 4;
        const o = (y * w + x) * 4;
        for (let ch = 0; ch < 3; ch++) {
          const top = src[a + ch] + (src[b + ch] - src[a + ch]) * fx;
          const bot = src[c + ch] + (src[d + ch] - src[c + ch]) * fx;
          dst[o + ch] = top + (bot - top) * fy;
        }
        dst[o + 3] = 255;
      }
    }
    return out;
  }

  /* -------------------------------------------------------- detection */
  /** DBNet probability map -> line boxes in image coordinates (DBPostProcess). */
  function dbBoxes(prob, W, H, destW, destH) {
    const n = W * H;
    const bit = new Uint8Array(n);
    for (let i = 0; i < n; i++) bit[i] = prob[i] > DET.thresh ? 1 : 0;
    const mask = new Uint8Array(n);  // 2x2 dilation, anchored like OpenCV's (grows right and down)
    for (let y = 0; y < H; y++) {
      for (let x = 0, i = y * W; x < W; x++, i++) {
        mask[i] = bit[i] | (x ? bit[i - 1] : 0) | (y ? bit[i - W] : 0) | (x && y ? bit[i - W - 1] : 0);
      }
    }
    const stack = new Int32Array(n);
    const rowMin = new Int32Array(H).fill(W), rowMax = new Int32Array(H).fill(-1);
    const boxes = [];
    let found = 0;
    for (let start = 0; start < n && found < DET.maxCandidates; start++) {
      if (!mask[start]) continue;
      found++;
      let sp = 0, yMin = H, yMax = -1;
      stack[sp++] = start;
      mask[start] = 0;
      while (sp) {  // 8-connected region
        const i = stack[--sp], y = (i / W) | 0, x = i - y * W;
        if (x < rowMin[y]) rowMin[y] = x;
        if (x > rowMax[y]) rowMax[y] = x;
        if (y < yMin) yMin = y;
        if (y > yMax) yMax = y;
        for (let dy = -1; dy <= 1; dy++) {
          const yy = y + dy;
          if (yy < 0 || yy >= H) continue;
          for (let dx = -1; dx <= 1; dx++) {
            const xx = x + dx;
            if (xx < 0 || xx >= W) continue;
            const j = yy * W + xx;
            if (mask[j]) { mask[j] = 0; stack[sp++] = j; }
          }
        }
      }
      const pts = [];
      for (let y = yMin; y <= yMax; y++) {
        if (rowMax[y] >= 0) {
          pts.push([rowMin[y], y]);
          if (rowMax[y] !== rowMin[y]) pts.push([rowMax[y], y]);
        }
        rowMin[y] = W; rowMax[y] = -1;
      }
      const box = regionBox(pts, prob, W, H, destW, destH);
      if (box) boxes.push(box);
    }
    return sortBoxes(boxes);
  }

  function regionBox(pts, prob, W, H, destW, destH) {
    const hull = convexHull(pts);
    if (hull.length < 3) return null;
    const r = minAreaRect(hull);
    if (!r || Math.min(r.u1 - r.u0, r.v1 - r.v0) < DET.minSize) return null;
    const score = boxScore(prob, W, H, miniBox(rectCorners(r)));
    if (score < DET.boxThresh) return null;
    const w = r.u1 - r.u0, h = r.v1 - r.v0;
    const d = (w * h * DET.unclip) / (2 * (w + h));  // DB unclip: grow by area * ratio / perimeter
    const g = { ...r, u0: r.u0 - d, u1: r.u1 + d, v0: r.v0 - d, v1: r.v1 + d };
    if (Math.min(w, h) + 2 * d < DET.minSize + 2) return null;
    const scaled = miniBox(rectCorners(g)).map(([x, y]) => [
      clip(Math.round((x / W) * destW), 0, destW), clip(Math.round((y / H) * destH), 0, destH)]);
    const quad = orderClockwise(scaled).map(([x, y]) => [Math.trunc(clip(x, 0, destW - 1)), Math.trunc(clip(y, 0, destH - 1))]);
    if (Math.trunc(dist(quad[0], quad[1])) <= 3 || Math.trunc(dist(quad[0], quad[3])) <= 3) return null;
    return { quad, score };
  }

  /** Top to bottom, then left to right within a line (boxes within 10 px share a line). */
  function sortBoxes(boxes) {
    const byY = boxes.map((b, i) => ({ b, i })).sort((p, q) => p.b.quad[0][1] - q.b.quad[0][1] || p.i - q.i);
    let line = 0;
    byY.forEach((p, k) => {
      if (k && p.b.quad[0][1] - byY[k - 1].b.quad[0][1] >= 10) line++;
      p.line = line;
    });
    return byY.sort((p, q) => p.line - q.line || p.b.quad[0][0] - q.b.quad[0][0]).map((p) => p.b);
  }

  /* ------------------------------------------------------ recognition */
  /** CTC greedy decoding of one line; keeps the step of every character. */
  function ctcDecode(out, b, T, C, dict) {
    const base = b * T * C;
    let prev = -1;
    const chars = [];
    for (let t = 0; t < T; t++) {
      let best = 0, bestP = -Infinity;
      const row = base + t * C;
      for (let c = 0; c < C; c++) {
        const v = out[row + c];
        if (v > bestP) { bestP = v; best = c; }
      }
      if (best !== 0 && best !== prev && best < dict.length) chars.push({ ch: dict[best], p: bestP, t });
      prev = best;
    }
    const conf = chars.length ? chars.reduce((s, c) => s + c.p, 0) / chars.length : 0;
    return { text: chars.map((c) => c.ch).join(""), conf, chars };
  }

  /** Words of a decoded line with their span along the line (0-1). */
  function wordSpans(dec, stepsUsed) {
    const words = [];
    let cur = null;
    for (const c of dec.chars) {
      if (c.ch === " " || /\s/.test(c.ch)) { if (cur) { words.push(cur); cur = null; } continue; }
      if (!cur) cur = { text: "", p: 0, n: 0, t0: c.t, t1: c.t };
      cur.text += c.ch; cur.p += c.p; cur.n++; cur.t1 = c.t;
    }
    if (cur) words.push(cur);
    return words.map((w) => ({
      text: w.text, conf: w.p / w.n,
      u0: clip(w.t0 / stepsUsed, 0, 1), u1: clip((w.t1 + 1) / stepsUsed, 0, 1),
    }));
  }

  // Right-to-left scripts come out of the recogniser in visual order (left to right).
  const LTR_RUN = /[0-9A-Za-zÀ-ɏ][0-9A-Za-zÀ-ɏ.,:%/+-]*(?:\s+[0-9A-Za-zÀ-ɏ][0-9A-Za-zÀ-ɏ.,:%/+-]*)*/g;
  function visualToLogical(text) {
    const rev = [...text].reverse().join("");
    return rev.replace(LTR_RUN, (m) => [...m].reverse().join(""));
  }

  /* ------------------------------------------------------- the engine */
  /**
   * run(model, Float32Array, dims) -> Promise<{data, dims}>; models are
   * "det", "cls" and "rec:<name>" (rec:multi, rec:cyrillic, ...).
   * dicts: {name: [characters]} with the blank at 0 and the space last.
   */
  function createEngine({ run, dict, hasModel = () => true }) {

    async function detect(img, maxSide) {
      const { width: w, height: h } = img;
      let r = Math.min(1, maxSide / Math.max(w, h));
      if (Math.min(w, h) * r < DET.limitMin) r = Math.min(DET.limitMin / Math.min(w, h), 2400 / Math.max(w, h));
      const rw = Math.max(32, Math.round((w * r) / 32) * 32), rh = Math.max(32, Math.round((h * r) / 32) * 32);
      const input = new Float32Array(3 * rw * rh);
      fillCHW(resize(img, rw, rh), input, 0, rw, rh);
      const out = await run("det", input, [1, 3, rh, rw]);
      return { boxes: dbBoxes(out.data, rw, rh, w, h), map: out.data, mapW: rw, mapH: rh };
    }

    async function classify(crops) {
      const flips = new Array(crops.length).fill(false);
      for (let s = 0; s < crops.length; s += 16) {
        const part = crops.slice(s, s + 16);
        const data = new Float32Array(part.length * 3 * REC_H * CLS_W);
        part.forEach((c, k) => {
          const rw = Math.min(CLS_W, Math.ceil(REC_H * (c.width / c.height)));
          fillCHW(resize(c, Math.max(1, rw), REC_H), data, k * 3 * REC_H * CLS_W, CLS_W, REC_H);
        });
        const out = await run("cls", data, [part.length, 3, REC_H, CLS_W]);
        part.forEach((_, k) => { flips[s + k] = out.data[k * 2 + 1] > out.data[k * 2] && out.data[k * 2 + 1] > CLS_THRESH; });
      }
      return flips;
    }

    /** Read straightened line images with one recogniser. */
    async function recognize(crops, model) {
      const chars = dict(model);
      const order = crops.map((c, i) => ({ i, ratio: c.width / c.height })).sort((a, b) => a.ratio - b.ratio);
      const results = new Array(crops.length);
      let k = 0;
      while (k < order.length) {
        // Batches of up to 6 lines of similar length, within a memory budget.
        let n = 0, maxRatio = REC_MIN_RATIO;
        while (k + n < order.length && n < 6) {
          const r = Math.max(maxRatio, order[k + n].ratio);
          if (n && (n + 1) * Math.trunc(REC_H * r) * REC_H > REC_BATCH_PIXELS) break;
          maxRatio = r; n++;
        }
        const batch = order.slice(k, k + n);
        const W = Math.trunc(REC_H * maxRatio);
        const data = new Float32Array(n * 3 * REC_H * W);
        const used = [];
        batch.forEach((it, j) => {
          const c = crops[it.i];
          const rw = Math.min(W, Math.ceil(REC_H * it.ratio));
          fillCHW(resize(c, Math.max(1, rw), REC_H), data, j * 3 * REC_H * W, W, REC_H);
          used.push(rw / W);
        });
        const out = await run(`rec:${model}`, data, [n, 3, REC_H, W]);
        const [, T, C] = out.dims;
        batch.forEach((it, j) => {
          const dec = ctcDecode(out.data, j, T, C, chars);
          results[it.i] = { ...dec, words: wordSpans(dec, T * used[j]) };
        });
        k += n;
      }
      return results;
    }

    /**
     * Read an image. opts: {maxSide, model ("multi" or a script model),
     * probe: script models to try when the reading is weak, cls}.
     */
    async function read(img, opts = {}) {
      let best = await readOnce(img, opts);
      if (opts.retry === false || (opts.maxSide || 1600) <= 1024) return best;
      // Hairline letters and some large lettering only show at a smaller detector
      // scale: a weak reading gets another look at 1280 and then 1024 px, and the one
      // that reads clearly more is kept (as neural.py).
      for (const side of [1280, 1024]) {
        if (!weak(best)) break;
        const again = await readOnce(img, { ...opts, maxSide: side });
        if (quality(again) > 1.2 * quality(best)) best = again;
      }
      return best;
    }

    async function readOnce(img, opts = {}) {
      const t0 = now();
      const timings = {};
      let pad = 0;
      // A single-line strip is padded so the detector sees a normal page shape.
      if (img.height <= 30 || img.width / img.height > 8) {
        const newH = Math.max(Math.trunc(img.width / 8), 30) * 2;
        pad = Math.trunc(Math.abs(newH - img.height) / 2);
        img = padVertical(img, pad);
      }
      const det = await detect(img, opts.maxSide || 1600);
      timings.detect = Math.round(now() - t0);
      const t1 = now();
      let crops = [], quads = [], rotated = [];
      const h0 = img.height - 2 * pad;
      for (const b of det.boxes) {
        // A box found in a padded strip stays inside the strip: the padding holds no
        // text, and a taller cut-out would shrink thin pen strokes away.
        if (pad) b.quad = b.quad.map(([x, y]) => [x, Math.min(Math.max(y, pad), pad + h0 - 1)]);
        let c = warpCrop(img, b.quad);
        if (!c) continue;
        let r90 = false;
        if (c.height / c.width >= 1.5) { c = rotate90ccw(c); r90 = true; }
        crops.push(c); quads.push(b.quad); rotated.push({ r90, r180: false });
      }
      if (crops.length && opts.cls !== false && hasModel("cls")) {
        const flips = await classify(crops);
        // Lines of one photo share its orientation: when most of the text (by
        // length) is upside down, so is the rest; otherwise none is (the
        // classifier sometimes turns a line of an alphabet it does not know).
        for (const vertical of [false, true]) {
          const idx = crops.map((_, i) => i).filter((i) => rotated[i].r90 === vertical);
          const total = idx.reduce((s, i) => s + crops[i].width, 0);
          const flipped = idx.filter((i) => flips[i]).reduce((s, i) => s + crops[i].width, 0);
          idx.forEach((i) => { flips[i] = total > 0 && flipped >= 0.6 * total; });
        }
        flips.forEach((f, i) => { if (f) { crops[i] = rotate180(crops[i]); rotated[i].r180 = true; } });
      }
      timings.crop = Math.round(now() - t1);
      const t2 = now();
      const model = opts.model && hasModel(`rec:${opts.model}`) ? opts.model : "multi";
      const recs = crops.length ? await recognize(crops, model) : [];
      recs.forEach((r) => { if (r) r.model = model; });
      // Lines the multilingual model could not really read (nothing, a few
      // characters for a long line, low confidence) or read in an alphabet
      // that has a model of its own (Greek, ...) are read again with the
      // single-alphabet models, each line also turned around (the orientation
      // classifier misjudges alphabets it was not trained on, Devanagari's top
      // bar for one). The best reading of a line in the model's own script
      // wins, line by line: a Korean sign with an English line keeps both.
      const used = new Set();
      if (!opts.model && opts.probe && opts.probe.length && crops.length) {
        const scriptOf = (r) => (r && r.text.trim() ? detectScript(r.text).script : null);
        let cand = crops.map((_, i) => i).filter((i) => {
          const r = recs[i], n = r ? [...r.text.trim()].length : 0;
          return !r || r.conf < 0.6 || n < 0.35 * expectedChars(crops[i]) || !!SCRIPT_MODEL[scriptOf(r)];
        });
        // Many such lines suggest another alphabet; a few among many good ones, a blurred line.
        const download = cand.length >= Math.max(1, 0.3 * crops.length);
        // On a page read well in Latin letters, a weak line (a logo, a stamp) needs a
        // clearly good reading to be taken as another alphabet.
        const strong = recs.filter((_, i) => !cand.includes(i)).map((r) => scriptOf(r));
        const latinPage = strong.length >= 2 && strong.filter((x) => x === null || x === "Latin").length >= 0.6 * strong.length;
        const bar = latinPage ? 0.85 : 0;
        cand = cand.sort((a, b) => crops[b].width * crops[b].height - crops[a].width * crops[a].height).slice(0, 12);
        const hinted = [...new Set(cand.map((i) => SCRIPT_MODEL[scriptOf(recs[i])]).filter(Boolean))];
        const order = [...hinted.filter((m) => opts.probe.includes(m)), ...opts.probe.filter((m) => !hinted.includes(m))];
        const turned = new Map(cand.map((i) => [i, rotate180(crops[i])]));
        const attempt = async (m) => {
          const r = await recognize([...cand.map((i) => crops[i]), ...cand.map((i) => turned.get(i))], m);
          cand.forEach((i, k) => {
            for (const [res, flip] of [[r[k], false], [r[k + cand.length], true]]) {
              if (!res || !res.text.trim()) continue;
              if (m !== model && (detectScript(res.text).script !== MODEL_SCRIPT[m] || lineQuality(res, crops[i]) < bar)) continue;
              if (lineQuality(res, crops[i]) > lineQuality(recs[i], crops[i]) + 0.1) recs[i] = { ...res, model: m, flip };
            }
          });
          cand = cand.filter((i) => lineQuality(recs[i], crops[i]) < 0.9);  // read well: settled
        };
        if (cand.length) await attempt(model);
        for (const m of order) {
          if (!cand.length) break;
          if (await opts.canUse(m, { download })) await attempt(m);
        }
        recs.forEach((r, i) => {
          if (!r) return;
          if (r.model !== model) used.add(r.model);
          if (r.flip) { crops[i] = turned.get(i); rotated[i].r180 = !rotated[i].r180; }
        });
      }
      const upright = pageOrientation(rotated, crops, img.width, img.height - 2 * pad);
      const level = levelLines(upright, quads.map((q) => q.map(([x, y]) => [x, y - pad])));
      timings.recognize = Math.round(now() - t2);

      const items = [];
      const latin = [null, "Latin"].includes(detectScript(recs.filter((r) => r && r.model === "multi").map((r) => r.text).join(" ")).script);
      recs.forEach((r, i) => {
        if (!r || r.conf < TEXT_SCORE) return;
        const rtl = MODEL_SCRIPT[r.model] === "Arabic";
        if (latin && r.model === "multi") {
          r.text = latinCleanup(r.text);
          r.words = r.words.map((w) => ({ ...w, text: latinCleanup(w.text).trim() })).filter((w) => w.text);
        }
        const raw = r.text.trim();
        if (!raw) return;
        const q = quads[i].map(([x, y]) => [x, y - pad]);
        const xs = q.map((p) => p[0]), ys = q.map((p) => p[1]);
        const box = [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)];
        // Reading order is worked out on the upright page; boxes stay in image coordinates.
        const u = q.map(([x, y]) => level(x, y)), ux = u.map((p) => p[0]), uy = u.map((p) => p[1]);
        const item = { x0: Math.min(...ux), y0: Math.min(...uy), x1: Math.max(...ux), y1: Math.max(...uy),
          text: rtl ? visualToLogical(raw) : raw, score: r.conf, quad: q, box };
        item.words = rtl || !r.words.length ? [{ text: item.text, conf: r.conf, box }]
          : r.words.map((w) => ({ text: w.text, conf: w.conf, box: spanBox(q, w.u0, w.u1, rotated[i]) }));
        items.push(item);
      });
      const out = layoutLines(dropSpecks(items));
      timings.total = Math.round(now() - t0);
      return { ...out, model: [model, ...used].join("+"), probed: [...used], timings,
        lines: recs.map((r) => r && { text: r.text, conf: Math.round(r.conf * 1000) / 1000, model: r.model }), boxes: det.boxes.length, det, rotation: upright.angle,
        width: img.width, height: img.height - 2 * pad, pad };
    }

    return { read, detect, recognize };
  }

  const letterCount = (t) => [...t].filter((c) => /[\p{L}\p{N}]/u.test(c)).length;
  /** Letters read, each counted by the reader's confidence in its line. */
  const quality = (res) => res.items.reduce((s, it) => s + it.score * letterCount(it.text), 0);
  /** Nothing read, read unsure, or a "line" as big as the picture (the detector lost the letters). */
  function weak(res) {
    if (!res.items.length) return true;
    const letters = res.items.reduce((s, it) => s + letterCount(it.text), 0);
    if (!letters || quality(res) / letters < 0.75) return true;
    const area = (q) => Math.abs(q.reduce((s, p, i) => { const n = q[(i + 1) % q.length]; return s + p[0] * n[1] - n[0] * p[1]; }, 0)) / 2;
    return res.items.some((it) => area(it.quad) > 0.6 * res.width * res.height);
  }

  /** Characters a line of this shape holds, roughly (a letter and its gap are about as wide as the line is high). */
  const expectedChars = (crop) => crop.width / crop.height;

  /**
   * How well a line was read: confidence, lowered when it came out much
   * shorter than its shape suggests (a model that does not know the alphabet
   * often writes nothing, or one confident dot, for a whole line).
   */
  function lineQuality(r, crop) {
    const n = r ? [...r.text.trim()].length : 0;
    return n ? r.conf * Math.min(1, n / Math.max(1, expectedChars(crop))) : 0;
  }

  /**
   * The page's orientation from its lines (by length): upright, upside down,
   * or turned a quarter either way. Returns a function mapping image points to
   * the upright page, with the clockwise angle the photo was turned by.
   */
  function pageOrientation(rotated, crops, W, H) {
    const weight = { 0: 0, 90: 0, 180: 0, 270: 0 };
    rotated.forEach((r, i) => {
      const a = r.r90 ? (r.r180 ? 270 : 90) : (r.r180 ? 180 : 0);
      weight[a] += crops[i].width;
    });
    const angle = Number(Object.entries(weight).sort((a, b) => b[1] - a[1])[0][0]);
    const f = {
      0: (x, y) => [x, y],
      90: (x, y) => [y, W - x],    // text runs top to bottom: turn the page back left
      180: (x, y) => [W - x, H - y],
      270: (x, y) => [H - y, x],   // text runs bottom to top
    }[angle];
    f.angle = angle;
    return f;
  }

  /**
   * The upright map, also turned by the lines' common slant (a page photographed a
   * little askew), so the lines are level when the reading order is worked out: the
   * box around a slanted line would reach into the lines above and below. As _level
   * in ppocr.py.
   */
  function levelLines(f, quads) {
    const angles = [];
    for (const q of quads) {
      const p = q.map(([x, y]) => f(x, y));
      const e1 = [p[1][0] - p[0][0], p[1][1] - p[0][1]], e2 = [p[3][0] - p[0][0], p[3][1] - p[0][1]];
      const n1 = Math.hypot(...e1), n2 = Math.hypot(...e2);
      const [run, length, height] = n1 >= n2 ? [e1, n1, n2] : [e2, n2, n1];
      if (length < 3 * Math.max(height, 1)) continue;
      const deg = Math.atan2(run[1], run[0]) * 180 / Math.PI;
      const a = ((((deg + 90) % 180) + 180) % 180) - 90;
      if (Math.abs(a) <= 30) angles.push([a, length]);
    }
    if (!angles.length) return f;
    angles.sort((a, b) => a[0] - b[0]);
    const total = angles.reduce((t, [, w]) => t + w, 0);
    let cum = 0, slant = angles[angles.length - 1][0];
    for (const [a, w] of angles) { cum += w; if (cum >= total / 2) { slant = a; break; } }
    if (Math.abs(slant) < 1) return f;
    const c = Math.cos(-slant * Math.PI / 180), s = Math.sin(-slant * Math.PI / 180);
    const g = (x, y) => { const [u, v] = f(x, y); return [u * c - v * s, u * s + v * c]; };
    g.angle = f.angle;
    return g;
  }

  /** Box of the part u0..u1 of a line, in image coordinates. */
  function spanBox(q, u0, u1, rot) {
    const [p0, p1, p2, p3] = q;
    const lerp = (a, b, u) => [a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u];
    if (rot.r180) [u0, u1] = [1 - u1, 1 - u0];
    // Along the top and bottom edges, or down the sides for a vertical line.
    const [ea, eb, ec, ed] = rot.r90 ? [p0, p3, p1, p2] : [p0, p1, p3, p2];
    const pts = [lerp(ea, eb, u0), lerp(ea, eb, u1), lerp(ec, ed, u0), lerp(ec, ed, u1)];
    const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);
    return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)];
  }

  /* ----------------------------------------------------------- layout */
  // Port of litera/core/neural.py: _columns, _rows, layout_lines.
  function columns(items, typicalH, depth = 0) {
    if (items.length < 6 || depth > 12) return [items];
    const x0 = Math.min(...items.map((it) => it.x0)), x1 = Math.max(...items.map((it) => it.x1));
    const width = x1 - x0;
    const gaps = (lo, hi, minGap) => {
      const spans = items.map((it) => [it[lo], it[hi]]).sort((a, b) => a[0] - b[0] || a[1] - b[1]);
      const out = [];
      let reach = spans[0][1];
      for (const [l, h] of spans.slice(1)) {
        if (l - reach >= minGap) out.push([reach, l]);
        reach = Math.max(reach, h);
      }
      return out;
    };
    const columnLike = (side) => {
      if (!side.length) return false;
      const rows = new Set(side.map((it) => Math.round((it.y0 + it.y1) / 2 / typicalH))).size;
      return rows >= 3 && Math.max(...side.map((it) => it.x1)) - Math.min(...side.map((it) => it.x0)) >= 0.2 * width;
    };
    for (const [a, b] of gaps("x0", "x1", 1.5 * typicalH).sort((g, h) => (g[0] - g[1]) - (h[0] - h[1]))) {
      const cut = (a + b) / 2;
      const left = items.filter((it) => it.x1 <= cut), right = items.filter((it) => it.x0 >= cut);
      if (columnLike(left) && columnLike(right)) {
        return columns(left, typicalH, depth + 1).concat(columns(right, typicalH, depth + 1));
      }
    }
    const cuts = gaps("y0", "y1", typicalH).map(([a, b]) => (a + b) / 2);
    if (!cuts.length) return [items];
    const bands = cuts.map(() => []).concat([[]]);
    for (const it of items) bands[cuts.filter((c) => it.y0 >= c).length].push(it);
    return bands.filter((b) => b.length).flatMap((b) => columns(b, typicalH, depth + 1));
  }

  function rows(items) {
    const sorted = items.slice().sort((a, b) => (a.y0 + a.y1) / 2 - (b.y0 + b.y1) / 2 || a.x0 - b.x0);
    const out = [];
    for (const it of sorted) {
      const cy = (it.y0 + it.y1) / 2, h = it.y1 - it.y0;
      if (out.length) {
        const row = out[out.length - 1];
        const top = Math.min(...row.map((r) => r.y0)), bottom = Math.max(...row.map((r) => r.y1));
        if (top + 0.15 * h <= cy && cy <= bottom - 0.15 * h) { row.push(it); continue; }
        // ... or it carries the row on to the left or right, next to its end word and
        // level with it: a handwritten line climbing or falling, cut in two pieces
        // (the next line of a page is a line height lower). As neural.py.
        const left = Math.min(...row.map((r) => r.x0)), right = Math.max(...row.map((r) => r.x1));
        let end = null, gap = 0;
        if (it.x0 >= right - 0.2 * h) { end = row.reduce((a, b) => (b.x1 > a.x1 ? b : a)); gap = it.x0 - end.x1; }
        else if (it.x1 <= left + 0.2 * h) { end = row.reduce((a, b) => (b.x0 < a.x0 ? b : a)); gap = end.x0 - it.x1; }
        if (end && gap <= 1.5 * h && Math.abs(cy - (end.y0 + end.y1) / 2) <= 0.35 * Math.max(h, end.y1 - end.y0)) { row.push(it); continue; }
      }
      out.push([it]);
    }
    return out;
  }

  function lineHeight(q) {
    const d = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
    return Math.min(d(q[0], q[3]), d(q[1], q[2]), d(q[0], q[1]), d(q[2], q[3]));
  }

  /**
   * Lines of one or two characters that are small next to the page's text, or
   * unsure: the edge of a sign's border, a pole, a scratch read as "-J" or "TF".
   * A page of nothing else keeps them. As _drop_specks in ppocr.py.
   */
  function dropSpecks(items) {
    const chars = (it) => [...it.text].filter((c) => /[\p{L}\p{N}]/u.test(c)).length;
    const heights = items.filter((it) => chars(it) >= 3).map((it) => lineHeight(it.quad));
    if (!heights.length) return items;
    const typical = median(heights);
    return items.filter((it) => chars(it) >= 3 || (it.score >= 0.8 && lineHeight(it.quad) >= 0.6 * typical));
  }

  function median(values) {
    const s = values.slice().sort((a, b) => a - b), m = s.length >> 1;
    return s.length ? (s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2) : 1;
  }

  function layoutLines(items) {
    const typicalH = median(items.map((it) => it.y1 - it.y0)) || 1;
    const seq = [];
    for (const block of columns(items, typicalH)) { seq.push(...rows(block)); seq.push(null); }
    const words = [], lines = [];
    let prevBottom = null, paragraph = 1, n = 0;
    for (const row of seq) {
      if (row === null) { prevBottom = -Infinity; continue; }
      n++;
      row.sort((a, b) => a.x0 - b.x0);
      const top = Math.min(...row.map((it) => it.y0));
      if (prevBottom !== null && (prevBottom === -Infinity || top - prevBottom > 1.2 * typicalH)) {
        paragraph++;
        lines.push("");
      }
      prevBottom = Math.max(...row.map((it) => it.y1));
      const id = `n.${paragraph}.${n}`;
      for (const it of row) {
        for (const w of it.words) {
          const [x0, y0, x1, y1] = w.box;
          words.push({ text: w.text, conf: Math.round(w.conf * 1000) / 10, x: Math.round(x0), y: Math.round(y0),
            w: Math.max(1, Math.round(x1 - x0)), h: Math.max(1, Math.round(y1 - y0)), line_id: id });
        }
      }
      lines.push(row.map((it) => it.text).join(" "));
    }
    const conf = items.length ? items.reduce((s, it) => s + it.score, 0) / items.length : 0;
    return { text: lines.join("\n").trim(), words, items, conf: Math.round(conf * 1000) / 10 };
  }

  /* --------------------------------------------------- writing system */
  // Port of litera/core/scripts.py.
  const RANGES = [
    [0x41, 0x5A, "Latin"], [0x61, 0x7A, "Latin"], [0xC0, 0x24F, "Latin"], [0x370, 0x3FF, "Greek"],
    [0x400, 0x52F, "Cyrillic"], [0x530, 0x58F, "Armenian"], [0x590, 0x5FF, "Hebrew"], [0x600, 0x6FF, "Arabic"],
    [0x700, 0x74F, "Syriac"], [0x750, 0x77F, "Arabic"], [0x780, 0x7BF, "Thaana"], [0x8A0, 0x8FF, "Arabic"],
    [0x900, 0x97F, "Devanagari"], [0x980, 0x9FF, "Bengali"], [0xA00, 0xA7F, "Gurmukhi"], [0xA80, 0xAFF, "Gujarati"],
    [0xB00, 0xB7F, "Oriya"], [0xB80, 0xBFF, "Tamil"], [0xC00, 0xC7F, "Telugu"], [0xC80, 0xCFF, "Kannada"],
    [0xD00, 0xD7F, "Malayalam"], [0xD80, 0xDFF, "Sinhala"], [0xE00, 0xE7F, "Thai"], [0xE80, 0xEFF, "Lao"],
    [0xF00, 0xFFF, "Tibetan"], [0x1000, 0x109F, "Myanmar"], [0x10A0, 0x10FF, "Georgian"], [0x1100, 0x11FF, "Hangul"],
    [0x1200, 0x139F, "Ethiopic"], [0x13A0, 0x13FF, "Cherokee"], [0x1400, 0x167F, "Canadian_Aboriginal"],
    [0x1780, 0x17FF, "Khmer"], [0x1800, 0x18AF, "Mongolian"], [0x1C90, 0x1CBF, "Georgian"], [0x1E00, 0x1EFF, "Latin"],
    [0x1F00, 0x1FFF, "Greek"], [0x2C60, 0x2C7F, "Latin"], [0x2DE0, 0x2DFF, "Cyrillic"], [0x3040, 0x309F, "Hiragana"],
    [0x30A0, 0x30FF, "Katakana"], [0x3130, 0x318F, "Hangul"], [0x31F0, 0x31FF, "Katakana"], [0x3400, 0x4DBF, "Han"],
    [0x4E00, 0x9FFF, "Han"], [0xA640, 0xA69F, "Cyrillic"], [0xA720, 0xA7FF, "Latin"], [0xAC00, 0xD7AF, "Hangul"],
    [0xF900, 0xFAFF, "Han"], [0xFB1D, 0xFB4F, "Hebrew"], [0xFB50, 0xFDFF, "Arabic"], [0xFE70, 0xFEFF, "Arabic"],
    [0xFF21, 0xFF5A, "Latin"], [0xFF66, 0xFF9F, "Katakana"], [0x20000, 0x2FA1F, "Han"],
  ];
  const LETTER = /\p{L}/u;
  const SYLLABIC = new Set(["Han", "Hangul", "Hiragana", "Katakana"]);

  function charScript(ch) {
    const cp = ch.codePointAt(0);
    let lo = 0, hi = RANGES.length - 1;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1, r = RANGES[mid];
      if (cp < r[0]) hi = mid - 1; else if (cp > r[1]) lo = mid + 1; else return r[2];
    }
    return null;
  }

  /** {script, share, others}: the main writing system of a text (Japanese = kana with Han). */
  function detectScript(text) {
    // A Chinese character or a Hangul block stands for a syllable: it counts as
    // three letters, so a Korean sign with an English line is named Korean.
    const counts = {};
    for (const ch of text) {
      if (!LETTER.test(ch)) continue;
      const s = charScript(ch);
      if (s) counts[s] = (counts[s] || 0) + (SYLLABIC.has(s) ? 3 : 1);
    }
    const kana = (counts.Hiragana || 0) + (counts.Katakana || 0);
    delete counts.Hiragana; delete counts.Katakana;
    if (kana) { counts.Japanese = (counts.Japanese || 0) + kana + (counts.Han || 0); delete counts.Han; }
    const total = Object.values(counts).reduce((a, b) => a + b, 0);
    if (!total) return { script: null, share: 0, others: [] };
    const ranked = Object.entries(counts).sort((a, b) => b[1] - a[1]);
    return { script: ranked[0][0], share: Math.round((ranked[0][1] / total) * 1000) / 1000,
      others: ranked.slice(1).filter(([, c]) => c >= 0.1 * total).map(([s]) => s) };
  }

  // Script each single-alphabet model writes (as neural.py's _MODEL_SCRIPT).
  const MODEL_SCRIPT = { multi: null, cyrillic: "Cyrillic", arabic: "Arabic", korean: "Hangul", th: "Thai",
    el: "Greek", devanagari: "Devanagari", ta: "Tamil", te: "Telugu" };
  const SCRIPT_MODEL = Object.fromEntries(Object.entries(MODEL_SCRIPT).filter(([, s]) => s).map(([m, s]) => [s, m]));

  /* --------------------------------------------------------- language */
  // Port of litera/core/langid.py and pipeline.identify_language; the word
  // lists come from the desktop code (data.json, generated when the site is built).
  const SCRIPT_LANGUAGE = {
    Cyrillic: "rus", Arabic: "ara", Greek: "ell", Hebrew: "heb", Devanagari: "hin", Bengali: "ben", Thai: "tha",
    Georgian: "kat", Armenian: "hye", Han: "chi_sim", Japanese: "jpn", Hangul: "kor", Tamil: "tam", Telugu: "tel",
  };

  let enOnlyCache = null;
  function englishOnly(data) {
    if (!enOnlyCache || enOnlyCache.data !== data) {
      const tur = data.stopwords.tur || new Set();
      enOnlyCache = { data, set: new Set([...(data.stopwords.eng || [])].filter((w) => !tur.has(w))) };
    }
    return enOnlyCache.set;
  }

  function functionWords(text, data) {
    const words = (text.match(/\p{L}+/gu) || []).map((w) => w.toLocaleLowerCase());
    const scores = {};
    if (!words.length) return scores;
    for (const [lang, stop] of Object.entries(data.stopwords)) {
      let hits = 0;
      for (const w of words) if (stop.has(w)) hits++;
      if (hits) scores[lang] = (hits / words.length) * 10;
    }
    return scores;
  }

  function latinScores(text, data) {
    const words = (text.match(/\p{L}+/gu) || []).map((w) => w.toLocaleLowerCase());
    const scores = {};
    if (!words.length) return scores;
    for (const [lang, stop] of Object.entries(data.stopwords)) {
      let hits = 0;
      for (const w of words) if (stop.has(w)) hits++;
      if (hits) scores[lang] = (scores[lang] || 0) + (hits / words.length) * 10;
    }
    for (const [lang, letters] of Object.entries(data.letters)) {
      let n = 0;
      for (const ch of text) if (letters.includes(ch)) n++;
      if (n) scores[lang] = (scores[lang] || 0) + Math.min(n, 10) * 0.4;
    }
    return scores;
  }

  function identifyLanguage(text, script, data) {
    if (!script || script === "Latin") {
      const ranked = Object.entries(latinScores(text, data)).sort((a, b) => b[1] - a[1]);
      if (!ranked.length) return null;
      const [lang, score] = ranked[0];
      if (score >= 1.5) return lang;
      // Two or more letters only Turkish (or Azerbaijani) writes: Turkish.
      return (lang === "tur" || lang === "aze") && score >= 0.8 ? "tur" : null;
    }
    if (script === "Cyrillic") {
      if (/[іїєґІЇЄҐ]/.test(text)) return "ukr";
      if (/[ўЎ]/.test(text)) return "bel";
      if (/[ђћџљњЂЋЏЉЊ]/.test(text)) return "srp";
      if (/[ңәғқөұүһҢӘҒҚӨҰҮҺ]/.test(text)) return "kaz";
      return "rus";
    }
    if (script === "Arabic") {
      if (/[ٹڈڑںےۓ]/.test(text)) return "urd";
      if (/[پچژگ]/.test(text)) return "fas";
      return "ara";
    }
    return SCRIPT_LANGUAGE[script] || null;
  }

  // CJK punctuation the multilingual network sometimes writes inside Latin text.
  const CJK_PUNCT = { "一": "-", "—": "-", "。": ".", "，": ",", "：": ":", "；": ";", "（": "(", "）": ")",
    "！": "!", "？": "?", "「": '"', "」": '"', "、": "," };
  const LONE_CJK = /(?<![぀-ヿ一-鿿])[぀-ヿ一-鿿](?![぀-ヿ一-鿿])/g;
  function latinCleanup(text) {
    return text.replace(/[一—。，：；（）！？「」、]/g, (c) => CJK_PUNCT[c]).replace(LONE_CJK, "").replace(/ {2,}/g, " ");
  }

  /**
   * Writing system and language of a reading, with Latin text polished as
   * the desktop app does: words told apart by the Turkish and English word
   * lists, lost word gaps put back, and Turkish letters restored.
   * lang: the language chosen in the interface, if any. restorer
   * (turkish.js) and words (words.js) are optional (loaded in the background).
   */
  function describe(res, { data, restorer = null, words = null, lang = null } = {}) {
    let { text, words: boxes } = res;
    const sc = detectScript(text);
    if (sc.script && sc.script !== "Latin") {
      return { text, words: boxes, script: sc.script, others: sc.others, language: lang || identifyLanguage(text, sc.script, data) };
    }
    const evidence = words ? words.evidence(text) : null;
    const ranked = Object.entries(latinScores(text, data)).sort((a, b) => b[1] - a[1]);
    const [top, score] = ranked[0] || [null, 0];
    // Turkish: chosen, or two letters only Turkish writes, or Turkish words
    // unless another language has more function words (ü and ö alone say
    // nothing: German and Swedish have them too). As identify_language in pipeline.py.
    const fw = functionWords(text, data);
    // Mostly common Turkish (or English) words, and fewer than two function words of
    // another language: "Yapay zekâ a ve görüntü" is not Czech, "No smoking" not Spanish.
    const [trShare, enShare] = restorer && restorer.wordShares ? restorer.wordShares(words ? words.fixLetters(text) : text, englishOnly(data)) : [0, 0];
    const others = top ? (fw[top] || 0) * (text.match(/\p{L}+/gu) || []).length / 10 : 0;
    let turkish = lang ? lang === "tur"
      : ((top === "tur" || top === "aze") && score >= 0.8) || (trShare >= 0.5 && others <= 2) ||
        (evidence === "tur" && (fw[top] || 0) <= (fw.tur || 0));
    const english = !turkish && enShare >= 0.6 && trShare < 0.2 && (top === "eng" || others < 2);
    // Some Turkish words and nothing that names another language: Turkish read badly
    // (handwriting), which the letter restorer and speller then help.
    if (!turkish && !english && !lang && trShare >= 0.15 && trShare > enShare && others < 2) turkish = true;
    // Function words and letters name the language; the word lists decide when they cannot.
    const language = lang || (turkish ? "tur" : english ? "eng" : score >= 1.5 ? top : evidence);
    const split = ["tur", "eng"].includes(language) ? language : null;
    const polish = (t) => {
      if (turkish && words) t = words.fixLetters(t);
      if (split && words) t = words.splitText(t, split);
      if (turkish && restorer) t = restorer.restore(t);
      return t;
    };
    if (turkish || split) {
      text = polish(text);
      boxes = boxes.map((w) => ({ ...w, text: polish(w.text) }));
    }
    return { text, words: boxes, script: sc.script, others: sc.others, language };
  }

  return {
    createEngine, describe, detectScript, identifyLanguage, latinScores, latinCleanup, layoutLines, visualToLogical,
    MODEL_SCRIPT, SCRIPT_MODEL, SCRIPT_LANGUAGE,
    _test: { resize, convexHull, minAreaRect, miniBox, homography, warpCrop, dbBoxes, ctcDecode, wordSpans,
      columns, rows, rotate90ccw, rotate180 },
  };
});
