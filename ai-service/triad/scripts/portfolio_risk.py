"""PORTFOLIO RISK (docs/PORTFOLIO_RISK.md): day-level risk rules for v1.2 + INTRA-5, and the kill-rule risk. One run.
Writes reports/portfolio_risk.md."""
import numpy as np
import pandas as pd

from tsr import config

P = config.DATA / "processed"
V = pd.read_parquet(P / "v12_daily_R.parquet")["v12_R"]
I = pd.read_parquet(P / "intra5_daily_R.parquet")["intra5_cd_tp2_R"]
days = sorted(set(pd.read_parquet(P / "quiet_fade_forecast.parquet").date) | set(V.index) | set(I.index))
days = pd.Index([d for d in days if pd.Timestamp("2017-04-01").date() <= d <= pd.Timestamp("2026-11-05").date()])
v = V.reindex(days, fill_value=0.0); i = I.reindex(days, fill_value=0.0)
v_live = pd.Series(np.array([d >= pd.Timestamp("2019-01-02").date() for d in days]), index=days)   # v1.2 series starts 2019
B0 = v + 0.5 * i

# ERC: monthly weights from the previous 250 days' std; sum = 1.5; B0 weights until both books have 250 days
m = pd.Series(pd.PeriodIndex(pd.to_datetime(days), freq="M"), index=days)
sv, si = v.rolling(250, min_periods=250).std().shift(1), i.rolling(250, min_periods=250).std().shift(1)
sv[~v_live.shift(250, fill_value=False)] = np.nan
first_of_month = m != m.shift(1)
wv = pd.Series(np.nan, index=days); wi = pd.Series(np.nan, index=days)
ok = first_of_month & sv.notna() & si.notna() & (sv > 0) & (si > 0)
inv_v, inv_i = 1 / sv[ok], 1 / si[ok]
wv[ok] = 1.5 * inv_v / (inv_v + inv_i); wi[ok] = 1.5 * inv_i / (inv_v + inv_i)
wv, wi = wv.ffill().fillna(1.0), wi.ffill().fillna(0.5)
ERC = wv * v + wi * i


def vt(book):
    s60 = book.rolling(60, min_periods=60).std()
    tgt = s60.rolling(250, min_periods=120).median()
    s = (tgt / s60).shift(1).clip(0.5, 1.5)
    return book * s.fillna(1.0), s.fillna(1.0)


VT, s_vt = vt(B0)
eq0 = B0.cumsum(); dd0 = eq0 - eq0.cummax()
s_dd = pd.Series(np.where(dd0.shift(1, fill_value=0.0) < -25, 0.5, 1.0), index=days)
DDC = B0 * s_dd
ERCVT, _ = vt(ERC)
BOOKS = {"B0 (current)": B0, "ERC": ERC, "VT": VT, "DDC": DDC, "ERC+VT": ERCVT}
WIN = (("2019-23", "2019-01-01", "2023-12-31"), ("2024-01 → 11-05", "2024-01-01", "2026-11-05"),
       ("2025-01 → 11-05", "2025-01-01", "2026-11-05"))


def stats(x):
    eq = x.cumsum(); mdd = (eq - eq.cummax()).min()
    mon = x.groupby(pd.PeriodIndex(pd.to_datetime(x.index), freq="M")).sum()
    return {"totR": x.sum(), "maxDD R": mdd, "ret/DD": x.sum() / abs(mdd), "Sharpe(d)": x.mean() / x.std() * np.sqrt(252),
            "worst month R": mon.min(), "worst day R": x.min(), "avg size vs B0": np.nan}


rows = []
for nm, lo, hi in WIN:
    sel = (days >= pd.Timestamp(lo).date()) & (days <= pd.Timestamp(hi).date())
    for b, x in BOOKS.items():
        r = {"window": nm, "book": b, **stats(x[sel])}
        r["avg size vs B0"] = x[sel].abs().sum() / B0[sel].abs().sum()
        rows.append(r)
T = pd.DataFrame(rows)
gate = []
for b in list(BOOKS)[1:]:
    ok_all = True
    for nm, _, _ in WIN:
        a = T[(T.window == nm) & (T.book == b)].iloc[0]; z = T[(T.window == nm) & (T.book == "B0 (current)")].iloc[0]
        ok_all &= (a["ret/DD"] >= z["ret/DD"]) and (a["Sharpe(d)"] >= z["Sharpe(d)"])
    gate.append({"rule": b, "passes (ret/DD and Sharpe ≥ B0 in all 3 windows)": "PASS" if ok_all else "FAIL"})
G = pd.DataFrame(gate)
passed = [g["rule"] for g in gate if g["passes (ret/DD and Sharpe ≥ B0 in all 3 windows)"] == "PASS"]

# kill-rule risk: stationary block bootstrap
rng = np.random.default_rng(0)


def boot_maxdd(x, horizon, paths=10000, mean_block=20):
    x = x.to_numpy(); n = len(x)
    out = np.empty(paths)
    for p in range(paths):
        idx = np.empty(horizon, int); k = 0
        while k < horizon:
            start = rng.integers(n); L = min(rng.geometric(1 / mean_block), horizon - k)
            idx[k:k + L] = (start + np.arange(L)) % n; k += L
        eq = np.cumsum(x[idx]); out[p] = (np.maximum.accumulate(np.r_[0, eq])[1:] - eq).max()
    return out


K = []
for src, lo in (("2024-01 → 11-05", "2024-01-01"), ("2019-01 → 11-05", "2019-01-01")):
    sel = days >= pd.Timestamp(lo).date()
    for b in ["B0 (current)"] + passed:
        x = BOOKS[b][sel]
        d63, d252 = boot_maxdd(x, 63), boot_maxdd(x, 252)
        K.append({"source": src, "book": b, "P(DD≥20%) 3 months @0.25%": (d63 * 0.25 >= 20).mean(),
                  "P(DD≥20%) 1 year @0.25%": (d252 * 0.25 >= 20).mean(),
                  "1-yr max DD median %": np.median(d252) * 0.25, "1-yr max DD q95 %": np.quantile(d252, .95) * 0.25,
                  "1R % for P(1-yr DD≥20%) ≤ 5%": 20 / np.quantile(d252, .95),
                  "expected 1-yr return % @0.25%": x.mean() * 252 * 0.25})
KT = pd.DataFrame(K)
md = [open("docs/PORTFOLIO_RISK.md", encoding="utf-8").read(), "\n\n# Results (one run)\n",
      "R in v1.2 units (1R = 0.25% of equity). The rules start once 250 days of history exist; before that they equal B0.\n",
      T.round(3).to_markdown(index=False), "\n## Gate\n", G.to_markdown(index=False),
      "\n## Kill-rule risk (block bootstrap, 10,000 paths)\n", KT.round(3).to_markdown(index=False),
      f"\nVT scale: median {s_vt[s_vt.index >= pd.Timestamp('2020-01-01').date()].median():.2f}, share of days at 0.5 "
      f"{(s_vt == 0.5).mean():.2f}; DDC at half size {(s_dd == 0.5).mean():.2%} of days."]
(config.REPORTS / "portfolio_risk.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[1:]))
