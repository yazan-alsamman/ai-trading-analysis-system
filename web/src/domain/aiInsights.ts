/**
 * AI outputs the backend already serves, shown on the AI insights page:
 * today's expected move (ai-service daily volatility, docs/ai-contract.md §14),
 * ranked recommendations (Y17, docs/recommendations.md) and chart-image
 * analysis (Y14, docs/chart-analysis.md). Every value comes from the backend;
 * the client never fills one in. None of it is financial advice.
 */

export interface Quantiles {
  p20: number | null;
  p50: number | null;
  p80: number | null;
}

export type VolatilityPendingReason = 'before_window' | 'weekend' | 'not_received';

export interface VolatilityToday {
  instrumentId: string;
  /** New York trading day, YYYY-MM-DD. */
  day: string;
  /** `ok` once ai-service answered for the day, else `pending` (or what ai-service sent). */
  status: string;
  reason: VolatilityPendingReason | null;
  window: string;
  model: string | null;
  expectedMovePct: number | null;
  rangePct: Quantiles | null;
  rangeUsd: Quantiles | null;
  level: string | null;
  levelLabel: { ar: string; en: string } | null;
  createdAt: number | null;
}

export const VOLATILITY_PENDING_TEXT: Record<VolatilityPendingReason, string> = {
  before_window: 'Published after 02:00 New York time.',
  weekend: 'No trading day today (weekend).',
  not_received: 'The AI engine has not published today’s typical range yet. It needs enough 15-minute history first.',
};

export interface TrackRecord {
  resolved: number;
  decided: number;
  hitRate: number | null;
  hitRateLower: number | null;
  meanReturnPct: number | null;
  meanRealizedR: number | null;
}

export interface Recommendation {
  /** The prediction id (`ai:<setup>` or `sig:<uuid>`). */
  id: string;
  source: 'ai' | 'strategy';
  instrumentId: string;
  symbol: string;
  timeframe: string;
  strategyKey: string;
  direction: 'buy' | 'sell';
  generatedAt: number;
  ageBars: number;
  trackRecord: TrackRecord;
  /** 0..1, advisory ranking only: never a promise. */
  score: number;
  scoreReasons: string[];
  planMissingReason: 'no_plan_stored' | 'not_sized_yet' | null;
}

export type ChartAnalysisStatus = 'ok' | 'not_chart' | 'refused' | 'error';

export interface ChartIdea {
  action: 'buy' | 'sell' | 'wait';
  /** The vision model's own estimate; null when the idea comes from the platform's engine. */
  confidence: number | null;
  entry: number | null;
  /** The entry zone the model reads on the chart (its own reading, not a signal). */
  entryLow: number | null;
  entryHigh: number | null;
  stopLoss: number | null;
  takeProfit: number | null;
  riskReward: number | null;
}

/** A labelled price-axis value and its height in the image (0 = top, 1 = bottom). */
export interface AxisTick {
  price: number;
  y: number;
}

export interface ChartAnalysisResult {
  isChart: boolean;
  symbolGuess: string | null;
  timeframeGuess: string | null;
  trend: 'up' | 'down' | 'sideways' | null;
  trendStrength: number | null;
  patterns: { name: string; confidence: number; description: string }[];
  supportLevels: number[];
  resistanceLevels: number[];
  indicatorsSeen: { name: string; reading: string }[];
  idea: ChartIdea | null;
  summary: string;
  reasoning: string[];
  warnings: string[];
  disclaimer: string;
  /** Read by the model so its levels can be drawn on the uploaded image; empty when unusable. */
  priceAxis: AxisTick[];
  /** engine: trend, levels and idea from the platform's real candles; model: read from the image. */
  levelsSource: 'engine' | 'model';
  engine: ChartEngineInfo | null;
  /** Why the engine did not replace the model's levels (null when it did, or for older rows). */
  engineSkipped: 'not_covered' | 'no_last_candle' | 'no_alignment' | 'error' | null;
  /** The vision model's own reading, kept when the engine's replaced it. */
  modelReading: {
    trend: 'up' | 'down' | 'sideways' | null;
    supportLevels: number[];
    resistanceLevels: number[];
    summary: string;
  } | null;
  /** TRIAD's own reading of an aligned gold chart (triad-explain/0.1); demo / forward test. */
  triad: TriadChartReading | null;
  /** Why there is no TRIAD reading (null when there is one, or for older rows). */
  triadSkipped: string | null;
}

export interface TriadChartFactor {
  feature: string;
  meaning: string | null;
  meaningAr: string | null;
  shap: number;
  effect: 'for' | 'against';
}

export interface TriadChartSignal {
  brain: string;
  timeNy: string | null;
  side: 'buy' | 'sell' | null;
  score: number | null;
  threshold: number | null;
  gap: number | null;
  factors: TriadChartFactor[];
}

/** Every number comes from TRIAD; on NO_TRADE the trigger conditions are not sent to the page. */
export interface TriadChartReading {
  label: string;
  disclaimer: string;
  verdict: 'SIGNAL' | 'NO_TRADE';
  timeframe: string;
  candleAt: number | null;
  signalsNow: TriadChartSignal[];
  price: number | null;
  session: string | null;
  levels: { name: string; code: string | null; price: number; where: 'above' | 'below' | 'at' | null; distanceUsd: number | null }[];
  nextRelease: string | null;
  rangeSignals: TriadChartSignal[];
  nearMisses: TriadChartSignal[];
  /** price: the level whose close-through triggers the condition (drawn on the chart with a SIGNAL). */
  conditions: { text: string; side: 'buy' | 'sell' | null; price: number | null; status: string | null }[];
  /** A short plain-text explanation: the language model's, else a fixed template (null on older rows). */
  text: string | null;
  textSource: 'llm' | 'template' | null;
}

export interface ChartEngineInfo {
  symbol: string;
  source: string;
  timeframe: string;
  bars: number;
  asOf: number;
  lastClose: number;
  /** ai_setup / triad: an open rule-based setup of that engine; levels: a zone to watch. */
  setupSource: 'ai_setup' | 'triad' | 'levels';
  /** matched: our bar matched the image's last candle; latest: it could not be read, so our newest bar was used. */
  alignment: 'matched' | 'latest';
}

export interface ChartAnalysis {
  id: string;
  createdAt: number;
  status: ChartAnalysisStatus;
  language: 'ar' | 'en';
  model: string;
  result: ChartAnalysisResult | null;
  error: { code: string | null; message: string | null } | null;
  cached: boolean;
}

export interface DailyQuota {
  limit: number;
  used: number;
  remaining: number;
  resetsAt: number;
}

export interface ChartAnalysisInput {
  image: Blob;
  fileName: string;
  language: 'ar' | 'en' | null;
  symbol: string | null;
  timeframe: string | null;
}

/** Arabic when the text holds Arabic letters, else English (the backend answers in that language). */
export function detectLanguage(text: string): 'ar' | 'en' {
  return /[؀-ۿ]/.test(text) ? 'ar' : 'en';
}

/**
 * Headline sentiment toward gold from the frozen F2 FinBERT model
 * (`finbert-gold-v1`, docs/news-nlp.md). The label is what the product shows:
 * the model's probabilities are overconfident, so no confidence percentage.
 */
export type HeadlineLabel = 'positive' | 'neutral' | 'negative';

export interface ClassifiedHeadline {
  text: string;
  label: HeadlineLabel;
  /** P(positive) − P(negative), from −1 to 1; kept for ordering, not shown as a percentage. */
  score: number;
}

export interface HeadlineClassification {
  model: string;
  results: ClassifiedHeadline[];
}

/** The classifier reads English headlines up to this length (backend limit). */
export const HEADLINE_MAX_CHARS = 1000;

/**
 * TRIAD: Fadi's automated gold engine, a demo-account forward test (docs/triad.md). Its
 * buy/sell signals are shown with the advisory the backend sends, never as a recommendation.
 * `factors` are the top SHAP inputs of the brain's own model for that signal: how much each
 * pushed the model's score up or down. They are not causes and not a forecast.
 */
export interface TriadFactor {
  feature: string;
  meaning: string | null;
  valueText: string | null;
  shap: number;
  effect: 'for' | 'against';
}

export interface TriadSetup {
  setupId: string;
  brain: string;
  state: 'signalled' | 'open' | 'skipped' | 'closed';
  expired: boolean;
  side: 'buy' | 'sell' | null;
  refPrice: number | null;
  signalAt: number | null;
  closedAt: number | null;
  r: number | null;
  exitReason: string | null;
  resultSource: 'demo_account' | 'paper' | null;
  score: number | null;
  threshold: number | null;
  scoreUnit: string | null;
  factors: TriadFactor[];
}

export interface TriadBoard {
  advisory: string;
  open: TriadSetup[];
  closed: TriadSetup[];
  /** Demo-account trades only (MT5 fills); paper results are never added in. */
  summary: { trades: number; wins: number; losses: number; totalR: number; meanR: number | null };
}

export interface TriadExplanation {
  text: string;
  disclaimer: string;
}
