import { z } from 'zod';
import { detectLanguage, type ChartAnalysis, type DailyQuota, type Recommendation, type TriadChartReading, type TriadFactor, type TriadSetup, type VolatilityToday } from '@/domain/aiInsights';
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
/** A chart analysis adds TRIAD explain (20 s) and its text by the model (up to 60 s): Nginx waits 150 s. */
export const CHART_TIMEOUT_MS = 145_000;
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
  apex_context: z
    .object({
      entitled: z.boolean().optional().default(false),
      open_setups_count: z.number().optional().default(0),
      near_misses_count: z.number().optional().default(0),
      what_if_price: z.number().nullable().optional().default(null),
      focused_setup_id: z.string().nullable().optional().default(null),
    })
    .nullable()
    .optional()
    .catch(null),
});
const toQuota = (q: z.infer<typeof ChatQuota>): DailyQuota => ({ limit: q.limit, used: q.used, remaining: q.remaining, resetsAt: ms(q.resets_at) ?? 0 });

/** What the backend adds to every question (docs/ai-chat.md, "Market context"). */
const SERVER_CONTEXT = ['Latest price (server)', 'News sentiment and headlines', 'High-impact USD events (48 h)'];
/** Which signal-engine data the server added to this answer. */
function engineContext(apex: z.infer<typeof ChatResponse>['apex_context']): string[] {
  if (!apex?.entitled) return [];
  return [
    ...(apex.focused_setup_id ? ['This signal'] : []),
    ...(apex.open_setups_count > 0 ? [`Open signals (${apex.open_setups_count})`] : []),
    ...(apex.near_misses_count > 0 ? ['Signal radar'] : []),
    ...(apex.what_if_price !== null ? [`What-if at ${apex.what_if_price}`] : []),
  ];
}
const MAX_TURNS = 20;
const MAX_CHARS = 2000;

export const REMOTE_ASSISTANT: AssistantDescription = {
  provider: 'remote',
  label: 'AI model',
  description:
    'Answers come from the platform’s language model on the server, which reads the latest price, the signal engine, news sentiment, upcoming USD events and your risk profile. Educational only, not financial advice. When the model is unavailable, a rule-based answer from the on-screen context is shown instead.',
};

/** Fallback when the model cannot answer: say why, then the rule-based answer. */
function ruleFallback(question: string, context: AssistantContext, why: string): AssistantReply {
  const local = composeReply(question, context, Date.now());
  return { ...local, content: `*${why} This answer is rule-based, from the on-screen context.*\n\n${local.content}` };
}

export function apiAssistantService(http: HttpClient, instrumentId: (symbol: InstrumentSymbol) => Promise<string | null>): AssistantService {
  return {
    describe: () => REMOTE_ASSISTANT,
    async reply(messages: readonly AssistantMessage[], context: AssistantContext, options?: CallOptions): Promise<AssistantReply> {
      const asked = [...messages].reverse().find((m) => m.role === 'user');
      const question = asked?.content ?? '';
      const focus = asked?.focus;
      // The backend takes 1–20 turns of ≤ 2000 characters, the last one from the user.
      const turns = messages
        .filter((m) => m.content.trim())
        .map((m) => ({ role: m.role, content: m.content.slice(0, MAX_CHARS) }))
        .slice(-MAX_TURNS);
      while (turns.length > 0 && turns[0]?.role !== 'user') turns.shift();
      const id = context.symbol ? await instrumentId(context.symbol).catch(() => null) : null;
      try {
        const res = await http.request('POST', endpoints.ai.chat, {
          body: {
            messages: turns,
            language: detectLanguage(question),
            ...(id ? { instrument_id: id } : {}),
            ...(focus?.apexSetupId ? { apex_setup_id: focus.apexSetupId } : {}),
            ...(focus?.whatIfPrice ? { what_if_price: focus.whatIfPrice } : {}),
          },
          schema: ChatResponse,
          timeoutMs: AI_TIMEOUT_MS,
          ...opt(options?.signal),
        });
        return {
          id: `ai-${Date.now()}`,
          content: `${res.reply}\n\n*${res.disclaimer}*`,
          createdAt: Date.now(),
          provider: 'remote',
          contextUsed: [...engineContext(res.apex_context), ...(id || !context.symbol ? SERVER_CONTEXT : SERVER_CONTEXT.slice(1))],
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
  triad: z.unknown().optional(),
  triad_skipped: str,
});

/* TRIAD explain inside a chart analysis (docs/chart-analysis.md "TRIAD explain") */
const TriadSide = z.enum(['buy', 'sell']).nullable().optional().catch(null).transform((v) => v ?? null);
const TriadChartFactorRead = z.object({ feature: z.string(), meaning: str, meaning_ar: str, shap: z.number(), effect: z.enum(['for', 'against']).catch('for') });
const TriadChartSignalRead = z.object({
  brain: z.string(),
  time_ny: str,
  side: TriadSide,
  score: num,
  threshold: num,
  gap: num,
  factors: z.array(TriadChartFactorRead).default([]),
});
const TriadChartRead = z.object({
  label: z.string(),
  disclaimer: z.string(),
  verdict: z.enum(['SIGNAL', 'NO_TRADE']),
  timeframe: z.string(),
  candle_utc: str,
  signals_now: z.array(TriadChartSignalRead).default([]),
  price: num,
  session: str,
  levels: z.array(z.object({ name: z.string(), code: str, price: z.number(), where: z.enum(['above', 'below', 'at']).nullable().optional().catch(null), distance_usd: num })).default([]),
  next_release: str,
  range_signals: z.array(TriadChartSignalRead).default([]),
  near_misses: z.array(TriadChartSignalRead).default([]),
  conditions: z.array(z.object({ text: z.string(), side: TriadSide, price: num, status: str })).default([]),
  text: str,
  text_source: z.enum(['llm', 'template']).nullable().optional().catch(null).transform((v) => v ?? null),
});
type TriadSignalIn = z.infer<typeof TriadChartSignalRead>;
const toTriadSignal = (s: TriadSignalIn) => ({
  brain: s.brain,
  timeNy: s.time_ny,
  side: s.side,
  score: s.score,
  threshold: s.threshold,
  gap: s.gap,
  factors: s.factors.map((f) => ({ feature: f.feature, meaning: f.meaning, meaningAr: f.meaning_ar, shap: f.shap, effect: f.effect })),
});
/** A malformed TRIAD block is dropped, never the whole analysis. */
export function toTriadChartReading(raw: unknown): TriadChartReading | null {
  const parsed = TriadChartRead.safeParse(raw);
  if (!parsed.success) return null;
  const t = parsed.data;
  return {
    label: t.label,
    disclaimer: t.disclaimer,
    verdict: t.verdict,
    timeframe: t.timeframe,
    candleAt: ms(t.candle_utc),
    signalsNow: t.signals_now.map(toTriadSignal),
    price: t.price,
    session: t.session,
    levels: t.levels.map((l) => ({ name: l.name, code: l.code, price: l.price, where: l.where ?? null, distanceUsd: l.distance_usd })),
    nextRelease: t.next_release,
    rangeSignals: t.range_signals.map(toTriadSignal),
    nearMisses: t.near_misses.map(toTriadSignal),
    // shown with a SIGNAL only (Yazan): the backend already leaves them out on NO_TRADE
    conditions: t.verdict === 'SIGNAL' ? t.conditions : [],
    text: t.text,
    textSource: t.text_source,
  };
}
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
          triad: toTriadChartReading(r.triad),
          triadSkipped: r.triad_skipped,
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

/* --------------------------------------------- TRIAD (docs/triad.md, WHY_SHAP.md) */

const TriadFactorRead = z.object({ feature: z.string(), shap: z.number(), top: z.boolean().optional(), meaning: str, value_text: str });
const TriadWhyRead = z
  .object({ score: num, threshold: num, score_unit: str, output: str, factors: z.array(z.unknown()).optional() })
  .nullable()
  .optional()
  .catch(null);
const TriadData = z.record(z.string(), z.unknown()).nullable().optional().transform((v) => v ?? null);
const TriadSetupRead = z.object({
  setup_id: z.string(),
  brain: z.string(),
  state: z.enum(['signalled', 'open', 'skipped', 'closed']),
  expired: z.boolean().optional().default(false),
  signal_ts: str,
  closed_ts: str,
  signal: TriadData,
  closed: TriadData,
  result_source: z.enum(['demo_account', 'paper']).nullable().optional().catch(null),
});
const TriadSetupPage = z.object({ items: z.array(TriadSetupRead), total: z.number().int() });
const TriadClosedPage = TriadSetupPage.extend({
  advisory: z.string(),
  summary: z.object({ trades: z.number().int(), wins: z.number().int(), losses: z.number().int(), total_r: z.number(), mean_r: num }),
});
const numOf = (v: unknown): number | null => (typeof v === 'number' && Number.isFinite(v) ? v : null);
const strOf = (v: unknown): string | null => (typeof v === 'string' && v.length > 0 ? v : null);

/** The top SHAP factors, largest first (at most 5), as TRIAD pushed them. */
export function triadFactors(why: unknown): TriadFactor[] {
  const parsed = TriadWhyRead.parse(why);
  if (!parsed?.factors) return [];
  return parsed.factors
    .map((f) => TriadFactorRead.safeParse(f))
    .flatMap((r) => (r.success && r.data.top !== false ? [r.data] : []))
    .sort((a, b) => Math.abs(b.shap) - Math.abs(a.shap))
    .slice(0, 5)
    .map((f) => ({ feature: f.feature, meaning: f.meaning, valueText: f.value_text, shap: f.shap, effect: f.shap < 0 ? 'against' : 'for' }));
}

const toTriadSetup = (s: z.infer<typeof TriadSetupRead>): TriadSetup => {
  const sig = s.signal ?? {};
  const why = TriadWhyRead.parse(sig.why);
  return {
    setupId: s.setup_id,
    brain: s.brain,
    state: s.state,
    expired: s.expired,
    side: sig.side === 'buy' || sig.side === 'sell' ? sig.side : null,
    refPrice: numOf(sig.ref_price),
    signalAt: ms(s.signal_ts),
    closedAt: ms(s.closed_ts),
    r: numOf(s.closed?.r),
    exitReason: strOf(s.closed?.exit_reason),
    resultSource: s.result_source ?? null,
    score: numOf(sig.score) ?? why?.score ?? null,
    threshold: numOf(sig.threshold) ?? why?.threshold ?? null,
    scoreUnit: why?.score_unit ?? why?.output ?? null,
    factors: triadFactors(sig.why),
  };
};

const TRIAD_QUESTION = {
  en: 'Explain this TRIAD setup: why did the engine take it, which factors argued for and against, and how far was the score from the threshold?',
  ar: 'اشرح هذه الإشارة من TRIAD: لماذا أخذها المحرك، وما العوامل التي دعمتها أو عارضتها، وكم كانت الدرجة بعيدة عن العتبة؟',
};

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
        timeoutMs: CHART_TIMEOUT_MS,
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
    async triadBoard(limit, options) {
      const [open, closed] = await Promise.all([
        http.request('GET', endpoints.ai.triadOpen, { query: { limit }, schema: TriadSetupPage, ...opt(options?.signal) }),
        http.request('GET', endpoints.ai.triadClosed, { query: { limit, source: 'demo_account' }, schema: TriadClosedPage, ...opt(options?.signal) }),
      ]);
      const s = closed.summary;
      return {
        advisory: closed.advisory,
        open: open.items.map(toTriadSetup),
        closed: closed.items.map(toTriadSetup),
        summary: { trades: s.trades, wins: s.wins, losses: s.losses, totalR: s.total_r, meanR: s.mean_r },
      };
    },
    async explainTriad(setupId, language) {
      const res = await http.request('POST', endpoints.ai.chat, {
        body: { messages: [{ role: 'user', content: TRIAD_QUESTION[language] }], language, triad_setup_id: setupId },
        schema: ChatResponse,
        timeoutMs: AI_TIMEOUT_MS,
      });
      return { text: res.reply, disclaimer: res.disclaimer };
    },
  };
}
