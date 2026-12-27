"""Phase A: how much USD news moves gold, and for how long.

Usage: python research/phase_a_news.py
Reads data/processed/gold_m1.parquet (server time) and data/processed/news.parquet (UTC).
Writes research/output/news_*.csv and prints the report.

Method
- Event times are converted UTC -> Europe/Athens (= broker server clock).
- Events at the same minute are merged; the merged event keeps the best tier.
- Size is the 1-minute range divided by ATR20, compared with a baseline: the
  median for the same minute-of-day over minutes that are > 120 min away from
  any tier-1/2 USD event. Ratio 1.0 = normal for that time of day.
"""
import os

import numpy as np
import pandas as pd

pd.set_option("display.width", 220)
OUT = "research/output"
PRE, POST = 60, 120
QUIET = 120


def load_m1() -> pd.DataFrame:
    m = pd.read_parquet("data/processed/gold_m1.parquet")
    day = m.index.normalize()
    dr = m["high"].groupby(day).max() - m["low"].groupby(day).min()
    m["atr20"] = (dr.rolling(20).mean().shift(1)).reindex(day).to_numpy()
    m = m.dropna(subset=["atr20"])
    m["rn"] = (m["high"] - m["low"]) / m["atr20"]
    hi15 = m["high"][::-1].rolling(15, min_periods=15).max()[::-1]
    lo15 = m["low"][::-1].rolling(15, min_periods=15).min()[::-1]
    m["r15n"] = (hi15 - lo15) / m["atr20"]
    m["mod"] = m.index.hour * 60 + m.index.minute
    return m


def load_events(m: pd.DataFrame) -> pd.DataFrame:
    n = pd.read_parquet("data/processed/news.parquet")
    n = n[(n["currency"] == "USD") & (n["tier"] > 0)].copy()
    n["t"] = n["time"].dt.tz_convert("Europe/Athens").dt.tz_localize(None)
    n = n[(n["t"] >= m.index[0]) & (n["t"] <= m.index[-1])]
    ev = n.groupby("t").agg(tier=("tier", "min"), events=("event", lambda s: " | ".join(sorted(set(s)))))
    return ev


def main() -> None:
    os.makedirs(OUT, exist_ok=True)
    m = load_m1()
    ev = load_events(m)
    idx = m.index

    # baseline: minutes far from any event
    near = np.zeros(len(m), dtype=bool)
    pos_all = idx.searchsorted(ev.index)
    for t in ev.index:
        a, b = idx.searchsorted(t - pd.Timedelta(minutes=QUIET)), idx.searchsorted(t + pd.Timedelta(minutes=QUIET))
        near[a:b] = True
    quiet = m[~near]
    base_rn = quiet.groupby("mod")["rn"].median()
    base_r15 = quiet.groupby("mod")["r15n"].median()
    base_sp = quiet.groupby("mod")["spread"].median()

    # keep events whose minute exists in the data with a full window around it
    pos = idx.get_indexer(ev.index)
    ok = (pos >= PRE) & (pos < len(m) - POST - 15)
    ev, pos = ev[ok], pos[ok]
    span = (idx[pos + POST] - idx[pos - PRE]) <= pd.Timedelta(minutes=PRE + POST + 5)
    ev, pos = ev[span], pos[span]
    print(f"events used: {len(ev):,} (tier1 {int((ev['tier'] == 1).sum()):,}, tier2 {int((ev['tier'] == 2).sum()):,}), "
          f"baseline minutes: {len(quiet):,}")

    rn, sp, mod = m["rn"].to_numpy(), m["spread"].to_numpy(), m["mod"].to_numpy()
    offs = np.arange(-PRE, POST + 1)
    P = pos[:, None] + offs[None, :]
    vol_ratio = rn[P] / base_rn.reindex(mod[P].ravel()).to_numpy().reshape(P.shape)
    sp_ratio = sp[P] / np.maximum(base_sp.reindex(mod[P].ravel()).to_numpy().reshape(P.shape), 1)

    # ---- 1. decay profile by group
    groups = {
        "tier1": ev["tier"].to_numpy() == 1,
        "tier2": ev["tier"].to_numpy() == 2,
        "NFP": ev["events"].str.contains("Nonfarm Payrolls").to_numpy(),
        "CPI": ev["events"].str.contains(r"\bCPI").to_numpy(),
        "FOMC rate": ev["events"].str.contains("Fed Interest Rate Decision").to_numpy(),
        "FOMC presser": ev["events"].str.contains("FOMC Press Conference").to_numpy(),
        "Jobless claims only": (ev["events"] == "Initial Jobless Claims").to_numpy(),
    }
    prof = {}
    for g, mask in groups.items():
        if mask.sum() < 10:
            continue
        prof[(g, "vol")] = np.nanmedian(vol_ratio[mask], axis=0)
        prof[(g, "spread")] = np.nanmedian(sp_ratio[mask], axis=0)
    prof = pd.DataFrame(prof, index=offs)
    prof.round(2).to_csv(f"{OUT}/news_profile.csv")
    show = [-60, -30, -15, -10, -5, -3, -2, -1, 0, 1, 2, 3, 5, 10, 15, 20, 30, 45, 60, 90, 120]
    print("\n=== 1. Median ratio to normal, by minute relative to the event (0 = release minute)")
    print(prof.loc[show].round(2).to_string())

    # ---- 2. windows: when does it start and when does it calm down
    print("\n=== 2. Suggested windows (vol ratio): start = first minute before T with ratio > 1.3,"
          " calm = first minute after T from which ratio stays < 1.5 / < 1.25 for 10 minutes")
    rows = []
    for g in groups:
        if (g, "vol") not in prof:
            continue
        v = prof[(g, "vol")]
        pre = v.loc[-PRE:-1]
        start = pre[pre > 1.3].index.min() if (pre > 1.3).any() else None
        def calm(th):
            post = v.loc[0:]
            for k in post.index:
                if (post.loc[k:k + 9] < th).all() and len(post.loc[k:k + 9]) == 10:
                    return k
            return None
        sp_pre = prof[(g, "spread")].loc[-PRE:-1]
        sp_start = sp_pre[sp_pre > 1.25].index.min() if (sp_pre > 1.25).any() else None
        rows.append({"group": g, "n": int(groups[g].sum()), "peak": round(v.max(), 1),
                     "vol_starts_at": start, "calm<1.5": calm(1.5), "calm<1.25": calm(1.25),
                     "spread_widens_at": sp_start, "spread_peak": round(prof[(g, "spread")].max(), 2)})
    print(pd.DataFrame(rows).to_string(index=False))

    # ---- 3. per event name: 15-minute range after release vs normal
    r15 = m["r15n"].to_numpy()
    ev = ev.assign(r15_ratio=r15[pos] / base_r15.reindex(mod[pos]).to_numpy(),
                   r15_usd=(m["high"].to_numpy()[pos] * 0 + r15[pos] * m["atr20"].to_numpy()[pos]),
                   year=ev.index.year)
    ex = ev.assign(name=ev["events"].str.split(" \\| ")).explode("name")
    by = ex.groupby("name").agg(n=("r15_ratio", "size"), ratio_med=("r15_ratio", "median"),
                                ratio_p90=("r15_ratio", lambda s: s.quantile(.9)))
    rec = ex[ex["year"] >= 2024].groupby("name")["r15_usd"].median().rename("range15_$_2024+")
    by = by.join(rec).query("n >= 15").sort_values("ratio_med", ascending=False)
    by.round(2).to_csv(f"{OUT}/news_by_event.csv")
    print("\n=== 3. 15-minute range after release / normal 15-minute range (median), by event")
    print(by.round(2).to_string())

    # ---- 4. first-minute move: does it continue or reverse over the next 15 minutes?
    o, c = m["open"].to_numpy(), m["close"].to_numpy()
    first = c[pos] - o[pos]
    after = c[pos + 15] - c[pos]
    big = np.abs(first) > 0.05 * m["atr20"].to_numpy()[pos]
    same = np.sign(first) == np.sign(after)
    print("\n=== 4. First release minute vs next 15 minutes (first-minute move > 5% of ATR)")
    for g, mask in groups.items():
        sel = mask & big
        if sel.sum() < 10:
            continue
        print(f"{g:22s} n={sel.sum():4d}  continues {same[sel].mean()*100:5.1f}%  "
              f"median next15 / first move = {np.median(after[sel] / first[sel]):+.2f}")

    ev.to_csv(f"{OUT}/news_events.csv")


if __name__ == "__main__":
    main()
