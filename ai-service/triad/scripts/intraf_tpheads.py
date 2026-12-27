"""INTRA-F TP-HEADS (docs/INTRAF_TPHEADS.md): per-trade target chosen by per-family head models, on the arm F picks.
usage: python scripts/intraf_tpheads.py --window design|test. Writes reports/intraf_tpheads_<window>.md."""
import argparse
import json
import sys

import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config, intraf  # noqa: E402
from tsr.backtest import simulate  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW as COST  # noqa: E402
from tsr.features import next_news_utc  # noqa: E402
from tsr.levels import day_end_utc  # noqa: E402
from tsr.pipeline import PARAMS  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument("--window", choices=["design", "test"], required=True); a = ap.parse_args()
P = config.DATA / "processed"; LAB = P / "intraf_tpheads_labels.parquet"
SIX = ["DAYEXT", "LEVEL", "IMPULSE", "COMPRESS", "PULLBACK", "PREVBAR"]
TPS = [1.0, 1.5, 2.0, 3.0, 5.0]; HEADS = ["NONE"] + [f"TP{t:g}" for t in TPS]; MARGIN = 0.05
if a.window == "design":
    SCORED = pd.period_range("2025-01", "2025-12", freq="M"); TRADED = pd.period_range("2025-04", "2025-12", freq="M"); END = "2026-01-01"
    BOOK = P / "intra_fx_armf_books.parquet"
else:
    SCORED = pd.period_range("2025-01", "2026-11", freq="M"); TRADED = pd.period_range("2026-01", "2026-11", freq="M"); END = "2026-11-06"
    BOOK = P / "intra_fx_step3_books.parquet"
D = load(); bars = D["bars"]; idx = bars.index
R0 = pd.read_parquet(P / "intra_f_e2m_rows.parquet"); L2 = pd.read_parquet(P / "intra_f_stop_labels.parquet")
assert (L2.i.to_numpy() == R0.i.to_numpy()).all()
if not LAB.exists():
    i = R0.i.to_numpy(); cal = cal_mod.load_all()
    fe = day_end_utc(D["day"][i]); nxt = next_news_utc(cal, idx[i] + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
    fe = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
    out = pd.DataFrame({"i": i, "side": R0.side.to_numpy()})
    for t in TPS:
        s = simulate(bars, pd.DataFrame({"ts": idx[i], "side": R0.side.to_numpy(), "entry_type": "market", "sl_dist": 15.0, "tp_r": t,
                                         "force_exit_ts": fe}), COST)
        out[f"r_TP{t:g}"] = s.r.to_numpy(); out[f"x_TP{t:g}"] = s.exit_idx.to_numpy(); print("labels TP", t, flush=True)
    out.to_parquet(LAB)
LB = pd.read_parquet(LAB)
R0["r_NONE"] = L2.r_F15.to_numpy(); R0["x_NONE"] = L2.x_F15.to_numpy()
for h in HEADS[1:]:
    R0[f"r_{h}"] = LB[f"r_{h}"].to_numpy(); R0[f"x_{h}"] = LB[f"x_{h}"].to_numpy()
# consensus features (arm F)
S = pd.read_parquet(P / "intra_fx_sig_fxpro.parquet"); S = S[S.family.isin(json.loads((P / "intra_fx_families_kept_parity.json").read_text()))]
sig_t = R0.entry_time.dt.as_unit("ns").astype("int64").to_numpy()
for g in intraf.GROUPS:
    c = {}
    for sd in (1.0, -1.0):
        tt = np.sort(S[(S.group == g) & (S.dir == sd)].time_utc.dt.as_unit("ns").astype("int64").to_numpy())
        c[sd] = np.searchsorted(tt, sig_t, "right") - np.searchsorted(tt, sig_t - 30 * 60_000_000_000, "right")
    R0[f"same_{g}"] = np.where(R0.side > 0, c[1.0], c[-1.0]); R0[f"opp_{g}"] = np.where(R0.side > 0, c[-1.0], c[1.0])
keep = (R0.stop_atr >= 0.6).to_numpy() & ~L2.news_block.to_numpy() & np.isfinite(R0.r_NONE.to_numpy()) & (R0.entry_time < END)
R = R0[keep].reset_index(drop=True)
R["m"] = R.entry_time.dt.tz_convert(None).dt.to_period("M"); R["d"] = R.entry_time.dt.tz_convert("America/New_York").dt.date
for h in HEADS:
    R[f"t_{h}"] = idx[np.clip(R[f"x_{h}"].to_numpy().astype(np.int64), 0, len(idx) - 1)]
FAM = pd.read_parquet(P / "intra_f_e2m_fam.parquet"); FAM = FAM[FAM.family.isin(SIX)]

# picks (arm F, unchanged) and their family (the family whose NONE score won = the highest-scoring family of that row)
BK = pd.read_parquet(BOOK); BK = BK[BK.book.str.startswith("ARM F")]; BK = BK[BK.m.isin(TRADED)]
pred = {}                                                     # (family) -> DataFrame i, side, pred_<head>
for f in SIX:
    g = FAM[FAM.family == f].drop_duplicates("i", keep="first")
    X = R.merge(g[["i", "trig"]], on="i"); X["with_trigger"] = (X.side == X.trig).astype(int); X = X.reset_index(drop=True)
    P_ = {}
    for h in HEADS:
        ps = []
        for seed in (0, 1, 2):
            q = np.full(len(X), np.nan)
            for M in SCORED:
                ms = M.start_time.tz_localize("UTC")
                tr = ((X.m >= M - 12) & (X.m < M) & (X[f"t_{h}"] < ms)).to_numpy(); te = (X.m == M).to_numpy()
                if te.sum() == 0 or tr.sum() < 2000:
                    continue
                q[te] = LGBMRegressor(**PARAMS, random_state=seed).fit(X.loc[tr, intraf.FEAT], X.loc[tr, f"r_{h}"].clip(-1.2, 4.0)).predict(
                    X.loc[te, intraf.FEAT])
            ps.append(q)
        P_[h] = np.nanmean(np.vstack(ps), axis=0)
    pred[f] = pd.DataFrame({"i": X.i, "side": X.side, **{f"p_{h}": P_[h] for h in HEADS}})
    print(f, "heads scored", flush=True)
A = pd.concat([p.assign(fam=f) for f, p in pred.items()], ignore_index=True)
A = A.sort_values("p_NONE", ascending=False).drop_duplicates(["i", "side"])   # the family that scored the row best (as TOP-7)
B = BK.merge(A, on=["i", "side"], how="left").merge(R[["i", "side", "stop_atr"] + [f"r_{h}" for h in HEADS]], on=["i", "side"], how="left")
B["A"] = 15.0 / B.stop_atr
P_H = B[[f"p_{h}" for h in HEADS]].to_numpy()
best = np.nanargmax(np.where(np.isfinite(P_H), P_H, -np.inf), axis=1)
gain = P_H[np.arange(len(B)), best] - B.p_NONE.to_numpy()
choice = np.where((best > 0) & (gain >= MARGIN), best, 0)
B["head"] = np.array(HEADS)[choice]
B["r_new"] = B[[f"r_{h}" for h in HEADS]].to_numpy()[np.arange(len(B)), choice]
chk = np.nanmax(np.abs(B.r_NONE.to_numpy() - B.r.to_numpy()))

rows = pd.read_parquet(P / "intra_f_e2m_rows.parquet", columns=["entry_time"])
lo = TRADED[0].start_time.date(); hi = min(pd.Timestamp(END).date() - pd.Timedelta(days=1), TRADED[-1].end_time.date())
DATES = sorted(d for d in set(rows.entry_time.dt.tz_convert("America/New_York").dt.date) if lo <= d <= hi)
V12 = pd.read_parquet(P / "v12_daily_R.parquet")["v12_R"].reindex(DATES, fill_value=0.0)
I5 = pd.read_parquet(P / "intra5_cd_tp2_book.parquet").groupby("d").r_tp2.sum().reindex(DATES, fill_value=0.0)


def st(x):
    eq = x.cumsum(); mdd = (eq - eq.cummax()).min()
    return {"Sharpe": x.mean() / x.std() * np.sqrt(252), "ret/DD": x.sum() / abs(mdd), "maxDD": mdd, "tot": x.sum()}


out = []
for nm, col in (("arm F (no target)", "r"), ("TP-HEADS", "r_new")):
    d = B.groupby("d")[col].sum().reindex(DATES, fill_value=0.0)
    out.append({"book": nm, "R": B[col].mean(), "win %": 100 * (B[col] > 0).mean(), **{f"book {k}": v for k, v in st(d).items()},
                **{f"portfolio {k}": v for k, v in st(0.25 * d + 0.5 * I5 + V12).items()}})
T = pd.DataFrame(out)
PASS = bool(T.iloc[1]["portfolio Sharpe"] > T.iloc[0]["portfolio Sharpe"] and T.iloc[1]["portfolio ret/DD"] > T.iloc[0]["portfolio ret/DD"])
H = B.groupby("head").agg(n=("r", "size"), R_no_target=("r", "mean"), R_with_head=("r_new", "mean")).reindex(HEADS)
H["share"] = H.n / len(B)
B["band"] = pd.cut(B.A, [0, 10, 15, 20, 1e9], labels=["<$10", "$10–15", "$15–20", ">$20"])
BA = B.assign(tp=(B["head"] != "NONE")).groupby("band", observed=False).agg(n=("r", "size"), target_share=("tp", "mean"),
                                                                          R_no_target=("r", "mean"), R_heads=("r_new", "mean"))
md = [f"# INTRA-F TP-HEADS — {a.window} ({TRADED[0]} → {hi})\n",
      f"Pre-registration: docs/INTRAF_TPHEADS.md. One run. Picks = the arm F book ({len(B)} trades); check |NONE − book R| max {chk:.2e}.\n",
      T.round(3).to_markdown(index=False), "\n## Exit chosen\n", H.round(3).to_markdown(), "\n## By H1 ATR band\n", BA.round(3).to_markdown(),
      f"\n**TP-HEADS {'PASSES' if PASS else 'FAILS'} ({a.window})**"]
(config.REPORTS / f"intraf_tpheads_{a.window}.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[1:]))
