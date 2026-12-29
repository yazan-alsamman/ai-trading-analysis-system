"""Live Opportunity Radar (Near-Misses) & What-If Price-Close Simulator for APEX Core.

Powers both the Trader Radar UI and the interactive Opportunity Chat:
1. ``build_radar_snapshot()`` runs on the VPS every 5 minutes (lightweight ~10 KB JSON) to
   publish active market gates (VG28, CHOP, iScore, Live Spread, DD Shield, News) + the
   nearest structural trigger levels (PDH/PDL, Asia H/L, Round $50/$100, 5d/10d/20d Turtles,
   H1 Keltner, VWAP) + a precomputed What-If grid above/below price.
2. ``simulate_what_if()`` answers instant stateless questions on the server ("What if Gold
   closes at $3660 right now?") using the latest ``RadarSnapshot`` + optional user profile
   to compute which pillars would trigger, expected SL/Multi-TP, and personal Fit Score + lot!
"""

from __future__ import annotations

import math
from typing import Any

from app.apex_core.config import ALL_PILLARS, SYMBOL_SPECS, canonical_symbol
from app.apex_core.features import CrossAssetSnapshot, IncrementalAssetState, NyClock
from app.apex_core.multi_tp import build_multi_tp_plan
from app.apex_core.risk_fit import compute_risk_fit
from app.apex_core.schemas import (
    Direction,
    NearMissItem,
    RadarSnapshot,
    SetupSizingInput,
    WhatIfRequest,
    WhatIfResponse,
    WhatIfScenario,
)


def _pct_ready(dist_atr: float) -> int:
    # 0.0 ATR away => 99% ready; 2.5 ATR away => 10% ready
    val = int(round(max(5.0, min(99.0, 100.0 - dist_atr * 38.0))))
    return val


def _extract_level_candidates(
    *,
    symbol: str,
    close_px: float,
    h1_atr: float,
    vwap: float,
    pdh: float | None,
    pdl: float | None,
    asia_high: float | None,
    asia_low: float | None,
    d5_high: float | None,
    d5_low: float | None,
    d10_high: float | None,
    d10_low: float | None,
    d20_high: float | None,
    d20_low: float | None,
    vg28_active: bool,
    chop_pass: bool,
) -> list[NearMissItem]:
    """Compute ordered near-miss trigger levels for GOLD (or companion assets)."""
    canon = canonical_symbol(symbol)
    digits = SYMBOL_SPECS.get(canon, SYMBOL_SPECS["XAUUSD"]).digits
    atr = max(h1_atr, 1e-6)
    items: list[NearMissItem] = []

    def add_item(
        pillar: str,
        direction: Direction,
        level: float | None,
        cond_en: str,
        cond_ar: str,
        req_vg28: bool = False,
        req_chop: bool = False,
    ) -> None:
        if level is None or not math.isfinite(level):
            return
        dist = (level - close_px) if direction == "buy" else (close_px - level)
        if dist < -0.15 * atr:
            return
        dist_pos = max(0.0, dist)
        dist_atr = dist_pos / atr
        if dist_atr > 3.5:
            return
        blocking: str | None = None
        if req_vg28 and not vg28_active:
            blocking = "VG28"
        elif req_chop and not chop_pass:
            blocking = "CHOP"
        items.append(
            NearMissItem(
                pillar=pillar,
                symbol=canon,
                direction=direction,
                trigger_level=round(level, digits),
                current_price=round(close_px, digits),
                distance_usd=round(dist_pos, digits),
                distance_atr=round(dist_atr, 2),
                pct_ready=_pct_ready(dist_atr),
                condition_en=cond_en,
                condition_ar=cond_ar,
                gates_ok=blocking is None,
                blocking_gate=blocking,
            )
        )

    if canon == "XAUUSD":
        r50_up = math.floor(close_px / 50.0) * 50.0 + 50.0
        r50_dn = math.ceil(close_px / 50.0) * 50.0 - 50.0
        r100_up = math.floor(close_px / 100.0) * 100.0 + 100.0
        r100_dn = math.ceil(close_px / 100.0) * 100.0 - 100.0

        add_item(
            "P03_Round50_AI",
            "buy",
            r50_up,
            f"M1 high/close crosses ${r50_up:.2f} + AI score >= 45%",
            f"اختراق مستوى ${r50_up:.2f} النفسي مع درجة ذكاء >= 45%",
        )
        add_item(
            "P03_Round50_AI",
            "sell",
            r50_dn,
            f"M1 low/close breaks below ${r50_dn:.2f} + AI score >= 45%",
            f"كسر مستوى ${r50_dn:.2f} النفسي مع درجة ذكاء >= 45%",
        )
        add_item(
            "P10_Round100_AI",
            "buy",
            r100_up,
            f"M1 close crosses ${r100_up:.2f} + 3-Head Consensus >= 60% + CHOP",
            f"إغلاق فوق مستوى الخيارات ${r100_up:.2f} مع إجماع 3 نماذج >= 60%",
            req_chop=True,
        )
        add_item(
            "P10_Round100_AI",
            "sell",
            r100_dn,
            f"M1 close breaks below ${r100_dn:.2f} + 3-Head Consensus >= 60% + CHOP",
            f"إغلاق تحت مستوى الخيارات ${r100_dn:.2f} مع إجماع 3 نماذج >= 60%",
            req_chop=True,
        )
        add_item(
            "P05_StructLvl",
            "buy",
            pdh,
            f"M1 close breaks above PDH (${pdh:.2f}) + Dual-AI >= 80%" if pdh else "",
            f"إغلاق فوق قمة اليوم السابق (${pdh:.2f}) مع ذكاء مزدوج >= 80%" if pdh else "",
        )
        add_item(
            "P05_StructLvl",
            "sell",
            pdl,
            f"M1 close breaks below PDL (${pdl:.2f}) + Dual-AI >= 80%" if pdl else "",
            f"إغلاق تحت قاع اليوم السابق (${pdl:.2f}) مع ذكاء مزدوج >= 80%" if pdl else "",
        )
        add_item(
            "P11_NarrowAsia_AI",
            "buy",
            (asia_high + 0.08 * atr) if asia_high else None,
            "London/NY close breaks above Asia High + 44f AI >= 75% + VG28",
            "اختراق قمة آسيا في لندن/نيويورك مع ذكاء 44 ميزة >= 75% وبوابة VG28",
            req_vg28=True,
        )
        add_item(
            "P11_NarrowAsia_AI",
            "sell",
            (asia_low - 0.08 * atr) if asia_low else None,
            "London/NY close breaks below Asia Low + 44f AI >= 75% + VG28",
            "كسر قاع آسيا في لندن/نيويورك مع ذكاء 44 ميزة >= 75% وبوابة VG28",
            req_vg28=True,
        )
        add_item(
            "P16_Turtle5d_AI",
            "buy",
            d5_high,
            "Breakout above 5-day high + 44f Huber AI >= 65% + CHOP",
            "اختراق قمة 5 أيام مع نموذج 44 ميزة >= 65% وفلتر التذبذب",
            req_chop=True,
        )
        add_item(
            "P16_Turtle5d_AI",
            "sell",
            d5_low,
            "Breakdown below 5-day low + 44f Huber AI >= 65% + CHOP",
            "كسر قاع 5 أيام مع نموذج 44 ميزة >= 65% وفلتر التذبذب",
            req_chop=True,
        )
        add_item(
            "P06_Ext10d_Trail",
            "buy",
            d10_high,
            "Pure-rule breakout above 10-day NY high",
            "اختراق نقي لقمة 10 أيام بدون شروط ML إضافية",
        )
        add_item(
            "P06_Ext10d_Trail",
            "sell",
            d10_low,
            "Pure-rule breakdown below 10-day NY low",
            "كسر نقي لقاع 10 أيام بدون شروط ML إضافية",
        )
        add_item(
            "P17_Turtle20d",
            "buy",
            d20_high,
            "Pure-rule Sovereign 20-day high breakout + CHOP",
            "اختراق نقي لقمة السلحفاة السيادية 20 يوماً + فلتر التذبذب",
            req_chop=True,
        )
        add_item(
            "P17_Turtle20d",
            "sell",
            d20_low,
            "Pure-rule Sovereign 20-day low breakdown + CHOP",
            "كسر نقي لقاع السلحفاة السيادية 20 يوماً + فلتر التذبذب",
            req_chop=True,
        )
        if vwap > 0:
            vw_dir: Direction = "buy" if close_px < vwap else "sell"
            add_item(
                "P15_VWAPRec_AI",
                vw_dir,
                vwap,
                f"M5 candle reclaims NY VWAP (${vwap:.2f}) in H4 trend + 44f CONS >= 70%",
                f"استعادة شمعة M5 لمستوى VWAP (${vwap:.2f}) مع اتجاه H4 وإجماع >= 70%",
                req_vg28=True,
            )
    else:
        pillar = "FX_USDJPY_NarrowAsia" if canon == "USDJPY" else f"MA_{canon}_Turtle20d"
        hi_lv = asia_high if canon == "USDJPY" else d20_high
        lo_lv = asia_low if canon == "USDJPY" else d20_low
        add_item(
            pillar,
            "buy",
            hi_lv,
            f"Close breaks above trigger level ({hi_lv:.{digits}f})" if hi_lv else "",
            f"إغلاق فوق مستوى الاختراق ({hi_lv:.{digits}f})" if hi_lv else "",
            req_chop=(canon != "USDJPY"),
        )
        add_item(
            pillar,
            "sell",
            lo_lv,
            f"Close breaks below trigger level ({lo_lv:.{digits}f})" if lo_lv else "",
            f"إغلاق تحت مستوى الكسر ({lo_lv:.{digits}f})" if lo_lv else "",
            req_chop=(canon != "USDJPY"),
        )

    items.sort(key=lambda x: (x.distance_atr, not x.gates_ok))
    return items


def build_radar_snapshot(
    *,
    state: IncrementalAssetState,
    clk: NyClock,
    cross: CrossAssetSnapshot | None = None,
    bid: float | None = None,
    ask: float | None = None,
    dd_shield_active: bool = False,
    next_news_minutes: int | None = None,
    max_near_misses: int = 8,
) -> RadarSnapshot:
    """Build lightweight live ``RadarSnapshot`` with Near-Misses + precomputed What-If grid."""
    canon = canonical_symbol(state.symbol)
    spec = SYMBOL_SPECS.get(canon, SYMBOL_SPECS["XAUUSD"])
    c = state.m1_hist[-1].close if state.m1_hist else 0.0
    sp_pts = state.m1_hist[-1].spread_pts if state.m1_hist else 20.0
    b_px = bid if bid is not None else c
    a_px = ask if ask is not None else round(c + sp_pts * spec.point, spec.digits)
    vg28 = state.pass_vg28(c)
    chop = state.pass_chop(clk.ny_mins)

    near = _extract_level_candidates(
        symbol=canon,
        close_px=c,
        h1_atr=state.h1_atr24 if state.h1_atr24 > 0 else max(state.datr * 0.18, 1.0),
        vwap=state.vwap,
        pdh=state.pdh if state.has_pd else None,
        pdl=state.pdl if state.has_pd else None,
        asia_high=state.ash if state.as_has else None,
        asia_low=state.asl if state.as_has else None,
        d5_high=state.d5_h if state.has_d5 else None,
        d5_low=state.d5_l if state.has_d5 else None,
        d10_high=state.d10_h if state.has_d10 else None,
        d10_low=state.d10_l if state.has_d10 else None,
        d20_high=state.d20_h if state.has_d20 else None,
        d20_low=state.d20_l if state.has_d20 else None,
        vg28_active=vg28,
        chop_pass=chop,
    )

    base_snap = RadarSnapshot(
        symbol=canon,
        ts_utc=clk.utc_s,
        close_price=round(c, spec.digits),
        bid=round(b_px, spec.digits),
        ask=round(a_px, spec.digits),
        spread_pts=round(sp_pts, 1),
        live_spread_20d_pts=round(state.exec_sp_20d_mean, 1),
        datr=round(state.datr, spec.digits),
        datr_bps=round((state.datr / c) * 10000.0, 1) if c > 0 else 0.0,
        h1_atr24=round(state.h1_atr24, spec.digits),
        vwap=round(state.vwap, spec.digits),
        pdh=round(state.pdh, spec.digits) if state.has_pd else None,
        pdl=round(state.pdl, spec.digits) if state.has_pd else None,
        asia_high=round(state.ash, spec.digits) if state.as_has else None,
        asia_low=round(state.asl, spec.digits) if state.as_has else None,
        d5_high=round(state.d5_h, spec.digits) if state.has_d5 else None,
        d5_low=round(state.d5_l, spec.digits) if state.has_d5 else None,
        d10_high=round(state.d10_h, spec.digits) if state.has_d10 else None,
        d10_low=round(state.d10_l, spec.digits) if state.has_d10 else None,
        d20_high=round(state.d20_h, spec.digits) if state.has_d20 else None,
        d20_low=round(state.d20_l, spec.digits) if state.has_d20 else None,
        iscore=(
            round(cross.iscore, 3) if (cross is not None and math.isfinite(cross.iscore)) else None
        ),
        morn_eff=round(state.morn_eff, 3) if math.isfinite(state.morn_eff) else None,
        vg28_active=vg28,
        chop_pass=chop,
        dd_shield_active=dd_shield_active,
        next_news_minutes=next_news_minutes,
        near_misses=near[:max_near_misses],
        what_if_grid=[],
    )

    # Precompute 4 probe points (+/-0.5 H1_ATR and +/-1.5 H1_ATR) for instant Chat lookup
    atr = max(state.h1_atr24, max(state.datr * 0.18, 1.0))
    grid: list[WhatIfScenario] = []
    for mult in (0.5, 1.5, -0.5, -1.5):
        tp = round(c + mult * atr, spec.digits)
        res = simulate_what_if(
            WhatIfRequest(symbol=canon, target_price=tp, radar=base_snap, lang="ar")
        )
        grid.append(
            WhatIfScenario(
                target_price=tp,
                direction=res.direction,
                delta_usd=res.delta_usd,
                triggered_pillars=res.triggered_pillars,
                summary_en=res.summary_en,
                summary_ar=res.summary_ar,
            )
        )
    base_snap.what_if_grid = grid
    return base_snap


def simulate_what_if(req: WhatIfRequest) -> WhatIfResponse:
    """Stateless What-If price-close simulator ("What if price closes at X right now?")."""
    canon = canonical_symbol(req.symbol)
    spec = SYMBOL_SPECS.get(canon, SYMBOL_SPECS["XAUUSD"])
    radar = req.radar
    if radar is None:
        raise ValueError("A latest RadarSnapshot must be provided for What-If simulation.")

    cur = radar.close_price
    tgt = round(req.target_price, spec.digits)
    delta = round(tgt - cur, spec.digits)
    direction: Direction = "buy" if tgt >= cur else "sell"
    atr = max(radar.h1_atr24, max(radar.datr * 0.18, 1.0))

    candidates = _extract_level_candidates(
        symbol=canon,
        close_px=cur,
        h1_atr=atr,
        vwap=radar.vwap,
        pdh=radar.pdh,
        pdl=radar.pdl,
        asia_high=radar.asia_high,
        asia_low=radar.asia_low,
        d5_high=radar.d5_high,
        d5_low=radar.d5_low,
        d10_high=radar.d10_high,
        d10_low=radar.d10_low,
        d20_high=radar.d20_high,
        d20_low=radar.d20_low,
        vg28_active=radar.vg28_active,
        chop_pass=radar.chop_pass,
    )

    triggered: list[dict[str, Any]] = []
    untriggered: list[NearMissItem] = []
    personal_preview: list[dict[str, Any]] = []

    for item in candidates:
        crossed = (
            item.direction == "buy" and direction == "buy" and tgt >= item.trigger_level
        ) or (item.direction == "sell" and direction == "sell" and tgt <= item.trigger_level)
        if crossed:
            p_spec = ALL_PILLARS.get(item.pillar)
            sl_h1 = p_spec.sl_h1_mult if p_spec else 1.25
            sl_df = p_spec.sl_datr_floor if p_spec else 0.35
            est_sl_dist = round(max(sl_h1 * atr, sl_df * max(radar.datr, 1.0)), spec.digits)
            est_sl_px = round(
                tgt - est_sl_dist if direction == "buy" else tgt + est_sl_dist, spec.digits
            )
            mtp = build_multi_tp_plan(
                symbol=canon,
                pillar=item.pillar,
                direction=direction,
                entry_price=tgt,
                sl_price=est_sl_px,
                sl_dist=est_sl_dist,
                datr=radar.datr if radar.datr > 0 else None,
            )
            entry_info = {
                "pillar": item.pillar,
                "direction": direction,
                "trigger_level": item.trigger_level,
                "estimated_entry": tgt,
                "estimated_sl": est_sl_px,
                "estimated_sl_dist": est_sl_dist,
                "gates_ok": item.gates_ok,
                "blocking_gate": item.blocking_gate,
                "requires_ai_pass": bool(p_spec and p_spec.score_kind != "rule"),
                "ai_threshold": p_spec.threshold if p_spec else 0.0,
                "multi_tp_balanced_tp1": mtp.options["balanced"].tp1_price,
                "multi_tp_balanced_tp2": mtp.options["balanced"].tp2_price,
                "condition_ar": item.condition_ar,
                "condition_en": item.condition_en,
            }
            triggered.append(entry_info)

            if req.profile is not None:
                fit = compute_risk_fit(
                    req.profile,
                    SetupSizingInput(
                        symbol=canon,
                        pillar=item.pillar,
                        direction=direction,
                        entry_price=tgt,
                        sl_price=est_sl_px,
                        sl_dist=est_sl_dist,
                        dd_shield_active=radar.dd_shield_active,
                    ),
                )
                personal_preview.append(
                    {
                        "pillar": item.pillar,
                        "fit_score": fit.fit_score,
                        "fit_grade": fit.fit_grade,
                        "recommended_lots": fit.recommended_lots,
                        "effective_risk_usd": fit.effective_risk_usd,
                        "effective_risk_pct": fit.effective_risk_pct,
                        "warnings_ar": fit.warnings_ar,
                        "warnings_en": fit.warnings_en,
                    }
                )
        else:
            untriggered.append(item)

    if triggered:
        names = ", ".join(t["pillar"] for t in triggered)
        summary_ar = (
            f"إذا أغلق {canon} عند {tgt:.{spec.digits}f} ({delta:+.{spec.digits}f} عن السعر الحالي "
            f"{cur:.{spec.digits}f})، فسيتم تفعيل {len(triggered)} ركيزة محتملة: {names}."
        )
        summary_en = (
            f"If {canon} closes at {tgt:.{spec.digits}f} "
            f"({delta:+.{spec.digits}f} from {cur:.{spec.digits}f}), "
            f"{len(triggered)} candidate pillar(s) would trigger: {names}."
        )
    else:
        nxt = untriggered[0] if untriggered else None
        if nxt:
            summary_ar = (
                f"الإغلاق عند {tgt:.{spec.digits}f} لا يفعّل أي ركيزة بعد؛ أقرب مستوى هو "
                f"{nxt.pillar} عند {nxt.trigger_level:.{spec.digits}f} "
                f"(المتبقي {nxt.distance_usd:.{spec.digits}f})."
            )
            summary_en = (
                f"Closing at {tgt:.{spec.digits}f} does not trigger any pillar yet; "
                f"nearest level is {nxt.pillar} at {nxt.trigger_level:.{spec.digits}f} "
                f"({nxt.distance_usd:.{spec.digits}f} away)."
            )
        else:
            summary_ar = f"لا توجد مستويات اختراق قريبة حول السعر {tgt:.{spec.digits}f} حالياً."
            summary_en = (
                f"No nearby breakout trigger levels around {tgt:.{spec.digits}f} currently."
            )

    return WhatIfResponse(
        symbol=canon,
        current_price=cur,
        target_price=tgt,
        delta_usd=delta,
        direction=direction,
        triggered_pillars=triggered,
        nearest_untriggered=untriggered[:5],
        personal_preview=personal_preview,
        summary_ar=summary_ar,
        summary_en=summary_en,
    )
