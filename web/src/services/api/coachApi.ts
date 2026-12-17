import { z } from 'zod';
import type { CoachBar, CoachChartTimeframe, CoachOrderInput, CoachScenario, CoachSession, CoachSessionSummary, CoachStep } from '@/domain/coach';
import type { CallOptions, CoachService } from '../types';
import { endpoints } from './endpoints';
import type { HttpClient } from './http';

/**
 * Coach simulator (docs/coach-simulator.md, `/me/sim`). The server owns the replay: the
 * client only ever receives bars up to the session's cursor. Finishing a session waits for
 * the AI report (hosted model, then Gemini, then the template): up to about 45 s.
 */
export const COACH_FINISH_TIMEOUT_MS = 60_000;

const opt = (o?: CallOptions): { signal?: AbortSignal } => (o?.signal ? { signal: o.signal } : {});
const ms = (iso: string | null | undefined): number => {
  const t = iso ? Date.parse(iso) : NaN;
  return Number.isFinite(t) ? t : 0;
};
const num = z
  .number()
  .nullable()
  .optional()
  .transform((v) => v ?? null);
const str = z
  .string()
  .nullable()
  .optional()
  .transform((v) => v ?? null);
const Json = z.record(z.string(), z.unknown());

const Scenario = z.object({
  key: z.string(),
  symbol: z.string(),
  title_ar: z.string(),
  title_en: z.string(),
  briefing_ar: z.string(),
  briefing_en: z.string(),
  difficulty: z.enum(['beginner', 'intermediate', 'advanced']),
  skills_ar: z.array(z.string()),
  start: z.string(),
  end: z.string(),
  days: z.number(),
  initial_balance: z.number(),
  leverage: z.number(),
  contract_size: z.number(),
  cost_per_lot: z.number(),
  min_lot: z.number(),
  lot_step: z.number(),
  max_lot: z.number(),
  price_precision: z.number().int(),
  available: z.boolean(),
  coverage_pct: z.number(),
});
const toScenario = (s: z.infer<typeof Scenario>): CoachScenario => ({
  key: s.key,
  symbol: s.symbol,
  titleAr: s.title_ar,
  titleEn: s.title_en,
  briefingAr: s.briefing_ar,
  briefingEn: s.briefing_en,
  difficulty: s.difficulty,
  skillsAr: s.skills_ar,
  start: ms(s.start),
  end: ms(s.end),
  days: s.days,
  initialBalance: s.initial_balance,
  leverage: s.leverage,
  contractSize: s.contract_size,
  costPerLot: s.cost_per_lot,
  minLot: s.min_lot,
  lotStep: s.lot_step,
  maxLot: s.max_lot,
  precision: s.price_precision,
  available: s.available,
  coveragePct: s.coverage_pct,
});

const Bar = z.object({
  ts: z.string(),
  open: z.number(),
  high: z.number(),
  low: z.number(),
  close: z.number(),
});
const toBar = (b: z.infer<typeof Bar>): CoachBar => ({
  time: Math.floor(ms(b.ts) / 1000),
  open: b.open,
  high: b.high,
  low: b.low,
  close: b.close,
});

const Side = z.enum(['buy', 'sell']);
const Position = z.object({
  id: z.number().int(),
  side: Side,
  lots: z.number(),
  entry_price: z.number(),
  entry_time: z.string(),
  stop_loss: num,
  take_profit: num,
  risk_usd: num,
  open_pnl: z.number(),
});
const Order = z.object({
  id: z.number().int(),
  side: Side,
  type: z.enum(['market', 'limit', 'stop']),
  lots: z.number(),
  price: num,
  stop_loss: num,
  take_profit: num,
  created_at: z.string(),
});
const Trade = z.object({
  id: z.number().int(),
  side: Side,
  lots: z.number(),
  entry_price: z.number(),
  entry_time: z.string(),
  exit_price: z.number(),
  exit_time: z.string(),
  reason: z.string(),
  pnl: z.number(),
  position_id: num.optional(),
  partial: z.boolean().optional(),
});
const LogEntry = z.object({
  seq: z.number().int(),
  at: z.string(),
  kind: z.string(),
  price: num,
  order_id: num,
  position_id: num,
  data: Json,
});
const Event = z.object({
  title: z.string(),
  scheduled_at: z.string(),
  forecast: str,
  previous: str,
  actual: str,
  released: z.boolean(),
});
const Axis = z.enum(['risk', 'execution', 'discipline', 'outcome']);
const Score = z.object({
  status: z.enum(['scored', 'no_trades']),
  total: num,
  grade: str,
  axes: z.record(z.string(), z.object({ points: z.number(), max: z.number() })),
  trades: z.number().int(),
  return_pct: z.number(),
  max_drawdown_pct: z.number(),
  buy_hold_pct: num,
  win_rate_pct: num,
  net_pnl: num,
  total_r: num.optional(),
  capped: z.boolean().optional(),
  cap: num.optional(),
  findings: z.array(
    z.object({
      key: z.string(),
      axis: Axis,
      points: z.number(),
      max: z.number(),
      title_ar: z.string(),
      detail_ar: z.string(),
    }),
  ),
  mistakes: z.array(
    z.object({
      kind: z.string(),
      at: z.string(),
      trade_id: num,
      detail_ar: z.string(),
    }),
  ),
});
const Report = z.object({
  summary: z.string(),
  strengths: z.array(z.string()),
  mistakes: z.array(z.object({ title: z.string(), detail: z.string() })),
  drills: z.array(z.string()),
  source: z.enum(['model', 'template']),
  model: str,
});
const Account = z.object({
  balance: z.number(),
  equity: z.number(),
  open_pnl: z.number(),
  margin_used: z.number(),
  free_margin: z.number(),
  margin_level_pct: num,
  return_pct: z.number(),
  max_drawdown_pct: z.number(),
  last_price: num,
});
const Session = z.object({
  id: z.string(),
  scenario: Scenario,
  step: z.enum(['1m', '5m', '15m', '1h']),
  status: z.enum(['active', 'finished', 'abandoned']),
  cursor: z.string(),
  progress_pct: z.number(),
  account: Account,
  positions: z.array(Position),
  orders: z.array(Order),
  trades: z.array(Trade),
  log: z.array(LogEntry),
  events: z.array(Event),
  next_event: Event.nullable(),
  equity_curve: z.array(z.tuple([z.string(), z.number()])),
  score: Score.nullable(),
  report: Report.nullable(),
});
const toEvent = (e: z.infer<typeof Event>) => ({
  title: e.title,
  scheduledAt: ms(e.scheduled_at),
  forecast: e.forecast,
  previous: e.previous,
  actual: e.actual,
  released: e.released,
});

export function toSession(s: z.infer<typeof Session>): CoachSession {
  const sc = s.score;
  return {
    id: s.id,
    scenario: toScenario(s.scenario),
    step: s.step,
    status: s.status,
    cursor: ms(s.cursor),
    progressPct: s.progress_pct,
    account: {
      balance: s.account.balance,
      equity: s.account.equity,
      openPnl: s.account.open_pnl,
      marginUsed: s.account.margin_used,
      freeMargin: s.account.free_margin,
      marginLevelPct: s.account.margin_level_pct,
      returnPct: s.account.return_pct,
      maxDrawdownPct: s.account.max_drawdown_pct,
      lastPrice: s.account.last_price,
    },
    positions: s.positions.map((p) => ({
      id: p.id,
      side: p.side,
      lots: p.lots,
      entryPrice: p.entry_price,
      entryTime: ms(p.entry_time),
      stopLoss: p.stop_loss,
      takeProfit: p.take_profit,
      riskUsd: p.risk_usd,
      openPnl: p.open_pnl,
    })),
    orders: s.orders.map((o) => ({
      id: o.id,
      side: o.side,
      type: o.type,
      lots: o.lots,
      price: o.price,
      stopLoss: o.stop_loss,
      takeProfit: o.take_profit,
      createdAt: ms(o.created_at),
    })),
    trades: s.trades.map((t) => ({
      id: t.id,
      side: t.side,
      lots: t.lots,
      entryPrice: t.entry_price,
      entryTime: ms(t.entry_time),
      exitPrice: t.exit_price,
      exitTime: ms(t.exit_time),
      reason: t.reason,
      pnl: t.pnl,
      positionId: t.position_id ?? null,
      partial: t.partial ?? false,
    })),
    log: s.log.map((e) => ({
      seq: e.seq,
      at: ms(e.at),
      kind: e.kind,
      price: e.price,
      orderId: e.order_id,
      positionId: e.position_id,
      data: e.data,
    })),
    events: s.events.map(toEvent),
    nextEvent: s.next_event ? toEvent(s.next_event) : null,
    equityCurve: s.equity_curve.map(([t, v]) => ({
      time: Math.floor(ms(t) / 1000),
      value: v,
    })),
    score: sc
      ? {
          status: sc.status,
          total: sc.total,
          grade: sc.grade,
          axes: Object.fromEntries(Object.entries(sc.axes).filter(([k]) => Axis.safeParse(k).success)),
          trades: sc.trades,
          returnPct: sc.return_pct,
          maxDrawdownPct: sc.max_drawdown_pct,
          buyHoldPct: sc.buy_hold_pct,
          winRatePct: sc.win_rate_pct,
          netPnl: sc.net_pnl,
          totalR: sc.total_r ?? null,
          cappedAt: sc.capped ? (sc.cap ?? null) : null,
          findings: sc.findings.map((f) => ({
            key: f.key,
            axis: f.axis,
            points: f.points,
            max: f.max,
            titleAr: f.title_ar,
            detailAr: f.detail_ar,
          })),
          mistakes: sc.mistakes.map((m) => ({
            kind: m.kind,
            at: ms(m.at),
            tradeId: m.trade_id,
            detailAr: m.detail_ar,
          })),
        }
      : null,
    report: s.report,
  };
}

const SessionItem = z.object({
  id: z.string(),
  scenario_key: z.string(),
  title_ar: z.string(),
  status: z.enum(['active', 'finished', 'abandoned']),
  total: num,
  grade: str,
  return_pct: num,
  created_at: z.string(),
});
const SessionPage = z.object({
  items: z.array(SessionItem),
  total: z.number().int(),
});
const Advance = z.object({
  session: Session,
  bars: z.array(Bar),
  log: z.array(LogEntry),
});

export function apiCoachService(http: HttpClient): CoachService {
  const one = async (method: 'GET' | 'POST' | 'PATCH' | 'DELETE', path: string, body?: unknown, o?: CallOptions & { timeoutMs?: number }) =>
    toSession(
      await http.request(method, path, {
        schema: Session,
        ...(body === undefined ? {} : { body }),
        ...opt(o),
        ...(o?.timeoutMs ? { timeoutMs: o.timeoutMs } : {}),
      }),
    );
  return {
    async scenarios(o) {
      return (
        await http.request('GET', endpoints.coach.scenarios, {
          schema: z.array(Scenario),
          ...opt(o),
        })
      ).map(toScenario);
    },
    async sessions(o) {
      const p = await http.request('GET', endpoints.coach.sessions, {
        schema: SessionPage,
        query: { limit: 50 },
        ...opt(o),
      });
      return p.items.map(
        (i): CoachSessionSummary => ({
          id: i.id,
          scenarioKey: i.scenario_key,
          titleAr: i.title_ar,
          status: i.status,
          total: i.total,
          grade: i.grade,
          returnPct: i.return_pct,
          createdAt: ms(i.created_at),
        }),
      );
    },
    start: (scenarioKey: string, step: CoachStep) =>
      one('POST', endpoints.coach.sessions, {
        scenario_key: scenarioKey,
        step,
      }),
    get: (id, o) => one('GET', endpoints.coach.session(id), undefined, o),
    async bars(id: string, timeframe: CoachChartTimeframe, o?: CallOptions) {
      return (
        await http.request('GET', endpoints.coach.bars(id), {
          schema: z.array(Bar),
          query: { timeframe },
          ...opt(o),
        })
      ).map(toBar);
    },
    async advance(id, input) {
      // reaching the end finishes the session, which waits for the AI report
      const r = await http.request('POST', endpoints.coach.advance(id), {
        schema: Advance,
        body: input,
        timeoutMs: COACH_FINISH_TIMEOUT_MS,
      });
      return { session: toSession(r.session), bars: r.bars.map(toBar) };
    },
    placeOrder: (id, input: CoachOrderInput) =>
      one('POST', endpoints.coach.orders(id), {
        side: input.side,
        type: input.type,
        lots: input.lots,
        price: input.type === 'market' ? null : (input.price ?? null),
        stop_loss: input.stopLoss ?? null,
        take_profit: input.takeProfit ?? null,
        note: input.note?.trim() || null,
        tags: input.tags ?? [],
      }),
    cancelOrder: (id, orderId) => one('DELETE', endpoints.coach.order(id, orderId)),
    updateLevels: (id, positionId, levels) =>
      one('PATCH', endpoints.coach.position(id, positionId), {
        stop_loss: levels.stopLoss,
        take_profit: levels.takeProfit,
      }),
    closePosition: (id, positionId, lots) => one('POST', endpoints.coach.close(id, positionId), lots === undefined ? undefined : { lots }),
    finish: (id) =>
      one('POST', endpoints.coach.finish(id), undefined, {
        timeoutMs: COACH_FINISH_TIMEOUT_MS,
      }),
    abandon: (id) => one('POST', endpoints.coach.abandon(id)),
    regenerateReport: (id) =>
      one('POST', endpoints.coach.report(id), undefined, {
        timeoutMs: COACH_FINISH_TIMEOUT_MS,
      }),
  };
}
