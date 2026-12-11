import { defineCommand } from './types.js';

export default defineCommand({
  name: 'summary',
  aliases: ['סכם', 'סיכום', 'summary', 'tldr'],
  prefix: '!',
  description: 'מה פספסתי? סיכום מאז הפעם הקודמת שהעירו אותי',
  usage: '!סכם',
  usesLLM: true,
  heavy: true,
  async run(ctx) {
    const msgs = ctx.store
      .messagesSince(ctx.msg.chatId, ctx.previousTriggerTs, 150)
      .filter((m) => m.id !== ctx.msg.id && !m.text.startsWith('!'));
    if (msgs.length < 3) {
      await ctx.reply('לא קרה פה כלום מאז הפעם הקודמת 🦗');
      return;
    }
    const transcript = msgs.map((m) => `${m.sender_name}: ${m.text}`).join('\n');
    const summary = await ctx.ask('summary', `תסכם לי את זה:\n${transcript}`, {
      temperature: 0.8,
      instructions:
        'Summarize the group chat transcript for someone who missed it: max 6 short bullets (•), who said/decided what, in character and funny, ' +
        'but accurate — never invent things that were not said. Language: Hebrew unless the chat is in English.',
    });
    await ctx.reply(`📋 מה פספסתם (${msgs.length} הודעות):\n${summary}`);
  },
});
