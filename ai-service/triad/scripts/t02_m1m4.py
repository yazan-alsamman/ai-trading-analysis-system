"""T02-MACRO M1–M4 (research_v3/experiments/registered/T02-MACRO.md; M0 accepted). Writes
research_v3/tracks/macro_intelligence/M1_M4_RESULTS.md.
M2 signs fixed here BEFORE computing (economic mechanism, same as the M1 logic): real ↓ → gold ↑ (s = −z real10);
nominal ↓ → gold ↑ (s = −z nom10); breakeven ↑ → gold ↑ (s = +z be10); 2Y ↓ (policy easing) → gold ↑ (s = −z nom2);
real orthogonal to breakeven ↓ → gold ↑ (s = −z resid).
p-values: Spearman IC t-stat with effective n = n ÷ overlap (1 for ≤ 24 h, 3 for 72 h); Holm over the 5 horizons."""
import hashlib
import sys

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402
from tsr import config  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW as COST  # noqa: E402
from tsr.features import context_arrays  # noqa: E402
from tsr.levels import build_levels, day_end_utc  # noqa: E402

ROOT = config.ROOT / "research_v3"
NY = "America/New_York"
HZ = ["1h", "4h", "close", "24h", "72h"]
OVERLAP = {"1h": 1, "4h": 1, "close": 1, "24h": 1, "72h": 3}
PERIODS = [("2016–18 explore", 2016, 2018), ("2019–21 discovery", 2019, 2021), ("2022–23 validation", 2022, 2023),
           ("2024–25 robustness", 2024, 2025), ("2026 known", 2026, 2026)]
SWAP_LONG, SWAP_SHORT = -6.3, 1.6          # % per year of price (FxPro gold, as in earlier research)
RNG = np.random.default_rng(20261202)
L = []


def zpast(x, n=250, mn=120):
    return (x - x.rolling(n, min_periods=mn).mean().shift(1)) / x.rolling(n, min_periods=mn).std().shift(1)


def build():
    D = load(); bars = D["bars"]; idx = D["idx"]
    lv = build_levels(bars, 25.0); a = context_arrays(bars, lv)
    o = bars.open.to_numpy(); spr = COST.effective_spread(bars["spread"])
    T = pd.read_parquet(ROOT / "datasets/point_in_time/treasury_yields.parquet")
    T = T[T.real10.notna() & T.nom10.notna() & T.nom2.notna()]
    d = T[["real10", "nom10", "be10", "nom2"]].diff() * 100
    Z = pd.DataFrame({f"z_{c}": zpast(d[c]) for c in d.columns})
    for c in d.columns:
        Z[f"z5_{c}"] = zpast(d[c].rolling(5).sum())
    beta = (d.real10.rolling(250, min_periods=120).cov(d.be10) / d.be10.rolling(250, min_periods=120).var()).shift(1)
    Z["z_resid"] = zpast(d.real10 - beta * d.be10)
    E = T[["publication_time"]].join(Z)
    E = E[E.publication_time > idx.min()]
    j = idx.searchsorted(pd.DatetimeIndex(E.publication_time), side="left")
    E = E[j < len(idx) - 5000].copy(); j = j[j < len(idx) - 5000]
    E["i"] = j; E["dec"] = idx[j]; E["year"] = pd.DatetimeIndex(E.dec).tz_convert(NY).year
    E["atr"] = a["atr_d1"][j]; E["px"] = o[j]
    E = E[np.isfinite(E.atr) & (E.atr > 0)].copy()
    i0 = E.i.to_numpy()
    tgt = {"1h": E.dec + pd.Timedelta(hours=1), "4h": E.dec + pd.Timedelta(hours=4),
           "close": day_end_utc(D["day"][i0]), "24h": E.dec + pd.Timedelta(hours=24), "72h": E.dec + pd.Timedelta(hours=72)}
    for h, t in tgt.items():
        k = idx.searchsorted(pd.DatetimeIndex(t), side="left"); k = np.clip(k, 0, len(idx) - 1)
        E[f"mv_{h}"] = (o[k] - o[i0]) / E.atr.to_numpy()
        ent = pd.DatetimeIndex(E.dec).tz_convert(NY) - pd.Timedelta(hours=17)
        ext = pd.DatetimeIndex(idx[k]).tz_convert(NY) - pd.Timedelta(hours=17)
        nights = np.maximum((ext.normalize() - ent.normalize()).days, 0)
        E[f"nights_{h}"] = nights
        E[f"cost_{h}"] = (spr[i0] + 2 * COST.slip_market + 2 * COST.commission_per_unit_side) / E.atr.to_numpy()
        E.loc[k <= i0, f"mv_{h}"] = np.nan                     # exit not after entry (data end)
    # price features (completed trading days before the decision)
    day = pd.Series(pd.to_datetime(D["day"])).dt.date.to_numpy()
    dc = pd.Series(bars.close.to_numpy(), index=day).groupby(level=0).last()
    dopen = pd.Series(o, index=day).groupby(level=0).first()
    dpos = np.searchsorted(dc.index.to_numpy(), day[i0])      # position of the decision's trading day
    cl = dc.to_numpy(); op = dopen.reindex(dc.index).to_numpy()
    prev = lambda k: cl[np.clip(dpos - k, 0, len(cl) - 1)]  # noqa: E731
    E["p_r1"] = (o[i0] - prev(1)) / E.atr; E["p_r5"] = (o[i0] - prev(5)) / E.atr; E["p_r20"] = (o[i0] - prev(20)) / E.atr
    E["p_dmove"] = (prev(1) - op[np.clip(dpos - 1, 0, len(op) - 1)]) / E.atr
    atr_s = pd.Series(a["atr_d1"]).iloc[i0]
    E["p_atr_ratio"] = E.atr / pd.Series(E.atr.to_numpy()).rolling(60, min_periods=20).mean().shift(1).to_numpy()
    E["dow"] = pd.DatetimeIndex(E.dec).tz_convert(NY).dayofweek
    E["atr_t"] = pd.qcut(E.atr.rank(method="first"), 3, labels=False)
    return E


def swap_atr(E, h, side):
    rate = np.where(side > 0, SWAP_LONG, SWAP_SHORT) / 100 / 365
    return rate * E[f"nights_{h}"].to_numpy() * E.px.to_numpy() / E.atr.to_numpy()   # signed: + = credit


def net_R(E, h, side, cost_mult=1.0):
    return side * E[f"mv_{h}"].to_numpy() - cost_mult * E[f"cost_{h}"].to_numpy() + swap_atr(E, h, side)


def ic_test(s, y, ov):
    ok = np.isfinite(s) & np.isfinite(y)
    if ok.sum() < 30:
        return np.nan, np.nan, int(ok.sum())
    r = stats.spearmanr(s[ok], y[ok]).statistic
    n = ok.sum() / ov
    t = r * np.sqrt(max(n - 2, 1)) / np.sqrt(max(1 - r * r, 1e-9))
    return r, 2 * stats.t.sf(abs(t), max(n - 2, 1)), int(ok.sum())


def holm(p):
    p = np.asarray(p, float); order = np.argsort(p); out = np.empty_like(p); m = len(p); run = 0
    for rank, k in enumerate(order):
        run = max(run, min(1.0, (m - rank) * p[k])); out[k] = run
    return out


def signal_block(E, name, s_col, sign):
    """M1/M2 tests for one signal. Returns markdown lines and the gate dict per horizon."""
    s = sign * E[s_col].to_numpy()
    lines = [f"### {name} (s = {'+' if sign > 0 else '−'}{s_col})\n"]
    disc = (E.year >= 2019) & (E.year <= 2023)
    ics = {h: ic_test(s[disc], E.loc[disc, f"mv_{h}"].to_numpy(), OVERLAP[h]) for h in HZ}
    hp = holm([ics[h][1] for h in HZ])
    rows, gates = [], {}
    ev = np.abs(E[s_col].to_numpy()) >= 1.0
    for hi, h in enumerate(HZ):
        r = {"horizon": h, "IC 2019–23": ics[h][0], "p": ics[h][1], "Holm p": hp[hi], "n": ics[h][2]}
        rob = (E.year >= 2024) & (E.year <= 2025)
        r["IC 2024–25"] = ic_test(s[rob], E.loc[rob, f"mv_{h}"].to_numpy(), OVERLAP[h])[0]
        side = np.sign(s)
        R = net_R(E, h, side)
        per_ok = []
        for lab, lo, hi_ in PERIODS:
            m = ev & (E.year >= lo).to_numpy() & (E.year <= hi_).to_numpy() & np.isfinite(R)
            r[f"R {lab}"] = f"{np.nanmean(R[m]):+.3f} (n {m.sum()})"
            if lab.startswith(("2019", "2022", "2024")):
                per_ok.append(np.nanmean(R[m]) > 0)
        dev = ev & (E.year >= 2019).to_numpy() & (E.year <= 2025).to_numpy() & np.isfinite(R)
        tot = R[dev].sum()
        mv = E[f"mv_{h}"].to_numpy()[dev]; cst = E[f"cost_{h}"].to_numpy()[dev]
        pa = [float((sd * mv - cst + swap_atr(E[dev], h, sd)).sum()) for sd in (RNG.choice([-1.0, 1.0], dev.sum()) for _ in range(200))]
        # placebo C: same sides moved to random days of the same (ATR tercile, weekday) stratum
        pool = E[(E.year >= 2019) & (E.year <= 2025) & np.isfinite(E[f"mv_{h}"])].reset_index(drop=True)
        strata = pool.groupby(["atr_t", "dow"]).indices
        evs = E[dev]; sd_ev = side[dev]
        pc = []
        for _ in range(200):
            tot_c = 0.0
            for (key, sdv) in zip(zip(evs.atr_t, evs.dow), sd_ev):
                cand = strata.get(key)
                if cand is None:
                    continue
                q = pool.iloc[cand[RNG.integers(len(cand))]]
                tot_c += sdv * q[f"mv_{h}"] - q[f"cost_{h}"]
            pc.append(tot_c)
        r.update({"event total 2019–25": tot, "placebo A q95": np.quantile(pa, 0.95), "placebo C q95": np.quantile(pc, 0.95),
                  "R cost×2 2019–25": float(np.nanmean(net_R(E, h, side, 2.0)[dev]))})
        gates[h] = bool(hp[hi] < 0.05 and ics[h][0] > 0 and np.sign(r["IC 2024–25"]) == np.sign(ics[h][0]) and all(per_ok)
                        and tot > r["placebo A q95"] and tot > r["placebo C q95"])
        r["PASS"] = gates[h]
        rows.append(r)
    lines.append(pd.DataFrame(rows).to_markdown(index=False, floatfmt=".3f") + "\n")
    return lines, gates


def m3(E):
    PRICE = ["p_r1", "p_r5", "p_r20", "p_dmove", "p_atr_ratio"]
    MACRO = ["z_real10", "z_be10", "z_nom2", "z_nom10", "z5_real10", "z5_be10", "z5_nom2", "z5_nom10"]
    E = E.copy()
    for c in MACRO:
        E[f"{c}_shuf"] = E.groupby("year")[c].transform(lambda x: x.sample(frac=1.0, random_state=7).to_numpy())
        E[f"{c}_lag"] = E[c].shift(1)
    sets = {"PRICE": PRICE, "MACRO": MACRO, "COMBINED": PRICE + MACRO,
            "MACRO shuffled": [f"{c}_shuf" for c in MACRO], "MACRO delayed +1d": [f"{c}_lag" for c in MACRO]}
    lines = ["## M3 — incremental alpha (walk-forward ridge, yearly refit, expanding from 2016, scored 2019 →)\n"]
    gates = {}
    for h in HZ:
        y = E[f"mv_{h}"]
        res = {}
        for nm, cols in sets.items():
            pred = pd.Series(np.nan, index=E.index)
            for Y in range(2019, 2027):
                tr = (E.year < Y) & y.notna() & E[cols].notna().all(axis=1)
                # exits must be before the scored year starts (72 h overlap at the boundary)
                tr &= pd.DatetimeIndex(E.dec) < pd.Timestamp(f"{Y}-01-01", tz=NY) - pd.Timedelta(days=4)
                te = (E.year == Y) & E[cols].notna().all(axis=1)
                if tr.sum() < 200 or te.sum() == 0:
                    continue
                sc = StandardScaler().fit(E.loc[tr, cols])
                m = Ridge(alpha=10.0).fit(sc.transform(E.loc[tr, cols]), y[tr])
                pred[te] = m.predict(sc.transform(E.loc[te, cols]))
            side = np.sign(pred.to_numpy())
            trade = np.abs(pred.to_numpy()) > E[f"cost_{h}"].to_numpy()
            R = np.where(trade, net_R(E, h, side), 0.0)
            r = {}
            for lab, lo, hi in PERIODS[1:]:
                m_ = (E.year >= lo).to_numpy() & (E.year <= hi).to_numpy() & np.isfinite(pred.to_numpy()) & y.notna().to_numpy()
                r[f"IC {lab}"] = stats.spearmanr(pred[m_], y[m_]).statistic if m_.sum() > 30 else np.nan
            dev = (E.year >= 2019).to_numpy() & (E.year <= 2025).to_numpy() & np.isfinite(R) & y.notna().to_numpy()
            dd = pd.Series(R[dev]); r["net Sharpe 2019–25"] = dd.mean() / dd.std() * np.sqrt(252) if dd.std() > 0 else np.nan
            r["trades 2019–25"] = int((trade & dev).sum()); r["net R/trade"] = float(R[dev & trade].mean()) if (dev & trade).any() else np.nan
            res[nm] = r
        tab = pd.DataFrame(res).T
        lines += [f"### horizon {h}\n", tab.to_markdown(floatfmt=".3f") + "\n"]
        P, M, C = res["PRICE"], res["MACRO"], res["COMBINED"]
        better = sum(C[f"IC {lab}"] > P[f"IC {lab}"] for lab, _, _ in PERIODS[1:4])
        gates[h] = bool(M["net Sharpe 2019–25"] > 0 and M["net Sharpe 2019–25"] > res["MACRO shuffled"]["net Sharpe 2019–25"]
                        and M["net Sharpe 2019–25"] > res["MACRO delayed +1d"]["net Sharpe 2019–25"] and better >= 2
                        and C["net Sharpe 2019–25"] > P["net Sharpe 2019–25"])
        lines.append(f"M3 gate {h}: {'PASS' if gates[h] else 'FAIL'} (COMBINED IC > PRICE IC in {better}/3 periods)\n")
    return lines, gates


def main():
    E = build()
    L.append("# T02-MACRO — M1 to M4 results\n")
    L.append(f"Spec research_v3/experiments/registered/T02-MACRO.md (sha 3c225c80…), M0 accepted. Script sha256 "
             f"{hashlib.sha256(open(__file__, 'rb').read()).hexdigest()[:16]}. Events (Treasury days with a gold decision bar): {len(E)}, "
             f"{E.dec.min().date()} → {E.dec.max().date()}. Outcome = gold move ÷ D1 ATR from the decision bar (08:00 NY the day after "
             "the yield date); event trade |z| ≥ 1, 1 ATR risk unit, costs + swap.\n")
    L.append("## M1 — real-yield shock (primary)\n")
    l1, g1 = signal_block(E, "M1 real 10Y", "z_real10", -1); L.extend(l1)
    L.append("## M2 — decomposition (each alone, same tests; reported, not the primary gate)\n")
    g2 = {}
    for nm, col, sg in (("nominal 10Y", "z_nom10", -1), ("breakeven 10Y", "z_be10", +1), ("2Y nominal (policy proxy)", "z_nom2", -1),
                        ("real 10Y ⟂ breakeven", "z_resid", -1)):
        l, g = signal_block(E, nm, col, sg); L.extend(l); g2[nm] = g
    l3, g3 = m3(E); L.extend(l3)
    L.append("## Verdict (registered gates)\n")
    L.append("M1 per horizon: " + ", ".join(f"{h} {'PASS' if v else 'FAIL'}" for h, v in g1.items()) + "\n")
    L.append("M2 (information under the same rules): " + "; ".join(f"{k}: " + ", ".join(h for h, v in g.items() if v) if any(g.values()) else f"{k}: none" for k, g in g2.items()) + "\n")
    L.append("M3 per horizon: " + ", ".join(f"{h} {'PASS' if v else 'FAIL'}" for h, v in g3.items()) + "\n")
    cont = any(g1.values()) or any(g3.values())
    L.append(f"**Track 02 → {'continue to the portfolio gate (G3)' if cont else 'CLOSED: real-yield shocks add no tradable information to gold at these horizons'}**\n")
    out = ROOT / "tracks/macro_intelligence/M1_M4_RESULTS.md"
    out.write_text("\n".join(L), encoding="utf-8")
    E.to_parquet(ROOT / "tracks/macro_intelligence/m1m4_events.parquet")
    print("\n".join(L))


main()
