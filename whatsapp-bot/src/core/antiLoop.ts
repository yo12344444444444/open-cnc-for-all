import { BOT_PREFIX, cleanText } from './text.js';
import type { IncomingMessage } from '../transport/Transport.js';

export type IgnoreReason =
  | 'bot-prefix'
  | 'own-bot-message'
  | 'status-broadcast'
  | 'stale'
  | 'empty'
  | null;

const MAX_AGE_MS = 2 * 60_000;

/**
 * The first gate every message passes. Anything that returns a reason is dropped
 * silently — never stored, never answered. This is what stops bot↔bot loops and
 * the bot replying to its own echoes.
 */
export function ignoreReason(
  msg: IncomingMessage,
  isOwnBotMessage: (id: string) => boolean,
  now = Date.now(),
): IgnoreReason {
  if (msg.chatId === 'status@broadcast' || msg.chatId.endsWith('@broadcast') || msg.chatId.endsWith('@newsletter'))
    return 'status-broadcast';
  // anything that starts with the robot emoji — ours, or another bot that copied the convention
  if (cleanText(msg.text).startsWith(BOT_PREFIX)) return 'bot-prefix';
  if (isOwnBotMessage(msg.id)) return 'own-bot-message';
  // don't answer a backlog after reconnecting
  if (msg.timestamp && now - msg.timestamp > MAX_AGE_MS) return 'stale';
  if (!cleanText(msg.text) && !msg.media) return 'empty';
  return null;
}
