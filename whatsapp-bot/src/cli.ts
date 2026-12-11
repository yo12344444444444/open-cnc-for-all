/**
 * npm run cli — a fake WhatsApp group in your terminal. No phone, no WhatsApp, no risk.
 *
 *   Type a message                → sent as the current user
 *   dana: !בוט מה קורה            → one message as dana
 *   :as avi                       → switch current user (me | dana | avi | noa)
 *   :reply <text>                 → quote-reply to the bot's last message
 *   :img [path] [caption]         → send a photo (no path = a generated test image)
 *   :replyimg <text>              → reply to the last photo (e.g. :replyimg !סטיקר יאללה)
 *   :voice <path.ogg> [caption]   → send a voice note; :replyvoice <text> replies to it
 *   :dm <text>                    → message the bot privately as admin (for /vibe, /groups, /status…)
 *   :wait <sec>                   → wait (for trivia timeouts in scripts)
 *   :quit
 *
 * Uses the mock LLM unless GEMINI_API_KEY (or another provider key) is in .env.
 * Also works with a script:  npm run cli < demo.txt
 */
import fs from 'node:fs';
import path from 'node:path';
import readline from 'node:readline';
import sharp from 'sharp';
import { loadConfig } from './config.js';
import { Store } from './db/store.js';
import { createLLM } from './llm/index.js';
import { loadCommands } from './commands/index.js';
import { Bot } from './bot.js';
import { FakeTransport, type SentItem } from './transport/fake.js';
import type { IncomingMessage, MediaRef } from './transport/Transport.js';
import { quietLogger } from './util/logger.js';

const C = { dim: '\x1b[2m', bot: '\x1b[36m', user: '\x1b[33m', err: '\x1b[31m', reset: '\x1b[0m' };
const GROUP = 'test-group@g.us';

const env = { ...process.env };
const ADMIN = (env.ADMIN_NUMBER || '972500000000').replace(/\D/g, '');
env.ADMIN_NUMBER = ADMIN;
env.WA_PHONE_NUMBER = '';
env.ALLOWED_GROUPS = GROUP;
env.DATA_DIR = path.resolve(env.DATA_DIR || './data', 'cli');
env.REPLY_DELAY_MIN_MS ??= '300';
env.REPLY_DELAY_MAX_MS ??= '900';
env.GROUP_MIN_GAP_MS ??= '300';
const hasKey = { gemini: env.GEMINI_API_KEY, groq: env.GROQ_API_KEY, claude: env.ANTHROPIC_API_KEY, mock: 'x' };
const provider = (env.LLM_PROVIDER || 'gemini') as keyof typeof hasKey;
if (!hasKey[provider]) {
  // no key → offline mock. The LLM_RPM/LLM_RPD in .env (copied from .env.example: 5/min, 20/day) are
  // the *Gemini* free-tier numbers; applying them to the free mock would make the demo go "tired" fast.
  env.LLM_PROVIDER = 'mock';
  env.LLM_RPD = '1000';
  env.LLM_RPM = '120';
} else if (env.LLM_PROVIDER === 'mock') {
  env.LLM_RPD ??= '200';
  env.LLM_RPM ??= '60';
}

const cfg = loadConfig(env);
const selfJid = `${ADMIN}@s.whatsapp.net`;
const users: Record<string, { id: string; name: string; fromMe: boolean }> = {
  me: { id: selfJid, name: 'אני (אדמין)', fromMe: true },
  dana: { id: '111111111111111@lid', name: 'דנה', fromMe: false },
  avi: { id: '222222222222222@lid', name: 'אבי', fromMe: false },
  noa: { id: '333333333333333@lid', name: 'נועה', fromMe: false },
};

const store = new Store(cfg.dbPath, { retentionDays: cfg.RETENTION_DAYS, maxPerGroup: cfg.MAX_MESSAGES_PER_GROUP });
const log = quietLogger(process.env.CLI_LOG_LEVEL || 'warn');
const llm = createLLM(cfg, store, log);
const transport = new FakeTransport([selfJid], [{ id: GROUP, name: 'קבוצת בדיקה' }]);
const bot = new Bot({ cfg, store, llm, transport, log, commands: await loadCommands() });
await transport.start((m) => bot.handle(m));

const outDir = path.join(cfg.DATA_DIR, 'out');
fs.mkdirSync(outDir, { recursive: true });
let stickerN = 0;
let current = 'dana';
let seq = 0;
let lastBot: SentItem | undefined;
let lastImage: IncomingMessage | undefined;
let lastVoice: IncomingMessage | undefined;

transport.onTyping = (_chat, on) => {
  if (on) process.stdout.write(`${C.dim}   ${cfg.BOT_NAME} מקליד/ה…${C.reset}\n`);
};
transport.onSend = (s) => {
  lastBot = s;
  const where = s.chatId === GROUP ? '' : ' (פרטי)';
  if (s.kind === 'text') console.log(`${C.bot}${cfg.BOT_NAME}${where}: ${s.text}${C.reset}`);
  if (s.kind === 'poll') console.log(`${C.bot}${cfg.BOT_NAME} [סקר] ${s.poll!.name}\n   ◯ ${s.poll!.options.join('\n   ◯ ')}${C.reset}`);
  if (s.kind === 'sticker') {
    const f = path.join(outDir, `sticker-${++stickerN}.webp`);
    fs.writeFileSync(f, s.sticker!);
    console.log(`${C.bot}${cfg.BOT_NAME} [סטיקר] נשמר ב-${f}${C.reset}`);
  }
};

const fileMedia = (kind: MediaRef['kind'], file: string, mimeType: string): MediaRef => ({
  kind,
  mimeType,
  size: fs.statSync(file).size,
  download: async () => fs.readFileSync(file),
});
const demoImage = async (): Promise<MediaRef> => {
  const buf = await sharp({ create: { width: 640, height: 480, channels: 3, background: { r: 255, g: 140, b: 0 } } })
    .composite([{ input: Buffer.from('<svg width="640" height="480"><circle cx="320" cy="240" r="150" fill="#fff"/></svg>') }])
    .jpeg()
    .toBuffer();
  return { kind: 'image', mimeType: 'image/jpeg', size: buf.length, download: async () => buf };
};

function makeMsg(user: string, text: string, extra: Partial<IncomingMessage> = {}): IncomingMessage {
  const u = users[user]!;
  return {
    id: `U${++seq}`,
    chatId: GROUP,
    isGroup: true,
    senderId: u.id,
    senderName: u.name,
    fromMe: u.fromMe,
    text,
    timestamp: Date.now(),
    mentions: [...text.matchAll(/@(dana|avi|noa|me)\b/g)].map((m) => users[m[1]!]!.id),
    ...extra,
  };
}
const quoteOf = (m: IncomingMessage) => ({ id: m.id, senderId: m.senderId, text: m.text, fromSelf: m.fromMe, media: m.media });

async function handleLine(line: string) {
  const l = line.trim();
  if (!l || l.startsWith('#')) return;
  if (l === ':quit' || l === ':q') return 'quit';
  const [cmd, ...rest] = l.split(' ');
  const arg = rest.join(' ');

  if (cmd === ':as') {
    if (!users[arg]) return console.log(`${C.err}משתמשים: ${Object.keys(users).join(', ')}${C.reset}`);
    current = arg;
    return console.log(`${C.dim}(עכשיו את/ה ${users[arg]!.name})${C.reset}`);
  }
  if (cmd === ':wait') return new Promise((r) => setTimeout(r, Number(arg || 1) * 1000));
  if (cmd === ':help') return console.log(fs.readFileSync(new URL(import.meta.url), 'utf8').split('*/')[0]);

  let msg: IncomingMessage;
  if (cmd === ':reply') {
    if (!lastBot) return console.log(`${C.err}אין עדיין הודעה של הבוט${C.reset}`);
    msg = makeMsg(current, arg, {
      quoted: { id: lastBot.id, senderId: selfJid, text: lastBot.text ?? '', fromSelf: true },
    });
  } else if (cmd === ':img') {
    const [p, ...cap] = rest;
    const media = p && fs.existsSync(p) ? fileMedia('image', p, 'image/jpeg') : await demoImage();
    const caption = p && fs.existsSync(p) ? cap.join(' ') : rest.join(' ');
    msg = makeMsg(current, caption, { media });
    lastImage = msg;
  } else if (cmd === ':replyimg') {
    if (!lastImage) return console.log(`${C.err}שלחו קודם תמונה עם :img${C.reset}`);
    msg = makeMsg(current, arg, { quoted: quoteOf(lastImage) });
  } else if (cmd === ':voice') {
    const [p, ...cap] = rest;
    if (!p || !fs.existsSync(p)) return console.log(`${C.err}:voice <file.ogg>${C.reset}`);
    msg = makeMsg(current, cap.join(' '), { media: { ...fileMedia('audio', p, 'audio/ogg; codecs=opus'), seconds: 10 } });
    lastVoice = msg;
  } else if (cmd === ':replyvoice') {
    if (!lastVoice) return console.log(`${C.err}שלחו קודם הודעה קולית עם :voice${C.reset}`);
    msg = makeMsg(current, arg, { quoted: quoteOf(lastVoice) });
  } else if (cmd === ':dm') {
    msg = makeMsg('me', arg, { chatId: selfJid, isGroup: false });
  } else {
    const m = /^(me|dana|avi|noa):\s*(.*)$/s.exec(l);
    msg = m ? makeMsg(m[1]!, m[2]!) : makeMsg(current, l);
  }
  const who = users[msg.isGroup ? (Object.keys(users).find((k) => users[k]!.id === msg.senderId) ?? current) : 'me']!;
  if (!process.stdin.isTTY) console.log(`${C.user}${who.name}: ${msg.text}${msg.media ? ` [${msg.media.kind}]` : ''}${C.reset}`);
  await transport.inject(msg);
}

console.log(
  `${C.dim}קבוצת בדיקה עם ${cfg.BOT_NAME} — LLM: ${cfg.LLM_PROVIDER}. משתמשים: me(אדמין) dana avi noa. ` +
    `:help לעזרה, :quit ליציאה. את/ה עכשיו ${users[current]!.name}.${C.reset}`,
);

const rl = readline.createInterface({ input: process.stdin, output: process.stdout, terminal: process.stdin.isTTY });
const prompt = () => process.stdin.isTTY && rl.setPrompt(`${C.user}[${current}]> ${C.reset}`) === undefined && rl.prompt();
prompt();
let chain = Promise.resolve();
rl.on('line', (line) => {
  chain = chain.then(async () => {
    try {
      if ((await handleLine(line)) === 'quit') rl.close();
    } catch (e) {
      console.log(`${C.err}${(e as Error).message}${C.reset}`);
    }
    prompt();
  });
});
rl.on('close', () => {
  void chain.then(() => {
    store.close();
    process.exit(0);
  });
});
