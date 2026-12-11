import { defineCommand } from './types.js';
import { listVibes } from '../core/persona.js';

export default defineCommand({
  name: 'vibe',
  aliases: ['vibe', 'וייב'],
  prefix: '/',
  description: 'החלפת אופי (בקבוצה: לקבוצה הזו. בפרטי: ברירת מחדל לכולן)',
  usage: '/vibe <chill|roaster|drama-queen|wise-old-man>',
  adminOnly: true,
  where: 'both',
  async run(ctx) {
    const vibes = listVibes();
    const want = ctx.args.trim().toLowerCase();
    if (!want) {
      await ctx.reply(`הוייב עכשיו: *${ctx.vibe}*\nאפשרויות: ${vibes.join(', ')}`);
      return;
    }
    if (!vibes.includes(want)) {
      await ctx.reply(`אין וייב כזה 🤷 יש: ${vibes.join(', ')}\n(אפשר להוסיף קובץ ב-personas/)`);
      return;
    }
    if (ctx.msg.isGroup) ctx.store.setVibe(ctx.msg.chatId, want);
    else ctx.store.setKv('default_vibe', want);
    await ctx.reply(`הוייב עודכן ל-*${want}* ${ctx.msg.isGroup ? 'בקבוצה הזו' : 'כברירת מחדל'} ✨`);
  },
});
