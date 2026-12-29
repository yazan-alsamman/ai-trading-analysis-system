"""Trader DNA Risk Engine, Smart Lot Optimizer, $1K Auto-Graduation, and Fit Score (0-100).

Faithfully reproduces the live v5.06 portfolio governor sizing laws:
- AI Conviction sizing (0.70x / 1.00x / 1.30x)
- 17P RP25-TW causal frequency-parity weights + dynamic Self-Learning pillar health weight
- Soft-SL Taper (full 1.0x up to 0.95% price; 0.65x in (0.95%..1.60%]; catastrophe cap > 1.60%)
- Rolling 60d Closed-Balance DD Shield (0.70x)
- SoftDecay cluster weights (1.00 / 0.80 / 0.55 / 0.35)
- Free Margin 25% equity cushion guard
- Full ``$1K`` Micro-Account Auto-Graduation (``$3,500 -> $15,000``) with explicit warnings
  whenever min-lot ``0.01`` forces single-trade risk above safe thresholds.
"""

from __future__ import annotations

import math

from app.apex_core.config import (
    ALL_PILLARS,
    SYMBOL_SPECS,
    V506_1K_DEFAULTS,
    V506_LIVE_DEFAULTS,
    canonical_symbol,
)
from app.apex_core.multi_tp import recommend_tp_choice_for_style
from app.apex_core.schemas import (
    FitGrade,
    RiskFitResult,
    SetupSizingInput,
    TraderProfileInput,
)


def _floor_step(value: float, step: float) -> float:
    if step <= 0:
        return value
    digits = max(0, round(-math.log10(step)))
    return round(math.floor(value / step + 1e-12) * step, digits)


def _micro_graduation_ratio(account_size: float) -> float:
    start = V506_1K_DEFAULTS["micro_grad_start_eq"]
    full = V506_1K_DEFAULTS["micro_grad_full_eq"]
    if account_size <= start:
        return 0.0
    if account_size >= full:
        return 1.0
    return (account_size - start) / (full - start)


def compute_risk_fit(profile: TraderProfileInput, setup: SetupSizingInput) -> RiskFitResult:
    """Compute personal optimal lot size, dollar risk, $1K micro warnings, and Fit Score (0-100)."""
    canon = canonical_symbol(setup.symbol)
    sym_spec = SYMBOL_SPECS.get(canon, SYMBOL_SPECS["XAUUSD"])
    p_spec = ALL_PILLARS.get(setup.pillar)

    sl_dist = (
        abs(setup.sl_dist)
        if setup.sl_dist is not None and setup.sl_dist > 0
        else abs(setup.entry_price - setup.sl_price)
    )
    if sl_dist <= 0:
        sl_dist = max(setup.entry_price * 0.005, sym_spec.point * 10)

    sl_pct_price = (sl_dist / setup.entry_price) * 100.0
    is_micro = profile.account_size < V506_1K_DEFAULTS["micro_grad_start_eq"]
    grad_ratio = _micro_graduation_ratio(profile.account_size)

    # Risk multiplier stack (exact mirror of GOLD_APEX_v5_06_LIVE_EA.mq5)
    wt = float(setup.conviction_mult)
    if p_spec is not None:
        wt *= p_spec.rp25_weight_2026
    wt *= max(0.0, float(setup.pillar_health_weight))
    if setup.dd_shield_active:
        wt *= V506_LIVE_DEFAULTS["soft_dd_mult"]

    cluster_weights = V506_LIVE_DEFAULTS["cluster_weights"]
    cluster_blocked = setup.cluster_rank >= len(cluster_weights)
    if not cluster_blocked:
        wt *= cluster_weights[setup.cluster_rank]

    # Soft-SL Taper (v5.04/v5.06 verified winner: 0.95% -> 1.60% @ 0.65x)
    taper_start = V506_LIVE_DEFAULTS["sl_taper_start_pct"]
    taper_mult = V506_LIVE_DEFAULTS["sl_taper_mult"]
    sl_taper_applied = sl_pct_price > taper_start
    if sl_taper_applied:
        wt *= taper_mult

    # Dollar risk per 1.00 lot for a full SL move
    usd_per_lot_sl = (sl_dist / sym_spec.point) * sym_spec.usd_per_point_per_lot
    target_risk_usd = profile.account_size * (profile.risk_pct / 100.0) * wt

    raw_lots = target_risk_usd / max(usd_per_lot_sl, 1e-9)
    lots = _floor_step(raw_lots, sym_spec.lot_step)
    lots = min(lots, sym_spec.max_lot)

    # If account is too small to hit target risk cleanly, compute min-lot floor exposure!
    min_lot_forced = False
    if lots < sym_spec.min_lot and wt > 0:
        lots = sym_spec.min_lot
        min_lot_forced = True

    eff_risk_usd = lots * usd_per_lot_sl
    eff_risk_pct = (eff_risk_usd / profile.account_size) * 100.0

    # Margin check with 25% free-margin equity cushion
    notional_usd = lots * sym_spec.contract_size * setup.entry_price
    margin_req = notional_usd / max(float(profile.leverage), 1.0)
    free_margin = (
        profile.free_margin if profile.free_margin is not None else profile.account_size * 0.90
    )
    margin_ok = (free_margin - margin_req) >= (
        V506_LIVE_DEFAULTS["margin_cushion_frac"] * profile.account_size
    )

    warnings_ar: list[str] = []
    warnings_en: list[str] = []
    reasons_ar: list[str] = []
    reasons_en: list[str] = []

    score = 100
    hard_skip = False

    # 1. Hard catastrophe SL check & user max SL tolerance
    if sl_pct_price > profile.max_sl_pct_accept:
        score -= 40
        hard_skip = True
        warnings_ar.append(
            f"عرض الستوب ({sl_pct_price:.2f}% من السعر) يتجاوز حدك "
            f"المقبول ({profile.max_sl_pct_accept:.2f}%)."
        )
        warnings_en.append(
            f"Stop width ({sl_pct_price:.2f}% of price) exceeds your max tolerance "
            f"({profile.max_sl_pct_accept:.2f}%)."
        )
    elif sl_taper_applied:
        score -= 10
        reasons_ar.append(
            f"ستوب واسع ({sl_pct_price:.2f}%) — تم تفعيل تخفيف الحجم التلقائي "
            f"Soft-SL Taper إلى {taper_mult:.2f}x."
        )
        reasons_en.append(
            f"Wide stop ({sl_pct_price:.2f}%) — Soft-SL Taper scaled risk "
            f"to {taper_mult:.2f}x."
        )

    # 2. $1K Micro-Account Guard (v5.06 1K Edition: $70 SL cap & 7.5% risk ceiling)
    if is_micro:
        micro_max_sl = V506_1K_DEFAULTS["micro_max_sl_usd"]
        micro_max_risk = V506_1K_DEFAULTS["micro_max_single_risk_pct"]
        if canon == "XAUUSD" and sl_dist > micro_max_sl:
            score -= 35
            hard_skip = True
            warnings_ar.append(
                f"تحذير حساب صغير (< $3,500): مسافة الستوب (${sl_dist:.2f}) "
                f"تتجاوز سقف الـ 1K (${micro_max_sl:.0f}) — يُنصح بتخطي الصفقة."
            )
            warnings_en.append(
                f"Micro-account guard (< $3,500): stop distance (${sl_dist:.2f}) exceeds $1K cap "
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
                f"Micro-account warning: min lot ({sym_spec.min_lot:.2f}) "
                f"risks ${eff_risk_usd:.2f} "
                f"({eff_risk_pct:.2f}% of balance), above the {micro_max_risk:.1f}% safety ceiling."
            )
        elif min_lot_forced and eff_risk_pct > profile.risk_pct * 2.2:
            score -= 18
            warnings_ar.append(
                f"ملاحظة حساب صغير: أقل لوت ({sym_spec.min_lot:.2f}) يرفع المخاطرة الفعلية إلى "
                f"${eff_risk_usd:.2f} ({eff_risk_pct:.2f}% مقابل هدفك {profile.risk_pct:.2f}%)."
            )
            warnings_en.append(
                f"Micro-account note: min lot ({sym_spec.min_lot:.2f}) raises actual risk to "
                f"${eff_risk_usd:.2f} ({eff_risk_pct:.2f}% vs your {profile.risk_pct:.2f}% target)."
            )
        else:
            reasons_ar.append(
                f"ملائم لوضع الحساب الصغير ($1K Auto-Grad): اللوت {lots:.2f} "
                f"بمخاطرة ${eff_risk_usd:.2f} ({eff_risk_pct:.2f}%)."
            )
            reasons_en.append(
                f"Micro-account safe ($1K Auto-Grad): {lots:.2f} lot risking "
                f"${eff_risk_usd:.2f} ({eff_risk_pct:.2f}%)."
            )

    # 3. Daily loss limit & Net Directional Exposure check
    if profile.day_realized_loss_pct >= profile.daily_loss_limit_pct:
        score = min(score, 15)
        hard_skip = True
        warnings_ar.append(
            f"تم بلوغ حد الخسارة اليومية ({profile.day_realized_loss_pct:.2f}% / "
            f"{profile.daily_loss_limit_pct:.2f}%) — التداول متوقف لليوم."
        )
        warnings_en.append(
            f"Daily loss cap reached ({profile.day_realized_loss_pct:.2f}% / "
            f"{profile.daily_loss_limit_pct:.2f}%) — halted for today."
        )

    sign = 1.0 if setup.direction == "buy" else -1.0
    projected_net_dir = abs(profile.open_net_dir_risk_pct + sign * eff_risk_pct)
    if projected_net_dir > profile.max_net_dir_risk_pct:
        score -= 30
        hard_skip = True
        warnings_ar.append(
            f"التعرّض الاتجاهي الصافي سيصل إلى {projected_net_dir:.2f}% "
            f"متجاوزاً سقفك ({profile.max_net_dir_risk_pct:.2f}%)."
        )
        warnings_en.append(
            f"Projected net directional exposure ({projected_net_dir:.2f}%) exceeds your cap "
            f"({profile.max_net_dir_risk_pct:.2f}%)."
        )

    # 4. Margin 25% cushion
    if not margin_ok:
        score -= 35
        hard_skip = True
        warnings_ar.append(
            f"الهامش الحر غير كافٍ مع وسادة أمان 25% (الهامش المطلوب ${margin_req:.2f})."
        )
        warnings_en.append(
            f"Insufficient free margin for 25% safety cushion (required margin ${margin_req:.2f})."
        )

    # 5. Pillar health, cluster saturation & style alignment
    if setup.pillar_health_weight <= 0.0:
        score = min(score, 20)
        hard_skip = True
        warnings_ar.append("الركيزة حالياً في وضع المراقبة Shadow من مراقب الصحة.")
        warnings_en.append("This pillar is currently in Shadow mode under the health monitor.")
    elif setup.pillar_health_weight < 0.85:
        score -= 10
        warnings_ar.append(
            f"تم تخفيف وزن الركيزة تلقائياً إلى {setup.pillar_health_weight:.2f}x "
            "بسبب تذبذب أدائها الحديث."
        )
        warnings_en.append(
            f"Pillar weight temporarily dampened to {setup.pillar_health_weight:.2f}x "
            "by health monitor."
        )

    if cluster_blocked:
        score -= 25
        hard_skip = True
        warnings_ar.append("تكدّس إشارات في نفس الاتجاه خلال 15 دقيقة (الحد الأقصى 4 إشارات).")
        warnings_en.append("Same-side signal cluster cap (4 in 15m) reached.")

    if p_spec is not None:
        if p_spec.style_tag == profile.style:
            reasons_ar.append(f"أسلوب الركيزة ({p_spec.title_ar}) يطابق تفضيلك تماماً.")
            reasons_en.append(f"Pillar style ({p_spec.title_en}) matches your profile directly.")
        elif (profile.style == "scalp" and p_spec.style_tag == "selective_trend") or (
            profile.style == "selective_trend" and p_spec.style_tag == "scalp"
        ):
            score -= 12
            reasons_ar.append(
                "أسلوب الركيزة يختلف عن تفضيلك؛ يُنصح باختيار خطة الأهداف الملائمة لك."
            )
            reasons_en.append(
                "Pillar horizon differs from your preferred style; adjust Multi-TP accordingly."
            )

    if setup.conviction_mult >= 1.25:
        reasons_ar.append("درجة ثقة الذكاء الاصطناعي في الشريحة العليا (1.30x).")
        reasons_en.append("AI conviction sits in the top tier (1.30x sizing boost).")
    elif setup.conviction_mult <= 0.75:
        score -= 6
        reasons_ar.append("درجة ثقة متوسطة/حذرة — تم تقليص الحجم تلقائياً.")
        reasons_en.append("Moderate conviction tier — size automatically moderated.")

    if setup.dd_shield_active:
        score -= 8
        reasons_ar.append("درع التراجع (Roll60d DD Shield) مفعّل ويخفّض المخاطرة تلقائياً إلى 0.70x.")
        reasons_en.append("Rolling 60d DD Shield active — sizing scaled to 0.70x.")

    # Risk tolerance adjustment
    if profile.risk_tolerance == "low" and eff_risk_pct > max(profile.risk_pct * 1.4, 0.75):
        score -= 12
    elif profile.risk_tolerance == "high" and not hard_skip:
        score = min(100, score + 4)

    score = max(0, min(100, int(round(score))))
    if hard_skip or score < 45:
        grade: FitGrade = "skip"
        recommended_lots = 0.0 if hard_skip else lots
    elif score < 68:
        grade = "caution"
        recommended_lots = lots
    elif score < 85:
        grade = "good"
        recommended_lots = lots
    else:
        grade = "excellent"
        recommended_lots = lots

    rec_tp = recommend_tp_choice_for_style(profile.style, profile.tp_preference)

    return RiskFitResult(
        fit_score=score,
        fit_grade=grade,
        recommended_lots=round(recommended_lots, 2),
        effective_risk_usd=round(eff_risk_usd, 2),
        effective_risk_pct=round(eff_risk_pct, 2),
        sl_dist=round(sl_dist, sym_spec.digits),
        sl_pct_price=round(sl_pct_price, 3),
        is_micro_account=is_micro,
        micro_graduation_pct=round(grad_ratio * 100.0, 1),
        sl_taper_applied=sl_taper_applied,
        sl_taper_mult=taper_mult if sl_taper_applied else 1.0,
        margin_required_usd=round(margin_req, 2),
        margin_ok=margin_ok,
        recommended_tp_choice=rec_tp,
        warnings_ar=warnings_ar,
        warnings_en=warnings_en,
        reasons_ar=reasons_ar,
        reasons_en=reasons_en,
    )
