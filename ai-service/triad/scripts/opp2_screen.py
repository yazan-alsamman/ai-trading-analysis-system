"""OPP-2 — failed auction / session auction / volatility transition: screen + novelty.
Spec: research_v3/experiments/registered/OPP-2.md."""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from numba import njit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from opp_engine import build_m5, day_end, load_m1, trading_day  # noqa: E402
from opp_engine import COST2  # noqa: E402
from tsr.backtest import simulate  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW  # noqa: E402

RNG = np.random.default_rng(11)
PERIODS = {"2019-21": (2019, 2021), "2022-23": (2022, 2023), "2024-25": (2024, 2025), "2026": (2026, 2026)}
OUT = ROOT / "research_v3" / "tracks" / "opportunity_engine"
lines: list[str] = []


def say(s=""):
    print(s)
    lines.append(s)


# ----------------------------------------------------------------------------- value area
def value_areas(m1: pd.DataFrame) -> pd.DataFrame:
    day = trading_day(m1.index)
    lo, hi = m1.low.to_numpy(), m1.high.to_numpy()
    d = pd.DataFrame({"day": day, "lo": lo, "hi": hi, "close": m1.close.to_numpy()})
    D = d.groupby("day").agg(high=("hi", "max"), low=("lo", "min"), close=("close", "last"))
    pc = D.close.shift(1)
    tr = np.maximum(D.high - D.low, np.maximum((D.high - pc).abs(), (D.low - pc).abs()))
    w = (0.02 * tr.rolling(14).mean()).to_dict()          # ATR through day d, used for day d+1
    starts = np.r_[0, np.flatnonzero(day[1:] != day[:-1]) + 1, len(day)]
    rows = []
    for a, b in zip(starts[:-1], starts[1:]):
        dd = day[a]
        wd = w.get(dd, np.nan)
        if not np.isfinite(wd) or wd <= 0 or b - a < 60:
            continue
        base = np.floor(lo[a:b].min() / wd)
        li = (np.floor(lo[a:b] / wd) - base).astype(np.int64)
        hi_ = (np.floor(hi[a:b] / wd) - base).astype(np.int64)
        nb = hi_.max() + 2
        diff = np.zeros(nb + 1)
        np.add.at(diff, li, 1.0)
        np.add.at(diff, hi_ + 1, -1.0)
        cnt = np.cumsum(diff)[:nb]
        poc = int(np.argmax(cnt))
        tot, acc, u, v = cnt.sum(), cnt[poc], poc, poc
        while acc < 0.7 * tot:
            up = cnt[v + 1] if v + 1 < nb else -1
            dn = cnt[u - 1] if u - 1 >= 0 else -1
            if up < 0 and dn < 0:
                break
            if up >= dn:
                v += 1
                acc += up
            else:
                u -= 1
                acc += dn
        rows.append((dd, (base + v + 1) * wd, (base + u) * wd, (base + poc + 0.5) * wd))
    va = pd.DataFrame(rows, columns=["day", "vah", "val", "poc"]).set_index("day")
    return va.shift(1)          # previous trading day's value area (index = the day it is used on)


@njit(cache=True)
def _fa_short(c, h, A, V, day, m30end, ok):
    n = len(c)
    sig = np.full(n, False)
    ext_out = np.full(n, np.nan)
    outside = False
    start = -1
    ext = 0.0
    acc = 0
    done_day = -1
    cur = -1
    for i in range(n):
        if day[i] != cur:
            cur = day[i]
            outside = False
            acc = 0
        if day[i] == done_day or np.isnan(V[i]) or np.isnan(A[i]):
            continue
        if not outside:
            if c[i] > V[i]:
                outside = True
                start = i
                ext = h[i]
                acc = 1 if m30end[i] else 0
            continue
        ext = max(ext, h[i])
        if c[i] <= V[i]:
            if i - start <= 12 and ext >= V[i] + 0.2 * A[i] and ok[i]:
                sig[i] = True
                ext_out[i] = ext
                done_day = day[i]
            outside = False
            acc = 0
            continue
        if m30end[i]:
            acc += 1
            if acc >= 2:          # accepted: no failed-auction event on this side today
                done_day = day[i]
                outside = False
    return sig, ext_out


def events(b: pd.DataFrame, va: pd.DataFrame) -> pd.DataFrame:
    b = b.join(va, on="day")
    o, h, l, c, A = (b[k].to_numpy() for k in ["open", "high", "low", "close", "A"])
    hr = b.hour_ny.to_numpy()
    ok = ~((hr >= 15.92) & (hr < 18.0))
    day = b.day.to_numpy().astype("datetime64[D]").astype(np.int64)
    lab = pd.DatetimeIndex(b.label)
    m30end = (lab.minute % 30 == 25)
    ev = []
    # ---- FA
    s, ext = _fa_short(c, h, A, b.vah.to_numpy(), day, m30end, ok)
    i = np.flatnonzero(s)
    ev.append(pd.DataFrame({"i": i, "side": -1, "kind": "FA", "stop_A": (ext[i] + 0.1 * A[i] - c[i]) / A[i]}))
    s, ext = _fa_short(-c, -l, A, -b.val.to_numpy(), day, m30end, ok)
    i = np.flatnonzero(s)
    ev.append(pd.DataFrame({"i": i, "side": 1, "kind": "FA", "stop_A": (c[i] - (-ext[i] - 0.1 * A[i])) / A[i]}))
    # ---- SA
    sess = np.select([(hr >= 18) | (hr < 2), (hr >= 2) & (hr < 8), (hr >= 8) & (hr < 13)], ["ASIA", "LDN", "NY"], "")
    b["sess"] = sess
    rng = b[b.sess != ""].groupby(["day", "sess"]).agg(sh=("high", "max"), sl=("low", "min"))
    prev = {"LDN": "ASIA", "NY": "LDN"}
    for cur_s, prv in prev.items():
        r = rng.xs(prv, level="sess")
        m = b.sess.to_numpy() == cur_s
        ph = b.day.map(r.sh).to_numpy()
        pl = b.day.map(r.sl).to_numpy()
        for side, cond in [(1, c > ph + 0.05 * A), (-1, c < pl - 0.05 * A)]:
            f = m & cond & ok & np.isfinite(A)
            idx = pd.Series(np.flatnonzero(f))
            first = idx.groupby(day[idx.to_numpy()]).min().to_numpy()
            ev.append(pd.DataFrame({"i": first, "side": side, "kind": f"SA_{prv[0]}{cur_s[0]}", "stop_A": 1.0}))
    # ---- VT
    pcl = np.r_[np.nan, c[:-1]]
    tr = np.maximum(h - l, np.maximum(np.abs(h - pcl), np.abs(l - pcl)))
    trs = pd.Series(tr)
    a288 = trs.ewm(alpha=1 / 288, adjust=False).mean().shift(1)
    r6 = trs.rolling(6).mean() / a288
    quiet = r6.shift(6).rolling(19).max() <= 1.0
    cand = np.flatnonzero(((r6 >= 2.0) & quiet).to_numpy() & ok & np.isfinite(A))
    keep, last = [], -10**9
    for k in cand:
        if k - last >= 24:
            keep.append(k)
            last = k
    keep = np.array(keep, dtype=np.int64)
    side = np.sign(c[keep] - c[keep - 6]).astype(int)
    vt = pd.DataFrame({"i": keep, "side": side, "kind": "VT", "stop_A": 1.0})
    ev.append(vt[vt.side != 0])
    E = pd.concat(ev, ignore_index=True)
    E = E[E.stop_A <= 1.5].copy()
    E["stop_A"] = E.stop_A.clip(lower=0.6)
    E["day"] = b.day.to_numpy()[E.i]
    E["year"] = pd.DatetimeIndex(E.day).year
    E["ts"] = b.last_ts.to_numpy()[E.i]
    E["A"] = A[E.i]
    E["close"] = c[E.i]
    E["trend_side"] = np.sign(b.ema_slope.to_numpy()[E.i]).astype(int)
    E["hour_ny"] = hr[E.i]
    return E.sort_values("i").reset_index(drop=True)


def sim(m1, ts, side, sl_dist, tp_r, cost=GOLD_FXPRO_RAW, **extra) -> pd.DataFrame:
    o = pd.DataFrame({"ts": ts, "side": side, "sl_dist": sl_dist, "tp_r": tp_r, **extra})
    o["force_exit_ts"] = day_end(o.ts)
    return simulate(m1, o, cost)


def period_of(y):
    for k, (a, b) in PERIODS.items():
        if a <= y <= b:
            return k
    return None


def boot_p(v_by_day: pd.Series, n=2000) -> float:
    v = v_by_day.to_numpy()
    if len(v) < 5:
        return np.nan
    m = np.array([RNG.choice(v, len(v)).mean() for _ in range(n)])
    return float((m <= 0).mean())


def main():
    m1 = load_m1()
    m1 = m1[m1.index < pd.Timestamp("2026-11-05 22:00", tz="UTC")]
    b = build_m5(m1)
    va = value_areas(m1)
    E = events(b, va)
    E["period"] = E.year.map(period_of)
    print(E.groupby(["kind", "period"]).size().unstack())
    sl = (E.stop_A * E.A).to_numpy()
    s = E.side.to_numpy()
    t1 = sim(m1, E.ts, s, sl, 2.0)
    t1o = sim(m1, E.ts, -s, sl, 2.0)
    t1c2 = sim(m1, E.ts, s, sl, 2.0, cost=COST2)
    scr = sim(m1, E.ts, s, E.A.to_numpy(), 1.0)
    scro = sim(m1, E.ts, -s, E.A.to_numpy(), 1.0)
    ts_ = E.trend_side.replace(0, 1).to_numpy()
    ttr = sim(m1, E.ts, ts_, sl, 2.0)
    E["r"], E["r_opp"], E["r_c2"], E["r_trend"] = t1.r.values, t1o.r.values, t1c2.r.values, ttr.r.values
    E["filled"] = t1.filled.values & t1o.filled.values & ttr.filled.values
    E["hit"] = (scr.reason == "tp").values
    E["hit_opp"] = (scro.reason == "tp").values
    E["exit_time"] = t1.exit_time.values

    # VT OCO (direction-free)
    vt = E[E.kind == "VT"]
    oco = []
    for sd in (1, -1):
        t = sim(m1, vt.ts, np.full(len(vt), sd), vt.A.to_numpy(), 2.0,
                entry_type="stop", entry_price=vt.close.to_numpy() + sd * 0.3 * vt.A.to_numpy(), expiry_bars=60)
        oco.append(t)
    L, S = oco
    ei_l = np.where(L.filled, L.entry_idx, np.iinfo(np.int64).max)
    ei_s = np.where(S.filled, S.entry_idx, np.iinfo(np.int64).max)
    r_oco = np.where(ei_l < ei_s, L.r, np.where(ei_s < ei_l, S.r,
                     np.where(L.filled.values, np.minimum(L.r.fillna(9), S.r.fillna(9)), np.nan)))
    vto = vt[["day", "year", "period"]].copy()
    vto["r"] = r_oco
    vto = vto[np.isfinite(vto.r)]

    # C-after placebo: random times after the event, same day + session (OPP-1 session map), same side and stop in A
    hr = b.hour_ny.to_numpy()
    okw = ~((hr >= 15.92) & (hr < 18.0)) & np.isfinite(b.A.to_numpy())
    sess = np.select([hr >= 18, hr < 3, hr < 8], [0, 0, 1], 2)
    key = b.day.to_numpy().astype("datetime64[D]").astype(np.int64) * 3 + sess
    pos = np.flatnonzero(okw)
    order = np.lexsort((pos, key[pos]))
    pos, kk = pos[order], key[pos][order]
    Ef = E[E.filled].copy()
    rows = []
    for j in range(10):
        pick = np.full(len(Ef), -1)
        for n_, (i, k) in enumerate(zip(Ef.i.to_numpy(), key[Ef.i.to_numpy()])):
            lo_, hi_ = np.searchsorted(kk, k, "left"), np.searchsorted(kk, k, "right")
            seg = pos[lo_:hi_]
            seg = seg[seg > i]
            if len(seg):
                pick[n_] = RNG.choice(seg)
        okp = pick >= 0
        rows.append(pd.DataFrame({"eid": Ef.index[okp], "ts": b.last_ts.to_numpy()[pick[okp]],
                                  "side": Ef.side.to_numpy()[okp],
                                  "sl": Ef.stop_A.to_numpy()[okp] * b.A.to_numpy()[pick[okp]]}))
    P = pd.concat(rows, ignore_index=True)
    tp = sim(m1, P.ts, P.side.to_numpy(), P.sl.to_numpy(), 2.0)
    P["r"] = tp.r.values
    Ef["r_C"] = P[tp.filled.values].groupby("eid").r.mean()

    # overlap with OPP-1 candidates (same side within ±12 M5 bars)
    O1 = pd.read_parquet(ROOT / "data" / "processed" / "opp1_candidates.parquet")
    O1["day"] = pd.to_datetime(O1.day)
    ov = np.zeros(len(Ef), bool)
    for sd in (1, -1):
        oi = np.sort(O1[O1.side == sd].i.to_numpy())
        m = Ef.side.to_numpy() == sd
        ei = Ef.i.to_numpy()[m]
        a = np.searchsorted(oi, ei - 12, "left")
        bb = np.searchsorted(oi, ei + 12, "right")
        ov[np.flatnonzero(m)] = bb > a
    Ef["ovl_opp1"] = ov

    TD = pd.read_parquet(ROOT / "research_v3" / "portfolio" / "attribution" / "triad_daily_2019_2026.parquet")
    TD.index = pd.to_datetime(TD.index)
    o1d = {br: O1[O1.brain == br].groupby("day").r.sum() for br in ["TC", "LR", "VE"]}

    say("## OPP-2 results (T1 = event stop, TP 2R, day end; SCREEN = +1A before −1A)")
    res, pvals = [], {}
    kinds = ["FA", "SA_AL", "SA_LN", "VT"]
    for kd in kinds + ["VT_OCO"]:
        for p in PERIODS:
            if kd == "VT_OCO":
                t = vto[vto.period == p]
                d = t.groupby("day").r.sum()
                res.append(dict(kind=kd, period=p, n=len(t), R=t.r.mean(), t=d.mean() / d.std() * np.sqrt(len(d))))
                continue
            t = Ef[(Ef.kind == kd) & (Ef.period == p)]
            if not len(t):
                continue
            pa = 0.5 * (t.r + t.r_opp)
            d = t.groupby("day").r.sum()
            ndays = b[b.year.between(*PERIODS[p])].day.nunique()
            a, bb_ = PERIODS[p]
            base = TD[(TD.index.year >= a) & (TD.index.year <= bb_)].TRIAD2
            dd = d.reindex(base.index).fillna(0)
            res.append(dict(kind=kd, period=p, n=len(t), per_day=len(t) / ndays, hit=t.hit.mean(),
                            hit_opp=t.hit_opp.mean(), R=t.r.mean(), t=d.mean() / d.std() * np.sqrt(len(d)),
                            plcA=pa.mean(), plcC=t.r_C.mean(), trend=t.r_trend.mean(), R_cost2=t.r_c2.mean(),
                            with_trend=(t.side == t.trend_side).mean(),
                            R_with=t[t.side == t.trend_side].r.mean(), R_against=t[t.side != t.trend_side].r.mean(),
                            ovl_opp1=t.ovl_opp1.mean(), corr_T2=dd.corr(base),
                            **{f"corr_{k}": d.corr(v.reindex(d.index).fillna(0)) for k, v in o1d.items()}))
    R = pd.DataFrame(res)
    say(R[["kind", "period", "n", "per_day", "hit", "hit_opp", "R", "t", "plcA", "plcC", "trend", "R_cost2"]]
        .to_markdown(index=False, floatfmt=".3f"))
    say()
    say("### Trend split, overlap and correlations")
    say(R[["kind", "period", "with_trend", "R_with", "R_against", "ovl_opp1", "corr_T2", "corr_TC", "corr_LR", "corr_VE"]]
        .dropna(subset=["with_trend"]).to_markdown(index=False, floatfmt=".3f"))
    say()

    say("### Gates (discovery+validation 2019–23)")
    G = []
    for kd in kinds:
        t = Ef[(Ef.kind == kd) & Ef.period.isin(["2019-21", "2022-23"])]
        pa = 0.5 * (t.r + t.r_opp)
        p_a = boot_p((t.r - pa).groupby(t.day).sum())
        p_tr = boot_p((t.r - t.r_trend).groupby(t.day).sum())
        rr = R.set_index(["kind", "period"])
        screen = all(rr.loc[(kd, p), "hit"] >= 0.53 for p in ["2019-21", "2022-23"])
        c_ok = all(rr.loc[(kd, p), "R"] > rr.loc[(kd, p), "plcC"] for p in ["2019-21", "2022-23"])
        corr_ok = all(abs(rr.loc[(kd, p), "corr_T2"]) < 0.2 and
                      max(abs(rr.loc[(kd, p), f"corr_{k}"]) for k in o1d) < 0.3 for p in ["2019-21", "2022-23"])
        pvals[kd] = p_a
        G.append(dict(kind=kd, SCREEN=screen, edge_vs_A=(t.r - pa).mean(), p_A=p_a, beats_C=c_ok,
                      edge_vs_trend=(t.r - t.r_trend).mean(), p_trend=p_tr, NOVELTY=((t.r - t.r_trend).mean() > 0
                                                                                      and p_tr < 0.10 and corr_ok)))
    vo = vto[vto.period.isin(["2019-21", "2022-23"])]
    pvals["VT_OCO"] = boot_p(vo.groupby("day").r.sum())
    G.append(dict(kind="VT_OCO", SCREEN=np.nan, edge_vs_A=vo.r.mean(), p_A=pvals["VT_OCO"],
                  OCO_both=all(R.set_index(["kind", "period"]).loc[("VT_OCO", p), "R"] > 0 for p in ["2019-21", "2022-23"])))
    G = pd.DataFrame(G)
    ps = G.p_A.to_numpy()
    order = np.argsort(ps)
    holm = np.zeros(len(ps), bool)
    for rank, j in enumerate(order):
        if ps[j] < 0.05 / (len(ps) - rank):
            holm[j] = True
        else:
            break
    G["G1_holm"] = holm & (G.edge_vs_A > 0) & G.beats_C.fillna(True).astype(bool)
    say(G.to_markdown(index=False, floatfmt=".3f"))
    say()
    shas = {p: hashlib.sha256((ROOT / "scripts" / p).read_bytes()).hexdigest()[:16]
            for p in ["opp_engine.py", "opp2_screen.py"]}
    say(f"script sha256: {shas}")
    (OUT / "OPP-2_numbers.md").write_text("# OPP-2 numbers\n\n" + "\n".join(lines), encoding="utf-8")
    E.to_parquet(ROOT / "data" / "processed" / "opp2_events.parquet")


if __name__ == "__main__":
    main()
