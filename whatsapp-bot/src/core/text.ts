/** The marker every bot message starts with. Also the anti-loop key. */
export const BOT_PREFIX = '🤖';

/** Invisible chars WhatsApp/phones like to inject (RTL marks, zero-width joiners, BOM). */
const INVISIBLE = /[​-‏‪-‮⁦-⁩﻿]/g;

export function cleanText(s: string): string {
  return s.replace(INVISIBLE, '').trim();
}

/** Lower-case, strip invisible chars and niqqud, unify Hebrew geresh/quote variants, collapse spaces. */
export function normalize(s: string): string {
  return cleanText(s)
    .normalize('NFKC')
    .replace(/[֑-ׇ]/g, '') // niqqud / cantillation
    .replace(/[׳’‘`´]/g, "'") // geresh variants -> '
    .replace(/[״“”]/g, '"') // gershayim variants -> "
    .replace(/\s+/g, ' ')
    .toLowerCase();
}

export function withPrefix(text: string): string {
  const t = text.trim();
  return t.startsWith(BOT_PREFIX) ? t : `${BOT_PREFIX} ${t}`;
}

export function hasHebrew(s: string): boolean {
  return /[֐-׿]/.test(s);
}

/** WhatsApp is fine with long messages, but a chatty bot is a spammy bot. */
export function clamp(s: string, max = 1200): string {
  return s.length <= max ? s : `${s.slice(0, max - 1)}…`;
}
