"""ORACLE-SKIP + oracle diagnostics (docs/ORACLE_SKIP.md). usage: python scripts/oracle_skip.py. Writes reports/oracle_skip.md."""
import sys

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier, LGBMRegressor
from numba import njit

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402
from tsr import config  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW as COST  # noqa: E402
from tsr.engine.features import add_range_arrays, context_features  # noqa: E402
from tsr.features import context_arrays  # noqa: E402
from tsr.intra5 import CTX  # noqa: E402
from tsr.levels import build_levels  # noqa: E402
from tsr.pipeline import PARAMS  # noqa: E402

P = config.DATA / "processed"
ACTS = ["KEEP", "BE", "TRAIL_SW15", "TIGHT05", "CLOSE"]
SETS = {"TREND": "trend_A10R2", "LEVELS": "levels_A15N", "SWARM": "swarm_F15N"}
TRAIN = ["trend_A10R2", "trend_A15N"]
FEAT = CTX + ["init_sl_atr", "has_tp"]
COMM = 2 * COST.commission_per_unit_side
HS = [1, 5, 15, 30, 60, 240]
SKIP_Q = {"10%": 0.90, "20%": 0.80, "30%": 0.70}


@njit(cache=True)
def values_at(o, h, l, spr, s, c0, fill, sl, tp, force_i, close_now, slip_mkt, slip_stop):
    """Exit price of each row when the trade is continued from c0 with sl/tp and force-closed at force_i (open)."""
    m = len(s); out = np.empty(m)
    for k in range(m):
        if close_now[k]:
            out[k] = o[c0[k]] - slip_mkt if s[k] > 0 else o[c0[k]] + spr[c0[k]] + slip_mkt
            continue
        has_tp = not np.isnan(tp[k]); x = np.nan
        for i in range(c0[k], len(o)):
            if i >= force_i[k]:
                x = o[i] - slip_mkt if s[k] > 0 else o[i] + spr[i] + slip_mkt
                break
            if s[k] > 0:
                adv = l[i]; fav = h[i]; op = o[i]
            else:
                adv = h[i] + spr[i]; fav = l[i] + spr[i]; op = o[i] + spr[i]
            if s[k] * (op - sl[k]) <= 0:
                x = op - s[k] * slip_stop; break
            if has_tp and s[k] * (op - tp[k]) >= 0:
                x = tp[k]; break
            if s[k] * (adv - sl[k]) <= 0:
                x = sl[k] - s[k] * slip_stop; break
            if has_tp and s[k] * (fav - tp[k]) >= 0:
                x = tp[k]; break
        out[k] = x
    return out


def load_set(n):
    T = pd.read_parquet(P / f"sltp_trail_{n}_trades.parquet"); X = pd.read_parquet(P / f"sltp_trail_{n}_cp.parquet")
    T["year"] = pd.DatetimeIndex(T.entry_time).year
    return T, X


def oracle_best(X):
    Z = X[X.act > 0]
    b = Z.sort_values("gain", ascending=False).drop_duplicates("tr")
    return b[b.gain > 0]


def fast_fail(T, X):
    mins = T.exit_idx.to_numpy() - T.entry_idx.to_numpy()
    a = (T.reason.to_numpy() == "sl") & (mins <= 60)
    b = oracle_best(X); bb = b[(b.act == 4) & (b.k <= 1)]
    y = a.copy(); y[bb.tr.to_numpy()] = True
    return y.astype(int)


def main():
    D = load(); bars = D["bars"]
    lv = build_levels(bars, 25.0); a = add_range_arrays(context_arrays(bars, lv), bars); A = a["atr_h1"]
    spr = COST.effective_spread(bars["spread"])
    data = {}
    for n in set(TRAIN) | set(SETS.values()):
        T, X = load_set(n)
        F = context_features(a, T.i.to_numpy(), T.side.to_numpy())[CTX].reset_index(drop=True)
        T = pd.concat([T, F], axis=1)
        T["init_sl_atr"] = X.groupby("tr").init_sl_atr.first().reindex(range(len(T))).to_numpy()
        T["init_sl_atr"] = T.init_sl_atr.fillna(pd.Series(T.risk.to_numpy() / A[T.i.to_numpy()]))
        T["has_tp"] = float(np.isfinite(T.tp0).any())
        T["ff"] = fast_fail(T, X)
        data[n] = (T, X)
    L = ["# ORACLE-SKIP + oracle diagnostics — results", "", "Pre-registration: docs/ORACLE_SKIP.md.", ""]

    # ---------------- idea 1: walk-forward models
    TR = pd.concat([data[n][0] for n in TRAIN], ignore_index=True)
    for n in data:
        data[n][0]["p_ff"] = np.nan; data[n][0]["p_r"] = np.nan
    thr = {}
    for Y in range(2019, 2027):
        ys = pd.Timestamp(f"{Y}-01-01", tz="UTC")
        tr = np.asarray((pd.DatetimeIndex(TR.entry_time) >= ys - pd.DateOffset(months=36)) & (pd.DatetimeIndex(TR.exit_time) < ys))
        pf = {n: [] for n in data}; pr = {n: [] for n in data}
        for seed in (0, 1, 2):
            mc = LGBMClassifier(**PARAMS, random_state=seed).fit(TR.loc[tr, FEAT], TR.loc[tr, "ff"])
            mr = LGBMRegressor(**PARAMS, random_state=seed).fit(TR.loc[tr, FEAT], TR.loc[tr, "r"].clip(-1.2, 4.0))
            for n, (T, _) in data.items():
                te = (T.year == Y).to_numpy()
                if te.any():
                    pf[n].append(mc.predict_proba(T.loc[te, FEAT])[:, 1]); pr[n].append(mr.predict(T.loc[te, FEAT]))
        for n, (T, _) in data.items():
            te = (T.year == Y).to_numpy()
            if te.any():
                T.loc[te, "p_ff"] = np.mean(pf[n], axis=0); T.loc[te, "p_r"] = np.mean(pr[n], axis=0)
        print("year", Y, int(tr.sum()), flush=True)
    Tt = data["trend_A10R2"][0]
    for Y in range(2020, 2027):                       # thresholds from the previous year's OOS TREND scores
        prev = Tt[Tt.year == Y - 1]
        thr[Y] = {q: (prev.p_ff.quantile(v), prev.p_r.quantile(1 - v)) for q, v in SKIP_Q.items()}

    def kept_masks(T, q):
        ff = np.zeros(len(T), bool); rr = np.zeros(len(T), bool)
        for Y, d in thr.items():
            s = (T.year == Y).to_numpy()
            ff[s] = T.p_ff.to_numpy()[s] > d[q][0]; rr[s] = T.p_r.to_numpy()[s] < d[q][1]
        return ff, rr

    def dstat(T, r, w):
        d = pd.Series(r * w, index=pd.DatetimeIndex(T.entry_time).tz_convert("America/New_York").date).groupby(level=0).sum()
        eq = d.cumsum()
        return d, dict(tot=float(d.sum()), sharpe=float(d.mean() / d.std() * np.sqrt(252)), maxDD=float((eq - eq.cummax()).min()))

    from sklearn.metrics import roc_auc_score
    L += ["## Idea 1 — ORACLE-SKIP (skip signals likely to fail fast)", ""]
    verdict = {}
    for brain, n in SETS.items():
        T, _ = data[n]; w = T.w.to_numpy(); r = T.r.to_numpy()
        for wname, sel in (("DESIGN 2020–24", (T.year >= 2020) & (T.year <= 2024)), ("TEST 2025–26", T.year >= 2025)):
            sel = sel.to_numpy()
            if not sel.any() or (brain == "SWARM" and wname.startswith("DESIGN")):
                continue
            Ts = T[sel]
            auc = roc_auc_score(Ts.ff, Ts.p_ff) if Ts.ff.nunique() > 1 else np.nan
            rows = []; base_d, base = dstat(Ts, r[sel], w[sel])
            rows.append(dict(book="KEEP all", n=int(sel.sum()), **base))
            res = {}
            for q in SKIP_Q:
                ff, rr = kept_masks(T, q)
                for lab, sk in (("ORACLE-SKIP", ff), ("R-SKIP", rr)):
                    k = ~sk[sel]
                    d, st = dstat(Ts[k], r[sel][k], w[sel][k])
                    diff = (d.reindex(base_d.index, fill_value=0) - base_d)
                    t = diff.mean() / diff.std() * np.sqrt(len(diff)) if diff.std() > 0 else 0.0
                    yrs = pd.DatetimeIndex(Ts.entry_time).year.to_numpy()
                    gy = {y: float(-(r[sel] * w[sel])[(~k) & (yrs == y)].sum()) for y in sorted(set(yrs))}
                    rows.append(dict(book=f"{lab} {q}", n=int(k.sum()), **st, t_vs_all=t,
                                     skipped_R=float(np.average(r[sel][~k], weights=w[sel][~k])) if (~k).any() else np.nan,
                                     gain_by_year=", ".join(f"{y} {v:+.1f}" for y, v in gy.items())))
                    res[(lab, q)] = (st["tot"], t, gy, int((~k).sum()))
            rng = np.random.default_rng(0); nsk = res[("ORACLE-SKIP", "20%")][3]
            rnd = []
            for _ in range(200):
                k = np.ones(sel.sum(), bool); k[rng.choice(sel.sum(), nsk, replace=False)] = False
                rnd.append(float((r[sel] * w[sel])[k].sum()))
            q95 = float(np.quantile(rnd, 0.95))
            L += [f"### {brain} — {wname}", "", f"FAST_FAIL rate {Ts.ff.mean():.1%}; AUC of p_ff {auc:.3f}; KEEP R of fast-fail trades "
                  f"{np.average(r[sel][Ts.ff.to_numpy() == 1], weights=w[sel][Ts.ff.to_numpy() == 1]):+.3f} vs others "
                  f"{np.average(r[sel][Ts.ff.to_numpy() == 0], weights=w[sel][Ts.ff.to_numpy() == 0]):+.3f}.", "",
                  pd.DataFrame(rows).to_markdown(index=False, floatfmt=".3f"), "",
                  f"RANDOM-SKIP ({nsk} trades) total q95 {q95:.1f}R (KEEP all {base['tot']:.1f}R).", ""]
            o = res[("ORACLE-SKIP", "20%")]; rs = res[("R-SKIP", "20%")]
            verdict[(brain, wname)] = dict(tot=o[0], keep=base["tot"], q95=q95, t=o[1], years=all(v > 0 for v in o[2].values()),
                                           rskip=rs[0])

    L += ["### Verdict (20% skip)", ""]
    for brain in SETS:
        vt = verdict.get((brain, "TEST 2025–26")); vd = verdict.get((brain, "DESIGN 2020–24"))
        okd = brain == "SWARM" or (vd and vd["tot"] > vd["keep"])
        core = vt and okd and vt["tot"] > vt["keep"] and vt["tot"] > vt["q95"] and vt["years"]
        v = "PASS" if core and vt["t"] >= 2 else ("PROBATION" if core else "FAIL")
        if v != "FAIL" and vt["tot"] < vt["rskip"]:
            v += " — but R-SKIP is better: the oracle label adds nothing"
        L += [f"- **{brain}: {v}** — test {vt}; design {vd}"]
    L += [""]

    # ---------------- idea 2: horizon curve
    L += ["## Idea 2 — horizon curve (oracle that sees only h minutes ahead)", ""]
    o_, h_, l_ = D["o"], D["h"], D["l"]
    hrows = []
    for brain, n in list(SETS.items()) + [("TREND design", "trend_A10R2")]:
        T, X = data[n]
        yrs = T.year.to_numpy()
        sel_tr = (yrs >= 2025) if brain != "TREND design" else ((yrs >= 2019) & (yrs <= 2024))
        Xs = X[sel_tr[X.tr.to_numpy()]].reset_index(drop=True)
        tr = Xs.tr.to_numpy(); s = T.side.to_numpy()[tr].astype(np.float64); fill = T.entry_px.to_numpy()[tr]
        risk = T.risk.to_numpy()[tr]; tp = T.tp0.to_numpy()[tr]; fi = T.force_i.to_numpy()[tr]; c0 = Xs.c.to_numpy().astype(np.int64)
        dec = c0 - 1; at = A[dec]; clb = np.where(s > 0, D["c"][dec], D["c"][dec] + spr[dec])
        nsl = np.where(Xs.act.to_numpy() == 4, np.nan, clb - s * Xs.new_sl_atr.to_numpy() * at)
        nsl = np.where(Xs.act.to_numpy() == 0, T.sl0.to_numpy()[tr], nsl)
        close = Xs.act.to_numpy() == 4
        w = T.w.to_numpy(); base = float((T.r * T.w)[sel_tr].sum() / w[sel_tr].sum())
        full = oracle_best(Xs); dfull = np.zeros(len(T)); dfull[full.tr.to_numpy()] = full.gain.to_numpy()
        gfull = float((dfull * w)[sel_tr].sum() / w[sel_tr].sum())
        row = {"brain": brain, "trades": int(sel_tr.sum()), "KEEP R": base}
        for H in HS:
            fh = np.minimum(fi, c0 + H).astype(np.int64)
            xp = values_at(o_, h_, l_, spr, s, c0, fill, np.where(close, 0.0, nsl), tp, fh, close, COST.slip_market, COST.slip_stop)
            Xs["v"] = (s * (xp - fill) - COMM) / risk
            kv = Xs[Xs.act == 0].set_index(["tr", "k"]).v
            Xs["vg"] = Xs.v - kv.reindex(pd.MultiIndex.from_arrays([Xs.tr, Xs.k])).to_numpy()
            Z = Xs[Xs.act > 0].sort_values("vg", ascending=False).drop_duplicates(["tr", "k"])
            Z = Z[Z.vg >= 0.05].sort_values(["tr", "k"]).drop_duplicates("tr")
            d = np.zeros(len(T)); d[Z.tr.to_numpy()] = Z.gain.to_numpy()
            g = float((d * w)[sel_tr].sum() / w[sel_tr].sum())
            row[f"h={H}m"] = f"{base + g:+.3f} ({g / gfull:.0%})"
        row["full oracle"] = f"{base + gfull:+.3f} (100%)"
        hrows.append(row); print("horizon", brain, flush=True)
    L += ["R per trade with the limited oracle (share of the full oracle's gain in brackets).", "",
          pd.DataFrame(hrows).to_markdown(index=False), ""]

    # ---------------- idea 3: decomposition
    L += ["## Idea 3 — where the full oracle's gain comes from (2025–26)", ""]
    for brain, n in SETS.items():
        T, X = data[n]
        b = oracle_best(X); b = b[(T.year.to_numpy()[b.tr.to_numpy()] >= 2025)].copy()
        b["gw"] = b.gain * T.w.to_numpy()[b.tr.to_numpy()]; tot = b.gw.sum()
        b["action"] = b.act.map(dict(enumerate(ACTS))); b["checkpoint"] = (b.k + 1) * 30
        b["exit_reason"] = T.reason.to_numpy()[b.tr.to_numpy()]
        b["keep_R"] = pd.cut(T.r.to_numpy()[b.tr.to_numpy()], [-9, -0.9, 0, 1, 99], labels=["lost full SL", "small loss", "small win", "win > 1R"])
        hr = pd.DatetimeIndex(T.entry_time.to_numpy()[b.tr.to_numpy()]).tz_convert("America/New_York").hour
        b["ny_hours"] = pd.cut(hr, [-1, 2, 7, 11, 16, 23], labels=["18–02 (Asia)", "03–07 (London)", "08–11 (NY open)", "12–16", "17–23"])
        L += [f"### {brain}: oracle edits {len(b)} of {int((T.year >= 2025).sum())} trades, gain {tot:.0f}R", ""]
        parts = []
        for col in ("action", "checkpoint", "exit_reason", "keep_R", "ny_hours"):
            g = b.groupby(col, observed=True).gw.agg(["count", "sum"]); g["share"] = g["sum"] / tot
            parts.append(g.rename_axis("bucket").reset_index().assign(by=col))
        Q = pd.concat(parts)[["by", "bucket", "count", "sum", "share"]]
        L += [Q.to_markdown(index=False, floatfmt=".2f"), ""]
    (config.REPORTS / "oracle_skip.md").write_text("\n".join(L), encoding="utf-8")
    print("done", flush=True)


main()
