import sharp from 'sharp';
import type { Part } from '../llm/LLMProvider.js';
import type { IncomingMessage, MediaRef } from '../transport/Transport.js';

export const MAX_AUDIO_SECONDS = 180;
export const MAX_MEDIA_BYTES = 12 * 1024 * 1024;
/** ~3 min of WhatsApp opus is < 1 MB; a 128 kbps mp3 is ~3 MB. Bigger = long audio (tokens!) or junk. */
export const MAX_AUDIO_BYTES = 4 * 1024 * 1024;
/** decompression-bomb guard for every image we decode (8192 x 8192 ≈ 67 MP; phone photos are ≤ 50 MP) */
export const MAX_IMAGE_PIXELS = 8192 * 8192;
/** images are re-encoded to at most this edge before they go to the LLM (smaller upload, same answer) */
const LLM_IMAGE_EDGE = 1536;

/** A media problem with a ready, user-facing (Hebrew) explanation. */
export class MediaError extends Error {
  constructor(readonly userMessage: string) {
    super(userMessage);
    this.name = 'MediaError';
  }
}

const TOO_BIG = 'הקובץ הזה כבד לי מדי 🏋️';
const TOO_LONG = 'מה זה הפודקאסט הזה 😂 עד 3 דקות בבקשה';
const BROKEN = 'לא הצלחתי לפתוח את הקובץ הזה 🤕 אולי הוא שבור?';

/** The image/voice note a trigger refers to: attached to the message, or the message it replies to. */
export function findMedia(msg: IncomingMessage, kinds: MediaRef['kind'][]): MediaRef | undefined {
  if (msg.media && kinds.includes(msg.media.kind)) return msg.media;
  if (msg.quoted?.media && kinds.includes(msg.quoted.media.kind)) return msg.quoted.media;
  return undefined;
}

/** "audio/ogg; codecs=opus" -> "audio/ogg" (Gemini wants the bare type) */
export const bareMime = (m: string) => (m ?? '').split(';')[0]!.trim().toLowerCase();

const maxBytesFor = (media: MediaRef) => (media.kind === 'audio' ? MAX_AUDIO_BYTES : MAX_MEDIA_BYTES);

/**
 * Checks what we can know BEFORE downloading (size / length from the message metadata).
 * Returns a user-facing reason to refuse, or undefined if it looks OK.
 */
export function mediaProblem(media: MediaRef): string | undefined {
  if (media.kind === 'audio' && (media.seconds ?? 0) > MAX_AUDIO_SECONDS) return TOO_LONG;
  if ((media.size ?? 0) > maxBytesFor(media)) return TOO_BIG;
  return undefined;
}

/** Download with the limits re-checked on the actual bytes (metadata can be missing or lie). */
export async function downloadChecked(media: MediaRef): Promise<Buffer> {
  const pre = mediaProblem(media);
  if (pre) throw new MediaError(pre);
  let data: Buffer;
  try {
    data = await media.download();
  } catch {
    throw new MediaError(BROKEN);
  }
  if (!data?.length) throw new MediaError(BROKEN);
  if (data.length > maxBytesFor(media)) throw new MediaError(TOO_BIG);
  return data;
}

const AUDIO_MIMES = new Set([
  'audio/ogg', 'audio/opus', 'audio/mpeg', 'audio/mp3', 'audio/mp4', 'audio/m4a', 'audio/aac',
  'audio/wav', 'audio/x-wav', 'audio/webm', 'audio/flac', 'audio/aiff',
]);

/** Media → LLM part. Images/stickers are decoded safely (pixel limit, first frame) and re-encoded as JPEG. */
export async function toPart(media: MediaRef): Promise<Part> {
  const data = await downloadChecked(media);
  if (media.kind === 'audio') {
    const mime = bareMime(media.mimeType);
    // WhatsApp voice notes are ogg/opus; an unknown/garbled type is almost always that too
    return { media: { mimeType: AUDIO_MIMES.has(mime) ? mime : 'audio/ogg', data } };
  }
  try {
    const jpeg = await sharp(data, { limitInputPixels: MAX_IMAGE_PIXELS, animated: false })
      .rotate()
      .resize(LLM_IMAGE_EDGE, LLM_IMAGE_EDGE, { fit: 'inside', withoutEnlargement: true })
      .flatten({ background: '#ffffff' }) // transparent stickers → white, not black
      .jpeg({ quality: 82 })
      .toBuffer();
    return { media: { mimeType: 'image/jpeg', data: jpeg } };
  } catch (e) {
    throw imageError(e);
  }
}

/** sharp failure → user-facing MediaError ("too big" for pixel bombs, "broken" otherwise) */
export function imageError(e: unknown): MediaError {
  if (e instanceof MediaError) return e;
  return new MediaError(/pixel limit/i.test(String((e as Error)?.message)) ? TOO_BIG : BROKEN);
}
