import { defineCommand } from './types.js';

export default defineCommand({
  name: 'song',
  aliases: ['שיר', 'song'],
  prefix: '!',
  description: 'שיר מחורז מצחיק על מה שתבקשו',
  usage: '!שיר <נושא>',
  usesLLM: true,
  async run(ctx) {
    if (!ctx.args) {
      await ctx.reply('על מה השיר? !שיר על הבוס שלי 🎤');
      return;
    }
    const song = await ctx.ask('song', `שיר על: ${ctx.args.slice(0, 300)}`, {
      temperature: 1.1,
      instructions:
        'Write a short, funny, ORIGINAL rhyming poem (4–8 short lines) about the topic, in Hebrew (English if asked in English). ' +
        'Real rhymes, punchline at the end. Do not quote or parody lyrics of existing songs.',
    });
    await ctx.reply(`🎤 ${song}`);
  },
});
