"""INTRA-F Phase N (docs/INTRA_F.md): TIMEGRID (neutral moments) with fixed symmetric targets (TP 1R / 1.5R, 120-min cap),
C+D model, 7/day; vs the base TOP-7-6. One run. Writes reports/intra_f_n.md."""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "scripts")
from tsr import config  # noqa: E402

P = config.DATA / "processed"
# reuse the Phase L machinery (rows, score, top7, build, R, FULL, WINS ...)
lsrc = open("scripts/intra_f_l.py", encoding="utf-8").read().split("LENSES = {")[0]
ns = {"__name__": "intra_f_n"}
exec(lsrc, ns)
R, FULL, WINS, SCORED = ns["R"], ns["FULL"], ns["WINS"], ns["SCORED"]
LABN = P / "intra_f_n_labels.parquet"
FAMALL = pd.read_parquet(P / "intra_f_e2m_fam.parquet")
TG = FAMALL[FAMALL.family == "TIMEGRID"].drop_duplicates("i", keep="first")
X = R.merge(TG[["i", "trig"]], on="i"); X["with_trigger"] = (X.side == X.trig).astype(int); X = X.reset_index(drop=True)
if not LABN.exists():
    from factory_common import load  # noqa: E402
    from tsr import calendar as cal_mod  # noqa: E402
    from tsr.backtest import simulate  # noqa: E402
    from tsr.costs import GOLD_FXPRO_RAW as COST  # noqa: E402
    from tsr.features import next_news_utc  # noqa: E402
    from tsr.levels import day_end_utc  # noqa: E402
    D = load(); bars = D["bars"]; idx = bars.index
    i = X.i.to_numpy(); s = X.side.to_numpy()
    cal = cal_mod.load_all()
    fe = day_end_utc(D["day"][i])
    nxt = next_news_utc(cal, idx[i] + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
    fe = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
    out = pd.DataFrame({"i": i, "side": s})
    for nm, tp in (("r_N1", 1.0), ("r_N15", 1.5)):
        t = simulate(bars, pd.DataFrame({"ts": idx[i], "side": s, "entry_type": "market", "sl_dist": 15.0, "tp_r": tp,
                                         "time_stop_bars": 120, "force_exit_ts": fe}), COST)
        assert (t.entry_idx.to_numpy() == X.entry_idx.to_numpy()).all()
        out[nm] = t.r.to_numpy()
    out.to_parquet(LABN); print("N labels built", flush=True)
X = X.merge(pd.read_parquet(LABN), on=["i", "side"])
base, _ = ns["build"](FULL, "r"); print("base built", flush=True)
books = {}
for nm in ("r_N1", "r_N15"):
    p = ns["score"](X, FULL, nm)
    B = ns["top7"](X, p)
    books[nm] = B.assign(rr=B[nm]); print(nm, "built", flush=True)
lab = {nm: pd.Series(X[nm].to_numpy(), index=pd.MultiIndex.from_arrays([X.i, X.side])) for nm in ("r_N1", "r_N15")}


def daily(B, ms):
    days = sorted(R[R.m.isin(ms)].d.unique())
    return B[B.m.isin(ms)].groupby("d").rr.sum().reindex(days, fill_value=0.0)


def rdd(x):
    eq = x.cumsum(); mdd = (eq - eq.cummax()).min()
    return x.sum() / abs(mdd) if mdd < 0 else np.nan


rows = []
for w, ms in WINS.items():
    bd = daily(base, ms)
    rows.append({"window": w, "book": "BASE TOP-7-6 (NONE)", "picks/day": base[base.m.isin(ms)].shape[0] / len(bd),
                 "R": base[base.m.isin(ms)].rr.mean(), "ret/DD alone": rdd(bd)})
    for nm, label in (("r_N1", "N1: TIMEGRID, TP 1R, 120 min"), ("r_N15", "N1.5: TIMEGRID, TP 1.5R, 120 min")):
        B = books[nm]; g = B[B.m.isin(ms)]; pl = X[X.m.isin(ms)]
        ps_, pp_ = [], []
        for seed in range(20):
            rng = np.random.default_rng(seed); flip = rng.random(len(g)) < .5
            sides = np.where(flip, -g.side.to_numpy(), g.side.to_numpy())
            ps_.append(np.nanmean(lab[nm].reindex(list(zip(g.i.to_numpy(), sides))).to_numpy()))
            pick = []
            for M, gm in g.groupby("m"):
                pm = np.flatnonzero((pl.m == M).to_numpy()); pick += list(rng.choice(pm, size=min(len(gm), len(pm)), replace=False))
            pp_.append(pl[nm].to_numpy()[pick].mean())
        d = daily(B, ms); mon = g.groupby("m").rr.sum(); tot = g.rr.sum(); n = len(g)
        res = {"window": w, "book": label, "picks/day": n / len(d), "R": g.rr.mean(), "t": g.rr.mean() / (g.rr.std() / np.sqrt(n)),
               "win%": 100 * (g.rr > 0).mean(), "totR": tot, "P-SIDE q95": np.quantile(ps_, .95), "P-PICK q95": np.quantile(pp_, .95),
               "skill": g.rr.mean() - np.median(ps_), "max month share": mon.max() / tot if tot > 0 else np.nan,
               "corr with BASE": d.corr(bd), "ret/DD alone": rdd(d), "ret/DD BASE+N": rdd(bd + d), "ret/DD BASE": rdd(bd)}
        res["PASS"] = bool(res["R"] > 0 and res["t"] >= 2 and res["R"] > res["P-SIDE q95"] and res["R"] > res["P-PICK q95"]
                           and res["max month share"] <= 0.5 and res["corr with BASE"] <= 0.30 and res["ret/DD BASE+N"] > res["ret/DD BASE"])
        rows.append(res)
T = pd.DataFrame(rows)
md = ["# INTRA-F Phase N — neutral moments (TIMEGRID) + fixed symmetric targets\n",
      "Pre-registration: docs/INTRA_F.md (Phase N). One run. PASS judged on the design window; 2026 = information only.\n",
      T.round(3).to_markdown(index=False)]
(config.REPORTS / "intra_f_n.md").write_text("\n".join(md), encoding="utf-8")
pd.set_option("display.width", 250)
print("\n".join(md[2:]))
