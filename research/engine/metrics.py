"""Trade statistics. The success rule (docs/SPEC.md section 12):
filter on net expectancy and profit factor first, then prefer the higher
net win rate."""
import numpy as np
import pandas as pd

from .config import CONTRACT, LOT_STEP, PERIODS

BE_BAND = 0.05      # |r| <= 0.05 counts as break-even


def summary(tr: pd.DataFrame) -> dict:
    if tr.empty:
        return {"n": 0}
    r = tr["r"].to_numpy()
    wins, losses = r[r > BE_BAND], r[r < -BE_BAND]
    cum = np.cumsum(r)
    dd = cum - np.maximum.accumulate(np.concatenate([[0.0], cum]))[1:]
    streak = longest = 0
    for x in r:
        streak = streak + 1 if x < -BE_BAND else 0
        longest = max(longest, streak)
    months = max((tr["entry_time"].max() - tr["entry_time"].min()).days / 30.44, 1)
    pos, neg = r[r > 0].sum(), -r[r < 0].sum()
    return {
        "n": len(r),
        "win%": 100 * len(wins) / len(r),
        "be%": 100 * np.mean(np.abs(r) <= BE_BAND),
        "loss%": 100 * len(losses) / len(r),
        "net>0%": 100 * np.mean(r > 0),
        "avg_win_r": wins.mean() if len(wins) else 0.0,
        "avg_loss_r": losses.mean() if len(losses) else 0.0,
        "exp_r": r.mean(),
        "pf": pos / neg if neg > 0 else np.inf,
        "total_r": r.sum(),
        "max_dd_r": dd.min(),
        "max_loss_streak": longest,
        "trades/month": len(r) / months,
        "avg_bars": tr["bars"].mean(),
    }


def equity(tr: pd.DataFrame, risk_pct: float = 1.0, start: float = 10_000.0) -> pd.DataFrame:
    """Compounded account simulation with real lot rounding.
    lots = floor(equity * risk * grade / (R_px * 100), 0.01); skipped if < 0.01."""
    eq, rows = start, []
    for t in tr.itertuples(index=False):
        risk = eq * risk_pct / 100 * (t.grade if pd.notna(t.grade) else 1.0)
        lots = np.floor(risk / (t.r_px * CONTRACT) / LOT_STEP + 1e-9) * LOT_STEP
        if lots < LOT_STEP:
            rows.append((t.exit_time, eq, 0.0, 0.0))
            continue
        pnl = t.pnl_px * CONTRACT * lots
        eq += pnl
        rows.append((t.exit_time, eq, lots, pnl))
    e = pd.DataFrame(rows, columns=["time", "equity", "lots", "pnl"]).set_index("time")
    e["dd_%"] = (e["equity"] / e["equity"].cummax() - 1) * 100
    return e


def split_periods(tr: pd.DataFrame, show_holdout: bool = False) -> dict:
    out = {}
    for name, (a, b) in PERIODS.items():
        if name == "HOLDOUT" and not show_holdout:
            continue
        out[name] = tr[(tr["entry_time"] >= a) & (tr["entry_time"] <= b)]
    return out


def table(groups: dict) -> pd.DataFrame:
    return pd.DataFrame({k: summary(v) for k, v in groups.items()}).T


def fmt(df: pd.DataFrame) -> str:
    cols = ["n", "win%", "be%", "net>0%", "avg_win_r", "avg_loss_r", "exp_r", "pf", "total_r",
            "max_dd_r", "max_loss_streak", "trades/month"]
    df = df[[c for c in cols if c in df.columns]].astype(float)
    return df.round(2).to_string()


def report(tr: pd.DataFrame, title: str, risk_pct: float = 1.0, show_holdout: bool = False) -> str:
    lines = [f"===== {title}"]
    if tr.empty:
        return "\n".join(lines + ["no trades"])
    per = split_periods(tr, show_holdout)
    lines.append("--- by period (HOLDOUT locked)" if not show_holdout else "--- by period")
    lines.append(fmt(table(per)))
    seen = pd.concat(per.values())
    lines.append("--- by year")
    lines.append(fmt(table({y: g for y, g in seen.groupby(seen["entry_time"].dt.year)})))
    lines.append("--- exit reasons (share %)")
    lines.append((seen["reason"].value_counts(normalize=True) * 100).round(1).to_string())
    for name, part in per.items():
        if part.empty:
            continue
        e = equity(part, risk_pct)
        lines.append(f"--- account sim {name}: start 10,000, risk {risk_pct}%/trade -> end {e['equity'].iloc[-1]:,.0f}, "
                     f"max DD {e['dd_%'].min():.1f}%, skipped (lot<0.01) {(e['lots'] == 0).sum()}")
    return "\n".join(lines)
