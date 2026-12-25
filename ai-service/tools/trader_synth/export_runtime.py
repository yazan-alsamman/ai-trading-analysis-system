"""Step E4b, part 0: export the E4a classifier to versioned JSON for the pure-numpy run time
(app/trader/inference.py) and prove the numpy outputs equal the libraries' on every training and
validation trader.

    python -m tools.trader_synth.export_runtime export   # the JSON files and the runtime manifest
    python -m tools.trader_synth.export_runtime prove    # needs TRADER_ANALYSIS_PRIVATE_DIR

The E4a files (model_lightgbm.txt, calibrator.joblib, ood.joblib, preprocessing.json,
manifest.json) are read, never changed. This tool needs lightgbm and scikit-learn (the
trader-train extra); the run time needs neither. The test split is not read (read_table refuses
it).
"""

from __future__ import annotations

import argparse
import json
import platform
import sys
from pathlib import Path

import numpy as np

from app.trader.classifier import (
    CLASSES,
    MANIFEST_SHA256,
    MIN_TRADES,
    MODELS_DIR,
    RUNTIME_FILES,
    calibrate,
    decide,
    impute,
    inputs_sha256,
    sha256_file,
)
from app.trader.inference import (
    MISSING_NAN,
    MISSING_NONE,
    MISSING_ZERO,
    GradientBoostedTrees,
    IsolationForest,
    Isotonic,
)

TOLERANCE = 1e-9
MISSING_CODES = {"None": MISSING_NONE, "Zero": MISSING_ZERO, "NaN": MISSING_NAN}
SPLITS = ("train", "validation")


def write_json(path: Path, data: dict) -> str:
    """Compact, sorted, LF; floats as Python's shortest round-trip repr (exact)."""
    path.write_text(json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n",
                    encoding="utf-8", newline="\n")  # fmt: skip
    return sha256_file(path)


# --- library models ------------------------------------------------------------------------------


def load_library(folder: Path = MODELS_DIR) -> dict:
    """The E4a models through their libraries, after checking every E4a hash."""
    import joblib
    import lightgbm as lgb

    if sha256_file(folder / "manifest.json") != MANIFEST_SHA256:
        raise ValueError("the E4a manifest does not match its recorded SHA-256")
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    for name, digest in manifest["files"].items():
        if sha256_file(folder / name) != digest:
            raise ValueError(f"{name} does not match the E4a manifest")
    roles = manifest["roles"]
    return {
        "manifest": manifest,
        "booster": lgb.Booster(model_file=str(folder / roles["model"])),
        "calibrators": joblib.load(folder / roles["calibrator"]),
        "ood": joblib.load(folder / roles["ood"]),
        "medians": np.asarray(
            json.loads((folder / roles["preprocessing"]).read_text(encoding="utf-8"))["medians"]
        ),
    }


# --- exports -------------------------------------------------------------------------------------


def export_lightgbm(booster) -> dict:
    """LightGBM's dumped trees as node arrays (pre-order; -1 children mark a leaf)."""
    dump = booster.dump_model()
    if dump["objective"].split()[0] != "multiclass":
        raise ValueError("only the multiclass softmax objective is exported")
    k = int(dump["num_tree_per_iteration"])
    trees = []
    for i, info in enumerate(dump["tree_info"]):
        nodes: dict[str, list] = {n: [] for n in ("left", "right", "feature", "threshold",
                                                   "value", "missing", "default_left")}  # fmt: skip
        depth = 0

        def add(node: dict, level: int, nodes=nodes) -> int:
            nonlocal depth
            idx = len(nodes["left"])
            for key in nodes:
                nodes[key].append(0)
            if "split_feature" not in node:
                depth = max(depth, level)
                nodes["left"][idx] = nodes["right"][idx] = -1
                nodes["value"][idx] = float(node["leaf_value"])
                return idx
            if node["decision_type"] != "<=":
                raise ValueError("only numerical splits are exported")
            nodes["feature"][idx] = int(node["split_feature"])
            nodes["threshold"][idx] = float(node["threshold"])
            nodes["missing"][idx] = MISSING_CODES[node["missing_type"]]
            nodes["default_left"][idx] = int(bool(node["default_left"]))
            nodes["left"][idx] = add(node["left_child"], level + 1)
            nodes["right"][idx] = add(node["right_child"], level + 1)
            return idx

        add(info["tree_structure"], 0)
        trees.append({"class": i % k, "depth": depth, **nodes})
    return {
        "format": "trader-gbdt/1",
        "objective": "multiclass softmax",
        "num_class": int(dump["num_class"]),
        "num_features": int(dump["max_feature_idx"]) + 1,
        "trees": trees,
    }


def export_isotonic(calibrators: list) -> dict:
    maps = []
    for c in calibrators:
        if c.out_of_bounds != "clip" or not c.increasing_:
            raise ValueError("only increasing isotonic maps clipped at the ends are exported")
        maps.append({"x": [float(v) for v in c.X_thresholds_],
                     "y": [float(v) for v in c.y_thresholds_]})  # fmt: skip
    return {"format": "trader-isotonic/1", "classes": list(CLASSES), "maps": maps}


def export_iforest(forest) -> dict:
    """Per tree: node arrays, the feature subset it reads, and the leaf path length scikit-learn
    adds (depth + c(samples at the leaf) - 1, computed with scikit-learn's own arrays)."""
    n_features = int(forest.n_features_in_)
    subsample = forest._max_features != n_features
    trees = []
    for i, (est, feats) in enumerate(zip(forest.estimators_, forest.estimators_features_,
                                         strict=True)):  # fmt: skip
        t = est.tree_
        leaf = t.children_left == -1
        value = forest._decision_path_lengths[i] + forest._average_path_length_per_tree[i] - 1.0
        trees.append({
            "depth": int(t.max_depth),
            "left": t.children_left.tolist(),
            "right": t.children_right.tolist(),
            "feature": np.where(leaf, 0, t.feature).tolist(),
            "threshold": np.where(leaf, 0.0, t.threshold).tolist(),
            "missing_left": np.asarray(t.missing_go_to_left, dtype=int).tolist(),
            "value": np.where(leaf, value, 0.0).tolist(),
            "features": (np.asarray(feats) if subsample else np.arange(n_features)).tolist(),
        })  # fmt: skip
    from sklearn.ensemble._iforest import _average_path_length

    denominator = len(forest.estimators_) * float(_average_path_length([forest._max_samples])[0])
    return {"format": "trader-iforest/1", "num_features": n_features,
            "denominator": denominator, "trees": trees}  # fmt: skip


def cmd_export(folder: Path = MODELS_DIR, proof: dict | None = None) -> dict:
    """Write the JSON models and the runtime manifest (with the proof summary, when given)."""
    import lightgbm
    import sklearn

    lib = load_library(folder)
    m = lib["manifest"]
    digests = {
        RUNTIME_FILES["model"]: write_json(folder / RUNTIME_FILES["model"],
                                           export_lightgbm(lib["booster"])),
        RUNTIME_FILES["calibrator"]: write_json(folder / RUNTIME_FILES["calibrator"],
                                                export_isotonic(lib["calibrators"])),
        RUNTIME_FILES["ood"]: write_json(folder / RUNTIME_FILES["ood"],
                                         export_iforest(lib["ood"])),
        "preprocessing.json": sha256_file(folder / "preprocessing.json"),
    }  # fmt: skip
    runtime = {
        "format": "trader-classifier-runtime/1",
        "model_id": m["model_id"],
        "family": m["family"],
        "classes": m["classes"],
        "inputs_sha256": inputs_sha256(),
        "unclear_below": m["unclear_below"],
        "ood_threshold": m["ood_threshold"],
        "min_trades": MIN_TRADES,
        "files": digests,
        "roles": {**RUNTIME_FILES, "preprocessing": "preprocessing.json"},
        "exported_from": {"manifest.json": MANIFEST_SHA256, **m["files"]},
        "exporter_versions": {
            "python": platform.python_version(),
            "lightgbm": lightgbm.__version__,
            "scikit-learn": sklearn.__version__,
            "numpy": np.__version__,
        },  # fmt: skip
        "equivalence": proof,
    }
    digest = write_json(folder / "classifier_runtime.json", runtime)
    return {"runtime_manifest_sha256": digest, "files": digests}


# --- equivalence proof ------------------------------------------------------------------------


def compare(x: np.ndarray, lib: dict, folder: Path = MODELS_DIR) -> dict:
    """Library vs numpy on the input rows ``x``: max absolute differences and decision matches."""
    spec = {k: json.loads((folder / v).read_text(encoding="utf-8"))
            for k, v in RUNTIME_FILES.items()}  # fmt: skip
    gbdt = GradientBoostedTrees(spec["model"])
    isotonic = [Isotonic(s) for s in spec["calibrator"]["maps"]]
    forest = IsolationForest(spec["ood"])
    medians = lib["medians"]
    threshold = float(lib["manifest"]["ood_threshold"])

    raw_lib = lib["booster"].predict(x, raw_score=True)
    prob_lib = lib["booster"].predict(x)
    cal_lib = calibrate(prob_lib, lib["calibrators"])
    ood_lib = lib["ood"].score_samples(impute(x, medians))

    raw_np = gbdt.raw_scores(x)
    prob_np = gbdt.predict_proba(x)
    cal_np = calibrate(prob_np, isotonic)
    ood_np = forest.score_samples(impute(x, medians))

    dec_lib = decide(cal_lib, ood_lib < threshold, lib["manifest"]["unclear_below"])
    dec_np = decide(cal_np, ood_np < threshold, lib["manifest"]["unclear_below"])
    same = [a["label"] == b["label"] and a["reasons"] == b["reasons"]
            for a, b in zip(dec_lib, dec_np, strict=True)]  # fmt: skip
    return {
        "rows": int(len(x)),
        "max_abs_diff": {
            "raw_score": float(np.max(np.abs(raw_lib - raw_np))),
            "probability": float(np.max(np.abs(prob_lib - prob_np))),
            "calibrated_probability": float(np.max(np.abs(cal_lib - cal_np))),
            "ood_score": float(np.max(np.abs(ood_lib - ood_np))),
        },
        "ood_flags_identical": bool(((ood_lib < threshold) == (ood_np < threshold)).all()),
        "decisions_identical": bool(all(same)),
        "unclear": int(sum(d["unclear"] for d in dec_np)),
    }


def cmd_prove(private: Path, folder: Path = MODELS_DIR) -> dict:
    from tools.trader_synth.classifier import load_split

    lib = load_library(folder)
    out = {}
    for split in SPLITS:
        x = load_split(private, split)["X"].to_numpy()
        out[split] = compare(x, lib, folder)
    worst = max(v for s in out.values() for v in s["max_abs_diff"].values())
    out["tolerance"] = TOLERANCE
    out["passed"] = bool(
        worst <= TOLERANCE
        and all(
            s["decisions_identical"] and s["ood_flags_identical"] for s in (out[k] for k in SPLITS)
        )
    )
    return out


def main(argv: list[str] | None = None) -> int:
    from tools.trader_synth.build_dataset import private_dir

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["export", "prove"])
    args = parser.parse_args(argv)
    if args.command == "export":
        print(json.dumps(cmd_export(), indent=1))
        return 0
    proof = cmd_prove(private_dir())
    print(json.dumps(proof, indent=1))
    if not proof["passed"]:
        print("EQUIVALENCE FAILED: not written into the runtime manifest", file=sys.stderr)
        return 1
    print(json.dumps(cmd_export(proof=proof), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
