/*
 * Word knowledge for Latin-script readings: which language the words are
 * (Turkish or English word lists), word gaps the recogniser lost
 * ("Yazarlarbukoşulların" -> "Yazarlar bu koşulların") and letters of other
 * alphabets in Turkish text ("Deșifreleme", "FELSEFÍ").
 *
 * evidence and splitText are ports of litera/core/wordsplit.py; the word
 * lists are the desktop app's (from Tesseract's Turkish and English models).
 */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.LiteraWords = api;
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  const SHORT = {
    tur: new Set(("bu şu ve de da ki mi mı mu mü ne en ya ile bir her ben sen biz siz onu ona var yok çok az iki üç beş on " +
      "yüz bin gün yıl ay su iş ev yer şey sağ sol ön son ilk tek ama hem hiç pek göz yol kim dün ise yeni eski olan gibi").split(" ")),
    eng: new Set(("a i an of to in on at by is it be we he me my no so do go up us or as if am the and for you are was his " +
      "her our its not but all can has had one two few new with").split(" ")),
  };
  const MIN_LEN = 10;
  const SUFFIXES = new RegExp("^(?:" + [
    "l[ae]r", "[ıiuü]?n?[ıiuü]n", "n?[dt][ae]n?", "n?[dt][ae]ki", "[yn]?[ae]", "[ys]?[ıiuü]", "[ıiuü]?m[ıiuü]z",
    "[ıiuü]n[ıiuü]z", "[ıiuü]?m", "s[ıiuü]", "m[ıiuü]ş", "[dt][ıiuü]r", "[ıiuü]l", "[ıiuü]n", "m[ae]k?", "m[ae]s[ıiuü]",
    "[dt][ıiuü]k?", "[ıiuü]?yor", "[ya]?[ae]c[ae]k", "[ae]r", "[ıiuü]r", "l[ae]", "[cç][ae]", "l[ıiuü]k", "s[ıiuü]z",
    "[cç][ıiuü]", "ken", "[ıiuü]?p", "[ae]r[ae]k", "y?[ae]n", "[ıiuü]ş", "[ıiuü]?ş", "[cç][ıiuü]k", "l[ıiuü]", "m[ae]z",
    "[ıiuü]?k", "[ıiuü]?l[ae]r", "sin", "s[ıiuü]n", "y[ıiuü]z", "d[ıiuü]m", "t[ıiuü]", "[ıiuü]t", "t",
  ].join("|") + ")+$");
  const TOKEN = /\p{L}+/gu;
  const EN_SPELLING = /[qwx]|th|sh|ch|ph|gh|ck|ee|oo|ou|ea|(?:ing|ed|ly|ry|tion|ness|ment|ous|ght)$|[bcdfghklmnprstvz]y$/;
  const TR_SPELLING = /[çğıöşüâî]|(?:lar|ler|dır|dir|dur|dür|yor|mak|mek|sız|siz|lık|lik)$/;
  const VOWEL = /[aeıioöuüyâîû]/;

  // Letters of other Latin alphabets the recogniser writes in Turkish words,
  // with the Turkish letters they can stand for (the first is the default).
  const FOREIGN = {
    "ș": "ş", "Ș": "Ş", "ţ": "t", "ț": "t", "Ț": "T", "ə": "ae", "Ə": "AE", "í": "iı", "Í": "İI", "ì": "iı", "Ì": "İI",
    "ú": "üu", "Ú": "ÜU", "ù": "üu", "Ù": "ÜU", "û": "üu", "ó": "öo", "Ó": "ÖO", "ò": "öo", "õ": "öo", "á": "a", "à": "a",
    "ä": "a", "ã": "a", "é": "e", "è": "e", "ë": "e", "ê": "e", "ñ": "n", "ś": "ş", "Ś": "Ş", "ź": "z", "ł": "l",
    "ū": "üu", "ō": "öo", "ā": "a",
    // The breve of ğ read as a caron or an accent ("DOČAL", "AYIŞIĆI"), and ş read as §.
    "Č": "ĞÇ", "č": "ğç", "Ć": "ĞÇ", "ć": "ğç", "Ǧ": "Ğ", "ǧ": "ğ", "Ĝ": "Ğ", "ĝ": "ğ", "§": "şŞ",
    "ô": "öo", "Ô": "ÖO", "ï": "iı", "Ï": "İI",
  };
  const FOREIGN_RE = new RegExp(`[${Object.keys(FOREIGN).join("")}]`, "u");
  // Digits read inside a word ("İNGİLİ2", "bayram1mız"): the letters they resemble.
  const DIGIT_LETTERS = { "0": "oO", "1": "ıiIİl", "2": "zZ", "3": "eE", "4": "aA", "5": "sşSŞ", "6": "ğG", "8": "bB", "9": "gğ" };
  const MIXED = /[\p{L}\p{Nd}]*(?:\p{L}[\p{Nd}§]|[\p{Nd}§]\p{L})[\p{L}\p{Nd}]*/gu;
  const isLetter = (c) => /\p{L}/u.test(c);
  const isUpper = (c) => c !== c.toLowerCase() && c === c.toUpperCase();
  const isLower = (c) => c !== c.toUpperCase() && c === c.toLowerCase();

  /**
   * lists: {tur: [...], eng: [...]} (lower case); turkish: a restorer from
   * turkish.js (word list, spellings without Turkish letters).
   */
  function createWordTools(lists, turkish) {
    const T = typeof LiteraTurkish !== "undefined" ? LiteraTurkish : require("./turkish.js");
    const lower = (w, lang) => (lang === "tur" ? T.lowerTr(w) : w.toLowerCase());
    const lexicon = {
      tur: turkish ? turkish.words : new Set((lists.tur || []).map((w) => lower(w, "tur"))),
      eng: new Set((lists.eng || []).map((w) => w.toLowerCase())),
    };
    if (turkish && turkish.useEnglish) turkish.useEnglish(lexicon.eng);  // English words in capitals keep their I
    const foldedTur = (w) => !!turkish && turkish.unique.has(T.fold(w));

    const glued = (p, lang) => { const a = [...p]; for (let i = 1; i < a.length; i++) if (SHORT[lang].has(a.slice(0, i).join("")) && SHORT[lang].has(a.slice(i).join(""))) return true; return false; };

    function known(piece, lang) {
      const n = [...piece].length;
      if (n < (lang === "tur" ? 4 : 3) && !SHORT[lang].has(piece)) return false;
      if (lang === "eng" && !SHORT[lang].has(piece) && n <= 6 && glued(piece, lang)) return false;
      if (!SHORT[lang].has(piece) && !VOWEL.test(piece)) return false;
      if (lexicon[lang].has(piece)) return true;
      return lang === "tur" && foldedTur(piece);
    }

    function inflected(low) {
      const a = [...low], folded = [...T.fold(low)];
      for (let cut = a.length - 1; cut > 3; cut--) {
        const stem = a.slice(0, cut).join("");
        if ((lexicon.tur.has(stem) || foldedTur(stem)) && SUFFIXES.test(folded.slice(cut).join(""))) return true;
      }
      return false;
    }

    function splitWord(word, lang) {
      const low = lower(word, lang);
      const w = [...word], l = [...low];
      if (w.length < MIN_LEN || !lexicon[lang].size || l.length !== w.length || known(low, lang)) return word;
      if (lang === "tur" && (foldedTur(low) || inflected(low) || lexicon.eng.has(word.toLowerCase()))) return word;  // an English term in Turkish text
      const n = l.length;
      const best = new Array(n + 1).fill(null);
      best[0] = { cost: [0, 0], pieces: 0, cuts: [] };
      for (let i = 1; i <= n; i++) {
        for (let j = Math.max(0, i - 24); j < i; j++) {
          if (!best[j]) continue;
          const piece = l.slice(j, i).join("");
          if (!known(piece, lang)) continue;
          // Fewest pieces, then longer, more even pieces: "send the slides to", not "send thes lid esto".
          const cost = [best[j].cost[0] + 1, best[j].cost[1] - (i - j) * (i - j)];
          if (!best[i] || cost[0] < best[i].cost[0] || (cost[0] === best[i].cost[0] && cost[1] < best[i].cost[1])) {
            best[i] = { cost, pieces: best[j].pieces + 1, cuts: [...best[j].cuts, i] };
          }
        }
      }
      const b = best[n];
      if (!b || b.pieces < 2 || b.pieces > Math.max(2, Math.floor(n / 3))) return word;
      const cuts = [0, ...b.cuts];
      return cuts.slice(1).map((c, k) => w.slice(cuts[k], c).join("")).join(" ");
    }

    function splitText(text, lang) {
      if (!lexicon[lang] || !lexicon[lang].size) return text;
      return text.replace(TOKEN, (m) => splitWord(m, lang));
    }

    /** "tur" or "eng" when the words of the text clearly belong to that language. */
    function evidence(text) {
      const tokens = (text.match(TOKEN) || []).filter((t) => { const n = [...t].length; return n >= 3 && n < MIN_LEN; });
      // A single word of 4+ letters can tell ("ÇIKIŞ", "EXIT"), when only one list has it.
      if (!tokens.length || (tokens.length === 1 && [...tokens[0]].length < 4)) return null;
      let tr = 0, en = 0, total = 0;
      for (const t of tokens) {
        const n = [...t].length;
        total += n;
        const lowTr = T.lowerTr(t);
        if (lexicon.tur.has(lowTr) || foldedTur(lowTr)) tr += n;
        if (lexicon.eng.has(t.toLowerCase())) en += n;
      }
      if (tr >= 0.5 * total && tr > 1.2 * en) return "tur";
      if (en >= 0.5 * total && en > 1.2 * tr) return "eng";
      // Both lists know the words (the Turkish one is from the web and holds many
      // English words): spelling decides, as wordsplit.evidence.
      const enO = tokens.filter((t) => EN_SPELLING.test(t.toLowerCase())).length;
      const trO = tokens.filter((t) => TR_SPELLING.test(T.lowerTr(t))).length;
      if (en >= 0.5 * total && enO > trO) return "eng";
      if (tr >= 0.5 * total && trO > enO) return "tur";
      return null;
    }

    /** Letters of other alphabets in Turkish words, put back as the Turkish letter that makes a word. */
    function digits(w) {
      const chars = [...w];
      const letters = chars.filter(isLetter).length;
      if (letters < 3 || letters < chars.length - 2) return w;  // a code or a number with a unit ("A101", "5kg")
      let options = [""];
      for (const ch of chars) {
        const alt = DIGIT_LETTERS[ch] || FOREIGN[ch] || ch;
        options = options.flatMap((o) => [...alt].map((a) => o + a)).slice(0, 64);
      }
      const found = turkish && options.find((o) => turkish.knows(o));
      if (!found) return w;
      return chars.every((c) => !isLetter(c) || isUpper(c)) ? T.upperTr(found) : found;
    }

    // A sign in capitals with dotted capitals read as small i ("GiRişi", "SANDViÇ").
    function capitals(w) {
      const chars = [...w];
      const upper = chars.filter(isUpper).length;
      const small = chars.filter(isLower);
      if (upper >= 2 && chars.slice(1).some(isUpper) && small.every((c) => "iışçöüğ".includes(c)) &&
          turkish && turkish.knows(T.upperTr(w))) return T.upperTr(w);
      return w;
    }

    function fixLetters(text) {
      text = text.replace(MIXED, digits);
      text = text.replace(/[\p{L}$]+/gu, (word) => {
        let w = word;
        if (/^\$\p{Ll}/u.test(w)) w = "Ş" + w.slice(1);  // "$iir": a handwritten Ş
        if (!FOREIGN_RE.test(w)) return w;
        let options = [""];
        for (const ch of w) {
          const alt = FOREIGN[ch] || ch;
          options = options.flatMap((o) => [...alt].map((a) => o + a)).slice(0, 16);
        }
        const hit = turkish && options.find((o) => turkish.knows(o));
        return hit || options[0];
      });
      return text.replace(/\p{L}+/gu, capitals);
    }

    return { evidence, splitText, splitWord, fixLetters, lexicon };
  }

  return { createWordTools };
});
