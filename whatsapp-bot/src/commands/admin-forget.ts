import { defineCommand } from './types.js';

export default defineCommand({
  name: 'forget',
  aliases: ['forget', 'שכח'],
  prefix: '/',
  description: 'מחיקת הזיכרון של קבוצה (בקבוצה: הקבוצה הזו. בפרטי: /forget <groupId|all>)',
  usage: '/forget',
  adminOnly: true,
  where: 'both',
  async run(ctx) {
    let targets: string[];
    if (ctx.msg.isGroup) targets = [ctx.msg.chatId];
    // "all" = every chat with stored data, also groups since removed from ALLOWED_GROUPS
    else if (ctx.args.trim() === 'all') targets = [...new Set([...ctx.cfg.ALLOWED_GROUPS, ...ctx.store.storedChatIds()])];
    else if (ctx.args.trim()) targets = [ctx.args.trim()];
    else {
      await ctx.reply('איזו קבוצה? /forget <groupId> או /forget all');
      return;
    }
    for (const t of targets) ctx.store.forgetGroup(t);
    ctx.log.info({ targets }, 'memory wiped by admin');
    await ctx.reply(`🧽 נמחק. אני לא זוכר כלום מ-${targets.length} קבוצות. מי אתם בכלל? 😶`);
  },
});
