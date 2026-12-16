import { z } from 'zod';
import { isApiError, userMessage } from '../errors';
import type { SignalDetectorService } from '../types';
import { AI_TIMEOUT_MS } from './aiInsightsApi';
import { endpoints } from './endpoints';
import type { HttpClient } from './http';

/** Only the fields this feature reads; the rest of the chat answer (quota, usage, disclaimer) is not needed here. */
const ChatReply = z.object({ reply: z.string(), model: z.string() });

/**
 * Stage 1 LLM extraction system instructions.
 * The model NEVER computes math or invents risk numbers: it only copies prices and
 * phrases from messy Arabic, English, or mixed Telegram signal text into strict JSON.
 * Every returned value is then validated by Zod and checked against the raw message
 * (`parseModelReply`), keeping total prompt size under `/ai/chat`'s 2,000-char limit.
 */
export const SIGNAL_EXTRACTION_SYSTEM_PROMPT = [
  'Extract the trade signal from the Telegram message in <message>. Reply with ONE JSON object only, with exactly these keys:',
  '{"symbol": string|null, "direction": "BUY"|"SELL"|"UNKNOWN", "entry_price": number|null, "entry_zone": [low, high]|null, "stop_loss": number|null, "take_profits": number[], "has_open_or_trailing_sl": boolean, "hype_phrases": string[], "is_pure_advertisement": boolean}',
  'Rules:',
  '- Copy each price exactly as written (Arabic digits -> Western digits). Never compute, round or invent a number; use null or [] when absent.',
  '- entry_zone only for a price range; entry_price is then null.',
  '- Distances in pips or points are not prices.',
  '- has_open_or_trailing_sl: true if SL is open, trailing or absent.',
  '- hype_phrases: exact hype phrases in the text ("مضمونة 100%", "دبل حسابك", "بدون انعكاس", "guaranteed", "zero risk", "VIP", "join now").',
  '- is_pure_advertisement: true if there is no entry, stop or target.',
  '- symbol: normalize Gold/XAU/USD/الذهب to "XAUUSD".',
].join('\n');

export function extractionPrompt(message: string): string {
  return `${SIGNAL_EXTRACTION_SYSTEM_PROMPT}\n<message>\n${message}\n</message>`;
}

/**
 * Backend (`api`) mode: uses the platform's existing LLM endpoint (`POST /api/v1/ai/chat`,
 * one unit of the daily chat quota). When the model cannot be reached, or its reply fails
 * Zod schema validation or the grounding check, the deterministic rule parser reads the
 * message instead and records why.
 */
export function apiSignalDetectorService(http: HttpClient): SignalDetectorService {
  return {
    reader: 'model',
    async extract(text, options) {
      // Loaded on first use, so the detector stays out of the startup bundle.
      const [{ extractSignal, SIGNAL_MAX_CHARS }, { parseModelReply }] = await Promise.all([
        import('@/domain/signalDetector'),
        import('../schemas/signalDetector'),
      ]);
      const message = text.trim().slice(0, SIGNAL_MAX_CHARS);
      let answer: z.infer<typeof ChatReply>;
      try {
        answer = await http.request('POST', endpoints.ai.chat, {
          body: { messages: [{ role: 'user', content: extractionPrompt(message) }], language: 'en' },
          schema: ChatReply,
          timeoutMs: AI_TIMEOUT_MS,
          ...(options?.signal ? { signal: options.signal } : {}),
        });
      } catch (e) {
        if (isApiError(e) && e.kind === 'aborted') throw e;
        return {
          extraction: extractSignal(message),
          method: 'rules',
          model: null,
          note: `The AI model could not be used (${userMessage(e)}), so the built-in rules read the message.`,
        };
      }
      const parsed = parseModelReply(answer.reply, message);
      if (parsed.ok) return { extraction: parsed.extraction, method: 'model', model: answer.model, note: null };
      return {
        extraction: extractSignal(message),
        method: 'rules',
        model: answer.model,
        note: `${parsed.reason} The built-in rules read the message instead.`,
      };
    },
  };
}
