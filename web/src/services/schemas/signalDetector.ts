import { z } from 'zod';
import {
  groundingErrors,
  normalizeSignalSymbol,
  type ExtractedSignal,
  type SignalDirection,
} from '@/domain/signalDetector';

/**
 * Runtime Zod schemas for Stage 1 of the Signal BS Detector pipeline.
 * Validates LLM extraction JSON before it ever reaches the deterministic audit engine.
 */

export const SignalDirectionSchema: z.ZodType<SignalDirection> = z.enum(['BUY', 'SELL', 'UNKNOWN']);

const PositivePriceSchema = z.number().positive();

export const ExtractedSignalSchema = z.object({
  symbol: z.string().min(1).nullable().transform((s) => normalizeSignalSymbol(s)),
  direction: SignalDirectionSchema,
  entry_price: PositivePriceSchema.nullable(),
  entry_zone: z.tuple([PositivePriceSchema, PositivePriceSchema]).nullable(),
  stop_loss: PositivePriceSchema.nullable(),
  take_profits: z.array(PositivePriceSchema).max(10),
  has_open_or_trailing_sl: z.boolean(),
  hype_phrases: z.array(z.string().min(1)).max(20),
  is_pure_advertisement: z.boolean(),
}) satisfies z.ZodType<ExtractedSignal>;

/** Alias matching earlier imports. */
export const SignalExtractionSchema = ExtractedSignalSchema;

export type ExtractedSignalInput = z.input<typeof ExtractedSignalSchema>;
export type ExtractedSignalOutput = z.output<typeof ExtractedSignalSchema>;

export type ModelReplyResult = { ok: true; extraction: ExtractedSignal } | { ok: false; reason: string };

/**
 * Parses and grounds the model's JSON reply against the original pasted message:
 *  1. Extracts the JSON object (with or without markdown code fences).
 *  2. Validates strictly against `ExtractedSignalSchema` (normalizing Gold/الذهب to "XAUUSD").
 *  3. Verifies every returned price and hype phrase actually appears in the raw message.
 * Any failure rejects the answer so the caller falls back to the deterministic rule parser.
 */
export function parseModelReply(reply: string, message: string): ModelReplyResult {
  const start = reply.indexOf('{');
  const end = reply.lastIndexOf('}');
  if (start < 0 || end <= start) return { ok: false, reason: 'The model did not return a JSON object.' };

  let json: unknown;
  try {
    json = JSON.parse(reply.slice(start, end + 1));
  } catch {
    return { ok: false, reason: 'The model returned malformed JSON.' };
  }

  const parsed = ExtractedSignalSchema.safeParse(json);
  if (!parsed.success) {
    return { ok: false, reason: `The model's answer does not match the schema (${parsed.error.issues[0]?.path.join('.') || 'root'}).` };
  }

  const extraction: ExtractedSignal = parsed.data;
  const unknown = groundingErrors(extraction, message);
  if (unknown.length) {
    return { ok: false, reason: `The model returned values that are not in the message: ${unknown.join(', ')}.` };
  }

  return { ok: true, extraction };
}
