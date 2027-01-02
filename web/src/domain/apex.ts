/**
 * Domain types for the GOLD APEX v5.06+ live trading vertical, Self-Learning
 * Pillar Health Monitor, Champion-vs-Challenger Retraining, Backtest Audit,
 * and AI Strategy Builder.
 */

export type ApexDirection = 'buy' | 'sell';
export type ApexFitGrade = 'excellent' | 'good' | 'caution' | 'skip';
export type ApexTpChoice = 'conservative' | 'balanced' | 'runner';
export type ApexTraderStyle = 'scalp' | 'intraday_balanced' | 'selective_trend';
export type ApexRiskTolerance = 'low' | 'medium' | 'high';
export type ApexNotifyMode = 'all' | 'matched_only';

export interface ApexShapFactor {
  feature: string;
  label_en?: string;
  label_ar?: string;
  value?: number;
  contribution: number;
}

export interface ApexShapWhy {
  method?: string;
  base_value?: number;
  raw_score?: number;
  top_positive?: ApexShapFactor[];
  top_negative?: ApexShapFactor[];
}

export interface ApexMultiTpOption {
  choice: ApexTpChoice;
  label_en: string;
  label_ar: string;
  recommended_official?: boolean;
  tp1_price: number;
  tp1_r: number;
  tp2_price?: number | null;
  tp2_r?: number | null;
  partial_close_pct?: number;
  move_to_be_at_r?: number | null;
  trail_offset_r?: number | null;
  exit_by_ny?: string;
  summary_en?: string;
  summary_ar?: string;
}

export interface ApexMultiTpPlan {
  symbol: string;
  direction: ApexDirection;
  entry_price: number;
  sl_price: number;
  sl_dist: number;
  official_choice: ApexTpChoice;
  options: Record<ApexTpChoice, ApexMultiTpOption>;
}

export interface ApexPersonalPlan {
  fit_score: number;
  fit_grade: ApexFitGrade;
  recommended_lots: number;
  effective_risk_usd: number;
  effective_risk_pct: number;
  sl_dist: number;
  sl_pct_price: number;
  is_micro_account: boolean;
  micro_graduation_pct: number;
  sl_taper_applied: boolean;
  sl_taper_mult: number;
  margin_required_usd: number;
  margin_ok: boolean;
  recommended_tp_choice: ApexTpChoice;
  warnings_ar: string[];
  warnings_en: string[];
  reasons_ar: string[];
  reasons_en: string[];
}

export interface ApexTimelineUpdate {
  kind: string;
  ts: string;
  [key: string]: unknown;
}

export interface ApexSetup {
  advisory: string;
  setup_id: string;
  symbol: string;
  pillar: string;
  pillar_title_en: string | null;
  pillar_title_ar: string | null;
  magic: number | null;
  direction: string;
  state: string;
  locked: boolean;
  entry_price: number | null;
  initial_sl: number | null;
  current_sl: number | null;
  sl_dist: number | null;
  tp_price: number | null;
  partial_tp1_price: number | null;
  multi_tp: ApexMultiTpPlan | null;
  percentile_score: number | null;
  threshold: number | null;
  conviction_mult: number;
  sl_taper_applied: boolean;
  shap_why: ApexShapWhy | null;
  explanation_ar: string | null;
  explanation_en: string | null;
  context: Record<string, unknown>;
  updates: ApexTimelineUpdate[];
  realized_r: number | null;
  net_pnl_usd: number | null;
  slippage_pts: number | null;
  exit_price: number | null;
  exit_reason: string | null;
  opened_at: string | null;
  closed_at: string | null;
  created_at: string;
  updated_at: string;
  personal_plan: ApexPersonalPlan | null;
}

export interface ApexClosedSummary {
  trades: number;
  wins: number;
  losses: number;
  win_rate_pct: number;
  profit_factor: number | null;
  total_r: number;
  mean_r: number | null;
  net_pnl_usd: number;
}

export interface ApexOpenPage {
  advisory: string;
  entitled: boolean;
  subscription_required: boolean;
  items: ApexSetup[];
  total: number;
  limit: number;
  offset: number;
}

export interface ApexClosedPage {
  advisory: string;
  items: ApexSetup[];
  total: number;
  limit: number;
  offset: number;
  summary: ApexClosedSummary;
}

export interface ApexOverview {
  enabled: boolean;
  advisory: string;
  engine_version: string;
  active_symbols: string[];
  entitled: boolean;
  subscription_required: boolean;
  heartbeat_stale: boolean;
  last_heartbeat_at: string | null;
  heartbeat_age_seconds: number | null;
  last_event_at: string | null;
  open_setups_count: number;
  closed_summary: ApexClosedSummary;
  onboarding_completed: boolean;
}

export interface ApexNearMiss {
  pillar: string;
  direction: string;
  trigger_price?: number | null;
  trigger_level?: number | null;
  current_price?: number | null;
  distance_usd?: number | null;
  distance_atr?: number | null;
  pct_ready?: number | null;
  condition_ar?: string;
  condition_en?: string;
}

export interface ApexRadar {
  symbol: string;
  ts: string;
  close_price: number;
  data: {
    near_misses?: ApexNearMiss[];
    what_if_grid?: Record<string, unknown>[];
    [key: string]: unknown;
  };
}

export interface ApexWhatIfScenario {
  pillar?: string;
  direction?: string;
  hypothetical_close?: number;
  trigger_price?: number | null;
  trigger_level?: number | null;
  distance_usd?: number | null;
  would_trigger?: boolean;
  note_ar?: string;
  note_en?: string;
}

export interface ApexWhatIfResult {
  symbol: string;
  hypothetical_close: number;
  reference_close: number | null;
  delta_usd: number;
  scenarios: ApexWhatIfScenario[];
  summary_ar: string;
  summary_en: string;
}

export interface ApexTraderProfile {
  style: ApexTraderStyle;
  tp_preference: ApexTpChoice;
  risk_tolerance: ApexRiskTolerance;
  risk_pct: number;
  daily_loss_limit_pct: number;
  max_net_dir_risk_pct: number;
  max_sl_pct_accept: number;
  notify_mode: ApexNotifyMode;
  notify_open_updates: boolean;
  min_fit_score: number;
  preferred_pillars: string[];
  onboarding_completed: boolean;
  account_size: number;
  quote_currency: string;
  leverage: number;
  is_micro_account: boolean;
  micro_graduation_pct: number;
  updated_at: string | null;
}

export interface ApexTraderProfileUpdate {
  style: ApexTraderStyle;
  tp_preference: ApexTpChoice;
  risk_tolerance: ApexRiskTolerance;
  risk_pct: number;
  daily_loss_limit_pct: number;
  max_net_dir_risk_pct: number;
  max_sl_pct_accept: number;
  notify_mode: ApexNotifyMode;
  notify_open_updates: boolean;
  min_fit_score: number;
  preferred_pillars: string[];
  onboarding_completed: boolean;
  account_size?: number | null;
  leverage?: number | null;
}

export interface ApexRiskPreview {
  personal_plan: ApexPersonalPlan;
  multi_tp: ApexMultiTpPlan;
}

export interface ApexPillarHealth {
  pillar: string;
  symbol: string;
  window_trades: number;
  live_pf: number | null;
  live_avg_r: number | null;
  cusum_score: number;
  bayesian_edge_prob: number;
  avg_slippage_pts: number;
  status: string;
  suggested_weight: number;
  override_weight: number | null;
  override_status: string | null;
  notes: string | null;
  updated_at: string;
}

export interface ApexChallenger {
  id: string;
  version_id: string;
  status: string;
  train_cutoff_utc: string;
  wf_metrics: Record<string, unknown>;
  stress_metrics: Record<string, unknown>;
  placebo_p: number | null;
  mqh_artifact_path: string | null;
  models_dir_path: string | null;
  approved_by: string | null;
  promoted_at: string | null;
  created_at: string;
}

export type ApexEventType =
  | 'signal_detected'
  | 'trade_opened'
  | 'trade_updated'
  | 'trade_closed'
  | 'radar_snapshot'
  | 'heartbeat';

export interface ApexEventItem {
  id: number;
  event_id: string;
  schema?: string;
  engine_version: string;
  type: ApexEventType | string;
  symbol: string;
  pillar: string | null;
  setup_id: string | null;
  ts: string;
  data: Record<string, unknown>;
  received_at: string;
}

export interface ApexEventsPage {
  items: ApexEventItem[];
  total: number;
  limit: number;
  offset: number;
}

export interface BacktestAudit {
  backtest_id: string;
  symbol: string;
  verdict: 'robust' | 'moderate' | 'high_risk';
  overfitting_risk_score: number;
  statistics: Record<string, unknown>;
  fxpro_cost_audit: Record<string, unknown>;
  apex_benchmark: Record<string, unknown>;
  flags_ar: string[];
  flags_en: string[];
  summary_ar: string;
  summary_en: string;
}

export interface StrategyFromTextResult {
  name: string;
  description: string;
  kind: string;
  definition: Record<string, unknown>;
  valid: boolean;
  history: number | null;
  definition_hash: string | null;
  compiler: string;
  explanation_ar: string;
  explanation_en: string;
  suggested_backtest_config: Record<string, unknown>;
  saved_strategy_id: string | null;
  saved_strategy_key: string | null;
}

export interface ApexChatSuggestion {
  label: string;
  prompt: string;
  apex_setup_id: string | null;
  what_if_price: number | null;
}

export interface ApexChatSuggestionsResponse {
  symbol: string;
  language: 'ar' | 'en';
  entitled: boolean;
  suggestions: ApexChatSuggestion[];
}

/** The part of a trader profile that can be sent back (the server refuses its read-only fields). */
export function traderUpdate(p: ApexTraderProfile): ApexTraderProfileUpdate {
  return {
    style: p.style,
    tp_preference: p.tp_preference,
    risk_tolerance: p.risk_tolerance,
    risk_pct: p.risk_pct,
    daily_loss_limit_pct: p.daily_loss_limit_pct,
    max_net_dir_risk_pct: p.max_net_dir_risk_pct,
    max_sl_pct_accept: p.max_sl_pct_accept,
    notify_mode: p.notify_mode,
    notify_open_updates: p.notify_open_updates,
    min_fit_score: p.min_fit_score,
    preferred_pillars: p.preferred_pillars,
    onboarding_completed: p.onboarding_completed,
    account_size: p.account_size,
    leverage: p.leverage,
  };
}
