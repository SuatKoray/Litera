/*
 * Restoring Turkish letters (ç ğ ı ö ş ü) the recogniser missed ("yaziları"
 * -> "yazıları"). Port of litera/core/turkish.py: a list of ~220,000 Turkish
 * word forms (from Tesseract's Turkish model) and vowel harmony. Words that
 * already are valid Turkish and ambiguous cases (kas / kaş) stay unchanged.
 */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.LiteraTurkish = api;
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  const FOLD = { "ç": "c", "ğ": "g", "ı": "i", "ö": "o", "ş": "s", "ü": "u", "â": "a", "î": "i", "û": "u" };
  const fold = (w) => w.replace(/[çğıöşüâîû]/g, (c) => FOLD[c]);
  const lowerTr = (w) => w.replace(/I/g, "ı").replace(/İ/g, "i").toLowerCase();
  const upperTr = (w) => w.replace(/i/g, "İ").replace(/ı/g, "I").toUpperCase();
  const WORD = /[A-Za-zÇĞİÖŞÜçğıöşüÂÎÛâîû]+/g;
  const BACK = new Set("aıou"), FRONT = new Set("eiöü");
  const isVowel = (c) => BACK.has(c) || FRONT.has(c);
  const MIN_STEM = 3;

  const turkishCount = (w) => [...w].filter((c) => "çğıöşü".includes(c)).length;
  function disharmony(w) {
    const v = [...w].filter(isVowel);
    let n = 0;
    for (let i = 1; i < v.length; i++) if (BACK.has(v[i - 1]) !== BACK.has(v[i])) n++;
    return n;
  }
  function harmonize(stem, suffix) {
    let last = null;
    for (const c of [...stem].reverse()) if (isVowel(c)) { last = c; break; }
    let out = "";
    for (let c of suffix) {
      if ((c === "i" || c === "ı") && last !== null) c = BACK.has(last) ? "ı" : "i";
      else if ((c === "u" || c === "ü") && last !== null) c = BACK.has(last) ? "u" : "ü";
      if (isVowel(c)) last = c;
      out += c;
    }
    return out;
  }

  const PREFER_WORDS = `için çok şey şeyi şeyler şu şunu şimdi şöyle böyle işte iş işler işleme değil değiliz çünkü
    artık sıra şarj şehir kişi kişiler başka başladı aşk şekil şekilde düşün düşünce
    güzel gün günü bugün yarın dün hiç hiçbir niçin neşe kış yaş yaşam doğru doğal
    ağaç öğrenci öğretmen ödev sınav sınıf soru sorun okul kitap yazı yazılı ışık karşı
    teşekkür lütfen hoşça hoş geldiniz görüşürüz merhaba sevgi şarkı müzik çalış çalışma`.split(/\s+/);
  const PREFER = new Map(PREFER_WORDS.map((w) => [fold(w), w]));

  /** words: the word list (array of lower-case Turkish words). */
  function createRestorer(list) {
    const words = new Set(list);
    const variants = new Map();
    for (const w of words) {
      const k = fold(w);
      if (k !== w) {
        const v = variants.get(k);
        if (v) v.push(w); else variants.set(k, [w]);
      }
    }
    const unique = new Map(), best = new Map();
    const rank = (f) => [disharmony(f), -turkishCount(f)];
    const less = (a, b) => a[0] < b[0] || (a[0] === b[0] && a[1] < b[1]);
    for (const [k, forms] of variants) {
      if (forms.length === 1) { unique.set(k, forms[0]); best.set(k, forms[0]); continue; }
      const ranked = forms.slice().sort((a, b) => { const ra = rank(a), rb = rank(b); return ra[0] - rb[0] || ra[1] - rb[1]; });
      if (less(rank(ranked[0]), rank(ranked[1]))) best.set(k, ranked[0]);
    }

    function restoreWord(word) {
      if ([...word].length < 2) return word;
      const low = lowerTr(word);
      const key = fold(low);
      let restored = PREFER.has(key) && PREFER.get(key) !== low ? PREFER.get(key) : null;
      if (restored === null && words.has(low)) {
        let variant = unique.get(key) || best.get(key);
        // One switch is enough when the harmonious spelling has two or more Turkish
        // letters the reading lacks ("yapilmistir" -> "yapılmıştır"; not "Ali" -> "Alı").
        let better = !!variant && variant !== low && disharmony(variant) === 0 &&
          (disharmony(low) >= 2 || (disharmony(low) === 1 && turkishCount(variant) - turkishCount(low) >= 2));
        if (!better && disharmony(low) === 1) {
          for (let cut = low.length - 1; cut > 3; cut--) {
            const stem = low.slice(0, cut);
            if (words.has(stem) && disharmony(stem) === 0) {
              const candidate = stem + harmonize(stem, low.slice(cut));
              if (candidate !== low && words.has(candidate) && disharmony(candidate) === 0) { variant = candidate; better = true; }
              break;
            }
          }
        }
        if (!better) return word;
        restored = variant;
      }
      if (restored === null) restored = unique.get(key) || best.get(key) || null;
      if (restored === null) {
        for (let cut = key.length - 1; cut >= MIN_STEM; cut--) {
          const head = key.slice(0, cut);
          const stem = words.has(head) ? head : unique.get(head);
          if (stem) { restored = stem + harmonize(stem, low.slice(cut)); break; }
        }
      }
      if (restored === null || restored === low) return word;
      // Turkish letters the reader did write stay (a capital I may be İ).
      const orig = [...word], rest = [...restored];
      for (let i = 0; i < orig.length; i++) {
        if ("çğıöşüÇĞİÖŞÜ".includes(orig[i]) && lowerTr(orig[i]) !== rest[i]) return word;
      }
      if (word === word.toUpperCase() && word !== word.toLowerCase()) return upperTr(restored);
      if (word[0] !== word[0].toLowerCase()) return upperTr(restored[0]) + restored.slice(1);
      return restored;
    }

    return {
      restoreWord,
      restore: (text) => text.replace(WORD, (m) => restoreWord(m)),
      size: words.size,
      words, unique,
      /** Is this a Turkish word, possibly written without its Turkish letters? */
      knows: (w) => { const low = lowerTr(w); return words.has(low) || unique.has(fold(low)) || best.has(fold(low)); },
    };
  }

  return { createRestorer, fold, lowerTr, upperTr, disharmony, harmonize };
});
