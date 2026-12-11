export const sleep = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));

export const randInt = (min: number, max: number) => min + Math.floor(Math.random() * (Math.max(0, max - min) + 1));

/** "2026-12-11" in the configured time zone — daily counters reset at local midnight. */
export function dayKey(now = Date.now(), tz = process.env.TZ || 'Asia/Jerusalem'): string {
  // built from parts: the en-CA *format* has changed between ICU versions, the parts haven't.
  // The result must stay "YYYY-MM-DD" — the usage table compares these strings when pruning.
  let fmt: Intl.DateTimeFormat;
  try {
    fmt = new Intl.DateTimeFormat('en-US', { timeZone: tz, year: 'numeric', month: '2-digit', day: '2-digit' });
  } catch {
    fmt = new Intl.DateTimeFormat('en-US', { timeZone: 'UTC', year: 'numeric', month: '2-digit', day: '2-digit' }); // bad TZ
  }
  const p = Object.fromEntries(fmt.formatToParts(now).map((x) => [x.type, x.value]));
  return `${p.year}-${p.month}-${p.day}`;
}

export const pick = <T>(arr: readonly T[]): T => arr[Math.floor(Math.random() * arr.length)]!;
