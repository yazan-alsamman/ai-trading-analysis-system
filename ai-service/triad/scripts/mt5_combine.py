import numpy as np, pandas as pd
def load(tag):
    d = pd.read_csv(f"deals_{tag}.csv")
    for c in ("Volume", "Price", "Commission", "Swap", "Profit", "Balance"):
        d[c] = pd.to_numeric(d[c].astype(str).str.replace(" ", ""), errors="coerce")
    d = d[d.Type.isin(["buy", "sell"])].copy()
    d["t"] = pd.to_datetime(d.Time, format="%Y.%m.%d %H:%M:%S")
    d["net"] = d.Profit.fillna(0) + d.Commission.fillna(0) + d.Swap.fillna(0)
    d["ret"] = d.net / (d.Balance - d.net)          # return on the balance before the deal
    d["date"] = d.t.dt.date                          # server date
    return d
V, I = load("v12"), load("intra5")
days = pd.Index(sorted(set(V.date) | set(I.date)))
rv = V.groupby("date").ret.sum().reindex(days, fill_value=0.0)
ri = I.groupby("date").ret.sum().reindex(days, fill_value=0.0)
def st(r, name):
    eq = (1 + r).cumprod(); dd = (eq / eq.cummax() - 1).min()
    mon = (1 + r).groupby(pd.PeriodIndex(pd.to_datetime(r.index), freq="M")).prod() - 1
    tot = eq.iloc[-1] - 1
    return {"book": name, "total %": 100 * tot, "max DD % (daily close)": 100 * dd, "return/DD": tot / abs(dd),
            "Sharpe (daily)": r.mean() / r.std() * np.sqrt(252), "worst day %": 100 * r.min(), "worst month %": 100 * mon.min(),
            "losing months": int((mon < 0).sum()), "months": len(mon)}
rows = [st(rv, "v1.2 (0.25%)"), st(ri, "INTRA-5 TP2 (0.125%)"), st(rv + ri, "COMBINED (current sizes)"),
        st(1.2 * rv + 0.624 * ri, "COMBINED ERC (0.30% / 0.078%)")]
T = pd.DataFrame(rows)
pd.set_option("display.width", 250)
print(T.round(2).to_string(index=False))
print("daily corr v1.2 vs INTRA-5:", round(rv.corr(ri), 3), " days:", len(days))
for y in (2025, 2026):
    m = np.array([d.year == y for d in days])
    print(y, pd.DataFrame([st(rv[m], "v1.2"), st(ri[m], "INTRA-5"), st((rv + ri)[m], "COMBINED")]).round(2)[["book", "total %", "max DD % (daily close)", "Sharpe (daily)"]].to_string(index=False))
mon = pd.DataFrame({"v1.2 %": rv, "INTRA-5 %": ri, "combined %": rv + ri}).groupby(pd.PeriodIndex(pd.to_datetime(days), freq="M")).sum() * 100
print(mon.round(1).to_string())
mon.round(2).to_csv("combined_monthly.csv")
