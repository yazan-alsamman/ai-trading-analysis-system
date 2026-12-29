"""Physical 3-option Multi-TP Plan generator for GOLD APEX v5.06 and multi-asset companions.

Every option is strictly derived from physical market structure (``sl_dist``, ``DATR``,
``H1_ATR24``, and optional structural levels like PDH/PDL, VWAP, Round50/100) — never arbitrary
pip counts. The ``balanced`` option mirrors the verified ``GOLD_APEX v5.06 T2-3`` exit rules.
"""

from __future__ import annotations

from app.apex_core.config import (
    ALL_PILLARS,
    SYMBOL_SPECS,
    V506_LIVE_DEFAULTS,
    canonical_symbol,
)
from app.apex_core.schemas import Direction, MultiTpOption, MultiTpPlan, TpChoice


def _r_px(entry: float, sl_dist: float, mult: float, direction: Direction, digits: int) -> float:
    px = entry + sl_dist * mult if direction == "buy" else entry - sl_dist * mult
    return round(px, digits)


def _snap_to_level(
    entry: float,
    sl_dist: float,
    raw_mult: float,
    direction: Direction,
    levels: list[float] | None,
    min_mult: float,
    max_mult: float,
) -> float:
    """Optionally align a target with a nearby structural level if within [min_mult, max_mult] R."""
    if not levels or sl_dist <= 0:
        return raw_mult
    best_r = raw_mult
    best_gap = 0.25  # only snap when a real level sits within +/-0.25R of raw target
    for lv in levels:
        dist = (lv - entry) if direction == "buy" else (entry - lv)
        r_val = dist / sl_dist
        if min_mult <= r_val <= max_mult:
            gap = abs(r_val - raw_mult)
            if gap < best_gap:
                best_gap = gap
                best_r = r_val
    return round(best_r, 2)


def build_multi_tp_plan(
    *,
    symbol: str,
    pillar: str,
    direction: Direction,
    entry_price: float,
    sl_price: float,
    sl_dist: float | None = None,
    structural_levels: list[float] | None = None,
    datr: float | None = None,
    exit_by_ny: str | None = None,
) -> MultiTpPlan:
    """Compute Conservative, Balanced (v5.06 official), and Runner plans for a trade."""
    canon = canonical_symbol(symbol)
    sym_spec = SYMBOL_SPECS.get(canon, SYMBOL_SPECS["XAUUSD"])
    digits = sym_spec.digits
    dist = abs(sl_dist) if sl_dist and sl_dist > 0 else abs(entry_price - sl_price)
    if dist <= 0:
        dist = max(abs(entry_price) * 0.005, sym_spec.point * 10)

    spec = ALL_PILLARS.get(pillar)
    flat_hm = sym_spec.flatten_ny_hm
    flat_str = exit_by_ny or f"{flat_hm[0]:02d}:{flat_hm[1]:02d} NY"

    # 1) Conservative — quick 1.0R lock (snaps slightly to nearby structural level in 0.90..1.15R)
    cons_r = _snap_to_level(entry_price, dist, 1.00, direction, structural_levels, 0.90, 1.15)
    cons_px = _r_px(entry_price, dist, cons_r, direction, digits)
    cons_opt = MultiTpOption(
        choice="conservative",
        label_en="Conservative (Fast 1R Lock)",
        label_ar="محافظ (جني سريع 1R)",
        recommended_official=False,
        tp1_price=cons_px,
        tp1_r=cons_r,
        tp2_price=None,
        tp2_r=None,
        partial_close_pct=100.0,
        move_to_be_at_r=0.75,
        trail_offset_r=None,
        exit_by_ny=flat_str,
        summary_en=(
            f"Close 100% at {cons_px:.{digits}f} (+{cons_r:.2f}R); "
            f"move stop to breakeven at +0.75R. Flatten by {flat_str}."
        ),
        summary_ar=(
            f"إغلاق كامل 100% عند {cons_px:.{digits}f} (+{cons_r:.2f}R) "
            f"مع نقل الوقف للتعادل عند +0.75R وإغلاق إجباري {flat_str}."
        ),
    )

    # 2) Balanced — official GOLD APEX v5.06 (T2-3) verified exit geometry per pillar
    part_frac = V506_LIVE_DEFAULTS["partial_close_frac"] * 100.0  # 30%
    part_tp1_r = V506_LIVE_DEFAULTS["partial_tp1_mult"]  # 1.20R
    part_trail_r = V506_LIVE_DEFAULTS["partial_trail_mult"]  # 1.00R

    if spec and spec.exit_kind == "fixed_tp" and spec.tp_r > 0:
        bal_r = spec.tp_r
        bal_tp1_r = round(min(1.00, bal_r * 0.6), 2)
        bal_tp1_px = _r_px(entry_price, dist, bal_tp1_r, direction, digits)
        bal_tp2_px = _r_px(entry_price, dist, bal_r, direction, digits)
        bal_opt = MultiTpOption(
            choice="balanced",
            label_en=f"Balanced — Official v5.06 ({bal_r:.1f}R Fixed TP)",
            label_ar=f"متوازن — خطة v5.06 الرسمية (هدف {bal_r:.1f}R)",
            recommended_official=True,
            tp1_price=bal_tp1_px,
            tp1_r=bal_tp1_r,
            tp2_price=bal_tp2_px,
            tp2_r=bal_r,
            partial_close_pct=0.0,
            move_to_be_at_r=1.00,
            trail_offset_r=None,
            exit_by_ny=flat_str,
            summary_en=(
                f"Official v5.06 target at {bal_tp2_px:.{digits}f} (+{bal_r:.2f}R); "
                f"optional BE protection after {bal_tp1_px:.{digits}f} (+{bal_tp1_r:.2f}R). "
                f"Flatten by {flat_str}."
            ),
            summary_ar=(
                f"الهدف الرسمي لـ v5.06 عند {bal_tp2_px:.{digits}f} (+{bal_r:.2f}R) "
                f"مع إغلاق إجباري قبل نهاية الجلسة {flat_str}."
            ),
        )
    elif spec and spec.exit_kind == "partial_be_trail":
        tp1_px = _r_px(entry_price, dist, part_tp1_r, direction, digits)
        tp2_r = round(part_tp1_r + 1.30, 2)
        tp2_px = _r_px(entry_price, dist, tp2_r, direction, digits)
        bal_opt = MultiTpOption(
            choice="balanced",
            label_en="Balanced — Official v5.06 (30% @ 1.2R + BE + 1.0R Trail)",
            label_ar="متوازن — خطة v5.06 الرسمية (30% عند 1.2R + تعادل + تتبع)",
            recommended_official=True,
            tp1_price=tp1_px,
            tp1_r=part_tp1_r,
            tp2_price=tp2_px,
            tp2_r=tp2_r,
            partial_close_pct=part_frac,
            move_to_be_at_r=part_tp1_r,
            trail_offset_r=part_trail_r,
            exit_by_ny=flat_str,
            summary_en=(
                f"Close {part_frac:.0f}% at {tp1_px:.{digits}f} (+{part_tp1_r:.2f}R), move stop "
                f"to breakeven, then trail remaining 70% by {part_trail_r:.1f}R until {flat_str}."
            ),
            summary_ar=(
                f"جني {part_frac:.0f}% عند {tp1_px:.{digits}f} (+{part_tp1_r:.2f}R) ونقل الوقف "
                f"للتعادل ثم تتبع الـ 70% المتبقية بمسافة {part_trail_r:.1f}R حتى {flat_str}."
            ),
        )
    elif spec and spec.exit_kind == "trail_only":
        tp1_px = _r_px(entry_price, dist, 1.00, direction, digits)
        tp2_px = _r_px(entry_price, dist, 2.25, direction, digits)
        bal_opt = MultiTpOption(
            choice="balanced",
            label_en="Balanced — Official v5.06 (1.0R Arm + 0.75R Trail)",
            label_ar="متوازن — خطة v5.06 الرسمية (تتبع 0.75R بعد +1.0R)",
            recommended_official=True,
            tp1_price=tp1_px,
            tp1_r=1.00,
            tp2_price=tp2_px,
            tp2_r=2.25,
            partial_close_pct=0.0,
            move_to_be_at_r=1.00,
            trail_offset_r=0.75,
            exit_by_ny=flat_str,
            summary_en=(
                f"Arm trailing stop at {tp1_px:.{digits}f} (+1.00R) with 0.75R offset; "
                f"let winner run until trailed out or {flat_str}."
            ),
            summary_ar=(
                f"تفعيل الوقف المتحرك عند {tp1_px:.{digits}f} (+1.00R) بمسافة تتبع 0.75R "
                f"وترك الربح يجري حتى التتبع أو {flat_str}."
            ),
        )
    else:
        # Pure EOD runner (e.g. P03_Round50_AI, P14_H1Keltner_AI, P19_H1Squeeze, Turtle20d EOD)
        tp1_px = _r_px(entry_price, dist, part_tp1_r, direction, digits)
        proj_r = 2.50
        if datr and datr > 0:
            proj_r = round(max(1.80, min(3.20, (datr * 1.15) / dist)), 2)
        tp2_px = _r_px(entry_price, dist, proj_r, direction, digits)
        bal_opt = MultiTpOption(
            choice="balanced",
            label_en="Balanced — Official v5.06 (Pure EOD Runner)",
            label_ar="متوازن — خطة v5.06 الرسمية (صفقة ممتدة لنهاية اليوم)",
            recommended_official=True,
            tp1_price=tp1_px,
            tp1_r=part_tp1_r,
            tp2_price=tp2_px,
            tp2_r=proj_r,
            partial_close_pct=0.0,
            move_to_be_at_r=None,
            trail_offset_r=None,
            exit_by_ny=flat_str,
            summary_en=(
                f"Official v5.06 EOD runner: no premature cap, checkpoint at {tp1_px:.{digits}f} "
                f"(+{part_tp1_r:.2f}R), volatility projection "
                f"{tp2_px:.{digits}f} (+{proj_r:.2f}R), "
                f"flatten at {flat_str}."
            ),
            summary_ar=(
                f"صفقة v5.06 ممتدة حتى {flat_str} بدون سقف مبكر (محطة متابعة {tp1_px:.{digits}f} "
                f"ومتوقع التقلب {tp2_px:.{digits}f} بمعدل +{proj_r:.2f}R)."
            ),
        )

    # 3) Runner — maximum trend-tail capture (optional 20% lock at 1.5R + wide 1.25R trail -> EOD)
    run_tp1_r = 1.50
    run_tp2_r = 3.00
    if datr and datr > 0:
        run_tp2_r = round(max(2.50, min(4.00, (datr * 1.50) / dist)), 2)
    run_tp1_px = _r_px(entry_price, dist, run_tp1_r, direction, digits)
    run_tp2_px = _r_px(entry_price, dist, run_tp2_r, direction, digits)
    run_opt = MultiTpOption(
        choice="runner",
        label_en="Runner (Trend Tail Capture to EOD)",
        label_ar="طويل النفس (صيد الاتجاه حتى نهاية الجلسة)",
        recommended_official=False,
        tp1_price=run_tp1_px,
        tp1_r=run_tp1_r,
        tp2_price=run_tp2_px,
        tp2_r=run_tp2_r,
        partial_close_pct=20.0,
        move_to_be_at_r=1.50,
        trail_offset_r=1.25,
        exit_by_ny=flat_str,
        summary_en=(
            f"Take 20% at {run_tp1_px:.{digits}f} (+1.50R), move stop to BE, trail remaining 80% "
            f"by 1.25R toward {run_tp2_px:.{digits}f} (+{run_tp2_r:.2f}R) until {flat_str}."
        ),
        summary_ar=(
            f"جني 20% عند {run_tp1_px:.{digits}f} (+1.50R) ونقل الوقف للتعادل وتتبع 80% بمسافة "
            f"1.25R نحو {run_tp2_px:.{digits}f} (+{run_tp2_r:.2f}R) حتى {flat_str}."
        ),
    )

    return MultiTpPlan(
        symbol=canon,
        direction=direction,
        entry_price=round(entry_price, digits),
        sl_price=round(sl_price, digits),
        sl_dist=round(dist, digits),
        official_choice="balanced",
        options={
            "conservative": cons_opt,
            "balanced": bal_opt,
            "runner": run_opt,
        },
    )


def recommend_tp_choice_for_style(style: str, tp_preference: TpChoice) -> TpChoice:
    """Resolve personal TP recommendation respecting user preference & style."""
    if tp_preference in ("conservative", "balanced", "runner"):
        return tp_preference
    if style == "scalp":
        return "conservative"
    if style == "selective_trend":
        return "runner"
    return "balanced"
