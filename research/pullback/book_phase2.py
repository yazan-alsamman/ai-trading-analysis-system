"""BOOK_PLAN.md phase 2: the single HOLDOUT look (2026-07-01 .. 2026-11-05). Runs only because phase 1 passed
(out/book_phase1.txt). Same 2026 models (trained before 2026-01-01), same thresholds/book rules, no changes afterwards.
The month after the HOLDOUT (from 2026-11-06) is never read.
    D:/trading_senior/.venv/Scripts/python.exe research/pullback/book_phase2.py
"""
from __future__ import annotations

import hashlib
import os
import sys

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "trials")); sys.path.insert(0, os.path.join(HERE, "..", "cands"))
import book_phase1 as B1  # noqa: E402
import step1_raw as S1  # noqa: E402
import step2_model as S2  # noqa: E402
from run_t4 import trading_day  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config, intra5  # noqa: E402
from tsr.data import load_bars  # noqa: E402
from tsr.engine.features import add_range_arrays, context_features  # noqa: E402
from tsr.features import context_arrays  # noqa: E402
from tsr.pipeline import PARAMS  # noqa: E402

OUTD = os.path.join(HERE, "out")
END = pd.Timestamp("2026-11-05 22:00", tz="UTC")
HOLD = (pd.Timestamp("2026-07-01"), pd.Timestamp("2026-11-06"))
Y26 = pd.Timestamp("2026-01-01", tz="UTC")


def main():
    h = hashlib.sha256(open(os.path.join(HERE, "BOOK_PLAN.md"), "rb").read()).hexdigest()
    assert h == open(os.path.join(HERE, "BOOK_PLAN.sha256")).read().split()[0], "BOOK_PLAN.md changed"
    assert "PHASE 1: PASS" in open(os.path.join(OUTD, "book_phase1.txt"), encoding="utf-8").read(), "phase 1 did not pass"
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40)
    bars = load_bars("XAUUSD", allow_lockbox=True)
    bars = bars[(bars.index >= pd.Timestamp("2016-06-01", tz="UTC")) & (bars.index < END)]
    cal = pd.concat([cal_mod.load(), pd.read_parquet(config.LOCKBOX_DIR / "calendar_lockbox.parquet")])
    cal = cal.drop_duplicates("value_id").sort_values("ts"); cal = cal[cal.ts < END + pd.Timedelta(days=2)]
    b = intra5.base(bars)
    okm = (b["mins"] >= 30) & (b["mins"] <= S1.LAST_MIN) & np.isfinite(b["A"])
    M5 = S1.m5(bars)
    raw = pd.concat([S1.fam_pb(bars, b, M5, okm), S1.fam_retest_hold(bars, b, M5, okm), S1.fam_stretch_cont(bars, b, okm),
                     S2.old9(bars, b, okm)], ignore_index=True)
    F = S2.sim(bars, cal, b, raw[raw.family.isin(["LEVEL", "DAYEXT"])])
    a = add_range_arrays(context_arrays(bars, b["lv"]), bars)
    ctx = context_features(a, F.i.to_numpy(), F.side.to_numpy())[intra5.CTX].reset_index(drop=True)
    F = pd.concat([F.reset_index(drop=True), ctx], axis=1)
    F["same30"], F["opp30"], F["fams_same30"], F["fams_opp30"] = S2.consensus(F, raw)
    # 2026 models: rows whose signal and exit are before 2026-01-01 (same as step 2), 5 seeds
    old = pd.read_parquet(os.path.join(OUTD, "step2_rows.parquet"))
    old = old[old.family.isin(["LEVEL", "DAYEXT"])]
    L = [f"=== BOOK phase 2 (HOLDOUT, single look) {pd.Timestamp.now()}  plan {h[:16]}", f"bars .. {bars.index[-1]}"]
    F["score"] = np.nan
    for f in ("LEVEL", "DAYEXT"):
        m = (F.family == f).to_numpy()
        d = F[m]
        tr = ((pd.DatetimeIndex(d.sig_time) < Y26) & (pd.DatetimeIndex(d.exit_time) < Y26))
        te = (pd.DatetimeIndex(d.sig_time) >= Y26)
        X = d[S2.FEATS].to_numpy(np.float32); y = d.hit.to_numpy().astype(int)
        acc = np.zeros(te.sum())
        for sd in S2.SEEDS:
            acc += LGBMClassifier(**dict(PARAMS, random_state=sd)).fit(X[tr], y[tr]).predict_proba(X[te])[:, 1]
        F.loc[d.index[te], "score"] = acc / len(S2.SEEDS)
        # reproduction check on 2026H1 against step 2
        chk = F.loc[d.index[te]].merge(old[old.family == f][["i", "side", "score"]], on=["i", "side"], suffixes=("", "_s2"))
        L.append(f"{f}: training rows {tr.sum():,} (step 2 had the same cut); 2026H1 rows matched {len(chk):,}, "
                 f"max |score diff| {np.abs(chk.score - chk.score_s2).max():.2e}")
    # scores before 2026 come from step 2 (saved); 2026 scores from the models above
    pre = old[pd.DatetimeIndex(old.sig_time) < Y26][["family", "i", "side", "score"]]
    F = F.merge(pre, on=["family", "i", "side"], how="left", suffixes=("", "_pre"))
    F["score"] = F.score.fillna(F.score_pre)
    F["day"] = trading_day(pd.Series(F.sig_time)).to_numpy()
    F["sel"] = False
    for f in ("LEVEL", "DAYEXT"):
        m = (F.family == f).to_numpy(); F.loc[m, "sel"] = S2.select(F[m])
    F["pct"] = pd.concat([B1.pct_rank(F, "LEVEL"), B1.pct_rank(F, "DAYEXT")])
    S = F[F.sel & (F.day >= pd.Timestamp("2019-01-01"))].copy()
    S["r_s"] = B1.stress_r(bars, cal, b, S)
    S["entry_time"] = S.sig_time + pd.Timedelta(minutes=1)
    T, drops = B1.book(S)
    T.drop(columns=intra5.CTX).to_parquet(os.path.join(OUTD, "book_tpe_to_holdout.parquet"))
    dev = pd.read_parquet(os.path.join(OUTD, "book_tpe_dev.parquet"))
    Tdev = T[T.day < pd.Timestamp("2026-07-01")]
    L.append(f"development book reproduced: {len(Tdev)} trades vs phase 1 {len(dev)}; total pnl {Tdev.pnl.sum():+.3f} vs {dev.pnl.sum():+.3f}")
    Z = T[(T.day >= HOLD[0]) & (T.day < HOLD[1])]
    days = pd.Index(sorted(set(trading_day(pd.Series(bars.index)))))
    hd = days[(days >= HOLD[0]) & (days < HOLD[1])]
    dA = Z.groupby("day").pnl.sum().reindex(hd, fill_value=0.0)
    LV = pd.read_parquet(os.path.join(HERE, "..", "common", "out", "levels_canonical_book.parquet"))
    dL = LV.groupby(trading_day(LV.entry_time)).pnl.sum().reindex(hd, fill_value=0.0)
    sa, sl_, sb = B1.dstats(dA), B1.dstats(dL), B1.dstats(dA + dL)
    win, loss = Z.r[Z.r > 0], Z.r[Z.r <= 0]
    L += [f"\n--- HOLDOUT {HOLD[0].date()} .. 2026-11-05 ({len(hd)} trading days)",
          f"A TPE: trades {len(Z)} ({len(Z)/len(hd):.2f}/day)  win {(Z.r>0).mean()*100:.1f}%  TP {Z.hit.mean()*100:.1f}%  "
          f"PF {win.sum()/-loss.sum():.3f}  R/trade net {Z.r.mean():+.4f}  gross {Z.r0.mean():+.4f}  cost x2 {Z.r_s.mean():+.4f}",
          "A TPE (0.5R): " + ", ".join(f"{k} {v:.3f}" for k, v in sa.items()),
          "LEVELS      : " + ", ".join(f"{k} {v:.3f}" for k, v in sl_.items()),
          "B L+TPE     : " + ", ".join(f"{k} {v:.3f}" for k, v in sb.items()),
          f"stop $ median in HOLDOUT {Z.dist.median():.2f} (2024-26/6 dev {Tdev[Tdev.day>=pd.Timestamp('2024-01-01')].dist.median():.2f}); "
          f"H1 ATR median over HOLDOUT bars {np.nanmedian(b['A'][np.asarray(bars.index >= pd.Timestamp('2026-07-01', tz='UTC'))]):.2f}",
          f"by family: " + ", ".join(f"{f} n {len(Z[Z.family==f])} R {Z.r[Z.family==f].mean():+.3f}" for f in ("LEVEL", "DAYEXT")),
          f"by month: " + ", ".join(f"{k} {v:+.2f}" for k, v in Z.groupby(Z.day.dt.to_period('M')).r.sum().items()),
          f"buy share {(Z.side==1).mean()*100:.1f}%  R buy {Z.r[Z.side==1].mean():+.3f}  R sell {Z.r[Z.side==-1].mean():+.3f}",
          f"\nSAFETY (BOOK_PLAN 6): A net R/trade {Z.r.mean():+.4f} >= -0.10 -> {'NOT HIT' if Z.r.mean() >= -0.10 else 'HIT: stop and review'}"]
    txt = "\n".join(L); print(txt)
    open(os.path.join(OUTD, "book_phase2.txt"), "w", encoding="utf-8").write(txt)


if __name__ == "__main__":
    main()
