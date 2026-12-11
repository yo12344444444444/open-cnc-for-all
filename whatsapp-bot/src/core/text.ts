/** The marker every bot message starts with. Also the anti-loop key. */
export const BOT_PREFIX = '🤖';

/**
 * Invisible chars phones / WhatsApp / copy-paste inject, or that people use to hide a prefix:
 * soft hyphen, combining grapheme joiner, Arabic letter mark (RTL), Hangul fillers, Mongolian vowel
 * separator, zero-width space/joiners, LRM/RLM, bidi embeddings/overrides/isolates, word joiner and
 * invisible operators, BOM.
 */
const INVISIBLE = /[­͏؜ᅟᅠ᠎​-‏‪-‮⁠-⁤⁦-⁯ㅤ﻿ﾠ]/g;

export function cleanText(s: string): string {
  return s.replace(INVISIBLE, '').trim();
}

const INVISIBLE_CHAR = new RegExp(INVISIBLE.source);
const COMBINING = /\p{M}/u;
const GERESH = /[׳’‘ʼʹ`´′]/;
const GERSHAYIM = /[״“”″]/;

/**
 * normalize() that also returns, for every char of the result, the index of the char in `s`
 * it came from (`map[n.length] === s.length`). Lets callers match on the normalized text and
 * then cut the ORIGINAL text at the right place, even when niqqud / repeated spaces / NFKC
 * changed the length.
 *
 * Works code point by code point: NFKD, drop combining marks (niqqud, cantillation, accents),
 * unify geresh/gershayim variants, collapse whitespace, lower-case. Invisible chars are dropped.
 */
export function normalizeWithMap(s: string): { n: string; map: number[] } {
  let n = '';
  const map: number[] = [];
  let i = 0;
  for (const cp of s) {
    const at = i;
    i += cp.length;
    if (INVISIBLE_CHAR.test(cp)) continue;
    for (let ch of cp.normalize('NFKD').toLowerCase()) {
      if (COMBINING.test(ch)) continue;
      if (GERESH.test(ch)) ch = "'";
      else if (GERSHAYIM.test(ch)) ch = '"';
      else if (/\s/.test(ch)) {
        if (n.length === 0 || n.endsWith(' ')) continue;
        ch = ' ';
      }
      n += ch;
      for (let k = 0; k < ch.length; k++) map.push(at);
    }
  }
  // trailing space from collapsing
  while (n.endsWith(' ')) {
    n = n.slice(0, -1);
    map.pop();
  }
  map.push(s.length);
  return { n, map };
}

/** Lower-case, strip invisible chars and niqqud/accents, unify Hebrew geresh/quote variants, collapse spaces. */
export function normalize(s: string): string {
  return normalizeWithMap(s).n;
}

/** Leading junk + any 🤖 the text (or the LLM) already started with. */
const LEADING_PREFIX = new RegExp(`^(?:[\\s${INVISIBLE.source.slice(1, -1)}]|${BOT_PREFIX}\\uFE0F?)+`, 'u');

/** Every bot text starts with exactly "🤖 " — never "🤖hi", never "🤖 🤖 hi". */
export function withPrefix(text: string): string {
  return `${BOT_PREFIX} ${text.replace(LEADING_PREFIX, '').trim()}`;
}

export function hasHebrew(s: string): boolean {
  return /[֐-׿]/.test(s);
}

/** WhatsApp is fine with long messages, but a chatty bot is a spammy bot. */
export function clamp(s: string, max = 1200): string {
  return s.length <= max ? s : `${s.slice(0, max - 1)}…`;
}
