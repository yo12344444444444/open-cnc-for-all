import { defineCommand } from './types.js';
import { findMedia, MAX_MEDIA_BYTES } from '../util/media.js';
import { makeSticker } from '../util/sticker.js';

export default defineCommand({
  name: 'sticker',
  aliases: ['סטיקר', 'sticker'],
  prefix: '!',
  description: 'הופך תמונה לסטיקר (טקסט אופציונלי עליו)',
  usage: '!סטיקר [טקסט]  (בתגובה לתמונה, או ככיתוב של תמונה)',
  heavy: true,
  async run(ctx) {
    const media = findMedia(ctx.msg, ['image', 'sticker']);
    if (!media) {
      const other = findMedia(ctx.msg, ['video', 'audio', 'document']);
      await ctx.reply(other ? 'כרגע רק מתמונות 📸 (וידאו בגרסה הבאה, אולי)' : 'תעשו ריפליי לתמונה עם !סטיקר 📸');
      return;
    }
    if ((media.size ?? 0) > MAX_MEDIA_BYTES) {
      await ctx.reply('התמונה ענקית מדי 🐘');
      return;
    }
    const webp = await makeSticker(await media.download(), {
      caption: ctx.args,
      pack: `${ctx.cfg.BOT_NAME} 🤖`,
      author: ctx.msg.senderName || 'the group',
    });
    await ctx.sendSticker(webp);
  },
});
