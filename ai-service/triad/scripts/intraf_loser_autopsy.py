"""INTRA-F loser autopsy (descriptive, no training): the arm F books 2025-04→12 and 2026-01→11-05.
Loser types, time to stop, MFE before the stop, and R by cells known at entry; flags cells negative in BOTH years.
Writes reports/intraf_loser_autopsy.md."""
import json
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config  # noqa: E402
from tsr.backtest import simulate  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW as COST  # noqa: E402
from tsr.features import next_news_utc  # noqa: E402
from tsr.levels import day_end_utc  # noqa: E402

P = config.DATA / "processed"
D = load(); bars = D["bars"]; idx = bars.index
A25 = pd.read_parquet(P / "intra_fx_armf_books.parquet"); A26 = pd.read_parquet(P / "intra_fx_step3_books.parquet")
B = pd.concat([A25[A25.book.str.startswith("ARM F")], A26[A26.book.str.startswith("ARM F")]]).reset_index(drop=True)
B["yr"] = B.entry_time.dt.year
cal = cal_mod.load_all(); i = B.i.to_numpy()
fe = day_end_utc(D["day"][i]); nxt = next_news_utc(cal, idx[i] + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
fe = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
t = simulate(bars, pd.DataFrame({"ts": idx[i], "side": B.side.to_numpy(), "entry_type": "market", "sl_dist": 15.0, "force_exit_ts": fe}), COST)
assert np.allclose(t.r.to_numpy(), B.r.to_numpy(), atol=1e-6)
B["mfe"] = t.mfe_r.to_numpy(); B["mae"] = t.mae_r.to_numpy(); B["reason"] = t.reason.to_numpy()
B["hold_min"] = (t.exit_idx.to_numpy() - t.entry_idx.to_numpy())
R0 = pd.read_parquet(P / "intra_f_e2m_rows.parquet")
B = B.merge(R0[["i", "side", "stop_atr", "hour", "trend_h4", "slope_h4", "mom_60", "day_range_rel", "mins_open"]], on=["i", "side"], how="left")
FAM = pd.read_parquet(P / "intra_f_e2m_fam.parquet")
FAM = FAM[FAM.family.isin(["DAYEXT", "LEVEL", "IMPULSE", "COMPRESS", "PULLBACK", "PREVBAR"])]
trig = FAM.drop_duplicates("i").set_index("i").trig
B["with_trigger"] = (B.side.to_numpy() == trig.reindex(B.i).to_numpy()).astype(int)
nfam = FAM.groupby("i").family.nunique(); B["n_fam"] = nfam.reindex(B.i).to_numpy()
# consensus (arm F)
S = pd.read_parquet(P / "intra_fx_sig_fxpro.parquet"); S = S[S.family.isin(json.loads((P / "intra_fx_families_kept_parity.json").read_text()))]
st_ = B.entry_time.dt.as_unit("ns").astype("int64").to_numpy(); cs, co = np.zeros(len(B)), np.zeros(len(B))
for sd in (1.0, -1.0):
    tt = np.sort(S[S.dir == sd].time_utc.dt.as_unit("ns").astype("int64").to_numpy())
    cnt = np.searchsorted(tt, st_, "right") - np.searchsorted(tt, st_ - 30 * 60_000_000_000, "right")
    cs += np.where(B.side.to_numpy() == sd, cnt, 0); co += np.where(B.side.to_numpy() != sd, cnt, 0)
B["cons_same"], B["cons_opp"] = cs, co
# open same-side positions at entry and order in the day
e, x, s = B.entry_idx.to_numpy(), t.exit_idx.to_numpy(), B.side.to_numpy()
o_ = np.argsort(e, kind="stable"); same_open = np.zeros(len(B))
for k in range(len(B)):
    same_open[k] = ((e < e[k]) & (x > e[k]) & (s == s[k])).sum()
B["same_open"] = same_open; B["k_day"] = B.groupby("d").entry_idx.rank(method="first") - 1
B["score_q"] = B.groupby("m").score.transform(lambda z: pd.qcut(z.rank(method="first"), 5, labels=False))
since_news = []
ev = np.sort(cal[(cal.currency == "USD") & (cal.importance >= 3)].ts.dt.tz_convert("UTC").dt.tz_localize(None).to_numpy().astype("datetime64[ns]"))
et = B.entry_time.dt.tz_convert("UTC").dt.tz_localize(None).to_numpy().astype("datetime64[ns]")
j = np.searchsorted(ev, et, "right") - 1
B["min_since_news"] = np.where(j >= 0, (et - ev[np.maximum(j, 0)]) / np.timedelta64(1, "m"), 1e9)
ny = B.entry_time.dt.tz_convert("America/New_York"); B["ny_hour"] = ny.dt.hour; B["dow"] = ny.dt.dayofweek
B["sunday_eve"] = ((B.dow == 6) & (B.ny_hour >= 18)).astype(int)
B["A"] = 15.0 / B.stop_atr

L = B[B.r < 0]
types = pd.DataFrame({
    "share of losers": [((L.r <= -0.9)).mean(), ((L.r > -0.9)).mean()],
}, index=["full stop (≤ −0.9R)", "small loss (forced exit)"])
ttl = pd.cut(L[L.r <= -0.9].hold_min, [-1, 5, 15, 60, 240, 1e9], labels=["≤5 min", "5–15", "15–60", "1–4 h", "> 4 h"])
ttl_t = L[L.r <= -0.9].groupby([ttl, "yr"], observed=False).size().unstack("yr")
ttl_t = (ttl_t / ttl_t.sum()).round(3)
mfe_l = pd.cut(L.mfe, [-1, 0.25, 0.5, 1.0, 2.0, 100], labels=["< 0.25R", "0.25–0.5", "0.5–1", "1–2", "> 2R"])
mfe_t = L.groupby([mfe_l, "yr"], observed=False).size().unstack("yr"); mfe_t = (mfe_t / mfe_t.sum()).round(3)
CELLS = {
    "NY hour": pd.cut(B.ny_hour, [-1, 1, 5, 8, 11, 14, 17, 24], labels=["00–01", "02–05", "06–08", "09–11", "12–14", "15–17", "18–23"]),
    "weekday": B.dow, "Sunday evening": B.sunday_eve, "with trigger": B.with_trigger, "n families at the minute": B.n_fam.clip(upper=3),
    "score quintile (month)": B.score_q, "H1 ATR band": pd.cut(B.A, [0, 10, 15, 20, 25, 1e9]),
    "stop ÷ H1 ATR": pd.cut(B.stop_atr, [0, 0.8, 1.0, 1.5, 100]),
    "same-side open at entry": pd.cut(B.same_open, [-1, 0, 2, 5, 10, 20, 1e9]),
    "trade # in the day": pd.cut(B.k_day, [-1, 0, 2, 5, 10, 20, 1e9]),
    "consensus same (30 min)": pd.cut(B.cons_same, [-1, 2, 5, 10, 20, 1e9]),
    "consensus opp (30 min)": pd.cut(B.cons_opp, [-1, 2, 5, 10, 20, 1e9]),
    "min since USD news": pd.cut(B.min_since_news, [-1, 30, 120, 1e8, 1e10], labels=["≤30", "30–120", "> 120", "none yet"]),
    "H4 trend sign agrees": (np.sign(B.slope_h4) == B.side).astype(int),
    "60-min momentum agrees": (np.sign(B.mom_60) == B.side).astype(int),
}
rows, flagged = [], []
for nm, c in CELLS.items():
    g = B.groupby([c, "yr"], observed=False).agg(n=("r", "size"), R=("r", "mean"), win=("r", lambda z: (z > 0).mean())).unstack("yr")
    for lvl in g.index:
        r = {"cell": nm, "level": str(lvl)}
        for y in (2025, 2026):
            r[f"n {y}"] = g.loc[lvl, ("n", y)]; r[f"R {y}"] = g.loc[lvl, ("R", y)]; r[f"win {y}"] = g.loc[lvl, ("win", y)]
        rows.append(r)
        if r["n 2025"] >= 50 and r["n 2026"] >= 50 and r["R 2025"] < 0 and r["R 2026"] < 0:
            flagged.append(r)
C = pd.DataFrame(rows); FL = pd.DataFrame(flagged)
allr = B.groupby("yr").agg(n=("r", "size"), R=("r", "mean"), win=("r", lambda z: (z > 0).mean()),
                           avg_win=("r", lambda z: z[z > 0].mean()), avg_loss=("r", lambda z: z[z < 0].mean()))
md = ["# INTRA-F loser autopsy — arm F books (2025-04→12, 2026-01→11-05), descriptive\n",
      f"{len(B)} trades. Cells looked at: {len(C)} (multiple looks: a 'both years negative' cell can appear by chance).\n",
      "## All trades\n", allr.round(3).to_markdown(),
      "\n## Loser types\n", types.round(3).to_markdown(), "\n## Full stops: time from entry to the stop (share)\n", ttl_t.to_markdown(),
      "\n## Losers: best excursion before the loss (MFE, share)\n", mfe_t.to_markdown(),
      "\n## Cells NEGATIVE in BOTH years (n ≥ 50 each)\n", FL.round(3).to_markdown(index=False) if len(FL) else "none",
      "\n## All cells\n", C.round(3).to_markdown(index=False)]
(config.REPORTS / "intraf_loser_autopsy.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[:11]))
