import 'dotenv/config';
import path from 'node:path';
import { z } from 'zod';

const csv = z
  .string()
  .default('')
  .transform((s) =>
    s
      .split(',')
      .map((x) => x.trim())
      .filter(Boolean),
  );
const digits = z
  .string()
  .default('')
  .transform((s) => s.replace(/\D/g, ''));
const int = (def: number) => z.coerce.number().int().nonnegative().default(def);

const schema = z.object({
  // ---- identity -------------------------------------------------------
  BOT_NAME: z.string().default("ג'רבי"),
  /** extra names that work with "@name" (comma separated, case-insensitive) */
  BOT_ALIASES: csv,
  /** YOUR number (admin), digits only with country code, e.g. 972501234567 */
  ADMIN_NUMBER: digits,
  /**
   * The WhatsApp number the bot is logged into. Empty = same as ADMIN_NUMBER
   * (personal-number mode). Set it to a second SIM to move the bot off your
   * personal number — that's the one-line switch (then delete data/auth and re-pair).
   */
  WA_PHONE_NUMBER: digits,
  /** group JIDs the bot may talk in, e.g. 120363012345678901@g.us (use /groups to list) */
  ALLOWED_GROUPS: csv,

  // ---- LLM ------------------------------------------------------------
  LLM_PROVIDER: z.enum(['gemini', 'groq', 'claude', 'mock']).default('gemini'),
  GEMINI_API_KEY: z.string().default(''),
  GEMINI_MODEL: z.string().default('gemini-3.8-flash'),
  GEMINI_FALLBACK_MODEL: z.string().default('gemini-3.8-flash-lite'),
  GROQ_API_KEY: z.string().default(''),
  GROQ_MODEL: z.string().default('llama-3.3-70b-versatile'),
  ANTHROPIC_API_KEY: z.string().default(''),
  CLAUDE_MODEL: z.string().default('claude-haiku-5-5'),

  // ---- free-tier budget (check YOUR numbers in AI Studio → Usage & limits) ----
  LLM_RPM: int(5),
  LLM_RPD: int(20),
  FALLBACK_RPM: int(15),
  FALLBACK_RPD: int(500),

  // ---- anti-abuse / low profile -----------------------------------------
  USER_TRIGGERS_PER_MIN: int(5),
  GROUP_DAILY_CAP: int(150),
  HEAVY_COOLDOWN_SEC: int(30),
  GROUP_MIN_GAP_MS: int(2500),
  REPLY_DELAY_MIN_MS: int(1000),
  REPLY_DELAY_MAX_MS: int(4000),
  TRIVIA_SECONDS: int(25),

  // ---- persona --------------------------------------------------------
  DEFAULT_VIBE: z.string().default('roaster'),
  SLANG_LEVEL: z.coerce.number().int().min(1).max(5).default(4),

  // ---- storage / privacy ------------------------------------------------
  DATA_DIR: z.string().default('./data'),
  RETENTION_DAYS: int(7),
  MAX_MESSAGES_PER_GROUP: int(200),

  // ---- ops ------------------------------------------------------------
  LOG_LEVEL: z.enum(['fatal', 'error', 'warn', 'info', 'debug', 'trace']).default('info'),
  LOG_DIR: z.string().default('./logs'),
  /** optional: POST a plain-text alert here when WhatsApp logs the bot out (e.g. https://ntfy.sh/<secret-topic>) */
  ALERT_WEBHOOK_URL: z.string().default(''),
  TZ: z.string().default('Asia/Jerusalem'),
});

export type Config = z.infer<typeof schema> & {
  /** true when the bot runs on the admin's own number */
  personalMode: boolean;
  authDir: string;
  dbPath: string;
};

export function loadConfig(env: Record<string, string | undefined> = process.env): Config {
  const parsed = schema.safeParse(env);
  if (!parsed.success) {
    // never print env values (secrets) — only which keys are wrong
    const keys = parsed.error.issues.map((i) => i.path.join('.')).join(', ');
    throw new Error(`Invalid configuration in .env: ${keys}`);
  }
  const c = parsed.data;
  const waNumber = c.WA_PHONE_NUMBER || c.ADMIN_NUMBER;
  return {
    ...c,
    WA_PHONE_NUMBER: waNumber,
    personalMode: !!c.ADMIN_NUMBER && waNumber === c.ADMIN_NUMBER,
    authDir: path.resolve(c.DATA_DIR, 'auth'),
    dbPath: path.resolve(c.DATA_DIR, 'bot.db'),
  };
}
