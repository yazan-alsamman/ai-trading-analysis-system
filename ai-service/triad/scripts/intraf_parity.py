"""Parity of the live INTRA-F module (src/tsr/intraf.py) with the research rows (intra_f_e2m_*, Phase STOP F15).
1) candidates + features on a 120-day live-like window; 2) picks of month M with models from intraf_train_live --research-only;
3) bar-by-bar (truncated window) = batch, no look-ahead. usage: python scripts/intraf_parity.py [--month 2026-11]"""
import argparse
import pickle
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config, intra5, intraf  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument("--month", default="2026-11"); ap.add_argument("--model", default=None)
a = ap.parse_args(); M = pd.Period(a.month, "M")
P = config.DATA / "processed"
bars_all = load()["bars"]
cal = cal_mod.load_all()
w0 = M.start_time.tz_localize("UTC") - pd.Timedelta(days=130)
bars = bars_all[(bars_all.index >= w0) & (bars_all.index < (M + 1).start_time.tz_localize("UTC"))]
b = intra5.base(bars)
F = intraf.families(bars, b); R = intraf.rows(bars, b, F, cal)
MOM = intraf.old_moments(bars, config.DATA / "live" / "parity_tmp"); R = intraf.add_consensus(R, MOM)  # arm F
ts = bars.index
F["ts"] = ts[F.i.to_numpy()]; R["ts"] = ts[R.i.to_numpy()]
# research
RF = pd.read_parquet(P / "intra_f_e2m_fam.parquet"); RF = RF[RF.family.isin(intraf.FAMS)]
RR = pd.read_parquet(P / "intra_f_e2m_rows.parquet")
RF["ts"] = bars_all.index[RF.i.to_numpy()]; RR["ts"] = bars_all.index[RR.i.to_numpy()]
cmp0 = w0 + pd.Timedelta(days=30)
cend = min(M.end_time.tz_localize("UTC"), pd.Timestamp("2026-11-26 23:59", tz="UTC"))
inw = lambda x: x[(x.ts >= cmp0) & (x.ts <= cend)]  # noqa: E731
f_live = set(map(tuple, inw(F)[["ts", "family", "trig"]].astype(str).to_numpy()))
f_res = set(map(tuple, inw(RF)[["ts", "family", "trig"]].astype(str).to_numpy()))
print(f"1) candidates {cmp0:%Y-%m-%d}→{cend:%Y-%m-%d}: live {len(f_live)}, research {len(f_res)}, common {len(f_live & f_res)}, "
      f"live-only {len(f_live - f_res)}, research-only {len(f_res - f_live)}")
for fam in intraf.FAMS:
    lv = {x for x in f_live if x[1] == fam}; rs = {x for x in f_res if x[1] == fam}
    print(f"   {fam:9s} live {len(lv):5d} research {len(rs):5d} common {len(lv & rs):5d}")
J = inw(R).merge(inw(RR), on=["ts", "side"], suffixes=("", "_r"))
feats = [c for c in intraf.BASE_FEAT if c not in ("with_trigger",) and c + "_r" in J]
d = pd.DataFrame({c: (J[c].astype(float) - J[c + "_r"].astype(float)).abs() for c in feats})
print(f"   features on {len(J)} common rows: max |diff| {d.max().max():.2e}; columns with diff > 1e-6:",
      {c: round(float(d[c].max()), 5) for c in feats if d[c].max() > 1e-6})
# 2) picks of month M
if a.model:
    with open(a.model, "rb") as f_:
        art = pickle.load(f_)
    S = intraf.select(intraf.best_scores(art["models"], R, F), art["thr"])
    S["ts"] = ts[S.i.to_numpy()]
    S = S[(S.ts >= M.start_time.tz_localize("UTC")) & (S.ts <= cend)]
    BK = pd.read_parquet(P / "intra_fx_step3_books.parquet"); BK = BK[BK.book.str.startswith("ARM F")]   # research arm F
    cend2 = min(cend, pd.Timestamp("2026-11-05 21:00", tz="UTC"))                      # research arm F ends 2026-11-05
    S = S[S.ts <= cend2]
    BK["ts"] = bars_all.index[BK.i.to_numpy()]; BK = BK[(BK.m == M) & (BK.ts <= cend2)]
    a_ = set(zip(S.ts, S.side)); b_ = set(zip(BK.ts, BK.side))
    print(f"2) picks {M}: live {len(a_)}, research {len(b_)}, common {len(a_ & b_)} "
          f"(Jaccard {len(a_ & b_) / max(len(a_ | b_), 1):.2f}); threshold live {art['thr']:.4f}")
    # 3) bar-by-bar on the busiest day of the picks
    from run_intraf import signals_at  # noqa: E402
    day = S.ts.dt.floor("D").value_counts().idxmax()
    pos = np.flatnonzero((ts >= day) & (ts < day + pd.Timedelta(days=1)))
    inc = []
    for p in pos:
        sb = bars.iloc[:p + 1]
        s1 = signals_at(sb, np.array([p]), cal, art, mom_fn=lambda x: MOM[MOM.time_utc <= x.index[-1] + pd.Timedelta(minutes=1)])
        inc += [(ts[i], sd) for i, sd in zip(s1.i, s1.side)]
    bat = {(t, sd) for t, sd in zip(S.ts, S.side) if day <= t < day + pd.Timedelta(days=1)}
    print(f"3) bar-by-bar {day:%Y-%m-%d} ({len(pos)} bars): incremental {len(inc)}, batch {len(bat)}, equal {set(inc) == bat}")
