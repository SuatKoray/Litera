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
      dropText: "Fotoğraf, ekran görüntüsü, taranmış belge.<span class=\"paste-hint\"> <kbd>Ctrl</kbd> + <kbd>V</kbd> ile panodan da yapıştırabilirsin.</span>",
      openFile: "Dosya aç", takePhoto: "Fotoğraf çek", formats: "JPG, PNG, WEBP, HEIC, TIFF, BMP ve 50 sayfaya kadar PDF",
      working: "Görüntü iyileştiriliyor ve okunuyor…", workingSlow: "Büyük bir dosya, biraz daha sürüyor…",
      workingPdf: "PDF sayfaları okunuyor…", tryAnother: "Başka bir dosya seç",
      tabText: "Metin", tabImage: "Görsel", tabSteps: "Adımlar", whatWasRead: "Okunan bölgeler",
      prevPage: "Önceki sayfa", nextPage: "Sonraki sayfa", pageOf: "Sayfa {i} / {n}",
      noImageInHistory: "Geçmişteki kayıtlarda yalnızca metin saklanır.",
      confHigh: "Emin", confMid: "Kısmen emin", confLow: "Kontrol et",
      tapWord: "Güven skorunu görmek için bir kelimeye tıkla.",
      savePdf: "PDF kaydet", savePdfHint: "Temizlenmiş sayfa, içinde aranabilir ve kopyalanabilir metinle",
      pdfWorking: "PDF hazırlanıyor…", pdfSaved: "Aranabilir PDF kaydedildi.", copyLine: "Satırı kopyala",
      lineCopied: "Satır kopyalandı.",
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
      step_detect: ["Metin bölgeleri (DBNet)", "Yapay zekâ her noktanın yazı olma olasılığını hesapladı (sıcak renkler); {boxes} satır bulundu."],
      step_lines: ["Satırlar kesilip okundu", "{lines} satır bölgesi kesildi (ROI), düzeltildi ve tanındı ({model} modeli). Yeşil: emin, sarı: emin değil."],
      liveScan: "Canlı tara", liveScanLong: "Kamerayla canlı tara", trySamples: "Örnekle dene:",
      engine: "OCR motoru", engineAuto: "Otomatik (en iyisini seç)", engineClassic: "Basılı yazı (Tesseract)",
      engineNeural: "El yazısı ve fotoğraf (yapay zekâ)", engineNameNeural: "Yapay zekâ", engineNameClassic: "Tesseract",
      theme: "Tema", themeSystem: "Sistem", themeLight: "Açık", themeDark: "Koyu",
      phoneTitle: "Telefondan kullan", phoneText: "Telefon bu bilgisayarla aynı Wi-Fi ağında olmalı. Açınca Windows izin sorarsa \"İzin ver\"i seç.",
      phoneToggle: "Ağdaki cihazlara aç", phoneToggleHint: "Kapalıyken Litera'ya yalnızca bu bilgisayardan erişilir.",
      phoneScan: "Telefonun kamerasıyla QR kodu okut. Okul ve kafe ağları cihazların birbirini görmesini çoğu zaman engeller; o zaman telefonun internet paylaşımına bağlan.",
      phoneAppText: "Telefonun kamerasıyla okut. Litera telefonda kendi başına çalışır: Wi-Fi ya da bu bilgisayar gerekmez, fotoğraflar telefondan çıkmaz.",
      phoneInstall: "Uygulama gibi kullanmak için: Android'de menüden \"Ana ekrana ekle\" ya da \"Uygulamayı yükle\", iPhone'da Paylaş → \"Ana Ekrana Ekle\".",
      phoneAppHere: "Bu adresi başka bir telefonda açmak için QR kodu okut.",
      phoneLanTitle: "Bu bilgisayarın gücüyle oku (aynı Wi-Fi)",
      phoneRestarting: "Litera yeniden başlatılıyor…", phoneOffline: "Ağ bağlantısı bulunamadı. Bilgisayarın Wi-Fi'ye bağlı mı?",
      phoneNotHere: "Bu ayar yalnızca Litera'nın çalıştığı bilgisayardan değiştirilebilir.",
      liveText: "Okunan metin", pause: "Duraklat", resume: "Devam", captureDetail: "Dondur ve ayrıntılı oku",
      cameraDevice: "Kamera", cameraStarting: "Kamera açılıyor…", cameraReading: "Okunuyor", cameraLines: "{n} satır · %{c}",
      cameraNothing: "Yazı aranıyor", cameraHint: "Yazıyı çerçevenin içine getir ve sabit tut. Okunan satırlar görüntünün üzerinde işaretlenir.",
      cameraEmpty: "Kamerayı bir yazıya doğrult. Okunan metin burada belirir.",
      cameraDenied: "Kamera izni verilmedi. Pencerenin adres çubuğundaki kamera simgesinden izin verip tekrar dene.",
      cameraMissing: "Bu bilgisayarda kamera bulunamadı.", cameraBusy: "Kamera başka bir uygulama tarafından kullanılıyor.",
      cameraUnsupported: "Telefonda canlı kamera için güvenli bağlantı (HTTPS) gerekiyor. Telefonun kendi kamerası açılıyor; çektiğin fotoğraf hemen okunur.",
      holdStill: "Sabit tut…", tooDark: "Görüntü çok karanlık, ışığı artır",
      scriptLabel: "Yazı sistemi", languageLabel: "Dil",
      speak: "Sesli oku", stopSpeaking: "Durdur", voice: "Okuma sesi", voiceAuto: "Otomatik (en doğal ses)",
      voiceHint: "\"Doğal\" sesler tarayıcının çevrimiçi ses hizmetini kullanır; diğerleri bilgisayarda çalışır.",
      voiceNatural: "doğal", speechRate: "Okuma hızı", rateSlow: "Yavaş", rateNormal: "Normal", rateFast: "Hızlı",
      noVoice: "Bu dil için cihazda okuma sesi yok. Windows'ta Ayarlar › Zaman ve dil › Konuşma bölümünden eklenebilir.", speechUnsupported: "Bu tarayıcı sesli okumayı desteklemiyor.",
      nothingToSpeak: "Okunacak metin yok.",
      report: "Yanlış mı okudu?", reportTitle: "Doğrusunu yaz", reportSave: "Kaydet", cancel: "Vazgeç",
      reportText: "Hatalı yerleri düzelt. Görsel ve doğru metin, Litera'nın çalıştığı bilgisayarda testler klasörüne kaydedilir ve okumayı ölçüp iyileştirmek için kullanılır. İnternete gönderilmez.",
      reportSaved: "Kaydedildi. Teşekkürler!", reportNoImage: "Bu kaydın görseli yok. Görseli yeniden açıp oku.",
      reportPdf: "PDF'ler için kullanılamıyor; sayfanın fotoğrafını ya da ekran görüntüsünü oku.",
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
      dropText: "Photos, screenshots, scanned pages.<span class=\"paste-hint\"> You can also paste with <kbd>Ctrl</kbd> + <kbd>V</kbd>.</span>",
      openFile: "Open file", takePhoto: "Take photo", formats: "JPG, PNG, WEBP, HEIC, TIFF, BMP and PDFs up to 50 pages",
      working: "Enhancing and reading the image…", workingSlow: "Large file, this takes a little longer…",
      workingPdf: "Reading PDF pages…", tryAnother: "Choose another file",
      tabText: "Text", tabImage: "Image", tabSteps: "Steps", whatWasRead: "Recognised regions",
      prevPage: "Previous page", nextPage: "Next page", pageOf: "Page {i} of {n}",
      noImageInHistory: "History keeps the text only.",
      confHigh: "Confident", confMid: "Fairly sure", confLow: "Check this",
      tapWord: "Click a word to see its confidence.",
      savePdf: "Save PDF", savePdfHint: "The cleaned page with searchable, copyable text",
      pdfWorking: "Preparing PDF…", pdfSaved: "Searchable PDF saved.", copyLine: "Copy line",
      lineCopied: "Line copied.",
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
      step_detect: ["Text regions (DBNet)", "The network scored every point for being text (warm colours); {boxes} lines found."],
      step_lines: ["Lines cut out and read", "{lines} line regions cut out (ROI), straightened and recognised ({model} model). Green: sure, amber: unsure."],
      liveScan: "Live scan", liveScanLong: "Scan live with the camera", trySamples: "Try a sample:",
      engine: "OCR engine", engineAuto: "Automatic (pick the best)", engineClassic: "Printed text (Tesseract)",
      engineNeural: "Handwriting and photos (AI)", engineNameNeural: "AI", engineNameClassic: "Tesseract",
      theme: "Theme", themeSystem: "System", themeLight: "Light", themeDark: "Dark",
      phoneTitle: "Use from a phone", phoneText: "The phone must be on the same Wi-Fi as this computer. If Windows asks, choose \"Allow\".",
      phoneToggle: "Open to devices on the network", phoneToggleHint: "When off, Litera is reachable from this computer only.",
      phoneScan: "Scan the QR code with the phone's camera. School and café networks often keep devices from seeing each other; then join the phone's hotspot.",
      phoneAppText: "Scan it with the phone's camera. Litera runs on the phone by itself: no Wi-Fi or computer needed, photos never leave the phone.",
      phoneInstall: "To keep it like an app: on Android, \"Add to Home screen\" or \"Install app\" in the menu; on iPhone, Share → \"Add to Home Screen\".",
      phoneAppHere: "Scan the QR code to open this address on another phone.",
      phoneLanTitle: "Read with this computer's power (same Wi-Fi)",
      phoneRestarting: "Restarting Litera…", phoneOffline: "No network connection found. Is this computer on Wi-Fi?",
      phoneNotHere: "This can only be changed on the computer running Litera.",
      liveText: "Recognised text", pause: "Pause", resume: "Resume", captureDetail: "Freeze and read in detail",
      cameraDevice: "Camera", cameraStarting: "Starting camera…", cameraReading: "Reading", cameraLines: "{n} lines · {c}%",
      cameraNothing: "Looking for text", cameraHint: "Bring the text inside the frame and hold still. Recognised lines are marked on the image.",
      cameraEmpty: "Point the camera at some text. It shows up here.",
      cameraDenied: "Camera permission was not granted. Allow it from the camera icon in the address bar and try again.",
      cameraMissing: "No camera was found on this computer.", cameraBusy: "The camera is in use by another app.",
      cameraUnsupported: "Live camera on a phone needs a secure (HTTPS) connection. Opening the phone's own camera; the photo is read right away.",
      holdStill: "Hold steady…", tooDark: "Too dark, add some light",
      scriptLabel: "Writing system", languageLabel: "Language",
      speak: "Read aloud", stopSpeaking: "Stop", voice: "Reading voice", voiceAuto: "Automatic (most natural voice)",
      voiceHint: "\"Natural\" voices use the browser's online speech service; the others run on this device.",
      voiceNatural: "natural", speechRate: "Speed", rateSlow: "Slow", rateNormal: "Normal", rateFast: "Fast",
      noVoice: "This device has no voice for this language. On Windows, add one in Settings › Time & language › Speech.", speechUnsupported: "This browser cannot read aloud.",
      nothingToSpeak: "There is no text to read.",
      report: "Read something wrong?", reportTitle: "Type the correct text", reportSave: "Save", cancel: "Cancel",
      reportText: "Fix the mistakes. The image and the correct text are saved in the testler folder on the computer running Litera, to measure and improve reading. Nothing goes to the internet.",
      reportSaved: "Saved. Thank you!", reportNoImage: "This entry has no image. Open the image again and read it.",
      reportPdf: "Not available for PDFs; read a photo or screenshot of the page instead.",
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
    // Long messages stay longer: about 60 ms per character, 2-7 seconds.
    toastTimer = setTimeout(() => (el.toast.hidden = true), Math.min(7000, Math.max(2000, msg.length * 60)));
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
    if (speech.button && speech.button.id === "speak") stopSpeaking();
    el.workingImg.src = isPdf(file) ? "static/icons/icon-512.png" : URL.createObjectURL(file);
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
    const scriptName = doc.script_name ? doc.script_name[ui] || doc.script_name.en : "";
    $("#detected").hidden = !(doc.word_count && (scriptName || langName));
    $("#detected-script").textContent = scriptName || "–";
    $("#detected-lang").textContent = langName || "–";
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
    const words = state.doc.pages[state.page].words;
    const w = words[+b.dataset.index];
    el.wordInfo.textContent = t("wordInfo", { w: w.text, c: Math.round(w.conf) }) + " ";
    // Like a lens: the whole line of the tapped word can be copied at once.
    const line = words.filter((x) => x.line_id === w.line_id).map((x) => x.text).join(" ");
    const copyLine = Object.assign(document.createElement("button"), { type: "button", className: "link-btn", textContent: t("copyLine") });
    copyLine.addEventListener("click", async () => {
      try { await navigator.clipboard.writeText(line); } catch { /* clipboard blocked */ }
      toast(t("lineCopied"));
    });
    el.wordInfo.append(copyLine);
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

  // Searchable PDF: the cleaned page with the recognised text invisibly on top.
  const pdfBtn = $("#save-pdf");
  pdfBtn.addEventListener("click", async () => {
    if (!state.file) return toast(t("reportNoImage"));
    const base = (state.file.name ? state.file.name.replace(/\.[^.]+$/, "") : "litera") || "litera";
    const label = pdfBtn.textContent;
    pdfBtn.disabled = true;
    pdfBtn.textContent = t("pdfWorking");
    try {
      const body = new FormData();
      body.append("file", isPdf(state.file) ? state.file : await prepareImage(state.file), state.file.name || "page.jpg");
      body.append("lang", (state.doc && state.doc.language) || "");
      body.append("clean", el.pre.checked);
      const res = await fetch("/api/pdf", { method: "POST", body });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(data.error ? data.error[ui] || data.error.en : `HTTP ${res.status}`);
      }
      const a = document.createElement("a");
      a.href = URL.createObjectURL(await res.blob());
      a.download = `${base}.pdf`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 2000);
      toast(t("pdfSaved"));
    } catch (err) {
      toast(err instanceof TypeError ? t("errOffline") : err.message);
    } finally {
      pdfBtn.disabled = false;
      pdfBtn.textContent = label;
    }
  });

  if (navigator.share && matchMedia("(pointer: coarse)").matches) {
    el.share.hidden = false;
    el.share.addEventListener("click", () => {
      if (el.text.value) navigator.share({ title: "Litera", text: el.text.value }).catch(() => {});
    });
  }

  function reset() {
    if (speech.button && speech.button.id === "speak") stopSpeaking();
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
  for (const input of [el.lang, el.psm, el.pre, el.doc, el.engineSel]) {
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
      script_name: doc.script_name, language: doc.language,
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
      img.src = h.thumb || "static/icons/icon-64.png";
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
        img.src = it.url.endsWith(".pdf") ? "static/icons/icon-64.png" : it.url;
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

  /* --------------------------------------------------------------- speech */
  // Read aloud with the browser's own voices (Web Speech API). In the Litera
  // window (Edge) Turkish gets "Microsoft Emel/Ahmet Online (Natural)"; phones
  // use their system voices. Text is spoken sentence by sentence, which keeps
  // long texts from stalling and lets "Stop" react at once.
  const BCP47 = {
    tur: "tr-TR", eng: "en-US", deu: "de-DE", fra: "fr-FR", spa: "es-ES", ita: "it-IT", por: "pt-PT", nld: "nl-NL",
    pol: "pl-PL", ces: "cs-CZ", slk: "sk-SK", hun: "hu-HU", ron: "ro-RO", swe: "sv-SE", nor: "nb-NO", dan: "da-DK",
    fin: "fi-FI", rus: "ru-RU", ukr: "uk-UA", bul: "bg-BG", srp: "sr-RS", hrv: "hr-HR", slv: "sl-SI", ell: "el-GR",
    ara: "ar-SA", fas: "fa-IR", heb: "he-IL", hin: "hi-IN", ben: "bn-IN", jpn: "ja-JP", chi_sim: "zh-CN",
    chi_tra: "zh-TW", kor: "ko-KR", tha: "th-TH", vie: "vi-VN", ind: "id-ID", msa: "ms-MY", aze: "az-AZ",
    kaz: "kk-KZ", uzb: "uz-UZ", cat: "ca-ES", lit: "lt-LT", lav: "lv-LV", est: "et-EE", isl: "is-IS", glg: "gl-ES",
  };
  const speech = { supported: "speechSynthesis" in window, voices: [], queue: [], active: null, button: null, voice: null, lang: "" };
  const voiceSel = $("#opt-voice");

  function speechLang(code, text) {
    const first = String(code || "").split("+")[0];
    if (BCP47[first]) return BCP47[first];
    if (/[ıİşŞğĞ]/.test(text)) return "tr-TR";
    if (/[぀-ヿ]/.test(text)) return "ja-JP";
    if (/[一-鿿]/.test(text)) return "zh-CN";
    if (/[가-힯]/.test(text)) return "ko-KR";
    if (/[Ѐ-ӿ]/.test(text)) return "ru-RU";
    if (/[؀-ۿ]/.test(text)) return "ar-SA";
    if (/[Ͱ-Ͽ]/.test(text)) return "el-GR";
    if (/\b(the|and|of|to|is|with|this)\b/i.test(text)) return "en-US";
    return ui === "tr" ? "tr-TR" : "en-US";
  }
  const voiceLang = (v) => v.lang.replace("_", "-");
  const isNatural = (v) => /natural|neural|premium|enhanced/i.test(v.name);
  function voiceScore(v, bcp) {
    let s = 0;
    if (isNatural(v)) s += 8;
    if (/online/i.test(v.name)) s += 2;
    if (/google/i.test(v.name)) s += 2;
    if (voiceLang(v).toLowerCase() === bcp.toLowerCase()) s += 1;
    if (v.default) s += 0.5;
    return s;
  }
  function voicesFor(bcp) {
    const prefix = bcp.slice(0, 2).toLowerCase();
    return speech.voices.filter((v) => voiceLang(v).toLowerCase().startsWith(prefix))
      .sort((a, b) => voiceScore(b, bcp) - voiceScore(a, bcp));
  }
  function pickVoice(bcp, { localOnly = false } = {}) {
    let list = voicesFor(bcp);
    if (localOnly) list = list.filter((v) => v.localService);
    const pinned = store.get("litera.voices", {})[bcp.slice(0, 2).toLowerCase()];
    return list.find((v) => v.voiceURI === pinned) || list[0] || null;
  }

  // Hard-wrapped OCR lines are joined, then the text is cut into sentences of
  // at most ~220 characters.
  function speechChunks(text) {
    const out = [];
    const push = (s) => { s = s.trim(); if (s) out.push(s); };
    const seg = window.Intl && Intl.Segmenter ? new Intl.Segmenter(ui, { granularity: "sentence" }) : null;
    for (const para of reflowText(text).split(/\n{2,}/)) {
      const sentences = seg ? [...seg.segment(para)].map((x) => x.segment) : para.split(/(?<=[.!?…])\s+/);
      let cur = "";
      for (let s of sentences) {
        while (s.length > 220) {
          const cut = Math.max(s.lastIndexOf(", ", 220), s.lastIndexOf(" ", 220), 120);
          push(cur); cur = "";
          push(s.slice(0, cut + 1)); s = s.slice(cut + 1);
        }
        if ((cur + s).length > 220) { push(cur); cur = ""; }
        cur += s;
      }
      push(cur);
    }
    return out;
  }

  function setSpeakButton(button, on) {
    if (!button) return;
    button.setAttribute("aria-pressed", on);
    button.querySelector("span").textContent = on ? t("stopSpeaking") : t("speak");
  }
  function stopSpeaking() {
    speech.queue = [];
    speech.active = null;
    if (speech.supported) speechSynthesis.cancel();
    setSpeakButton(speech.button, false);
    speech.button = null;
  }
  function speakNext(retryPart) {
    const part = retryPart ?? speech.queue.shift();
    if (part === undefined) { speech.active = null; setSpeakButton(speech.button, false); speech.button = null; return; }
    const u = new SpeechSynthesisUtterance(part);
    u.lang = speech.voice ? speech.voice.lang : speech.lang;
    if (speech.voice) u.voice = speech.voice;
    u.rate = Number(store.get("litera.rate", 1)) || 1;
    u.onend = () => { if (speech.active === u) speakNext(); };
    u.onerror = (e) => {
      if (speech.active !== u || e.error === "interrupted" || e.error === "canceled") return;
      // An online voice without internet: continue with a voice that runs on this device.
      if (speech.voice && !speech.voice.localService) {
        speech.voice = pickVoice(speech.lang, { localOnly: true });
        return speakNext(part);
      }
      speakNext();
    };
    speech.active = u;
    speechSynthesis.speak(u);
  }
  function speak(text, langCode, button) {
    if (!speech.supported) return toast(t("speechUnsupported"));
    const again = speech.button === button;
    stopSpeaking();
    if (again) return;  // the button is a play / stop toggle
    text = (text || "").trim();
    if (!text) return toast(t("nothingToSpeak"));
    if (!speech.voices.length) speech.voices = speechSynthesis.getVoices();
    speech.lang = speechLang(langCode, text);
    speech.voice = pickVoice(speech.lang);
    if (!speech.voice && speech.voices.length) {
      setSpeakButton(button, false);  // a voice of another language would read it as gibberish
      return toast(t("noVoice"));
    }
    speech.queue = speechChunks(text);
    speech.button = button;
    setSpeakButton(button, true);
    speakNext();
  }

  // Settings: the voice list shows the voices for the language being read
  // (the open document's, otherwise the interface language).
  function fillVoices() {
    if (!speech.supported) { voiceSel.closest(".field").hidden = true; return; }
    const text = el.text.value || "";
    const bcp = speechLang(state.doc && !el.result.hidden ? state.doc.language : "", text || (ui === "tr" ? "ı" : "the"));
    const prefix = bcp.slice(0, 2).toLowerCase();
    let langName = prefix;
    try { langName = new Intl.DisplayNames([ui], { type: "language" }).of(prefix); } catch { /* old browser */ }
    voiceSel.dataset.prefix = prefix;
    const pinned = store.get("litera.voices", {})[prefix] || "";
    const auto = Object.assign(document.createElement("option"), { value: "", textContent: `${t("voiceAuto")} · ${langName}` });
    const options = voicesFor(bcp).map((v) => {
      const name = v.name.replace(/^(Microsoft|Google)\s+/, "").replace(/\s*Online\s*\(Natural\)/i, "").replace(/\s+-\s+.*$/, "");
      return Object.assign(document.createElement("option"), {
        value: v.voiceURI, selected: v.voiceURI === pinned,
        textContent: `${name}${isNatural(v) ? ` · ${t("voiceNatural")}` : ""} (${voiceLang(v)})`,
      });
    });
    voiceSel.replaceChildren(auto, ...options);
  }
  voiceSel.addEventListener("change", () => {
    const map = store.get("litera.voices", {});
    if (voiceSel.value) map[voiceSel.dataset.prefix] = voiceSel.value; else delete map[voiceSel.dataset.prefix];
    store.set("litera.voices", map);
  });
  const rateButtons = [...document.querySelectorAll("#opt-rate [data-rate]")];
  function showRate() {
    const rate = Number(store.get("litera.rate", 1));
    rateButtons.forEach((b) => b.setAttribute("aria-pressed", Number(b.dataset.rate) === rate));
  }
  rateButtons.forEach((b) => b.addEventListener("click", () => { store.set("litera.rate", Number(b.dataset.rate)); showRate(); }));
  if (speech.supported) {
    speech.voices = speechSynthesis.getVoices();
    speechSynthesis.addEventListener?.("voiceschanged", () => { speech.voices = speechSynthesis.getVoices(); fillVoices(); });
  } else {
    document.querySelectorAll(".btn-speak").forEach((b) => (b.hidden = true));
    $("#opt-rate").closest(".field").hidden = true;
  }
  el.settings.addEventListener("toggle", () => { if (el.settings.open) { fillVoices(); showRate(); } });
  $("#speak").addEventListener("click", (e) => {
    const area = el.text;
    const selected = area.selectionEnd > area.selectionStart ? area.value.slice(area.selectionStart, area.selectionEnd) : "";
    speak(selected || area.value, state.doc && state.doc.language, e.currentTarget);
  });
  addEventListener("pagehide", () => { if (speech.supported) speechSynthesis.cancel(); });

  /* ------------------------------------------------------- "read wrong" */
  // The image and the corrected text are kept on this computer (testler/)
  // so that real photos can be measured with the benchmark and improved.
  const report = { dialog: $("#report-dialog"), text: $("#report-text"), save: $("#report-save") };
  $("#report").addEventListener("click", () => {
    if (!state.file) return toast(t("reportNoImage"));
    if (isPdf(state.file)) return toast(t("reportPdf"));
    report.text.value = el.text.value;
    report.dialog.returnValue = "";
    report.dialog.showModal();
    report.text.focus();
  });
  report.dialog.addEventListener("close", async () => {
    if (report.dialog.returnValue !== "save") return;
    const truth = report.text.value.trim();
    if (!truth || !state.file) return;
    const page = state.doc && state.doc.pages && state.doc.pages[0];
    const body = new FormData();
    body.append("file", await prepareImage(state.file), "image.jpg");
    body.append("truth", truth);
    body.append("read", (state.doc && state.doc.text) || "");
    body.append("language", (state.doc && state.doc.language) || "");
    body.append("engine", (page && page.engine) || "");
    body.append("lang", el.lang.value);
    body.append("psm", el.psm.value);
    body.append("preprocess", el.pre.checked);
    body.append("detect_document", el.doc.checked);
    body.append("engine_choice", el.engineSel.value);
    body.append("source", /^camera-/.test(state.file.name || "") ? "camera" : "file");
    try {
      const res = await fetch("/api/feedback", { method: "POST", body });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.error ? data.error[ui] || data.error.en : `HTTP ${res.status}`);
      toast(t("reportSaved"));
    } catch (err) {
      toast(err instanceof TypeError ? t("errOffline") : err.message);
    }
  });

  /* ---------------------------------------------------------- live camera */
  // The video is sampled about ten times a second on this device: sharpness
  // (variance of the Laplacian), motion (difference to the previous sample)
  // and brightness. The sharpest frame since the last request is the one that
  // is read, so text is read even while the hand moves; and a weaker reading
  // of the same, unchanged view never replaces a better one on screen.
  const MOVING = 0.03;       // mean change per sample (0..1) that counts as "moving"
  const NEW_VIEW = 0.22;     // accumulated motion after which the camera sees something else
  const cam = {
    dialog: $("#camera"), video: $("#camera-video"), boxes: $("#camera-boxes"), chip: $("#camera-chip"),
    text: $("#camera-text"), message: $("#camera-message"), device: $("#camera-device"), speakBtn: $("#camera-speak"),
    stream: null, running: false, paused: false, busy: false, script: null,
    lastText: "", lastLang: "", emptyFrames: 0, status: ["", ""],
    probe: null, prev: null, motion: 0, noise: 0.02, motionTotal: 0, peak: 0, dark: false, movingSince: 0,
    pick: null, still: null, shown: null, sampler: 0, side: 1440, latency: 0,
  };
  cam.text.dataset.empty = t("cameraEmpty");
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  function renderChip() {
    const now = performance.now();
    if (cam.dark) { cam.chip.textContent = t("tooDark"); cam.chip.dataset.state = "warn"; return; }
    if (cam.movingSince && now - cam.movingSince > 700) { cam.chip.textContent = t("holdStill"); cam.chip.dataset.state = "warn"; return; }
    [cam.chip.textContent, cam.chip.dataset.state] = cam.status;
  }
  function camChip(text, state = "") { cam.status = [text, state]; renderChip(); }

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
      // Continuous autofocus where the camera supports it (phones, some webcams).
      const track = cam.stream.getVideoTracks()[0];
      const caps = track.getCapabilities ? track.getCapabilities() : {};
      if (caps.focusMode && caps.focusMode.includes("continuous")) await track.applyConstraints({ advanced: [{ focusMode: "continuous" }] });
    } catch { /* not supported */ }
    try {
      const devices = (await navigator.mediaDevices.enumerateDevices()).filter((d) => d.kind === "videoinput");
      const current = cam.stream.getVideoTracks()[0].getSettings().deviceId;
      cam.device.replaceChildren(...devices.map((d, i) => Object.assign(document.createElement("option"),
        { value: d.deviceId, textContent: d.label || `${t("cameraDevice")} ${i + 1}`, selected: d.deviceId === current })));
      cam.device.hidden = devices.length < 2;
    } catch { cam.device.hidden = true; }
    Object.assign(cam, { prev: null, pick: null, still: null, shown: null, peak: 0, motionTotal: 0, movingSince: 0,
      emptyFrames: 0, lastSent: null, idle: false });
    cam.running = true;
    const tick = () => {
      if (!cam.running) return;
      sample();
      cam.sampler = setTimeout(tick, cam.idle ? 200 : 90);  // fewer samples while nothing changes
    };
    tick();
    loop();
  }

  function stopStream() {
    cam.running = false;
    clearTimeout(cam.sampler);
    if (cam.stream) cam.stream.getTracks().forEach((tr) => tr.stop());
    cam.stream = null;
  }

  function drawFrame(canvas, maxSide) {
    const v = cam.video;
    const scale = Math.min(1, maxSide / Math.max(v.videoWidth, v.videoHeight));
    const w = Math.round(v.videoWidth * scale), h = Math.round(v.videoHeight * scale);
    if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
    canvas.getContext("2d").drawImage(v, 0, 0, w, h);
    return canvas;
  }
  const grabFrame = (maxSide) => (cam.video.videoWidth ? drawFrame(document.createElement("canvas"), maxSide) : null);

  // Sharpness, motion and brightness of the current video frame, on a 256 px copy.
  function analyse() {
    const v = cam.video;
    if (!v.videoWidth) return null;
    if (!cam.probe) cam.probe = document.createElement("canvas");
    const c = cam.probe, W = 256, H = Math.max(16, Math.round(256 * v.videoHeight / v.videoWidth));
    if (c.width !== W || c.height !== H) { c.width = W; c.height = H; cam.prev = null; }
    const ctx = c.getContext("2d", { willReadFrequently: true });
    ctx.drawImage(v, 0, 0, W, H);
    const px = ctx.getImageData(0, 0, W, H).data;
    const gray = new Uint8Array(W * H);
    let sum = 0;
    for (let i = 0, j = 0; j < gray.length; i += 4, j++) {
      const g = (px[i] * 77 + px[i + 1] * 150 + px[i + 2] * 29) >> 8;
      gray[j] = g;
      sum += g;
    }
    // Variance of the Laplacian over the inner 80 % (frame corners are often soft).
    const x0 = Math.round(W * 0.1), y0 = Math.round(H * 0.1);
    let n = 0, m = 0, m2 = 0;
    for (let y = y0; y < H - y0; y++) {
      for (let x = x0, k = y * W + x0; x < W - x0; x++, k++) {
        const lap = 4 * gray[k] - gray[k - 1] - gray[k + 1] - gray[k - W] - gray[k + W];
        n++; m += lap; m2 += lap * lap;
      }
    }
    let motion = 0;
    if (cam.prev) {
      let d = 0;
      for (let j = 0; j < gray.length; j += 2) d += Math.abs(gray[j] - cam.prev[j]);
      motion = d / (gray.length / 2) / 255;
    }
    cam.prev = gray;
    return { sharp: n ? m2 / n - (m / n) ** 2 : 0, motion, bright: sum / gray.length };
  }

  function sample() {
    if (!cam.running || cam.paused || document.hidden) return;
    const a = analyse();
    if (!a) return;
    const now = performance.now();
    // Sensor noise also changes pixels; it is learnt (the quietest recent level) and not counted as motion.
    cam.noise = Math.min(cam.noise * 1.01 + 0.0002, Math.max(a.motion, 0.002));
    const moved = Math.max(0, a.motion - 1.5 * cam.noise - 0.004);
    cam.motion = cam.motion * 0.5 + moved * 0.5;
    cam.motionTotal += moved;
    cam.peak = Math.max(a.sharp, cam.peak * 0.985);
    cam.dark = a.bright < 28;
    cam.movingSince = cam.motion > MOVING ? cam.movingSince || now : 0;
    cam.boxes.classList.toggle("is-moving", cam.motion > MOVING);

    // The next frame to read: the sharpest since the last request (or since the view changed).
    const p = cam.pick;
    if (!p || a.sharp > p.sharp || cam.motionTotal - p.view > NEW_VIEW) {
      cam.pick = { canvas: drawFrame(p ? p.canvas : document.createElement("canvas"), cam.side),
        sharp: a.sharp, view: cam.motionTotal, since: p ? p.since : now };
    }
    // The sharpest full-size frame of the last moment, for "freeze and read in detail".
    const s = cam.still;
    if (!s || a.sharp >= s.sharp || now - s.at > 1200 || cam.motionTotal - s.view > NEW_VIEW / 2) {
      cam.still = { canvas: drawFrame(s ? s.canvas : document.createElement("canvas"), 3000),
        sharp: a.sharp, view: cam.motionTotal, at: now };
    }
    renderChip();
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

  // Power: a view that has not changed since it was read well is not read again
  // (only refreshed now and then); an unreadable still view is retried less and
  // less often. Any movement starts reading again at full speed.
  const STILL = 0.03;          // accumulated motion below which the camera sees the same view
  const REFRESH_GOOD = 6000;   // ms between re-reads of a well-read still view
  function idleWait(now) {
    const last = cam.lastSent;
    if (!last || cam.motionTotal - last.view >= STILL) return 0;
    const wait = last.good ? REFRESH_GOOD : last.backoff;
    return Math.max(0, wait - (now - last.at));
  }

  async function loop() {
    while (cam.running) {
      const p = cam.pick;
      const now = performance.now();
      // Wait (briefly) for a sharp frame: blurred frames give wrong letters.
      if (!p || cam.paused || document.hidden || (p.sharp < 0.55 * cam.peak && now - p.since < 650)) {
        await sleep(50);
        continue;
      }
      cam.idle = idleWait(now) > 0;
      if (cam.idle) {
        await sleep(80);
        continue;
      }
      cam.pick = null;
      const blob = await new Promise((r) => p.canvas.toBlob(r, "image/jpeg", 0.88));
      if (!blob || !cam.running) continue;
      cam.busy = true;
      camChip(t("cameraReading"), "busy");
      const started = performance.now();
      try {
        const body = new FormData();
        body.append("file", blob, "frame.jpg");
        body.append("lang", el.lang.value);
        body.append("engine", el.engineSel.value);
        if (cam.script) body.append("script", cam.script);
        const res = await fetch("/api/live", { method: "POST", body });
        const data = await res.json();
        if (res.ok && cam.running) {
          showLive(data, p.view);
          const good = data.word_count > 0 && data.mean_confidence >= 80;
          const sameView = cam.lastSent && cam.motionTotal - cam.lastSent.view < STILL;
          const backoff = good ? 0 : sameView ? Math.min(2500, (cam.lastSent.backoff || 250) * 1.6) : 250;
          cam.lastSent = { view: p.view, at: performance.now(), good, backoff };
        }
      } catch { /* a dropped frame is fine; the next one follows */ }
      cam.busy = false;
      // Frame size follows the speed of this computer: larger frames read smaller text.
      cam.latency = cam.latency ? cam.latency * 0.7 + (performance.now() - started) * 0.3 : performance.now() - started;
      cam.side = cam.latency > 1600 ? 1120 : cam.latency < 700 ? 1600 : 1440;
      await sleep(40);
    }
  }

  function showLive(data, view) {
    const text = (data.text || "").trim();
    const score = data.mean_confidence * Math.log1p(data.word_count);
    const sameView = cam.shown && Math.abs(view - cam.shown.view) < NEW_VIEW;
    if (!text || data.mean_confidence < 50) {
      if (++cam.emptyFrames > 3 && !sameView) {
        cam.boxes.replaceChildren();
        cam.shown = null;
        cam.script = null;
        camChip(t("cameraNothing"));
      } else if (cam.shown) camChip(cam.shownChip, "ok");
      return;
    }
    cam.emptyFrames = 0;
    if (sameView && score < cam.shown.score * 0.85) {
      camChip(cam.shownChip, "ok");  // a weaker reading of the same view: keep the better one
      return;
    }
    layoutBoxes();
    const { width: W, height: H } = data.image_size;
    cam.boxes.replaceChildren(...data.words.filter((w) => w.conf >= 45).map((w) => {
      const i = document.createElement("i");
      i.dataset.level = w.conf >= 70 ? "hi" : "lo";
      Object.assign(i.style, { left: `${(w.x / W) * 100}%`, top: `${(w.y / H) * 100}%`,
        width: `${(w.w / W) * 100}%`, height: `${(w.h / H) * 100}%` });
      return i;
    }));
    cam.lastText = text;
    cam.lastLang = data.language || "";
    // A confident reading tells the writing system; the next frames are read with its models.
    if (data.mean_confidence >= 70) cam.script = data.script && data.script !== "Latin" ? data.script : null;
    cam.text.textContent = text;
    cam.shown = { score, view };
    const named = [data.script_name && data.script_name[ui], data.language_name && data.language_name[ui]]
      .filter(Boolean).join(" · ");
    cam.shownChip = t("cameraLines", { n: text.split("\n").length, c: Math.round(data.mean_confidence) })
      + (named ? ` · ${named}` : "");
    camChip(cam.shownChip, "ok");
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
    cam.lastText = "";
    cam.boxes.replaceChildren();
    cam.dialog.showModal();
    await startCamera(store.get("litera.camera", null));
  }

  function closeCamera() {
    if (speech.button === cam.speakBtn) stopSpeaking();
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
  cam.speakBtn.addEventListener("click", () => speak(cam.lastText, cam.lastLang, cam.speakBtn));
  // Several frames of a still view averaged into one: sensor noise (grain in dim
  // light) falls by about the square root of the number of frames, the text does
  // not move. Stops early, keeping what it has, if the camera moves.
  async function burstFrame(count = 6) {
    const v = cam.video;
    if (!v.videoWidth || cam.paused || cam.motion > MOVING / 3) return null;
    const acc = drawFrame(document.createElement("canvas"), 3000);
    const ctx = acc.getContext("2d");
    let n = 1;
    for (let i = 1; i < count; i++) {
      await new Promise((r) => requestAnimationFrame(() => setTimeout(r, 30)));
      const a = analyse();
      if (!a || a.motion > 0.02) break;
      ctx.globalAlpha = 1 / (n + 1);  // running mean: new frame weighted 1/(n+1)
      ctx.drawImage(v, 0, 0, acc.width, acc.height);
      n++;
    }
    ctx.globalAlpha = 1;
    return n >= 3 ? acc : null;
  }

  $("#camera-capture").addEventListener("click", async () => {
    // A noise-free average of a still view; otherwise the sharpest frame of the
    // last moment, unless the view has changed since.
    const s = cam.still;
    const recent = s && !cam.paused && performance.now() - s.at < 1500 && cam.motionTotal - s.view < NEW_VIEW / 2;
    const frame = (await burstFrame()) || (recent ? s.canvas : grabFrame(3000));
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
  // QR codes come as pictures (PNG), drawn pixel for pixel.
  function showQr(box, src, url) {
    box.replaceChildren();
    if (!src) return;
    const img = new Image();
    img.src = src;
    img.alt = url ? `QR: ${url}` : "QR";
    img.width = img.height = 260;
    box.append(img);
  }
  async function refreshPhone() {
    try {
      const info = await fetch("/api/network", { cache: "no-store" }).then((r) => r.json());
      // The phone app (reads on the phone itself) comes first; the desktop can
      // also open itself to the local network.
      const appUrl = info.local ? info.url : info.app_url;
      const appQr = info.local ? info.qr : info.app_qr;
      $("#phone-app").hidden = !appUrl;
      showQr($("#phone-app-img"), appQr, appUrl);
      $("#phone-app-url").textContent = appUrl || "";
      $("#phone-app-url").href = appUrl || "#";
      $("#phone-app p").textContent = info.local ? t("phoneAppHere") : t("phoneAppText");
      if (info.local) return;
      phone.toggle.checked = info.lan;
      phone.qr.hidden = !info.url;
      showQr($("#phone-qr-img"), info.qr, info.url);
      $("#phone-url").textContent = info.url || "";
      $("#phone-url").href = info.url || "#";
      phone.status.textContent = info.lan && !info.url ? t("phoneOffline") : "";
      phone.toggle.disabled = !["127.0.0.1", "localhost", "[::1]"].includes(location.hostname);
      if (phone.toggle.disabled) phone.status.textContent = t("phoneNotHere");
      if (info.lan) $("#phone-lan-box").open = true;
    } catch { phone.status.textContent = t("errOffline"); }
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
  if ("serviceWorker" in navigator && window.isSecureContext) navigator.serviceWorker.register("sw.js").catch(() => {});

  applyStrings();
  showRate();
  applyTheme(themeChoice);
  setStatus(t("ready"));
  renderHistory();
  loadLanguages();
  loadSamples();
})();
