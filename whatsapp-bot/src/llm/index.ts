import type { Logger } from 'pino';
import type { Config } from '../config.js';
import type { Store } from '../db/store.js';
import { ClaudeProvider } from './claude.js';
import { GeminiProvider } from './gemini.js';
import { GroqProvider } from './groq.js';
import { ManagedLLM, type ModelTier } from './managed.js';
import { MockProvider } from './mock.js';
import type { LLMProvider } from './LLMProvider.js';

/** LLM_PROVIDER=gemini|groq|claude|mock — the one-env-var swap. */
export function createLLM(cfg: Config, store: Store, log: Logger): ManagedLLM {
  let provider: LLMProvider;
  let tiers: ModelTier[];
  switch (cfg.LLM_PROVIDER) {
    case 'gemini':
      provider = new GeminiProvider(cfg.GEMINI_API_KEY);
      tiers = [{ model: cfg.GEMINI_MODEL, rpm: cfg.LLM_RPM, rpd: cfg.LLM_RPD }];
      if (cfg.GEMINI_FALLBACK_MODEL && cfg.GEMINI_FALLBACK_MODEL !== cfg.GEMINI_MODEL) {
        tiers.push({ model: cfg.GEMINI_FALLBACK_MODEL, rpm: cfg.FALLBACK_RPM, rpd: cfg.FALLBACK_RPD });
      }
      break;
    case 'groq':
      provider = new GroqProvider(cfg.GROQ_API_KEY);
      tiers = [{ model: cfg.GROQ_MODEL, rpm: cfg.LLM_RPM, rpd: cfg.LLM_RPD }];
      break;
    case 'claude':
      provider = new ClaudeProvider(cfg.ANTHROPIC_API_KEY);
      tiers = [{ model: cfg.CLAUDE_MODEL, rpm: cfg.LLM_RPM, rpd: cfg.LLM_RPD }];
      break;
    case 'mock':
      provider = new MockProvider();
      tiers = [{ model: 'mock', rpm: cfg.LLM_RPM, rpd: cfg.LLM_RPD }];
      break;
  }
  return new ManagedLLM(provider, tiers, store, log.child({ mod: 'llm' }));
}

export { TiredError } from './LLMProvider.js';
