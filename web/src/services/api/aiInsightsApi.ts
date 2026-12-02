import { z } from 'zod';
import { detectLanguage, type ChartAnalysis, type DailyQuota, type Recommendation, type VolatilityToday } from '@/domain/aiInsights';
import type { AssistantContext, AssistantDescription, AssistantMessage, AssistantReply } from '@/domain/assistant';
import type { InstrumentSymbol } from '@/domain/instruments';
import { TIMEFRAMES, type Timeframe } from '@/domain/market';
import type { PredictionRecord } from '@/domain/predictions';
import { composeReply } from '../demo/assistant';
import { isApiError } from '../errors';
import type { AIInsightsService, AssistantService, CallOptions, PredictionService } from '../types';
import { endpoints } from './endpoints';
import type { HttpClient } from './http';
import { toSymbol } from './mappers';

/**
 * The backend's AI outputs that had no web screen: the Gemini assistant
 * (`/ai/chat`), prediction history (`/predictions`), today's expected move
 * (`/ai/volatility/today`), recommendations (`/me/recommendations`) and chart
 * image analysis (`/analysis/chart-image`). Values are shown as the backend
 * sends them; a missing value stays missing.
 */

/**
 * The model calls (chat, chart image analysis) take up to 40–45 s on the backend (hosted model
 * first, then Gemini as the fallback, docs/ai-providers.md); Nginx allows 60 s. The default
 * client timeout (10 s) would give up long before the answer arrives.
 */
export const AI_TIMEOUT_MS = 55_000;
const opt = (signal?: AbortSignal): { signal?: AbortSignal } => (signal ? { signal } : {});
const ms = (iso: string | null | undefined): number | null => {
  if (!iso) return null;
  const t = Date.parse(iso);
  return Number.isFinite(t) ? t : null;
};
const num = z.number().nullable().optional().transform((v) => v ?? null);
const str = z.string().nullable().optional().transform((v) => v ?? null);

/* ------------------------------------------------------------ assistant */

const ChatQuota = z.object({ limit: z.number().int(), used: z.number().int(), remaining: z.number().int(), resets_at: z.string() });
const ChatResponse = z.object({
  reply: z.string(),
  language: z.enum(['ar', 'en']),
  model: z.string(),
  quota: ChatQuota,
  disclaimer: z.string(),
});
const toQuota = (q: z.infer<typeof ChatQuota>): DailyQuota => ({ limit: q.limit, used: q.used, remaining: q.remaining, resetsAt: ms(q.resets_at) ?? 0 });

/** What the backend adds to every question (docs/ai-chat.md, "Market context"). */
const SERVER_CONTEXT = ['Latest price (server)', 'News sentiment and headlines', 'High-impact USD events (48 h)'];
const MAX_TURNS = 20;
const MAX_CHARS = 2000;

export const REMOTE_ASSISTANT: AssistantDescription = {
  provider: 'remote',
  label: 'AI model',
  description:
    'Answers come from the platform’s language model on the server, which reads the latest price, news sentiment and upcoming USD events. Educational only, not financial advice. When the model is unavailable, a rule-based answer from the on-screen context is shown instead.',
};

/** Fallback when the model cannot answer: say why, then the rule-based answer. */
function ruleFallback(question: string, context: AssistantContext, why: string): AssistantReply {
  const local = composeReply(question, context, Date.now());
  return { ...local, content: `_${why} This answer is rule-based, from the on-screen context._\n\n${local.content}` };
}

export function apiAssistantService(http: HttpClient, instrumentId: (symbol: InstrumentSymbol) => Promise<string | null>): AssistantService {
  return {
    describe: () => REMOTE_ASSISTANT,
    async reply(messages: readonly AssistantMessage[], context: AssistantContext, options?: CallOptions): Promise<AssistantReply> {
      const question = [...messages].reverse().find((m) => m.role === 'user')?.content ?? '';
      // The backend takes 1–20 turns of ≤ 2000 characters, the last one from the user.
      const turns = messages
        .filter((m) => m.content.trim())
        .map((m) => ({ role: m.role, content: m.content.slice(0, MAX_CHARS) }))
        .slice(-MAX_TURNS);
      while (turns.length > 0 && turns[0]?.role !== 'user') turns.shift();
      const id = context.symbol ? await instrumentId(context.symbol).catch(() => null) : null;
      try {
        const res = await http.request('POST', endpoints.ai.chat, {
          body: { messages: turns, language: detectLanguage(question), ...(id ? { instrument_id: id } : {}) },
          schema: ChatResponse,
          timeoutMs: AI_TIMEOUT_MS,
          ...opt(options?.signal),
        });
        return {
          id: `ai-${Date.now()}`,
          content: `${res.reply}\n\n_${res.disclaimer}_`,
          createdAt: Date.now(),
          provider: 'remote',
          contextUsed: id || !context.symbol ? SERVER_CONTEXT : SERVER_CONTEXT.slice(1),
        };
      } catch (e) {
        if (!isApiError(e)) throw e;
        // 503: not configured, busy or timed out. 429 with `quota_exceeded`: today's questions are used up.
        if (e.kind === 'server' && e.status === 503) return ruleFallback(question, context, 'The AI model is unavailable right now.');
        const code = (e.data?.detail as { code?: unknown } | undefined)?.code;
        if (e.kind === 'rate_limited' && code === 'quota_exceeded') return ruleFallback(question, context, 'You have used today’s AI questions.');
        throw e;
      }
    },
  };
}

/* ---------------------------------------------------------- predictions */

const PredictionRead = z.object({
  id: z.string(),
  source: z.enum(['ai', 'strategy']),
  symbol: z.string(),
  timeframe: z.string(),
  direction: z.enum(['buy', 'sell']),
  probability: num,
  risk_reward: num,
  generated_at: z.string(),
  resolved_at: str,
  outcome: z.enum(['tp_hit', 'sl_hit', 'expired', 'open']),
  realized_r: num,
  model_version: str,
  taken_by_user: z.boolean(),
  note: str,
});
const PredictionPage = z.object({ items: z.array(PredictionRead), total: z.number().int() });
const TIMEFRAME_IDS = new Set<string>(TIMEFRAMES.map((t) => t.id));

/** An AI setup as a prediction record; null when the chart UI has no such instrument or timeframe. */
export function toPredictionRecord(p: z.infer<typeof PredictionRead>): PredictionRecord | null {
  const symbol = toSymbol(p.symbol);
  if (!symbol || !TIMEFRAME_IDS.has(p.timeframe)) return null;
  const resolvedAt = ms(p.resolved_at);
  return {
    id: p.id,
    symbol,
    timeframe: p.timeframe as Timeframe,
    direction: p.direction === 'buy' ? 'long' : 'short',
    probability: p.probability,
    riskReward: p.risk_reward,
    generatedAt: ms(p.generated_at) ?? 0,
    ...(resolvedAt !== null ? { resolvedAt } : {}),
    outcome: p.outcome,
    ...(p.realized_r !== null ? { realizedR: p.realized_r } : {}),
    requestedByUser: p.taken_by_user,
    modelVersion: p.model_version ?? 'rules-only',
    provenance: 'live',
  };
}

const HISTORY_PAGE = 200;
const HISTORY_MAX = 1000;

export function apiPredictionService(http: HttpClient): PredictionService {
  return {
    /** The AI engine's published setups with their outcomes (strategy signals are not model predictions). */
    async listHistory(options) {
      const out: PredictionRecord[] = [];
      for (let offset = 0; offset < HISTORY_MAX; offset += HISTORY_PAGE) {
        const page = await http.request('GET', endpoints.ai.predictions, {
          query: { source: 'ai', limit: HISTORY_PAGE, offset },
          schema: PredictionPage,
          ...opt(options?.signal),
        });
        for (const p of page.items) {
          const r = toPredictionRecord(p);
          if (r) out.push(r);
        }
        if (page.items.length < HISTORY_PAGE || offset + HISTORY_PAGE >= page.total) break;
      }
      return out;
    },
  };
}

/* ------------------------------------------------------------- insights */

const QuantilesRead = z.object({ p20: num, p50: num, p80: num }).nullable().optional().transform((v) => v ?? null);
const VolatilityRead = z.object({
  instrument_id: z.string(),
  day: z.string(),
  status: z.string(),
  reason: z.enum(['before_window', 'weekend', 'not_received']).nullable().optional().catch(null).transform((v) => v ?? null),
  window: z.string().optional().default('02:00-16:45 America/New_York'),
  model: str,
  expected_move_pct: num,
  range_pct: QuantilesRead,
  range_usd: QuantilesRead,
  level: str,
  level_label: z.object({ ar: z.string(), en: z.string() }).nullable().optional().transform((v) => v ?? null),
  created_at: str,
});
const toVolatility = (v: z.infer<typeof VolatilityRead>): VolatilityToday => ({
  instrumentId: v.instrument_id,
  day: v.day,
  status: v.status,
  reason: v.reason,
  window: v.window,
  model: v.model,
  expectedMovePct: v.expected_move_pct,
  rangePct: v.range_pct,
  rangeUsd: v.range_usd,
  level: v.level,
  levelLabel: v.level_label,
  createdAt: ms(v.created_at),
});

const TrackRecordRead = z.object({
  resolved: z.number().int(),
  decided: z.number().int(),
  hit_rate: num,
  hit_rate_lower: num,
  mean_return_pct: num,
  mean_realized_r: num,
});
const RecommendationRead = z.object({
  id: z.string(),
  source: z.enum(['ai', 'strategy']),
  instrument_id: z.string(),
  symbol: z.string(),
  timeframe: z.string(),
  strategy_key: z.string(),
  direction: z.enum(['buy', 'sell']),
  generated_at: z.string(),
  age_bars: z.number().int(),
  plan_missing_reason: z.enum(['no_plan_stored', 'not_sized_yet']).nullable().optional().catch(null).transform((v) => v ?? null),
  track_record: TrackRecordRead,
  score: z.number(),
  score_reasons: z.array(z.string()),
});
const toRecommendation = (r: z.infer<typeof RecommendationRead>): Recommendation => ({
  id: r.id,
  source: r.source,
  instrumentId: r.instrument_id,
  symbol: r.symbol,
  timeframe: r.timeframe,
  strategyKey: r.strategy_key,
  direction: r.direction,
  generatedAt: ms(r.generated_at) ?? 0,
  ageBars: r.age_bars,
  trackRecord: {
    resolved: r.track_record.resolved,
    decided: r.track_record.decided,
    hitRate: r.track_record.hit_rate,
    hitRateLower: r.track_record.hit_rate_lower,
    meanReturnPct: r.track_record.mean_return_pct,
    meanRealizedR: r.track_record.mean_realized_r,
  },
  score: r.score,
  scoreReasons: r.score_reasons,
  planMissingReason: r.plan_missing_reason,
});

const Idea = z.object({
  action: z.enum(['buy', 'sell', 'wait']),
  confidence: num,
  entry: num,
  entry_low: num,
  entry_high: num,
  stop_loss: num,
  take_profit: num,
  risk_reward: num,
});
const ChartResult = z.object({
  is_chart: z.boolean(),
  symbol_guess: str,
  timeframe_guess: str,
  trend: z.enum(['up', 'down', 'sideways']).nullable().optional().catch(null).transform((v) => v ?? null),
  trend_strength: num,
  patterns: z.array(z.object({ name: z.string(), confidence: z.number(), description: z.string() })).default([]),
  support_levels: z.array(z.number()).default([]),
  resistance_levels: z.array(z.number()).default([]),
  indicators_seen: z.array(z.object({ name: z.string(), reading: z.string() })).default([]),
  idea: Idea.nullable().optional().transform((v) => v ?? null),
  summary: z.string().default(''),
  reasoning: z.array(z.string()).default([]),
  warnings: z.array(z.string()).default([]),
  disclaimer: z.string(),
  price_axis: z.array(z.object({ price: z.number(), y: z.number() })).default([]),
  levels_source: z.enum(['engine', 'model']).catch('model').default('model'),
  engine: z
    .object({
      symbol: z.string(),
      source: z.string(),
      timeframe: z.string(),
      bars: z.number(),
      as_of: z.string(),
      last_close: z.number(),
      setup_source: z.enum(['ai_setup', 'triad', 'levels']).catch('levels'),
      alignment: z.enum(['matched', 'latest']).catch('matched').optional(),
    })
    .nullable()
    .optional()
    .transform((v) => v ?? null),
  engine_skipped: z.enum(['not_covered', 'no_last_candle', 'no_alignment', 'error']).nullable().optional().catch(null).transform((v) => v ?? null),
  model_reading: z
    .object({
      trend: z.enum(['up', 'down', 'sideways']).nullable().optional().catch(null),
      support_levels: z.array(z.number()).default([]),
      resistance_levels: z.array(z.number()).default([]),
      summary: z.string().default(''),
    })
    .nullable()
    .optional()
    .transform((v) => v ?? null),
});
const ChartAnalysisRead = z.object({
  id: z.string(),
  created_at: z.string(),
  status: z.enum(['ok', 'not_chart', 'refused', 'error']),
  language: z.enum(['ar', 'en']),
  model: z.string(),
  result: ChartResult.nullable(),
  error: z.record(z.string(), z.unknown()).nullable(),
  cached: z.boolean().optional().default(false),
});
const ChartHistory = z.object({ items: z.array(ChartAnalysisRead), total: z.number().int() });

export function toChartAnalysis(a: z.infer<typeof ChartAnalysisRead>): ChartAnalysis {
  const r = a.result;
  return {
    id: a.id,
    createdAt: ms(a.created_at) ?? 0,
    status: a.status,
    language: a.language,
    model: a.model,
    cached: a.cached,
    error: a.error ? { code: typeof a.error.code === 'string' ? a.error.code : null, message: typeof a.error.message === 'string' ? a.error.message : null } : null,
    result: r
      ? {
          isChart: r.is_chart,
          symbolGuess: r.symbol_guess,
          timeframeGuess: r.timeframe_guess,
          trend: r.trend,
          trendStrength: r.trend_strength,
          patterns: r.patterns,
          supportLevels: r.support_levels,
          resistanceLevels: r.resistance_levels,
          indicatorsSeen: r.indicators_seen,
          idea: r.idea
            ? {
              action: r.idea.action,
              confidence: r.idea.confidence,
              entry: r.idea.entry,
              entryLow: r.idea.entry_low,
              entryHigh: r.idea.entry_high,
              stopLoss: r.idea.stop_loss, takeProfit: r.idea.take_profit, riskReward: r.idea.risk_reward }
            : null,
          summary: r.summary,
          reasoning: r.reasoning,
          warnings: r.warnings,
          disclaimer: r.disclaimer,
          priceAxis: r.price_axis,
          levelsSource: r.levels_source,
          engine: r.engine
            ? {
                symbol: r.engine.symbol,
                source: r.engine.source,
                timeframe: r.engine.timeframe,
                bars: r.engine.bars,
                asOf: ms(r.engine.as_of) ?? 0,
                lastClose: r.engine.last_close,
                setupSource: r.engine.setup_source,
                alignment: r.engine.alignment ?? 'matched',
              }
            : null,
          engineSkipped: r.engine_skipped,
          modelReading: r.model_reading
            ? {
                trend: r.model_reading.trend ?? null,
                supportLevels: r.model_reading.support_levels,
                resistanceLevels: r.model_reading.resistance_levels,
                summary: r.model_reading.summary,
              }
            : null,
        }
      : null,
  };
}

/* ------------------------------------------------- headline sentiment */

const ClassifyResponse = z.object({
  model: z.string(),
  results: z.array(
    z.object({
      text: z.string(),
      label: z.enum(['positive', 'neutral', 'negative']),
      score: z.number(),
    }),
  ),
});

export function apiAIInsightsService(http: HttpClient): AIInsightsService {
  return {
    async volatilityToday(instrumentId, options) {
      const v = await http.request('GET', endpoints.ai.volatilityToday, { query: { instrument_id: instrumentId }, schema: VolatilityRead, ...opt(options?.signal) });
      return toVolatility(v);
    },
    async recommendations(limit, options) {
      const items = await http.request('GET', endpoints.ai.recommendations, { query: { limit }, schema: z.array(RecommendationRead), ...opt(options?.signal) });
      return items.map(toRecommendation);
    },
    async analyseChart(input) {
      const form = new FormData();
      form.append('image', input.image, input.fileName);
      if (input.language) form.append('language', input.language);
      if (input.symbol) form.append('symbol', input.symbol);
      if (input.timeframe) form.append('timeframe', input.timeframe);
      const a = await http.request('POST', endpoints.ai.chartAnalysis, {
        formData: form,
        schema: ChartAnalysisRead,
        timeoutMs: AI_TIMEOUT_MS,
      });
      return toChartAnalysis(a);
    },
    async chartHistory(limit, options) {
      const p = await http.request('GET', endpoints.ai.chartAnalysis, { query: { limit }, schema: ChartHistory, ...opt(options?.signal) });
      return p.items.map(toChartAnalysis);
    },
    async chartQuota(options) {
      const q = await http.request('GET', endpoints.ai.chartQuota, { schema: ChatQuota, ...opt(options?.signal) });
      return toQuota(q);
    },
    async chatQuota(options) {
      const q = await http.request('GET', endpoints.ai.chatQuota, { schema: ChatQuota, ...opt(options?.signal) });
      return toQuota(q);
    },
    async classifyHeadlines(texts, options) {
      const body = texts.length === 1 ? { text: texts[0] } : { texts };
      // The probabilities in the answer are not read: the product shows the label only (docs/news-nlp.md).
      const res = await http.request('POST', endpoints.ai.classifyHeadlines, { body, schema: ClassifyResponse, ...opt(options?.signal) });
      return { model: res.model, results: res.results.map((r) => ({ text: r.text, label: r.label, score: r.score })) };
    },
  };
}
