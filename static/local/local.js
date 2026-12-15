/*
 * Litera on the phone: the interface's /api requests answered in the browser.
 *
 * The phone app is the desktop interface (static/app.js) served as a static
 * site with data-mode="local". This file loads the models (cached on the
 * phone after the first visit, so reading works offline), runs the engine
 * (engine.js) with ONNX Runtime Web, and answers the interface's requests
 * (/api/ocr, /api/live, /api/languages, ...) in the same format as the
 * desktop server, so the interface works unchanged. Images never leave the
 * phone.
 */
(function () {
  "use strict";
  if (document.documentElement.dataset.mode !== "local") return;

  const base = new URL(".", document.baseURI);
  const asset = (p) => new URL(p, base).href;
  const tr = () => {
    let ui = null;
    try { ui = JSON.parse(localStorage.getItem("litera.ui")); } catch { /* not set */ }
    return (ui || navigator.language || "tr").slice(0, 2) === "tr" ? "tr" : "en";
  };
  const MSG = {
    loading: ["Yapay zekâ modelleri indiriliyor… %{p}", "Downloading the AI models… %{p}"],
    loadingScript: ["%{name} modeli indiriliyor…", "Downloading the %{name} model…"],
    ready: ["Telefonda çalışıyor · %{n} dil", "Running on this phone · %{n} languages"],
    failed: ["Modeller yüklenemedi. İnternet bağlantısını kontrol edip sayfayı yenile.",
      "The models could not be loaded. Check the connection and reload the page."],
    desktopOnly: ["Bu özellik bilgisayardaki Litera'da var.", "This is available in Litera on a computer."],
    noPdf: ["Telefonda PDF okunamıyor; sayfanın fotoğrafını ya da ekran görüntüsünü oku.",
      "PDFs cannot be read on the phone; read a photo or screenshot of the page."],
    badImage: ["Bu görüntü açılamadı.", "This image could not be opened."],
  };
  const msg = (key, vars = {}) => {
    let s = MSG[key][tr() === "en" ? 1 : 0];
    for (const [k, v] of Object.entries(vars)) s = s.replace(`%{${k}}`, v);
    return s;
  };
  const statusText = (text, state) => {
    const chip = document.getElementById("engine"), label = document.getElementById("engine-text");
    if (label) label.textContent = text;
    if (chip && state) chip.dataset.state = state;
  };

  /* ------------------------------------------------------------ assets */
  const json = (p) => fetch(asset(p)).then((r) => { if (!r.ok) throw new Error(p); return r.json(); });
  const ready = Promise.all([json("static/local/data.json"), json("static/local/models.json"), json("static/local/site.json")])
    .then(([data, models, site]) => {
      data.stopwords = Object.fromEntries(Object.entries(data.stopwords).map(([k, v]) => [k, new Set(v)]));
      return { data, models, site };
    });

  const MODEL_CACHE = "litera-models";
  /** A model file, from the phone's cache or downloaded once (with progress). */
  async function fetchModel(entry, onBytes) {
    const url = asset(entry.file);
    const cache = "caches" in self ? await caches.open(MODEL_CACHE).catch(() => null) : null;
    const hit = cache && (await cache.match(url));
    if (hit) { onBytes(entry.bytes); return hit.arrayBuffer(); }
    const res = await fetch(url);
    if (!res.ok || !res.body) throw new Error(`${entry.file}: HTTP ${res.status}`);
    const reader = res.body.getReader();
    const parts = [];
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      parts.push(value);
      onBytes(value.length);
    }
    const blob = new Blob(parts);
    if (cache) await cache.put(url, new Response(blob, { headers: { "Content-Type": "application/octet-stream" } })).catch(() => {});
    return blob.arrayBuffer();
  }

  async function isCached(entry) {
    if (!("caches" in self)) return false;
    const cache = await caches.open(MODEL_CACHE).catch(() => null);
    return !!(cache && (await cache.match(asset(entry.file))));
  }

  /** Forget model files of older versions. */
  async function pruneModels(models) {
    if (!("caches" in self)) return;
    const keep = new Set(Object.values(models).map((m) => asset(m.file)));
    const cache = await caches.open(MODEL_CACHE).catch(() => null);
    if (!cache) return;
    for (const req of await cache.keys()) if (!keep.has(req.url)) cache.delete(req);
  }

  /* ------------------------------------------------------ processor cores */
  // The service worker makes the page cross-origin isolated, which lets ONNX
  // Runtime use several cores. On the very first visit the worker starts after
  // the page has loaded: reload once (before any model is fetched) to use it.
  const isolation = (async () => {
    if (self.crossOriginIsolated || !("serviceWorker" in navigator) || location.protocol !== "https:") return;
    if (sessionStorage.getItem("litera.reloaded")) return;
    const reg = await Promise.race([navigator.serviceWorker.ready, new Promise((r) => setTimeout(r, 4000))]);
    if (!reg) return;
    if (!navigator.serviceWorker.controller) {
      await Promise.race([new Promise((r) => navigator.serviceWorker.addEventListener("controllerchange", r, { once: true })),
        new Promise((r) => setTimeout(r, 3000))]);
    }
    if (navigator.serviceWorker.controller) {
      sessionStorage.setItem("litera.reloaded", "1");
      location.reload();
      await new Promise(() => {});  // nothing else starts on this page
    }
  })();

  /* ----------------------------------------------------------- engine */
  const sessions = {};
  const chars = {};
  const loading = {};
  ort.env.wasm.wasmPaths = asset("ort/");
  ort.env.wasm.numThreads = self.crossOriginIsolated ? Math.max(1, Math.min(4, (navigator.hardwareConcurrency || 2) - 1)) : 1;
  ort.env.logLevel = "error";

  const fileOf = (name) => (name === "det" || name === "cls" ? name : `rec-${name.slice(4)}`);

  function load(name, onBytes = () => {}) {
    if (!loading[name]) {
      loading[name] = (async () => {
        const { models } = await ready;
        const entry = models[fileOf(name)];
        if (!entry) throw new Error(`no model ${name}`);
        const [buf, dict] = await Promise.all([
          fetchModel(entry, onBytes),
          entry.chars ? json(entry.chars) : null,
        ]);
        sessions[name] = await ort.InferenceSession.create(buf, { executionProviders: ["wasm"], graphOptimizationLevel: "all" });
        if (dict) chars[name.slice(4)] = dict;
      })();
      loading[name].catch(() => { delete loading[name]; });
    }
    return loading[name];
  }

  async function run(name, data, dims) {
    if (!sessions[name]) await load(name);
    const s = sessions[name];
    const out = await s.run({ [s.inputNames[0]]: new ort.Tensor("float32", data, dims) });
    const t = out[s.outputNames[0]];
    return { data: t.data, dims: t.dims };
  }

  const engine = LiteraEngine.createEngine({
    run, dict: (m) => chars[m], hasModel: (m) => !!sessions[m] || m === "det",
  });

  // The three models every reading needs, fetched as soon as the page opens.
  const CORE = ["det", "cls", "rec:multi"];
  const core = (async () => {
    await isolation;
    const { models, data } = await ready;
    const total = CORE.reduce((s, n) => s + models[fileOf(n)].bytes, 0);
    let got = 0;
    const cachedAll = (await Promise.all(CORE.map((n) => isCached(models[fileOf(n)])))).every(Boolean);
    const progress = (n) => {
      got += n;
      if (!cachedAll) statusText(msg("loading", { p: `${Math.min(100, Math.round((100 * got) / total))}%` }), "busy");
    };
    await Promise.all(CORE.map((n) => load(n, progress)));
    statusText(msg("ready", { n: data.languages.length }), "ok");
    pruneModels(models);
    loadTurkish();
  })();
  core.catch((e) => { console.error(e); statusText(msg("failed"), "bad"); });

  // Turkish and English word lists (restoring ı ş ğ ü ö ç, lost word gaps,
  // naming the language), loaded in the background after the models.
  let restorer = null, words = null, wordsLoading = null;
  function loadTurkish() {
    if (!wordsLoading && "DecompressionStream" in self) {
      const text = (f) => fetch(asset(`static/local/${f}`))
        .then((r) => new Response(r.body.pipeThrough(new DecompressionStream("gzip"))).text());
      const list = (f) => text(f).then((t) => t.split(/\s+/).filter(Boolean));
      wordsLoading = Promise.all([list("tr_words.dat"), list("en_words.dat"), text("tr_freq.dat").catch(() => null)])
        .then(([tur, eng, frequency]) => {
          restorer = LiteraTurkish.createRestorer(tur, { frequency });
          words = LiteraWords.createWordTools({ eng }, restorer);
        })
        .catch(() => { wordsLoading = null; });
    }
    return wordsLoading || Promise.resolve();
  }

  /** Can a script model be used now: loaded, cached, or downloadable? */
  async function canUse(model, { download = true } = {}) {
    const name = `rec:${model}`;
    if (sessions[name]) return true;
    const { models, data } = await ready;
    const entry = models[fileOf(name)];
    if (!entry) return false;
    if (!(await isCached(entry)) && (!download || !navigator.onLine)) return false;
    const label = (data.scripts[LiteraEngine.MODEL_SCRIPT[model]] || [model, model])[tr() === "en" ? 0 : 1];
    statusText(msg("loadingScript", { name: label }), "busy");
    try { await load(name); } catch { return false; } finally { statusText(msg("ready", { n: data.languages.length }), "ok"); }
    return true;
  }

  /* ----------------------------------------------------------- images */
  async function decode(blob) {
    let bmp;
    try {
      bmp = await createImageBitmap(blob, { imageOrientation: "from-image" });
    } catch {
      bmp = await new Promise((resolve, reject) => {
        const img = new Image();
        img.onload = () => resolve(img);
        img.onerror = () => reject(new Error("decode"));
        img.src = URL.createObjectURL(blob);
      });
    }
    const w = bmp.width, h = bmp.height;
    const c = document.createElement("canvas");
    c.width = w; c.height = h;
    const ctx = c.getContext("2d", { willReadFrequently: true });
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, w, h);
    ctx.drawImage(bmp, 0, 0);
    if (bmp.close) bmp.close();
    return { image: ctx.getImageData(0, 0, w, h), canvas: c };
  }

  /** The detector's probability map as a picture (warm colours = text). */
  function heatmap(det) {
    const { map, mapW: w, mapH: h } = det;
    const c = document.createElement("canvas");
    c.width = w; c.height = h;
    const ctx = c.getContext("2d");
    const img = ctx.createImageData(w, h);
    for (let i = 0; i < w * h; i++) {
      const v = Math.max(0, Math.min(1, map[i]));
      img.data[i * 4] = 20 + 235 * v;
      img.data[i * 4 + 1] = 28 + 160 * v * v;
      img.data[i * 4 + 2] = 56 * (1 - v);
      img.data[i * 4 + 3] = 255;
    }
    ctx.putImageData(img, 0, 0);
    return shrink(c, 720);
  }

  function linesPicture(canvas, res) {
    const s = Math.min(1, 900 / Math.max(canvas.width, canvas.height));
    const c = document.createElement("canvas");
    c.width = Math.round(canvas.width * s); c.height = Math.round(canvas.height * s);
    const ctx = c.getContext("2d");
    ctx.drawImage(canvas, 0, 0, c.width, c.height);
    ctx.lineWidth = Math.max(1.5, c.width / 400);
    for (const it of res.items) {
      ctx.strokeStyle = it.score >= 0.8 ? "#1aa36f" : "#e0a100";
      ctx.beginPath();
      it.quad.forEach(([x, y], i) => (i ? ctx.lineTo(x * s, y * s) : ctx.moveTo(x * s, y * s)));
      ctx.closePath();
      ctx.stroke();
    }
    return c.toDataURL("image/jpeg", 0.85);
  }

  function shrink(canvas, side) {
    const s = Math.min(1, side / Math.max(canvas.width, canvas.height));
    if (s === 1) return canvas.toDataURL("image/jpeg", 0.85);
    const c = document.createElement("canvas");
    c.width = Math.round(canvas.width * s); c.height = Math.round(canvas.height * s);
    c.getContext("2d").drawImage(canvas, 0, 0, c.width, c.height);
    return c.toDataURL("image/jpeg", 0.85);
  }

  /* --------------------------------------------------------- readings */
  let viewUrl = null;

  async function readImage(blob, form, live) {
    const { data } = await ready;
    await core;
    const lang = String(form.get("lang") || "auto");
    const explicit = lang !== "auto" ? data.languages.find((l) => l.code === lang) : null;
    const hint = form.get("script");
    const model = explicit ? explicit.model : hint && LiteraEngine.SCRIPT_MODEL[hint] ? LiteraEngine.SCRIPT_MODEL[hint] : null;
    if (model && model !== "multi") await canUse(model);
    const { image, canvas } = await decode(blob);
    const saveData = !!(navigator.connection && navigator.connection.saveData);
    const res = await engine.read(image, {
      maxSide: live ? 1024 : 1600, model,
      // Most common first; models not on the phone yet are fetched only for full reads.
      probe: ["cyrillic", "arabic", "korean", "th", "el", "devanagari", "ta", "te"],
      canUse: (m, o = {}) => canUse(m, { download: !live && !saveData && o.download !== false }),
    });
    if (!restorer && !live) await loadTurkish();
    const d = LiteraEngine.describe(res, { data, restorer, words, lang: explicit ? explicit.code : null });
    const name = (code) => {
      const n = data.names[code];
      return n ? { tr: n[1], en: n[0] } : code ? { tr: code, en: code } : {};
    };
    const scriptName = (s) => (s ? { tr: (data.scripts[s] || [s, s])[1], en: (data.scripts[s] || [s, s])[0] } : {});
    const info = {
      text: d.text, script: d.script, script_name: scriptName(d.script), other_scripts: d.others,
      language: d.language || "", language_name: name(d.language), auto_language: !explicit,
      mean_confidence: res.conf, word_count: d.words.length, words: d.words,
      image_size: { width: res.width, height: res.height },
    };
    if (live) return { ...info, engine: "neural", timings_ms: { total: res.timings.total } };

    if (viewUrl) URL.revokeObjectURL(viewUrl);
    viewUrl = URL.createObjectURL(blob);
    const steps = [
      { key: "detect", ms: res.timings.detect, params: { boxes: res.boxes }, image: heatmap(res.det) },
      { key: "lines", ms: res.timings.crop + res.timings.recognize,
        params: { lines: res.items.length, model: res.model }, image: linesPicture(canvas, res) },
    ];
    const page = {
      ...info, engine: "neural", model: `neural/${res.model}`, variant: "color", candidates: [],
      timings_ms: res.timings, preprocess: { rotation: res.rotation }, view_image: viewUrl, steps, page: 1,
    };
    const { words: _boxes, image_size: _size, ...top } = info;  // page-level fields only
    return { ...top, page_count: 1, timings_ms: { total: res.timings.total }, pages: [page] };
  }

  /* ------------------------------------------------- the /api requests */
  const respond = (body, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
  const error = (key, status) => respond({ error: { tr: MSG[key][0], en: MSG[key][1] } }, status);

  async function handle(route, init) {
    const { data, site } = await ready;
    if (route === "languages") return respond({ auto: "auto", popular: data.popular, items: data.languages, count: data.languages.length });
    if (route === "health") return respond({ status: "ok", local: true });
    if (route === "samples") return fetch(asset("samples/index.json"));
    if (route === "network") return respond({ local: true, lan: false, url: site.url, qr: asset("static/local/qr.png"), managed: false });
    if (route === "ocr" || route === "live") {
      const form = init && init.body instanceof FormData ? init.body : null;
      const file = form && (form.get("file") || form.get("image"));
      if (!file || typeof file === "string") return respond({ error: { tr: "Dosya yok.", en: "No file." } }, 400);
      if (file.type === "application/pdf" || /\.pdf$/i.test(file.name || "")) return error("noPdf", 415);
      try {
        return respond(await readImage(file, form, route === "live"));
      } catch (e) {
        console.error(e);
        return e && e.message === "decode" ? error("badImage", 415) : respond({ error: { tr: String(e.message || e), en: String(e.message || e) } }, 500);
      }
    }
    if (route.startsWith("session/")) return new Response(null, { status: 204 });
    return error("desktopOnly", 501);
  }

  const realFetch = window.fetch.bind(window);
  window.fetch = (input, init) => {
    const url = new URL(typeof input === "string" ? input : input.url, location.href);
    const at = url.pathname.indexOf("/api/");
    if (url.origin !== location.origin || at < 0) return realFetch(input, init);
    return handle(url.pathname.slice(at + 5), init);
  };
  const realBeacon = navigator.sendBeacon ? navigator.sendBeacon.bind(navigator) : null;
  navigator.sendBeacon = (url, body) => (String(url).includes("/api/") ? true : realBeacon ? realBeacon(url, body) : false);

  window.LiteraLocal = { ready, core, canUse, engine };
})();
