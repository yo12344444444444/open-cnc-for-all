import fs from 'node:fs';
import path from 'node:path';
import pino, { type Logger } from 'pino';

/** Keys that must never reach a log line. */
const SECRET_KEYS = [
  'apiKey',
  'api_key',
  'token',
  'accessToken',
  'password',
  'secret',
  'GEMINI_API_KEY',
  'GROQ_API_KEY',
  'ANTHROPIC_API_KEY',
  'ALERT_WEBHOOK_URL',
  'authorization',
  'Authorization',
  'headers["x-api-key"]',
  'headers["x-goog-api-key"]',
  'headers.authorization',
  'headers.Authorization',
  'creds',
  'keys',
  'noiseKey',
  'signedIdentityKey',
  'signedPreKey',
  'advSecretKey',
  'pairingCode',
];
/** Keys that must never reach a log line — at the top level and up to two objects deep. */
const REDACT = SECRET_KEYS.flatMap((k) => [k, `*.${k}`, `*.*.${k}`]);

let root: Logger | undefined;

/**
 * JSON logs to stdout (Docker/PM2 collect these) + a rotating file in LOG_DIR
 * (daily, 10 MB max per file, last 7 files kept).
 */
export function createLogger(opts: { level: string; dir?: string; toFile?: boolean }): Logger {
  const targets: pino.TransportTargetOptions[] = [
    { target: 'pino/file', level: opts.level, options: { destination: 1 } },
  ];
  if (opts.toFile && opts.dir) {
    fs.mkdirSync(opts.dir, { recursive: true });
    targets.push({
      target: 'pino-roll',
      level: opts.level,
      options: {
        file: path.resolve(opts.dir, 'bot'),
        extension: '.log',
        frequency: 'daily',
        size: '10m',
        mkdir: true,
        limit: { count: 7 },
      },
    });
  }
  root = pino({ level: opts.level, redact: { paths: REDACT, censor: '[secret]' } }, pino.transport({ targets }));
  return root;
}

/** Silent-ish logger for tests and the CLI. */
export function quietLogger(level = 'silent', dest?: pino.DestinationStream): Logger {
  const opts = { level, redact: { paths: REDACT, censor: '[secret]' } };
  return dest ? pino(opts, dest) : pino(opts);
}

export function getLogger(): Logger {
  return root ?? quietLogger('info');
}
