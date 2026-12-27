"""UNIFIED_ENGINE_PLAN stage 3 (+ AMEND1): out-of-sample scores for arms M3 / M2 / M1.
Arm choice on A: quarterly cutoffs 2018-01 .. 2023-10 (2018 scores feed the first threshold / q choice in 2019).
Final arm: monthly cutoffs (`--monthly`), 2018-01 .. 2026-11.
Labels for a cutoff in year Y use the year-Y spec from stage 1 (family targets + chosen exit):
  yR = R of the chosen exit (clipped to [-1.5, 5] for training), y1 = TP1 reached before the stop.
  Cutoffs in 2018 (no year-2018 spec: targets need 3 past years): yR = E0 R, y1 = no-target MFE >= 0.3R (TP1 floor).
Training rows: day < cutoff and forced-exit bar < first bar of the cutoff (no open trade). Weight = 1 / opportunity size.
AMEND2: XGBoost on CUDA (LightGBM-equivalent settings), 3 seeds averaged; classifier for y1 with binary:logistic."""
from __future__ import annotations

import sys
import time

import xgboost as xgb
import numpy as np
import pandas as pd

from ..registry import log_run, verify
from .cand_lab import load
from .mp_train import SEEDS
from .unified_stage0 import DEST, PLAN
from .unified_stage2 import AMEND, CLASS_CODE, opportunity

AMEND2 = AMEND.parent / "UNIFIED_ENGINE_PLAN_AMEND2.md"
XGB = dict(device="cuda", tree_method="hist", grow_policy="lossguide", max_leaves=15, max_depth=0, n_estimators=300,
           learning_rate=0.03, subsample=0.8, colsample_bytree=0.8, reg_lambda=1.0, max_bin=256)

EXIT_CODE = {"e0": 0, "e1": 1, "e2": 2}


def spec_for_year(T: pd.DataFrame, Y: int):
    """Per-trade labels and year-dependent features under the year-Y spec."""
    n = len(T)
    if Y < 2019:
        yR = T["r_e0"].to_numpy(); y1 = (T["mfe"].to_numpy() >= 0.3).astype(np.int8)
        extra = pd.DataFrame({"tp1": np.full(n, 0.3), "tp2": np.nan, "tp3": np.nan, "exit_code": 0})
        return yR, y1, extra
    L = pd.read_parquet(DEST / "stage1_labels.parquet", filters=[("Y", "=", Y)])
    tg = pd.read_parquet(DEST / "stage1_targets.parquet"); tg = tg[tg["Y"] == Y].set_index("family")
    ch = pd.read_csv(DEST / "stage1_exit_choice.csv"); ch = ch[ch["Y"] == Y].set_index("family")["exit"]
    L = L.set_index("tid").reindex(np.arange(n))
    ex = T["family"].map(ch).fillna("e0").to_numpy()
    yR = np.select([ex == "e1", ex == "e2"], [L["r_e1"].to_numpy(), L["r_e2"].to_numpy()], T["r_e0"].to_numpy())
    y1 = L["y1"].to_numpy()
    extra = pd.DataFrame({"tp1": T["family"].map(tg["tp1"]).to_numpy(), "tp2": T["family"].map(tg["tp2"]).to_numpy(),
                          "tp3": T["family"].map(tg["tp3"]).to_numpy(), "exit_code": pd.Series(ex).map(EXIT_CODE).to_numpy()})
    return yR, y1, extra


def fit_predict(Xtr, yR, y1, w, Xte):
    s = np.zeros(len(Xte)); p = np.zeros(len(Xte)); mw = float(np.mean(w))
    Xtr = np.asarray(Xtr, dtype=np.float32); Xte = np.asarray(Xte, dtype=np.float32)
    for sd in SEEDS:
        r = xgb.XGBRegressor(random_state=sd, objective="reg:squarederror", min_child_weight=200 * mw, **XGB)
        s += r.fit(Xtr, np.clip(yR, -1.5, 5), sample_weight=w).predict(Xte)
        c = xgb.XGBClassifier(random_state=sd, objective="binary:logistic", min_child_weight=50 * mw, **XGB)
        p += c.fit(Xtr, y1, sample_weight=w).predict_proba(Xte)[:, 1]
    return s / len(SEEDS), p / len(SEEDS)


def main() -> None:
    arm = sys.argv[1]; monthly = "--monthly" in sys.argv
    sha = verify(PLAN); sha2 = verify(AMEND); sha3 = verify(AMEND2)
    log_run("UNIFIED_STAGE3", "started", plan=sha[:12], amend=sha2[:12], amend2=sha3[:12], lib="xgboost-cuda", arm=arm, monthly=monthly)
    b = load()
    T = pd.read_parquet(DEST / "trades.parquet"); F = pd.read_parquet(DEST / "features.parquet")
    cid = opportunity(b, T)["cid"].to_numpy()
    w_all = 1.0 / pd.Series(cid).map(pd.Series(cid).value_counts()).to_numpy()
    t = T["t"]; force_t = b.index[np.minimum(T["force"].to_numpy(), len(b) - 1)]
    end = "2026-11-01" if monthly else "2023-10-01"
    cuts = pd.date_range("2018-01-01", end, freq="MS" if monthly else "QS")
    step = pd.DateOffset(months=1 if monthly else 3)
    out = []; cache = {}
    for C in cuts:
        t0 = time.time(); Y = C.year
        if Y not in cache:
            cache = {Y: spec_for_year(T, Y)}
        yR, y1, extra = cache[Y]
        X = pd.concat([F, extra], axis=1)
        tr = (t < C).to_numpy() & (force_t < C.tz_localize("UTC")) & np.isfinite(yR) & ~pd.isna(y1)
        te = ((t >= C) & (t < C + step)).to_numpy()
        if te.sum() == 0:
            continue
        score = np.full(len(T), np.nan); p1 = np.full(len(T), np.nan)
        if arm == "M3":
            groups = {"all": np.ones(len(T), bool)}
        elif arm == "M2":
            groups = {c: (T["class"] == c).to_numpy() for c in CLASS_CODE}
        else:  # M1: families with >= 2000 training trades, the rest by class
            cnt = T.loc[tr, "family"].value_counts()
            big = set(cnt[cnt >= 2000].index)
            groups = {f: (T["family"] == f).to_numpy() for f in sorted(big)}
            rest = ~T["family"].isin(big).to_numpy()
            groups |= {"cls_" + c: rest & (T["class"] == c).to_numpy() for c in CLASS_CODE}
        for g, mask in groups.items():
            a, e = tr & mask, te & mask
            if e.sum() == 0 or a.sum() < 500:
                continue
            s_, p_ = fit_predict(X[a], yR[a], y1[a].astype(int), w_all[a], X[e])
            score[e] = s_; p1[e] = p_
        out.append(pd.DataFrame({"tid": np.flatnonzero(te), "cut": C, "score": score[te], "p1": p1[te]}))
        print(arm, C.date(), "train", int(tr.sum()), "test", int(te.sum()), f"{time.time() - t0:.0f}s", flush=True)
    P = pd.concat(out, ignore_index=True)
    name = f"stage3_scores_{arm}{'_monthly' if monthly else ''}.parquet"
    P.to_parquet(DEST / name)
    log_run("UNIFIED_STAGE3", "finished", plan=sha[:12], arm=arm, monthly=monthly, rows=int(len(P)))


if __name__ == "__main__":
    main()
