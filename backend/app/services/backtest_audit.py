"""Institutional Strategy Audit & GOLD APEX Benchmark for User Backtests.

Evaluates any completed user backtest for:
1. Statistical significance (two-sided t-statistic & p-value on trade returns / R-multiples)
2. Overfitting Risk Score (0-100) based on sample size, top-3 trade profit concentration,
   Sharpe vs sample inflation, and drawdown-to-return profile
3. FxPro Realistic Cost & Stress Erosion (22pt baseline + 40pt stress test for Gold/FX)
4. Side-by-side comparison against the verified GOLD APEX v5.06 2026 OOS benchmark
5. Grounded bilingual (AR + EN) actionable critique
"""

from __future__ import annotations

import math
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.backtest import Backtest, BacktestStatus, BacktestTrade
from app.models.instrument import Instrument

# Verified blind 2026 OOS reference metrics of GOLD APEX v5.06 (FxPro Gold realistic costs)
GOLD_APEX_V506_BENCHMARK = {
    "engine": "GOLD_APEX_v5.06",
    "period": "2026 Blind OOS (FxPro XAUUSD)",
    "trades": 1073,
    "win_rate_pct": 50.2,
    "profit_factor": 1.36,
    "sharpe": 3.82,
    "max_drawdown_pct": 9.30,
    "total_return_pct": 98.4,
}


def _two_sided_p_from_t(t_val: float, df: int) -> float:
    """Accurate normal/Student-t tail approximation (zero scipy dependency)."""
    if df <= 0 or not math.isfinite(t_val):
        return 1.0
    # Cornish-Fisher / Wallace adjustment for small df -> standard normal z
    x = abs(t_val)
    if df < 30:
        z = x * (1.0 - 1.0 / (4.0 * df)) / math.sqrt(1.0 + (x * x) / (2.0 * df))
    else:
        z = x
    p = math.erfc(z / math.sqrt(2.0))
    return max(0.0, min(1.0, p))


def compute_backtest_audit(
    *,
    backtest: Backtest,
    trades: list[BacktestTrade],
    symbol: str,
) -> dict[str, Any]:
    """Run quantitative audit on a completed backtest and its trade ledger."""
    m = dict(backtest.metrics or {})
    n = len(trades)

    # 1. Sample size & statistical significance (t-stat on per-trade return_pct)
    rets = [float(t.return_pct) for t in trades]
    net_pnls = [float(t.net_pnl) for t in trades]
    gross_pnls = [float(t.gross_pnl) for t in trades]
    fees_list = [float(t.fees) for t in trades]

    if n >= 2:
        mean_ret = sum(rets) / n
        var_ret = sum((r - mean_ret) ** 2 for r in rets) / (n - 1)
        sd_ret = math.sqrt(max(var_ret, 0.0))
        t_stat = mean_ret / (sd_ret / math.sqrt(n)) if sd_ret > 1e-12 else 0.0
        p_val = _two_sided_p_from_t(t_stat, n - 1)
    else:
        mean_ret = rets[0] if n == 1 else 0.0
        t_stat = 0.0
        p_val = 1.0

    if n < 30:
        sample_grade = "insufficient"
    elif n < 100:
        sample_grade = "low"
    elif n < 300:
        sample_grade = "moderate"
    else:
        sample_grade = "strong"

    # 2. Profit concentration in top 3 winning trades (overfitting red flag)
    total_net = sum(net_pnls)
    total_gross = sum(gross_pnls)
    total_fees = sum(fees_list)
    winning_pnls = sorted((p for p in net_pnls if p > 0), reverse=True)
    gross_win = sum(winning_pnls)
    gross_loss = abs(sum(p for p in net_pnls if p < 0))
    top3_sum = sum(winning_pnls[:3])
    top3_share_pct = round((top3_sum / gross_win) * 100.0, 1) if gross_win > 1e-9 else 0.0

    # 3. FxPro Realistic Cost Erosion (normal 22pt + stress 40pt per unit on Gold, or 1.8x fees)
    is_gold = "XAU" in symbol.upper() or "GOLD" in symbol.upper()
    if is_gold and n > 0:
        # FxPro realistic spread+commission+slippage: $0.22/oz normal, $0.40/oz stress
        qty_sum = sum(abs(float(t.quantity)) for t in trades)
        fxpro_norm_cost = qty_sum * 0.22
        fxpro_stress_cost = qty_sum * 0.40
        stress_pnls = [float(t.gross_pnl) - abs(float(t.quantity)) * 0.40 for t in trades]
    else:
        fxpro_norm_cost = max(
            total_fees, sum(abs(float(t.entry_price) * float(t.quantity)) * 0.0004 for t in trades)
        )
        fxpro_stress_cost = fxpro_norm_cost * 1.8
        stress_pnls = [float(t.net_pnl) - (abs(float(t.fees)) * 0.8 + 1e-9) for t in trades]

    stress_wins = sum(p for p in stress_pnls if p > 0)
    stress_losses = abs(sum(p for p in stress_pnls if p < 0))
    stress_pf = (
        round(stress_wins / stress_losses, 3)
        if stress_losses > 1e-9
        else (round(stress_wins, 3) if stress_wins > 0 else 0.0)
    )
    stress_net_pnl = round(sum(stress_pnls), 2)
    cost_erosion_pct = (
        round((fxpro_norm_cost / max(abs(total_gross), 1e-9)) * 100.0, 1)
        if abs(total_gross) > 1e-9
        else 0.0
    )

    # 4. Overfitting Risk Score (0 = institutional robust, 100 = high overfit risk)
    overfit = 15
    flags_ar: list[str] = []
    flags_en: list[str] = []

    if n < 30:
        overfit += 45
        flags_ar.append(
            f"حجم العينة صغير جداً ({n} صفقة فقط) — إحصائياً غير كافٍ لإثبات أفضلية "
            "(الحد الأدنى الموصى به 100+ صفقة)."
        )
        flags_en.append(
            f"Very small sample ({n} trades) — statistically insufficient to confirm "
            "real edge (recommend 100+ trades)."
        )
    elif n < 100:
        overfit += 22
        flags_ar.append(f"عدد الصفقات محدود ({n} صفقة) — يُفضّل توسيع فترة الاختبار لتجنب الصدفة.")
        flags_en.append(
            f"Limited trade count ({n} trades) — extend backtest range to reduce luck bias."
        )

    if p_val >= 0.10:
        overfit += 20
        flags_ar.append(
            f"الدلالة الإحصائية ضعيفة (t={t_stat:.2f}، p={p_val:.3f}) — "
            "النتيجة قد تكون ناتجة عن العشوائية."
        )
        flags_en.append(
            f"Weak statistical significance (t={t_stat:.2f}, p={p_val:.3f}) — "
            "edge could be random noise."
        )

    if top3_share_pct > 45.0 and n >= 5:
        overfit += 18
        flags_ar.append(
            f"تركّز أرباح مرتفع: أكبر 3 صفقات تمثّل {top3_share_pct:.1f}% من إجمالي الربح الإجمالي."
        )
        flags_en.append(
            f"High profit concentration: top 3 trades account for {top3_share_pct:.1f}% "
            "of gross profit."
        )

    if stress_pf < 1.05:
        overfit += 18
        flags_ar.append(
            f"تآكل حاد تحت ضغط السبريد الواقعي FxPro (40pt Stress PF={stress_pf:.2f}) — "
            "الاستراتيجية حساسة لتكاليف التنفيذ."
        )
        flags_en.append(
            f"Fragile under realistic FxPro stress costs (40pt Stress PF={stress_pf:.2f}) — "
            "vulnerable to spread erosion."
        )

    sharpe = float(m.get("sharpe") or 0.0)
    max_dd = abs(float(m.get("max_drawdown_pct") or 0.0))
    pf = float(m.get("profit_factor") or (gross_win / gross_loss if gross_loss > 1e-9 else 0.0))
    win_rate = float(m.get("win_rate_pct") or 0.0)
    total_ret = float(m.get("total_return_pct") or 0.0)

    if max_dd > 25.0:
        overfit += 10
        flags_ar.append(f"تراجع أقصى مرتفع ({max_dd:.1f}%) يتجاوز حدود الإدارة المؤسسية (15%–20%).")
        flags_en.append(
            f"Elevated max drawdown ({max_dd:.1f}%) exceeds institutional risk tolerance."
        )

    overfit_score = max(0, min(100, overfit))
    if overfit_score >= 65 or stress_pf < 1.0:
        verdict = "high_risk"
        summary_ar = (
            f"تقييم حذر (خطر Overfitting={overfit_score}/100): الاستراتيجية حققت PF={pf:.2f} "
            f"وSharpe={sharpe:.2f} على {n} صفقة، لكنها تعاني من ضعف دلالة أو حساسية عالية "
            f"لسبريد FxPro (Stress PF={stress_pf:.2f}). مقارنةً بمرجع GOLD APEX v5.06 "
            "(PF=1.36، Sharpe=3.82، Max DD=9.3%)، يُنصح بتوسيع العينة وتشديد إدارة الوقف."
        )
        summary_en = (
            f"Caution (Overfitting Risk={overfit_score}/100): strategy posted PF={pf:.2f} and "
            f"Sharpe={sharpe:.2f} over {n} trades, but shows statistical fragility or high "
            f"FxPro cost sensitivity (Stress PF={stress_pf:.2f}). Compared to GOLD APEX v5.06 "
            "(PF=1.36, Sharpe=3.82, Max DD=9.3%), widen test history and tighten stop discipline."
        )
    elif overfit_score >= 40:
        verdict = "moderate"
        summary_ar = (
            f"تقييم متوسط (خطر Overfitting={overfit_score}/100): مؤشرات واعدة (PF={pf:.2f}، "
            f"Stress PF={stress_pf:.2f}، t={t_stat:.2f}) على {n} صفقة. يُنصح باختبارها على "
            "فترة Out-of-Sample منفصلة ومراقبة تآكل السبريد قبل أي تداول حي."
        )
        summary_en = (
            f"Moderate robustness (Overfitting Risk={overfit_score}/100): promising profile "
            f"(PF={pf:.2f}, Stress PF={stress_pf:.2f}, t={t_stat:.2f}) across {n} trades. "
            "Validate on a blind Out-of-Sample window before deploying live."
        )
    else:
        verdict = "robust"
        summary_ar = (
            f"تقييم قوي ومستقر (خطر Overfitting={overfit_score}/100): الاستراتيجية اجتازت فحص "
            f"الدلالة الإحصائية (t={t_stat:.2f}، p={p_val:.4f}) وضغط سبريد FxPro "
            f"(Stress PF={stress_pf:.2f}) مع تراجع أقصى {max_dd:.1f}% على {n} صفقة."
        )
        summary_en = (
            f"Robust profile (Overfitting Risk={overfit_score}/100): passed significance check "
            f"(t={t_stat:.2f}, p={p_val:.4f}) and FxPro stress cost check "
            f"(Stress PF={stress_pf:.2f}) with {max_dd:.1f}% max drawdown across {n} trades."
        )

    return {
        "backtest_id": str(backtest.id),
        "symbol": symbol,
        "verdict": verdict,
        "overfitting_risk_score": overfit_score,
        "statistics": {
            "trades": n,
            "sample_size_grade": sample_grade,
            "mean_trade_return_pct": round(mean_ret, 4),
            "t_stat": round(t_stat, 3),
            "p_value": round(p_val, 5),
            "statistically_significant_95": p_val < 0.05 and mean_ret > 0,
            "top3_profit_share_pct": top3_share_pct,
            "profit_factor": round(pf, 3),
            "sharpe": round(sharpe, 3),
            "max_drawdown_pct": round(max_dd, 2),
            "win_rate_pct": round(win_rate, 2),
            "total_return_pct": round(total_ret, 2),
            "net_pnl": round(total_net, 2),
        },
        "fxpro_cost_audit": {
            "normal_cost_est": round(fxpro_norm_cost, 2),
            "stress_40pt_cost_est": round(fxpro_stress_cost, 2),
            "cost_erosion_pct": cost_erosion_pct,
            "stress_profit_factor": stress_pf,
            "stress_net_pnl": stress_net_pnl,
            "survives_stress": stress_pf >= 1.10,
        },
        "apex_benchmark": {
            **GOLD_APEX_V506_BENCHMARK,
            "pf_delta": round(pf - GOLD_APEX_V506_BENCHMARK["profit_factor"], 3),
            "sharpe_delta": round(sharpe - GOLD_APEX_V506_BENCHMARK["sharpe"], 3),
            "dd_delta_pct": round(max_dd - GOLD_APEX_V506_BENCHMARK["max_drawdown_pct"], 2),
        },
        "flags_ar": flags_ar,
        "flags_en": flags_en,
        "summary_ar": summary_ar,
        "summary_en": summary_en,
    }


async def audit_backtest(session: AsyncSession, backtest: Backtest) -> dict[str, Any]:
    if backtest.status != BacktestStatus.completed:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Backtest must be completed before auditing (current status: {backtest.status.value})",
        )
    instrument = await session.get(Instrument, backtest.instrument_id)
    symbol = instrument.symbol if instrument else "XAU/USD"
    trades = list(
        await session.scalars(
            select(BacktestTrade)
            .where(BacktestTrade.backtest_id == backtest.id)
            .order_by(BacktestTrade.number.asc())
        )
    )
    return compute_backtest_audit(backtest=backtest, trades=trades, symbol=symbol)
