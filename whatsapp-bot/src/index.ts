import { loadConfig } from './config.js';
import { createLogger } from './util/logger.js';
import { pushAlert } from './util/alert.js';
import { Store } from './db/store.js';
import { createLLM } from './llm/index.js';
import { GeminiProvider } from './llm/gemini.js';
import { loadCommands } from './commands/index.js';
import { BaileysTransport } from './transport/baileys.js';
import { Bot } from './bot.js';
import { withPrefix } from './core/text.js';

const cfg = loadConfig();
process.env.TZ = cfg.TZ;
const log = createLogger({ level: cfg.LOG_LEVEL, dir: cfg.LOG_DIR, toFile: true });

if (!cfg.ADMIN_NUMBER) {
  log.fatal('ADMIN_NUMBER is not set in .env (digits with country code, e.g. 972501234567)');
  process.exit(1);
}
if (cfg.personalMode) {
  log.warn('⚠️  PERSONAL-NUMBER MODE: the bot runs on your own WhatsApp. Unofficial clients can get numbers banned — see README.');
}
if (!cfg.ALLOWED_GROUPS.length) {
  log.warn('ALLOWED_GROUPS is empty — the bot only answers you in your private chat. Send /groups there to get group ids.');
}

const store = new Store(cfg.dbPath, { retentionDays: cfg.RETENTION_DAYS, maxPerGroup: cfg.MAX_MESSAGES_PER_GROUP });
const pruneNow = () => log.info({ deleted: store.prune() }, 'retention cleanup');
pruneNow();
const pruneTimer = setInterval(pruneNow, 6 * 3_600_000);
pruneTimer.unref();

const llm = createLLM(cfg, store, log);
log.info({ provider: cfg.LLM_PROVIDER, tiers: llm.tiers }, 'LLM ready');

// sanity check: do the configured Gemini models exist for this key? (one free metadata call, not a generation)
if (llm.provider instanceof GeminiProvider) {
  const gemini = llm.provider;
  void gemini
    .listModels()
    .then((models) => {
      for (const t of llm.tiers) {
        if (!models.includes(t.model)) {
          const flash = models.filter((m) => /flash/.test(m) && !/(tts|image|live|embedding|audio)/.test(m)).slice(0, 8);
          log.warn({ model: t.model, available: flash }, 'configured Gemini model not found for this key — check GEMINI_MODEL');
        }
      }
    })
    .catch((e) => log.warn({ err: (e as Error).message }, 'could not list Gemini models (bad key or network?)'));
}

const alert = async (text: string) => {
  log.fatal({ alert: text }, 'ALERT');
  try {
    store.setKv('pending_alert', text);
  } catch (e) {
    log.warn({ err: e }, 'could not store the pending alert');
  }
  await pushAlert(cfg.ALERT_WEBHOOK_URL, text, log);
};

// When WhatsApp logged us out / replaced / banned the session, stay up but idle. Exiting would make
// PM2/Docker restart us straight into a reconnect or a new pairing-code request — a loop that looks
// exactly like the bot-like behaviour that gets numbers banned.
let idleKeepAlive: NodeJS.Timeout | undefined;
const goIdle = (status: string) => {
  if (idleKeepAlive) return;
  log.error({ status }, 'WhatsApp connection ended for good — staying idle. Fix the cause, then restart the bot.');
  idleKeepAlive = setInterval(() => undefined, 3_600_000); // intentionally NOT unref'd
};

const transport = new BaileysTransport(cfg, log, {
  alert,
  onTerminal: goIdle,
  onOpen: async () => {
    // tell the owner (privately) about anything that happened while we were down
    const pending = store.getKv('pending_alert');
    if (!pending) return;
    store.setKv('pending_alert', '');
    const adminChat = `${cfg.ADMIN_NUMBER}@s.whatsapp.net`;
    try {
      await transport.sendText(adminChat, withPrefix(`חזרתי לפעול ✅ (היה: ${pending.slice(0, 300)})`));
    } catch (e) {
      log.warn({ err: e }, 'could not send the admin the reconnect note');
    }
  },
});

const bot = new Bot({ cfg, store, llm, transport, log, commands: await loadCommands() });
log.info({ commands: bot.commands.map((c) => c.name), bot: cfg.BOT_NAME, groups: cfg.ALLOWED_GROUPS.length }, 'starting');
await transport.start((m) => bot.handle(m));

// -------------------------------------------------------------- shutdown
let stopping = false;
async function shutdown(signal: string, code = 0) {
  if (stopping) return;
  stopping = true;
  log.info({ signal }, 'shutting down…');
  const force = setTimeout(() => process.exit(code), 10_000);
  force.unref();
  try {
    await bot.stop(5000); // stop taking messages, let in-flight replies finish
    await transport.stop();
    clearInterval(idleKeepAlive);
    store.close();
  } catch (e) {
    log.error({ err: e }, 'error during shutdown');
  }
  log.info('bye 👋');
  setTimeout(() => process.exit(code), 300); // let the log transport drain
}
process.on('SIGINT', () => void shutdown('SIGINT'));
process.on('SIGTERM', () => void shutdown('SIGTERM'));
process.on('unhandledRejection', (e) => log.error({ err: e }, 'unhandled rejection'));
process.on('uncaughtException', (e) => {
  log.fatal({ err: e }, 'uncaught exception — exiting (PM2/Docker will restart)');
  void shutdown('uncaughtException', 1);
});
