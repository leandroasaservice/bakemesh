/* The portal's search, the same as `python -m meshportal search` (door 4).
 *
 * A search is split into tokens and folded exactly as SQLite's `unicode61` tokenizer does (the table in
 * unicode61.js, probed from SQLite), each token stemmed with a port of SQLite FTS5's `porter` tokenizer
 * (ext/fts5/fts5_tokenize.c, SQLite 3.49.1), then
 * ranked with FTS5's bm25() (k1 1.2, b 0.75, every column weight 1) over the terms FTS5 itself stored for each
 * field. Every word must match. Equal scores are ordered by id, then version. No DOM: Node runs this file in the
 * parity test (meshportal/tests/test_portal_script.py).
 */
(function (global) {
  "use strict";

  const PORTER_MAX_TOKEN = 64; // FTS5_PORTER_MAX_TOKEN: longer tokens, and those under 3 bytes, pass through
  const TOKEN_CHARS = global.Unicode61.tokenChars; // sorted inclusive ranges, flattened
  const FOLD = new Map();
  for (let i = 0; i < global.Unicode61.fold.length; i += 2) FOLD.set(global.Unicode61.fold[i], global.Unicode61.fold[i + 1]);

  /* --- the porter stemmer, on the token's UTF-8 bytes as the C code works ---------------------------------------- */

  function isVowel(c, yIsVowel) {
    return c === "a" || c === "e" || c === "i" || c === "o" || c === "u" || (yIsVowel && c === "y");
  }

  // fts5PorterGobbleVC: the index just past the first vowel-consonant pair at z[off..off+n), or 0.
  function gobbleVC(z, off, n, prevCons) {
    let cons = prevCons;
    let i;
    for (i = 0; i < n; i++) {
      cons = !isVowel(z[off + i], cons);
      if (!cons) break;
    }
    for (i++; i < n; i++) {
      cons = !isVowel(z[off + i], cons);
      if (cons) return i + 1;
    }
    return 0;
  }

  function mGt0(z, n) {
    return gobbleVC(z, 0, n, false) !== 0;
  }

  function mGt1(z, n) {
    const k = gobbleVC(z, 0, n, false);
    return k !== 0 && gobbleVC(z, k, n - k, true) !== 0;
  }

  function mEq1(z, n) {
    const k = gobbleVC(z, 0, n, false);
    return k !== 0 && gobbleVC(z, k, n - k, true) === 0;
  }

  // (*o): the stem ends consonant-vowel-consonant, the last not w, x or y.
  function oStar(z, n) {
    const last = z[n - 1];
    if (last === "w" || last === "x" || last === "y") return false;
    let mask = 0;
    let cons = false;
    for (let i = 0; i < n; i++) {
      cons = !isVowel(z[i], cons);
      mask = ((mask << 1) + (cons ? 1 : 0)) & 0xffff;
    }
    return (mask & 0x0007) === 0x0005;
  }

  function mGt1SorT(z, n) {
    return (z[n - 1] === "s" || z[n - 1] === "t") && mGt1(z, n);
  }

  // (*v*): y counts as a vowel anywhere but the first letter, as fts5Porter_Vowel has it.
  function hasVowel(z, n) {
    for (let i = 0; i < n; i++) {
      if (isVowel(z[i], i > 0)) return true;
    }
    return false;
  }

  // Each step is the generated switch of fts5_tokenize.c: the first suffix that matches (the word longer than the
  // suffix) is the only one tried; its condition decides whether it is replaced.
  const STEP2 = [
    ["ational", "ate"], ["tional", "tion"], ["enci", "ence"], ["anci", "ance"], ["izer", "ize"], ["logi", "log"],
    ["bli", "ble"], ["alli", "al"], ["entli", "ent"], ["eli", "e"], ["ousli", "ous"], ["ization", "ize"],
    ["ation", "ate"], ["ator", "ate"], ["alism", "al"], ["iveness", "ive"], ["fulness", "ful"], ["ousness", "ous"],
    ["aliti", "al"], ["iviti", "ive"], ["biliti", "ble"],
  ].map(([s, o]) => [s, o, mGt0]);
  const STEP3 = [
    ["ical", "ic"], ["ness", ""], ["icate", "ic"], ["iciti", "ic"], ["ful", ""], ["ative", ""], ["alize", "al"],
  ].map(([s, o]) => [s, o, mGt0]);
  const STEP4 = [
    "al", "ance", "ence", "er", "ic", "able", "ible", "ant", "ement", "ment", "ent", "ion", "ou", "ism", "ate",
    "iti", "ous", "ive", "ize",
  ].map((s) => [s, "", s === "ion" ? mGt1SorT : mGt1]);
  const STEP1B2 = [["at", "ate", null], ["bl", "ble", null], ["iz", "ize", null]];

  function endsWith(z, n, suffix) {
    if (n <= suffix.length) return false;
    for (let i = 0; i < suffix.length; i++) {
      if (z[n - suffix.length + i] !== suffix[i]) return false;
    }
    return true;
  }

  // Applies the step to the buffer; returns [new length, whether a rule fired].
  function apply(z, n, rules) {
    for (const [suffix, output, cond] of rules) {
      if (!endsWith(z, n, suffix)) continue;
      const stem = n - suffix.length;
      if (cond !== null && !cond(z, stem)) return [n, false];
      for (let i = 0; i < output.length; i++) z[stem + i] = output[i];
      return [stem + output.length, true];
    }
    return [n, false];
  }

  // Step 1B: returns [new length, whether "ed" or "ing" was removed]; "eed" -> "ee" does not count (ret 0 in C).
  function step1B(z, n) {
    if (endsWith(z, n, "eed")) {
      if (mGt0(z, n - 3)) return [n - 1, false];
      return [n, false];
    }
    for (const suffix of ["ed", "ing"]) {
      if (endsWith(z, n, suffix)) return hasVowel(z, n - suffix.length) ? [n - suffix.length, true] : [n, false];
    }
    return [n, false];
  }

  function step1A(z, n) {
    if (z[n - 1] !== "s") return n;
    if (z[n - 2] === "e") {
      return (n > 4 && z[n - 4] === "s" && z[n - 3] === "s") || (n > 3 && z[n - 3] === "i") ? n - 2 : n - 1;
    }
    return z[n - 2] !== "s" ? n - 1 : n;
  }

  const encoder = new TextEncoder();
  const decoder = new TextDecoder();

  function stem(token) {
    const bytes = encoder.encode(token);
    if (bytes.length > PORTER_MAX_TOKEN || bytes.length < 3) return token;
    const z = Array.from(bytes, (b) => String.fromCharCode(b));
    let n = step1A(z, z.length);
    let fired;

    [n, fired] = step1B(z, n);
    if (fired) {
      let replaced;
      [n, replaced] = apply(z, n, STEP1B2);
      if (!replaced) {
        const c = z[n - 1];
        if (!isVowel(c, false) && c !== "l" && c !== "s" && c !== "z" && c === z[n - 2]) {
          n--;
        } else if (mEq1(z, n) && oStar(z, n)) {
          z[n++] = "e";
        }
      }
    }

    // Step 1C.
    if (z[n - 1] === "y" && hasVowel(z, n - 1)) z[n - 1] = "i";

    [n] = apply(z, n, STEP2);
    [n] = apply(z, n, STEP3);
    [n] = apply(z, n, STEP4);

    // Step 5a.
    if (z[n - 1] === "e" && (mGt1(z, n - 1) || (mEq1(z, n - 1) && !oStar(z, n - 1)))) n--;
    // Step 5b.
    if (n > 1 && z[n - 1] === "l" && z[n - 2] === "l" && mGt1(z, n - 1)) n--;

    return decoder.decode(Uint8Array.from(z.slice(0, n), (c) => c.charCodeAt(0)));
  }

  /* --- words and terms ------------------------------------------------------------------------------------------- */

  function isTokenChar(cp) {
    let lo = 0;
    let hi = TOKEN_CHARS.length / 2 - 1;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      if (cp < TOKEN_CHARS[2 * mid]) hi = mid - 1;
      else if (cp > TOKEN_CHARS[2 * mid + 1]) lo = mid + 1;
      else return true;
    }
    return false;
  }

  // unicode61: runs of token characters, each character folded on its own (case, one diacritic); empty tokens
  // (only removed diacritics) are dropped, as meshportal.search.tokens drops them.
  function tokens(text) {
    const out = [];
    let current = null;
    for (const ch of String(text)) {
      const cp = ch.codePointAt(0);
      if (isTokenChar(cp)) {
        const folded = FOLD.has(cp) ? FOLD.get(cp) : cp;
        current = (current === null ? "" : current) + (folded ? String.fromCodePoint(folded) : "");
      } else if (current !== null) {
        out.push(current);
        current = null;
      }
    }
    if (current !== null) out.push(current);
    return out.filter((t) => t !== "");
  }

  function terms(query) {
    return tokens(query).map(stem);
  }

  /* --- ranking --------------------------------------------------------------------------------------------------- */

  function semver(version) {
    return String(version || "").split(/[.+-]/).map((p) => (/^\d+$/.test(p) ? Number(p) : -1));
  }

  // As Python compares the tuples of meshportal.index.semver.
  function compareVersions(a, b) {
    const x = semver(a);
    const y = semver(b);
    for (let i = 0; i < Math.min(x.length, y.length); i++) {
      if (x[i] !== y[i]) return x[i] - y[i];
    }
    return x.length - y.length;
  }

  // Same rounding as meshportal.search.tie_key: 9 significant digits.
  function tieKey(score) {
    return Number(score.toPrecision(9));
  }

  function create(data) {
    const { rows, avgdl, df, k1, b } = data.stats;
    const docs = data.cards.map((card) => {
      const tf = new Map();
      let length = 0;
      for (const [, itemTerms] of card.search) {
        for (const t of itemTerms) {
          tf.set(t, (tf.get(t) || 0) + 1);
          length++;
        }
      }
      return { card, tf, length };
    });

    function idf(term) {
      const hits = df[term] || 0;
      const value = Math.log((rows - hits + 0.5) / (hits + 0.5));
      return value <= 0 ? 1e-6 : value;
    }

    // [{key, card, score, matched}] best first; an empty search returns every card in the embedded order.
    function rank(query) {
      const phrases = terms(query);
      if (phrases.length === 0) {
        // A blank box lists every card; a search of punctuation alone matches nothing, as `search` does.
        return query.trim() === "" ? docs.map(({ card }) => ({ key: card.key, card, score: 0, matched: [] })) : [];
      }
      const wanted = new Set(phrases);
      const found = [];
      for (const { card, tf, length } of docs) {
        if (!phrases.every((p) => tf.has(p))) continue;
        let score = 0;
        for (const p of phrases) {
          const f = tf.get(p);
          score += idf(p) * ((f * (k1 + 1.0)) / (f + k1 * (1 - b + (b * length) / avgdl)));
        }
        const matched = [];
        for (const [label, itemTerms] of card.search) {
          if (!matched.includes(label) && itemTerms.some((t) => wanted.has(t))) matched.push(label);
        }
        found.push({ key: card.key, card, score: -1.0 * score, matched });
      }
      return found.sort(
        (x, y) =>
          tieKey(x.score) - tieKey(y.score) ||
          (x.card.id < y.card.id ? -1 : x.card.id > y.card.id ? 1 : 0) ||
          compareVersions(x.card.version, y.card.version),
      );
    }

    return { rank };
  }

  global.PortalSearch = { create, stem, tokens, terms };
})(globalThis);
