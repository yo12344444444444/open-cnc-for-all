import { defineCommand } from './types.js';

export default defineCommand({
  name: 'help',
  aliases: ['עזרה', 'help', 'פקודות', 'commands'],
  prefix: '!',
  description: 'רשימת פקודות',
  where: 'both',
  async run(ctx) {
    const { cfg } = ctx;
    const pub = ctx.commands.filter((c) => !c.hidden && !c.adminOnly);
    const lines = [
      `היי, אני ${cfg.BOT_NAME} 🤙 ככה מעירים אותי:`,
      `• !בוט <משהו>  /  @${cfg.BOT_NAME} <משהו>  /  ריפליי להודעה שלי`,
      '• שלחו תמונה או ריפליי לתמונה/הודעה קולית עם !בוט — אני רואה ושומע 👀👂',
      '',
      ...pub.map((c) => `• ${c.usage ?? `${c.prefix}${c.aliases[0]}`} — ${c.description}`),
    ];
    if (ctx.isAdmin) {
      const adm = ctx.commands.filter((c) => c.adminOnly);
      lines.push('', '👑 אדמין:', ...adm.map((c) => `• ${c.usage ?? `${c.prefix}${c.aliases[0]}`} — ${c.description}`));
    }
    await ctx.reply(lines.join('\n'));
  },
});
