import type { Part } from '../llm/LLMProvider.js';
import type { IncomingMessage, MediaRef } from '../transport/Transport.js';

export const MAX_AUDIO_SECONDS = 180;
export const MAX_MEDIA_BYTES = 12 * 1024 * 1024;

/** The image/voice note a trigger refers to: attached to the message, or the message it replies to. */
export function findMedia(msg: IncomingMessage, kinds: MediaRef['kind'][]): MediaRef | undefined {
  if (msg.media && kinds.includes(msg.media.kind)) return msg.media;
  if (msg.quoted?.media && kinds.includes(msg.quoted.media.kind)) return msg.quoted.media;
  return undefined;
}

/** "audio/ogg; codecs=opus" -> "audio/ogg" (Gemini wants the bare type) */
export const bareMime = (m: string) => m.split(';')[0]!.trim();

export async function toPart(media: MediaRef): Promise<Part> {
  const data = await media.download();
  const mimeType = media.kind === 'sticker' ? 'image/webp' : bareMime(media.mimeType);
  return { media: { mimeType, data } };
}
