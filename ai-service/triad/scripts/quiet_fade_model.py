"""QUIET-FADE step 3 (docs/QUIET_FADE.md): monthly 3-seed LightGBM regression on 24 months (rows exited before the test
month), 3 rows per quiet day threshold from the previous 3 months, placebos, gates, portfolio. One planned run.
Writes reports/quiet_fade.md and data/processed/quiet_fade_daily_R.parquet."""
import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor

from tsr import config, intra5
from tsr.pipeline import PARAMS

P = config.DATA / "processed"
R = pd.read_parquet(P / "quiet_fade_rows.parquet")
R["m"] = R.entry_time.dt.tz_convert(None).dt.to_period("M")
R["d"] = R.entry_time.dt.tz_convert("America/New_York").dt.date
FEAT = ["family", "with_trigger", "side"] + intra5.CTX + ["pred", "E_h1", "dev_twap_E", "used_E", "to_sess_high_E",
                                                        "to_sess_low_E", "min_since_sess_high", "min_since_sess_low",
                                                        "trend02", "cross02", "min_since_02"]
X = R[FEAT].astype(float)
months = pd.period_range("2017-01", "2026-11", freq="M")
qdays = R.groupby("m")["day"].nunique()
SC = P / "quiet_fade_scores.npy"
if SC.exists():
    p = np.load(SC)
else:
    ps = []
    for seed in (0, 1, 2):
        q = np.full(len(R), np.nan)
        for M in months:
            mstart = M.start_time.tz_localize("UTC")
            tr = ((R.m >= M - 24) & (R.m <= M) & (R.exit_time < mstart)).to_numpy(); te = (R.m == M).to_numpy()
            if te.sum() == 0 or tr.sum() < 1500:
                continue
            q[te] = LGBMRegressor(**PARAMS, random_state=seed).fit(X[tr], R.r[tr].clip(-1.2, 4.0)).predict(X[te])
        ps.append(q); print("seed", seed, flush=True)
    p = np.nanmean(np.vstack(ps), axis=0); np.save(SC, p)
PER_DAY = 3
sel = np.zeros(len(R), bool)
for k, M in enumerate(months):
    if k < 3:
        continue
    prev = R.m.isin(months[k - 3:k]).to_numpy() & np.isfinite(p)
    if prev.sum() == 0:
        continue
    nd = int(qdays.reindex(months[k - 3:k]).fillna(0).sum())
    thr = np.quantile(p[prev], 1 - min(PER_DAY * nd / prev.sum(), 1.0))
    sel |= (R.m == M).to_numpy() & np.isfinite(p) & (p >= thr)
B = R[sel].assign(score=p[sel]).sort_values(["entry_idx", "score"], ascending=[True, False]).drop_duplicates("entry_idx")
first_m = R.m[np.isfinite(p)].min()

Fc = pd.read_parquet(P / "quiet_fade_forecast.parquet")
I5 = pd.read_parquet(P / "intra5_daily_R.parquet")["intra5_cd_tp2_R"]
V12 = pd.read_parquet(P / "v12_daily_R.parquet")["v12_R"]
ALLD = pd.Index(sorted(set(Fc.date) | set(I5.index)))
V12_END = pd.Timestamp("2026-11-05").date()
END = pd.Timestamp("2026-12-31").date()


def days(lo, hi):
    lo, hi = pd.Timestamp(lo).date(), (pd.Timestamp(hi).date() if not hasattr(hi, "year") else hi)
    return pd.Index([d for d in ALLD if lo <= d <= hi])


def daily(x, dd_):
    return x.groupby(x.d).r.sum().reindex(dd_, fill_value=0.0)


def dd_stats(day):
    eq = day.cumsum(); mdd = (eq - eq.cummax()).min()
    return day.sum(), mdd, day.sum() / abs(mdd) if mdd < 0 else np.nan, day.mean() / day.std() * np.sqrt(252) if day.std() > 0 else np.nan


def stats(x, lo, hi):
    dd_ = days(lo, hi)
    g = x[x.d.isin(set(dd_))]
    day = daily(g, dd_); tot, mdd, rd, sh = dd_stats(day)
    nq = R[R.d.isin(set(dd_))]["day"].nunique()
    return {"trades": len(g), "R": g.r.mean(), "t": g.r.mean() / (g.r.std() / np.sqrt(len(g))) if len(g) > 2 else np.nan,
            "/quiet day": len(g) / max(nq, 1), "totR": tot, "Sharpe(d)": sh, "maxDD": mdd, "ret/DD": rd}


lo17 = max(first_m.start_time, pd.Timestamp("2017-01-01"))
PER = (("2017-23", lo17, "2023-12-31"), ("2024-01 → end", "2024-01-01", "2026-12-31"), ("2025-01 → end", "2025-01-01", "2026-12-31"))
T = pd.DataFrame([{"period": n, **stats(B, lo, hi)} for n, lo, hi in PER]).set_index("period")

# placebos
pair = {}
for cid, g in R.groupby("cid"):
    if len(g) == 2:
        a_, b_ = g.index; pair[a_] = b_; pair[b_] = a_
idx_sel = B.index.to_numpy()
pl = {"P-SIDE": [], "P-PICK": []}
D24, D25 = pd.Timestamp("2024-01-01").date(), pd.Timestamp("2025-01-01").date()
for seed in range(20):
    rng = np.random.default_rng(seed)
    flip = rng.random(len(idx_sel)) < .5
    Z = R.loc[[pair.get(i, i) if f else i for i, f in zip(idx_sel, flip)]]
    pl["P-SIDE"].append((Z[Z.d >= D24].r.mean(), Z[Z.d >= D25].r.mean()))
    pick = []
    for M, g in B.groupby("m"):
        pool = np.flatnonzero((R.m == M).to_numpy()); pick += list(rng.choice(pool, size=min(len(g), len(pool)), replace=False))
    Z = R.loc[pick]
    pl["P-PICK"].append((Z[Z.d >= D24].r.mean(), Z[Z.d >= D25].r.mean()))
PL = {k: np.array(v) for k, v in pl.items()}

# correlations and portfolio
gates = []
corr_rows, port_rows = [], []
for k, (n, lo) in enumerate((("2024-01 → end", "2024-01-01"), ("2025-01 → end", "2025-01-01"))):
    st = T.loc[n]
    g1 = st.R > 0 and st.t >= 2
    q95s, q95p = np.quantile(PL["P-SIDE"][:, k], .95), np.quantile(PL["P-PICK"][:, k], .95)
    g2 = st.R > q95s and st.R > q95p
    dA = days(lo, END); qf = daily(B, dA); i5 = I5.reindex(dA, fill_value=0.0)
    c_i5 = qf.corr(i5)
    dV = days(lo, V12_END); qfv = daily(B, dV); v = V12.reindex(dV, fill_value=0.0); i5v = I5.reindex(dV, fill_value=0.0)
    c_v = qfv.corr(v)
    g4 = c_i5 <= 0 and c_v <= 0.10
    base = dd_stats(v + 0.5 * i5v); withq = dd_stats(v + 0.5 * i5v + 0.5 * qfv)
    g5 = withq[2] > base[2]
    corr_rows.append({"window": n, "corr INTRA-5": c_i5, "corr v1.2 (to 11-05)": c_v,
                      "P-SIDE q95": q95s, "P-PICK q95": q95p, "P-SIDE median": np.median(PL["P-SIDE"][:, k]),
                      "P-PICK median": np.median(PL["P-PICK"][:, k])})
    for nm, sres in (("v1.2 + INTRA-5×0.5", base), ("+ QUIET-FADE×0.5", withq)):
        port_rows.append({"window": n + " (to 2026-11-05)", "book": nm, "totR": sres[0], "maxDD": sres[1], "ret/DD": sres[2],
                          "Sharpe(d)": sres[3]})
    gates += [(f"G1 R>0 & t≥2 [{n}]", g1, f"R {st.R:+.3f}, t {st.t:.2f}"),
              (f"G2 > both placebo q95 [{n}]", g2, f"{st.R:+.3f} vs P-SIDE {q95s:+.3f} / P-PICK {q95p:+.3f}"),
              (f"G4 corr INTRA-5 ≤ 0 & v1.2 ≤ 0.10 [{n}]", g4, f"{c_i5:+.3f} / {c_v:+.3f}"),
              (f"G5 portfolio ret/DD up [{n}]", g5, f"{base[2]:.2f} → {withq[2]:.2f}")]
s17 = T.loc["2017-23"]
gates.insert(0, ("G3 2017-23 ≥ −0.03R", s17.R >= -0.03, f"R {s17.R:+.3f} (from {first_m})"))
G = pd.DataFrame(gates, columns=["gate", "pass", "value"])
G["pass"] = G["pass"].map({True: "PASS", False: "FAIL"})
verdict = "PASS" if (G["pass"] == "PASS").all() else "FAIL"

Y = B.groupby(B.entry_time.dt.year).r.agg(["size", "mean", "sum"])
Fm = B[B.d >= D24].groupby("family").r.agg(["size", "mean", "sum"]).rename(index={0: "TWAPX", 1: "SESSREJ", 2: "PDFAIL"})
Wt = B[B.d >= D24].groupby("with_trigger").r.agg(["size", "mean"])
dA = days("2024-01-01", END); qf = daily(B, dA); i5 = I5.reindex(dA, fill_value=0.0)
traded = qf.index[(qf != 0)]
cond = pd.DataFrame({"QF day R": qf[traded], "I5": i5[traded]})
cond["INTRA-5 day"] = np.select([cond.I5 <= -1, cond.I5 >= 1], ["loss ≤ −1R", "win ≥ +1R"], "other")
CD = cond.groupby("INTRA-5 day")["QF day R"].agg(["size", "mean", "sum"])
pd.DataFrame({"quiet_fade_R": daily(B, days("2017-01-01", END))}).to_parquet(P / "quiet_fade_daily_R.parquet")

md = [open("docs/QUIET_FADE.md", encoding="utf-8").read(), "\n\n# Results (one run)\n",
      f"Selected trades: {len(B)}; first modelled month {first_m}.\n", T.round(3).to_markdown(),
      "\n## Placebos and correlations\n", pd.DataFrame(corr_rows).round(3).to_markdown(index=False),
      "\n## Portfolio (daily R, v1.2 × 1)\n", pd.DataFrame(port_rows).round(3).to_markdown(index=False),
      "\n## Gates\n", G.to_markdown(index=False), f"\n**Verdict: {verdict}**",
      "\n## R by year\n", Y.round(3).to_markdown(), "\n## By family, 2024 → end\n", Fm.round(3).to_markdown(),
      "\n## With / against trigger, 2024 → end\n", Wt.round(3).to_markdown(),
      "\n## QUIET-FADE day R by INTRA-5 day result (days QUIET-FADE traded, 2024 → end)\n", CD.round(3).to_markdown()]
(config.REPORTS / "quiet_fade.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[1:]))
