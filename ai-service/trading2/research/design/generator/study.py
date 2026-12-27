"""DEV study of the opportunity generator (provisional geometry, see label.py).

Outputs in research/design/generator/out/:
  candidates_dev.parquet   all raw candidates + net/gross labels
  random_dev.parquet       random-time baseline (same geometry)
  setup_stats.csv          per setup: rate, win rates, expectancy, matched random baseline, lift, years
  setup_session_stats.csv  same per (setup, session)
  family_stats.csv         per family
  overlap.csv              P(same-side candidate of setup B within +-5 min | candidate of setup A)
  dedup_stats.txt          candidates/day before and after de-duplication
HOLDOUT is never loaded; VAL is not used.
"""
import sys
import time

sys.path.insert(0, "research/design/generator")
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from generators import build_ctx, dedup, generate  # noqa: E402
from label import _arrays, label  # noqa: E402

OUT = "research/design/generator/out"
SESS = [(60, 480, "asia"), (480, 900, "europe"), (900, 1080, "ny_prime"), (1080, 1380, "ny_late")]
N_RANDOM = 500_000


def session_of(mod):
    s = np.full(len(mod), "other", dtype=object)
    for a, b, nm in SESS:
        s[(mod >= a) & (mod < b)] = nm
    return s


def attach(ctx, df, seed_label=True):
    A_net = _arrays(ctx, "recorded")
    A_gr = _arrays(ctx, "zero")
    ln = label(ctx, df, "recorded", A=A_net)
    lg = label(ctx, df, "zero", A=A_gr)
    df = df.copy()
    for k in ("r", "mfe_r", "mae_r", "bars", "r_px", "exit_reason", "traded"):
        df[k] = ln[k].to_numpy()
    df["win"] = (df["r"] > 0).astype(float)
    df["r_g"] = lg["r"].to_numpy()
    df["win_g"] = (df["r_g"] > 0).astype(float)
    j = np.minimum(df["pos"].to_numpy() + 1, ctx.n - 1)
    df["cost_r"] = (ctx.m["spread_px"].to_numpy()[j] + 0.07) / df["r_px"]
    mod = ctx.m["mod"].to_numpy()[df["pos"].to_numpy()]
    df["hour"] = mod // 60
    df["session"] = session_of(mod)
    df["year"] = pd.DatetimeIndex(df["t"]).year
    df["day"] = pd.DatetimeIndex(df["t"]).normalize()
    return df


def random_baseline(ctx, n=N_RANDOM, seed=7):
    rng = np.random.default_rng(seed)
    A = _arrays(ctx, "recorded")
    t = A["t"]
    nb = ctx.n
    ok = np.zeros(nb, bool)
    ok[:-1] = A["entry_ok"][1:] & ((t[1:] - t[:-1]) <= np.timedelta64(5, "m"))
    ok &= np.isfinite(ctx.m["atr15"].to_numpy())
    cand = np.flatnonzero(ok)
    pos = np.sort(rng.choice(cand, size=n, replace=False))
    a = ctx.m["atr15"].to_numpy()[pos]
    df = pd.DataFrame({"t": ctx.m.index.to_numpy()[pos], "pos": pos, "setup": "random",
                       "side": rng.choice([-1, 1], size=n), "atr_ref": a})
    return attach(ctx, df)


def clustered_t(x, day):
    """t-stat of mean(x) with day clusters."""
    x = np.asarray(x, float)
    day = np.asarray(day)
    ok = np.isfinite(x)
    x, day = x[ok], day[ok]
    if len(x) < 30:
        return np.nan
    mu = x.mean()
    s = pd.Series(x - mu).groupby(np.asarray(day)).sum().to_numpy()
    se = np.sqrt((s ** 2).sum()) / len(x)
    return mu / se if se > 0 else np.nan


def summarize(df, rnd, keys, ndays):
    cell = ["year", "hour", "side"]
    base = rnd.groupby(cell).agg(b_rg=("r_g", "mean"), b_r=("r", "mean"), b_wg=("win_g", "mean"),
                                 b_w=("win", "mean"))
    d = df.join(base, on=cell)
    d["lift_g"] = d["r_g"] - d["b_rg"]
    d["lift_n"] = d["r"] - d["b_r"]
    rows = []
    for k, g in d.groupby(keys):
        yr = g.groupby("year")["lift_g"].mean()
        rows.append({
            **dict(zip(keys if isinstance(keys, list) else [keys], k if isinstance(k, tuple) else (k,))),
            "n": len(g), "per_day": len(g) / ndays,
            "win_g%": 100 * g["win_g"].mean(), "win_n%": 100 * g["win"].mean(),
            "exp_g": g["r_g"].mean(), "exp_n": g["r"].mean(),
            "base_win_g%": 100 * g["b_wg"].mean(), "base_win_n%": 100 * g["b_w"].mean(),
            "base_exp_n": g["b_r"].mean(),
            "lift_g": g["lift_g"].mean(), "t_lift_g": clustered_t(g["lift_g"], g["day"]),
            "lift_n": g["lift_n"].mean(),
            "yrs_pos": int((yr > 0).sum()), "yrs": len(yr),
            "R_usd": g["r_px"].mean(), "cost_r": g["cost_r"].median(),
            "pf_n": g.loc[g.r > 0, "r"].sum() / max(-g.loc[g.r < 0, "r"].sum(), 1e-9),
            "tp%": 100 * (g["exit_reason"] == "tp").mean(), "time%": 100 * g["exit_reason"].isin(["time", "forced"]).mean(),
        })
    return pd.DataFrame(rows), d


def overlap(df, setups, minutes=5):
    """share of setup-A candidates having a same-side setup-B candidate within +-minutes."""
    tm = (df["t"].to_numpy().astype("datetime64[m]").astype(np.int64)) * 2 + (df["side"].to_numpy() > 0)
    keys = {}
    for s in setups:
        keys[s] = tm[df["setup"].to_numpy() == s]
    res = pd.DataFrame(index=setups, columns=setups, dtype=float)
    for b in setups:
        kb = keys[b]
        exp = np.unique((kb[:, None] + 2 * np.arange(-minutes, minutes + 1)[None, :]).ravel())
        for a in setups:
            ka = keys[a]
            res.loc[a, b] = np.isin(ka, exp).mean() if len(ka) else np.nan
    return res


def main():
    t0 = time.time()
    ctx = build_ctx()
    ndays = ctx.m.index.normalize().nunique()
    print(f"ctx {len(ctx.m)} bars, {ndays} days, {time.time() - t0:.0f}s", flush=True)
    c = generate(ctx)
    print(f"generated {len(c)} ({len(c) / ndays:.0f}/day) {time.time() - t0:.0f}s", flush=True)
    c = attach(ctx, c)
    print(f"labelled {time.time() - t0:.0f}s", flush=True)
    rnd = random_baseline(ctx)
    print(f"random {time.time() - t0:.0f}s", flush=True)
    obj = [k for k in c.columns if c[k].dtype == object and k not in ("setup", "entry_kind", "exit_reason", "session", "family")]
    for k in obj:
        c[k] = c[k].astype(str)
    c.to_parquet(f"{OUT}/candidates_dev.parquet")
    rnd.to_parquet(f"{OUT}/random_dev.parquet")
    tr = c[c["traded"]].copy()
    rt = rnd[rnd["traded"]].copy()
    print(f"traded {len(tr)} of {len(c)}; random traded {len(rt)}")

    st, d = summarize(tr, rt, ["setup"], ndays)
    fam = tr["setup"].map(tr.groupby("setup")["family"].first())
    st.insert(1, "family", st["setup"].map(tr.groupby("setup")["family"].first()))
    st.sort_values("lift_g", ascending=False).to_csv(f"{OUT}/setup_stats.csv", index=False, float_format="%.4f")
    ss, _ = summarize(tr, rt, ["setup", "session"], ndays)
    ss.to_csv(f"{OUT}/setup_session_stats.csv", index=False, float_format="%.4f")
    fs, _ = summarize(tr, rt, ["family"], ndays)
    fs.to_csv(f"{OUT}/family_stats.csv", index=False, float_format="%.4f")
    rs, _ = summarize(rt.assign(setup="random"), rt, ["session"], ndays)
    rs.to_csv(f"{OUT}/random_by_session.csv", index=False, float_format="%.4f")
    al, _ = summarize(tr.assign(all="all"), rt, ["all"], ndays)
    print(al.T.to_string())

    # overlap among setups
    setups = sorted(tr["setup"].unique())
    ov = overlap(tr, setups)
    ov.to_csv(f"{OUT}/overlap.csv", float_format="%.3f")

    # de-duplication
    dd = dedup(tr)
    with open(f"{OUT}/dedup_stats.txt", "w") as fh:
        fh.write(f"days {ndays}\nraw traded/day {len(tr) / ndays:.1f}\n")
        fh.write(f"same-bar merged + 5-min same-side cooldown/day {len(dd) / ndays:.1f}\n")
        fh.write(f"conf distribution:\n{dd['ev_n_conf'].value_counts().sort_index().to_string()}\n")
    ds, _ = summarize(dd.assign(all="dedup"), rt, ["all"], ndays)
    print(ds.T.to_string())
    print(f"done {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
