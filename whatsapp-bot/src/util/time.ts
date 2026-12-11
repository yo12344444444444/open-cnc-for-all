export const sleep = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));

export const randInt = (min: number, max: number) => min + Math.floor(Math.random() * (Math.max(0, max - min) + 1));

/** "2026-12-11" in the configured time zone — daily counters reset at local midnight. */
export function dayKey(now = Date.now(), tz = process.env.TZ || 'Asia/Jerusalem'): string {
  return new Intl.DateTimeFormat('en-CA', { timeZone: tz, year: 'numeric', month: '2-digit', day: '2-digit' }).format(now);
}

export const pick = <T>(arr: readonly T[]): T => arr[Math.floor(Math.random() * arr.length)]!;
