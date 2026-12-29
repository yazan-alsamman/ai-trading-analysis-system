"""Pure-Python GOLD APEX v5.06 Risk Fit, Optimal Lot Sizing & Multi-TP Calculator.

Mirrors ``ai-service/app/apex_core/risk_fit.py`` & ``multi_tp.py`` identically so the backend can
compute personalized Fit Scores (0-100), optimal lot sizes, ``$1K`` Auto-Graduation warnings, and
3-option physical Multi-TP plans across hundreds of subscribers in < 1 ms with zero network hop.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from app.schemas.apex import ApexPersonalPlan, TpPreference


@dataclass(frozen=True)
class SymbolSpec:
    canonical: str
    digits: int
    point: float
    contract_size: float
    usd_per_point_per_lot: float
    min_lot: float
    max_lot: float
    lot_step: float
    flatten_ny_hm: tuple[int, int]


SYMBOL_SPECS: dict[str, SymbolSpec] = {
    "XAUUSD": SymbolSpec(
        canonical="XAUUSD",
        digits=2,
        point=0.01,
        contract_size=100.0,
        usd_per_point_per_lot=1.0,
        min_lot=0.01,
        max_lot=50.0,
        lot_step=0.01,
        flatten_ny_hm=(15, 30),
    ),
    "USDJPY": SymbolSpec(
        canonical="USDJPY",
        digits=3,
        point=0.001,
        contract_size=100_000.0,
        usd_per_point_per_lot=0.65,
        min_lot=0.01,
        max_lot=50.0,
        lot_step=0.01,
        flatten_ny_hm=(16, 0),
    ),
    "GERMANY40": SymbolSpec(
        canonical="GERMANY40",
        digits=2,
        point=0.01,
        contract_size=1.0,
        usd_per_point_per_lot=0.011,
        min_lot=0.10,
        max_lot=100.0,
        lot_step=0.10,
        flatten_ny_hm=(16, 0),
    ),
    "WTI": SymbolSpec(
        canonical="WTI",
        digits=3,
        point=0.001,
        contract_size=1000.0,
        usd_per_point_per_lot=1.0,
        min_lot=0.01,
        max_lot=50.0,
        lot_step=0.01,
        flatten_ny_hm=(15, 30),
    ),
    "JAPAN225": SymbolSpec(
        canonical="JAPAN225",
        digits=2,
        point=0.01,
        contract_size=1.0,
        usd_per_point_per_lot=0.0065,
        min_lot=0.10,
        max_lot=100.0,
        lot_step=0.10,
        flatten_ny_hm=(16, 0),
    ),
}

SYMBOL_ALIASES: dict[str, str] = {
    "GOLD": "XAUUSD",
    "XAUUSD": "XAUUSD",
    "XAU/USD": "XAUUSD",
    "USDJPY": "USDJPY",
    "USD/JPY": "USDJPY",
    "#GERMANY40": "GERMANY40",
    "GERMANY40": "GERMANY40",
    "DAX40": "GERMANY40",
    "WTI": "WTI",
    "USOIL": "WTI",
    "#JAPAN225": "JAPAN225",
    "JAPAN225": "JAPAN225",
    "NIKKEI225": "JAPAN225",
}


def canonical_symbol(symbol: str) -> str:
    clean = symbol.strip().upper().replace(" ", "")
    return SYMBOL_ALIASES.get(clean, clean.replace("/", "").lstrip("#"))


@dataclass(frozen=True)
class PillarMeta:
    name: str
    magic: int
    symbol: str
    title_en: str
    title_ar: str
    style_tag: str  # scalp | intraday_balanced | selective_trend
    exit_kind: str  # eod | partial_be_trail | fixed_tp | trail_only
    tp_r: float
    rp25_weight: float


PILLAR_META: dict[str, PillarMeta] = {
    "P01_GlobalMacro": PillarMeta(
        "P01_GlobalMacro",
        5101,
        "XAUUSD",
        "Global Macro Breakout",
        "اختراق الماكرو العالمي",
        "intraday_balanced",
        "partial_be_trail",
        0.0,
        1.0766,
    ),
    "P02_InstBO_L": PillarMeta(
        "P02_InstBO_L",
        5102,
        "XAUUSD",
        "Institutional Breakout Long",
        "اختراق مؤسسي صاعد",
        "selective_trend",
        "eod",
        0.0,
        1.6500,
    ),
    "P03_Round50_AI": PillarMeta(
        "P03_Round50_AI",
        5103,
        "XAUUSD",
        "Round $50 Level AI",
        "اختراق مستوى 50$ بالذكاء",
        "intraday_balanced",
        "eod",
        0.0,
        0.5622,
    ),
    "P04_MACD_MetaAI": PillarMeta(
        "P04_MACD_MetaAI",
        5104,
        "XAUUSD",
        "MACD Momentum Meta-AI",
        "زخم MACD ميتا AI",
        "intraday_balanced",
        "partial_be_trail",
        0.0,
        1.0085,
    ),
    "P05_StructLvl": PillarMeta(
        "P05_StructLvl",
        5105,
        "XAUUSD",
        "Structural PDH/PDL Breakout",
        "اختراق قمة/قاع اليوم السابق",
        "intraday_balanced",
        "partial_be_trail",
        0.0,
        0.7222,
    ),
    "P06_Ext10d_Trail": PillarMeta(
        "P06_Ext10d_Trail",
        5106,
        "XAUUSD",
        "10-Day Extreme Trail",
        "كسر قمة/قاع 10 أيام مع تتبع",
        "selective_trend",
        "trail_only",
        0.0,
        1.1583,
    ),
    "P07_AsiaSGE_AI": PillarMeta(
        "P07_AsiaSGE_AI",
        5107,
        "XAUUSD",
        "Asia / Shanghai Gold AI",
        "جلسة آسيا وشنغهاي AI",
        "scalp",
        "partial_be_trail",
        0.0,
        0.5858,
    ),
    "P08_DipH4_AI": PillarMeta(
        "P08_DipH4_AI",
        5108,
        "XAUUSD",
        "H4 Trend Pullback AI",
        "ارتداد اتجاه 4 ساعات AI",
        "intraday_balanced",
        "partial_be_trail",
        0.0,
        0.7885,
    ),
    "P09_Swarm_AI": PillarMeta(
        "P09_Swarm_AI",
        5109,
        "XAUUSD",
        "Microstructure Swarm AI",
        "سرب البنية الدقيقة AI",
        "scalp",
        "partial_be_trail",
        0.0,
        1.0766,
    ),
    "P10_Round100_AI": PillarMeta(
        "P10_Round100_AI",
        5110,
        "XAUUSD",
        "Round $100 Psychological AI",
        "المستوى النفسي 100$ AI",
        "selective_trend",
        "partial_be_trail",
        0.0,
        1.6500,
    ),
    "P11_NarrowAsia_AI": PillarMeta(
        "P11_NarrowAsia_AI",
        5111,
        "XAUUSD",
        "Narrow Asia Range Breakout AI",
        "انفجار نطاق آسيا الضيق AI",
        "intraday_balanced",
        "partial_be_trail",
        0.0,
        1.4622,
    ),
    "P12_VolSpike_AI": PillarMeta(
        "P12_VolSpike_AI",
        5112,
        "XAUUSD",
        "Volume Spike Impulse AI",
        "اندفاع انفجار السيولة AI",
        "scalp",
        "fixed_tp",
        2.0,
        1.6500,
    ),
    "P14_H1Keltner_AI": PillarMeta(
        "P14_H1Keltner_AI",
        5114,
        "XAUUSD",
        "H1 Keltner Channel AI",
        "اختراق قناة كيلتنر ساعة AI",
        "intraday_balanced",
        "eod",
        0.0,
        1.4622,
    ),
    "P15_VWAPRec_AI": PillarMeta(
        "P15_VWAPRec_AI",
        5115,
        "XAUUSD",
        "VWAP Institutional Reclaim AI",
        "استعادة متوسط VWAP AI",
        "scalp",
        "fixed_tp",
        1.5,
        1.3879,
    ),
    "P16_Turtle5d_AI": PillarMeta(
        "P16_Turtle5d_AI",
        5116,
        "XAUUSD",
        "5-Day Turtle Donchian AI",
        "سلاحف 5 أيام دونتشيان AI",
        "selective_trend",
        "partial_be_trail",
        0.0,
        1.6500,
    ),
    "P17_Turtle20d": PillarMeta(
        "P17_Turtle20d",
        5117,
        "XAUUSD",
        "20-Day Turtle Trend",
        "اتجاه سلاحف 20 يوم",
        "selective_trend",
        "eod",
        0.0,
        1.6500,
    ),
    "P19_H1Squeeze": PillarMeta(
        "P19_H1Squeeze",
        5119,
        "XAUUSD",
        "H1 Volatility Squeeze",
        "انفجار ضغط التقلب ساعة",
        "intraday_balanced",
        "eod",
        0.0,
        0.7885,
    ),
    "USDJPY_NarrowAsia": PillarMeta(
        "USDJPY_NarrowAsia",
        6201,
        "USDJPY",
        "USDJPY Narrow Asia Breakout",
        "انفجار نطاق آسيا دولار/ين",
        "intraday_balanced",
        "eod",
        0.0,
        1.0,
    ),
    "GERMANY40_Turtle20d": PillarMeta(
        "GERMANY40_Turtle20d",
        6301,
        "GERMANY40",
        "DAX40 20d Turtle Breakout",
        "اتجاه سلاحف 20 يوم داكس40",
        "selective_trend",
        "eod",
        0.0,
        1.0,
    ),
    "WTI_Turtle20d": PillarMeta(
        "WTI_Turtle20d",
        6302,
        "WTI",
        "WTI Crude 20d Turtle Breakout",
        "اتجاه سلاحف 20 يوم نفط WTI",
        "selective_trend",
        "eod",
        0.0,
        1.0,
    ),
    "JAPAN225_Turtle20d": PillarMeta(
        "JAPAN225_Turtle20d",
        6303,
        "JAPAN225",
        "Nikkei225 20d Turtle Breakout",
        "اتجاه سلاحف 20 يوم نيكاي",
        "selective_trend",
        "eod",
        0.0,
        1.0,
    ),
}

V506_DEFAULTS = {
    "sl_taper_start_pct": 0.95,
    "sl_taper_mult": 0.65,
    "soft_dd_mult": 0.70,
    "cluster_weights": (1.00, 0.80, 0.55, 0.35),
    "margin_cushion_frac": 0.25,
    "partial_close_frac": 0.30,
    "partial_tp1_mult": 1.20,
    "partial_trail_mult": 1.00,
    "micro_grad_start_eq": 3_500.0,
    "micro_grad_full_eq": 15_000.0,
    "micro_max_sl_usd": 70.0,
    "micro_max_single_risk_pct": 7.5,
}


def _floor_step(value: float, step: float) -> float:
    if step <= 0:
        return value
    digits = max(0, round(-math.log10(step)))
    return round(math.floor(value / step + 1e-12) * step, digits)


def micro_graduation_ratio(account_size: float) -> float:
    start = V506_DEFAULTS["micro_grad_start_eq"]
    full = V506_DEFAULTS["micro_grad_full_eq"]
    if account_size <= start:
        return 0.0
    if account_size >= full:
        return 1.0
    return (account_size - start) / (full - start)


def recommend_tp_choice(style: str, tp_preference: str) -> TpPreference:
    if tp_preference in ("conservative", "balanced", "runner"):
        return tp_preference  # type: ignore[return-value]
    if style == "scalp":
        return "conservative"
    if style == "selective_trend":
        return "runner"
    return "balanced"


def _r_px(entry: float, sl_dist: float, mult: float, direction: str, digits: int) -> float:
    px = entry + sl_dist * mult if direction == "buy" else entry - sl_dist * mult
    return round(px, digits)


def build_multi_tp_plan_dict(
    *,
    symbol: str,
    pillar: str,
    direction: str,
    entry_price: float,
    sl_price: float,
    sl_dist: float | None = None,
    datr: float | None = None,
) -> dict[str, Any]:
    """Generate 3-option physical Multi-TP dict matching ``ai-service/app/apex_core/multi_tp``."""
    canon = canonical_symbol(symbol)
    sym_spec = SYMBOL_SPECS.get(canon, SYMBOL_SPECS["XAUUSD"])
    digits = sym_spec.digits
    dist = abs(sl_dist) if sl_dist and sl_dist > 0 else abs(entry_price - sl_price)
    if dist <= 0:
        dist = max(abs(entry_price) * 0.005, sym_spec.point * 10)
    spec = PILLAR_META.get(pillar)
    flat_str = f"{sym_spec.flatten_ny_hm[0]:02d}:{sym_spec.flatten_ny_hm[1]:02d} NY"

    cons_px = _r_px(entry_price, dist, 1.00, direction, digits)
    cons_opt = {
        "choice": "conservative",
        "label_en": "Conservative (Fast 1R Lock)",
        "label_ar": "محافظ (جني سريع 1R)",
        "recommended_official": False,
        "tp1_price": cons_px,
        "tp1_r": 1.0,
        "tp2_price": None,
        "tp2_r": None,
        "partial_close_pct": 100.0,
        "move_to_be_at_r": 0.75,
        "trail_offset_r": None,
        "exit_by_ny": flat_str,
        "summary_en": (
            f"Close 100% at {cons_px:.{digits}f} (+1.00R); move stop to BE at +0.75R. "
            f"Flatten by {flat_str}."
        ),
        "summary_ar": (
            f"إغلاق كامل 100% عند {cons_px:.{digits}f} (+1.00R) ونقل الوقف للتعادل عند +0.75R "
            f"مع إغلاق إجباري {flat_str}."
        ),
    }

    part_frac = V506_DEFAULTS["partial_close_frac"] * 100.0
    part_tp1_r = V506_DEFAULTS["partial_tp1_mult"]
    part_trail_r = V506_DEFAULTS["partial_trail_mult"]

    if spec and spec.exit_kind == "fixed_tp" and spec.tp_r > 0:
        bal_r = spec.tp_r
        bal_tp1_r = round(min(1.00, bal_r * 0.6), 2)
        bal_tp1_px = _r_px(entry_price, dist, bal_tp1_r, direction, digits)
        bal_tp2_px = _r_px(entry_price, dist, bal_r, direction, digits)
        bal_opt = {
            "choice": "balanced",
            "label_en": f"Balanced — Official v5.06 ({bal_r:.1f}R Fixed TP)",
            "label_ar": f"متوازن — خطة v5.06 الرسمية (هدف {bal_r:.1f}R)",
            "recommended_official": True,
            "tp1_price": bal_tp1_px,
            "tp1_r": bal_tp1_r,
            "tp2_price": bal_tp2_px,
            "tp2_r": bal_r,
            "partial_close_pct": 0.0,
            "move_to_be_at_r": 1.00,
            "trail_offset_r": None,
            "exit_by_ny": flat_str,
            "summary_en": f"Official v5.06 target at {bal_tp2_px:.{digits}f} (+{bal_r:.2f}R).",
            "summary_ar": f"الهدف الرسمي لـ v5.06 عند {bal_tp2_px:.{digits}f} (+{bal_r:.2f}R).",
        }
    elif spec and spec.exit_kind == "partial_be_trail":
        tp1_px = _r_px(entry_price, dist, part_tp1_r, direction, digits)
        tp2_r = round(part_tp1_r + 1.30, 2)
        tp2_px = _r_px(entry_price, dist, tp2_r, direction, digits)
        bal_opt = {
            "choice": "balanced",
            "label_en": "Balanced — Official v5.06 (30% @ 1.2R + BE + 1.0R Trail)",
            "label_ar": "متوازن — خطة v5.06 الرسمية (30% عند 1.2R + تعادل + تتبع)",
            "recommended_official": True,
            "tp1_price": tp1_px,
            "tp1_r": part_tp1_r,
            "tp2_price": tp2_px,
            "tp2_r": tp2_r,
            "partial_close_pct": part_frac,
            "move_to_be_at_r": part_tp1_r,
            "trail_offset_r": part_trail_r,
            "exit_by_ny": flat_str,
            "summary_en": (
                f"Close 30% at {tp1_px:.{digits}f} (+{part_tp1_r:.2f}R), move SL to BE, "
                f"trail 70% by {part_trail_r:.1f}R until {flat_str}."
            ),
            "summary_ar": (
                f"جني 30% عند {tp1_px:.{digits}f} (+{part_tp1_r:.2f}R) ونقل الوقف للتعادل "
                f"وتتبع 70% بمسافة {part_trail_r:.1f}R حتى {flat_str}."
            ),
        }
    elif spec and spec.exit_kind == "trail_only":
        tp1_px = _r_px(entry_price, dist, 1.00, direction, digits)
        tp2_px = _r_px(entry_price, dist, 2.25, direction, digits)
        bal_opt = {
            "choice": "balanced",
            "label_en": "Balanced — Official v5.06 (1.0R Arm + 0.75R Trail)",
            "label_ar": "متوازن — خطة v5.06 الرسمية (تتبع 0.75R بعد +1.0R)",
            "recommended_official": True,
            "tp1_price": tp1_px,
            "tp1_r": 1.00,
            "tp2_price": tp2_px,
            "tp2_r": 2.25,
            "partial_close_pct": 0.0,
            "move_to_be_at_r": 1.00,
            "trail_offset_r": 0.75,
            "exit_by_ny": flat_str,
            "summary_en": f"Arm 0.75R trailing stop at {tp1_px:.{digits}f} (+1.00R).",
            "summary_ar": f"تفعيل الوقف المتحرك 0.75R عند {tp1_px:.{digits}f} (+1.00R).",
        }
    else:
        tp1_px = _r_px(entry_price, dist, part_tp1_r, direction, digits)
        proj_r = round(max(1.80, min(3.20, (datr * 1.15) / dist)), 2) if datr and datr > 0 else 2.50
        tp2_px = _r_px(entry_price, dist, proj_r, direction, digits)
        bal_opt = {
            "choice": "balanced",
            "label_en": "Balanced — Official v5.06 (Pure EOD Runner)",
            "label_ar": "متوازن — خطة v5.06 الرسمية (صفقة ممتدة لنهاية اليوم)",
            "recommended_official": True,
            "tp1_price": tp1_px,
            "tp1_r": part_tp1_r,
            "tp2_price": tp2_px,
            "tp2_r": proj_r,
            "partial_close_pct": 0.0,
            "move_to_be_at_r": None,
            "trail_offset_r": None,
            "exit_by_ny": flat_str,
            "summary_en": f"Pure EOD runner to {flat_str} (projection {tp2_px:.{digits}f}).",
            "summary_ar": f"صفقة ممتدة حتى {flat_str} (توقع التقلب {tp2_px:.{digits}f}).",
        }

    run_tp2_r = round(max(2.50, min(4.00, (datr * 1.50) / dist)), 2) if datr and datr > 0 else 3.00
    run_tp1_px = _r_px(entry_price, dist, 1.50, direction, digits)
    run_tp2_px = _r_px(entry_price, dist, run_tp2_r, direction, digits)
    run_opt = {
        "choice": "runner",
        "label_en": "Runner (Trend Tail Capture to EOD)",
        "label_ar": "طويل النفس (صيد الاتجاه حتى نهاية الجلسة)",
        "recommended_official": False,
        "tp1_price": run_tp1_px,
        "tp1_r": 1.50,
        "tp2_price": run_tp2_px,
        "tp2_r": run_tp2_r,
        "partial_close_pct": 20.0,
        "move_to_be_at_r": 1.50,
        "trail_offset_r": 1.25,
        "exit_by_ny": flat_str,
        "summary_en": (
            f"Take 20% at {run_tp1_px:.{digits}f} (+1.50R), trail 80% by 1.25R toward "
            f"{run_tp2_px:.{digits}f} (+{run_tp2_r:.2f}R)."
        ),
        "summary_ar": (
            f"جني 20% عند {run_tp1_px:.{digits}f} (+1.50R) وتتبع 80% بمسافة 1.25R نحو "
            f"{run_tp2_px:.{digits}f} (+{run_tp2_r:.2f}R)."
        ),
    }

    return {
        "symbol": canon,
        "direction": direction,
        "entry_price": round(entry_price, digits),
        "sl_price": round(sl_price, digits),
        "sl_dist": round(dist, digits),
        "official_choice": "balanced",
        "options": {"conservative": cons_opt, "balanced": bal_opt, "runner": run_opt},
    }


def compute_personal_plan(
    *,
    account_size: float,
    leverage: float,
    style: str,
    tp_preference: str,
    risk_tolerance: str,
    risk_pct: float,
    daily_loss_limit_pct: float,
    max_net_dir_risk_pct: float,
    max_sl_pct_accept: float,
    symbol: str,
    pillar: str,
    direction: str,
    entry_price: float,
    sl_price: float,
    sl_dist: float | None = None,
    conviction_mult: float = 1.0,
    pillar_health_weight: float = 1.0,
    dd_shield_active: bool = False,
    cluster_rank: int = 0,
    preferred_pillars: list[str] | None = None,
) -> ApexPersonalPlan:
    """Compute personal optimal lot size, dollar risk, $1K warnings, and Fit Score (0-100)."""
    canon = canonical_symbol(symbol)
    sym_spec = SYMBOL_SPECS.get(canon, SYMBOL_SPECS["XAUUSD"])
    p_spec = PILLAR_META.get(pillar)

    dist = abs(sl_dist) if sl_dist is not None and sl_dist > 0 else abs(entry_price - sl_price)
    if dist <= 0:
        dist = max(entry_price * 0.005, sym_spec.point * 10)
    sl_pct_price = (dist / max(entry_price, 1e-9)) * 100.0

    bal = max(float(account_size), 1.0)
    is_micro = bal < V506_DEFAULTS["micro_grad_start_eq"]
    grad_ratio = micro_graduation_ratio(bal)

    wt = float(conviction_mult)
    if p_spec is not None:
        wt *= p_spec.rp25_weight
    wt *= max(0.0, float(pillar_health_weight))
    if dd_shield_active:
        wt *= V506_DEFAULTS["soft_dd_mult"]

    cluster_weights = V506_DEFAULTS["cluster_weights"]
    cluster_blocked = cluster_rank >= len(cluster_weights)
    if not cluster_blocked:
        wt *= cluster_weights[cluster_rank]

    taper_start = V506_DEFAULTS["sl_taper_start_pct"]
    taper_mult = V506_DEFAULTS["sl_taper_mult"]
    sl_taper_applied = sl_pct_price > taper_start
    if sl_taper_applied:
        wt *= taper_mult

    usd_per_lot_sl = (dist / sym_spec.point) * sym_spec.usd_per_point_per_lot
    target_risk_usd = bal * (float(risk_pct) / 100.0) * wt

    raw_lots = target_risk_usd / max(usd_per_lot_sl, 1e-9)
    lots = min(_floor_step(raw_lots, sym_spec.lot_step), sym_spec.max_lot)

    min_lot_forced = False
    if lots < sym_spec.min_lot and wt > 0:
        lots = sym_spec.min_lot
        min_lot_forced = True

    eff_risk_usd = lots * usd_per_lot_sl
    eff_risk_pct = (eff_risk_usd / bal) * 100.0

    notional_usd = lots * sym_spec.contract_size * entry_price
    margin_req = notional_usd / max(float(leverage), 1.0)
    free_margin = bal * 0.90
    margin_ok = (free_margin - margin_req) >= (V506_DEFAULTS["margin_cushion_frac"] * bal)

    warnings_ar: list[str] = []
    warnings_en: list[str] = []
    reasons_ar: list[str] = []
    reasons_en: list[str] = []

    score = 100
    hard_skip = False

    if sl_pct_price > max_sl_pct_accept:
        score -= 40
        hard_skip = True
        warnings_ar.append(
            f"عرض الستوب ({sl_pct_price:.2f}% من السعر) يتجاوز حدك "
            f"المقبول ({max_sl_pct_accept:.2f}%)."
        )
        warnings_en.append(
            f"Stop width ({sl_pct_price:.2f}% of price) exceeds your max tolerance "
            f"({max_sl_pct_accept:.2f}%)."
        )
    elif sl_taper_applied:
        score -= 10
        reasons_ar.append(
            f"ستوب واسع ({sl_pct_price:.2f}%) — تم تفعيل تخفيف Soft-SL Taper إلى {taper_mult:.2f}x."
        )
        reasons_en.append(
            f"Wide stop ({sl_pct_price:.2f}%) — Soft-SL Taper scaled risk to {taper_mult:.2f}x."
        )

    if is_micro:
        micro_max_sl = V506_DEFAULTS["micro_max_sl_usd"]
        micro_max_risk = V506_DEFAULTS["micro_max_single_risk_pct"]
        if canon == "XAUUSD" and dist > micro_max_sl:
            score -= 35
            hard_skip = True
            warnings_ar.append(
                f"تحذير حساب صغير (< $3,500): مسافة الستوب (${dist:.2f}) تتجاوز سقف الـ 1K "
                f"(${micro_max_sl:.0f}) — يُنصح بتخطي الصفقة."
            )
            warnings_en.append(
                f"Micro-account guard (< $3,500): stop distance (${dist:.2f}) exceeds $1K cap "
                f"(${micro_max_sl:.0f}) — skip recommended."
            )
        if min_lot_forced and eff_risk_pct > micro_max_risk:
            score -= 40
            hard_skip = True
            warnings_ar.append(
                f"تحذير حساب صغير: أقل لوت ({sym_spec.min_lot:.2f}) يعرّضك لـ ${eff_risk_usd:.2f} "
                f"({eff_risk_pct:.2f}% من رصيدك)، وهو أعلى من السقف الآمن ({micro_max_risk:.1f}%)."
            )
            warnings_en.append(
                f"Micro-account warning: min lot ({sym_spec.min_lot:.2f}) risks "
                f"${eff_risk_usd:.2f} ({eff_risk_pct:.2f}% of balance), "
                f"above the {micro_max_risk:.1f}% safety ceiling."
            )
        elif min_lot_forced and eff_risk_pct > risk_pct * 2.2:
            score -= 18
            warnings_ar.append(
                f"ملاحظة حساب صغير: أقل لوت ({sym_spec.min_lot:.2f}) يرفع المخاطرة الفعلية إلى "
                f"${eff_risk_usd:.2f} ({eff_risk_pct:.2f}% مقابل هدفك {risk_pct:.2f}%)."
            )
            warnings_en.append(
                f"Micro-account note: min lot ({sym_spec.min_lot:.2f}) raises actual risk to "
                f"${eff_risk_usd:.2f} ({eff_risk_pct:.2f}% vs your {risk_pct:.2f}% target)."
            )
        else:
            reasons_ar.append(
                f"ملائم لوضع الحساب الصغير ($1K Auto-Grad): اللوت {lots:.2f} بمخاطرة "
                f"${eff_risk_usd:.2f} ({eff_risk_pct:.2f}%)."
            )
            reasons_en.append(
                f"Micro-account safe ($1K Auto-Grad): {lots:.2f} lot risking "
                f"${eff_risk_usd:.2f} ({eff_risk_pct:.2f}%)."
            )

    if eff_risk_pct > max_net_dir_risk_pct:
        score -= 30
        hard_skip = True
        warnings_ar.append(
            f"مخاطرة الصفقة ({eff_risk_pct:.2f}%) تتجاوز سقف التعرّض "
            f"الاتجاهي ({max_net_dir_risk_pct:.2f}%)."
        )
        warnings_en.append(
            f"Single-trade risk ({eff_risk_pct:.2f}%) exceeds your net directional cap "
            f"({max_net_dir_risk_pct:.2f}%)."
        )

    if not margin_ok:
        score -= 35
        hard_skip = True
        warnings_ar.append(
            f"الهامش الحر غير كافٍ مع وسادة أمان 25% (الهامش المطلوب ${margin_req:.2f})."
        )
        warnings_en.append(
            f"Insufficient free margin for 25% safety cushion (required margin ${margin_req:.2f})."
        )

    if pillar_health_weight <= 0.0:
        score = min(score, 20)
        hard_skip = True
        warnings_ar.append("الركيزة حالياً في وضع المراقبة Shadow من مراقب الصحة.")
        warnings_en.append("This pillar is currently in Shadow mode under the health monitor.")
    elif pillar_health_weight < 0.85:
        score -= 10
        warnings_ar.append(
            f"تم تخفيف وزن الركيزة تلقائياً إلى {pillar_health_weight:.2f}x بسبب تذبذب أدائها."
        )
        warnings_en.append(
            f"Pillar weight temporarily dampened to {pillar_health_weight:.2f}x by health monitor."
        )

    if cluster_blocked:
        score -= 25
        hard_skip = True
        warnings_ar.append("تكدّس إشارات في نفس الاتجاه خلال 15 دقيقة (الحد الأقصى 4 إشارات).")
        warnings_en.append("Same-side signal cluster cap (4 in 15m) reached.")

    if preferred_pillars:
        if pillar in preferred_pillars:
            score = min(100, score + 5)
            reasons_ar.append("الركيزة ضمن قائمتك المفضلة.")
            reasons_en.append("Pillar is in your preferred watchlist.")
        else:
            score -= 8

    if p_spec is not None:
        if p_spec.style_tag == style:
            reasons_ar.append(f"أسلوب الركيزة ({p_spec.title_ar}) يطابق تفضيلك تماماً.")
            reasons_en.append(f"Pillar style ({p_spec.title_en}) matches your profile directly.")
        elif (style == "scalp" and p_spec.style_tag == "selective_trend") or (
            style == "selective_trend" and p_spec.style_tag == "scalp"
        ):
            score -= 12
            reasons_ar.append("أسلوب الركيزة يختلف عن تفضيلك؛ اختر خطة الأهداف المناسبة لك.")
            reasons_en.append("Pillar horizon differs from your preferred style; adjust Multi-TP.")

    if conviction_mult >= 1.25:
        reasons_ar.append("درجة ثقة الذكاء الاصطناعي في الشريحة العليا (1.30x).")
        reasons_en.append("AI conviction sits in the top tier (1.30x sizing boost).")
    elif conviction_mult <= 0.75:
        score -= 6
        reasons_ar.append("درجة ثقة متوسطة — تم تقليص الحجم تلقائياً.")
        reasons_en.append("Moderate conviction tier — size automatically moderated.")

    if risk_tolerance == "low" and eff_risk_pct > max(risk_pct * 1.4, 0.75):
        score -= 12
    elif risk_tolerance == "high" and not hard_skip:
        score = min(100, score + 4)

    # Slight reminder when daily loss limit is tight relative to single-trade risk
    if eff_risk_pct > daily_loss_limit_pct * 0.85 and not hard_skip:
        score -= 10
        warnings_ar.append(
            f"مخاطرة الصفقة ({eff_risk_pct:.2f}%) قريبة جداً من حد الخسارة "
            f"اليومي ({daily_loss_limit_pct:.2f}%)."
        )
        warnings_en.append(
            f"Trade risk ({eff_risk_pct:.2f}%) is close to your daily loss limit "
            f"({daily_loss_limit_pct:.2f}%)."
        )

    score = max(0, min(100, int(round(score))))
    if hard_skip or score < 45:
        grade = "skip"
        rec_lots = 0.0 if hard_skip else lots
    elif score < 68:
        grade = "caution"
        rec_lots = lots
    elif score < 85:
        grade = "good"
        rec_lots = lots
    else:
        grade = "excellent"
        rec_lots = lots

    return ApexPersonalPlan(
        fit_score=score,
        fit_grade=grade,  # type: ignore[arg-type]
        recommended_lots=round(rec_lots, 2),
        effective_risk_usd=round(eff_risk_usd, 2),
        effective_risk_pct=round(eff_risk_pct, 2),
        sl_dist=round(dist, sym_spec.digits),
        sl_pct_price=round(sl_pct_price, 3),
        is_micro_account=is_micro,
        micro_graduation_pct=round(grad_ratio * 100.0, 1),
        sl_taper_applied=sl_taper_applied,
        sl_taper_mult=taper_mult if sl_taper_applied else 1.0,
        margin_required_usd=round(margin_req, 2),
        margin_ok=margin_ok,
        recommended_tp_choice=recommend_tp_choice(style, tp_preference),
        warnings_ar=warnings_ar,
        warnings_en=warnings_en,
        reasons_ar=reasons_ar,
        reasons_en=reasons_en,
    )
