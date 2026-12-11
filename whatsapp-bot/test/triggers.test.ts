import { describe, expect, it } from 'vitest';
import { detectTrigger, matchCommand, type Matchable } from '../src/core/triggers.js';

const cmd = (name: string, aliases: string[], prefix: '!' | '/' = '!') => ({ name, aliases, prefix }) as Matchable & { name: string };
const commands = [
  cmd('roast', ['צלה', 'roast']),
  cmd('optout', ['אל תצלה אותי', 'noroast']),
  cmd('trivia', ['טריוויה', 'trivia']),
  cmd('board', ['טבלה', 'leaderboard']),
  cmd('wyr', ['מה הייתם מעדיפים', 'wyr']),
  cmd('decide', ['החלט', 'decide']),
  cmd('vibe', ['vibe'], '/'),
];
const opts = { botNames: ["ג'רבי", 'jarvi'], commands, botJids: [] as string[] };
const t = (text: string, extra: Partial<{ mentions: string[]; repliesToBot: boolean }> = {}) =>
  detectTrigger({ text, mentions: [], repliesToBot: false, ...extra }, opts);

describe('wake words', () => {
  it('!בוט and !bot trigger chat with the rest as prompt', () => {
    expect(t('!בוט מה קורה')).toEqual({ kind: 'chat', prompt: 'מה קורה', via: 'keyword' });
    expect(t('!bot whats up')).toEqual({ kind: 'chat', prompt: 'whats up', via: 'keyword' });
    expect(t('!BOT hi')).toMatchObject({ kind: 'chat', prompt: 'hi' });
    expect(t('!בוט')).toMatchObject({ kind: 'chat', prompt: '' });
  });
  it('survives invisible RTL marks phones inject', () => {
    expect(t('‏!בוט מה קורה')).toMatchObject({ kind: 'chat', prompt: 'מה קורה' });
  });
  it('needs a word boundary and the ! at the very start', () => {
    expect(t('!בוטים זה כיף')).toBeNull();
    expect(t('בוט מה קורה')).toBeNull();
    expect(t('יש פה !בוט?')).toBeNull();
    expect(t('!botox')).toBeNull();
  });
});

describe('@name mentions', () => {
  it('typed @name anywhere triggers chat, name removed from prompt', () => {
    expect(t("@ג'רבי מה דעתך")).toEqual({ kind: 'chat', prompt: 'מה דעתך', via: 'mention' });
    expect(t("תגיד @ג'רבי מה דעתך")).toMatchObject({ kind: 'chat', prompt: 'תגיד מה דעתך' });
    expect(t('@Jarvi hello')).toMatchObject({ kind: 'chat', prompt: 'hello' });
  });
  it('accepts the Hebrew geresh variant ׳', () => {
    expect(t('@ג׳רבי יו')).toMatchObject({ kind: 'chat', prompt: 'יו' });
  });
  it('talking ABOUT the bot without @ does not trigger', () => {
    expect(t("ג'רבי הזה מצחיק")).toBeNull();
    expect(t('email@jarvi.com')).toBeNull();
  });
  it('JID @-mentions only count when botJids is set (second-number mode)', () => {
    const me = '972500000000@s.whatsapp.net';
    expect(t('@972500000000 hi', { mentions: [me] })).toBeNull();
    const r = detectTrigger({ text: '@972500000000 hi', mentions: [me], repliesToBot: false }, { ...opts, botJids: [me] });
    expect(r).toMatchObject({ kind: 'chat', prompt: 'hi' });
  });
});

describe('quote-reply to the bot', () => {
  it('triggers chat', () => {
    expect(t('חחח נכון', { repliesToBot: true })).toEqual({ kind: 'chat', prompt: 'חחח נכון', via: 'reply' });
  });
  it('a command inside a reply is still a command', () => {
    expect(t('!צלה', { repliesToBot: true })).toMatchObject({ kind: 'command' });
  });
});

describe('owner/normal messages never trigger', () => {
  it.each(['מה קורה חברים', 'בוט', 'מי בא היום?', '!!!', '!', '/', 'lol bot', '!לא קיים', 'https://x.com/!bot'])('%s', (s) => {
    expect(t(s)).toBeNull();
  });
});

describe('command parsing (Hebrew + English)', () => {
  it('matches commands and extracts args', () => {
    expect(matchCommand('!צלה @דנה', commands)).toMatchObject({ command: { name: 'roast' }, args: '@דנה' });
    expect(matchCommand('!roast @dana', commands)).toMatchObject({ command: { name: 'roast' }, args: '@dana' });
    expect(matchCommand('!טריוויה כדורגל', commands)).toMatchObject({ command: { name: 'trivia' }, args: 'כדורגל' });
    expect(matchCommand('!trivia', commands)).toMatchObject({ command: { name: 'trivia' }, args: '' });
    expect(matchCommand('!טבלה', commands)).toMatchObject({ command: { name: 'board' } });
  });
  it('multi-word aliases', () => {
    expect(matchCommand('!אל תצלה אותי', commands)).toMatchObject({ command: { name: 'optout' }, args: '' });
    expect(matchCommand('!מה הייתם מעדיפים', commands)).toMatchObject({ command: { name: 'wyr' } });
    expect(matchCommand('!מה  הייתם   מעדיפים על אוכל', commands)).toMatchObject({ command: { name: 'wyr' }, args: 'על אוכל' });
  });
  it('keeps multi-line args', () => {
    expect(matchCommand('!החלט פיצה\nאו סושי', commands)?.args).toBe('פיצה\nאו סושי');
  });
  it('/ commands are separate from ! commands', () => {
    expect(matchCommand('/vibe chill', commands)).toMatchObject({ command: { name: 'vibe' }, args: 'chill' });
    expect(matchCommand('!vibe chill', commands)).toBeNull();
  });
  it('is case-insensitive and needs a boundary', () => {
    expect(matchCommand('!ROAST x', commands)).toMatchObject({ command: { name: 'roast' } });
    expect(matchCommand('!צלהה', commands)).toBeNull();
  });
});
