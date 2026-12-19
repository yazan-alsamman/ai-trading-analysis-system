"""AGREE_REF_PLAN_AMEND2: agreement as a weight on all REF trades. W32 witnesses, schemes S1..S4 x (no merge / moment cap 2),
chosen on DEV (2021-07..2025-06); TEST shown as information with a luck check (n shuffled within engine-day)."""
from __future__ import annotations

import time

import numpy as np
import pandas as pd

from ..registry import log_run, verify
from .agree_ref_variants import cap_weights, witnesses
from .cand_lab import load
from .sub_agree_checks import CMP, picks, ref_book, sh
from .sub_step1 import REPORTS, SUB
from .sub_step3 import candidates, fit_predict
from .sub_test import TEST, V2B_DROP, select, stats
from .trend_filter import trades as ref_trades
from .unified_stage0 import DEST

PLAN = "gold_ai/plans/AGREE_REF_PLAN_AMEND2.md"
SCHEMES = {"S1": (0.5, 1.5, 1.5), "S2": (1.0, 1.5, 2.0), "S3": (0.5, 1.0, 2.0), "S4": (1.0, 2.0, 2.0)}
START = "2021-01-01"


def test_picks(b, C, eng) -> pd.DataFrame:
    """Same procedure as agree_ref_test.picks, for any engine list (cached per engine set)."""
    out = SUB / "agree_test_picks_extra.parquet"
    if out.exists():
        return pd.read_parquet(out)
    F = pd.read_parquet(DEST / "features.parquet"); force_t = b.index[np.minimum(C["force"].to_numpy(), len(b) - 1)]
    P = pd.read_parquet(SUB / "step3_scores.parquet"); CH = pd.read_csv(SUB / "step3_choice.csv").set_index("engine")
    cuts = pd.date_range("2025-07-01", "2026-11-01", freq="MS"); months_all = pd.period_range("2021-01", "2026-11", freq="M"); res = []
    for e in eng:
        t0 = time.time(); opt, col = CH.loc[e, "option"], CH.loc[e, "combo"]
        m = (C["engine"] == e).to_numpy(); Ce = C[m].copy()
        X = F.iloc[Ce["tid"].to_numpy()].reset_index(drop=True)
        w = 1.0 / Ce["cid"].map(Ce["cid"].value_counts()).to_numpy(); y = Ce[col].to_numpy(); tt = Ce["t"]; ft = force_t[m]
        sc = pd.Series(np.nan, index=Ce.index); old = P[(P["engine"] == e) & (P["combo"] == col)]
        sc.loc[old["row"].to_numpy()] = old["score"].to_numpy()
        for Cu in cuts:
            tr = (tt < Cu).to_numpy() & (ft < Cu.tz_localize("UTC")) & np.isfinite(y)
            te = ((tt >= Cu) & (tt < Cu + pd.DateOffset(months=1))).to_numpy()
            if te.sum() == 0 or tr.sum() < 500:
                continue
            sc.iloc[np.flatnonzero(te)] = fit_predict(X[tr], y[tr], w[tr], X[te])
        Ce["score"] = sc.to_numpy()
        d = select(Ce.dropna(subset=["score"]), col, float(opt[1:]), months_all).dropna(subset=[col])
        d = d[(d["t"] >= START) & (d["t"] <= TEST[1])]
        res.append(pd.DataFrame({"engine": e, "pos": d["pos"].to_numpy(), "side": d["side"].to_numpy(), "t": d["t"].to_numpy(), "r": d[col].to_numpy()}))
        print(e, len(d), f"{time.time() - t0:.0f}s", flush=True)
    X = pd.concat(res, ignore_index=True); X.to_parquet(out); return X


def weighted(Tall, nw, scheme, cap, shuffle_seed=None):
    lo, one, two = SCHEMES[scheme]; T = {}
    for n, d in Tall.items():
        k = nw[n].copy(); inn = (d["t"] >= START).to_numpy()
        if shuffle_seed is not None:
            rng = np.random.default_rng(shuffle_seed * 100 + sorted(Tall).index(n))
            for _, ii in d[inn].groupby("t").indices.items():
                jj = np.flatnonzero(inn)[ii]; k[jj] = rng.permutation(k[jj])
        w = np.where(k == 0, lo, np.where(k == 1, one, two))
        if cap:
            w = w * cap_weights(d, np.ones(len(d), bool), cap)
        T[n] = d.assign(r=d["r"].to_numpy() * np.where(inn, w, 1.0))
    return T


def main() -> None:
    sha = verify(PLAN); log_run("AGREE_WEIGHT", "started", plan=sha[:12])
    b = load(); C = candidates(b); C["t"] = pd.to_datetime(C["t"])
    P = pd.read_parquet(SUB / "step3_scores.parquet"); CH = pd.read_csv(SUB / "step3_choice.csv").set_index("engine")
    G = pd.read_csv(REPORTS / "sub_step4_gate.csv").set_index("engine")
    model = [e for e in G.index if CH.loc[e, "option"] != "no_model"]
    W18 = [e for e in model if G.loc[e, "PASS"] and e not in V2B_DROP]; extra = [e for e in model if not G.loc[e, "PASS"]]
    print("witnesses:", len(W18), "+", len(extra), flush=True)
    # DEV picks (quarterly scores) for the choice; TEST picks (monthly retrains) for the information part
    Xd = pd.concat([picks(C, P, e, CH.loc[e, "combo"], float(CH.loc[e, "option"][1:])) for e in W18 + extra])
    Xt = pd.concat([pd.read_parquet(SUB / "agree_test_picks.parquet"), test_picks(b, C, extra)])
    Tall = ref_trades(b)
    nd = {n: witnesses(d, Xd) for n, d in Tall.items()}; nt = {n: witnesses(d, Xt) for n, d in Tall.items()}
    full = ref_book(Tall); rows = [{"variant": "REF full", "dev_sharpe": sh(full[CMP[0]:CMP[1]])}]
    for s_ in SCHEMES:
        for cap in (None, 2):
            x = ref_book(weighted(Tall, nd, s_, cap))[CMP[0]:CMP[1]]
            rows.append({"variant": f"{s_} cap={cap or 'none'}", "scheme": s_, "cap": cap or 0, "dev_sharpe": sh(x),
                         **{str(y): sh(x[x.index.year == y]) for y in range(2021, 2026)}, "top10%": 100 * x.nlargest(10).sum() / x.sum()})
            print(rows[-1]["variant"], round(rows[-1]["dev_sharpe"], 3), flush=True)
    O = pd.DataFrame(rows); V = O.dropna(subset=["scheme"]).copy()
    V = V[V["dev_sharpe"] >= V["dev_sharpe"].max() - 0.05].sort_values(["scheme", "cap"]); ch = V.iloc[0]
    pd.set_option("display.width", 240); print(O.round(3).to_string(index=False))
    print("\nCHOSEN on DEV:", ch["variant"], round(ch["dev_sharpe"], 3))
    # TEST information
    cap = int(ch["cap"]) or None; tb = ref_book(weighted(Tall, nt, ch["scheme"], cap))
    luck = [stats(ref_book(weighted(Tall, nt, ch["scheme"], cap, shuffle_seed=sd)))["TEST_sharpe"] for sd in range(20)]
    B = pd.DataFrame([{"book": "REF full", **stats(full)}, {"book": f"REF weighted {ch['variant']}", **stats(tb)},
                      {"book": "luck median (n shuffled within engine-day)", "TEST_sharpe": np.median(luck)}])
    print("\n== TEST (information)"); print(B.round(3).to_string(index=False))
    st_ = stats(tb)["TEST_sharpe"]; print(f"weighted beats {sum(st_ > v for v in luck)}/20 shuffles; range {min(luck):.2f}..{max(luck):.2f}")
    for h, (a_, z_) in {"2025-07..12": ("2025-07-01", "2025-12-31"), "2026-01..11": ("2026-01-01", TEST[1])}.items():
        print(h, "REF full", round(sh(full[a_:z_]), 3), "| weighted", round(sh(tb[a_:z_]), 3))
    O.to_csv(REPORTS / "agree_weight_dev.csv", index=False); B.to_csv(REPORTS / "agree_weight_test.csv", index=False)
    log_run("AGREE_WEIGHT", "finished", plan=sha[:12], chosen=ch["variant"])


if __name__ == "__main__":
    main()
