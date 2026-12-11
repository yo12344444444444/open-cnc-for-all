import { defineCommand } from './types.js';
import { findMedia, MAX_AUDIO_SECONDS, MAX_MEDIA_BYTES, toPart } from '../util/media.js';
import type { Part } from '../llm/LLMProvider.js';

/**
 * Free-form chat: "!בוט ...", "@<name> ...", or a quote-reply to the bot.
 * Photos and voice notes (attached, or the message you reply to) go straight to the LLM.
 */
export default defineCommand({
  name: 'chat',
  aliases: [], // reached via wake word / @name / reply, never by alias
  prefix: '!',
  description: 'לדבר איתי חופשי',
  usage: "!בוט <מה שבא לך>  ·  @ג'רבי ...  ·  ריפליי להודעה שלי",
  usesLLM: true,
  where: 'both',
  hidden: true,
  async run(ctx) {
    const media = findMedia(ctx.msg, ['image', 'sticker', 'audio']);
    const parts: Part[] = [];
    let instructions = 'Reply to the last message as yourself, in character. Use the chat context if relevant.';

    if (media) {
      const isAudio = media.kind === 'audio';
      const p = ctx.llm.provider;
      if ((isAudio && !p.supportsAudio) || (!isAudio && !p.supportsImages)) {
        await ctx.reply(isAudio ? 'אין לי אוזניים כרגע 🙉 תכתבו לי' : 'אין לי עיניים כרגע 🙈 תתארו לי במילים');
        return;
      }
      if (isAudio && (media.seconds ?? 0) > MAX_AUDIO_SECONDS) {
        await ctx.reply('מה זה הפודקאסט הזה 😂 עד 3 דקות בבקשה');
        return;
      }
      if ((media.size ?? 0) > MAX_MEDIA_BYTES) {
        await ctx.reply('הקובץ הזה כבד לי מדי 🏋️');
        return;
      }
      parts.push(await toPart(media));
      instructions = isAudio
        ? 'The user attached a voice note. Listen to it and reply to what was said, in character, briefly (you may quote a funny bit of it).'
        : 'The user attached an image. React to it in character: roast it / describe it / answer their question about it. ' +
          'If there are people in it, joke about the situation, objects, vibe or pose — NEVER about their face, body, weight or looks.';
    }

    const prompt = ctx.args || (media ? '' : '(called you without saying anything)');
    const answer = await ctx.ask('chat', prompt, { instructions, withHistory: true, media: parts });
    await ctx.reply(answer);
  },
});
