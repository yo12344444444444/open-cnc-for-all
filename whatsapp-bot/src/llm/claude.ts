import { RateLimitError, type LLMProvider, type LLMRequest, type LLMResult } from './LLMProvider.js';

/** Anthropic Claude (paid API — here for when you outgrow the free tier). Images yes, audio no. */
export class ClaudeProvider implements LLMProvider {
  readonly name = 'claude';
  readonly supportsImages = true;
  readonly supportsAudio = false;
  constructor(private readonly apiKey: string) {
    if (!apiKey) throw new Error('ANTHROPIC_API_KEY is missing');
  }

  async generate(req: LLMRequest, model: string): Promise<LLMResult> {
    const messages = req.turns.map((t) => ({
      role: t.role === 'model' ? 'assistant' : 'user',
      content: t.parts.map((p) =>
        'text' in p
          ? { type: 'text', text: p.text }
          : p.media.mimeType.startsWith('image/')
            ? { type: 'image', source: { type: 'base64', media_type: p.media.mimeType, data: p.media.data.toString('base64') } }
            : { type: 'text', text: '[voice note attached — you cannot hear it]' },
      ),
    }));
    const res = await fetch('https://api.anthropic.com/v1/messages', {
      method: 'POST',
      headers: { 'content-type': 'application/json', 'x-api-key': this.apiKey, 'anthropic-version': '2023-06-01' },
      body: JSON.stringify({
        model,
        system: req.json ? `${req.system}\n\nRespond with a single JSON object only.` : req.system,
        messages,
        max_tokens: req.maxOutputTokens ?? 1024,
        temperature: Math.min(1, req.temperature ?? 1),
      }),
    });
    if (res.status === 429 || res.status === 529) {
      const ra = Number(res.headers.get('retry-after'));
      throw new RateLimitError(`claude ${res.status}`, ra ? ra * 1000 : undefined);
    }
    if (!res.ok) throw new Error(`claude HTTP ${res.status}`);
    const data = (await res.json()) as { content?: { type: string; text?: string }[] };
    const text = (data.content ?? []).filter((c) => c.type === 'text').map((c) => c.text).join('').trim();
    if (!text) throw new Error('claude: empty response');
    return { text, model };
  }
}
