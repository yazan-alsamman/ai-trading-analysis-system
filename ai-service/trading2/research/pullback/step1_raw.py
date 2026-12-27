"""Step 1 (descriptive, no model, no trial): return families vs random references, TP-before-SL label.
Rules: FAMILY_DEFS.md (frozen; hash checked below). Bars only up to CUT (2026-06-30); HOLDOUT never read.
    D:/trading_senior/.venv/Scripts/python.exe research/pullback/step1_raw.py
Implementation notes (not changes of the rules):
- sl_dist is measured from the signal-bar close (the actual entry is the next M1 open; the stop LEVEL is the structural one).
- The 30-min-after-open start and the 14:55 NY last signal use the minutes-since-18:00-NY clock of tsr.levels.
"""
from __future__ import annotations

import hashlib
import os
import sys
import time

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "trials")); sys.path.insert(0, os.path.join(HERE, "..", "cands"))
from run_t4 import COST, CUT, trading_day  # noqa: E402
from screen_new_families import fam_stretch  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config, intra5  # noqa: E402
from tsr.backtest import simulate  # noqa: E402
from tsr.data import load_bars  # noqa: E402
from tsr.features import next_news_utc  # noqa: E402
from tsr.levels import day_end_utc  # noqa: E402
from tsr.setups import level_events  # noqa: E402

OUTD = os.path.join(HERE, "out")
SEED = 20261210
TP_R, BUF, SL_MIN, SL_MAX = 1.5, 0.1, 0.5, 2.0
LAST_MIN = 20 * 60 + 55            # 14:55 NY = 20h55 after 18:00 NY
PER = {"2019-23": ("2019-01-01", "2024-01-01"), "2024-26/6": ("2024-01-01", "2026-07-01")}
FAMS = ["PB_RESUME", "RETEST_HOLD", "STRETCH_CONT"]


# ------------------------------------------------------------------ M5 structure
def m5(bars):
    g = bars.index.floor("5min")
    pos = pd.Series(np.arange(len(bars)), index=bars.index)
    f = pd.DataFrame({"h": bars.high.to_numpy(), "l": bars.low.to_numpy(), "c": bars.close.to_numpy(),
                      "last": pos.to_numpy()}, index=bars.index).groupby(g).agg(h=("h", "max"), l=("l", "min"),
                                                                              c=("c", "last"), last=("last", "max"))
    of_i = np.searchsorted(f["last"].to_numpy(), np.arange(len(bars)), side="left")   # M5 bar of each M1 bar
    return f["h"].to_numpy(), f["l"].to_numpy(), f["c"].to_numpy(), f["last"].to_numpy().astype(np.int64), of_i


def swings(h, l):
    hp = np.maximum(np.r_[np.nan, np.nan, h[:-2]], np.r_[np.nan, h[:-1]])
    hn = np.maximum(np.r_[h[1:], np.nan], np.r_[h[2:], np.nan, np.nan])
    lp = np.minimum(np.r_[np.nan, np.nan, l[:-2]], np.r_[np.nan, l[:-1]])
    ln = np.minimum(np.r_[l[1:], np.nan], np.r_[l[2:], np.nan, np.nan])
    with np.errstate(invalid="ignore"):
        sh = (h > hp) & (h > hn); sl = (l < lp) & (l < ln)
    return sh, sl


def pb_resume_long(h, l, c, A5, ok5):
    """Long logic; shorts call it on negated prices. Returns list of (m5 bar k, stop level)."""
    sh, sl = swings(h, l)
    N = len(c); out = []
    low_bar, low_val, got_high = -1, np.nan, True
    hs_bar, hs_val = [], []
    active = []
    for k in range(N):
        j = k - 2
        if j >= 2:
            if sl[j]:
                low_bar, low_val, got_high = j, l[j], False
            if sh[j]:
                hs_bar.append(j); hs_val.append(h[j])
                if low_bar >= 0 and j > low_bar and not got_high:
                    got_high = True
                    if j - low_bar <= 36:
                        active.append([low_val, h[j], j, l[j + 1:k + 1].min()])   # L0, H1, H1 bar, P
        keep = []
        for s in active:
            L0, H1, hb, P = s
            if k > hb + 48:
                continue
            if k > hb + 2:
                P = min(P, l[k]); s[3] = P
            if P < L0:
                continue
            T = np.nan
            for q in range(len(hs_bar) - 1, -1, -1):
                if hs_bar[q] <= hb:
                    break
                if hs_val[q] < H1:
                    T = hs_val[q]; break
            leg = H1 - L0
            if (ok5[k] and np.isfinite(T) and c[k] > T and c[k] < H1 and np.isfinite(A5[k]) and leg >= 1.0 * A5[k]
                    and 0.382 <= (H1 - P) / leg <= 0.786):
                out.append((k, P - BUF * A5[k]))
                continue
            keep.append(s)
        active = keep
    return out


def fam_pb(bars, b, M, okm):
    h5, l5, c5, last, _ = M
    A5 = b["A"][last]; ok5 = okm[last]
    rows = []
    for sd, (hh, ll, cc) in ((1, (h5, l5, c5)), (-1, (-l5, -h5, -c5))):
        for k, stop in pb_resume_long(hh, ll, cc, A5, ok5):
            i = last[k]
            rows.append((i, sd, abs(bars.close.iat[i] - sd * stop)))
    return pd.DataFrame(rows, columns=["i", "side", "dist"]).assign(family="PB_RESUME")


def fam_retest_hold(bars, b, M, okm):
    h5, l5, c5, last, of_i = M
    c, h, l = bars.close.to_numpy(), bars.high.to_numpy(), bars.low.to_numpy()
    A = b["A"]; N = len(c)
    ev = level_events(bars, b["lv"]); ev = ev[ev.kind.str.startswith("break")]
    rows = []
    for i0, L, kind in zip(ev.i.to_numpy(), ev.level.to_numpy(), ev.kind.to_numpy()):
        sd = 1 if kind == "break_up" else -1
        seg = np.arange(i0 + 1, min(i0 + 181, N))
        touch = (l[seg] <= L) if sd > 0 else (h[seg] >= L)
        kk = np.flatnonzero(touch)
        if not len(kk) or kk[0] < 14:
            continue
        j = seg[kk[0]]
        if not ((c[i0 + 1:j + 1] > L).all() if sd > 0 else (c[i0 + 1:j + 1] < L).all()):
            continue
        tb = of_i[j]
        for k in range(tb + 1, min(tb + 13, len(c5))):
            a = A[last[k]]
            if (sd > 0 and c5[k] < L - BUF * a) or (sd < 0 and c5[k] > L + BUF * a):
                break
            if (sd > 0 and c5[k] > h5[tb]) or (sd < 0 and c5[k] < l5[tb]):
                i = last[k]
                if okm[i]:
                    ext = l[j:i + 1].min() - BUF * a if sd > 0 else h[j:i + 1].max() + BUF * a
                    rows.append((i, sd, abs(c[i] - ext)))
                break
    return pd.DataFrame(rows, columns=["i", "side", "dist"]).drop_duplicates(["i", "side"]).assign(family="RETEST_HOLD")


def fam_stretch_cont(bars, b, okm):
    F = fam_stretch(bars, b)
    c, h, l, A = bars.close.to_numpy(), bars.high.to_numpy(), bars.low.to_numpy(), b["A"]
    rows = []
    for i, trig in zip(F.i.to_numpy(), F.trig.to_numpy()):
        sd = -int(trig)
        if i < 15 or not okm[i]:
            continue
        ext = l[i - 14:i + 1].min() - BUF * A[i] if sd > 0 else h[i - 14:i + 1].max() + BUF * A[i]
        rows.append((i, sd, abs(c[i] - ext)))
    return pd.DataFrame(rows, columns=["i", "side", "dist"]).assign(family="STRETCH_CONT")


# ------------------------------------------------------------------ simulation
def run(bars, cal, b, D):
    """D: i, side, dist (in $). Applies the stop floor/cap, news block, horizon; returns hit label and net R."""
    A = b["A"]; idx = bars.index
    D = D.copy()
    a = A[D.i.to_numpy()]
    D = D[np.isfinite(a)]
    a = A[D.i.to_numpy()]
    D["dist"] = np.maximum(D.dist.to_numpy(), SL_MIN * a)
    D = D[D.dist.to_numpy() <= SL_MAX * a].reset_index(drop=True)
    i = D.i.to_numpy()
    sig_close = idx[i] + pd.Timedelta(minutes=1)
    nxt = next_news_utc(cal, pd.DatetimeIndex(sig_close)) - pd.Timedelta(minutes=5)
    blocked = np.asarray(nxt.notna() & (nxt <= pd.DatetimeIndex(sig_close)))
    fe = pd.Series(pd.DatetimeIndex(day_end_utc(b["day"][i])).tz_convert("UTC"))
    h4 = pd.Series(pd.DatetimeIndex(sig_close + pd.Timedelta(hours=4)))
    force = fe.where(fe < h4, h4)
    nn = pd.Series(pd.DatetimeIndex(nxt))
    force = force.where(~(nn.notna() & (nn < force)), nn)
    o = pd.DataFrame({"ts": idx[i], "side": D.side.to_numpy(), "sl_dist": D.dist.to_numpy(), "tp_r": TP_R,
                      "force_exit_ts": force.to_numpy()})
    t = simulate(bars, o, COST)
    D["hit"] = (t.reason == "tp").to_numpy().astype(float)
    D["r"] = t.r.to_numpy(); D["filled"] = t.filled.to_numpy()
    spr = np.asarray(COST.effective_spread(bars["spread"]))[i]
    D["cost_r"] = (spr + 2 * COST.commission_per_unit_side) / D.dist.to_numpy()
    D["entry_time"] = t.entry_time.to_numpy(); D["sig_time"] = idx[i]
    D["day"] = trading_day(pd.Series(idx[i])).to_numpy()
    D = D[D.filled.to_numpy() & ~blocked].reset_index(drop=True)
    D["dist_a"] = D.dist / A[D.i.to_numpy()]
    return D


def ref_month(F, pool_i, idx, rng):
    """Reference 1: per family x month x side, 5x random allowed minutes; stop (in A) drawn from that family-month."""
    pm = pd.DatetimeIndex(idx[pool_i]).tz_localize(None).to_period("M")
    pool_by_m = pd.Series(pool_i).groupby(pm.to_numpy()).apply(np.asarray).to_dict()
    F = F.assign(M=pd.DatetimeIndex(F.sig_time).tz_localize(None).to_period("M"))
    out = []
    for (fam, M), g in F.groupby(["family", "M"]):
        cand = pool_by_m.get(M)
        if cand is None:
            continue
        da = g.dist_a.to_numpy()
        for sd in (1, -1):
            k = 5 * int((g.side == sd).sum())
            if k == 0:
                continue
            ii = rng.choice(cand, size=k, replace=True)
            out.append(pd.DataFrame({"i": ii, "side": sd, "dist_a": rng.choice(da, size=k, replace=True), "family": fam}))
    return pd.concat(out, ignore_index=True)


def ref_twin(F, pool_i, mins, day_arr, rng):
    """Reference 2: per candidate, a random allowed minute AFTER its signal on the same trading day; same side and $ stop."""
    out = []
    for i, sd, dist, fam in zip(F.i.to_numpy(), F.side.to_numpy(), F.dist.to_numpy(), F.family.to_numpy()):
        lo = np.searchsorted(pool_i, i, side="right")
        seg = pool_i[lo:lo + 1300]
        seg = seg[day_arr[seg] == day_arr[i]]
        if len(seg):
            out.append((int(rng.choice(seg)), sd, dist, fam))
    return pd.DataFrame(out, columns=["i", "side", "dist", "family"])


# ------------------------------------------------------------------ stats
def boot_ci(fd, rd, days, rng, n=2000):
    """Pooled diff of hit rates (family - ref1), day bootstrap. fd/rd: per-day sums (hits, n)."""
    F = fd.reindex(days, fill_value=0.0).to_numpy(); R = rd.reindex(days, fill_value=0.0).to_numpy()
    est = F[:, 0].sum() / F[:, 1].sum() - R[:, 0].sum() / R[:, 1].sum()
    bs = np.empty(n)
    for k in range(n):
        w = np.bincount(rng.integers(0, len(days), len(days)), minlength=len(days))
        bs[k] = (w @ F[:, 0]) / (w @ F[:, 1]) - (w @ R[:, 0]) / (w @ R[:, 1])
    return est, np.quantile(bs, 0.025), np.quantile(bs, 0.975)


def main():
    h = hashlib.sha256(open(os.path.join(HERE, "FAMILY_DEFS.md"), "rb").read()).hexdigest()
    assert h == open(os.path.join(HERE, "FAMILY_DEFS.sha256")).read().split()[0], "FAMILY_DEFS.md changed"
    os.makedirs(OUTD, exist_ok=True); t0 = time.time()
    bars = load_bars("XAUUSD", allow_lockbox=True)
    bars = bars[(bars.index >= pd.Timestamp("2018-01-01", tz="UTC")) & (bars.index < CUT)]
    cal = pd.concat([cal_mod.load(), pd.read_parquet(config.LOCKBOX_DIR / "calendar_lockbox.parquet")])
    cal = cal.drop_duplicates("value_id").sort_values("ts"); cal = cal[cal.ts < CUT + pd.Timedelta(days=2)]
    b = intra5.base(bars)
    mins = b["mins"]
    okm = (mins >= 30) & (mins <= LAST_MIN) & np.isfinite(b["A"])
    M = m5(bars)
    print(f"bars {len(bars):,}  m5 {len(M[0]):,}  ({time.time()-t0:.0f}s)", flush=True)
    raw = pd.concat([fam_pb(bars, b, M, okm), fam_retest_hold(bars, b, M, okm), fam_stretch_cont(bars, b, okm)],
                    ignore_index=True)
    print("raw candidates", raw.family.value_counts().to_dict(), f"({time.time()-t0:.0f}s)", flush=True)
    F = run(bars, cal, b, raw)
    rng = np.random.default_rng(SEED)
    pool_i = np.flatnonzero(okm)
    R1 = ref_month(F, pool_i, bars.index, rng)
    R1["dist"] = R1.dist_a * b["A"][R1.i.to_numpy()]
    R1 = run(bars, cal, b, R1[["i", "side", "dist", "family"]])
    R2 = run(bars, cal, b, ref_twin(F, pool_i, mins, b["day"], rng))
    print(f"simulated: fam {len(F):,} ref1 {len(R1):,} ref2 {len(R2):,} ({time.time()-t0:.0f}s)", flush=True)

    # context series
    bd = trading_day(pd.Series(bars.index, index=bars.index))
    g = bars.groupby(bd.to_numpy()).agg(o=("open", "first"), c=("close", "last"))
    gold = (g.c / g.o - 1) * 100
    LV = pd.read_parquet(os.path.join(HERE, "..", "common", "out", "levels_canonical_book.parquet"))
    LV = LV[LV.entry_time < CUT]
    lvd = LV.groupby(trading_day(LV.entry_time)).pnl.sum()
    t10 = pd.read_parquet(os.path.join(HERE, "..", "trials", "out", "t10_rows.parquet"), columns=["sig_time", "side", "family", "with_trigger"])
    t10 = t10[(t10.with_trigger == 1) & (t10.family != "CONTROL")]
    def minutes(s):
        return pd.DatetimeIndex(s).tz_convert(None).to_numpy().astype("datetime64[m]").astype(np.int64)

    t10s = {sd: np.sort(np.unique(minutes(t10.sig_time[t10.side == sd]))) for sd in (1, -1)}

    def overlap(d):
        x = minutes(d.sig_time); out = np.zeros(len(d), bool)
        for sd in (1, -1):
            m = (d.side == sd).to_numpy(); arr = t10s[sd]
            p = np.searchsorted(arr, x[m])
            near = np.full(m.sum(), np.inf)
            for q in (p - 1, p):
                qq = np.clip(q, 0, len(arr) - 1)
                near = np.minimum(near, np.abs(arr[qq] - x[m]))
            out[m] = near <= 5
        return out.mean() * 100

    rows, gate = [], []
    L = [f"=== step 1 raw return families {pd.Timestamp.now()}  defs {h[:16]} (matches frozen)",
         f"bars {bars.index[0]} .. {bars.index[-1]}"]
    for fam in FAMS:
        f, r1, r2 = F[F.family == fam], R1[R1.family == fam], R2[R2.family == fam]
        cells_ok = []
        for pn, (a, bb) in PER.items():
            a, bb = pd.Timestamp(a), pd.Timestamp(bb)
            fp, r1p, r2p = (x[(x.day >= a) & (x.day < bb)] for x in (f, r1, r2))
            gd = gold[(gold.index >= a) & (gold.index < bb)]
            daily = fp.groupby("day").r.sum().reindex(gd.index, fill_value=0.0)
            top = daily[daily > 0].sort_values(ascending=False)
            kk = int(np.ceil(0.10 * (daily != 0).sum()))
            fk = fp[~fp.day.isin(top.index[:kk])]
            lvp = lvd.reindex(gd.index, fill_value=0.0)
            for sd, nm in ((1, "buy"), (-1, "sell"), (0, "all")):
                s = fp if sd == 0 else fp[fp.side == sd]
                q1 = r1p if sd == 0 else r1p[r1p.side == sd]
                q2 = r2p if sd == 0 else r2p[r2p.side == sd]
                row = {"family": fam, "period": pn, "side": nm, "n": len(s), "/day": len(s) / len(gd),
                       "hit": s.hit.mean() * 100, "ref1 hit": q1.hit.mean() * 100, "diff1": (s.hit.mean() - q1.hit.mean()) * 100,
                       "ref2 hit": q2.hit.mean() * 100, "diff2": (s.hit.mean() - q2.hit.mean()) * 100,
                       "R": s.r.mean(), "ref1 R": q1.r.mean(), "ref2 R": q2.r.mean(), "cost R": s.cost_r.mean(),
                       "stop/A": s.dist_a.mean()}
                if sd == 0:
                    row.update({"corr gold": np.corrcoef(daily, gd)[0, 1], "corr LEVELS": np.corrcoef(daily, lvp)[0, 1],
                                "R no top10%d": fk.r.mean(), "ovl T10%": overlap(fp)})
                else:
                    cells_ok.append(row["diff1"] > 0)
                rows.append(row)
        days = pd.Index(sorted(set(f.day) | set(r1.day)))
        days = days[(days >= pd.Timestamp("2019-01-01")) & (days < pd.Timestamp("2026-07-01"))]
        fd = f.groupby("day").hit.agg(["sum", "size"]); rd = r1.groupby("day").hit.agg(["sum", "size"])
        est, lo, hi = boot_ci(fd, rd, days, np.random.default_rng(SEED))
        rn = f[(f.day >= pd.Timestamp("2024-01-01")) & (f.day < pd.Timestamp("2026-07-01"))].r.mean()
        ok = all(cells_ok) and lo > 0 and rn >= 0
        gate.append(f"{fam}: cells diff1>0 {cells_ok} | pooled diff1 {est*100:+.2f} pts 95% CI [{lo*100:+.2f}, {hi*100:+.2f}] | "
                    f"net R 2024-26 {rn:+.3f} -> {'PASS' if ok else 'FAIL'}")
    pd.set_option("display.width", 300); pd.set_option("display.max_columns", 40)
    T = pd.DataFrame(rows).set_index(["family", "period", "side"])
    L += ["\n--- table (hit rates in %, diffs in points; R net per trade)", T.round(3).to_string(), "\n--- gate (FAMILY_DEFS 6)"] + gate
    txt = "\n".join(L); print(txt)
    open(os.path.join(OUTD, "step1_result.txt"), "w", encoding="utf-8").write(txt)
    F.to_parquet(os.path.join(OUTD, "step1_candidates.parquet"))


if __name__ == "__main__":
    main()
