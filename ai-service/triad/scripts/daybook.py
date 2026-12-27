"""DAYBOOK screen (docs/DAYBOOK.md): invented daily-horizon ideas on FX / silver / NAS100, dev data only. One run.
Writes reports/daybook.md (+ data/processed/daybook_trades.parquet)."""
import numpy as np
import pandas as pd

from tsr import calendar as cal_mod
from tsr import config
from tsr.backtest import apply_swap, simulate
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars

P = config.DATA / "processed"
MKTS = ["EURUSD", "GBPUSD", "USDJPY", "USDCAD", "USDCHF", "XAGUSD", "NAS100"]
FX = MKTS[:5]
CCY = {"EURUSD": ("EUR", "USD"), "GBPUSD": ("GBP", "USD"), "USDJPY": ("JPY", "USD"), "USDCAD": ("CAD", "USD"),
       "USDCHF": ("CHF", "USD"), "XAGUSD": ("USD",), "NAS100": ("USD",)}
USD_SIGN = {"EURUSD": -1, "GBPUSD": -1, "USDJPY": 1, "USDCAD": 1, "USDCHF": 1}     # + = USD stronger when the pair rises
SWAP = {m: (-2.0, -2.0) for m in MKTS}; SWAP["NAS100"] = (-7.0, -1.0)
NY = "America/New_York"
DEV = (pd.Timestamp("2018-01-01").date(), pd.Timestamp("2023-12-31").date())
VAL = (pd.Timestamp("2024-01-01").date(), pd.Timestamp("2026-01-09").date())
cal = cal_mod.load()
cal = cal[cal.importance >= 3]


def daily(sym):
    b = load_bars(sym, start="2016-01-01")
    ny = b.index.tz_convert(NY); s = ny + pd.Timedelta(hours=7)
    td = pd.Index(s.date); hm = s.hour * 60 + s.minute                    # minutes after 17:00 NY
    df = pd.DataFrame({"pos": np.arange(len(b)), "td": td, "hm": hm, "o": b.open.to_numpy(), "h": b.high.to_numpy(),
                       "l": b.low.to_numpy(), "c": b.close.to_numpy(), "nyhm": ny.hour * 60 + ny.minute})
    g = df.groupby("td")
    dec = df[df.hm <= 23 * 60 + 50].groupby("td").pos.last()              # last bar ≤ 16:50 NY
    d = pd.DataFrame({"open": g.o.first(), "high": g.h.max(), "low": g.l.min(), "first_pos": g.pos.first(), "dec_pos": dec})
    d = d.dropna(subset=["dec_pos"]); d["dec_pos"] = d.dec_pos.astype(int)
    pre = df[df.hm <= 23 * 60 + 50]
    d["hi_dec"] = pre.groupby("td").h.max(); d["lo_dec"] = pre.groupby("td").l.min()
    d["close"] = b.close.to_numpy()[d.dec_pos.to_numpy()]
    p15 = df[(df.nyhm <= 15 * 60) & (df.hm <= 23 * 60 + 50) & (df.hm >= 22 * 60)].groupby("td").pos.last()   # ≤ 15:00 NY same day
    d["c15"] = pd.Series(b.close.to_numpy()[p15.to_numpy()], index=p15.index).reindex(d.index)
    d["rng"] = d.high - d.low
    d["atr"] = d.rng.rolling(20).mean().shift(1)
    d.index = pd.to_datetime(d.index)
    d["dow"] = d.index.dayofweek
    d["wk"] = d.index.to_period("W-FRI")
    d["wk_open"] = d.groupby("wk").open.transform("first")
    mon_first = df[(df.hm >= 65)].groupby("td").pos.first()               # first bar ≥ 18:05 NY of the trading day
    d["mon_pos"] = mon_first.reindex(d.index.date).to_numpy()
    return b, d


def trades(sym, b, d, sig):
    """sig: DataFrame with columns day (decision trading day), side, hold ('1','2','3','MON','FRI'), cell."""
    if sig.empty:
        return pd.DataFrame()
    days = list(d.index)
    pos_of = {t: k for k, t in enumerate(days)}
    ts, fe, sl, keep = [], [], [], []
    idx = b.index
    for r in sig.itertuples():
        k = pos_of[r.day]
        if r.hold == "MON":
            k2 = k + 1
            if k2 >= len(days) or days[k2].dayofweek != 0 or not np.isfinite(d.mon_pos.iloc[k2]):
                keep.append(False); ts.append(None); fe.append(None); sl.append(np.nan); continue
            ent = idx[int(d.mon_pos.iloc[k2])]; ex = d.dec_pos.iloc[k2]
        elif r.hold == "FRI":
            k2 = next((j for j in range(k + 1, min(k + 4, len(days))) if days[j].dayofweek == 4), None)
            if k2 is None:
                keep.append(False); ts.append(None); fe.append(None); sl.append(np.nan); continue
            ent = idx[d.dec_pos.iloc[k]]; ex = d.dec_pos.iloc[k2]
        else:
            k2 = k + int(r.hold)
            if k2 >= len(days):
                keep.append(False); ts.append(None); fe.append(None); sl.append(np.nan); continue
            ent = idx[d.dec_pos.iloc[k]]; ex = d.dec_pos.iloc[k2]
        keep.append(np.isfinite(d.atr.iloc[k])); ts.append(ent); fe.append(idx[int(ex)]); sl.append(1.5 * d.atr.iloc[k])
    S = sig.assign(ts=ts, force_exit_ts=fe, sl_dist=sl)[np.array(keep)]
    if S.empty:
        return pd.DataFrame()
    t = simulate(b, pd.DataFrame({"ts": pd.DatetimeIndex(S.ts), "side": S.side.to_numpy(), "entry_type": "market",
                                  "sl_dist": S.sl_dist.to_numpy(), "force_exit_ts": pd.DatetimeIndex(S.force_exit_ts)}),
                 INSTRUMENTS[sym]["cost"])
    t = t.assign(cell=S.cell.to_numpy(), day=S.day.to_numpy(), hold=S.hold.to_numpy(), mkt=sym)
    t = apply_swap(t[t.filled], *SWAP[sym])
    t["exit_d"] = t.exit_time.dt.tz_convert(NY).dt.date
    t["entry_d"] = pd.to_datetime(t.day).dt.date
    return t[["mkt", "cell", "day", "entry_d", "exit_d", "side", "hold", "r", "entry_time", "exit_time"]]


def news_free(sym, d):
    """True if no high-impact release for the pair's currencies from the start of trading day d−2 to the decision bar of d."""
    ev = cal[cal.currency.isin(CCY[sym])].ts.sort_values().to_numpy()
    days = list(d.index); out = np.zeros(len(d), bool)
    starts = (pd.DatetimeIndex(days).tz_localize(NY) - pd.Timedelta(hours=7)).tz_convert("UTC")   # 17:00 NY of the day before
    for k in range(2, len(days)):
        a = starts[k - 2].to_datetime64(); z = B[sym].index[d.dec_pos.iloc[k]].to_datetime64()
        out[k] = np.searchsorted(ev, z, "right") - np.searchsorted(ev, a, "left") == 0
    return out


B, Dd = {}, {}
for m in MKTS:
    B[m], Dd[m] = daily(m); print(m, "daily", len(Dd[m]), flush=True)
cal = cal.assign(ts=cal.ts.dt.tz_convert("UTC").dt.tz_localize(None).astype("datetime64[ns]"))

ALL = []
# H1 TIRED-CURRENCY
Z = pd.DataFrame({p: USD_SIGN[p] * (Dd[p].close - Dd[p].close.shift(5)) / Dd[p].atr for p in FX})
MV = pd.DataFrame({p: np.sign(Dd[p].close - Dd[p].close.shift(5)) for p in FX})
for day, row in Z.dropna(how="all").iterrows():
    if row.abs().max() < 1.5:
        continue
    p = row.abs().idxmax(); mv = int(MV.loc[day, p])
    if mv == 0:
        continue
    for dirn, sd in (("RIDE", mv), ("REVERT", -mv)):
        ALL.append((p, day, sd, "3", f"H1 TIRED-CURRENCY {dirn}"))
for m in MKTS:
    d = Dd[m]; c = d.close
    # H2 SILENT-TREND
    nf = news_free(m, d)
    up3 = (c > c.shift(1)) & (c.shift(1) > c.shift(2)) & (c.shift(2) > c.shift(3))
    dn3 = (c < c.shift(1)) & (c.shift(1) < c.shift(2)) & (c.shift(2) < c.shift(3))
    for day in d.index[nf & (up3 | dn3).to_numpy()]:
        mv = 1 if up3[day] else -1
        ALL += [(m, day, mv, "3", "H2 SILENT-TREND RIDE"), (m, day, -mv, "3", "H2 SILENT-TREND REVERT")]
    # H4 MONDAY-MEMORY
    mm = (c - d.c15) / d.atr
    for day in d.index[(d.dow == 4) & (mm.abs() >= 0.3)]:
        mv = int(np.sign(mm[day]))
        ALL += [(m, day, mv, "MON", "H4 MONDAY-MEMORY RIDE"), (m, day, -mv, "MON", "H4 MONDAY-MEMORY REVERT")]
    # H5 WEEK-STRETCH
    ws = (c - d.wk_open) / d.atr
    for day in d.index[(d.dow == 2) & (ws.abs() >= 1.0)]:
        mv = int(np.sign(ws[day]))
        ALL += [(m, day, mv, "FRI", "H5 WEEK-STRETCH RIDE"), (m, day, -mv, "FRI", "H5 WEEK-STRETCH REVERT")]
    # H6 SHOCK-PAUSE
    ap = d.atr.shift(1)
    rng_dec = d.hi_dec - d.lo_dec
    sh = (d.rng.shift(1) >= 2 * ap) & (rng_dec <= 0.5 * ap)
    body = np.sign(d.close.shift(1) - d.open.shift(1))
    for day in d.index[sh.fillna(False).to_numpy()]:
        mv = int(body[day])
        if mv:
            ALL += [(m, day, mv, "2", "H6 SHOCK-PAUSE RIDE"), (m, day, -mv, "2", "H6 SHOCK-PAUSE REVERT")]
    # P0 PLACEBO
    for day in d.index[d.atr.notna().to_numpy()]:
        ALL.append((m, day, 1 if day.day % 2 == 0 else -1, "1", "P0 PLACEBO even/odd"))
# H3 YEN-FEAR
nq = Dd["NAS100"]; nm = (nq.close - nq.open) / nq.atr
for day in nq.index[nm.abs() >= 1.5]:
    if day in Dd["USDJPY"].index:
        mv = int(np.sign(nm[day]))
        ALL += [("USDJPY", day, mv, "1", "H3 YEN-FEAR RIDE"), ("USDJPY", day, -mv, "1", "H3 YEN-FEAR REVERT")]
SIG = pd.DataFrame(ALL, columns=["mkt", "day", "side", "hold", "cell"])
T = pd.concat([trades(m, B[m], Dd[m], SIG[SIG.mkt == m]) for m in MKTS], ignore_index=True)
print("signals", len(SIG), "trades", len(T), flush=True)

# random placebo labels: every day × both sides × hold 1/2/3
RL = []
for m in MKTS:
    d = Dd[m]; dd = d.index[d.atr.notna().to_numpy()]
    S = pd.DataFrame([(m, day, sd, h, "RND") for day in dd for sd in (1, -1) for h in ("1", "2", "3")],
                     columns=["mkt", "day", "side", "hold", "cell"])
    RL.append(trades(m, B[m], d, S))
RL = pd.concat(RL, ignore_index=True)
RL["yr"] = pd.to_datetime(RL.day).dt.year; T["yr"] = pd.to_datetime(T.day).dt.year
T.to_parquet(P / "daybook_trades.parquet")

V12 = pd.read_parquet(P / "v12_daily_R.parquet")["v12_R"]; I5 = pd.read_parquet(P / "intra5_daily_R.parquet")["intra5_cd_tp2_R"]
cd = sorted(set(V12.index) | set(I5.index)); cd = [x for x in cd if pd.Timestamp("2019-01-01").date() <= x <= pd.Timestamp("2025-12-31").date()]
STACK = V12.reindex(cd, fill_value=0.0) + 0.5 * I5.reindex(cd, fill_value=0.0)
HMAP = {"1": "1", "2": "2", "3": "3", "MON": "1", "FRI": "2"}


def rnd_q95(g):
    vals = []
    for sd in range(20):
        rng = np.random.default_rng(sd); pick = []
        for (mk, yr, h), gg in g.groupby(["mkt", "yr", g.hold.map(HMAP)]):
            pool = RL[(RL.mkt == mk) & (RL.yr == yr) & (RL.hold == h)].r.to_numpy()
            if len(pool):
                pick.append(rng.choice(pool, size=len(gg), replace=True))
        vals.append(np.concatenate(pick).mean() if pick else np.nan)
    return np.nanquantile(vals, .95)


rows = []
inw = lambda x, w: x[(x.entry_d >= w[0]) & (x.entry_d <= w[1])]  # noqa: E731
for cell, g in T.groupby("cell"):
    gd, gv = inw(g, DEV), inw(g, VAL)
    t_ = lambda x: x.r.mean() / (x.r.std() / np.sqrt(len(x))) if len(x) > 2 else np.nan  # noqa: E731
    dser = g.groupby("exit_d").r.sum().reindex(cd, fill_value=0.0)
    q = rnd_q95(gd) if len(gd) else np.nan
    res = {"cell": cell, "DEV n": len(gd), "DEV R": gd.r.mean(), "DEV t": t_(gd), "rand q95": q, "VAL n": len(gv),
           "VAL R": gv.r.mean(), "VAL t": t_(gv), "corr stack": dser.corr(STACK), "trades/yr": len(g) / 10}
    res["CANDIDATE"] = bool(res["DEV n"] >= 100 and res["DEV R"] > 0 and res["DEV t"] >= 2 and res["DEV R"] > q
                            and res["VAL R"] > 0 and res["VAL R"] >= 0.5 * res["DEV R"] and abs(res["corr stack"]) <= 0.10)
    rows.append(res)
R = pd.DataFrame(rows).sort_values("cell")
per = T.assign(win=np.where((T.entry_d >= DEV[0]) & (T.entry_d <= DEV[1]), "DEV",
                            np.where(T.entry_d >= VAL[0], "VAL", "pre"))).query("win != 'pre'")
PM = per.groupby(["cell", "mkt", "win"]).r.agg(["size", "mean"]).unstack("win").round(3)
plc = R[R.cell.str.startswith("P0")]
md = ["# DAYBOOK screen — invented daily-horizon ideas on FX / silver / NAS100 (dev data ≤ 2026-01-09)\n",
      "Pre-registration: docs/DAYBOOK.md. One run. 13 idea cells + 1 nonsense placebo. Swap charged on both sides (conservative).\n",
      R.round(3).to_markdown(index=False),
      f"\n**Placebo check:** P0 CANDIDATE = {bool(plc.CANDIDATE.iloc[0]) if len(plc) else 'n/a'} (must be False).\n",
      "\n## By market (n, mean R)\n", PM.to_markdown()]
(config.REPORTS / "daybook.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[2:4]))
