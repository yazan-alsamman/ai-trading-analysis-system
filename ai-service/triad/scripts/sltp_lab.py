"""SLTP-LAB (docs/SLTP_LAB.md): a model picks SL/TP per signal from a 35-pair structure menu.
usage: python scripts/sltp_lab.py [--stage labels|model|report|all]. Writes reports/sltp_lab.md."""
import argparse
import sys

import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor
from sklearn.tree import DecisionTreeClassifier, export_text

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config  # noqa: E402
from tsr.backtest import simulate  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW as COST  # noqa: E402
from tsr.engine.features import add_range_arrays, context_features  # noqa: E402
from tsr.features import LEVEL_COLS, context_arrays, next_news_utc  # noqa: E402
from tsr.intra5 import CTX  # noqa: E402
from tsr.levels import build_levels, day_end_utc  # noqa: E402
from tsr.pipeline import PARAMS  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument("--stage", default="all"); a_ = ap.parse_args()
P = config.DATA / "processed"
SLK = ["A06", "A10", "A15", "SW15_1", "SW15_2", "SWH1_1", "LVL"]
TPK = ["NONE", "R1.5", "R2", "R3", "NXT"]
PAIRS = [(s, t) for s in SLK for t in TPK]
DEF = ("A10", "R2"); MARGIN = 0.05; BUF = 0.1
STRUCT = ["sw15_b1", "sw15_b2", "swh1_b1", "lvl_b1", "sw15_a1", "swh1_a1", "lvl_a1", "dayext_b", "dayext_a"]
CANDF = ["sl_kind", "tp_kind", "sl_atr", "tp_atr", "rr"]
FEAT = CTX + STRUCT + CANDF
DESIGN = (pd.Period("2019-04", "M"), pd.Period("2024-12", "M")); TEST = (pd.Period("2025-01", "M"), pd.Period("2026-11", "M"))


def swings(bars, rule):
    """Confirmed 2-bar fractal swings: (confirm time ns, price) for lows and highs."""
    g = bars.resample(rule, label="left", closed="left").agg({"high": "max", "low": "min"}).dropna()
    H, L, t = g.high.to_numpy(), g.low.to_numpy(), g.index
    step = pd.Timedelta(rule)
    out = {}
    for name, x, cmp in (("low", L, np.less_equal), ("high", H, np.greater_equal)):
        j = np.arange(2, len(x) - 2)
        ok = cmp(x[j], x[j - 1]) & cmp(x[j], x[j - 2]) & cmp(x[j], x[j + 1]) & cmp(x[j], x[j + 2])
        j = j[ok]
        conf = (t[j] + 3 * step).as_unit("ns").asi8          # known once bar j+2 has closed
        out[name] = (conf, x[j])
    return out


def nth_beyond(conf, px, T, ref, side_sign, n, maxage):
    """n-th most recent swing (known by T, younger than maxage) strictly beyond ref on side_sign (−1 below, +1 above)."""
    k = np.searchsorted(conf, T, "right") - 1; found = 0
    while k >= 0 and T - conf[k] <= maxage:
        if (px[k] - ref) * side_sign > 0:
            found += 1
            if found == n:
                return px[k]
        k -= 1
    return np.nan


def struct_table(bars, a, A, i, side):
    c = a["close"][i]; T = (bars.index[i] + pd.Timedelta(minutes=1)).as_unit("ns").asi8
    s15, sh1 = swings(bars, "15min"), swings(bars, "1h")
    age = pd.Timedelta(days=5).value
    lvl = np.column_stack([a[col][i] for col in LEVEL_COLS] + [a["day_high"][i], a["day_low"][i]])
    out = {k: np.full(len(i), np.nan) for k in STRUCT}
    for r in range(len(i)):
        s, ref, at, t = side[r], c[r], A[i[r]], T[r]
        beh, ahe = ("low", "high") if s > 0 else ("high", "low")
        bs, as_ = -s, s                                         # behind = opposite of trade direction
        v = {"sw15_b1": nth_beyond(*s15[beh], t, ref, bs, 1, age), "sw15_b2": nth_beyond(*s15[beh], t, ref, bs, 2, age),
             "swh1_b1": nth_beyond(*sh1[beh], t, ref, bs, 1, age), "sw15_a1": nth_beyond(*s15[ahe], t, ref, as_, 1, age),
             "swh1_a1": nth_beyond(*sh1[ahe], t, ref, as_, 1, age)}
        d = (lvl[r, :10] - ref) * s
        v["lvl_b1"] = ref - s * np.min(np.where(d < -0.05 * at, -d, np.inf))
        v["lvl_a1"] = ref + s * np.min(np.where(d > 0.05 * at, d, np.inf))
        ext_b, ext_a = (lvl[r, 11], lvl[r, 10]) if s > 0 else (lvl[r, 10], lvl[r, 11])
        v["dayext_b"], v["dayext_a"] = ext_b, ext_a
        for k in STRUCT:
            out[k][r] = abs(v[k] - ref) / at if np.isfinite(v[k]) else 9.0   # distance in H1 ATR, 9 = none
        if r % 5000 == 0:
            print("struct", r, len(i), flush=True)
    return pd.DataFrame(out)


def build_labels(D, name, i, side, extra):
    bars, idx = D["bars"], D["idx"]
    lv = build_levels(bars, 25.0); a = add_range_arrays(context_arrays(bars, lv), bars); A = a["atr_h1"]
    F = context_features(a, i, side)[CTX].reset_index(drop=True)
    S = struct_table(bars, a, A, i, side)
    base = pd.concat([pd.DataFrame({"i": i, "side": side}), extra.reset_index(drop=True), F, S], axis=1)
    at = A[i]; cal = cal_mod.load_all()
    fe = day_end_utc(D["day"][i]); nxt = next_news_utc(cal, idx[i] + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
    fe = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
    sl = {"A06": 0.6 * at, "A10": 1.0 * at, "A15": 1.5 * at}
    for k, col in (("SW15_1", "sw15_b1"), ("SW15_2", "sw15_b2"), ("SWH1_1", "swh1_b1"), ("LVL", "lvl_b1")):
        dist = (S[col].to_numpy() + BUF) * at
        sl[k] = np.where((S[col].to_numpy() < 9) & (dist >= 0.3 * at) & (dist <= 3 * at), dist, np.nan)
    nxt_ahead = np.minimum(S.lvl_a1.to_numpy(), S.swh1_a1.to_numpy())
    rows = []
    for sk in SLK:
        for tk in TPK:
            d = sl[sk]
            if tk == "NONE":
                tpr = np.full(len(i), np.nan); tpa = np.full(len(i), 10.0)
            elif tk == "NXT":
                tpr = np.where(nxt_ahead < 9, (nxt_ahead - 0.05) * at / d, np.nan)
                tpr = np.where(tpr >= 0.5, tpr, np.nan); tpa = tpr * d / at
            else:
                tpr = np.full(len(i), float(tk[1:])); tpa = tpr * d / at
            valid = np.isfinite(d) & ((tk == "NONE") | np.isfinite(tpr))
            vi = np.flatnonzero(valid)
            sim = simulate(bars, pd.DataFrame({"ts": idx[i[vi]], "side": side[vi], "entry_type": "market", "sl_dist": d[vi],
                                               "tp_r": tpr[vi], "force_exit_ts": fe[vi]}), COST)
            r = pd.DataFrame({"sig": vi, "sl_kind": SLK.index(sk), "tp_kind": TPK.index(tk), "sl_atr": d[vi] / at[vi],
                              "tp_atr": tpa[vi], "rr": np.where(tk == "NONE", 10.0, tpr[vi]), "r": sim.r.to_numpy(),
                              "x_time": sim.exit_time.to_numpy()})
            rows.append(r[np.isfinite(r.r)])
        print(name, "labels", sk, flush=True)
    L = pd.concat(rows, ignore_index=True)
    base.to_parquet(P / f"sltp_lab_{name}_sig.parquet"); L.to_parquet(P / f"sltp_lab_{name}_lab.parquet")


def stage_labels():
    D = load()
    bk = pd.read_parquet(P / "intra5_cd_tp2_book.parquet")
    i = bk.i.to_numpy(); s = bk.side.to_numpy()
    ex = pd.DataFrame({"entry_time": bk.entry_time.to_numpy(), "r_book": bk.r_tp2.to_numpy()})
    build_labels(D, "trend", i, s, ex)
    build_labels(D, "flip", i, -s, ex.assign(r_book=np.nan))
    sw = pd.concat([pd.read_parquet(P / "intra_fx_armf_books.parquet"), pd.read_parquet(P / "intra_fx_step3_books.parquet")])
    sw = sw[sw.book.str.startswith("ARM F")].drop_duplicates(["i", "side"]).sort_values("i")
    build_labels(D, "swarm", sw.i.to_numpy(), sw.side.to_numpy(),
                 pd.DataFrame({"entry_time": sw.entry_time.to_numpy(), "r_book": sw.r.to_numpy()}))


def merged(name):
    S = pd.read_parquet(P / f"sltp_lab_{name}_sig.parquet"); L = pd.read_parquet(P / f"sltp_lab_{name}_lab.parquet")
    S["sig"] = np.arange(len(S)); S["m"] = pd.DatetimeIndex(S.entry_time).tz_convert(None).to_period("M")
    S["d"] = pd.DatetimeIndex(S.entry_time).tz_convert("America/New_York").date
    X = L.merge(S, on="sig")
    return S, X


def stage_model():
    out = {}
    T_S, T = merged("trend"); sets = {n: merged(n)[1] for n in ("trend", "flip", "swarm")}
    for n in sets:
        sets[n]["pred"] = np.nan
    months = pd.period_range(DESIGN[0], TEST[1], freq="M")
    xt = pd.DatetimeIndex(T.x_time)
    for M in months:
        ms = M.start_time.tz_localize("UTC")
        tr = ((T.m >= M - 24) & (T.m < M) & (xt < ms)).to_numpy()
        if tr.sum() < 20000:
            continue
        ps = {n: [] for n in sets}
        for seed in (0, 1, 2):
            mdl = LGBMRegressor(**PARAMS, random_state=seed).fit(T.loc[tr, FEAT], T.loc[tr, "r"].clip(-1.2, 6.0))
            for n, X in sets.items():
                te = (X.m == M).to_numpy()
                if te.any():
                    ps[n].append((te, mdl.predict(X.loc[te, FEAT])))
        for n, X in sets.items():
            if ps[n]:
                te = ps[n][0][0]; X.loc[te, "pred"] = np.mean([p for _, p in ps[n]], axis=0)
        print("model", M, int(tr.sum()), flush=True)
    for n, X in sets.items():
        X[["sig", "sl_kind", "tp_kind", "pred"]].to_parquet(P / f"sltp_lab_{n}_pred.parquet")


# ---------------------------------------------------------------- report
def daily_stats(S, r):
    d = pd.Series(r, index=S.d.to_numpy()).groupby(level=0).sum()
    eq = d.cumsum(); dd = (eq - eq.cummax()).min()
    return dict(n=int(np.isfinite(r).sum()), R=float(np.nanmean(r)), tot=float(np.nansum(r)),
                sharpe=float(d.mean() / d.std() * np.sqrt(252)) if d.std() > 0 else np.nan, maxDD=float(dd))


def paired_t(S, r1, r0):
    d = pd.Series(r1 - r0, index=S.d.to_numpy()).groupby(level=0).sum()
    return float(d.mean() / d.std() * np.sqrt(len(d))) if d.std() > 0 else np.nan


def choose(X, S):
    """MODEL choice per signal: best predicted pair, default unless it beats default by MARGIN. Returns pair index arrays."""
    X = X[np.isfinite(X.pred)]
    di, dt = SLK.index(DEF[0]), TPK.index(DEF[1])
    dflt = X[(X.sl_kind == di) & (X.tp_kind == dt)].set_index("sig")
    best = X.sort_values("pred", ascending=False).drop_duplicates("sig").set_index("sig")
    j = best.index.intersection(dflt.index)
    use_best = best.loc[j, "pred"] >= dflt.loc[j, "pred"] + MARGIN
    ch = pd.DataFrame({"sl_kind": np.where(use_best, best.loc[j, "sl_kind"], di),
                       "tp_kind": np.where(use_best, best.loc[j, "tp_kind"], dt)}, index=j)
    return ch


def lookup(X, S, ch):
    """R of the chosen pair per signal (NaN → default)."""
    key = X.set_index(["sig", "sl_kind", "tp_kind"]).r
    di, dt = SLK.index(DEF[0]), TPK.index(DEF[1])
    r = np.full(len(S), np.nan)
    idx = pd.MultiIndex.from_arrays([ch.index.to_numpy(), ch.sl_kind.to_numpy(), ch.tp_kind.to_numpy()])
    v = key.reindex(idx).to_numpy(); r[ch.index.to_numpy()] = v
    dv = key.reindex(pd.MultiIndex.from_arrays([S.sig.to_numpy(), np.full(len(S), di), np.full(len(S), dt)])).to_numpy()
    return np.where(np.isfinite(r), r, dv), dv


def stage_report():
    lines = ["# SLTP-LAB — results", "", "Pre-registration: docs/SLTP_LAB.md. R = net R per planned risk (= $ at fixed $ risk).", ""]
    res = {}
    for name in ("trend", "flip", "swarm"):
        S, X = merged(name)
        pr = pd.read_parquet(P / f"sltp_lab_{name}_pred.parquet"); X = X.merge(pr, on=["sig", "sl_kind", "tp_kind"])
        res[name] = (S, X)
    S, X = res["trend"]
    # validation: default pair reproduces the book
    _, dv = lookup(X, S, pd.DataFrame(columns=["sl_kind", "tp_kind"]))
    ok = np.isfinite(dv) & np.isfinite(S.r_book)
    lines += [f"Check: default A10/R2 vs TREND book r_tp2: corr {np.corrcoef(dv[ok], S.r_book[ok])[0, 1]:.4f}, "
              f"mean |diff| {np.abs(dv[ok] - S.r_book[ok]).mean():.4f}R on {ok.sum()} trades.", ""]
    # best fixed (design period 2017-04 → 2024-12, fallback to default when invalid)
    dsg = S.m <= DESIGN[1]
    bf = {}
    for si, tk in [(SLK.index(s), TPK.index(t)) for s, t in PAIRS]:
        ch = pd.DataFrame({"sl_kind": si, "tp_kind": tk}, index=S.sig[dsg].to_numpy())
        r, _ = lookup(X, S, ch); bf[(si, tk)] = np.nanmean(r[dsg.to_numpy()])
    BF = max(bf, key=bf.get)
    lines += [f"BEST-FIXED (chosen on 2017-04 → 2024-12): {SLK[BF[0]]}/{TPK[BF[1]]} ({bf[BF]:+.3f}R in-sample). "
              f"Top 5 fixed: " + ", ".join(f"{SLK[k[0]]}/{TPK[k[1]]} {v:+.3f}" for k, v in sorted(bf.items(), key=lambda z: -z[1])[:5]), ""]
    # rules: depth-3 tree on design-window model choices
    ch_all = choose(X, S)
    Sd = S.set_index("sig")
    dsel = ch_all.index[(Sd.loc[ch_all.index, "m"] >= DESIGN[0]) & (Sd.loc[ch_all.index, "m"] <= DESIGN[1])]
    lab = ch_all.loc[dsel, "sl_kind"] * 10 + ch_all.loc[dsel, "tp_kind"]
    tree = DecisionTreeClassifier(max_depth=3, min_samples_leaf=200, random_state=0).fit(Sd.loc[dsel, CTX + STRUCT], lab)
    rules_txt = export_text(tree, feature_names=CTX + STRUCT, class_names=[f"{SLK[c // 10]}/{TPK[c % 10]}" for c in tree.classes_])
    verdict = {}
    for wname, (w0, w1) in (("DESIGN 2019-04→2024-12", DESIGN), ("TEST 2025-01→2026-11", TEST)):
        lines += [f"## TREND signals — {wname}", ""]
        w = ((S.m >= w0) & (S.m <= w1)).to_numpy()
        Sw = S[w]; sigs = Sw.sig.to_numpy()
        ch = ch_all.loc[ch_all.index.intersection(sigs)]
        r_m, r_d = lookup(X, S, ch); r_m, r_d = r_m[w], r_d[w]
        r_bf, _ = lookup(X, S, pd.DataFrame({"sl_kind": BF[0], "tp_kind": BF[1]}, index=sigs)); r_bf = r_bf[w]
        rch = tree.predict(Sw[CTX + STRUCT]); r_ru, _ = lookup(X, S, pd.DataFrame({"sl_kind": rch // 10, "tp_kind": rch % 10}, index=sigs)); r_ru = r_ru[w]
        r_or = X[X.sig.isin(sigs)].groupby("sig").r.max().reindex(sigs).to_numpy()
        # random valid pair, 200 draws
        Xw = X[X.sig.isin(sigs)][["sig", "r"]].reset_index(drop=True)
        rng = np.random.default_rng(0); g = Xw.groupby("sig").indices; keys = list(g)
        rand = []
        for _ in range(200):
            pick = np.array([g[k][rng.integers(len(g[k]))] for k in keys]); rand.append(Xw.r.to_numpy()[pick].mean())
        rq95 = float(np.quantile(rand, 0.95)); rmean = float(np.mean(rand))
        tab = {"DEFAULT A10/R2": r_d, f"BEST-FIXED {SLK[BF[0]]}/{TPK[BF[1]]}": r_bf, "MODEL": r_m, "RULES (depth-3 tree)": r_ru, "ORACLE (hindsight)": r_or}
        T_ = pd.DataFrame({k: daily_stats(Sw, v) for k, v in tab.items()}).T
        lines += [T_.to_markdown(floatfmt=".3f"), "", f"RANDOM valid pair: mean {rmean:+.3f}R, q95 {rq95:+.3f}R (200 draws).",
                  f"MODEL − DEFAULT daily paired t = {paired_t(Sw, r_m, r_d):.2f}; RULES − DEFAULT t = {paired_t(Sw, r_ru, r_d):.2f}."]
        yrs = pd.DatetimeIndex(Sw.entry_time).year
        byy = {y: (np.nanmean(r_m[yrs == y]) - np.nanmean(r_d[yrs == y])) for y in sorted(set(yrs))}
        lines += ["MODEL − DEFAULT mean R by year: " + ", ".join(f"{y} {v:+.3f}" for y, v in byy.items()), ""]
        cc = ch.value_counts().rename("n").reset_index()
        cc["pair"] = [f"{SLK[s]}/{TPK[t]}" for s, t in zip(cc.sl_kind, cc.tp_kind)]
        cc["share"] = cc.n / len(sigs)
        rr = pd.Series(r_m, index=sigs); rd = pd.Series(r_d, index=sigs)
        cc["R_model"] = [rr[ch[(ch.sl_kind == s) & (ch.tp_kind == t)].index].mean() for s, t in zip(cc.sl_kind, cc.tp_kind)]
        cc["R_default_same_trades"] = [rd[ch[(ch.sl_kind == s) & (ch.tp_kind == t)].index].mean() for s, t in zip(cc.sl_kind, cc.tp_kind)]
        lines += ["Choices:", "", cc[["pair", "n", "share", "R_model", "R_default_same_trades"]].head(12).to_markdown(index=False, floatfmt=".3f"), ""]
        mR, dR, bR = np.nanmean(r_m), np.nanmean(r_d), np.nanmean(r_bf)
        verdict[wname] = dict(beats=(mR > dR) and (mR > bR) and (mR > rq95), t=paired_t(Sw, r_m, r_d),
                              sh=T_.loc["MODEL", "sharpe"] > T_.loc["DEFAULT A10/R2", "sharpe"], years=all(v > 0 for v in byy.values()),
                              rules=(np.nanmean(r_ru) > dR) and (np.nanmean(r_ru) > bR))
    # FLIP placebo + SWARM transfer (test window only, model trained on TREND)
    for name, title in (("flip", "FLIP placebo (opposite side, same times)"), ("swarm", "SWARM transfer (arm F picks)")):
        S2, X2 = res[name]
        w = ((S2.m >= (DESIGN[0] if name == "flip" else TEST[0])) & (S2.m <= TEST[1])).to_numpy()
        ch = choose(X2, S2); r_m, r_d = lookup(X2, S2, ch)
        tab = {"DEFAULT A10/R2": r_d[w], "MODEL": r_m[w]}
        if name == "swarm":
            tab["SWARM book ($15, no TP)"] = S2.r_book.to_numpy()[w]
        T_ = pd.DataFrame({k: daily_stats(S2[w], v) for k, v in tab.items()}).T
        lines += [f"## {title}", "", T_.to_markdown(floatfmt=".3f"), f"MODEL − DEFAULT t = {paired_t(S2[w], r_m[w], r_d[w]):.2f}", ""]
    lines += ["## Distilled rules (depth-3 tree, design window choices)", "", "```", rules_txt, "```", ""]
    vd, vt = verdict["DESIGN 2019-04→2024-12"], verdict["TEST 2025-01→2026-11"]
    if vd["beats"] and vt["beats"] and vt["t"] >= 2 and vt["sh"] and vt["years"]:
        v = "PASS"
    elif vd["beats"] and vt["beats"] and vt["years"]:
        v = "PROBATION"
    else:
        v = "FAIL"
    lines += ["## Verdict", "", f"design: {vd}", f"test: {vt}", "", f"**SLTP-LAB {v}**"]
    (config.ROOT / "reports" / "sltp_lab.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if a_.stage in ("labels", "all"):
    stage_labels()
if a_.stage in ("model", "all"):
    stage_model()
if a_.stage in ("report", "all"):
    stage_report()
