"""NQ path N2 — Nasdaq-native candidate events from the N1 leads (docs/NQ_DESIGN.md §2). Design years 2016-03 → 2021-12 ONLY.
Definitions and gate fixed BEFORE running (2026-11-26).

Regime (causal): today's daily ATR (of completed days) ranked against the previous 250 trading days; HIGH = top third.
A = H1 ATR at the event. Trades: market entry at the next open, Raw-style Nasdaq costs (spread × 1.5), forced exit at 15:59 NY.
F1 HV-MOMENTUM  high-vol days only; every 30 min 10:00–15:00 NY; side = sign(close − cash open); SL 1 A, TP 1R.
                CONTRAST: the same on non-high-vol days. PLACEBO: the same high-vol events with a random side.
F2 CALM-FADE    non-high-vol days; at 10:30, 11:30, 12:30, 13:30, 14:30 NY, if the last 60 min moved ≥ 1 A: fade it; SL 1 A, TP 1R,
                max 60 min. PLACEBO: random side.
F3 BIG-GAP FILL cash open gap vs previous cash close > 0.6 D (also > 0.3 D shown): at 09:31 toward the previous close; TP = the
                previous close, SL = the same distance beyond the open (1:1); exit 15:59. PLACEBO: random side.
F4 PREV CASH H/L BREAK  first M1 close through the previous cash low (down) / high (up), 09:35–15:30; with the break; SL 1 A, TP 1R.
                PLACEBO: fake levels (real ± random 0.3–1.5 A) broken the same way.
GATE per family (design years): day-clustered t ≥ 2 on avg net R AND the placebo/contrast clearly below (avg R lower by ≥ 0.05),
AND ≥ 300 events/year (enough to train a model). Families with fewer events are reported; a rules-only path for them needs the
user's decision. Trials counted: 4 families (+ the 0.3 D gap row as information).
"""
import numpy as np
import pandas as pd

from tsr import config
from tsr.backtest import simulate
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars
from tsr.levels import htf_atr

COST = INSTRUMENTS["NAS100"]["cost"]
END = pd.Timestamp("2022-01-01", tz="UTC")
nq = load_bars("NAS100", end="2022-01-01")
nq = nq[nq.index < END]
idx = nq.index
ny = idx.tz_convert("America/New_York")
tod = np.asarray(ny.hour * 60 + ny.minute)
day = np.asarray((ny + pd.Timedelta(hours=6)).tz_localize(None).normalize())
o, h, l, c = (nq[k].to_numpy() for k in ("open", "high", "low", "close"))
A = htf_atr(nq, "1h", 24).to_numpy()
rng = np.random.default_rng(0)

F = pd.DataFrame({"day": day, "tod": tod, "o": o, "h": h, "l": l, "c": c})
g = F.groupby("day")
Dd = pd.DataFrame({"h": g.h.max(), "l": g.l.min(), "c": g.c.last()})
tr = np.maximum(Dd.h - Dd.l, np.maximum((Dd.h - Dd.c.shift()).abs(), (Dd.l - Dd.c.shift()).abs()))
Dd["D"] = tr.ewm(alpha=1 / 14, adjust=False, min_periods=5).mean().shift(1)
Dd["pct"] = Dd.D.rolling(250, min_periods=100).apply(lambda x: (x[:-1] < x[-1]).mean(), raw=True)
Dd["hv"] = Dd.pct >= 2 / 3
cash = (tod >= 570) & (tod < 960)
Cs = F[cash].groupby("day")
Dd["co"], Dd["cc"], Dd["ch"], Dd["cl"] = Cs.o.first(), Cs.c.last(), Cs.h.max(), Cs.l.min()
Dd["pcc"], Dd["pch"], Dd["pcl"] = Dd.cc.shift(1), Dd.ch.shift(1), Dd.cl.shift(1)
m = lambda col: Dd[col].reindex(day).to_numpy()   # noqa: E731
HV, CO, D_ = m("hv").astype(float) == 1, m("co"), m("D")
known = np.isfinite(m("pct"))
exit_ts = pd.DatetimeIndex(pd.to_datetime(day) + pd.Timedelta(hours=15, minutes=59)).tz_localize("America/New_York").tz_convert("UTC")


def trade(i, side, sl_dist, tp_r=1.0, tp_px=None, sl_px=None, max_bars=0):
    o_ = pd.DataFrame({"ts": idx[i], "side": side, "entry_type": "market", "force_exit_ts": exit_ts[i], "time_stop_bars": max_bars})
    if sl_px is not None:
        o_["sl"], o_["tp"] = sl_px, tp_px
    else:
        o_["sl_dist"], o_["tp_r"] = sl_dist, tp_r
    t = simulate(nq, o_, COST)
    return pd.DataFrame({"day": day[i], "r": np.where(t.filled, t.r, np.nan)}).dropna()


def summ(name, t):
    d = t.groupby("day").r.mean()
    yrs = pd.Series(pd.to_datetime(t.day)).dt.year
    by_year = t.groupby(yrs.to_numpy()).r.mean()
    return {"family": name, "events": len(t), "events/yr": len(t) / 5.83, "avg net R": t.r.mean(), "win": (t.r > 0).mean(),
            "day-clustered t": d.mean() / (d.std(ddof=1) / np.sqrt(len(d))) if len(d) > 2 else np.nan,
            "years > 0": f"{(by_year > 0).sum()}/{len(by_year)}", "by year": " ".join(f"{y % 100}:{v:+.2f}" for y, v in by_year.items())}


rows = []
# F1 / contrast / placebo
marks = cash & (tod >= 600) & (tod <= 900) & (tod % 30 == 29) & known & np.isfinite(A) & np.isfinite(CO)
side_mom = np.sign(c - CO).astype(int)
for name, sel, sd in (("F1 HV-MOMENTUM", marks & HV, None), ("  contrast: same on non-HV days", marks & ~HV, None),
                      ("  placebo: HV days, random side", marks & HV, "rand")):
    i = np.flatnonzero(sel & (side_mom != 0))
    s = rng.choice([-1, 1], len(i)) if sd == "rand" else side_mom[i]
    rows.append(summ(name, trade(i, s, A[i])))
# F2
hours = cash & np.isin(tod, [629, 689, 749, 809, 869]) & known & ~HV & np.isfinite(A)
mv = c - np.r_[np.full(60, np.nan), c[:-60]]
i = np.flatnonzero(hours & (np.abs(mv) >= A))
for name, s in (("F2 CALM-FADE (last 60 min ≥ 1 A)", -np.sign(mv[i]).astype(int)), ("  placebo: random side", rng.choice([-1, 1], len(i)))):
    rows.append(summ(name, trade(i, s, A[i], max_bars=60)))
# F3
gp = Dd.dropna(subset=["pcc", "co", "D"])
gp = gp.assign(gap=(gp.co - gp.pcc) / gp.D)
first_bar = pd.Series(np.arange(len(idx)), index=idx)[cash & (tod == 570)]
fb = pd.Series(first_bar.to_numpy(), index=day[first_bar.to_numpy()])
fb = fb[~fb.index.duplicated()]
for thr in (0.6, 0.3):
    G = gp[gp.gap.abs() > thr]
    G = G[G.index.isin(fb.index)]
    i = fb.reindex(G.index).to_numpy().astype(int)
    s = -np.sign(G.gap.to_numpy()).astype(int)
    dist = (G.co - G.pcc).abs().to_numpy()
    lab = f"F3 BIG-GAP FILL (gap > {thr} D)" + ("" if thr == 0.6 else " [info]")
    rows.append(summ(lab, trade(i, s, None, tp_px=G.pcc.to_numpy(), sl_px=G.co.to_numpy() - s * dist)))
    if thr == 0.6:
        rs = rng.choice([-1, 1], len(i))
        rows.append(summ("  placebo: random side, same 1:1 distances",
                         trade(i, rs, None, tp_px=G.co.to_numpy() + rs * dist, sl_px=G.co.to_numpy() - rs * dist)))
# F4
win = cash & (tod >= 575) & (tod < 930) & np.isfinite(A)
pc = np.r_[np.nan, c[:-1]]


def first_breaks(L, side):
    ok = win & np.isfinite(L) & ((pc > L) & (c < L) if side < 0 else (pc < L) & (c > L))
    i = np.flatnonzero(ok)
    return i[~pd.Series(day[i]).duplicated().to_numpy()]


real, fake = [], []
for col, sd in (("pcl", -1), ("pch", 1)):
    L = m(col)
    i = first_breaks(L, sd)
    real.append((i, np.full(len(i), sd)))
    off = pd.Series(rng.choice([-1, 1], len(Dd)) * rng.uniform(0.3, 1.5, len(Dd)), index=Dd.index).reindex(day).to_numpy()
    i2 = first_breaks(L + off * A, sd)
    fake.append((i2, np.full(len(i2), sd)))
for name, parts in (("F4 PREV CASH H/L BREAK", real), ("  placebo: fake levels", fake)):
    i = np.concatenate([p[0] for p in parts]); s = np.concatenate([p[1] for p in parts])
    rows.append(summ(name, trade(i, s, A[i])))
T = pd.DataFrame(rows)


def verdict(fam, ref):
    a, b = T.set_index("family").loc[fam], T.set_index("family").loc[ref]
    ok = a["day-clustered t"] >= 2 and a["avg net R"] - b["avg net R"] >= 0.05 and a["events/yr"] >= 300
    return f"- {fam.strip()}: **{'PASS' if ok else 'FAIL'}** (t {a['day-clustered t']:.2f}, vs control {a['avg net R'] - b['avg net R']:+.3f}R, {a['events/yr']:.0f}/yr)"


V = [verdict("F1 HV-MOMENTUM", "  placebo: HV days, random side"), verdict("F2 CALM-FADE (last 60 min ≥ 1 A)", "  placebo: random side"),
     verdict("F3 BIG-GAP FILL (gap > 0.6 D)", "  placebo: random side, same 1:1 distances"), verdict("F4 PREV CASH H/L BREAK", "  placebo: fake levels")]
md = [__doc__.replace("\n", "  \n"), "## Results (design years, net R per event)\n", T.round(3).to_markdown(index=False), "\n## Gate\n", "\n".join(V)]
(config.REPORTS / "nq_n2_events.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[1:]))
