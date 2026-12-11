import { defineCommand } from './types.js';
import { dayKey } from '../util/time.js';

export default defineCommand({
  name: 'status',
  aliases: ['status', 'סטטוס'],
  prefix: '/',
  description: 'שימוש היום, תקציב שנשאר, הגדרות',
  usage: '/status',
  adminOnly: true,
  where: 'both',
  async run(ctx) {
    const { cfg, llm } = ctx;
    const usage = ctx.store.allUsage(dayKey());
    const tiers = llm.tiers.map((t) => {
      const used = usage.find((u) => u.key === `llm:${t.model}`)?.count ?? 0;
      return `• ${t.model}: ${used}/${t.rpd} היום (${t.rpm}/דקה)`;
    });
    const groups = usage.filter((u) => u.key.startsWith('replies:')).map((u) => `• ${u.key.slice(8)}: ${u.count}/${cfg.GROUP_DAILY_CAP}`);
    await ctx.reply(
      [
        `📊 סטטוס (${cfg.LLM_PROVIDER}, ${cfg.personalMode ? 'מספר אישי ⚠️' : 'מספר נפרד'})`,
        'LLM:',
        ...tiers,
        'תגובות לקבוצה:',
        ...(groups.length ? groups : ['• אין עדיין']),
        `קבוצות מאושרות: ${cfg.ALLOWED_GROUPS.length}`,
      ].join('\n'),
    );
  },
});
