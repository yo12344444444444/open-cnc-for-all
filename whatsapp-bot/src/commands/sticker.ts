import { defineCommand } from './types.js';
import { downloadChecked, findMedia, MediaError, mediaProblem } from '../util/media.js';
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
    if (mediaProblem(media)) {
      await ctx.reply('התמונה ענקית מדי 🐘');
      return;
    }
    let webp: Buffer;
    try {
      webp = await makeSticker(await downloadChecked(media), {
        caption: ctx.args,
        pack: `${ctx.cfg.BOT_NAME} 🤖`,
        author: ctx.msg.senderName || 'the group',
      });
    } catch (e) {
      if (!(e instanceof MediaError)) throw e;
      await ctx.reply(e.userMessage);
      return;
    }
    await ctx.sendSticker(webp);
  },
});
