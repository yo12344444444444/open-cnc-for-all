/**
 * Robustly pull a JSON object out of an LLM answer. Models in "JSON mode" still sometimes wrap the
 * object in ```json fences, add a sentence before/after it, or return a one-element array.
 * Throws when nothing parseable is found.
 */
export function parseJsonObject<T extends object = Record<string, unknown>>(raw: string): Partial<T> {
  const text = raw.trim();
  const candidates: string[] = [text];
  const fenced = /```(?:json)?\s*([\s\S]*?)```/i.exec(text);
  if (fenced?.[1]) candidates.push(fenced[1].trim());
  const first = text.indexOf('{');
  const last = text.lastIndexOf('}');
  if (first >= 0 && last > first) candidates.push(text.slice(first, last + 1));
  for (const c of candidates) {
    try {
      let v: unknown = JSON.parse(c);
      if (Array.isArray(v)) v = v[0];
      if (v && typeof v === 'object' && !Array.isArray(v)) return v as Partial<T>;
    } catch {
      /* try the next candidate */
    }
  }
  throw new Error('LLM did not return a JSON object');
}
