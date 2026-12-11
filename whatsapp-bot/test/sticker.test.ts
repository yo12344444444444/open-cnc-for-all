import fs from 'node:fs';
import sharp from 'sharp';
import { describe, expect, it } from 'vitest';
import { makeSticker } from '../src/util/sticker.js';

describe('sticker maker', () => {
  it('turns a photo into a 512x512 webp under 100KB, with a Hebrew caption', async () => {
    const img = await sharp({ create: { width: 800, height: 600, channels: 3, background: { r: 30, g: 120, b: 200 } } })
      .jpeg()
      .toBuffer();
    const out = await makeSticker(img, { caption: 'כשהבוט עונה לפני שסיימת לכתוב 😂', pack: 'test', author: 'bot' });
    const m = await sharp(out).metadata();
    expect(m.format).toBe('webp');
    expect([m.width, m.height]).toEqual([512, 512]);
    expect(out.length).toBeLessThan(100 * 1024);
    if (process.env.STICKER_PREVIEW) await sharp(out).png().toFile(process.env.STICKER_PREVIEW);
  });
  it('works without caption and on tall images', async () => {
    const img = await sharp({ create: { width: 300, height: 1200, channels: 4, background: '#ff0' } }).png().toBuffer();
    const out = await makeSticker(img, { pack: 'p', author: 'a' });
    expect((await sharp(out).metadata()).width).toBe(512);
  });
});
