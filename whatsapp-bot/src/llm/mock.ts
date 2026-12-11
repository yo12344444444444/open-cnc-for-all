import { pick } from '../util/time.js';
import type { LLMProvider, LLMRequest, LLMResult } from './LLMProvider.js';

/**
 * Offline stand-in used by tests and by `npm run cli` when no API key is set.
 * Returns canned but correctly-shaped answers for every task.
 */
export class MockProvider implements LLMProvider {
  readonly name = 'mock';
  readonly supportsImages = true;
  readonly supportsAudio = true;
  calls: LLMRequest[] = [];
  /** set to make the next N calls throw (tests) */
  failWith: Error[] = [];

  async generate(req: LLMRequest, model: string): Promise<LLMResult> {
    this.calls.push(req);
    const err = this.failWith.shift();
    if (err) throw err;
    const last = req.turns.at(-1)?.parts.map((p) => ('text' in p ? p.text : `[${p.media.mimeType}]`)).join(' ') ?? '';
    const hasMedia = req.turns.some((t) => t.parts.some((p) => 'media' in p));
    const text = (() => {
      switch (req.task) {
        case 'trivia':
          return JSON.stringify({
            question: 'איזו נבחרת זכתה במונדיאל 2022?',
            options: ['צרפת', 'ארגנטינה', 'ברזיל', 'קרואטיה'],
            answerIndex: 1,
            fact: 'מסי סוף סוף לקח את זה, אחרי פנדלים מול צרפת 🐐',
          });
        case 'wyr':
          return JSON.stringify({ question: 'מה הייתם מעדיפים?', a: 'לאכול רק שווארמה כל החיים', b: 'לא לאכול שווארמה אף פעם' });
        case 'decide':
          return 'אחרי ישיבת חירום של הקבינט הפנימי שלי... ההחלטה סופית! 🎭';
        case 'song':
          return 'יש לי שיר קטן,\nעל משהו גדול,\nאם לא צחקתם,\nזה בכלל לא בגללי 🎤';
        case 'roast':
          return 'וואלה הבנאדם הזה עונה להודעות כמו דואר ישראל 📮😂';
        case 'summary':
          return 'בקיצור: כולם דיברו, אף אחד לא החליט כלום, ומישהו שוב איחר 🙄';
        case 'memory':
          return 'הקבוצה צוחקת על דנה שתמיד מאחרת.';
        default:
          if (hasMedia) return 'ראיתי/שמעתי את זה. אין לי מילים. טוב, יש לי: וואו 😂';
          return pick([`חחח "${last.slice(0, 40)}"? באמת אחי? 😂`, 'שמע זה הכי לא קשור שיש 🤣', 'אני פה, אני פה, מה צריך יא נשמה 😎']);
      }
    })();
    return { text, model };
  }
}
