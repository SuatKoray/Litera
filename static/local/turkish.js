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
      const whole = [...(stem + out)];
      if ((c === "i" || c === "ı") && ["da", "de", "ta", "te"].includes(whole.slice(-3, -1).join("")) && whole[whole.length - 1] === "k") {
        c = "i";  // "-daki" keeps its i: "kitaplarımızdakiler"
      } else if ((c === "i" || c === "ı") && last !== null) c = BACK.has(last) ? "ı" : "i";
      else if ((c === "u" || c === "ü") && last !== null) c = BACK.has(last) ? "u" : "ü";
      if (isVowel(c)) last = c;
      out += c;
    }
    return out;
  }

  const PREFER_WORDS = `için çok şey şeyi şeyler şunu şimdi şöyle böyle işte iş işler işleme değil değiliz çünkü
    artık sıra şarj şehir kişi kişiler başka başladı aşk şekil şekilde düşün düşünce
    güzel gün günü bugün yarın dün hiç hiçbir niçin neşe kış yaşam doğru doğal
    ağaç öğrenci öğretmen ödev sınav sınıf soru sorun okul kitap yazı yazılı ışık karşı
    teşekkür lütfen hoşça hoş geldiniz görüşürüz merhaba sevgi şarkı müzik çalış çalışma`.split(/\s+/);
  const PREFER = new Map(PREFER_WORDS.map((w) => [fold(w), w]));

  // A spelling wins over the one read when it is used this many times as often,
  // and over one with Turkish letters the reader wrote (öldü / oldu) only by far.
  const SWITCH = 5, SWITCH_AWAY = 20, MIN_USE = 20;
  const SWITCH_SHORT = 8;  // two-letter words: "su" (water) stays, though "şu" is used 5.7 times as often
  // The speller: an unknown word one letter away from a common one ("zoman" ->
  // "zaman", "dinya" -> "dünya"), when that one is used this often and this many
  // times as often as any other one letter away. As turkish.py.
  const SPELL_MIN = 30, SPELL_LEAD = 3, SPELL_LEN = 4;
  // A word in common Turkish use (OpenSubtitles counts), for naming the language.
  // An English word ("stay", "never") may still turn up in Turkish subtitles a few hundred times.
  const COMMON_USE = 100, VERY_COMMON_USE = 5000, ENGLISH_MAX_USE = 2000;
  const ALPHABET = "abcdefghijklmnopqrstuvwxyz";
  // Turkish suffixes after a known stem: "kitap|larımızdan".
  const SUFFIX_RUN = /^(?:l[ae]r|[iı]m[iı]z|[uü]m[uü]z|s[iı]n[iı]z|[iıuü]n|[iıuü]m|[iıuü]n[iıuü]z|[dt][ae]n?|[nyşs]?[iıuü]|[nys]?[ae]|[dt][iıuü][rk]?|[ln][ae]|c[iıuü]|ç[iıuü]|l[iıuü]k|s[iıuü]z|m[ae]k|y[ae]n|k[iıuü]|y[iıuü]|[dt][iıuü]ğ[iıuü]|y[oö]r|m[iıuü]ş|c[ae]k|ken|[iıuü]r|[ae]r|m[ae]|y[ae]|y[ae]c[ae]k|[iıuü]yor|yl[ae]|[dt][iıuü]r)+$/u;

  /** Unaccented forms one deletion, insertion, change or swap away. */
  function edits(key) {
    const out = new Set(), k = [...key];
    for (let i = 0; i <= k.length; i++) {
      const a = k.slice(0, i).join(""), b = k.slice(i);
      if (b.length) {
        const rest = b.slice(1).join("");
        out.add(a + rest);
        for (const c of ALPHABET) out.add(a + c + rest);
      }
      if (b.length > 1) out.add(a + b[1] + b[0] + b.slice(2).join(""));
      for (const c of ALPHABET) out.add(a + c + b.join(""));
    }
    out.delete(key);
    return out;
  }

  /** tr_freq.txt.gz's text: words from the most to the least used; "#n" starts those used ~2^(n/2) times. */
  function readFrequency(text) {
    const freq = new Map(), forms = new Map();
    let level = 0;
    for (const t of text.split(/\s+/)) {
      if (!t) continue;
      if (t[0] === "#") { level = 2 ** (Number(t.slice(1)) / 2); continue; }
      freq.set(t, level);
      const k = fold(t), f = forms.get(k);
      if (f) f.push(t); else forms.set(k, [t]);
    }
    return { freq, forms };
  }

  /**
   * words: the word list (array of lower-case Turkish words). frequency: the
   * text of tr_freq.txt.gz; english: a Set of English words (both optional).
   */
  function createRestorer(list, { frequency = null, english = null } = {}) {
    const words = new Set(list);
    const use = frequency ? readFrequency(frequency) : { freq: new Map(), forms: new Map() };
    let eng = english || new Set();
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

    /** Would the candidate take away a Turkish letter the reader wrote? (A capital I may be İ or I.) */
    function takesAway(word, candidate) {
      const o = [...word], r = [...candidate];
      for (let i = 0; i < o.length && i < r.length; i++) {
        if ("çğıöşüÇĞİÖŞÜ".includes(o[i]) && lowerTr(o[i]) !== r[i]) return true;
      }
      return false;
    }

    /** An English word in capitals on a Turkish sign ("STATION", "ACTIVE") keeps its I. */
    function englishInCapitals(word, low, restored) {
      const a = [...low], b = [...restored];
      if (!word.includes("I") || a.length !== b.length || !eng.has(restored)) return false;
      for (let i = 0; i < a.length; i++) if (a[i] !== b[i] && !(a[i] === "ı" && b[i] === "i")) return false;
      return (use.freq.get(restored) || 0) < 1000;
    }

    /**
     * The spelling chosen by how often each is used: the one read, a more common
     * one ("sise" -> "şişe", "IÇIN" -> "için"), or null when none is common enough.
     */
    function byUse(word, low, key) {
      const spellings = use.forms.get(key);
      if (!spellings) return null;
      let best = null, bestUsed = -1;
      for (const f of spellings) {
        const u = use.freq.get(f);
        if (u > bestUsed || (u === bestUsed && f === low)) { best = f; bestUsed = u; }
      }
      const used = use.freq.get(low) || 0;
      if (best === low) return low;
      const need = takesAway(word, best) ? SWITCH_AWAY : [...low].length > 2 ? SWITCH : SWITCH_SHORT;
      if (bestUsed >= Math.max(need * used, MIN_USE)) return englishInCapitals(word, low, best) ? low : best;
      return used ? low : null;
    }

    /** The common word one letter away from an unknown one, or null. */
    function spell(key) {
      if ([...key].length < SPELL_LEN) return null;
      const best = new Map();
      for (const e of edits(key)) {
        for (const f of use.forms.get(e) || []) {
          const u = use.freq.get(f), b = best.get(e);
          if (!b || u > b[0] || (u === b[0] && f > b[1])) best.set(e, [u, f]);
        }
      }
      if (!best.size) return null;
      const ranked = [...best.values()].sort((a, b) => b[0] - a[0] || (b[1] > a[1] ? 1 : b[1] < a[1] ? -1 : 0));
      if (ranked[0][0] < SPELL_MIN || (ranked.length > 1 && ranked[0][0] < SPELL_LEAD * ranked[1][0])) return null;
      return ranked[0][1];
    }

    /** A known stem of 4+ letters followed only by Turkish suffixes: a word, if a rare one. */
    function inflected(low) {
      const l = [...low];
      for (let cut = l.length - 1; cut > 3; cut--) {
        const stem = l.slice(0, cut).join("");
        if ((words.has(stem) || use.freq.has(stem)) && SUFFIX_RUN.test(l.slice(cut).join(""))) return true;
      }
      return false;
    }

    /**
     * Shares of the letters (in words of 3+ letters) in common Turkish words, and in
     * English words not common in Turkish. As word_shares in turkish.py.
     */
    function wordShares(text, enOnly = new Set()) {
      let tr = 0, en = 0, total = 0;
      for (const t of text.match(/\p{L}+/gu) || []) {
        const n = [...t].length;
        if (n < 3) continue;
        const low = lowerTr(t);
        let used = 0;
        for (const f of use.forms.get(fold(low)) || []) used = Math.max(used, use.freq.get(f));
        total += n;
        if (enOnly.has(low)) en += n;  // English function words are common in Turkish subtitles too ("you")
        else if (used >= COMMON_USE && (!eng.has(low) || used >= VERY_COMMON_USE)) tr += n;
        else if (eng.has(low) && used < ENGLISH_MAX_USE) en += n;
      }
      return total ? [tr / total, en / total] : [0, 0];
    }

    function cased(word, restored) {
      if (word === word.toUpperCase() && word !== word.toLowerCase()) return upperTr(restored);
      if (word[0] !== word[0].toLowerCase()) return upperTr(restored[0]) + restored.slice(1);
      return restored;
    }

    function restoreWord(word) {
      if ([...word].length < 2) return word;
      const low = lowerTr(word);
      const key = fold(low);
      let restored = PREFER.has(key) && PREFER.get(key) !== low ? PREFER.get(key) : null;
      if (restored === null) {
        const chosen = byUse(word, low, key);
        if (chosen === low) return word;
        if (chosen !== null) return cased(word, chosen);
        if (eng.has(low)) return word;  // an English word ("generative"), and no Turkish spelling of it in use
        if (!use.forms.has(key) && !words.has(low) && !words.has(key) && !unique.has(key) && !inflected(low)) {
          const spelled = spell(key);
          if (spelled !== null) return cased(word, spelled);
        }
      }
      if (restored === null && !words.has(low) && words.has(key)) restored = key;  // "BISIKLET": the capital I's were İ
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
      if (englishInCapitals(word, low, restored)) return word;
      return cased(word, restored);
    }

    return {
      restoreWord,
      restore: (text) => text.replace(WORD, (m) => restoreWord(m)),
      size: words.size,
      words, unique,
      useEnglish: (set) => { eng = set; },
      wordShares,
      /** Is this a Turkish word, possibly written without its Turkish letters? */
      knows: (w) => { const low = lowerTr(w); return words.has(low) || unique.has(fold(low)) || best.has(fold(low)); },
    };
  }

  return { createRestorer, fold, lowerTr, upperTr, disharmony, harmonize };
});
