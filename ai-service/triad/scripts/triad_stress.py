"""TRIAD P2 cluster stress test (docs/TRIAD_STRESS.md). Fixed 0.01 lot (1 oz per $1) x weight, $10k, 2026 TRIAD book.
Writes reports/triad_stress.md."""
import heapq
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "scripts"); sys.path.insert(0, "src")
from tsr import calendar as tcal  # noqa: E402
from tsr import config  # noqa: E402

src = open("scripts/account_backtest_2026.py", encoding="utf-8").read().split("def run(")[0]
exec(src)                                   # -> bars, idx, A, T (book, e, x, side, stop, r, w, t_in, t_out, ep), START, END
c = bars.close.to_numpy(); spr = bars.spread.to_numpy(); n = len(c)
PRI = {"v1.2": 0, "INTRA-5": 1, "INTRA-F": 2}
NAME = {"v1.2": "LEVELS", "INTRA-5": "TREND", "INTRA-F": "SWARM"}
T = T.assign(pri=T.book.map(PRI)).sort_values(["e", "pri"]).reset_index(drop=True)
T["usd"] = T.r * T.stop * T.w                                          # $ at 0.01 lot x weight
i0, i1 = idx.searchsorted(START), idx.searchsorted(END)
md = ["# TRIAD P2 — cluster stress test\n", "Pre-registration: docs/TRIAD_STRESS.md. Fixed 0.01 lot × weight, $10k, "
      f"book 2026-01-01 → 2026-11-05, {len(T)} trades, net ${T.usd.sum():,.0f}.\n"]


def paths(B):
    """per-bar arrays over [i0, i1): long count, short count, net oz, balance, equity."""
    L = np.zeros(n + 1); S = np.zeros(n + 1); NZ = np.zeros(n + 1); S1 = np.zeros(n + 1); S0 = np.zeros(n + 1); RL = np.zeros(n + 1)
    e, x, s, w = B.e.to_numpy(), np.minimum(B.x.to_numpy(), n - 1), B.side.to_numpy(), B.w.to_numpy()
    np.add.at(L, e, (s > 0) * 1.0); np.add.at(L, x, -1.0 * (s > 0))
    np.add.at(S, e, (s < 0) * 1.0); np.add.at(S, x, -1.0 * (s < 0))
    np.add.at(NZ, e, s * w); np.add.at(NZ, x, -s * w)
    np.add.at(S1, e, s * w); np.add.at(S1, x, -s * w)
    np.add.at(S0, e, s * w * B.ep.to_numpy()); np.add.at(S0, x, -s * w * B.ep.to_numpy())
    np.add.at(RL, x, B.usd.to_numpy())
    cs = lambda a: np.cumsum(a)[i0:i1]  # noqa: E731
    Lc, Sc, NZc, S1c, S0c = cs(L), cs(S), cs(NZ), cs(S1), cs(S0)
    bal = 10_000 + np.cumsum(RL)[i0:i1] - RL[i0:i1]                    # realised before this bar
    eq = bal + RL[i0:i1] + (S1c * c[i0:i1] - S0c)                      # incl. trades closed at this bar
    return Lc, Sc, NZc, bal, eq


# ---------------- Part A: exposure
L, S, NZ, bal, eq = paths(T)
same = np.maximum(L, S); tt = idx[i0:i1]
qs = lambda a: {f"p{q}": float(np.quantile(a, q / 100)) for q in (50, 90, 99)} | {"max": float(a.max())}  # noqa: E731
active = (L + S) > 0
A1 = pd.DataFrame([{"what": "same-side open positions (bars with any open)", **qs(same[active])},
                   {"what": "|net oz| (bars with any open)", **qs(np.abs(NZ[active]))}]).round(1)
top = pd.Series(same, index=tt).groupby(tt.tz_convert("America/New_York").date).max().sort_values(ascending=False).head(10)
md += ["## A — exposure\n", A1.to_markdown(index=False),
       f"\nShare of open-market time with ≥ 20 same-side: {100 * (same[active] >= 20).mean():.1f}%, ≥ 40: {100 * (same[active] >= 40).mean():.2f}%\n",
       "Top 10 days by max same-side count: " + ", ".join(f"{d} ({int(v)})" for d, v in top.items()) + "\n"]

# ---------------- Part B: shock library 2024-01 -> 2026-11
j0 = idx.searchsorted(pd.Timestamp("2024-01-01", tz="UTC"))
cal = tcal.load_all(); ev = cal[(cal.currency == "USD") & (cal.importance >= 3)].ts.dt.tz_convert("UTC")
evi = idx.searchsorted(pd.DatetimeIndex(ev))
near = np.zeros(n, bool)
for k in evi:
    near[max(k - 10, 0):min(k + 11, n)] = True
lib = {}
rows = []
for k in (1, 5, 15, 60):
    t = np.arange(j0, n - k)
    gap = (idx[t + k] - idx[t]) <= pd.Timedelta(minutes=k + 5)       # skip session breaks / weekends
    t = t[gap & np.isfinite(A[t]) & (A[t] > 0)]
    u = np.abs(c[t + k] - c[t]) / A[t]
    nn = ~near[t]
    lib[k] = {"p999": np.quantile(u, 0.999), "max": u.max(), "max_nonews": u[nn].max(),
              "usd_max": float(np.abs(c[t + k] - c[t]).max()), "usd_p999": float(np.quantile(np.abs(c[t + k] - c[t]), 0.999))}
    imax = t[np.argmax(u)]
    rows.append({"k min": k, "p99.9 (ATR)": np.quantile(u, 0.999), "max (ATR)": u.max(), "p99.9 non-news": np.quantile(u[nn], 0.999),
                 "max non-news": u[nn].max(), "max at": str(idx[imax])[:16], "$ move then": abs(c[imax + k] - c[imax])})
md += ["\n## B — shock library (GOLD M1 2024-01 → 2026-11, |Δclose| ÷ H1 ATR)\n", pd.DataFrame(rows).round(2).to_markdown(index=False)]
Ai = A[i0:i1]
USD = {"$-p999 5 min (post-hoc)": lib[5]["usd_p999"], "$-MAX5 (post-hoc)": lib[5]["usd_max"], "$-MAX60 (post-hoc)": lib[60]["usd_max"]}
scen = {"S-p999 (k=5)": lib[5]["p999"], "S-MAX5": lib[5]["max"], "S-MAX5 non-news": lib[5]["max_nonews"], "S-MAX60": lib[60]["max"]}


def shock_table(NZ, bal):
    out = []
    for nm, m in scen.items():
        loss = np.abs(NZ) * m * np.nan_to_num(Ai)
        j = int(np.argmax(loss))
        out.append({"scenario": nm, "shock": m, "worst loss $": loss[j], "% of balance": 100 * loss[j] / bal[j],
                    "when": str(tt[j])[:16], "net oz then": NZ[j], "ATR then": Ai[j]})
    for nm, usd in USD.items():                       # POST-HOC: shock in $, not scaled by ATR
        loss = np.abs(NZ) * usd
        j = int(np.argmax(loss))
        out.append({"scenario": nm, "shock": usd, "worst loss $": loss[j], "% of balance": 100 * loss[j] / bal[j],
                    "when": str(tt[j])[:16], "net oz then": NZ[j], "ATR then": Ai[j]})
    return pd.DataFrame(out)


SB = shock_table(NZ, bal)
real = {k: float(np.min(eq[k:] - eq[:-k])) for k in (5, 60)}
md += ["\n### Shock loss on the 2026 book (applied against the net side at every minute)\n", SB.round(2).to_markdown(index=False),
       f"\nReality check — worst REAL equity drop of the book in 2026: 5 min ${real[5]:,.0f}, 60 min ${real[60]:,.0f}. "
       f"Max equity DD ${float(np.min(eq - np.maximum.accumulate(eq))):,.0f}.\n"]

# ---------------- Part C: cost stress
T["sprx"] = spr[T.e] + spr[np.minimum(T.x, n - 1)]
stopped = T.r <= -0.98
rows = []
for nm, extra in [("base", 0 * T.sprx), ("spread x2", 1 * T.sprx), ("spread x3", 2 * T.sprx),
                  ("stop slip +$0.50", 0.5 * stopped), ("stop slip +$1", 1.0 * stopped), ("stop slip +$2", 2.0 * stopped)]:
    usd = T.usd - extra * T.w
    for b, g in T.assign(u=usd, rr=usd / (T.stop * T.w)).groupby("book"):
        rows.append({"stress": nm, "brain": NAME[b], "net $": g.u.sum(), "R/trade": g.rr.mean()})
    rows.append({"stress": nm, "brain": "TRIAD", "net $": usd.sum(), "R/trade": np.nan})
C = pd.DataFrame(rows).pivot_table(index="stress", columns="brain", values="net $", sort=False)
CR = pd.DataFrame(rows).dropna().pivot_table(index="stress", columns="brain", values="R/trade", sort=False)
md += ["\n## C — cost stress, net $ (0.01 lot)\n", C.round(0).to_markdown(), "\nR per trade\n", CR.round(3).to_markdown(),
       f"\nStopped trades: {int(stopped.sum())} of {len(T)}; median spread at entry ${np.median(spr[T.e]):.2f}.\n"]


# ---------------- Part D: circuit breaker
def breaker(N):
    if N is None:
        return T
    keep, open_ = [], {1: [], -1: []}
    for k, (e, x, s) in enumerate(zip(T.e.to_numpy(), T.x.to_numpy(), T.side.to_numpy())):
        h = open_[s]
        while h and h[0] <= e:
            heapq.heappop(h)
        if len(h) < N:
            heapq.heappush(h, x); keep.append(k)
    return T.iloc[keep]


rows = []
base_net = T.usd.sum()
for N in (10, 15, 20, 30, 40, None):
    B = breaker(N)
    L_, S_, NZ_, bal_, eq_ = paths(B)
    sb = shock_table(NZ_, bal_).set_index("scenario")
    rows.append({"N": "∞" if N is None else N, "trades": len(B), "net $": B.usd.sum(), "given up $": base_net - B.usd.sum(),
                 "given up %": 100 * (base_net - B.usd.sum()) / base_net,
                 "max equity DD $": float(np.min(eq_ - np.maximum.accumulate(eq_))),
                 "worst S-MAX5 $": sb.loc["S-MAX5", "worst loss $"], "worst S-MAX5 % bal": sb.loc["S-MAX5", "% of balance"],
                 "worst S-MAX60 $": sb.loc["S-MAX60", "worst loss $"],
                 "post-hoc $-MAX5 $": sb.loc["$-MAX5 (post-hoc)", "worst loss $"], "post-hoc $-MAX5 % bal": sb.loc["$-MAX5 (post-hoc)", "% of balance"],
                 "post-hoc $-MAX60 $": sb.loc["$-MAX60 (post-hoc)", "worst loss $"]})
Dt = pd.DataFrame(rows)
inf = Dt[Dt.N == "∞"].iloc[0]
ok = Dt[(Dt.N != "∞") & (Dt["given up %"] <= 10) & (Dt["worst S-MAX5 $"] <= 0.7 * inf["worst S-MAX5 $"])]
rec = f"N = {ok.iloc[0].N}" if len(ok) else "none (no N meets both rules) → no breaker"
md += ["\n## D — circuit breaker (max open positions per side, all brains)\n", Dt.round(1).to_markdown(index=False),
       f"\n**Registered decision rule → {rec}.**\n"]
(config.REPORTS / "triad_stress.md").write_text("\n".join(md), encoding="utf-8")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
print("\n".join(md))
