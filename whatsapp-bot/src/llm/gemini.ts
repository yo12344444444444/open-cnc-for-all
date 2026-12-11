import { ApiError, GoogleGenAI, HarmBlockThreshold, HarmCategory, ThinkingLevel } from '@google/genai';
import { looksDaily, parseRetryAfter, RateLimitError, type LLMProvider, type LLMRequest, type LLMResult } from './LLMProvider.js';

/**
 * Google Gemini (free tier from https://aistudio.google.com/apikey).
 * Handles text, images and audio natively — voice notes and photos go straight in.
 */
export class GeminiProvider implements LLMProvider {
  readonly name = 'gemini';
  readonly supportsImages = true;
  readonly supportsAudio = true;
  private ai: GoogleGenAI;
  /** models that rejected thinkingConfig — we stop sending it to them */
  private noThinking = new Set<string>();

  constructor(apiKey: string) {
    if (!apiKey) throw new Error('GEMINI_API_KEY is missing (get a free one at https://aistudio.google.com/apikey)');
    this.ai = new GoogleGenAI({ apiKey });
  }

  /** ids of the models this key can use (for the startup sanity check) */
  async listModels(): Promise<string[]> {
    const out: string[] = [];
    const pager = await this.ai.models.list({ config: { pageSize: 100 } });
    for await (const m of pager) if (m.name) out.push(m.name.replace(/^models\//, ''));
    return out;
  }

  async generate(req: LLMRequest, model: string): Promise<LLMResult> {
    const contents = req.turns.map((t) => ({
      role: t.role,
      parts: t.parts.map((p) =>
        'text' in p ? { text: p.text } : { inlineData: { mimeType: p.media.mimeType, data: p.media.data.toString('base64') } },
      ),
    }));
    const call = async (withThinking: boolean) =>
      this.ai.models.generateContent({
        model,
        contents,
        config: {
          systemInstruction: req.system,
          temperature: req.temperature ?? 1.0,
          maxOutputTokens: req.maxOutputTokens ?? 2048,
          responseMimeType: req.json ? 'application/json' : undefined,
          // fast + cheap: a group-chat joke doesn't need deep reasoning
          thinkingConfig: withThinking ? { thinkingLevel: ThinkingLevel.LOW } : undefined,
          safetySettings: [
            { category: HarmCategory.HARM_CATEGORY_HARASSMENT, threshold: HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE },
            { category: HarmCategory.HARM_CATEGORY_HATE_SPEECH, threshold: HarmBlockThreshold.BLOCK_LOW_AND_ABOVE },
            { category: HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT, threshold: HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE },
            { category: HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT, threshold: HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE },
          ],
        },
      });

    try {
      let res;
      try {
        res = await call(!this.noThinking.has(model));
      } catch (e) {
        if (e instanceof ApiError && e.status === 400 && /think/i.test(e.message) && !this.noThinking.has(model)) {
          this.noThinking.add(model);
          res = await call(false);
        } else throw e;
      }
      const text = (res.text ?? '').trim();
      if (!text) throw new Error(`empty response (finish: ${res.candidates?.[0]?.finishReason ?? 'unknown'})`);
      return { text, model };
    } catch (e) {
      if (e instanceof ApiError && (e.status === 429 || e.status === 503)) {
        throw new RateLimitError(`gemini ${e.status}`, parseRetryAfter(e.message), looksDaily(e.message));
      }
      throw e;
    }
  }
}
