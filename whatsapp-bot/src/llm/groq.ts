import { parseRetryAfter, RateLimitError, type LLMProvider, type LLMRequest, type LLMResult } from './LLMProvider.js';

/**
 * Groq (free tier, OpenAI-compatible API). Text only: images/voice notes are
 * described to the model as "[image]" / "[voice note]". Set LLM_RPM/LLM_RPD to
 * your Groq limits (console.groq.com/settings/limits).
 */
export class GroqProvider implements LLMProvider {
  readonly name = 'groq';
  readonly supportsImages = false;
  readonly supportsAudio = false;
  constructor(private readonly apiKey: string) {
    if (!apiKey) throw new Error('GROQ_API_KEY is missing');
  }

  async generate(req: LLMRequest, model: string): Promise<LLMResult> {
    const messages = [
      { role: 'system', content: req.system },
      ...req.turns.map((t) => ({
        role: t.role === 'model' ? 'assistant' : 'user',
        content: t.parts.map((p) => ('text' in p ? p.text : `[${p.media.mimeType.split('/')[0]} attached]`)).join('\n'),
      })),
    ];
    const res = await fetch('https://api.groq.com/openai/v1/chat/completions', {
      method: 'POST',
      headers: { 'content-type': 'application/json', authorization: `Bearer ${this.apiKey}` },
      body: JSON.stringify({
        model,
        messages,
        temperature: req.temperature ?? 1.0,
        max_tokens: req.maxOutputTokens ?? 1024,
        response_format: req.json ? { type: 'json_object' } : undefined,
      }),
    });
    if (res.status === 429) {
      const ra = Number(res.headers.get('retry-after'));
      throw new RateLimitError('groq 429', ra ? ra * 1000 : parseRetryAfter(await res.text()));
    }
    if (!res.ok) throw new Error(`groq HTTP ${res.status}`);
    const data = (await res.json()) as { choices?: { message?: { content?: string } }[] };
    const text = data.choices?.[0]?.message?.content?.trim() ?? '';
    if (!text) throw new Error('groq: empty response');
    return { text, model };
  }
}
