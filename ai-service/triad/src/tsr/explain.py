"""Turn a model into readable knowledge (user goal: build rule-based strategies from what models learn).

shap_summary   mean |SHAP| per feature (LightGBM pred_contrib) and the direction of each feature's effect
dependence     outcome rate by quantile bin of a feature (what the data says, model-free)
distill_tree   a shallow decision tree fitted to the label on the LEARNING years → readable rules + leaf statistics
error_profile  where the model is confidently wrong: feature medians of high-score losers vs high-score winners
Everything here must be run on learning years only; rules are then tested on later years.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.tree import DecisionTreeClassifier, _tree


def shap_summary(model, X: pd.DataFrame, top: int = 15) -> pd.DataFrame:
    contrib = model.booster_.predict(X, pred_contrib=True)[:, :-1]
    imp = np.abs(contrib).mean(0)
    corr = [np.corrcoef(X.iloc[:, j].fillna(X.iloc[:, j].median()), contrib[:, j])[0, 1]
            if X.iloc[:, j].nunique() > 1 else np.nan for j in range(X.shape[1])]
    out = pd.DataFrame({"feature": X.columns, "mean_abs_shap": imp, "effect_direction": np.sign(corr)})
    out["effect"] = np.where(out.effect_direction > 0, "higher → more likely", "higher → less likely")
    return out.sort_values("mean_abs_shap", ascending=False).head(top).drop(columns="effect_direction")


def dependence(X: pd.DataFrame, y: np.ndarray, feature: str, bins: int = 5) -> pd.DataFrame:
    q = pd.qcut(X[feature].rank(method="first"), bins, labels=False)
    g = pd.DataFrame({"bin": q, "x": X[feature], "y": y}).groupby("bin")
    return pd.DataFrame({"from": g.x.min(), "to": g.x.max(), "n": g.y.size(), "rate": g.y.mean()})


def distill_tree(X: pd.DataFrame, y: np.ndarray, depth: int = 3, min_leaf_share: float = 0.03,
                 value: np.ndarray | None = None) -> tuple[str, pd.DataFrame]:
    """Shallow tree on the label. Returns readable rules and a leaf table (n, hit rate, mean of `value` e.g. net R)."""
    Xf = X.fillna(X.median())
    tree = DecisionTreeClassifier(max_depth=depth, min_samples_leaf=max(50, int(min_leaf_share * len(X))),
                                  random_state=0).fit(Xf, y)
    t = tree.tree_
    names = X.columns
    leaves = []

    def walk(node, conds):
        if t.feature[node] == _tree.TREE_UNDEFINED:
            leaves.append((node, " AND ".join(conds) if conds else "(all)"))
            return
        f, thr = names[t.feature[node]], t.threshold[node]
        walk(t.children_left[node], conds + [f"{f} ≤ {thr:.3g}"])
        walk(t.children_right[node], conds + [f"{f} > {thr:.3g}"])

    walk(0, [])
    leaf_of = tree.apply(Xf)
    rows = []
    for node, rule in leaves:
        m = leaf_of == node
        rows.append({"leaf": int(node), "rule": rule, "n": int(m.sum()), "share": m.mean(), "hit_rate": y[m].mean(),
                     "mean_value": value[m].mean() if value is not None else np.nan})
    tab = pd.DataFrame(rows).sort_values("hit_rate", ascending=False)
    text = "\n".join(f"- {r.rule}  → hit {r.hit_rate:.1%} (n={r.n}" +
                     (f", avg R {r.mean_value:+.3f})" if value is not None else ")") for r in tab.itertuples())
    return text, tab


def error_profile(X: pd.DataFrame, y: np.ndarray, score: np.ndarray, top_share: float = 0.05,
                  feats: list[str] | None = None) -> pd.DataFrame:
    thr = np.quantile(score, 1 - top_share)
    hi = score >= thr
    w, l = hi & (y == 1), hi & (y == 0)
    cols = feats or list(X.columns)
    return pd.DataFrame({"winners_median": X.loc[w, cols].median(), "losers_median": X.loc[l, cols].median(),
                         "all_median": X[cols].median()})
