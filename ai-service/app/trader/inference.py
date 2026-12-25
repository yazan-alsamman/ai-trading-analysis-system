"""Pure-numpy inference for the trader models (step E4b, part 0): no lightgbm and no scikit-learn
at run time. Each model is read from a versioned JSON export of the trained library model; the
exporter is the developer tool ``export_runtime.py`` (outside app/) and its equivalence proof
(every training and validation trader, within 1e-9) is recorded in
docs/trader/model_card_classifier.md.

    GradientBoostedTrees  LightGBM's dumped trees: numerical splits ``x <= threshold`` with
                          LightGBM's missing-value rules (NumericalDecision in LightGBM's tree.h);
                          the raw score of class k is the sum of its trees' leaves, then softmax
    Isotonic              scikit-learn's IsotonicRegression(out_of_bounds="clip"): linear
                          interpolation between its stored thresholds, held at the ends
    IsolationForest       scikit-learn's score_samples: inputs cast to float32 as scikit-learn
                          does, path length per tree = depth of the leaf + c(samples at the leaf)
                          - 1, score = -2 ** (-total / (trees x c(max_samples)))
    Logistic              a binary L2 logistic regression from coefficients and its scaling

Every tree is packed into one node table (leaves point to themselves), so a batch of rows walks
all trees at once, one level per step.
"""

from __future__ import annotations

import numpy as np

# LightGBM's missing-value types for a numerical split
MISSING_NONE, MISSING_ZERO, MISSING_NAN = 0, 1, 2
ZERO_THRESHOLD = 1e-35  # LightGBM's kZeroThreshold
ROW_CHUNK = 512


class _PackedTrees:
    """Many binary trees in one table. ``trees``: dicts with node arrays ``left``, ``right``
    (-1 at a leaf), ``feature``, ``threshold`` and ``value`` (used at leaves only)."""

    def __init__(self, trees: list[dict], extra: tuple[str, ...] = ()) -> None:
        offsets, n = [], 0
        for t in trees:
            offsets.append(n)
            n += len(t["left"])
        self.roots = np.asarray(offsets, dtype=np.int64)
        left = np.empty(n, dtype=np.int64)
        right = np.empty(n, dtype=np.int64)
        self.feature = np.zeros(n, dtype=np.int64)
        self.threshold = np.zeros(n, dtype=float)
        self.value = np.zeros(n, dtype=float)
        self.extra = {name: np.zeros(n, dtype=np.int64) for name in extra}
        depth = 0
        for start, t in zip(offsets, trees, strict=True):
            idx = np.arange(start, start + len(t["left"]))
            lt, rt = np.asarray(t["left"]), np.asarray(t["right"])
            leaf = lt < 0
            left[idx] = np.where(leaf, idx, lt + start)
            right[idx] = np.where(leaf, idx, rt + start)
            self.feature[idx] = np.where(leaf, 0, np.asarray(t["feature"]))
            self.threshold[idx] = np.where(leaf, 0.0, np.asarray(t["threshold"], dtype=float))
            self.value[idx] = np.asarray(t["value"], dtype=float)
            for name in extra:
                self.extra[name][idx] = np.asarray(t[name], dtype=np.int64)
            depth = max(depth, int(t["depth"]))
        self.left, self.right, self.depth = left, right, depth

    def leaves(self, x: np.ndarray, go_left) -> np.ndarray:
        """Leaf node index per (row, tree). ``go_left(values, nodes)`` -> bool array."""
        node = np.broadcast_to(self.roots, (x.shape[0], len(self.roots))).copy()
        rows = np.arange(x.shape[0])[:, None]
        for _ in range(self.depth):
            values = x[rows, self.feature[node]]
            node = np.where(go_left(values, node), self.left[node], self.right[node])
        return node


def _chunks(x: np.ndarray):
    for start in range(0, x.shape[0], ROW_CHUNK):
        yield x[start : start + ROW_CHUNK]


class GradientBoostedTrees:
    """A LightGBM multiclass (softmax) model from its JSON export."""

    def __init__(self, spec: dict) -> None:
        if spec.get("format") != "trader-gbdt/1":
            raise ValueError("unknown tree-model format")
        self.num_class = int(spec["num_class"])
        self.num_features = int(spec["num_features"])
        trees = spec["trees"]
        self.tree_class = np.asarray([t["class"] for t in trees], dtype=np.int64)
        self.packed = _PackedTrees(trees, extra=("missing", "default_left"))

    def _go_left(self, values: np.ndarray, node: np.ndarray) -> np.ndarray:
        missing = self.packed.extra["missing"][node]
        default_left = self.packed.extra["default_left"][node].astype(bool)
        threshold = self.packed.threshold[node]
        nan = np.isnan(values)
        # a NaN is read as 0.0 unless the split's missing type is NaN
        filled = np.where(nan & (missing != MISSING_NAN), 0.0, values)
        is_missing = ((missing == MISSING_ZERO) & (np.abs(filled) <= ZERO_THRESHOLD)) | (
            (missing == MISSING_NAN) & nan
        )
        with np.errstate(invalid="ignore"):
            below = filled <= threshold
        return np.where(is_missing, default_left, below)

    def raw_scores(self, x: np.ndarray) -> np.ndarray:
        x = np.atleast_2d(np.asarray(x, dtype=float))
        if x.shape[1] != self.num_features:
            raise ValueError("wrong number of inputs")
        out = np.zeros((x.shape[0], self.num_class))
        for start, part in zip(range(0, x.shape[0], ROW_CHUNK), _chunks(x), strict=True):
            leaf_values = self.packed.value[self.packed.leaves(part, self._go_left)]
            for k in range(self.num_class):
                out[start : start + len(part), k] = leaf_values[:, self.tree_class == k].sum(axis=1)
        return out

    def predict_proba(self, x: np.ndarray) -> np.ndarray:
        raw = self.raw_scores(x)
        e = np.exp(raw - raw.max(axis=1, keepdims=True))
        return e / e.sum(axis=1, keepdims=True)


class Isotonic:
    """One isotonic map: values below the first threshold take the first level, above the last
    the last level, linear in between (scikit-learn's out_of_bounds="clip")."""

    def __init__(self, spec: dict) -> None:
        self.x = np.asarray(spec["x"], dtype=float)
        self.y = np.asarray(spec["y"], dtype=float)

    def predict(self, values: np.ndarray) -> np.ndarray:
        return np.interp(np.asarray(values, dtype=float), self.x, self.y)


class IsolationForest:
    """scikit-learn's IsolationForest.score_samples from its JSON export."""

    def __init__(self, spec: dict) -> None:
        if spec.get("format") != "trader-iforest/1":
            raise ValueError("unknown isolation-forest format")
        self.num_features = int(spec["num_features"])
        self.denominator = float(spec["denominator"])
        trees = spec["trees"]
        # a tree that saw a feature subset reads columns through its own index list
        self.features = [np.asarray(t["features"], dtype=np.int64) for t in trees]
        remapped = [
            {**t, "feature": np.where(np.asarray(t["left"]) < 0, 0, f[np.asarray(t["feature"])])}
            for t, f in zip(trees, self.features, strict=True)
        ]
        self.packed = _PackedTrees(remapped, extra=("missing_left",))

    def _go_left(self, values: np.ndarray, node: np.ndarray) -> np.ndarray:
        nan = np.isnan(values)
        with np.errstate(invalid="ignore"):
            below = values <= self.packed.threshold[node]
        return np.where(nan, self.packed.extra["missing_left"][node].astype(bool), below)

    def score_samples(self, x: np.ndarray) -> np.ndarray:
        x = np.atleast_2d(np.asarray(x, dtype=float))
        if x.shape[1] != self.num_features:
            raise ValueError("wrong number of inputs")
        # scikit-learn validates the input as float32 and compares it with float64 thresholds
        x = x.astype(np.float32).astype(np.float64)
        depths = np.zeros(x.shape[0])
        for start, part in zip(range(0, x.shape[0], ROW_CHUNK), _chunks(x), strict=True):
            leaf_values = self.packed.value[self.packed.leaves(part, self._go_left)]
            # trees added one at a time, in order, as scikit-learn accumulates them
            acc = np.zeros(len(part))
            for j in range(leaf_values.shape[1]):
                acc += leaf_values[:, j]
            depths[start : start + len(part)] = acc
        if self.denominator == 0:
            return -np.ones_like(depths)
        return -(2.0 ** (-depths / self.denominator))


class Logistic:
    """A binary logistic regression: impute -> clip -> standardise -> sigmoid(b + d + w.z), where d
    is an optional intercept offset (0 unless the file sets ``intercept_offset``)."""

    def __init__(self, spec: dict) -> None:
        if spec.get("format") != "trader-logistic/1":
            raise ValueError("unknown logistic format")
        self.medians = np.asarray(spec["medians"], dtype=float)
        self.numeric = int(spec["numeric"])
        self.clip_low = np.asarray(spec["clip_low"], dtype=float)
        self.clip_high = np.asarray(spec["clip_high"], dtype=float)
        self.mean = np.asarray(spec["mean"], dtype=float)
        self.scale = np.asarray(spec["scale"], dtype=float)
        self.coef = np.asarray(spec["coef"], dtype=float)
        self.intercept = float(spec["intercept"])
        # E4c: one additive log-odds offset fitted after the model (0 when the file has none)
        self.offset = float(spec.get("intercept_offset", 0.0))

    def transform(self, x: np.ndarray) -> np.ndarray:
        z = np.array(np.atleast_2d(x), dtype=float, copy=True)
        k = self.numeric
        block = z[:, :k]
        nan = np.isnan(block)
        block[nan] = np.broadcast_to(self.medians, block.shape)[nan]
        z[:, :k] = np.clip(block, self.clip_low, self.clip_high)
        return (z - self.mean) / self.scale

    def decision(self, x: np.ndarray) -> np.ndarray:
        return self.transform(x) @ self.coef + self.intercept + self.offset

    def predict_proba(self, x: np.ndarray) -> np.ndarray:
        """P(class 1) per row."""
        d = self.decision(x)
        e = np.exp(-np.abs(d))
        return np.where(d >= 0, 1.0 / (1.0 + e), e / (1.0 + e))
