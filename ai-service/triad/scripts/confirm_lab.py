"""CONFIRM phase 1 (docs/CONFIRM.md): seven price-action confirmations as an entry step on INTRA-5 candidates.
Writes reports/confirm.md and data/processed/confirm_results.parquet."""
import sys

import numpy as np
import pandas as pd
from numba import njit

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402
from tsr import calendar as cal_mod, config, intra5  # noqa: E402
from tsr.backtest import simulate  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW as COST  # noqa: E402
from tsr.features import next_news_utc  # noqa: E402
from tsr.levels import day_end_utc  # noqa: E402

W = 6
D = load(); bars = D["bars"]; idx = bars.index; A_h1 = D["A"]
P = config.DATA / "processed"
R = pd.read_parquet(P / "intra5_rows.parquet")
pE = np.load(P / "intra5_scores_regens.npy")
R["m"] = R.entry_time.dt.tz_convert(None).dt.to_period("M"); R["d"] = R.entry_time.dt.tz_convert("America/New_York").dt.date
months = pd.period_range("2017-01", "2026-11", freq="M"); tdays = R.groupby("m").d.nunique()
sel = np.zeros(len(R), bool)
for k, M in enumerate(months):
    if k < 3:
        continue
    prev = R.m.isin(months[k - 3:k]).to_numpy() & np.isfinite(pE)
    sel |= (R.m == M).to_numpy() & (pE >= intra5.threshold(pE[prev], int(tdays.reindex(months[k - 3:k]).sum())))
SETA = R[sel].assign(s=pE[sel]).sort_values(["entry_idx", "s"], ascending=[True, False]).drop_duplicates("entry_idx")
SETB = R[(R.with_trigger == 1) & (R.m >= pd.Period("2017-04", "M"))]
SETA = SETA[SETA.m >= pd.Period("2017-04", "M")]
cal = cal_mod.load_all()

# M5 bars and the M1 position of each M5 bar's last minute
m5 = bars.resample("5min", label="left", closed="left").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
last_m1 = (idx.searchsorted(m5.index + pd.Timedelta(minutes=5), side="left") - 1).astype(np.int64)
o5, h5, l5, c5 = (m5[k].to_numpy() for k in ("open", "high", "low", "close"))
m5start = m5.index


@njit(cache=True)
def detect(code, j0, side, ref, A, o5, h5, l5, c5, W):
    """returns conf_j (M5 bar whose close confirms / candle for stop orders; -1 none), stop price, structural stop distance."""
    n = len(j0); cj = np.full(n, -1, np.int64); sp = np.full(n, np.nan); sd = np.full(n, np.nan)
    N = len(c5)
    for t in range(n):
        s = side[t]; a = A[t]; j = j0[t]
        if j < 1 or j + W >= N or not a > 0:
            continue
        touched = False; run = 0
        for k in range(j, j + W):
            body = s * (c5[k] - o5[k]); rng = h5[k] - l5[k]
            if code == 1:      # ENGULF
                pb = s * (c5[k - 1] - o5[k - 1])
                if body > 0 and pb < 0 and body >= -pb and s * (c5[k] - o5[k - 1]) >= 0 and s * (o5[k] - c5[k - 1]) <= 0:
                    cj[t] = k; sd[t] = (c5[k] - l5[k] + 0.1 * a) if s > 0 else (h5[k] - c5[k] + 0.1 * a); break
            elif code == 2:    # PIN
                if rng > 0:
                    if s > 0:
                        wick = min(o5[k], c5[k]) - l5[k]; loc = (c5[k] - l5[k]) / rng
                    else:
                        wick = h5[k] - max(o5[k], c5[k]); loc = (h5[k] - c5[k]) / rng
                    if wick >= 0.5 * rng and wick >= 2 * abs(c5[k] - o5[k]) and loc >= 0.66:
                        cj[t] = k; sd[t] = (c5[k] - l5[k] + 0.1 * a) if s > 0 else (h5[k] - c5[k] + 0.1 * a); break
            elif code == 3:    # FOLLOW
                if s * (c5[k] - ref[t]) >= 0.25 * a:
                    cj[t] = k; break
            elif code == 4:    # RETEST
                if (s > 0 and l5[k] <= ref[t]) or (s < 0 and h5[k] >= ref[t]):
                    touched = True
                if touched and s * (c5[k] - ref[t]) > 0:
                    cj[t] = k; break
            elif code == 5:    # BREAKCONF: the first M5 bar is the candle
                cj[t] = j; sp[t] = h5[j] if s > 0 else l5[j]; sd[t] = h5[j] - l5[j] + 0.1 * a; break
            elif code == 6:    # INSIDE
                if k > j and h5[k] <= h5[k - 1] and l5[k] >= l5[k - 1]:
                    cj[t] = k; sp[t] = h5[k] if s > 0 else l5[k]; sd[t] = h5[k] - l5[k] + 0.1 * a; break
            elif code == 7:    # MOMO3
                run = run + 1 if body > 0 else 0
                if run >= 3:
                    cj[t] = k; break
        if sd[t] == sd[t]:
            sd[t] = min(max(sd[t], 0.3 * a), 1.5 * a)
    return cj, sp, sd


def forced_exit(i):
    fe = day_end_utc(D["day"][i])
    nxt = next_news_utc(cal, idx[i] + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
    return fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)


def run(orders, tp=np.nan):
    o = orders.assign(tp_r=tp, time_stop_bars=0)
    t = simulate(bars, o, COST)
    return t.r.where(t.filled).to_numpy(), t.filled.to_numpy()


rows, rng = [], np.random.default_rng(0)
NAMES = {1: "C1 ENGULF", 2: "C2 PIN", 3: "C3 FOLLOW", 4: "C4 RETEST", 5: "C5 BREAKCONF", 6: "C6 INSIDE", 7: "C7 MOMO3"}
PER = (("2017-23", "2017-04", "2023-12"), ("2024-26", "2024-01", "2026-12"))
for setname, S in (("A INTRA-5 picks", SETA), ("B raw trigger", SETB)):
    S = S.reset_index(drop=True)
    i = S.i.to_numpy(); side = S.side.to_numpy().astype(np.int64); A = A_h1[i]; ref = bars.close.to_numpy()[i]
    fe = forced_exit(i); fe_i = idx.searchsorted(pd.DatetimeIndex(fe), side="left")
    j0 = m5start.searchsorted(idx[i] + pd.Timedelta(minutes=1), side="left").astype(np.int64)
    base = pd.DataFrame({"ts": idx[i], "side": side, "entry_type": "market", "sl_dist": A, "force_exit_ts": fe})
    imm, _ = run(base); imm2, _ = run(base, 2.0)
    per_m = S.m.to_numpy()

    def block(lab, r, mask=None):
        for per, lo, hi in PER:
            pm = (per_m >= pd.Period(lo, "M")) & (per_m <= pd.Period(hi, "M"))
            mm = pm & np.isfinite(r) if mask is None else pm & mask & np.isfinite(r)
            x = r[mm]
            rows.append({"set": setname, "variant": lab, "period": per, "n": int(mm.sum()), "kept%": 100 * mm.sum() / max(pm.sum(), 1),
                         "R": x.mean() if len(x) else np.nan, "t": x.mean() / (x.std() / np.sqrt(len(x))) if len(x) > 2 else np.nan,
                         "win%": 100 * (x > 0).mean() if len(x) else np.nan, "totR": x.sum()})

    block("IMMEDIATE", imm); block("IMMEDIATE TP2", imm2)
    for code, nm in NAMES.items():
        cj, sp, sd = detect(code, j0, side, ref, A, o5, h5, l5, c5, W)
        ok = cj >= 0
        sig_m1 = np.where(ok, last_m1[np.clip(cj, 0, len(last_m1) - 1)], -1)
        ok &= (sig_m1 >= 0) & (sig_m1 + 1 < fe_i)
        if code in (5, 6):
            end_m1 = last_m1[np.clip(j0 + W - 1, 0, len(last_m1) - 1)]
            od = pd.DataFrame({"ts": idx[np.clip(sig_m1, 0, None)], "side": side, "entry_type": "stop", "entry_price": sp,
                               "expiry_bars": np.maximum(end_m1 - sig_m1, 1), "sl_dist": A, "force_exit_ts": fe})
        else:
            od = pd.DataFrame({"ts": idx[np.clip(sig_m1, 0, None)], "side": side, "entry_type": "market", "sl_dist": A, "force_exit_ts": fe})
        od = od[ok]
        res = {}
        for lab, oo, tp in (("CONFIRMED", od, np.nan), ("CONFIRMED TP2", od, 2.0)) + (
                (("CONFIRMED struct-stop", od.assign(sl_dist=sd[ok]), np.nan),) if code in (1, 2, 5, 6) else ()):
            r_, f_ = run(oo, tp)
            full = np.full(len(S), np.nan); full[np.flatnonzero(ok)] = r_
            res[lab] = full
            block(f"{nm} | {lab}", full)
        conf_mask = np.isfinite(res["CONFIRMED"])
        block(f"{nm} | SAME-IMMEDIATE", imm, conf_mask)
        # DELAY placebo: all candidates, market entry after a random delay drawn from this confirmation's delays
        delays = (sig_m1[conf_mask] - i[conf_mask])
        if len(delays):
            dly = rng.choice(delays, size=len(S))
            ts_i = i + dly
            okd = ts_i + 1 < fe_i
            dd = pd.DataFrame({"ts": idx[np.clip(ts_i, 0, len(idx) - 1)], "side": side, "entry_type": "market", "sl_dist": A, "force_exit_ts": fe})[okd]
            r_, _ = run(dd)
            full = np.full(len(S), np.nan); full[np.flatnonzero(okd)] = r_
            block(f"{nm} | DELAY placebo", full)
        print(setname, nm, "confirmed", int(conf_mask.sum()), flush=True)
T = pd.DataFrame(rows)
T.to_parquet(P / "confirm_results.parquet")


def get(s, v, p, col="R"):
    x = T[(T.set == s) & (T.variant == v) & (T.period == p)]
    return float(x[col].iloc[0]) if len(x) else np.nan


G = []
for nm in NAMES.values():
    a_ok = all(get("A INTRA-5 picks", f"{nm} | CONFIRMED", p) > get("A INTRA-5 picks", "IMMEDIATE", p) and
               get("A INTRA-5 picks", f"{nm} | CONFIRMED", p) > get("A INTRA-5 picks", f"{nm} | DELAY placebo", p) + 0.02 for p, _, _ in PER) \
        and get("A INTRA-5 picks", f"{nm} | CONFIRMED", "2024-26", "totR") >= 0.9 * get("A INTRA-5 picks", "IMMEDIATE", "2024-26", "totR")
    b_ok = (get("B raw trigger", f"{nm} | CONFIRMED", "2024-26") > 0 and get("B raw trigger", f"{nm} | CONFIRMED", "2024-26", "t") >= 2
            and get("B raw trigger", f"{nm} | CONFIRMED", "2024-26") > get("B raw trigger", f"{nm} | DELAY placebo", "2024-26") + 0.02
            and get("B raw trigger", f"{nm} | CONFIRMED", "2017-23") >= -0.03)
    G.append({"confirmation": nm, "A improves INTRA-5": a_ok, "B creates edge": b_ok})
GT = pd.DataFrame(G)
piv = T.pivot_table(index=["set", "variant"], columns="period", values=["n", "kept%", "R", "t", "win%", "totR"], sort=False)
md = [open("docs/CONFIRM.md", encoding="utf-8").read(), "\n# Results (phase 1, one run)\n", piv.round(3).to_markdown(),
      "\n## Gates\n", GT.to_markdown(index=False)]
(config.REPORTS / "confirm.md").write_text("\n".join(md), encoding="utf-8")
pd.set_option("display.width", 250); pd.set_option("display.max_rows", 200)
print(piv.round(3).to_string()); print(GT.to_string(index=False))
