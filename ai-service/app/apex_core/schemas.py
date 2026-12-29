"""Pydantic v2 contracts for APEX Core inference, TreeSHAP, Multi-TP, Risk Fit, and What-If."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

Direction = Literal["buy", "sell"]
Lang = Literal["ar", "en"]
TpChoice = Literal["conservative", "balanced", "runner"]
TraderStyle = Literal["scalp", "intraday", "selective_trend"]
RiskTolerance = Literal["low", "medium", "high"]
FitGrade = Literal["excellent", "good", "caution", "skip"]


class ShapFactor(BaseModel):
    feature: str
    value: float | None = None
    contribution: float
    direction: Literal["for", "against"]
    label_en: str
    label_ar: str


class ShapExplanation(BaseModel):
    method: Literal["tree_shap", "rule_evidence"]
    score_kind: Literal["ai_percentile", "rule"] = "ai_percentile"
    model_heads: list[str] = Field(default_factory=list)
    base_value: float = 0.0
    raw_score: float = 0.0
    percentile_score: float | None = None
    threshold: float = 0.0
    additivity_error: float = 0.0
    top_for: list[ShapFactor] = Field(default_factory=list)
    top_against: list[ShapFactor] = Field(default_factory=list)
    rule_checks: list[dict[str, Any]] = Field(default_factory=list)


class MultiTpOption(BaseModel):
    choice: TpChoice
    label_en: str
    label_ar: str
    recommended_official: bool = False
    tp1_price: float | None = None
    tp1_r: float | None = None
    tp2_price: float | None = None
    tp2_r: float | None = None
    partial_close_pct: float = 0.0
    move_to_be_at_r: float | None = None
    trail_offset_r: float | None = None
    exit_by_ny: str = "16:45 NY"
    summary_en: str
    summary_ar: str


class MultiTpPlan(BaseModel):
    symbol: str
    direction: Direction
    entry_price: float
    sl_price: float
    sl_dist: float
    official_choice: TpChoice = "balanced"
    options: dict[TpChoice, MultiTpOption]


class TraderProfileInput(BaseModel):
    account_size: float = Field(..., gt=0)
    leverage: int = Field(default=100, ge=1, le=2000)
    risk_pct: float = Field(default=0.45, gt=0, le=10.0)
    daily_loss_limit_pct: float = Field(default=3.0, gt=0, le=25.0)
    max_net_dir_risk_pct: float = Field(default=4.5, gt=0, le=30.0)
    max_sl_pct_accept: float = Field(default=1.60, gt=0, le=10.0)
    style: TraderStyle = "intraday"
    tp_preference: TpChoice = "balanced"
    risk_tolerance: RiskTolerance = "medium"
    open_net_dir_risk_pct: float = 0.0
    day_realized_loss_pct: float = 0.0
    free_margin: float | None = None


class SetupSizingInput(BaseModel):
    symbol: str = "XAUUSD"
    pillar: str
    direction: Direction
    entry_price: float = Field(..., gt=0)
    sl_price: float = Field(..., gt=0)
    sl_dist: float | None = None
    conviction_mult: float = Field(default=1.0, ge=0.3, le=2.0)
    pillar_health_weight: float = Field(default=1.0, ge=0.0, le=1.5)
    dd_shield_active: bool = False
    cluster_rank: int = Field(default=0, ge=0, le=10)
    datr: float | None = None
    h1_atr: float | None = None


class RiskFitRequest(BaseModel):
    profile: TraderProfileInput
    setup: SetupSizingInput
    lang: Lang = "ar"


class RiskFitResult(BaseModel):
    fit_score: int = Field(..., ge=0, le=100)
    fit_grade: FitGrade
    recommended_lots: float
    effective_risk_usd: float
    effective_risk_pct: float
    sl_dist: float
    sl_pct_price: float
    is_micro_account: bool
    micro_graduation_pct: float
    sl_taper_applied: bool
    sl_taper_mult: float
    margin_required_usd: float
    margin_ok: bool
    recommended_tp_choice: TpChoice
    warnings_ar: list[str] = Field(default_factory=list)
    warnings_en: list[str] = Field(default_factory=list)
    reasons_ar: list[str] = Field(default_factory=list)
    reasons_en: list[str] = Field(default_factory=list)


class NearMissItem(BaseModel):
    pillar: str
    symbol: str
    direction: Direction
    trigger_level: float
    current_price: float
    distance_usd: float
    distance_atr: float
    pct_ready: int = Field(..., ge=0, le=100)
    condition_en: str
    condition_ar: str
    gates_ok: bool = True
    blocking_gate: str | None = None


class WhatIfScenario(BaseModel):
    target_price: float
    direction: Direction
    delta_usd: float
    triggered_pillars: list[dict[str, Any]] = Field(default_factory=list)
    summary_en: str
    summary_ar: str


class RadarSnapshot(BaseModel):
    symbol: str
    ts_utc: int
    close_price: float
    bid: float
    ask: float
    spread_pts: float
    live_spread_20d_pts: float
    datr: float
    datr_bps: float
    h1_atr24: float
    vwap: float
    pdh: float | None = None
    pdl: float | None = None
    asia_high: float | None = None
    asia_low: float | None = None
    d5_high: float | None = None
    d5_low: float | None = None
    d10_high: float | None = None
    d10_low: float | None = None
    d20_high: float | None = None
    d20_low: float | None = None
    iscore: float | None = None
    morn_eff: float | None = None
    vg28_active: bool = False
    chop_pass: bool = True
    dd_shield_active: bool = False
    next_news_minutes: int | None = None
    near_misses: list[NearMissItem] = Field(default_factory=list)
    what_if_grid: list[WhatIfScenario] = Field(default_factory=list)


class WhatIfRequest(BaseModel):
    symbol: str = "XAUUSD"
    target_price: float = Field(..., gt=0)
    radar: RadarSnapshot | None = None
    profile: TraderProfileInput | None = None
    lang: Lang = "ar"


class WhatIfResponse(BaseModel):
    symbol: str
    current_price: float
    target_price: float
    delta_usd: float
    direction: Direction
    triggered_pillars: list[dict[str, Any]]
    nearest_untriggered: list[NearMissItem]
    personal_preview: list[dict[str, Any]] = Field(default_factory=list)
    summary_ar: str
    summary_en: str


class ExplainApexRequest(BaseModel):
    setup: dict[str, Any]
    shap: ShapExplanation | None = None
    multi_tp: MultiTpPlan | None = None
    risk_fit: RiskFitResult | None = None
    lang: Lang = "ar"
    use_llm: bool = True


class ExplainApexResponse(BaseModel):
    text: str
    verified: bool
    template_used: bool
    unverified_numbers: list[str] = Field(default_factory=list)
