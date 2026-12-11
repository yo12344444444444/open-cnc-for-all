import fs from 'node:fs';
import path from 'node:path';
import Database from 'better-sqlite3';
import { userKey } from '../core/ids.js';
import { dayKey } from '../util/time.js';

export interface StoredMessage {
  id: string;
  chat_id: string;
  sender_id: string;
  sender_name: string;
  text: string;
  ts: number;
  triggered: number;
  from_bot: number;
}

export interface GroupSettings {
  chat_id: string;
  vibe: string | null;
  summary: string;
  summary_ts: number;
  last_trigger_ts: number;
}

const SCHEMA = `
CREATE TABLE IF NOT EXISTS messages (
  id TEXT NOT NULL, chat_id TEXT NOT NULL, sender_id TEXT NOT NULL, sender_name TEXT NOT NULL,
  text TEXT NOT NULL, ts INTEGER NOT NULL, triggered INTEGER NOT NULL DEFAULT 0, from_bot INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (chat_id, id)
);
CREATE INDEX IF NOT EXISTS messages_chat_ts ON messages(chat_id, ts);
CREATE INDEX IF NOT EXISTS messages_ts ON messages(ts);
CREATE TABLE IF NOT EXISTS bot_messages (id TEXT PRIMARY KEY, chat_id TEXT NOT NULL, ts INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS bot_messages_ts ON bot_messages(ts);
CREATE TABLE IF NOT EXISTS group_settings (
  chat_id TEXT PRIMARY KEY, vibe TEXT, summary TEXT NOT NULL DEFAULT '', summary_ts INTEGER NOT NULL DEFAULT 0,
  last_trigger_ts INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS optouts (user_key TEXT PRIMARY KEY, ts INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS people (user_key TEXT PRIMARY KEY, name TEXT NOT NULL, ts INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS scores (
  chat_id TEXT NOT NULL, user_key TEXT NOT NULL, name TEXT NOT NULL, points INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (chat_id, user_key)
);
CREATE TABLE IF NOT EXISTS usage (key TEXT NOT NULL, day TEXT NOT NULL, count INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (key, day));
CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY, value TEXT NOT NULL);
`;

/**
 * Display names are chosen by the users themselves and end up in the LLM system prompt (opt-out list):
 * one line, no control chars / quotes / brackets, max 60 chars.
 */
export function cleanName(name: string): string {
  return name
    .replace(/[\u0000-\u001f\u007f-\u009f\u2028\u2029]/g, ' ')
    .replace(/["`<>{}[\]]/g, '')
    .replace(/\s+/g, ' ')
    .trim()
    .slice(0, 60);
}

export class Store {
  readonly db: Database.Database;

  constructor(
    file: string,
    private readonly opts: { retentionDays: number; maxPerGroup: number },
  ) {
    if (file !== ':memory:') fs.mkdirSync(path.dirname(file), { recursive: true });
    this.db = new Database(file);
    this.db.pragma('journal_mode = WAL');
    this.db.pragma('busy_timeout = 3000');
    this.db.exec(SCHEMA);
  }

  close() {
    this.db.close();
  }

  // ---------------- messages (privacy: allowed groups only, capped, expiring) ----------------
  saveMessage(m: Omit<StoredMessage, 'triggered' | 'from_bot'> & { triggered?: boolean; fromBot?: boolean }) {
    this.db
      .prepare(
        `INSERT OR REPLACE INTO messages (id, chat_id, sender_id, sender_name, text, ts, triggered, from_bot)
         VALUES (?, ?, ?, ?, ?, ?, ?, ?)`,
      )
      .run(m.id, m.chat_id, m.sender_id, m.sender_name, m.text.slice(0, 2000), m.ts, m.triggered ? 1 : 0, m.fromBot ? 1 : 0);
    // keep only the newest N per group
    this.db
      .prepare(
        `DELETE FROM messages WHERE chat_id = ? AND rowid NOT IN
         (SELECT rowid FROM messages WHERE chat_id = ? ORDER BY ts DESC LIMIT ?)`,
      )
      .run(m.chat_id, m.chat_id, this.opts.maxPerGroup);
  }

  markTriggered(chatId: string, id: string) {
    this.db.prepare('UPDATE messages SET triggered = 1 WHERE chat_id = ? AND id = ?').run(chatId, id);
  }

  /** conversation memory: triggered messages + bot replies, oldest first */
  recentConversation(chatId: string, limit = 30): StoredMessage[] {
    return (
      this.db
        .prepare(
          `SELECT * FROM messages WHERE chat_id = ? AND (triggered = 1 OR from_bot = 1) ORDER BY ts DESC LIMIT ?`,
        )
        .all(chatId, limit) as StoredMessage[]
    ).reverse();
  }

  countConversation(chatId: string, sinceTs: number): number {
    return (
      this.db
        .prepare(`SELECT COUNT(*) AS n FROM messages WHERE chat_id = ? AND (triggered = 1 OR from_bot = 1) AND ts > ?`)
        .get(chatId, sinceTs) as { n: number }
    ).n;
  }

  messagesSince(chatId: string, sinceTs: number, limit = 150): StoredMessage[] {
    return (
      this.db
        .prepare(`SELECT * FROM messages WHERE chat_id = ? AND ts > ? AND from_bot = 0 ORDER BY ts DESC LIMIT ?`)
        .all(chatId, sinceTs, limit) as StoredMessage[]
    ).reverse();
  }

  /** delete everything older than RETENTION_DAYS. Returns rows deleted. */
  prune(now = Date.now()): number {
    const cutoff = now - this.opts.retentionDays * 86_400_000;
    const a = this.db.prepare('DELETE FROM messages WHERE ts < ?').run(cutoff).changes;
    const b = this.db.prepare('DELETE FROM bot_messages WHERE ts < ?').run(cutoff).changes;
    // usage days are written with dayKey() (local TZ, "YYYY-MM-DD") — compare with the same format
    this.db.prepare('DELETE FROM usage WHERE day < ?').run(dayKey(now - 30 * 86_400_000));
    return a + b;
  }

  /** every chat that has anything stored (for "/forget all", incl. groups no longer in ALLOWED_GROUPS) */
  storedChatIds(): string[] {
    return (
      this.db
        .prepare(
          `SELECT chat_id FROM messages UNION SELECT chat_id FROM bot_messages
           UNION SELECT chat_id FROM group_settings WHERE summary != ''`,
        )
        .all() as { chat_id: string }[]
    ).map((r) => r.chat_id);
  }

  /** /forget — wipe a group's stored chat + memory summary (scores and opt-outs are kept) */
  forgetGroup(chatId: string) {
    this.db.prepare('DELETE FROM messages WHERE chat_id = ?').run(chatId);
    this.db.prepare('DELETE FROM bot_messages WHERE chat_id = ?').run(chatId);
    this.db.prepare(`UPDATE group_settings SET summary = '', summary_ts = 0 WHERE chat_id = ?`).run(chatId);
  }

  // ---------------- bot's own sent messages (for quote-reply detection) ----------------
  rememberBotMessage(id: string, chatId: string, ts = Date.now()) {
    this.db.prepare('INSERT OR REPLACE INTO bot_messages (id, chat_id, ts) VALUES (?, ?, ?)').run(id, chatId, ts);
  }

  isBotMessage(id: string): boolean {
    return !!this.db.prepare('SELECT 1 FROM bot_messages WHERE id = ?').get(id);
  }

  // ---------------- group settings ----------------
  group(chatId: string): GroupSettings {
    this.db.prepare('INSERT OR IGNORE INTO group_settings (chat_id) VALUES (?)').run(chatId);
    return this.db.prepare('SELECT * FROM group_settings WHERE chat_id = ?').get(chatId) as GroupSettings;
  }

  setVibe(chatId: string, vibe: string) {
    this.group(chatId);
    this.db.prepare('UPDATE group_settings SET vibe = ? WHERE chat_id = ?').run(vibe, chatId);
  }

  setSummary(chatId: string, summary: string, ts: number) {
    this.group(chatId);
    this.db.prepare('UPDATE group_settings SET summary = ?, summary_ts = ? WHERE chat_id = ?').run(summary, ts, chatId);
  }

  setLastTrigger(chatId: string, ts: number) {
    this.group(chatId);
    this.db.prepare('UPDATE group_settings SET last_trigger_ts = ? WHERE chat_id = ?').run(ts, chatId);
  }

  // ---------------- people / opt-outs ----------------
  rememberPerson(id: string, name: string) {
    if (!cleanName(name)) return;
    this.db
      .prepare('INSERT OR REPLACE INTO people (user_key, name, ts) VALUES (?, ?, ?)')
      .run(userKey(id), cleanName(name), Date.now());
  }

  personName(id: string): string | undefined {
    return (this.db.prepare('SELECT name FROM people WHERE user_key = ?').get(userKey(id)) as { name: string } | undefined)
      ?.name;
  }

  optOut(...ids: (string | undefined)[]) {
    const stmt = this.db.prepare('INSERT OR IGNORE INTO optouts (user_key, ts) VALUES (?, ?)');
    for (const id of ids) if (id) stmt.run(userKey(id), Date.now());
  }

  isOptedOut(...ids: (string | undefined)[]): boolean {
    const stmt = this.db.prepare('SELECT 1 FROM optouts WHERE user_key = ?');
    return ids.some((id) => !!id && !!stmt.get(userKey(id)));
  }

  optedOutNames(): string[] {
    return (
      this.db.prepare('SELECT DISTINCT p.name FROM optouts o JOIN people p ON p.user_key = o.user_key').all() as { name: string }[]
    ).map((r) => r.name);
  }

  // ---------------- scores ----------------
  addPoint(chatId: string, userId: string, name: string): number {
    this.db
      .prepare(
        `INSERT INTO scores (chat_id, user_key, name, points) VALUES (?, ?, ?, 1)
         ON CONFLICT(chat_id, user_key) DO UPDATE SET points = points + 1, name = excluded.name`,
      )
      .run(chatId, userKey(userId), name);
    return (
      this.db.prepare('SELECT points FROM scores WHERE chat_id = ? AND user_key = ?').get(chatId, userKey(userId)) as {
        points: number;
      }
    ).points;
  }

  leaderboard(chatId: string, limit = 10): { name: string; points: number }[] {
    return this.db
      .prepare('SELECT name, points FROM scores WHERE chat_id = ? ORDER BY points DESC, name ASC LIMIT ?')
      .all(chatId, limit) as { name: string; points: number }[];
  }

  // ---------------- usage counters (persist across restarts) ----------------
  incrUsage(key: string, day: string, by = 1): number {
    this.db
      .prepare(
        `INSERT INTO usage (key, day, count) VALUES (?, ?, ?) ON CONFLICT(key, day) DO UPDATE SET count = count + excluded.count`,
      )
      .run(key, day, by);
    return this.getUsage(key, day);
  }

  getUsage(key: string, day: string): number {
    return (this.db.prepare('SELECT count FROM usage WHERE key = ? AND day = ?').get(key, day) as { count: number } | undefined)
      ?.count ?? 0;
  }

  allUsage(day: string): { key: string; count: number }[] {
    return this.db.prepare('SELECT key, count FROM usage WHERE day = ? ORDER BY key').all(day) as {
      key: string;
      count: number;
    }[];
  }

  // ---------------- kv ----------------
  getKv(key: string): string | undefined {
    return (this.db.prepare('SELECT value FROM kv WHERE key = ?').get(key) as { value: string } | undefined)?.value;
  }

  setKv(key: string, value: string) {
    this.db.prepare('INSERT OR REPLACE INTO kv (key, value) VALUES (?, ?)').run(key, value);
  }
}
