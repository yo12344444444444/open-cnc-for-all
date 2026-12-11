import { defineCommand } from './types.js';

export default defineCommand({
  name: 'groups',
  aliases: ['groups', 'קבוצות'],
  prefix: '/',
  description: 'רשימת הקבוצות וה-IDs שלהן (להעתקה ל-ALLOWED_GROUPS)',
  usage: '/groups',
  adminOnly: true,
  where: 'private',
  async run(ctx) {
    const groups = await ctx.listGroups();
    if (!groups.length) {
      await ctx.reply('לא מצאתי קבוצות 🤷');
      return;
    }
    const lines = groups
      .slice(0, 60)
      .map((g) => `${ctx.cfg.ALLOWED_GROUPS.includes(g.id) ? '✅' : '▫️'} ${g.name}\n${g.id}`);
    await ctx.reply(`הקבוצות שלך (✅ = מאושרת):\n\n${lines.join('\n\n')}\n\nלהוספה: ALLOWED_GROUPS=id1,id2 ב-.env ואז ריסטרט`);
  },
});
