import { z } from 'zod';
import {
  groundingErrors,
  normalizeSignalSymbol,
  type ExtractedSignal,
  type SignalDirection,
  type SignalFlagCode,
  type SignalFlagSeverity,
  type SignalVerdict,
} from '@/domain/signalDetector';

/**
 * Runtime Zod schemas for the Signal BS Detector (`POST /api/v1/ai/signal-detector`,
 * `docs/signal-detector.md`).
 */

export const SignalDirectionSchema: z.ZodType<SignalDirection> = z.enum(['BUY', 'SELL', 'UNKNOWN']);

export const SignalVerdictSchema: z.ZodType<SignalVerdict> = z.enum([
  'PROFESSIONAL_SETUP',
  'HIGH_RISK_CAUTION',
  'LIKELY_BS_TRAP',
]);

export const SignalFlagSeveritySchema: z.ZodType<SignalFlagSeverity> = z.enum([
  'critical',
  'high',
  'warning',
  'info',
]);

export const SignalFlagCodeSchema: z.ZodType<SignalFlagCode> = z.enum([
  'MISSING_STOP_LOSS',
  'INVERTED_LEVELS',
  'RR_TRAP',
  'WIDE_STOP_LOSS',
  'STALE_ENTRY',
  'HYPE_PHRASE',
  'PURE_ADVERTISEMENT',
  'NO_DIRECTION',
  'NO_TAKE_PROFIT',
  'ENTRY_FROM_LIVE_PRICE',
]);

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

const BilingualSchema = z.object({
  en: z.string(),
  ar: z.string(),
});

const SignalExtractionReadSchema = z.object({
  symbol: z.string().nullable(),
  direction: SignalDirectionSchema,
  entry_price: z.number().nullable(),
  entry_zone: z.tuple([z.number(), z.number()]).nullable(),
  stop_loss: z.number().nullable(),
  take_profits: z.array(z.number()),
  has_open_or_trailing_sl: z.boolean(),
  hype_phrases: z.array(z.string()),
  is_pure_advertisement: z.boolean(),
}) satisfies z.ZodType<ExtractedSignal>;

const SignalMetricsReadSchema = z.object({
  entry_reference: z.number().nullable(),
  entry_source: z.enum(['entry', 'zone', 'live']).nullable(),
  sl_points: z.number().nullable(),
  tp1_points: z.number().nullable(),
  risk_reward_ratio: z.number().nullable(),
  risk_reward_formatted: z.string().nullable(),
  live_price: z.number().nullable(),
  live_price_deviation: z.number().nullable(),
  live_price_deviation_points: z.number().nullable(),
});

const SignalFlagReadSchema = z.object({
  code: SignalFlagCodeSchema,
  severity: SignalFlagSeveritySchema,
  penalty: z.number().int(),
  title: BilingualSchema,
  en: z.string(),
  ar: z.string(),
});

const SignalDetectorMetaSchema = z.object({
  method: z.enum(['model', 'rules']),
  model: z.string().nullable(),
  note: z.string().nullable(),
  live_price_source: z.enum(['request', 'market']).nullable(),
  live_price_at: z.string().nullable(),
});

/** Full response contract of `POST /api/v1/ai/signal-detector` (`backend/app/schemas/signal_detector.py`). */
export const SignalDetectorResponseSchema = z.object({
  extraction: SignalExtractionReadSchema,
  metrics: SignalMetricsReadSchema,
  flags: z.array(SignalFlagReadSchema),
  credibility_score: z.number().int().min(0).max(100),
  verdict: SignalVerdictSchema,
  explanation: BilingualSchema,
  meta: SignalDetectorMetaSchema,
  disclaimer: z.string(),
});

export type SignalDetectorResponseDto = z.infer<typeof SignalDetectorResponseSchema>;

export type ModelReplyResult = { ok: true; extraction: ExtractedSignal } | { ok: false; reason: string };

/**
 * Local reference helper matching the backend's `parse_model_reply` (kept for domain reference tests).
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
