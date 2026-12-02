/* Litera interface. Plain JavaScript, no build step. */
(() => {
  "use strict";

  /* ------------------------------------------------------------------ i18n */
  const STRINGS = {
    tr: {
      language: "Dil", langAuto: "Dili otomatik algıla", popular: "Sık kullanılanlar", allLanguages: "Tüm diller",
      scripts: "Yazı sistemleri (o alfabedeki tüm diller)",
      settings: "Ayarlar", layout: "Sayfa düzeni", psm3: "Otomatik", psm4: "Sütunlu metin", psm6: "Tek metin bloğu",
      psm7: "Tek satır", psm11: "Dağınık yazı (tabela, etiket)",
      enhance: "Görüntüyü iyileştir", enhanceHint: "Gölge, ışık, eğiklik ve gürültü düzeltilir. Farkı görmek için kapatıp deneyin.",
      docDetect: "Belgeyi algıla", docDetectHint: "Açılı çekilmiş kâğıdı kenarlarından bulup düzleştirir.",
      uiLanguage: "Arayüz dili", history: "Geçmiş", clear: "Temizle",
      historyEmpty: "Okuduğun metinler burada listelenir. Görseller kaydedilmez.",
      engineChecking: "Motor kontrol ediliyor", engineReady: "{n} dil hazır", engineMissing: "OCR motoru bulunamadı",
      engineOffline: "Sunucuya ulaşılamıyor",
      dropTitle: "Görsel ya da PDF bırak",
      dropText: "Fotoğraf, ekran görüntüsü, taranmış belge. <kbd>Ctrl</kbd> + <kbd>V</kbd> ile panodan da yapıştırabilirsin.",
      openFile: "Dosya aç", takePhoto: "Fotoğraf çek", formats: "JPG, PNG, WEBP, HEIC, TIFF, BMP ve 50 sayfaya kadar PDF",
      working: "Görüntü iyileştiriliyor ve okunuyor…", workingSlow: "Büyük bir dosya, biraz daha sürüyor…",
      workingPdf: "PDF sayfaları okunuyor…", tryAnother: "Başka bir dosya seç",
      tabText: "Metin", tabImage: "Görsel", tabSteps: "Adımlar", whatWasRead: "Okunan bölgeler",
      prevPage: "Önceki sayfa", nextPage: "Sonraki sayfa", pageOf: "Sayfa {i} / {n}",
      noImageInHistory: "Geçmişteki kayıtlarda yalnızca metin saklanır.",
      confHigh: "Emin", confMid: "Kısmen emin", confLow: "Kontrol et",
      tapWord: "Güven skorunu görmek için bir kelimeye tıkla.",
      wordInfo: "“{w}”: güven %{c}", text: "Metin", joinLines: "Satırları birleştir",
      copy: "Kopyala", copied: "Metin kopyalandı", saveTxt: ".txt kaydet", saved: "Metin kaydedildi",
      share: "Paylaş", newFile: "Yeni dosya", nothingToCopy: "Kopyalanacak metin yok.",
      emptyText: "Bu görselde okunabilir yazı bulunamadı. Yazıya yaklaşıp, odaklanarak ve gölgesiz çekmeyi deneyin; dili elle seçmek de yardımcı olabilir.",
      stepsTitle: "Görüntüye uygulanan işlemler", stepsHint: "Sırasıyla. Büyütmek için tıkla.",
      ready: "Hazır", close: "Kapat",
      sWords: "kelime", sConf: "güven", sTime: "sn", sPages: "sayfa", sAuto: "otomatik",
      errOffline: "Litera sunucusuna bağlanılamadı. Uygulamayı kapatıp Litera.exe ile yeniden açın.",
      errTimeout: "İşlem çok uzun sürdü. Daha küçük bir dosya ya da daha az sayfa deneyin.",
      errNotImage: "Bu dosya bir görsel ya da PDF değil.",
      step_original: ["Orijinal", "Yönü düzeltilmiş, OCR için boyutlandırılmış görüntü."],
      step_document: ["Belge algılama", "Kâğıdın kenarları bulundu, perspektif düzeltildi."],
      step_gray: ["Gri ton", "Renk atıldı."], step_gray_inv: ["Gri ton", "Renk atıldı, koyu zemin tersine çevrildi."],
      step_denoise: ["Gürültü azaltma", "Ölçülen gürültü σ≈{sigma}; non-local means ile temizlendi."],
      step_shadow: ["Gölge ve ışık düzeltme", "Arka plan aydınlatması tahmin edilip bölündü."],
      step_contrast: ["Kontrast (CLAHE)", "Yerel kontrast artırıldı."],
      step_orientation: ["Yön düzeltme", "Metin {rotation}° döndürülerek düz hale getirildi."],
      step_deskew: ["Eğiklik düzeltme", "Satırlar {angle}° döndürülerek yataylandı."],
      step_binary: ["İkili görüntü", "Uyarlamalı + Otsu eşikleme, lekeler temizlendi."],
      liveScan: "Canlı tara", liveScanLong: "Kamerayla canlı tara", trySamples: "Örnekle dene:",
      engine: "OCR motoru", engineAuto: "Otomatik (en iyisini seç)", engineClassic: "Basılı yazı (Tesseract)",
      engineNeural: "El yazısı ve fotoğraf (yapay zekâ)", engineNameNeural: "Yapay zekâ", engineNameClassic: "Tesseract",
      theme: "Tema", themeSystem: "Sistem", themeLight: "Açık", themeDark: "Koyu",
      phoneTitle: "Telefondan kullan", phoneText: "Telefon bu bilgisayarla aynı Wi-Fi ağında olmalı. Açınca Windows izin sorarsa \"İzin ver\"i seç.",
      phoneToggle: "Ağdaki cihazlara aç", phoneToggleHint: "Kapalıyken Litera'ya yalnızca bu bilgisayardan erişilir.",
      phoneScan: "Telefonun kamerasıyla QR kodu okut. Açılan sayfada \"Ana ekrana ekle\" ile uygulama gibi kullanabilirsin.",
      phoneRestarting: "Litera yeniden başlatılıyor…", phoneOffline: "Ağ bağlantısı bulunamadı. Bilgisayarın Wi-Fi'ye bağlı mı?",
      phoneNotHere: "Bu ayar yalnızca Litera'nın çalıştığı bilgisayardan değiştirilebilir.",
      liveText: "Okunan metin", pause: "Duraklat", resume: "Devam", captureDetail: "Dondur ve ayrıntılı oku",
      cameraDevice: "Kamera", cameraStarting: "Kamera açılıyor…", cameraReading: "Okunuyor", cameraLines: "{n} satır · %{c}",
      cameraNothing: "Yazı aranıyor", cameraHint: "Yazıyı çerçevenin içine getir ve sabit tut. Okunan satırlar görüntünün üzerinde işaretlenir.",
      cameraEmpty: "Kamerayı bir yazıya doğrult. Okunan metin burada belirir.",
      cameraDenied: "Kamera izni verilmedi. Pencerenin adres çubuğundaki kamera simgesinden izin verip tekrar dene.",
      cameraMissing: "Bu bilgisayarda kamera bulunamadı.", cameraBusy: "Kamera başka bir uygulama tarafından kullanılıyor.",
      cameraUnsupported: "Bu tarayıcı canlı kamerayı desteklemiyor; telefonun kendi kamerası açılıyor.",
      sEngine: "",
    },
    en: {
      language: "Language", langAuto: "Detect language automatically", popular: "Popular", allLanguages: "All languages",
      scripts: "Writing systems (every language in that script)",
      settings: "Settings", layout: "Page layout", psm3: "Automatic", psm4: "Columns", psm6: "Single block of text",
      psm7: "Single line", psm11: "Sparse text (signs, labels)",
      enhance: "Enhance image", enhanceHint: "Fixes shadows, lighting, skew and noise. Turn it off to see the difference.",
      docDetect: "Detect document", docDetectHint: "Finds the edges of a page shot at an angle and flattens it.",
      uiLanguage: "Interface language", history: "History", clear: "Clear",
      historyEmpty: "Text you read shows up here. Images are not stored.",
      engineChecking: "Checking engine", engineReady: "{n} languages ready", engineMissing: "OCR engine not found",
      engineOffline: "Server unreachable",
      dropTitle: "Drop an image or PDF",
      dropText: "Photos, screenshots, scanned pages. You can also paste with <kbd>Ctrl</kbd> + <kbd>V</kbd>.",
      openFile: "Open file", takePhoto: "Take photo", formats: "JPG, PNG, WEBP, HEIC, TIFF, BMP and PDFs up to 50 pages",
      working: "Enhancing and reading the image…", workingSlow: "Large file, this takes a little longer…",
      workingPdf: "Reading PDF pages…", tryAnother: "Choose another file",
      tabText: "Text", tabImage: "Image", tabSteps: "Steps", whatWasRead: "Recognised regions",
      prevPage: "Previous page", nextPage: "Next page", pageOf: "Page {i} of {n}",
      noImageInHistory: "History keeps the text only.",
      confHigh: "Confident", confMid: "Fairly sure", confLow: "Check this",
      tapWord: "Click a word to see its confidence.",
      wordInfo: "“{w}”: {c}% confidence", text: "Text", joinLines: "Join lines",
      copy: "Copy", copied: "Text copied", saveTxt: "Save .txt", saved: "Text saved",
      share: "Share", newFile: "New file", nothingToCopy: "There is no text to copy.",
      emptyText: "No readable text was found. Move closer, focus and avoid shadows; choosing the language manually can also help.",
      stepsTitle: "What was done to the image", stepsHint: "In order. Click to enlarge.",
      ready: "Ready", close: "Close",
      sWords: "words", sConf: "confidence", sTime: "s", sPages: "pages", sAuto: "auto",
      errOffline: "Could not reach the Litera server. Close the app and open Litera.exe again.",
      errTimeout: "This took too long. Try a smaller file or fewer pages.",
      errNotImage: "This file is not an image or a PDF.",
      step_original: ["Original", "Orientation fixed, resized for OCR."],
      step_document: ["Document detection", "Page edges found, perspective corrected."],
      step_gray: ["Grayscale", "Colour removed."], step_gray_inv: ["Grayscale", "Colour removed, dark background inverted."],
      step_denoise: ["Noise reduction", "Measured noise σ≈{sigma}; cleaned with non-local means."],
      step_shadow: ["Shadow and light correction", "Background illumination estimated and divided out."],
      step_contrast: ["Contrast (CLAHE)", "Local contrast boosted."],
      step_orientation: ["Orientation", "Text rotated {rotation}° to stand upright."],
      step_deskew: ["Skew correction", "Lines rotated {angle}° to be horizontal."],
      step_binary: ["Binary image", "Adaptive + Otsu thresholding, specks removed."],
      liveScan: "Live scan", liveScanLong: "Scan live with the camera", trySamples: "Try a sample:",
      engine: "OCR engine", engineAuto: "Automatic (pick the best)", engineClassic: "Printed text (Tesseract)",
      engineNeural: "Handwriting and photos (AI)", engineNameNeural: "AI", engineNameClassic: "Tesseract",
      theme: "Theme", themeSystem: "System", themeLight: "Light", themeDark: "Dark",
      phoneTitle: "Use from a phone", phoneText: "The phone must be on the same Wi-Fi as this computer. If Windows asks, choose \"Allow\".",
      phoneToggle: "Open to devices on the network", phoneToggleHint: "When off, Litera is reachable from this computer only.",
      phoneScan: "Scan the QR code with the phone's camera. Use \"Add to Home Screen\" to keep it like an app.",
      phoneRestarting: "Restarting Litera…", phoneOffline: "No network connection found. Is this computer on Wi-Fi?",
      phoneNotHere: "This can only be changed on the computer running Litera.",
      liveText: "Recognised text", pause: "Pause", resume: "Resume", captureDetail: "Freeze and read in detail",
      cameraDevice: "Camera", cameraStarting: "Starting camera…", cameraReading: "Reading", cameraLines: "{n} lines · {c}%",
      cameraNothing: "Looking for text", cameraHint: "Bring the text inside the frame and hold still. Recognised lines are marked on the image.",
      cameraEmpty: "Point the camera at some text. It shows up here.",
      cameraDenied: "Camera permission was not granted. Allow it from the camera icon in the address bar and try again.",
      cameraMissing: "No camera was found on this computer.", cameraBusy: "The camera is in use by another app.",
      cameraUnsupported: "This browser cannot show a live camera; opening the phone's own camera instead.",
      sEngine: "",
    },
  };

  const store = {
    get(key, fallback) { try { return JSON.parse(localStorage.getItem(key)) ?? fallback; } catch { return fallback; } },
    set(key, value) { try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* storage full or blocked */ } },
  };

  let ui = store.get("litera.ui", null) || (navigator.language || "tr").slice(0, 2);
  if (!STRINGS[ui]) ui = "en";
  const t = (key, vars = {}) => {
    let s = STRINGS[ui][key] ?? STRINGS.tr[key] ?? key;
    if (typeof s === "string") for (const [k, v] of Object.entries(vars)) s = s.replaceAll(`{${k}}`, v);
    return s;
  };
  const num = (n, digits = 0) => Number(n).toLocaleString(ui === "tr" ? "tr-TR" : "en-US", { maximumFractionDigits: digits });

  function applyStrings() {
    document.documentElement.lang = ui;
    document.querySelectorAll("[data-i18n]").forEach((el) => (el.textContent = t(el.dataset.i18n)));
    document.querySelectorAll("[data-i18n-html]").forEach((el) => (el.innerHTML = t(el.dataset.i18nHtml)));
    document.querySelectorAll("[data-i18n-attr]").forEach((el) => {
      const [attr, key] = el.dataset.i18nAttr.split(":");
      el.setAttribute(attr, t(key));
    });
    document.querySelectorAll("[data-ui-lang]").forEach((b) => b.setAttribute("aria-pressed", b.dataset.uiLang === ui));
  }

  /* ------------------------------------------------------------- elements */
  const $ = (s) => document.querySelector(s);
  const el = {
    lang: $("#opt-lang"), psm: $("#opt-psm"), pre: $("#opt-pre"), doc: $("#opt-doc"), settings: $("#settings"),
    engineSel: $("#opt-engine"),
    engine: $("#engine"), engineText: $("#engine-text"),
    sidebar: $("#sidebar"), history: $("#history"), historyEmpty: $("#history-empty"),
    historyOpen: $("#history-open"), historyClear: $("#history-clear"),
    intake: $("#intake"), drop: $("#drop"), pick: $("#file-pick"), camera: $("#file-camera"),
    working: $("#working"), workingImg: $("#working-img"), workingText: $("#working-text"),
    alert: $("#alert"), alertText: $("#alert-text"), alertBack: $("#alert-back"),
    result: $("#result"), viewerStage: $("#viewer-stage"), viewerImg: $("#viewer-img"), viewerNote: $("#viewer-note"),
    boxes: $("#boxes"), wordInfo: $("#word-info"), pager: $("#pager"), pageLabel: $("#page-label"),
    pagePrev: $("#page-prev"), pageNext: $("#page-next"),
    zoomIn: $("#zoom-in"), zoomOut: $("#zoom-out"), zoomFit: $("#zoom-fit"),
    text: $("#text-out"), reflow: $("#reflow"), copy: $("#copy"), download: $("#download"), share: $("#share"),
    newScan: $("#new-scan"), steps: $("#steps"), stepsPanel: $("#steps-panel"),
    statusMain: $("#status-main"), statusItems: $("#status-items"),
    lightbox: $("#lightbox"), lightboxImg: $("#lightbox-img"), lightboxCap: $("#lightbox-cap"), toast: $("#toast"),
  };

  const state = { file: null, doc: null, page: 0, zoom: 1, rawText: "", reflowed: false, historyId: null };

  /* ---------------------------------------------------------- app lifetime */
  // Litera.exe stops the server when no window is open; reloads are harmless.
  const pageId = Math.random().toString(36).slice(2) + Date.now().toString(36);
  const beacon = (action) => { try { navigator.sendBeacon(`/api/session/${action}/${pageId}`); } catch { /* ignore */ } };
  beacon("open");
  addEventListener("pagehide", () => beacon("close"));
  addEventListener("pageshow", (e) => { if (e.persisted) beacon("open"); });

  /* ------------------------------------------------------------- helpers */
  function show(section) {
    for (const s of [el.intake, el.working, el.alert, el.result]) s.hidden = s !== section;
    if (section === el.alert) el.intake.hidden = true;
  }

  let toastTimer;
  function toast(msg) {
    el.toast.textContent = msg;
    el.toast.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => (el.toast.hidden = true), 2000);
  }

  function setStatus(main, items = []) {
    el.statusMain.textContent = main;
    el.statusItems.replaceChildren(...items.map(([value, label]) => {
      const s = document.createElement("span");
      const b = document.createElement("b");
      b.textContent = value;
      s.append(b, " " + label);
      return s;
    }));
  }

  /* ------------------------------------------------------------ languages */
  let languageData = null;
  async function loadLanguages() {
    try {
      const res = await fetch("/api/languages", { cache: "no-store" });
      languageData = await res.json();
      renderLanguages();
      el.engine.dataset.state = languageData.count ? "ok" : "bad";
      el.engineText.textContent = languageData.count ? t("engineReady", { n: languageData.count }) : t("engineMissing");
    } catch {
      el.engine.dataset.state = "bad";
      el.engineText.textContent = t("engineOffline");
    }
  }

  function renderLanguages() {
    if (!languageData) return;
    const selected = el.lang.value || store.get("litera.lang", "auto");
    const name = (item) => item[ui] || item.en;
    const byCode = Object.fromEntries(languageData.items.map((i) => [i.code, i]));
    const label = (code) => code.split("+").map((c) => (byCode[c] ? name(byCode[c]) : c)).join(" + ");
    const opt = (value, text) => Object.assign(document.createElement("option"), { value, textContent: text });
    const group = (title, options) => {
      const g = document.createElement("optgroup");
      g.label = title;
      g.append(...options);
      return g;
    };
    const coll = new Intl.Collator(ui);
    const langs = languageData.items.filter((i) => i.kind === "language").sort((a, b) => coll.compare(name(a), name(b)));
    const scripts = languageData.items.filter((i) => i.kind === "script").sort((a, b) => coll.compare(name(a), name(b)));
    el.lang.replaceChildren(
      opt("auto", t("langAuto")),
      group(t("popular"), languageData.popular.map((c) => opt(c, label(c)))),
      group(t("allLanguages"), langs.map((i) => opt(i.code, name(i)))),
      ...(scripts.length ? [group(t("scripts"), scripts.map((i) => opt(i.code, name(i))))] : []),
    );
    el.lang.value = [...el.lang.options].some((o) => o.value === selected) ? selected : "auto";
  }

  /* -------------------------------------------------------------- upload */
  async function prepareImage(file) {
    // Phone photos are often 5-15 MB; shrink before upload (EXIF orientation is applied by the browser).
    if (file.type === "application/pdf" || !file.type.startsWith("image/") || /hei[cf]/i.test(file.type)) return file;
    try {
      const bmp = await createImageBitmap(file, { imageOrientation: "from-image" });
      const scale = Math.min(1, 2400 / Math.max(bmp.width, bmp.height));
      if (scale === 1 && file.size < 4e6) { bmp.close?.(); return file; }
      const c = document.createElement("canvas");
      c.width = Math.round(bmp.width * scale);
      c.height = Math.round(bmp.height * scale);
      const ctx = c.getContext("2d");
      ctx.fillStyle = "#fff";
      ctx.fillRect(0, 0, c.width, c.height);
      ctx.drawImage(bmp, 0, 0, c.width, c.height);
      bmp.close?.();
      return (await new Promise((r) => c.toBlob(r, "image/jpeg", 0.92))) || file;
    } catch {
      return file;
    }
  }

  async function thumbnail(file) {
    try {
      const bmp = await createImageBitmap(file, { imageOrientation: "from-image" });
      const s = 80 / Math.min(bmp.width, bmp.height);
      const c = document.createElement("canvas");
      c.width = c.height = 80;
      const ctx = c.getContext("2d");
      ctx.drawImage(bmp, (80 - bmp.width * s) / 2, (80 - bmp.height * s) / 2, bmp.width * s, bmp.height * s);
      bmp.close?.();
      return c.toDataURL("image/jpeg", 0.7);
    } catch {
      return "";
    }
  }

  const isPdf = (f) => f.type === "application/pdf" || /\.pdf$/i.test(f.name || "");

  async function read(file) {
    if (!file) return;
    const looksOk = isPdf(file) || file.type.startsWith("image/") || /\.(heic|heif|tiff?|bmp|webp)$/i.test(file.name || "");
    if (!looksOk) return fail(t("errNotImage"));

    state.file = file;
    el.workingImg.src = isPdf(file) ? "/static/icons/icon-512.png" : URL.createObjectURL(file);
    el.workingText.textContent = isPdf(file) ? t("workingPdf") : t("working");
    show(el.working);
    setStatus(t("working"));

    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), isPdf(file) ? 600_000 : 120_000);
    const slow = setTimeout(() => { if (!isPdf(file)) el.workingText.textContent = t("workingSlow"); }, 7000);
    try {
      const body = new FormData();
      body.append("file", await prepareImage(file), file.name || "image.jpg");
      body.append("lang", el.lang.value);
      body.append("psm", el.psm.value);
      body.append("preprocess", el.pre.checked);
      body.append("detect_document", el.doc.checked);
      body.append("engine", el.engineSel.value);
      const res = await fetch("/api/ocr", { method: "POST", body, signal: ctrl.signal });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.error ? data.error[ui] || data.error.en : `HTTP ${res.status}`);
      state.historyId = await remember(file, data);
      render(data);
    } catch (err) {
      fail(err.name === "AbortError" ? t("errTimeout") : err instanceof TypeError ? t("errOffline") : err.message);
    } finally {
      clearTimeout(timer);
      clearTimeout(slow);
    }
  }

  function fail(message) {
    el.alertText.textContent = message;
    show(el.alert);
    setStatus(t("ready"));
  }

  /* -------------------------------------------------------------- result */
  function render(doc, { fromHistory = false } = {}) {
    state.doc = doc;
    state.page = 0;
    state.rawText = doc.text || "";
    state.reflowed = false;
    el.reflow.setAttribute("aria-pressed", "false");
    el.text.value = state.rawText;
    el.text.placeholder = t("emptyText");

    const hasImages = !fromHistory && doc.pages && doc.pages[0] && doc.pages[0].view_image;
    el.viewerStage.hidden = !hasImages;
    el.viewerNote.hidden = !!hasImages;
    el.stepsPanel.hidden = !hasImages || !(doc.pages[0].steps || []).length;
    if (hasImages) {
      renderPage();
      renderSteps(doc.pages[0].steps || []);
    }
    el.pager.hidden = !(doc.page_count > 1 && hasImages);

    const langName = doc.language_name ? doc.language_name[ui] || doc.language_name.en : "";
    const items = [
      [num(doc.word_count), t("sWords")],
      [doc.word_count ? (ui === "tr" ? `%${num(doc.mean_confidence)}` : `${num(doc.mean_confidence)}%`) : "–", t("sConf")],
      [langName + (doc.auto_language ? ` (${t("sAuto")})` : ""), ""],
    ];
    if (doc.page_count > 1) items.unshift([num(doc.page_count), t("sPages")]);
    const engineUsed = doc.pages && doc.pages[0] && doc.pages[0].engine;
    if (engineUsed) items.push([engineUsed === "neural" ? t("engineNameNeural") : t("engineNameClassic"), ""]);
    if (doc.timings_ms) items.push([num(doc.timings_ms.total / 1000, 1), t("sTime")]);
    setStatus(fromHistory ? new Date(doc.at).toLocaleString(ui) : (doc.word_count ? t("ready") : t("emptyText").split(".")[0] + "."), items);

    selectTab("text");
    show(el.result);
    renderHistory();
  }

  function renderPage() {
    const page = state.doc.pages[state.page];
    el.viewerImg.src = page.view_image;
    el.viewerImg.alt = t("whatWasRead");
    const { width: W, height: H } = page.image_size;
    el.boxes.replaceChildren(...page.words.map((w, i) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "box";
      b.dataset.level = w.conf >= 80 ? "hi" : w.conf >= 55 ? "mid" : "lo";
      b.dataset.index = i;
      Object.assign(b.style, {
        left: `${(w.x / W) * 100}%`, top: `${(w.y / H) * 100}%`,
        width: `${(w.w / W) * 100}%`, height: `${(w.h / H) * 100}%`,
      });
      b.setAttribute("aria-label", `${w.text} ${Math.round(w.conf)}%`);
      b.setAttribute("aria-pressed", "false");
      return b;
    }));
    el.pageLabel.textContent = t("pageOf", { i: state.page + 1, n: state.doc.page_count });
    el.pagePrev.disabled = state.page === 0;
    el.pageNext.disabled = state.page >= state.doc.page_count - 1;
    el.wordInfo.textContent = t("tapWord");
    setZoom(1);
  }

  function renderSteps(steps) {
    el.steps.replaceChildren(...steps.map((s) => {
      const key = s.key === "gray" && s.params.inverted ? "step_gray_inv" : `step_${s.key}`;
      const [title, descTpl] = t(key);
      const params = { ...s.params };
      if ("angle" in params) params.angle = (params.angle > 0 ? "+" : "") + num(params.angle, 1);
      let desc = descTpl;
      for (const [k, v] of Object.entries(params)) desc = desc.replaceAll(`{${k}}`, v);
      const li = document.createElement("li");
      li.className = "step";
      li.innerHTML = "<button type=\"button\"><img alt=\"\" loading=\"lazy\"><strong></strong><span></span></button>";
      li.querySelector("img").src = s.image;
      li.querySelector("strong").textContent = title;
      li.querySelector("span").textContent = `${desc} ${num(s.ms)} ms`;
      li.querySelector("button").addEventListener("click", () => openLightbox(s.image, `${title}: ${desc}`));
      return li;
    }));
  }

  function setZoom(z) {
    state.zoom = Math.min(4, Math.max(0.5, z));
    el.viewerStage.style.width = `${state.zoom * 100}%`;
    el.zoomFit.textContent = `${Math.round(state.zoom * 100)}%`;
  }
  el.zoomIn.addEventListener("click", () => setZoom(state.zoom * 1.25));
  el.zoomOut.addEventListener("click", () => setZoom(state.zoom / 1.25));
  el.zoomFit.addEventListener("click", () => setZoom(1));
  $("#viewer").addEventListener("wheel", (e) => {
    if (!e.ctrlKey) return;
    e.preventDefault();
    setZoom(state.zoom * (e.deltaY < 0 ? 1.1 : 1 / 1.1));
  }, { passive: false });

  el.pagePrev.addEventListener("click", () => { if (state.page > 0) { state.page--; renderPage(); } });
  el.pageNext.addEventListener("click", () => { if (state.page < state.doc.page_count - 1) { state.page++; renderPage(); } });

  el.boxes.addEventListener("click", (e) => {
    const b = e.target.closest(".box");
    if (!b) return;
    el.boxes.querySelectorAll('[aria-pressed="true"]').forEach((x) => x.setAttribute("aria-pressed", "false"));
    b.setAttribute("aria-pressed", "true");
    const w = state.doc.pages[state.page].words[+b.dataset.index];
    el.wordInfo.textContent = t("wordInfo", { w: w.text, c: Math.round(w.conf) });
    // Select the word in the text so it can be corrected right away.
    const idx = el.text.value.indexOf(w.text);
    if (idx >= 0 && matchMedia("(min-width: 861px)").matches) {
      el.text.focus({ preventScroll: true });
      el.text.setSelectionRange(idx, idx + w.text.length);
    }
  });

  /* Join hard-wrapped lines into paragraphs (useful when pasting into documents). */
  function reflowText(text) {
    return text.split(/\n{2,}/).map((p) => p.replace(/-\n(?=\p{Ll})/gu, "").replace(/\n/g, " ")).join("\n\n");
  }
  el.reflow.addEventListener("click", () => {
    state.reflowed = !state.reflowed;
    el.reflow.setAttribute("aria-pressed", state.reflowed);
    el.text.value = state.reflowed ? reflowText(state.rawText) : state.rawText;
  });
  el.text.addEventListener("input", () => { if (!state.reflowed) state.rawText = el.text.value; });

  /* ------------------------------------------------------------- actions */
  el.copy.addEventListener("click", async () => {
    const text = el.text.value;
    if (!text) return toast(t("nothingToCopy"));
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      el.text.select();
      document.execCommand("copy");
      el.text.setSelectionRange(0, 0);
    }
    toast(t("copied"));
  });

  el.download.addEventListener("click", () => {
    if (!el.text.value) return toast(t("nothingToCopy"));
    const base = (state.file && state.file.name ? state.file.name.replace(/\.[^.]+$/, "") : "litera") || "litera";
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob(["﻿" + el.text.value], { type: "text/plain;charset=utf-8" }));
    a.download = `${base}.txt`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    toast(t("saved"));
  });

  if (navigator.share && matchMedia("(pointer: coarse)").matches) {
    el.share.hidden = false;
    el.share.addEventListener("click", () => {
      if (el.text.value) navigator.share({ title: "Litera", text: el.text.value }).catch(() => {});
    });
  }

  function reset() {
    el.pick.value = "";
    el.camera.value = "";
    state.historyId = null;
    show(el.intake);
    setStatus(t("ready"));
    renderHistory();
  }
  el.newScan.addEventListener("click", reset);
  el.alertBack.addEventListener("click", reset);
  $(".brand").addEventListener("click", (e) => { e.preventDefault(); reset(); });

  // Re-read the same file when an option changes: makes before/after comparisons quick.
  for (const input of [el.lang, el.psm, el.pre, el.doc]) {
    input.addEventListener("change", () => {
      if (input === el.lang) store.set("litera.lang", el.lang.value);
      if (input === el.engineSel) store.set("litera.engine", el.engineSel.value);
      if (state.file && !el.result.hidden) read(state.file);
    });
  }

  /* ---------------------------------------------------------------- tabs */
  const tabs = { text: $("#tab-text"), image: $("#tab-image"), steps: $("#tab-steps") };
  function selectTab(name) {
    el.result.dataset.tab = name;
    for (const [k, b] of Object.entries(tabs)) {
      b.setAttribute("aria-selected", k === name);
      b.tabIndex = k === name ? 0 : -1;
    }
  }
  for (const [k, b] of Object.entries(tabs)) b.addEventListener("click", () => selectTab(k));

  /* ------------------------------------------------------------- history */
  const HISTORY_KEY = "litera.history.v1";
  async function remember(file, doc) {
    const list = store.get(HISTORY_KEY, []);
    const entry = {
      id: Date.now().toString(36), at: Date.now(), name: file.name || "",
      text: doc.text, word_count: doc.word_count, mean_confidence: doc.mean_confidence,
      page_count: doc.page_count, language_name: doc.language_name, auto_language: doc.auto_language,
      thumb: isPdf(file) ? "" : await thumbnail(file),
    };
    list.unshift(entry);
    store.set(HISTORY_KEY, list.slice(0, 40));
    return entry.id;
  }

  function renderHistory() {
    const list = store.get(HISTORY_KEY, []);
    el.historyEmpty.hidden = list.length > 0;
    el.historyClear.hidden = list.length === 0;
    el.history.replaceChildren(...list.map((h) => {
      const li = document.createElement("li");
      const b = document.createElement("button");
      b.type = "button";
      b.setAttribute("aria-current", h.id === state.historyId);
      const img = document.createElement("img");
      img.alt = "";
      img.src = h.thumb || "/static/icons/icon-64.png";
      const meta = document.createElement("span");
      const title = document.createElement("strong");
      title.textContent = (h.text || "—").split("\n").find((l) => l.trim()) || "—";
      const sub = document.createElement("small");
      sub.textContent = `${new Date(h.at).toLocaleDateString(ui, { day: "numeric", month: "short" })} · ${num(h.word_count)} ${t("sWords")}`;
      meta.append(title, sub);
      b.append(img, meta);
      b.addEventListener("click", () => {
        state.file = null;
        state.historyId = h.id;
        render({ ...h, pages: [] }, { fromHistory: true });
        el.sidebar.classList.remove("is-open");
      });
      li.append(b);
      return li;
    }));
  }

  el.historyClear.addEventListener("click", () => { store.set(HISTORY_KEY, []); renderHistory(); });
  el.historyOpen.addEventListener("click", (e) => { e.stopPropagation(); el.sidebar.classList.toggle("is-open"); });
  document.addEventListener("click", (e) => {
    if (el.sidebar.classList.contains("is-open") && !el.sidebar.contains(e.target)) el.sidebar.classList.remove("is-open");
    if (el.settings.open && !el.settings.contains(e.target)) el.settings.open = false;
  });

  /* ---------------------------------------------------------- lightbox */
  function openLightbox(src, caption) {
    el.lightboxImg.src = src;
    el.lightboxImg.alt = caption;
    el.lightboxCap.textContent = caption;
    el.lightbox.showModal();
  }
  el.lightbox.addEventListener("click", (e) => { if (e.target === el.lightbox) el.lightbox.close(); });

  /* ---------------------------------------------------------- file input */
  el.pick.addEventListener("change", () => read(el.pick.files[0]));
  el.camera.addEventListener("change", () => read(el.camera.files[0]));
  el.drop.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); el.pick.click(); } });

  let dragDepth = 0;
  addEventListener("dragenter", (e) => { e.preventDefault(); dragDepth++; el.drop.classList.add("is-over"); });
  addEventListener("dragleave", () => { if (--dragDepth <= 0) { dragDepth = 0; el.drop.classList.remove("is-over"); } });
  addEventListener("dragover", (e) => e.preventDefault());
  addEventListener("drop", (e) => {
    e.preventDefault();
    dragDepth = 0;
    el.drop.classList.remove("is-over");
    const f = [...(e.dataTransfer?.files || [])][0];
    if (f) read(f);
  });

  document.addEventListener("paste", (e) => {
    if (e.target === el.text) return;
    const item = [...(e.clipboardData?.items || [])].find((i) => i.kind === "file");
    if (item) { e.preventDefault(); read(item.getAsFile()); }
  });

  document.addEventListener("keydown", (e) => {
    const mod = e.ctrlKey || e.metaKey;
    if (mod && e.key.toLowerCase() === "o") { e.preventDefault(); el.pick.click(); }
    if (mod && e.key.toLowerCase() === "s" && !el.result.hidden) { e.preventDefault(); el.download.click(); }
    if (mod && e.shiftKey && e.key.toLowerCase() === "c" && !el.result.hidden) { e.preventDefault(); el.copy.click(); }
    if (e.key === "Escape" && !el.result.hidden && document.activeElement !== el.text) reset();
  });

  /* -------------------------------------------------------- ui language */
  document.querySelectorAll("[data-ui-lang]").forEach((b) => b.addEventListener("click", () => {
    ui = b.dataset.uiLang;
    store.set("litera.ui", ui);
    applyStrings();
    cam.text.dataset.empty = t("cameraEmpty");
    renderLanguages();
    renderHistory();
    if (languageData) el.engineText.textContent = t("engineReady", { n: languageData.count });
    if (state.doc && !el.result.hidden) {
      const keepText = el.text.value;
      const page = state.page;
      render(state.doc, { fromHistory: !state.doc.pages || !state.doc.pages.length });
      el.text.value = keepText;
      if (page && state.doc.pages.length) { state.page = page; renderPage(); }
    } else {
      setStatus(t("ready"));
    }
  }));

  /* --------------------------------------------------------------- theme */
  function applyTheme(choice) {
    if (choice === "light" || choice === "dark") document.documentElement.dataset.theme = choice;
    else delete document.documentElement.dataset.theme;
    document.querySelectorAll("[data-theme-choice]").forEach((b) => b.setAttribute("aria-pressed", b.dataset.themeChoice === choice));
    const dark = choice === "dark" || (choice === "system" && matchMedia("(prefers-color-scheme: dark)").matches);
    document.querySelector('meta[name="theme-color"]').content = dark ? "#11151D" : "#172238";
  }
  let themeChoice = store.get("litera.theme", "system");
  applyTheme(themeChoice);
  const setTheme = (choice) => { themeChoice = choice; store.set("litera.theme", choice); applyTheme(choice); };
  document.querySelectorAll("[data-theme-choice]").forEach((b) => b.addEventListener("click", () => setTheme(b.dataset.themeChoice)));
  $("#theme-toggle").addEventListener("click", () => {
    const dark = document.documentElement.dataset.theme === "dark" ||
      (!document.documentElement.dataset.theme && matchMedia("(prefers-color-scheme: dark)").matches);
    setTheme(dark ? "light" : "dark");
  });
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => applyTheme(themeChoice));

  el.engineSel.value = store.get("litera.engine", "auto");

  /* ------------------------------------------------------------- samples */
  async function loadSamples() {
    try {
      const data = await fetch("/api/samples").then((r) => r.json());
      if (!data.items.length) return;
      $("#samples").replaceChildren(...data.items.map((it) => {
        const b = document.createElement("button");
        b.type = "button";
        b.className = "sample";
        const img = document.createElement("img");
        img.alt = "";
        img.src = it.url.endsWith(".pdf") ? "/static/icons/icon-64.png" : it.url;
        const label = document.createElement("span");
        label.textContent = it.name.replace(/\.[^.]+$/, "").replace(/[_-]+/g, " ");
        b.append(img, label);
        b.addEventListener("click", async () => {
          const blob = await fetch(it.url).then((r) => r.blob());
          read(new File([blob], it.name, { type: blob.type }));
        });
        return b;
      }));
      $("#samples-wrap").hidden = false;
    } catch { /* samples are optional */ }
  }

  /* ---------------------------------------------------------- live camera */
  const cam = {
    dialog: $("#camera"), video: $("#camera-video"), boxes: $("#camera-boxes"), chip: $("#camera-chip"),
    text: $("#camera-text"), message: $("#camera-message"), device: $("#camera-device"),
    stream: null, running: false, paused: false, busy: false, script: null, lastText: "", emptyFrames: 0,
  };
  cam.text.dataset.empty = t("cameraEmpty");

  function camChip(text, state = "") { cam.chip.textContent = text; cam.chip.dataset.state = state; }

  async function startCamera(deviceId) {
    stopStream();
    cam.message.hidden = true;
    camChip(t("cameraStarting"));
    const video = deviceId ? { deviceId: { exact: deviceId } } : { facingMode: { ideal: "environment" } };
    Object.assign(video, { width: { ideal: 1920 }, height: { ideal: 1080 } });
    try {
      cam.stream = await navigator.mediaDevices.getUserMedia({ video, audio: false });
    } catch (err) {
      const key = err.name === "NotAllowedError" ? "cameraDenied" : err.name === "NotFoundError" ? "cameraMissing"
        : err.name === "NotReadableError" ? "cameraBusy" : null;
      cam.message.textContent = key ? t(key) : err.message;
      cam.message.hidden = false;
      camChip("—");
      return;
    }
    cam.video.srcObject = cam.stream;
    await cam.video.play().catch(() => {});
    try {
      const devices = (await navigator.mediaDevices.enumerateDevices()).filter((d) => d.kind === "videoinput");
      const current = cam.stream.getVideoTracks()[0].getSettings().deviceId;
      cam.device.replaceChildren(...devices.map((d, i) => Object.assign(document.createElement("option"),
        { value: d.deviceId, textContent: d.label || `${t("cameraDevice")} ${i + 1}`, selected: d.deviceId === current })));
      cam.device.hidden = devices.length < 2;
    } catch { cam.device.hidden = true; }
    cam.running = true;
    loop();
  }

  function stopStream() {
    cam.running = false;
    if (cam.stream) cam.stream.getTracks().forEach((tr) => tr.stop());
    cam.stream = null;
  }

  function grabFrame(maxSide) {
    const v = cam.video;
    if (!v.videoWidth) return null;
    const scale = Math.min(1, maxSide / Math.max(v.videoWidth, v.videoHeight));
    const c = document.createElement("canvas");
    c.width = Math.round(v.videoWidth * scale);
    c.height = Math.round(v.videoHeight * scale);
    c.getContext("2d").drawImage(v, 0, 0, c.width, c.height);
    return c;
  }

  // Place the box layer exactly over the visible video picture (object-fit: contain).
  function layoutBoxes() {
    const v = cam.video, stage = $("#camera-stage");
    if (!v.videoWidth) return;
    const sw = stage.clientWidth, sh = stage.clientHeight;
    const scale = Math.min(sw / v.videoWidth, sh / v.videoHeight);
    const w = v.videoWidth * scale, h = v.videoHeight * scale;
    Object.assign(cam.boxes.style, { width: `${w}px`, height: `${h}px`, left: `${(sw - w) / 2}px`, top: `${(sh - h) / 2}px` });
  }
  addEventListener("resize", layoutBoxes);

  async function loop() {
    while (cam.running) {
      if (cam.paused || cam.busy || document.hidden) { await new Promise((r) => setTimeout(r, 200)); continue; }
      const frame = grabFrame(1280);
      if (!frame) { await new Promise((r) => setTimeout(r, 200)); continue; }
      cam.busy = true;
      camChip(t("cameraReading"), "busy");
      const started = performance.now();
      try {
        const blob = await new Promise((r) => frame.toBlob(r, "image/jpeg", 0.85));
        const body = new FormData();
        body.append("file", blob, "frame.jpg");
        body.append("lang", el.lang.value);
        body.append("engine", el.engineSel.value);
        if (cam.script) body.append("script", cam.script);
        const res = await fetch("/api/live", { method: "POST", body });
        const data = await res.json();
        if (res.ok && cam.running) showLive(data);
      } catch { /* a dropped frame is fine; the next one follows */ }
      cam.busy = false;
      const wait = Math.max(0, 350 - (performance.now() - started));
      await new Promise((r) => setTimeout(r, wait));
    }
  }

  function showLive(data) {
    layoutBoxes();
    const { width: W, height: H } = data.image_size;
    const good = data.words.filter((w) => w.conf >= 45);
    cam.boxes.replaceChildren(...good.map((w) => {
      const i = document.createElement("i");
      i.dataset.level = w.conf >= 70 ? "hi" : "lo";
      Object.assign(i.style, { left: `${(w.x / W) * 100}%`, top: `${(w.y / H) * 100}%`,
        width: `${(w.w / W) * 100}%`, height: `${(w.h / H) * 100}%` });
      return i;
    }));
    const text = (data.text || "").trim();
    if (text && data.mean_confidence >= 50) {
      cam.lastText = text;
      cam.emptyFrames = 0;
      cam.text.textContent = text;
      camChip(t("cameraLines", { n: text.split("\n").length, c: Math.round(data.mean_confidence) }), "ok");
    } else if (++cam.emptyFrames > 4) {
      camChip(t("cameraNothing"));
    }
  }

  async function openCamera() {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      toast(t("cameraUnsupported"));
      el.camera.click(); // phones over plain http: fall back to the native camera
      return;
    }
    cam.paused = false;
    $("#camera-pause").setAttribute("aria-pressed", "false");
    $("#camera-pause").textContent = t("pause");
    cam.text.textContent = "";
    cam.boxes.replaceChildren();
    cam.dialog.showModal();
    await startCamera(store.get("litera.camera", null));
  }

  function closeCamera() {
    stopStream();
    if (cam.dialog.open) cam.dialog.close();
  }

  $("#camera-open").addEventListener("click", openCamera);
  $("#camera-open-bar").addEventListener("click", openCamera);
  $("#camera-close").addEventListener("click", closeCamera);
  cam.dialog.addEventListener("cancel", (e) => { e.preventDefault(); closeCamera(); });
  cam.device.addEventListener("change", () => { store.set("litera.camera", cam.device.value); startCamera(cam.device.value); });
  $("#camera-pause").addEventListener("click", (e) => {
    cam.paused = !cam.paused;
    e.currentTarget.setAttribute("aria-pressed", cam.paused);
    e.currentTarget.textContent = cam.paused ? t("resume") : t("pause");
    if (cam.paused) cam.video.pause(); else cam.video.play();
  });
  $("#camera-copy").addEventListener("click", async () => {
    if (!cam.lastText) return toast(t("nothingToCopy"));
    try { await navigator.clipboard.writeText(cam.lastText); } catch { /* clipboard blocked */ }
    toast(t("copied"));
  });
  $("#camera-capture").addEventListener("click", async () => {
    const frame = grabFrame(3000);
    if (!frame) return;
    const blob = await new Promise((r) => frame.toBlob(r, "image/jpeg", 0.95));
    closeCamera();
    read(new File([blob], `camera-${Date.now()}.jpg`, { type: "image/jpeg" }));
  });
  document.addEventListener("keydown", (e) => {
    if (cam.dialog.open && e.code === "Space") { e.preventDefault(); $("#camera-capture").click(); }
  });
  document.addEventListener("visibilitychange", () => { if (document.hidden && cam.dialog.open) cam.video.pause(); else if (cam.dialog.open && !cam.paused) cam.video.play(); });

  /* ------------------------------------------------------- phone access */
  const phone = { dialog: $("#phone"), toggle: $("#phone-lan"), qr: $("#phone-qr"), status: $("#phone-status") };
  async function refreshPhone() {
    try {
      const info = await fetch("/api/network", { cache: "no-store" }).then((r) => r.json());
      phone.toggle.checked = info.lan;
      phone.qr.hidden = !info.url;
      $("#phone-qr-img").innerHTML = info.qr || "";
      $("#phone-url").textContent = info.url || "";
      $("#phone-url").href = info.url || "#";
      phone.status.textContent = info.lan && !info.url ? t("phoneOffline") : "";
      phone.toggle.disabled = !["127.0.0.1", "localhost", "[::1]"].includes(location.hostname);
      if (phone.toggle.disabled) phone.status.textContent = t("phoneNotHere");
    } catch { /* server restarting */ }
  }
  $("#phone-open").addEventListener("click", () => { refreshPhone(); phone.dialog.showModal(); });
  phone.dialog.addEventListener("click", (e) => { if (e.target === phone.dialog) phone.dialog.close(); });
  phone.toggle.addEventListener("change", async () => {
    phone.status.textContent = t("phoneRestarting");
    phone.toggle.disabled = true;
    try {
      await fetch("/api/network", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ lan: phone.toggle.checked }) });
    } catch { /* the server is already restarting */ }
    // Wait for the restarted server, then show the address.
    for (let i = 0; i < 60; i++) {
      await new Promise((r) => setTimeout(r, 500));
      try {
        const res = await fetch("/api/health", { cache: "no-store" });
        if (res.ok) { beacon("open"); await refreshPhone(); return; }
      } catch { /* not up yet */ }
    }
    phone.status.textContent = t("errOffline");
  });

  /* ---------------------------------------------------------------- PWA */
  if ("serviceWorker" in navigator && window.isSecureContext) navigator.serviceWorker.register("/sw.js").catch(() => {});

  applyStrings();
  applyTheme(themeChoice);
  setStatus(t("ready"));
  renderHistory();
  loadLanguages();
  loadSamples();
})();
