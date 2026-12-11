import { pick } from '../util/time.js';

/** Canned replies that never cost an LLM call. */

export const TIRED = [
  'אני גמור, אחי. תחזרו מחר 😴',
  'נגמרה לי הסוללה של המוח לבינתיים. מחר אני חוזר חזק 😴',
  'וואלה דיברתי מספיק להיום, הולך לישון. תתגעגעו 😴',
  'המוח שלי במילואים עד מחר. יאללה ביי 😴',
  "I'm tired, come back tomorrow 😴",
];

export const SLOW_DOWN = [
  'וואו וואו, לאט לאט 😅 תן לי לנשום דקה',
  'אחי אתה מפציץ אותי. דקה הפסקה 🫠',
  'רגע רגע, אני בוט לא מכונת ירייה 😤',
];

export const COOLDOWN = (sec: number) =>
  pick([`זה כבד לי, תנו לי ${sec} שניות לנוח 🥵`, `עוד ${sec} שניות ואני שלכם שוב ⏳`]);

export const OOPS = ['משהו נשבר לי במוח 🤯 נסו שוב עוד רגע', 'אופס, התבלבלתי. עוד פעם? 😵‍💫'];

export const tired = () => pick(TIRED);
export const slowDown = () => pick(SLOW_DOWN);
export const oops = () => pick(OOPS);
