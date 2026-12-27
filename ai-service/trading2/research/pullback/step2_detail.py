"""Descriptive detail of the two step-2 passes (LEVEL, DAYEXT). No new rules, no tuning, no HOLDOUT.
Every selected signal is one trade of 1R (no caps, as in step 2), so overlap/concurrency is reported, not removed.
    D:/trading_senior/.venv/Scripts/python.exe research/pullback/step2_detail.py
"""
from __future__ import annotations

import os
import sys

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "trials")); sys.path.insert(0, os.path.join(HERE, "..", "cands"))
import step1_raw as S1  # noqa: E402
import step2_model as S2  # noqa: E402
from run_t4 import COST, CUT, NY, trading_day  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config, intra5  # noqa: E402
from tsr.backtest import simulate  # noqa: E402
from tsr.data import load_bars  # noqa: E402
from tsr.engine.features import add_range_arrays, context_features  # noqa: E402
from tsr.features import context_arrays, next_news_utc  # noqa: E402
from tsr.levels import day_end_utc  # noqa: E402
from tsr.pipeline import PARAMS  # noqa: E402
from tsr.setups import level_events, LEVEL_GROUPS  # noqa: E402

OUTD = os.path.join(HERE, "out")
PER = {"2019-23": ("2019-01-01", "2024-01-01"), "2024-26/6": ("2024-01-01", "2026-07-01"), "ALL 2019-26/6": ("2019-01-01", "2026-07-01")}


def resim(bars, cal, b, d):
    A = b["A"]; idx = bars.index; i = d.i.to_numpy()
    sig_close = idx[i] + pd.Timedelta(minutes=1)
    nxt = pd.Series(pd.DatetimeIndex(next_news_utc(cal, pd.DatetimeIndex(sig_close)) - pd.Timedelta(minutes=5)))
    fe = pd.Series(pd.DatetimeIndex(day_end_utc(b["day"][i])).tz_convert("UTC"))
    h4 = pd.Series(pd.DatetimeIndex(sig_close + pd.Timedelta(hours=4)))
    force = fe.where(fe < h4, h4); kind = pd.Series(np.where(fe < h4, "16:55", "4h"))
    news = nxt.notna() & (nxt < force)
    force = force.where(~news, nxt); kind = kind.where(~news, "news")
    o = pd.DataFrame({"ts": idx[i], "side": d.side.to_numpy(), "sl_dist": d.dist.to_numpy(), "tp_r": S1.TP_R,
                      "force_exit_ts": force.to_numpy()})
    t = simulate(bars, o, COST)
    out = d.copy().reset_index(drop=True)
    out["reason"] = np.where(t.reason.to_numpy() == "forced", kind.to_numpy(), t.reason.to_numpy())
    out["r_chk"] = t.r.to_numpy(); out["entry_px"] = t.entry_px.to_numpy(); out["exit_px"] = t.exit_px.to_numpy()
    out["entry_time"] = t.entry_time.to_numpy(); out["exit_time2"] = t.exit_time.to_numpy()
    out["mins_held"] = (pd.DatetimeIndex(t.exit_time) - pd.DatetimeIndex(t.entry_time)).total_seconds().to_numpy() / 60 + 1
    out["mfe_r"] = t.mfe_r.to_numpy(); out["stop_usd"] = d.dist.to_numpy()
    return out


def stats(z, days):
    daily = z.groupby("day").r.sum().reindex(days, fill_value=0.0)
    eq = daily.cumsum(); dd = (eq - eq.cummax()).min()
    win, loss = z.r[z.r > 0], z.r[z.r <= 0]
    mo = daily.groupby(daily.index.to_period("M")).sum()
    top = daily[daily > 0].sort_values(ascending=False); k = int(np.ceil(0.10 * (daily != 0).sum()))
    return {"trades": len(z), "per day": len(z) / len(days), "days w/ trade %": (daily != 0).mean() * 100,
            "win % (r>0)": (z.r > 0).mean() * 100, "TP hit %": z.hit.mean() * 100,
            "avg win R": win.mean(), "avg loss R": loss.mean(), "PF": win.sum() / -loss.sum() if len(loss) else np.nan,
            "mean R net": z.r.mean(), "mean R gross": z.r0.mean(), "cost R": z.cost_r.mean(), "total R": z.r.sum(),
            "total R/yr": z.r.sum() / (len(days) / 252), "max DD R": dd, "Sharpe(d)": daily.mean() / daily.std() * np.sqrt(252),
            "pos days %": (daily[daily != 0] > 0).mean() * 100, "pos months %": (mo > 0).mean() * 100,
            "best day": daily.max(), "worst day": daily.min(), "worst month": mo.min(), "best month": mo.max(),
            "R w/o top10% days": daily.drop(top.index[:k]).sum(), "buy %": (z.side == 1).mean() * 100,
            "R buy": z.r[z.side == 1].mean(), "R sell": z.r[z.side == -1].mean(),
            "stop $ med": z.stop_usd.median(), "stop/A": z.stop_a.mean(), "held min med": z.mins_held.median()}


def concurrency(z):
    ent = pd.DatetimeIndex(z.entry_time).asi8; ext = pd.DatetimeIndex(z.exit_time2).asi8
    o = np.argsort(ent); ent, ext = ent[o], ext[o]
    openn = np.array([((ent[:k] <= ent[k]) & (ext[:k] > ent[k])).sum() for k in range(len(ent))]) if len(ent) < 20000 else None
    per_day = z.groupby("day").size()
    return {"open at entry: mean": openn.mean(), "share entering with >=1 open %": (openn >= 1).mean() * 100,
            "share with >=3 open %": (openn >= 3).mean() * 100, "max open": openn.max() + 1,
            "trades/day when trading: mean": per_day.mean(), "p90": per_day.quantile(.9), "max": per_day.max()}


def main():
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40); pd.set_option("display.max_rows", 200)
    R = pd.read_parquet(os.path.join(OUTD, "step2_rows.parquet"))
    bars = load_bars("XAUUSD", allow_lockbox=True)
    bars = bars[(bars.index >= pd.Timestamp("2016-06-01", tz="UTC")) & (bars.index < CUT)]
    cal = pd.concat([cal_mod.load(), pd.read_parquet(config.LOCKBOX_DIR / "calendar_lockbox.parquet")])
    cal = cal.drop_duplicates("value_id").sort_values("ts"); cal = cal[cal.ts < CUT + pd.Timedelta(days=2)]
    b = intra5.base(bars)
    days_all = pd.Index(sorted(set(trading_day(pd.Series(bars.index)))))
    L = [f"=== step 2 detail {pd.Timestamp.now()}"]
    sel = R[R.family.isin(["LEVEL", "DAYEXT"]) & R.sel & (R.day >= pd.Timestamp("2019-01-01")) & (R.day < pd.Timestamp("2026-07-01"))]
    T = resim(bars, cal, b, sel)
    L.append(f"re-simulation check: max |r - saved r| = {np.abs(T.r_chk - T.r).max():.2e}  (n {len(T)})")
    # level group for LEVEL trades
    ev = level_events(bars, b["lv"]); ev = ev[ev.kind.str.startswith("break")]
    ev["side"] = np.where(ev.kind == "break_up", 1, -1)
    order = {g: k for k, g in enumerate(LEVEL_GROUPS)}
    ev["go"] = ev.group.map(order)
    first = ev.sort_values(["i", "side", "go"]).drop_duplicates(["i", "side"])[["i", "side", "group"]]
    nlev = ev.groupby(["i", "side"]).size().rename("levels_broken")
    T = T.merge(first, on=["i", "side"], how="left").join(nlev, on=["i", "side"])
    T.to_parquet(os.path.join(OUTD, "step2_detail_trades.parquet"))
    COMB = T.copy(); COMB["family"] = "LEVEL+DAYEXT"
    for name, z0 in (("LEVEL", T[T.family == "LEVEL"]), ("DAYEXT", T[T.family == "DAYEXT"]), ("LEVEL+DAYEXT", COMB)):
        L.append(f"\n################ {name}")
        tab = {}
        for pn, (a, b_) in PER.items():
            a, b_ = pd.Timestamp(a), pd.Timestamp(b_)
            dd_ = days_all[(days_all >= a) & (days_all < b_)]
            tab[pn] = stats(z0[(z0.day >= a) & (z0.day < b_)], dd_)
        L.append(pd.DataFrame(tab).round(3).to_string())
        yr = {}
        for y in range(2019, 2027):
            a, b_ = pd.Timestamp(f"{y}-01-01"), min(pd.Timestamp(f"{y+1}-01-01"), pd.Timestamp("2026-07-01"))
            dd_ = days_all[(days_all >= a) & (days_all < b_)]
            s = stats(z0[(z0.day >= a) & (z0.day < b_)], dd_)
            yr[y] = {k: s[k] for k in ("trades", "per day", "win % (r>0)", "TP hit %", "PF", "mean R net", "mean R gross",
                                       "total R", "max DD R", "Sharpe(d)", "pos months %", "buy %")}
        L += ["-- by year", pd.DataFrame(yr).round(3).to_string()]
        for pn in ("2019-23", "2024-26/6"):
            a, b_ = (pd.Timestamp(x) for x in PER[pn])
            z = z0[(z0.day >= a) & (z0.day < b_)]
            rs = z.groupby("reason").r.agg(["size", "mean"]); rs["share %"] = rs["size"] / len(z) * 100
            L += [f"-- exits {pn}", rs.round(3).to_string()]
            ses = pd.Series(np.where((z.sig_time.dt.tz_convert(NY).dt.hour >= 18) | (z.sig_time.dt.tz_convert(NY).dt.hour < 3), "ASIA 18-03",
                                     np.where(z.sig_time.dt.tz_convert(NY).dt.hour < 8, "LONDON 03-08", "NY 08-15")), index=z.index)
            L += [f"-- sessions {pn}", z.groupby(ses).r.agg(trades="size", meanR="mean", totalR="sum").round(3).to_string()]
            if name == "LEVEL":
                L += [f"-- level group (first group broken that minute) {pn}",
                      z.groupby("group").agg(trades=("r", "size"), meanR=("r", "mean"), totalR=("r", "sum"), hit=("hit", "mean")).round(3).to_string(),
                      f"   minutes breaking >1 level at once: {(z.levels_broken > 1).mean()*100:.1f}%"]
            L.append(f"-- concurrency {pn}: " + ", ".join(f"{k} {v:.2f}" for k, v in concurrency(z).items()))
    # overlap between the two families
    tl, td = T[T.family == "LEVEL"], T[T.family == "DAYEXT"]
    key = lambda d: set(zip(d.i, d.side))  # noqa: E731
    L.append(f"\nsame minute & side in both families: {len(key(tl) & key(td))} of LEVEL {len(tl)} / DAYEXT {len(td)}")
    dl = tl.groupby("day").r.sum(); dd2 = td.groupby("day").r.sum()
    j = pd.concat([dl, dd2], axis=1).reindex(days_all[(days_all >= pd.Timestamp('2019-01-01')) & (days_all < pd.Timestamp('2026-07-01'))]).fillna(0)
    L.append(f"daily corr LEVEL vs DAYEXT: {j.corr().iloc[0, 1]:.3f}")
    LV = pd.read_parquet(os.path.join(HERE, "..", "common", "out", "levels_canonical_book.parquet")); LV = LV[LV.entry_time < CUT]
    lvd = LV.groupby(trading_day(LV.entry_time)).pnl.sum().reindex(j.index, fill_value=0.0)
    L.append(f"daily corr with LEVELS book: LEVEL {np.corrcoef(j.iloc[:, 0], lvd)[0, 1]:.3f}  DAYEXT {np.corrcoef(j.iloc[:, 1], lvd)[0, 1]:.3f}  "
             f"combined {np.corrcoef(j.sum(1), lvd)[0, 1]:.3f}")
    # feature importance of the 2026 model (trained on rows before 2026-01-01), gain, mean of 5 seeds
    a_ = add_range_arrays(context_arrays(bars, b["lv"]), bars)
    for f in ("LEVEL", "DAYEXT"):
        d = R[R.family == f].reset_index(drop=True)
        ctx = context_features(a_, d.i.to_numpy(), d.side.to_numpy())[intra5.CTX].reset_index(drop=True)
        d = pd.concat([d, ctx], axis=1)
        s0 = pd.Timestamp("2026-01-01", tz="UTC")
        tr = ((pd.DatetimeIndex(d.sig_time) < s0) & (pd.DatetimeIndex(d.exit_time) < s0))
        imp = np.zeros(len(S2.FEATS))
        for sd in S2.SEEDS:
            m = LGBMClassifier(**dict(PARAMS, random_state=sd, importance_type="gain")).fit(d.loc[tr, S2.FEATS].to_numpy(np.float32), d.loc[tr, "hit"].astype(int))
            imp += m.feature_importances_
        imp = pd.Series(imp / imp.sum() * 100, index=S2.FEATS).sort_values(ascending=False)
        L += [f"\n-- {f}: 2026-model feature importance (gain %, top 12, trained on {tr.sum():,} rows)", imp.head(12).round(1).to_string()]
    # raw (all candidates, no model) for reference
    for f in ("LEVEL", "DAYEXT"):
        for pn in ("2019-23", "2024-26/6"):
            a, b_ = (pd.Timestamp(x) for x in PER[pn])
            z = R[(R.family == f) & (R.day >= a) & (R.day < b_)]
            L.append(f"raw {f} {pn}: candidates {len(z)} ({len(z)/len(days_all[(days_all>=a)&(days_all<b_)]):.1f}/day) TP hit {z.hit.mean()*100:.1f}% "
                     f"win {(z.r>0).mean()*100:.1f}% mean R net {z.r.mean():+.3f} gross {z.r0.mean():+.3f}")
    txt = "\n".join(L); print(txt)
    open(os.path.join(OUTD, "step2_detail.txt"), "w", encoding="utf-8").write(txt)


if __name__ == "__main__":
    main()
