/**
 * Trading coach simulator (docs/coach-simulator.md): historical gold scenarios replayed bar by
 * bar on a virtual account, scored out of 100 by rules, with an AI coaching report in Arabic.
 * Times are epoch ms; prices and money as the backend sends them.
 */

export type CoachStep = '1m' | '5m' | '15m' | '1h';
export type CoachChartTimeframe = CoachStep | '4h';
export const COACH_STEPS: readonly CoachStep[] = ['1m', '5m', '15m', '1h'];
export const COACH_TIMEFRAMES: readonly CoachChartTimeframe[] = ['5m', '15m', '1h', '4h'];
export type CoachDifficulty = 'beginner' | 'intermediate' | 'advanced';
export type CoachSide = 'buy' | 'sell';
export type CoachOrderType = 'market' | 'limit' | 'stop';
export type CoachTag = 'trend' | 'level' | 'news' | 'pattern' | 'gut';
export const COACH_TAGS: readonly { value: CoachTag; label: string }[] = [
  { value: 'trend', label: 'Trend' },
  { value: 'level', label: 'Level' },
  { value: 'news', label: 'News' },
  { value: 'pattern', label: 'Pattern' },
  { value: 'gut', label: 'Gut feeling' },
];

export interface CoachScenario {
  key: string;
  symbol: string;
  titleAr: string;
  titleEn: string;
  briefingAr: string;
  briefingEn: string;
  difficulty: CoachDifficulty;
  skillsAr: string[];
  start: number;
  end: number;
  days: number;
  initialBalance: number;
  leverage: number;
  contractSize: number;
  costPerLot: number;
  minLot: number;
  lotStep: number;
  maxLot: number;
  precision: number;
  available: boolean;
  coveragePct: number;
}

export interface CoachBar {
  time: number; // unix seconds (chart time)
  open: number;
  high: number;
  low: number;
  close: number;
}

export interface CoachAccount {
  balance: number;
  equity: number;
  openPnl: number;
  marginUsed: number;
  freeMargin: number;
  marginLevelPct: number | null;
  returnPct: number;
  maxDrawdownPct: number;
  lastPrice: number | null;
}

export interface CoachPosition {
  id: number;
  side: CoachSide;
  lots: number;
  entryPrice: number;
  entryTime: number;
  stopLoss: number | null;
  takeProfit: number | null;
  riskUsd: number | null;
  openPnl: number;
}

export interface CoachOrder {
  id: number;
  side: CoachSide;
  type: CoachOrderType;
  lots: number;
  price: number | null;
  stopLoss: number | null;
  takeProfit: number | null;
  createdAt: number;
}

export interface CoachTrade {
  id: number;
  side: CoachSide;
  lots: number;
  entryPrice: number;
  entryTime: number;
  exitPrice: number;
  exitTime: number;
  reason: string;
  pnl: number;
  /** set on a partial close: the position that stays open */
  positionId: number | null;
  partial: boolean;
}

export interface CoachLogEntry {
  seq: number;
  at: number;
  kind: string;
  price: number | null;
  positionId: number | null;
  orderId: number | null;
  data: Record<string, unknown>;
}

export interface CoachEvent {
  title: string;
  scheduledAt: number;
  forecast: string | null;
  previous: string | null;
  actual: string | null;
  released: boolean;
}

export interface CoachFinding {
  key: string;
  axis: 'risk' | 'execution' | 'discipline' | 'outcome';
  points: number;
  max: number;
  titleAr: string;
  detailAr: string;
}

export interface CoachMistake {
  kind: string;
  at: number;
  tradeId: number | null;
  detailAr: string;
}

export interface CoachScore {
  status: 'scored' | 'no_trades';
  total: number | null;
  grade: string | null;
  axes: Partial<Record<CoachFinding['axis'], { points: number; max: number }>>;
  trades: number;
  returnPct: number;
  maxDrawdownPct: number;
  buyHoldPct: number | null;
  winRatePct: number | null;
  netPnl: number | null;
  totalR: number | null;
  /** the total was held at this cap (a trade without a stop or risking over 2%) */
  cappedAt: number | null;
  findings: CoachFinding[];
  mistakes: CoachMistake[];
}

export interface CoachReport {
  summary: string;
  strengths: string[];
  mistakes: { title: string; detail: string }[];
  drills: string[];
  source: 'model' | 'template';
  model: string | null;
}

export interface CoachSession {
  id: string;
  scenario: CoachScenario;
  step: CoachStep;
  status: 'active' | 'finished' | 'abandoned';
  cursor: number;
  progressPct: number;
  account: CoachAccount;
  positions: CoachPosition[];
  orders: CoachOrder[];
  trades: CoachTrade[];
  log: CoachLogEntry[];
  events: CoachEvent[];
  nextEvent: CoachEvent | null;
  equityCurve: { time: number; value: number }[];
  score: CoachScore | null;
  report: CoachReport | null;
}

export interface CoachSessionSummary {
  id: string;
  scenarioKey: string;
  titleAr: string;
  status: CoachSession['status'];
  total: number | null;
  grade: string | null;
  returnPct: number | null;
  createdAt: number;
}

export interface CoachOrderInput {
  side: CoachSide;
  type: CoachOrderType;
  lots: number;
  price?: number | null;
  stopLoss?: number | null;
  takeProfit?: number | null;
  note?: string;
  tags?: CoachTag[];
}

export const AXIS_LABEL: Record<CoachFinding['axis'], string> = {
  risk: 'Risk management',
  execution: 'Execution',
  discipline: 'Discipline',
  outcome: 'Outcome',
};

export const DIFFICULTY_LABEL: Record<CoachDifficulty, string> = {
  beginner: 'Beginner',
  intermediate: 'Intermediate',
  advanced: 'Advanced',
};

/** The loss at the stop for a planned order, cost included (what the score's risk rule uses). */
export function plannedRisk(entry: number, stop: number | null | undefined, lots: number, s: Pick<CoachScenario, 'contractSize' | 'costPerLot'>): number | null {
  if (stop === null || stop === undefined || !Number.isFinite(stop) || !Number.isFinite(entry)) return null;
  return Math.abs(entry - stop) * lots * s.contractSize + lots * s.costPerLot;
}
