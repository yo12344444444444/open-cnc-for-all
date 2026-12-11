import { defineCommand } from './types.js';

const MEDALS = ['🥇', '🥈', '🥉'];

export default defineCommand({
  name: 'leaderboard',
  aliases: ['טבלה', 'leaderboard', 'scores'],
  prefix: '!',
  description: 'טבלת הטריוויה של הקבוצה',
  usage: '!טבלה',
  async run(ctx) {
    const rows = ctx.store.leaderboard(ctx.msg.chatId);
    if (!rows.length) {
      await ctx.reply('הטבלה ריקה 🦗 תתחילו: !טריוויה');
      return;
    }
    const lines = rows.map((r, i) => `${MEDALS[i] ?? `${i + 1}.`} ${r.name} — ${r.points}`);
    await ctx.reply(`🏆 טבלת הגאונים:\n${lines.join('\n')}`);
  },
});
