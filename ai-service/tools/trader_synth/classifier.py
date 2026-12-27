"""Step E4a: the trader-type classifier (preregistration E4a-classifier-v1).

    python -m tools.trader_synth.classifier rebuild   # A1: score_v3 features, train + validation
    python -m tools.trader_synth.classifier fit       # A4-A11: hold-out, CV, refit, calibration,
                                                      # OOD, validation once, ablation, save

THE TEST SPLIT IS NEVER READ: every dataset table goes through ``read_table``, which refuses any
split but training and validation. Outputs go to <private>/synthetic/<dataset>/e4a/ (never to
git), except the final model files, written to app/trader/models/ by ``fit``.

The model inputs come from ``app.trader.classifier.inputs_frame`` (engine features only); the
generator's per-trader settings are read only to build the labels and the evaluation groups.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

from app.trader.classifier import CLASSES, MIN_TRADES, NUMERIC, input_columns, inputs_frame
from tools.trader_synth import calibrate_detectors as cd
from tools.trader_synth.build_dataset import private_dir, split_dates
from tools.trader_synth.generator import CONFIG_DIR as SYNTH_CONFIG_DIR
from tools.trader_synth.generator import load_toml

PREREG_E4A_PATH = SYNTH_CONFIG_DIR / "preregistration_E4a.toml"
PREREG_E4A_SHA256 = "8e70128581c61260d8e8c548c5750d71814c284d5c555491f3080c312a98bf5b"
DATASET = "e3a3-b39bbd64962b"
ALLOWED_SPLITS = ("train", "validation")
CLASS_INDEX = {c: k for k, c in enumerate(CLASSES)}
DETECTORS = cd.DETECTORS
DETECTOR_COLUMNS = [f"d_{n}_strength" for n in DETECTORS] + [f"d_{n}_flag" for n in DETECTORS]


class TestSplitRefused(PermissionError):
    """E4a never reads the test split."""


def load_prereg(path: Path = PREREG_E4A_PATH) -> dict:
    data, sha = load_toml(path)
    if sha != PREREG_E4A_SHA256:
        raise SystemExit(f"preregistration_E4a.toml changed: {sha} is not the registered hash.")
    return data


def dataset_dir(private: Path) -> Path:
    return private / "synthetic" / DATASET


def read_table(folder: Path, split: str, name: str) -> pd.DataFrame:
    """``<folder>/<split>_<name>.parquet`` (``name`` may hold a subfolder, e.g. "e4a/v3"):
    training and validation only."""
    if split not in ALLOWED_SPLITS:
        raise TestSplitRefused(f"step E4a does not read the {split!r} split")
    sub, _, base = name.rpartition("/")
    return pd.read_parquet(folder / sub / f"{split}_{base}.parquet")


def table_sha256(table: pd.DataFrame) -> str:
    """Columns sorted, rows in order, CSV with LF."""
    text = table[sorted(table.columns)].to_csv(index=False, lineterminator="\n")
    return hashlib.sha256(text.encode()).hexdigest()


# --- A1: rebuild ---------------------------------------------------------------------------------


def init_worker(private: str, split: str) -> None:
    """calibrate_detectors' v3 worker, given only the training and validation price splits."""
    if split not in ALLOWED_SPLITS:
        raise TestSplitRefused(split)
    from app.trader.engine.config import load_engine_config
    from app.trader.ledger.config import load_config
    from app.trader.news import load_calendar
    from tools.trader_synth.generator import GENERATOR_V13_PATH, PREREG_E3A3_PATH
    from tools.trader_synth.prices import cache_splits, load_split

    gcfg, _ = load_toml(GENERATOR_V13_PATH)
    prereg_data, _ = load_toml(PREREG_E3A3_PATH)
    dates = {k: v for k, v in split_dates(prereg_data).items() if k in ALLOWED_SPLITS}
    market_cfg = load_config().market
    paths = cache_splits(Path(private), market_cfg, dates, Path(private) / "synthetic" / "cache")
    start, end = dates[split]
    cd.CTX.update(
        gcfg=gcfg,
        prices=load_split(paths[split], market_cfg, split, start, end),
        calendar=load_calendar(),
        v2=load_engine_config(cd.SCORE_V2_PATH),
        v3=load_engine_config(cd.SCORE_V3_PATH),
        prereg=cd.load_prereg(),
        mode="v3",
    )


def jobs_for(folder: Path, split: str) -> tuple[pd.DataFrame, list]:
    traders = read_table(folder, split, "traders")
    trades = read_table(folder, split, "trades")
    by_trader = {k: g.drop(columns="trader_id").to_dict("records") for k, g in
                 trades.groupby("trader_id", sort=False)}  # fmt: skip
    jobs = [(r.trader_id, float(r.account_size), by_trader.get(r.trader_id, []), None)
            for r in traders.itertuples()]  # fmt: skip
    jobs.sort(key=lambda j: -len(j[2]))
    return traders, jobs


def frames_equal(a: pd.DataFrame, b: pd.DataFrame) -> int:
    """Number of differing cells (NaN equals NaN; strings compared as strings)."""
    diffs = 0
    for c in a.columns:
        x, y = a[c].to_numpy(dtype=object), b[c].to_numpy(dtype=object)
        for u, v in zip(x, y, strict=True):
            nu = u is None or (isinstance(u, float) and np.isnan(u))
            nv = v is None or (isinstance(v, float) and np.isnan(v))
            if nu or nv:
                diffs += nu != nv
            elif isinstance(u, str) or isinstance(v, str):
                diffs += u != v
            else:
                diffs += float(u) != float(v)
    return diffs


def cmd_rebuild(private: Path, processes: int) -> dict:
    folder = dataset_dir(private)
    out_dir = folder / "e4a"
    out_dir.mkdir(exist_ok=True)
    log = out_dir / "progress.log"
    for split in ALLOWED_SPLITS:
        traders, jobs = jobs_for(folder, split)
        results, started, last = [], time.time(), 0.0
        with Pool(processes, initializer=init_worker, initargs=(str(private), split)) as pool:
            for k, r in enumerate(pool.imap_unordered(cd.run_trader, jobs, chunksize=4), 1):
                results.append(r)
                if time.time() - last > 30 or k == len(jobs):
                    last = time.time()
                    with log.open("a", encoding="utf-8") as fh:
                        fh.write(f"{time.strftime('%H:%M:%S')}  rebuild {split} {k}/{len(jobs)}  "
                                 f"{(last - started) / 60:.1f} min\n")  # fmt: skip
        df = pd.DataFrame(results).set_index("trader_id").loc[traders["trader_id"]].reset_index()
        df = df.drop(columns=[c for c in df.columns if c.endswith("_same")])
        df.to_parquet(out_dir / f"{split}_v3.parquet", index=False)
    return rebuild_summary(private)


def rebuild_summary(private: Path) -> dict:
    """Compare the rebuilt tables with E3b's stored ones and hash them."""
    folder = dataset_dir(private)
    summary = {}
    for split in ALLOWED_SPLITS:
        df = read_table(folder, split, "e4a/v3")
        stored = read_table(folder, split, "e3b/v3")
        summary[split] = {
            "traders": int(len(df)),
            "same_columns_as_e3b": sorted(stored.columns.drop(
                [c for c in stored.columns if c.endswith("_same")])) == sorted(df.columns),
            "cells_differing_from_e3b": int(frames_equal(df, stored[df.columns])),
            "table_sha256": table_sha256(df),
        }  # fmt: skip
    (folder / "e4a" / "rebuild_summary.json").write_text(json.dumps(summary, indent=2),
                                                         encoding="utf-8")  # fmt: skip
    print(json.dumps(summary, indent=2))
    return summary


# --- data and labels -----------------------------------------------------------------------------


def load_split(private: Path, split: str) -> dict:
    """One split's classifiable traders: ``meta`` (labels and evaluation groups, never inputs),
    ``X`` (the 94 inputs), ``det`` (detector strengths and flags, for the ablation only)."""
    folder = dataset_dir(private)
    traders = read_table(folder, split, "traders").reset_index(drop=True)
    v3 = read_table(folder, split, "e4a/v3").reset_index(drop=True)
    if not (traders.trader_id.to_numpy() == v3.trader_id.to_numpy()).all():
        raise ValueError("trader order differs between the trader table and the rebuilt table")
    keep = (v3.trades >= MIN_TRADES).to_numpy()
    meta = traders.loc[keep, ["trader_id", "kind", "first", "second", "weight", "regime",
                              "sizing", "start_year", "account_size", "history_end"]]  # fmt: skip
    meta = meta.assign(trades=v3.trades[keep].to_numpy()).reset_index(drop=True)
    x = inputs_frame(v3[keep].reset_index(drop=True))
    det = pd.DataFrame({c: pd.to_numeric(v3.loc[keep, c].map(
        lambda v: np.nan if v is None else float(v)), errors="coerce").to_numpy()
        for c in DETECTOR_COLUMNS})  # fmt: skip
    return {"meta": meta, "X": x, "det": det, "insufficient": int((~keep).sum())}


class Labels:
    """Per trader: first archetype ``a``, second ``b`` (-1 for a pure trader) and the weight ``w``
    of ``a`` (1 for a pure trader)."""

    def __init__(self, a, b, w):
        self.a = np.asarray(a, dtype=int)
        self.b = np.asarray(b, dtype=int)
        self.w = np.asarray(w, dtype=float)

    @classmethod
    def from_meta(cls, meta: pd.DataFrame) -> Labels:
        a = meta["first"].map(CLASS_INDEX).to_numpy()
        blend = (meta["kind"] == "blend").to_numpy()
        b = np.where(blend, meta["second"].map(lambda s: CLASS_INDEX.get(s, -1)), -1)
        w = np.where(blend, meta["weight"].astype(float), 1.0)
        return cls(a, b, w)

    def __len__(self) -> int:
        return len(self.a)

    def subset(self, idx) -> Labels:
        return Labels(self.a[idx], self.b[idx], self.w[idx])

    @property
    def pure(self) -> np.ndarray:
        return self.b < 0

    def strata(self) -> np.ndarray:
        """The archetype for pure traders; the larger-weight archetype for blends."""
        return np.where(self.pure | (self.w >= 0.5), self.a, self.b)

    def mass(self) -> np.ndarray:
        """Soft label matrix (n x 8)."""
        m = np.zeros((len(self), len(CLASSES)))
        m[np.arange(len(self)), self.a] += self.w
        blend = ~self.pure
        m[np.where(blend)[0], self.b[blend]] += 1.0 - self.w[blend]
        return m


def expand(idx, lab: Labels) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Training rows: a pure trader gives one row (weight 1), a blend two rows (w and 1 - w),
    always together. Returns trader positions, class and weight per row."""
    idx = np.asarray(idx, dtype=int)
    blend = idx[lab.b[idx] >= 0]
    rows = np.concatenate([idx, blend])
    y = np.concatenate([lab.a[idx], lab.b[blend]])
    w = np.concatenate([lab.w[idx], 1.0 - lab.w[blend]])
    return rows, y, w


def log_loss_soft(probs: np.ndarray, lab: Labels) -> float:
    """Weighted log loss of ``probs`` (aligned with ``lab``): -sum(w log p) / sum(w)."""
    rows, y, w = expand(np.arange(len(lab)), lab)
    p = np.clip(probs[rows, y], 1e-15, 1.0)
    return float(-(w * np.log(p)).sum() / w.sum())


def holdout_split(lab: Labels, share: float, seed: int) -> tuple[np.ndarray, np.ndarray]:
    """(fitting part, calibration hold-out) trader positions, stratified by stratum."""
    from sklearn.model_selection import train_test_split

    fit, hold = train_test_split(np.arange(len(lab)), test_size=share, stratify=lab.strata(),
                                 random_state=seed)  # fmt: skip
    return np.sort(fit), np.sort(hold)


def cv_folds(lab: Labels, k: int, seed: int) -> list[tuple[np.ndarray, np.ndarray]]:
    """k folds over traders (so a blend's rows stay together), stratified by stratum."""
    from sklearn.model_selection import StratifiedKFold

    skf = StratifiedKFold(n_splits=k, shuffle=True, random_state=seed)
    return [(np.sort(a), np.sort(b)) for a, b in skf.split(np.zeros(len(lab)), lab.strata())]


# --- preprocessing --------------------------------------------------------------------------------


class Prep:
    """Median imputation of the numeric inputs; with ``scaled``, clipping to the 1st / 99th
    percentiles and standardisation too. Fitted on the traders given to ``fit`` only."""

    def __init__(self, medians, scaled=False, clip_low=None, clip_high=None, mean=None,
                 scale=None):  # fmt: skip
        self.medians, self.scaled = np.asarray(medians, dtype=float), scaled
        self.clip_low, self.clip_high, self.mean, self.scale = clip_low, clip_high, mean, scale

    @classmethod
    def fit(cls, x: np.ndarray, scaled: bool = False) -> Prep:
        from app.trader.classifier import impute

        k = len(NUMERIC)
        block = x[:, :k]
        has = ~np.isnan(block).all(axis=0)
        med = np.zeros(k)
        med[has] = np.nanmedian(block[:, has], axis=0)
        if not scaled:
            return cls(med)
        z = impute(x, med)
        lo, hi = np.percentile(z[:, :k], 1, axis=0), np.percentile(z[:, :k], 99, axis=0)
        z[:, :k] = np.clip(z[:, :k], lo, hi)
        mean, sd = z.mean(axis=0), z.std(axis=0)
        sd[sd == 0] = 1.0
        return cls(med, True, lo, hi, mean, sd)

    def transform(self, x: np.ndarray) -> np.ndarray:
        from app.trader.classifier import impute

        z = impute(x, self.medians)
        if self.scaled:
            k = len(NUMERIC)
            z[:, :k] = np.clip(z[:, :k], self.clip_low, self.clip_high)
            z = (z - self.mean) / self.scale
        return z

    def to_json(self) -> dict:
        out = {"medians": self.medians.tolist(), "scaled": self.scaled}
        if self.scaled:
            out.update(clip_low=self.clip_low.tolist(), clip_high=self.clip_high.tolist(),
                       mean=self.mean.tolist(), scale=self.scale.tolist())  # fmt: skip
        return out


# --- models ---------------------------------------------------------------------------------------

FAMILIES = ("lightgbm", "logistic", "random_forest")


def grid(prereg: dict, family: str) -> list[dict]:
    import itertools

    g = prereg["models"][family]["grid"]
    keys = list(g)
    return [dict(zip(keys, values, strict=True)) for values in itertools.product(*g.values())]


class Fitted:
    def __init__(self, family, model, prep=None, rounds=None, audit=None):
        self.family, self.model, self.prep, self.rounds = family, model, prep, rounds
        self.audit = audit or {}

    def predict(self, x: np.ndarray) -> np.ndarray:
        if self.family == "lightgbm":
            return np.asarray(self.model.predict(x, num_iteration=self.rounds))
        return np.asarray(self.model.predict_proba(self.prep.transform(x)))


def lgbm_params(prereg: dict, cfg: dict) -> dict:
    fixed = dict(prereg["models"]["lightgbm"]["fixed"])
    fixed.pop("max_rounds")
    fixed.pop("early_stopping_rounds")
    return {**fixed, **cfg, "num_class": len(CLASSES), "seed": prereg["models"]["seed"]}


def lgbm_dataset(x: np.ndarray, lab: Labels, idx, names, reference=None):
    import lightgbm as lgb

    rows, y, w = expand(idx, lab)
    return lgb.Dataset(x[rows], label=y, weight=w, feature_name=names, reference=reference,
                       free_raw_data=False)  # fmt: skip


def fit_model(family: str, cfg: dict, x: np.ndarray, lab: Labels, idx, prereg: dict,
              rounds: int | None = None, names: list[str] | None = None) -> Fitted:  # fmt: skip
    """Fit one configuration on the traders ``idx`` only. LightGBM: early stopping on an inner
    split of ``idx`` unless ``rounds`` is given; the baselines' preprocessing is fitted on
    ``idx``."""
    idx = np.asarray(idx, dtype=int)
    names = names or input_columns()
    seed = prereg["models"]["seed"]
    if family == "lightgbm":
        import lightgbm as lgb
        from sklearn.model_selection import train_test_split

        params = lgbm_params(prereg, cfg)
        fixed = prereg["models"]["lightgbm"]["fixed"]
        if rounds is None:
            inner_tr, inner_va = train_test_split(idx, test_size=0.15, stratify=lab.strata()[idx],
                                                  random_state=seed)  # fmt: skip
            dtr = lgbm_dataset(x, lab, inner_tr, names)
            dva = lgbm_dataset(x, lab, inner_va, names, reference=dtr)
            booster = lgb.train(params, dtr, num_boost_round=fixed["max_rounds"], valid_sets=[dva],
                                callbacks=[lgb.early_stopping(fixed["early_stopping_rounds"],
                                                              verbose=False)])  # fmt: skip
            audit = {"fit_traders": np.sort(inner_tr), "early_stopping_traders": np.sort(inner_va)}
            return Fitted(family, booster, rounds=booster.best_iteration, audit=audit)
        booster = lgb.train(params, lgbm_dataset(x, lab, idx, names), num_boost_round=rounds)
        return Fitted(family, booster, rounds=rounds, audit={"fit_traders": idx})
    prep = Prep.fit(x[idx], scaled=(family == "logistic"))
    rows, y, w = expand(idx, lab)
    z = prep.transform(x[rows])
    if family == "logistic":
        from sklearn.linear_model import LogisticRegression

        # scikit-learn 1.10 deprecates C for alpha = 1 / C, which gives the same fit
        model = LogisticRegression(alpha=1.0 / cfg["C"], **prereg["models"]["logistic"]["fixed"])
    else:
        from sklearn.ensemble import RandomForestClassifier

        model = RandomForestClassifier(**prereg["models"]["random_forest"]["fixed"], **cfg,
                                       random_state=seed)  # fmt: skip
    model.fit(z, y, sample_weight=w)
    return Fitted(family, model, prep=prep, audit={"fit_traders": idx, "prep_traders": idx})


def run_cv(family: str, cfg: dict, x: np.ndarray, lab: Labels, folds, prereg: dict,
           names=None) -> dict:  # fmt: skip
    """Fold-wise weighted log loss, out-of-fold probabilities and LightGBM best iterations."""
    oof = np.zeros((len(lab), len(CLASSES)))
    losses, rounds, audits = [], [], []
    for tr, va in folds:
        fitted = fit_model(family, cfg, x, lab, tr, prereg, names=names)
        oof[va] = fitted.predict(x[va])
        losses.append(log_loss_soft(oof[va], lab.subset(va)))
        rounds.append(fitted.rounds)
        audits.append(fitted.audit)
    return {"losses": losses, "mean": float(np.mean(losses)), "oof": oof, "rounds": rounds,
            "audits": audits}  # fmt: skip


def choose_final(cv: dict[str, dict]) -> tuple[str, dict]:
    """LightGBM unless a baseline's mean CV log loss is lower by more than one standard error of
    the fold-wise difference; if both baselines qualify, the lower mean CV log loss."""
    lg = np.asarray(cv["lightgbm"]["losses"])
    tests = {}
    for base in ("logistic", "random_forest"):
        d = lg - np.asarray(cv[base]["losses"])
        se = float(np.std(d, ddof=1) / np.sqrt(len(d)))
        tests[base] = {"mean_difference": float(d.mean()), "se": se,
                       "qualifies": bool(d.mean() > se)}  # fmt: skip
    qualifying = [b for b in tests if tests[b]["qualifies"]]
    final = min(qualifying, key=lambda b: cv[b]["mean"]) if qualifying else "lightgbm"
    return final, tests


# --- calibration, OOD, output rule ----------------------------------------------------------------


def fit_calibrators(probs: np.ndarray, lab: Labels) -> list:
    """Isotonic per class (one-vs-rest) with the row weights, on the hold-out only."""
    from sklearn.isotonic import IsotonicRegression

    rows, y, w = expand(np.arange(len(lab)), lab)
    out = []
    for k in range(len(CLASSES)):
        iso = IsotonicRegression(y_min=0.0, y_max=1.0, increasing=True, out_of_bounds="clip")
        out.append(iso.fit(probs[rows, k], (y == k).astype(float), sample_weight=w))
    return out


def fit_ood(x_fit: np.ndarray, medians: np.ndarray, prereg: dict):
    """Isolation forest on the median-imputed fitting-part inputs; threshold = the 1st percentile
    of its scores there (its 99th percentile of anomaly)."""
    from sklearn.ensemble import IsolationForest

    from app.trader.classifier import impute

    z = impute(x_fit, medians)
    forest = IsolationForest(n_estimators=200, random_state=41006).fit(z)
    return forest, float(np.percentile(forest.score_samples(z), 1))


def fit_pipeline(x: np.ndarray, lab: Labels, prereg: dict, families=FAMILIES,
                 grids: dict | None = None, names=None, log=print) -> dict:  # fmt: skip
    """A4-A8 on TRAINING inputs only (validation is not an argument): hold-out split, CV of every
    configuration on the fitting part, selection, refit of each family's chosen configuration,
    isotonic calibration of the final model on the hold-out, the OOD model on the fitting part.
    ``audit`` records which traders each step saw (tests check them)."""
    hold_cfg, sel = prereg["holdout"], prereg["selection"]
    fit_idx, hold_idx = holdout_split(lab, hold_cfg["share"], hold_cfg["seed"])
    lab_fit = lab.subset(fit_idx)
    x_fit = x[fit_idx]
    folds = cv_folds(lab_fit, sel["folds"], sel["seed"])
    cv, chosen, results = {}, {}, {}
    for family in families:
        configs = (grids or {}).get(family) or grid(prereg, family)
        rows = []
        for cfg in configs:
            started = time.time()
            r = run_cv(family, cfg, x_fit, lab_fit, folds, prereg, names=names)
            rows.append({"config": cfg, **r})
            log(f"{family} {cfg} CV log loss {r['mean']:.4f} ({time.time() - started:.0f} s)")
        best = int(np.argmin([r["mean"] for r in rows]))
        results[family] = rows
        chosen[family] = rows[best]["config"]
        cv[family] = rows[best]
    final, tests = choose_final(cv) if set(FAMILIES) <= set(families) else (families[0], {})
    refits = {}
    for family in families:
        rounds = None
        if family == "lightgbm":
            rounds = int(round(float(np.mean(cv[family]["rounds"]))))
        refits[family] = fit_model(family, chosen[family], x_fit, lab_fit,
                                   np.arange(len(fit_idx)), prereg, rounds=rounds,
                                   names=names)  # fmt: skip
    p_hold = refits[final].predict(x[hold_idx])
    calibrators = fit_calibrators(p_hold, lab.subset(hold_idx))
    medians = Prep.fit(x_fit).medians
    ood, threshold = fit_ood(x_fit, medians, prereg)
    audit = {
        "fit_traders": fit_idx, "hold_traders": hold_idx,
        "cv_prep_traders": [fit_idx[a["prep_traders"]] for r in results.values() for row in r
                            for a in row["audits"] if "prep_traders" in a],
        "cv_fold_train": [fit_idx[tr] for tr, _ in folds],
        "cv_fold_valid": [fit_idx[va] for _, va in folds],
        "early_stopping_traders": [fit_idx[a["early_stopping_traders"]]
                                   for r in results.values() for row in r for a in row["audits"]
                                   if "early_stopping_traders" in a],
        "calibrator_traders": hold_idx, "ood_traders": fit_idx, "medians_traders": fit_idx,
    }  # fmt: skip
    return {
        "fit_idx": fit_idx, "hold_idx": hold_idx, "folds": folds, "results": results,
        "chosen": chosen, "cv": cv, "final": final, "tests": tests, "refits": refits,
        "calibrators": calibrators, "medians": medians, "ood": ood, "ood_threshold": threshold,
        "p_hold": p_hold, "audit": audit,
    }  # fmt: skip


# --- metrics --------------------------------------------------------------------------------------

LENGTH_BUCKETS = (("10-29", 10, 29), ("30-99", 30, 99), ("100-299", 100, 299),
                  ("300+", 300, 10**9))  # fmt: skip
ACCOUNT_BUCKETS = (("< 1,000", 0, 1000), ("1,000-4,999", 1000, 5000),
                   ("5,000-19,999", 5000, 20000), (">= 20,000", 20000, float("inf")))  # fmt: skip
SPREAD_BREAK = pd.Timestamp("2023-10-01")


def length_bucket(trades) -> np.ndarray:
    t = np.asarray(trades)
    out = np.full(len(t), "", dtype=object)
    for name, lo, hi in LENGTH_BUCKETS:
        out[(t >= lo) & (t <= hi)] = name
    return out


def account_bucket(size) -> np.ndarray:
    s = np.asarray(size, dtype=float)
    out = np.full(len(s), "", dtype=object)
    for name, lo, hi in ACCOUNT_BUCKETS:
        out[(s >= lo) & (s < hi)] = name
    return out


def macro_f1(probs: np.ndarray, lab: Labels) -> float:
    from sklearn.metrics import f1_score

    pure = lab.pure
    if not pure.any():
        return float("nan")
    return float(f1_score(lab.a[pure], probs[pure].argmax(axis=1), average="macro",
                          labels=list(range(len(CLASSES))), zero_division=0))  # fmt: skip


def confusion(probs: np.ndarray, lab: Labels) -> np.ndarray:
    from sklearn.metrics import confusion_matrix

    pure = lab.pure
    return confusion_matrix(lab.a[pure], probs[pure].argmax(axis=1),
                            labels=list(range(len(CLASSES))))  # fmt: skip


def top2_match(probs: np.ndarray, lab: Labels) -> np.ndarray:
    """Per blend: are its top-2 classes exactly its two archetypes?"""
    blend = ~lab.pure
    top2 = np.argsort(-probs[blend], axis=1)[:, :2]
    a, b = lab.a[blend], lab.b[blend]
    return ((top2[:, 0] == a) & (top2[:, 1] == b)) | ((top2[:, 0] == b) & (top2[:, 1] == a))


def ece_top(probs: np.ndarray, lab: Labels, bins: int = 10) -> float:
    """Top-label expected calibration error; the target is the label mass of the top class."""
    top = probs.argmax(axis=1)
    conf = probs[np.arange(len(top)), top]
    target = lab.mass()[np.arange(len(top)), top]
    edges = np.linspace(0, 1, bins + 1)
    which = np.clip(np.digitize(conf, edges[1:-1]), 0, bins - 1)
    total = 0.0
    for k in range(bins):
        m = which == k
        if m.any():
            total += m.mean() * abs(conf[m].mean() - target[m].mean())
    return float(total)


def reliability_rows(probs: np.ndarray, lab: Labels, stage: str, bins: int = 10) -> list[dict]:
    """Per bin: mean predicted probability and mean label mass, for the top label and per class."""
    edges = np.linspace(0, 1, bins + 1)
    mass = lab.mass()
    out = []
    top = probs.argmax(axis=1)
    series = {"top": (probs[np.arange(len(top)), top], mass[np.arange(len(top)), top])}
    for k, name in enumerate(CLASSES):
        series[name] = (probs[:, k], mass[:, k])
    for name, (p, y) in series.items():
        which = np.clip(np.digitize(p, edges[1:-1]), 0, bins - 1)
        for b in range(bins):
            m = which == b
            if m.any():
                out.append({"stage": stage, "series": name, "bin": b, "n": int(m.sum()),
                            "mean_predicted": round(float(p[m].mean()), 4),
                            "observed": round(float(y[m].mean()), 4)})  # fmt: skip
    return out


def confident_stats(probs: np.ndarray, ood: np.ndarray, lab: Labels,
                    threshold: float = 0.4) -> dict:  # fmt: skip
    top = probs.argmax(axis=1)
    low = probs.max(axis=1) < threshold
    unclear = low | ood
    conf = ~unclear
    pure_ok = lab.pure & (top == lab.a)
    blend_ok = ~lab.pure & ((top == lab.a) | (top == lab.b))
    out = {
        "traders": int(len(top)),
        "unclear_low_probability_share": float(low.mean()),
        "unclear_ood_share": float(ood.mean()),
        "unclear_share": float(unclear.mean()),
        "coverage": float(conf.mean()),
    }
    p, b = conf & lab.pure, conf & ~lab.pure
    out["confident_accuracy_pure"] = float(pure_ok[p].mean()) if p.any() else float("nan")
    out["confident_accuracy_blend"] = float(blend_ok[b].mean()) if b.any() else float("nan")
    return out


def summary_metrics(probs: np.ndarray, lab: Labels) -> dict:
    blend = ~lab.pure
    return {
        "traders": int(len(lab)),
        "pure": int(lab.pure.sum()),
        "blends": int(blend.sum()),
        "macro_f1_pure": macro_f1(probs, lab),
        "log_loss": log_loss_soft(probs, lab),
        "blend_log_loss": log_loss_soft(probs[blend], lab.subset(blend)) if blend.any()
        else float("nan"),
        "blend_top2_match": float(top2_match(probs, lab).mean()) if blend.any() else float("nan"),
    }  # fmt: skip


def by_group(probs: np.ndarray, lab: Labels, groups, order=None) -> list[dict]:
    groups = np.asarray(groups, dtype=object)
    names = order or sorted(set(groups.tolist()))
    out = []
    for g in names:
        m = groups == g
        if m.any():
            out.append({"group": g, **summary_metrics(probs[m], lab.subset(m))})
    return out


def unclear_curve(probs: np.ndarray, ood: np.ndarray, lab: Labels,
                  thresholds=None) -> list[dict]:  # fmt: skip
    thresholds = np.round(np.arange(0.20, 0.91, 0.05), 2) if thresholds is None else thresholds
    return [{"threshold": float(t), **confident_stats(probs, ood, lab, float(t))}
            for t in thresholds]  # fmt: skip


# --- unsupervised check (A10) ---------------------------------------------------------------------


def unsupervised_check(x: np.ndarray, archetype: np.ndarray, prereg: dict) -> dict:
    """PCA and t-SNE projections, k-means (k = 8) with the adjusted Rand index against the
    archetype, the cluster x archetype table and the silhouette score, on standardised inputs."""
    from sklearn.cluster import KMeans
    from sklearn.decomposition import PCA
    from sklearn.manifold import TSNE
    from sklearn.metrics import adjusted_rand_score, silhouette_score

    u = prereg["unsupervised"]
    z = Prep.fit(x, scaled=True).transform(x)
    pca = PCA(n_components=2, random_state=0).fit(z)
    tsne = TSNE(n_components=2, perplexity=u["tsne"]["perplexity"], init=u["tsne"]["init"],
                random_state=u["tsne"]["seed"]).fit_transform(z)  # fmt: skip
    km = KMeans(n_clusters=u["kmeans"]["k"], n_init=u["kmeans"]["n_init"],
                random_state=u["kmeans"]["seed"]).fit(z)  # fmt: skip
    table = pd.crosstab(
        pd.Series(km.labels_, name="cluster"),
        pd.Series(np.asarray(CLASSES)[archetype], name="archetype"),
    )
    return {
        "pca": pca.transform(z), "pca_explained": pca.explained_variance_ratio_.tolist(),
        "tsne": tsne, "clusters": km.labels_, "table": table.reindex(columns=list(CLASSES),
                                                                     fill_value=0),
        "ari": float(adjusted_rand_score(archetype, km.labels_)),
        "silhouette": float(silhouette_score(z, km.labels_)),
    }  # fmt: skip


# --- reported analyses ----------------------------------------------------------------------------


def per_class_f1(probs: np.ndarray, lab: Labels) -> dict:
    from sklearn.metrics import f1_score

    pure = lab.pure
    f1 = f1_score(lab.a[pure], probs[pure].argmax(axis=1), average=None,
                  labels=list(range(len(CLASSES))), zero_division=0)  # fmt: skip
    return dict(zip(CLASSES, (float(v) for v in f1), strict=True))


def learning_curve(x_fit: np.ndarray, lab_fit: Labels, folds, family: str, cfg: dict,
                   prereg: dict, fractions=(0.10, 0.25, 0.50, 0.75, 1.0),
                   seed: int = 41007) -> list[dict]:  # fmt: skip
    from sklearn.model_selection import train_test_split

    out = []
    strata = lab_fit.strata()
    for frac in fractions:
        losses = []
        for tr, va in folds:
            sub = tr if frac >= 1.0 else np.sort(train_test_split(
                tr, train_size=frac, stratify=strata[tr], random_state=seed)[0])  # fmt: skip
            fitted = fit_model(family, cfg, x_fit, lab_fit, sub, prereg)
            losses.append(log_loss_soft(fitted.predict(x_fit[va]), lab_fit.subset(va)))
        out.append({"fraction": frac, "training_traders": int(round(frac * np.mean(
            [len(tr) for tr, _ in folds]))), "cv_log_loss": float(np.mean(losses)),
            "cv_log_loss_se": float(np.std(losses, ddof=1) / np.sqrt(len(losses)))})  # fmt: skip
    return out


def ablation(x: np.ndarray, det: np.ndarray, lab: Labels, fp: dict, prereg: dict) -> dict:
    """A11: the final family and configuration with the detector strengths and flags added,
    the same folds, refit and hold-out calibration. Reported only; never committed."""
    family, cfg = fp["final"], fp["chosen"][fp["final"]]
    det = det if family == "lightgbm" else np.nan_to_num(det, nan=0.0)
    xa = np.hstack([x, det])
    names = input_columns() + DETECTOR_COLUMNS
    fit_idx, hold_idx = fp["fit_idx"], fp["hold_idx"]
    lab_fit = lab.subset(fit_idx)
    r = run_cv(family, cfg, xa[fit_idx], lab_fit, fp["folds"], prereg, names=names)
    rounds = int(round(float(np.mean(r["rounds"])))) if family == "lightgbm" else None
    refit = fit_model(family, cfg, xa[fit_idx], lab_fit, np.arange(len(fit_idx)), prereg,
                      rounds=rounds, names=names)  # fmt: skip
    cal = fit_calibrators(refit.predict(xa[hold_idx]), lab.subset(hold_idx))
    return {"cv": r, "refit": refit, "calibrators": cal, "names": names}


def importance(fitted: Fitted, x_val: np.ndarray, names: list[str]) -> dict:
    """LightGBM gain importance and mean |SHAP| per class (LightGBM's TreeSHAP, pred_contrib)."""
    gain = fitted.model.feature_importance(importance_type="gain", iteration=fitted.rounds)
    contrib = np.asarray(fitted.model.predict(x_val, num_iteration=fitted.rounds,
                                              pred_contrib=True))  # fmt: skip
    k = len(names) + 1
    shap = {c: np.abs(contrib[:, i * k:(i + 1) * k - 1]).mean(axis=0)
            for i, c in enumerate(CLASSES)}  # fmt: skip
    return {"gain": dict(zip(names, (float(g) for g in gain), strict=True)),
            "shap": {c: dict(zip(names, (float(v) for v in s), strict=True))
                     for c, s in shap.items()}}  # fmt: skip


# --- committed artefacts --------------------------------------------------------------------------


def save_models(folder: Path, fp: dict, prereg: dict, extra: dict) -> dict:
    """Write ONLY the final model, its calibrator, the OOD model, the preprocessing and the input
    list (in the manifest) to ``folder``, each with its SHA-256 in manifest.json."""
    import platform

    import joblib
    import lightgbm
    import sklearn

    from app.trader.classifier import UNCLEAR_BELOW, inputs_sha256, sha256_file

    folder.mkdir(parents=True, exist_ok=True)
    final = fp["final"]
    fitted = fp["refits"][final]
    roles = {"calibrator": "calibrator.joblib", "ood": "ood.joblib",
             "preprocessing": "preprocessing.json"}  # fmt: skip
    if final == "lightgbm":
        roles["model"] = "model_lightgbm.txt"
        fitted.model.save_model(str(folder / roles["model"]), num_iteration=fitted.rounds)
        prep = {"medians": fp["medians"].tolist(), "scaled": False}
    else:
        roles["model"] = f"model_{final}.joblib"
        joblib.dump(fitted.model, folder / roles["model"], compress=3)
        prep = fitted.prep.to_json()
        prep["medians"] = fp["medians"].tolist() if not prep["scaled"] else prep["medians"]
    joblib.dump(fp["calibrators"], folder / roles["calibrator"], compress=3)
    joblib.dump(fp["ood"], folder / roles["ood"], compress=3)
    (folder / roles["preprocessing"]).write_text(json.dumps(prep, indent=1) + "\n",
                                                 encoding="utf-8", newline="\n")  # fmt: skip
    manifest = {
        "model_id": "trader-type-v1",
        "preregistration": prereg["preregistration"]["id"],
        "preregistration_sha256": PREREG_E4A_SHA256,
        "dataset": DATASET,
        "score_config_sha256": prereg["preregistration"]["score_config_sha256"],
        "family": final,
        "config": fp["chosen"][final],
        "rounds": fitted.rounds if final == "lightgbm" else None,
        "classes": list(CLASSES),
        "inputs": input_columns(),
        "inputs_sha256": inputs_sha256(),
        "unclear_below": UNCLEAR_BELOW,
        "ood_threshold": fp["ood_threshold"],
        "min_trades": MIN_TRADES,
        "versions": {
            "python": platform.python_version(),
            "lightgbm": lightgbm.__version__,
            "scikit-learn": sklearn.__version__,
            "joblib": joblib.__version__,
            "numpy": np.__version__,
        },  # fmt: skip
        "roles": roles,
        "files": {name: sha256_file(folder / name) for name in roles.values()},
        **extra,
    }
    path = folder / "manifest.json"
    path.write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8", newline="\n")
    return {"manifest_sha256": sha256_file(path),
            "sizes": {p.name: p.stat().st_size for p in sorted(folder.iterdir())
                      if p.is_file()}}  # fmt: skip


# --- fit command ----------------------------------------------------------------------------------


def _jsonable(o):
    if isinstance(o, dict):
        return {str(k): _jsonable(v) for k, v in o.items()}
    if isinstance(o, list | tuple):
        return [_jsonable(v) for v in o]
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.floating):
        return float(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    return o


def cmd_fit(private: Path, models_dir: Path | None = None) -> dict:
    import joblib

    from app.trader.classifier import MODELS_DIR, calibrate, impute

    prereg = load_prereg()
    out = dataset_dir(private) / "e4a"
    (out / "models").mkdir(parents=True, exist_ok=True)
    log_path = out / "fit.log"

    def log(msg: str) -> None:
        with log_path.open("a", encoding="utf-8") as fh:
            fh.write(f"{time.strftime('%H:%M:%S')}  {msg}\n")

    rebuild = json.loads((out / "rebuild_summary.json").read_text(encoding="utf-8"))
    if any(v["cells_differing_from_e3b"] for v in rebuild.values()):
        raise SystemExit("the rebuilt features differ from E3b's; stop")
    tr = load_split(private, "train")
    lab = Labels.from_meta(tr["meta"])
    x = tr["X"].to_numpy()
    log(f"training: {len(lab)} classifiable traders, {tr['insufficient']} insufficient")
    fp = fit_pipeline(x, lab, prereg, log=log)
    final = fp["final"]
    log(f"final family: {final}; tests {fp['tests']}")
    fit_idx, hold_idx = fp["fit_idx"], fp["hold_idx"]
    lab_fit = lab.subset(fit_idx)

    # reported analyses on training (before validation is read)
    lc = learning_curve(x[fit_idx], lab_fit, fp["folds"], final, fp["chosen"][final], prereg)
    log("learning curve done")
    ab = ablation(x, tr["det"].to_numpy(), lab, fp, prereg)
    log(f"ablation CV log loss {ab['cv']['mean']:.4f}")
    oof = fp["cv"][final]["oof"]
    meta_fit = tr["meta"].iloc[fit_idx].reset_index(drop=True)

    # validation, evaluated once
    va = load_split(private, "validation")
    lv = Labels.from_meta(va["meta"])
    xv = va["X"].to_numpy()
    raw = {f: fp["refits"][f].predict(xv) for f in FAMILIES}
    cal = calibrate(raw[final], fp["calibrators"])
    ood = fp["ood"].score_samples(impute(xv, fp["medians"])) < fp["ood_threshold"]
    ab_val_raw = ab["refit"].predict(
        np.hstack(
            [
                xv,
                va["det"].to_numpy()
                if final == "lightgbm"
                else np.nan_to_num(va["det"].to_numpy()),
            ]
        )
    )
    ab_val = calibrate(ab_val_raw, ab["calibrators"])
    log("validation evaluated")

    meta_v = va["meta"]
    length = length_bucket(meta_v.trades)
    order_len = [b[0] for b in LENGTH_BUCKETS]
    ends = np.where(pd.to_datetime(meta_v.history_end) < SPREAD_BREAK, "ends before 2023-10-01",
                    "ends on or after 2023-10-01")  # fmt: skip
    results = {
        "rebuild": rebuild,
        "traders": {
            "train_classifiable": len(lab),
            "train_insufficient": tr["insufficient"],
            "fitting_part": len(fit_idx),
            "hold_out": len(hold_idx),
            "validation_classifiable": len(lv),
            "validation_insufficient": va["insufficient"],
        },  # fmt: skip
        "cv": {
            f: [
                {
                    "config": r["config"],
                    "losses": r["losses"],
                    "mean": r["mean"],
                    "se": float(np.std(r["losses"], ddof=1) / np.sqrt(len(r["losses"]))),
                    "rounds": r["rounds"],
                }
                for r in fp["results"][f]
            ]
            for f in FAMILIES
        },
        "chosen": fp["chosen"],
        "final": final,
        "selection_tests": fp["tests"],
        "final_rounds": fp["refits"]["lightgbm"].rounds,
        "validation": {f: summary_metrics(raw[f], lv) for f in FAMILIES},
        "validation_final_calibrated": summary_metrics(cal, lv),
        "validation_per_class_f1": {f: per_class_f1(raw[f], lv) for f in FAMILIES}
        | {"final_calibrated": per_class_f1(cal, lv)},
        "calibration": {
            "log_loss_before": log_loss_soft(raw[final], lv),
            "log_loss_after": log_loss_soft(cal, lv),
            "ece_top_before": ece_top(raw[final], lv),
            "ece_top_after": ece_top(cal, lv),
            "hold_out_log_loss_before": log_loss_soft(fp["p_hold"], lab.subset(hold_idx)),
        },
        "by_length": {
            "final_calibrated": by_group(cal, lv, length, order_len),
            "final_raw": by_group(raw[final], lv, length, order_len),
        },
        "confident": confident_stats(cal, ood, lv),
        "confident_by_length": [
            {
                "group": g,
                **confident_stats(cal[length == g], ood[length == g], lv.subset(length == g)),
            }
            for g in order_len
        ],
        "ood_share_fitting_part": 0.01,
        "bias": {
            "regime": by_group(cal, lv, meta_v.regime),
            "account_size": by_group(
                cal, lv, account_bucket(meta_v.account_size), [b[0] for b in ACCOUNT_BUCKETS]
            ),
            "sizing": by_group(cal, lv, meta_v.sizing),
            "spread_break": by_group(cal, lv, ends),
            "start_year": by_group(oof, lab_fit, meta_fit.start_year.astype(str))
            + by_group(raw[final], lv, meta_v.start_year.astype(str)),
        },
        "learning_curve": lc,
        "ablation": {
            "cv_log_loss": ab["cv"]["mean"],
            "cv_losses": ab["cv"]["losses"],
            "cv_log_loss_main": fp["cv"][final]["mean"],
            "validation": summary_metrics(ab_val, lv),
            "validation_main": summary_metrics(cal, lv),
            "per_class_f1": per_class_f1(ab_val, lv),
            "per_class_f1_main": per_class_f1(cal, lv),
        },
    }
    if final == "lightgbm":
        results["importance"] = importance(fp["refits"][final], xv, input_columns())
    sizes = save_models(models_dir or MODELS_DIR, fp, prereg, {
        "training": {"fitting_traders": len(fit_idx), "hold_out_traders": len(hold_idx),
                     "rebuilt_table_sha256": {k: v["table_sha256"] for k, v in rebuild.items()}},
    })  # fmt: skip
    results["committed"] = sizes
    # private artefacts: baselines and ablation (never committed), predictions, tables
    for f in FAMILIES:
        if f != final:
            joblib.dump(fp["refits"][f].model, out / "models" / f"{f}.joblib", compress=3)
    joblib.dump({"model": ab["refit"].model.model_to_string() if final == "lightgbm"
                 else ab["refit"].model, "calibrators": ab["calibrators"]},
                out / "models" / "ablation.joblib", compress=3)  # fmt: skip
    pred = meta_v.drop(columns=["first", "second"]).assign(
        length=length, ood=ood, unclear=(cal.max(axis=1) < 0.4) | ood
    )
    for f in FAMILIES:
        for k, c in enumerate(CLASSES):
            pred[f"p_{f}_{c}"] = raw[f][:, k]
    for k, c in enumerate(CLASSES):
        pred[f"p_cal_{c}"] = cal[:, k]
        pred[f"p_ablation_{c}"] = ab_val[:, k]
        pred[f"y_{c}"] = lv.mass()[:, k]
    pred.to_parquet(out / "validation_predictions.parquet", index=False)
    split = pd.DataFrame({"trader_id": tr["meta"].trader_id, "part": "fitting"})
    split.loc[hold_idx, "part"] = "hold_out"
    split.to_parquet(out / "train_split.parquet", index=False)
    results["reliability"] = (reliability_rows(raw[final], lv, "before")
                              + reliability_rows(cal, lv, "after"))  # fmt: skip
    results["unclear_curve"] = unclear_curve(cal, ood, lv)
    results["confusion"] = {f: confusion(raw[f], lv).tolist() for f in FAMILIES}
    results["confusion"]["final_calibrated"] = confusion(cal, lv).tolist()
    results["confusion_by_length"] = {g: confusion(cal[length == g], lv.subset(length == g))
                                      .tolist() for g in order_len}  # fmt: skip
    results["blend_by_weight"] = blend_by_weight(cal, lv)
    (out / "results.json").write_text(json.dumps(_jsonable(results), indent=1), encoding="utf-8")
    log("done")
    return results


def blend_by_weight(probs: np.ndarray, lab: Labels) -> list[dict]:
    blend = ~lab.pure
    larger = np.maximum(lab.w[blend], 1 - lab.w[blend])
    match = top2_match(probs, lab)
    out = []
    for lo, hi in ((0.50, 0.55), (0.55, 0.60), (0.60, 0.65), (0.65, 0.7000001)):
        m = (larger >= lo) & (larger < hi)
        out.append(
            {
                "weight_bin": f"[{lo:.2f}, {min(hi, 0.70):.2f}{']' if hi > 0.7 else ')'}",
                "blends": int(m.sum()),
                "top2_match": float(match[m].mean()) if m.any() else float("nan"),
            }
        )
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["rebuild", "fit"])
    parser.add_argument("--processes", type=int, default=12)
    args = parser.parse_args(argv)
    load_prereg()
    private = private_dir()
    if args.command == "rebuild":
        cmd_rebuild(private, args.processes)
    else:
        cmd_fit(private)
    return 0


if __name__ == "__main__":
    sys.exit(main())
