import { defineCommand } from './types.js';

export default defineCommand({
  name: 'optout',
  aliases: ['אל תצלה אותי', 'אל תצלי אותי', 'noroast', 'no roast'],
  prefix: '!',
  description: 'אני לא אצלה אותך יותר. לעולם.',
  usage: '!אל תצלה אותי',
  where: 'both',
  async run(ctx) {
    ctx.store.optOut(ctx.msg.senderId, ctx.msg.senderAltId);
    if (ctx.msg.senderName) {
      // remember the name under both JID variants (LID + phone) so name-based checks work from either
      ctx.store.rememberPerson(ctx.msg.senderId, ctx.msg.senderName);
      if (ctx.msg.senderAltId) ctx.store.rememberPerson(ctx.msg.senderAltId, ctx.msg.senderName);
    }
    await ctx.reply('סגור 🫡 נכנסת לרשימה המוגנת — לנצח. אף צלייה לא תיגע בך 😇');
  },
});
