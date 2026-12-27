"""INTRA-F-X step 1 checks (docs/INTRA_FX.md): FxPro-vs-INZO parity and overlap with INTRA-F-6 moments. No outcomes.
Writes reports/intra_fx_step1.md and data/processed/intra_fx_families_kept.json."""
import json

import numpy as np
import pandas as pd

from tsr import config

P = config.DATA / "processed"
FX = pd.read_parquet(P / "intra_fx_sig_fxpro.parquet"); IZ = pd.read_parquet(P / "intra_fx_sig_inzo.parquet")
END_IZ = pd.Timestamp("2026-01-09 21:00", tz="UTC")


def match_share(a, b, tol_min):
    """share of rows of a with a row of b within ±tol and the same dir (per family)."""
    out = {}
    for fam, ga in a.groupby("family"):
        gb = b[b.family == fam]
        if gb.empty:
            out[fam] = 0.0; continue
        res = []
        for d in (1.0, -1.0):
            ta = np.sort(ga[ga.dir == d].time_utc.dt.as_unit("ns").astype("int64").to_numpy()); tb = np.sort(gb[gb.dir == d].time_utc.dt.as_unit("ns").astype("int64").to_numpy())
            if len(ta) == 0:
                continue
            if len(tb) == 0:
                res.append(np.zeros(len(ta), bool)); continue
            k = np.searchsorted(tb, ta); lo = tb[np.clip(k - 1, 0, len(tb) - 1)]; hi = tb[np.clip(k, 0, len(tb) - 1)]
            res.append(np.minimum(np.abs(ta - lo), np.abs(hi - ta)) <= tol_min * 60e9)
        out[fam] = float(np.concatenate(res).mean()) if res else np.nan
    return pd.Series(out)


fx_o = FX[FX.time_utc <= END_IZ]; iz_o = IZ[IZ.time_utc >= FX.time_utc.min()]
par_iz = match_share(iz_o, fx_o, 10)       # INZO moments found on FxPro
par_fx = match_share(fx_o, iz_o, 10)       # FxPro moments found on INZO
# INTRA-F-6 candidate moments (trigger side), 2024-01 → 2026-11
R = pd.read_parquet(P / "intra_f_e2m_rows.parquet", columns=["i", "entry_time"]).drop_duplicates("i")
F6 = pd.read_parquet(P / "intra_f_e2m_fam.parquet")
F6 = F6[F6.family.isin(["DAYEXT", "LEVEL", "IMPULSE", "COMPRESS", "PULLBACK", "PREVBAR"])].merge(R, on="i")
F6 = pd.DataFrame({"family": "F6", "time_utc": F6.entry_time - pd.Timedelta(minutes=1), "dir": F6.trig.astype(float)})
w = FX[(FX.time_utc >= "2024-01-01") & (FX.time_utc <= "2026-11-05 23:59")]
ov = match_share(w.assign(family=w.family), pd.concat([F6.assign(family=f) for f in w.family.unique()]), 15)
days25 = FX[(FX.time_utc >= "2025-01-01") & (FX.time_utc < "2026-01-01")].time_utc.dt.date.nunique()
n25 = FX[(FX.time_utc >= "2025-01-01") & (FX.time_utc < "2026-01-01")].groupby("family").size() / days25
T = pd.DataFrame({"group": FX.groupby("family").group.first(), "n FxPro": FX.groupby("family").size(),
                  "per day 2025": n25, "parity INZO→FxPro": par_iz, "parity FxPro→INZO": par_fx, "overlap INTRA-F-6": ov})
T["parity"] = T[["parity INZO→FxPro", "parity FxPro→INZO"]].min(axis=1)
T["KEEP"] = (T.parity >= 0.70) & (T["overlap INTRA-F-6"] < 0.30)
T["why dropped"] = np.where(T.parity < 0.70, "feed parity < 70%", np.where(T["overlap INTRA-F-6"] >= 0.30, "overlap ≥ 30%", ""))
T = T.sort_values(["KEEP", "group", "per day 2025"], ascending=[False, True, False])
keep = T[T.KEEP].index.tolist()
(P / "intra_fx_families_kept.json").write_text(json.dumps(keep, indent=1))
md = ["# INTRA-F-X step 1 — feed parity and overlap with INTRA-F-6 (no outcomes)\n",
      "Pre-registration: docs/INTRA_FX.md. Parity = share of one feed's moments found on the other within ±10 min, same direction "
      "(2016-02 → 2026-01-09; the min of both ways). Overlap = share of FxPro moments 2024-01 → 2026-11-05 within ±15 min and the "
      "same side of an INTRA-F-6 candidate (trigger side).\n",
      f"**Kept: {len(keep)} of {len(T)} families.**\n", T.round(3).to_markdown()]
(config.REPORTS / "intra_fx_step1.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[2:]))
