"""SLTP-TRAIL (docs/SLTP_TRAIL.md): part 1 A15/NONE on every brain; part 2 ORACLE-TRAIL (learned one-time in-trade stop edit).
usage: python scripts/sltp_trail.py --stage labels|model|report|all. Writes reports/sltp_trail.md."""
import argparse
import sys

import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor
from numba import njit

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402
from sltp_lab_common import swings, nth_beyond  # noqa: E402
from tsr import calendar as cal_mod  # noqa: E402
from tsr import config  # noqa: E402
from tsr.backtest import simulate  # noqa: E402
from tsr.costs import GOLD_FXPRO_RAW as COST  # noqa: E402
from tsr.engine.features import add_range_arrays, context_features  # noqa: E402
from tsr.features import context_arrays, next_news_utc  # noqa: E402
from tsr.intra5 import CTX  # noqa: E402
from tsr.levels import build_levels, day_end_utc  # noqa: E402
from tsr.pipeline import PARAMS  # noqa: E402

ap = argparse.ArgumentParser(); ap.add_argument("--stage", default="all"); a_ = ap.parse_args()
P = config.DATA / "processed"
ACTS = ["KEEP", "BE", "TRAIL_SW15", "TIGHT05", "CLOSE"]
CP_STEP, N_CP, MARGIN = 30, 8, 0.05
STATE = ["open_r", "mfe_r", "mae_r", "mins_in", "mins_left", "cur_sl_atr", "sw15_atr", "init_sl_atr", "has_tp"]
FEAT = CTX + STATE + ["act", "new_sl_atr"]
COMM = 2 * COST.commission_per_unit_side


@njit(cache=True)
def path_stats(o, h, l, spr, s, ei, fill, c_end):
    mfe = 0.0; mae = 0.0
    for i in range(ei, c_end):
        if s > 0:
            fav = h[i]; adv = l[i]
        else:
            fav = l[i] + spr[i]; adv = h[i] + spr[i]
        if i > ei:
            mfe = max(mfe, s * (fav - fill))
        mae = min(mae, s * (adv - fill))
    return mfe, mae


@njit(cache=True)
def cont(o, h, l, spr, s, c0, fill, sl, tp, force_i, slip_mkt, slip_stop, close_now):
    """Continue a trade from bar c0 (not its entry bar) with stop sl / target tp; returns the exit price."""
    n = len(o)
    if close_now:
        return o[c0] - slip_mkt if s > 0 else o[c0] + spr[c0] + slip_mkt
    has_tp = not np.isnan(tp)
    for i in range(c0, n):
        if force_i >= 0 and i >= force_i:
            return o[i] - slip_mkt if s > 0 else o[i] + spr[i] + slip_mkt
        if s > 0:
            adv = l[i]; fav = h[i]; op = o[i]
        else:
            adv = h[i] + spr[i]; fav = l[i] + spr[i]; op = o[i] + spr[i]
        if s * (op - sl) <= 0:
            return op - s * slip_stop
        if has_tp and s * (op - tp) >= 0:
            return tp
        if s * (adv - sl) <= 0:
            return sl - s * slip_stop
        if has_tp and s * (fav - tp) >= 0:
            return tp
    return o[n - 1]


def base_trades(D, i, side, sl_dist, tp_r, w=None):
    bars, idx = D["bars"], D["idx"]; cal = cal_mod.load_all()
    fe = day_end_utc(D["day"][i]); nxt = next_news_utc(cal, idx[i] + pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=5)
    fe = fe.where(~np.asarray(nxt.notna() & (nxt < fe)), nxt)
    t = simulate(bars, pd.DataFrame({"ts": idx[i], "side": side, "entry_type": "market", "sl_dist": sl_dist, "tp_r": tp_r,
                                     "force_exit_ts": fe}), COST)
    t["i"] = i; t["force_i"] = idx.searchsorted(pd.DatetimeIndex(fe), side="left"); t["w"] = 1.0 if w is None else w
    return t[t.filled].reset_index(drop=True)


def levels_book(D):
    """v1.2 trades: walk-forward rebuild 2019–2025 (dev data) + the frozen 2026 lockbox trade list."""
    from tsr.data import load_bars
    from tsr.pipeline import apply_v12, build_trades, walk_forward
    b = load_bars("XAUUSD"); t, X = build_trades(b, cal_mod.load(), COST, 25.0, k=1.5)
    p, _ = walk_forward(t, X)
    d = apply_v12(t, p, p[(t.period == "OOS 2019-22").to_numpy() & np.isfinite(p)], b, COST)
    d = d[d.entry_time < "2026-01-01"][["entry_time", "side", "w"]]
    lb = pd.read_csv(config.REPORTS / "lockbox_v12_trades.csv")[["entry_time", "side", "w"]]
    V = pd.concat([d, lb]); V["entry_time"] = pd.to_datetime(V.entry_time, utc=True)
    e = D["idx"].as_unit("ns").searchsorted(pd.DatetimeIndex(V.entry_time).as_unit("ns"))
    V["i"] = e - 1
    return V.sort_values("entry_time").reset_index(drop=True)


def checkpoint_rows(D, a, A, T, tmpl, init_sl_atr, has_tp, s15):
    o, h, l, c, spr = D["o"], D["h"], D["l"], D["c"], COST.effective_spread(D["bars"]["spread"])
    rows = []
    for k in range(N_CP):
        cidx = T.entry_idx.to_numpy() + (k + 1) * CP_STEP                     # act at this bar's open
        live = cidx < T.exit_idx.to_numpy()
        live &= cidx < T.force_i.to_numpy()
        for r in np.flatnonzero(live):
            rows.append((r, k, cidx[r]))
    R = pd.DataFrame(rows, columns=["tr", "k", "c"])
    tr = R.tr.to_numpy(); cc = R.c.to_numpy(); dec = cc - 1
    s = T.side.to_numpy()[tr]; fill = T.entry_px.to_numpy()[tr]; risk = T.risk.to_numpy()[tr]
    sl0 = T.sl0.to_numpy()[tr]; tp0 = T.tp0.to_numpy()[tr]; fi = T.force_i.to_numpy()[tr]; ei = T.entry_idx.to_numpy()[tr]
    at = A[dec]
    F = context_features(a, dec, s)[CTX].reset_index(drop=True)
    st = np.zeros((len(R), 2))
    for j in range(len(R)):
        st[j] = path_stats(o, h, l, spr, s[j], ei[j], fill[j], cc[j])
    clb = np.where(s > 0, c[dec], c[dec] + spr[dec])
    Tns = (D["idx"][dec] + pd.Timedelta(minutes=1)).as_unit("ns").asi8; age = pd.Timedelta(days=5).value
    beh = np.array([nth_beyond(*s15["low" if s[j] > 0 else "high"], Tns[j], c[dec[j]], -s[j], 1, age) for j in range(len(R))])
    R = pd.concat([R, F], axis=1)
    R["open_r"] = s * (clb - fill) / risk; R["mfe_r"] = st[:, 0] / risk; R["mae_r"] = st[:, 1] / risk
    R["mins_in"] = cc - ei; R["mins_left"] = fi - cc; R["cur_sl_atr"] = s * (clb - sl0) / at
    R["sw15_atr"] = np.where(np.isfinite(beh), np.abs(clb - beh) / at, 9.0)
    R["init_sl_atr"] = init_sl_atr[tr]; R["has_tp"] = float(has_tp)
    # new stops per action
    new = {"KEEP": sl0, "BE": fill, "TRAIL_SW15": beh - s * 0.1 * at, "TIGHT05": clb - s * 0.5 * at, "CLOSE": sl0}
    out = []
    for ai, act in enumerate(ACTS):
        nsl = new[act]
        ok = np.isfinite(nsl) & (s * (clb - nsl) > 0.05 * at)               # stop still beyond price
        if act in ("BE", "TRAIL_SW15", "TIGHT05"):
            ok &= s * (nsl - sl0) > 0                                         # only tighter than the current stop
        if act in ("KEEP", "CLOSE"):
            ok = np.ones(len(R), bool)
        xp = np.full(len(R), np.nan)
        for j in np.flatnonzero(ok):
            xp[j] = cont(o, h, l, spr, s[j], cc[j], fill[j], nsl[j], tp0[j], fi[j], COST.slip_market, COST.slip_stop, act == "CLOSE")
        rr = (s * (xp - fill) - COMM) / risk
        out.append(R.assign(act=ai, new_sl_atr=np.where(act == "CLOSE", 0.0, s * (clb - nsl) / at), r_act=rr)[ok])
    X = pd.concat(out, ignore_index=True)
    keep = X[X.act == 0].set_index(["tr", "k"]).r_act
    X["r_keep"] = keep.reindex(pd.MultiIndex.from_arrays([X.tr, X.k])).to_numpy()
    X["gain"] = X.r_act - X.r_keep
    X["tmpl"] = tmpl
    return X


def stage_labels():
    D = load(); bars = D["bars"]
    lv = build_levels(bars, 25.0); a = add_range_arrays(context_arrays(bars, lv), bars); A = a["atr_h1"]
    s15 = swings(bars, "15min")
    bk = pd.read_parquet(P / "intra5_cd_tp2_book.parquet")
    sw = pd.concat([pd.read_parquet(P / "intra_fx_armf_books.parquet"), pd.read_parquet(P / "intra_fx_step3_books.parquet")])
    sw = sw[sw.book.str.startswith("ARM F")].drop_duplicates(["i", "side"]).sort_values("i")
    LV = levels_book(D); LV.to_parquet(P / "sltp_trail_levels_entries.parquet")
    print("levels entries", len(LV), flush=True)
    sets = {"trend_A10R2": (bk.i.to_numpy(), bk.side.to_numpy(), 1.0, 2.0, None),
            "trend_A15N": (bk.i.to_numpy(), bk.side.to_numpy(), 1.5, np.nan, None),
            "flip_A10R2": (bk.i.to_numpy(), -bk.side.to_numpy(), 1.0, 2.0, None),
            "levels_A15N": (LV.i.to_numpy(), LV.side.to_numpy(), 1.5, np.nan, LV.w.to_numpy()),
            "swarm_F15N": (sw.i.to_numpy(), sw.side.to_numpy(), None, np.nan, None)}
    part1 = []
    for name, (i, s, k, tpr, w) in sets.items():
        sd = np.full(len(i), 15.0) if k is None else k * A[i]
        T = base_trades(D, i, s, sd, tpr, w)
        T.to_parquet(P / f"sltp_trail_{name}_trades.parquet")
        ti = T.i.to_numpy()
        init = (np.full(len(T), 15.0) / A[ti]) if k is None else np.full(len(T), float(k))
        X = checkpoint_rows(D, a, A, T, name, init, not np.isnan(tpr), s15)
        X.to_parquet(P / f"sltp_trail_{name}_cp.parquet"); print(name, len(T), len(X), flush=True)
    # part 1: fixed exits on LEVELS and SWARM entries
    for name, (i, s, w) in {"LEVELS": (LV.i.to_numpy(), LV.side.to_numpy(), LV.w.to_numpy()),
                            "SWARM": (sw.i.to_numpy(), sw.side.to_numpy(), None)}.items():
        for lab, sd, tpr in (("A10/R2", A[i], 2.0), ("A10/NONE", A[i], np.nan), ("A15/NONE", 1.5 * A[i], np.nan),
                             ("$15/NONE", np.full(len(i), 15.0), np.nan), ("A20/NONE", 2.0 * A[i], np.nan)):
            T = base_trades(D, i, s, sd, tpr, w)
            part1.append(T[["entry_time", "side", "r", "w"]].assign(brain=name, exit=lab))
    pd.concat(part1).to_parquet(P / "sltp_trail_part1.parquet")


def stage_model():
    names = ["trend_A10R2", "trend_A15N", "flip_A10R2", "levels_A15N", "swarm_F15N"]
    X = {n: pd.read_parquet(P / f"sltp_trail_{n}_cp.parquet") for n in names}
    Tr = {n: pd.read_parquet(P / f"sltp_trail_{n}_trades.parquet") for n in names}
    for n in names:
        X[n]["entry_time"] = Tr[n].entry_time.to_numpy()[X[n].tr.to_numpy()]
        X[n]["exit_time"] = Tr[n].exit_time.to_numpy()[X[n].tr.to_numpy()]
        X[n]["year"] = pd.DatetimeIndex(X[n].entry_time).year
        X[n]["pred"] = np.nan
    TR = pd.concat([X["trend_A10R2"], X["trend_A15N"]], ignore_index=True)
    TR = TR[TR.act > 0]
    for Y in range(2019, 2027):
        ys = pd.Timestamp(f"{Y}-01-01", tz="UTC")
        tr = ((pd.DatetimeIndex(TR.entry_time) >= ys - pd.DateOffset(months=36)) & (pd.DatetimeIndex(TR.exit_time) < ys))
        tr = np.asarray(tr)
        preds = {n: [] for n in names}
        for seed in (0, 1, 2):
            m = LGBMRegressor(**PARAMS, random_state=seed).fit(TR.loc[tr, FEAT], TR.loc[tr, "gain"].clip(-3, 3))
            for n in names:
                te = ((X[n].year == Y) & (X[n].act > 0)).to_numpy()
                if te.any():
                    preds[n].append((te, m.predict(X[n].loc[te, FEAT])))
        for n in names:
            if preds[n]:
                te = preds[n][0][0]; X[n].loc[te, "pred"] = np.mean([p for _, p in preds[n]], axis=0)
        print("year", Y, int(tr.sum()), flush=True)
    for n in names:
        X[n][["tr", "k", "act", "pred"]].to_parquet(P / f"sltp_trail_{n}_pred.parquet")


# ------------------------------------------------------------------ report
def policy(X, n_tr, rng=None, mode="model"):
    """Per trade final R. model: first checkpoint whose best predicted gain ≥ MARGIN. Returns (r_delta per trade, edited mask, chosen act)."""
    d = np.zeros(n_tr); ed = np.zeros(n_tr, bool); act = np.zeros(n_tr, int)
    Z = X[X.act > 0]
    if mode == "model":
        Z = Z[np.isfinite(Z.pred)]
        b = Z.sort_values("pred", ascending=False).drop_duplicates(["tr", "k"])
        b = b[b.pred >= MARGIN].sort_values(["tr", "k"]).drop_duplicates("tr")
    elif mode == "oracle":
        b = Z.sort_values("gain", ascending=False).drop_duplicates("tr"); b = b[b.gain > 0]
    d[b.tr.to_numpy()] = b.gain.to_numpy(); ed[b.tr.to_numpy()] = True; act[b.tr.to_numpy()] = b.act.to_numpy()
    return d, ed, act, b


def daily(T, r, w):
    dd = pd.Series(r * w, index=pd.DatetimeIndex(T.entry_time).tz_convert("America/New_York").date).groupby(level=0).sum()
    return dd


def stats(T, r, w):
    dd = daily(T, r, w); eq = dd.cumsum()
    return dict(n=len(r), R=float((r * w).sum() / w.sum()), tot=float((r * w).sum()), sharpe=float(dd.mean() / dd.std() * np.sqrt(252)),
                maxDD=float((eq - eq.cummax()).min()))


def stage_report():
    lines = ["# SLTP-TRAIL — results", "", "Pre-registration: docs/SLTP_TRAIL.md. R per planned risk; LEVELS weighted by w (1/2).", ""]
    # part 1
    p1 = pd.read_parquet(P / "sltp_trail_part1.parquet"); p1["yr"] = pd.DatetimeIndex(p1.entry_time).year
    lines += ["## Part 1 — fixed exits on the same entries", ""]
    for b, g in p1.groupby("brain"):
        rows = []
        for ex, h in g.groupby("exit", sort=False):
            r = {"exit": ex}
            for lab, sel in (("2019–24", (h.yr >= 2019) & (h.yr <= 2024)), ("2025", h.yr == 2025), ("2026", h.yr == 2026)):
                hh = h[sel]
                if len(hh):
                    st = stats(hh, hh.r.to_numpy(), hh.w.to_numpy()); r[f"R {lab}"] = st["R"]; r[f"Sharpe {lab}"] = st["sharpe"]; r[f"DD {lab}"] = st["maxDD"]
            rows.append(r)
        lines += [f"**{b}** (own exit: {'A15/NONE' if b == 'LEVELS' else '$15/NONE'})", "", pd.DataFrame(rows).to_markdown(index=False, floatfmt=".3f"), ""]
    # part 2
    lines += ["## Part 2 — ORACLE-TRAIL (one learned in-trade stop edit)", ""]
    verdict = {}
    for n, title, wins in (("trend_A10R2", "TREND (A10/R2)", True), ("levels_A15N", "LEVELS (v1.2, A15/NONE)", True),
                           ("swarm_F15N", "SWARM ($15/NONE)", False), ("flip_A10R2", "FLIP placebo (TREND opposite side)", True),
                           ("trend_A15N", "TREND entries with A15/NONE", True)):
        T = pd.read_parquet(P / f"sltp_trail_{n}_trades.parquet"); X = pd.read_parquet(P / f"sltp_trail_{n}_cp.parquet")
        X = X.merge(pd.read_parquet(P / f"sltp_trail_{n}_pred.parquet"), on=["tr", "k", "act"], how="left")
        w = T.w.to_numpy(); r0 = T.r.to_numpy(); yr = pd.DatetimeIndex(T.entry_time).year
        dm, ed, act, b = policy(X, len(T)); do, _, _, _ = policy(X, len(T), mode="oracle")
        # random placebos: same edited trades and checkpoint, random valid action; and random checkpoint+action at same rate
        Z = X[X.act > 0]; rng = np.random.default_rng(0)
        g_tk = Z.groupby(["tr", "k"]).indices; g_t = Z.groupby("tr").indices; gain = Z.gain.to_numpy()
        keys_tk = [(t, k) for t, k in zip(b.tr, b.k)]; trs = np.array(list(g_t))
        for wname, sel in (("DESIGN 2019–24", (yr >= 2019) & (yr <= 2024)), ("TEST 2025–26", yr >= 2025)):
            if not sel.any() or (wname.startswith("DESIGN") and not wins):
                continue
            rate = ed[sel].mean()
            rs1, rs2 = [], []
            selset = set(np.flatnonzero(sel))
            ktk = [kk for kk in keys_tk if kk[0] in selset]; tsel = trs[np.isin(trs, np.flatnonzero(sel))]
            for _ in range(200):
                d1 = np.zeros(len(T))
                for kk in ktk:
                    ix = g_tk[kk]; d1[kk[0]] = gain[ix[rng.integers(len(ix))]]
                rs1.append(((r0 + d1) * w)[sel].sum() / w[sel].sum())
                d2 = np.zeros(len(T)); pick = tsel[rng.random(len(tsel)) < rate * sel.sum() / max(len(tsel), 1)]
                for t_ in pick:
                    ix = g_t[t_]; d2[t_] = gain[ix[rng.integers(len(ix))]]
                rs2.append(((r0 + d2) * w)[sel].sum() / w[sel].sum())
            Ts = T[sel]
            tab = {"KEEP (as is)": stats(Ts, r0[sel], w[sel]), "MODEL": stats(Ts, (r0 + dm)[sel], w[sel]),
                   "ORACLE (hindsight)": stats(Ts, (r0 + do)[sel], w[sel])}
            dd = daily(Ts, dm[sel], w[sel]); t_ = dd.mean() / dd.std() * np.sqrt(len(dd)) if dd.std() > 0 else 0.0
            q1, q2 = np.quantile(rs1, 0.95), np.quantile(rs2, 0.95)
            byy = {y: float((dm * w)[sel & (yr == y)].sum() / w[sel & (yr == y)].sum()) for y in sorted(set(yr[sel]))}
            ac = pd.Series(act[sel & ed]).map(dict(enumerate(ACTS))).value_counts()
            lines += [f"### {title} — {wname}", "", pd.DataFrame(tab).T.to_markdown(floatfmt=".3f"), "",
                      f"Edited {ed[sel].mean():.1%} of trades; actions: " + ", ".join(f"{k} {v}" for k, v in ac.items()) + ".",
                      f"RANDOM action at the model's checkpoints q95 {q1:+.3f}R; RANDOM checkpoint+action q95 {q2:+.3f}R.",
                      f"MODEL − KEEP daily t {t_:.2f}; gain by year: " + ", ".join(f"{y} {v:+.3f}" for y, v in byy.items()), ""]
            mR = tab["MODEL"]["R"]
            verdict[(n, wname)] = dict(gain=mR - tab["KEEP (as is)"]["R"], beats_rand=bool(mR > q1 and mR > q2), t=float(t_),
                                       years=all(v > 0 for v in byy.values()))
    lines += ["## Verdict per brain", ""]
    for n, title, design in (("trend_A10R2", "TREND", True), ("levels_A15N", "LEVELS", True), ("swarm_F15N", "SWARM", False)):
        vt = verdict.get((n, "TEST 2025–26")); vd = verdict.get((n, "DESIGN 2019–24"))
        okd = (not design) or (vd is not None and vd["gain"] > 0)
        if vt and okd and vt["gain"] > 0 and vt["beats_rand"] and vt["years"] and vt["t"] >= 2:
            v = "PASS"
        elif vt and okd and vt["gain"] > 0 and vt["beats_rand"] and vt["years"]:
            v = "PROBATION"
        else:
            v = "FAIL"
        lines += [f"- **{title}: {v}** — test {vt}; design {vd}"]
    (config.REPORTS / "sltp_trail.md").write_text("\n".join(lines), encoding="utf-8")


if a_.stage in ("labels", "all"):
    stage_labels()
if a_.stage in ("model", "all"):
    stage_model()
if a_.stage in ("report", "all"):
    stage_report()
