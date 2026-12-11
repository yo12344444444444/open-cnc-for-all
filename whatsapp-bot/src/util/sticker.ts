import sharp from 'sharp';
import Sticker from 'wa-sticker-formatter';

const SIZE = 512;

const escapeMarkup = (s: string) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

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
      wrap: 'word',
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
  let img = sharp(image, { animated: false })
    .rotate() // respect phone EXIF orientation
    .resize(SIZE, SIZE, { fit: 'contain', background: { r: 0, g: 0, b: 0, alpha: 0 } })
    .ensureAlpha();

  const caption = opts.caption?.trim().slice(0, 80);
  if (caption) {
    const width = SIZE - 40;
    const [fg, bg] = await Promise.all([renderText(caption, 'white', width), renderText(caption, 'black', width)]);
    const meta = await sharp(fg).metadata();
    const w = meta.width ?? width;
    const h = Math.min(meta.height ?? 60, SIZE - 20);
    const left = Math.max(0, Math.round((SIZE - w) / 2));
    const top = Math.max(0, SIZE - h - 16);
    const outline = [-3, 0, 3].flatMap((dx) => [-3, 0, 3].map((dy) => ({ dx, dy }))).filter((o) => o.dx || o.dy);
    img = sharp(await img.png().toBuffer()).composite([
      ...outline.map((o) => ({ input: bg, left: Math.max(0, left + o.dx), top: Math.max(0, top + o.dy) })),
      { input: fg, left, top },
    ]);
  }

  const webp = await img.webp({ quality: 85 }).toBuffer();
  return new Sticker(webp, {
    pack: opts.pack,
    author: opts.author,
    type: 'default',
    quality: 80,
    maxSize: 100 * 1024, // WhatsApp's guideline for static stickers
  }).toBuffer();
}
