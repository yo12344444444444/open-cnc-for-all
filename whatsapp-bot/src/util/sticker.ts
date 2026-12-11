import sharp from 'sharp';
import Sticker from 'wa-sticker-formatter';
import { imageError, MAX_IMAGE_PIXELS } from './media.js';

const SIZE = 512;

const SIZE_LIMIT = 100 * 1024; // WhatsApp's guideline for static stickers
/** the caption may use at most this box (it is scaled down to fit) */
const TEXT_MAX_W = SIZE - 24;
const TEXT_MAX_H = Math.round(SIZE * 0.45);

/** Pango markup: escape everything that could open a tag/entity or close the attribute */
export const escapeMarkup = (s: string) =>
  s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');

/** one line-ish of plain text: no control chars (Pango rejects some), no invisible bidi overrides */
const cleanCaption = (s: string) =>
  s
    .replace(/[\u0000-\u0008\u000b-\u001f\u007f\u202a-\u202e\u2066-\u2069]/g, '')
    .trim()
    .slice(0, 80);

/** Render caption text (Pango handles Hebrew RTL + emoji) as a transparent PNG. */
async function renderText(text: string, color: string, width: number): Promise<Buffer> {
  const size = text.length > 40 ? 26 : text.length > 20 ? 34 : 44;
  return sharp({
    text: {
      text: `<span foreground="${color}" font_weight="heavy" size="${size}pt">${escapeMarkup(text)}</span>`,
      font: 'sans',
      rgba: true,
      width,
      align: 'centre',
      wrap: 'word-char', // a 80-char word with no spaces still wraps
      dpi: 72,
    },
  })
    .png()
    .toBuffer();
}

/**
 * Turn any image into a WhatsApp sticker: 512x512 transparent WebP with optional
 * caption (white text, black outline) at the bottom, plus sticker-pack metadata.
 */
export async function makeSticker(image: Buffer, opts: { caption?: string; pack: string; author: string }): Promise<Buffer> {
  // decode safely: pixel limit (decompression bombs), first frame only (animated webp/gif), lenient on
  // slightly truncated phone JPEGs; a corrupt file becomes a MediaError with a friendly message
  let base: Buffer;
  try {
    base = await sharp(image, { animated: false, limitInputPixels: MAX_IMAGE_PIXELS, failOn: 'error' })
      .rotate() // respect phone EXIF orientation
      .resize(SIZE, SIZE, { fit: 'contain', background: { r: 0, g: 0, b: 0, alpha: 0 } })
      .ensureAlpha()
      .png()
      .toBuffer();
  } catch (e) {
    throw imageError(e);
  }
  let img = sharp(base);

  const caption = cleanCaption(opts.caption ?? '');
  if (caption) {
    const rendered = await Promise.all([renderText(caption, 'white', TEXT_MAX_W), renderText(caption, 'black', TEXT_MAX_W)]);
    // Pango can still overflow (huge emoji, very long words): scale the text down into its box
    const [fg, bg] = await Promise.all(
      rendered.map(async (b) => {
        const m = await sharp(b).metadata();
        if ((m.width ?? 0) <= TEXT_MAX_W && (m.height ?? 0) <= TEXT_MAX_H) return b;
        return sharp(b).resize(TEXT_MAX_W, TEXT_MAX_H, { fit: 'inside' }).png().toBuffer();
      }),
    );
    const meta = await sharp(fg!).metadata();
    const w = meta.width ?? TEXT_MAX_W;
    const h = meta.height ?? 60;
    const left = Math.max(0, Math.round((SIZE - w) / 2));
    const top = Math.max(0, SIZE - h - 16);
    const clampX = (x: number) => Math.min(Math.max(0, x), SIZE - w);
    const clampY = (y: number) => Math.min(Math.max(0, y), SIZE - h);
    const outline = [-3, 0, 3].flatMap((dx) => [-3, 0, 3].map((dy) => ({ dx, dy }))).filter((o) => o.dx || o.dy);
    img = sharp(base).composite([
      ...outline.map((o) => ({ input: bg!, left: clampX(left + o.dx), top: clampY(top + o.dy) })),
      { input: fg!, left, top },
    ]);
  }

  // encode under the size limit ourselves (noisy photos at q85 can exceed 100 KB)
  const flat = await img.png().toBuffer();
  let webp = Buffer.alloc(0);
  for (const quality of [85, 70, 55, 40, 25]) {
    webp = await sharp(flat).webp({ quality }).toBuffer();
    if (webp.length <= SIZE_LIMIT * 0.9) break;
  }
  return new Sticker(webp, {
    pack: opts.pack,
    author: opts.author,
    type: 'default',
    quality: 80,
    maxSize: SIZE_LIMIT,
  }).toBuffer();
}
