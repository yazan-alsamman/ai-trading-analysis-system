"""TreeSHAP (LightGBM pred_contrib) on the last DEV fold: which 'eyes' the filter uses.
python research/design/filter/importance.py"""
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from pipeline import Config, fit_lgb, inner_blocks, train_mask, uniqueness  # noqa: E402
from run_prototype import load  # noqa: E402

warnings.filterwarnings("ignore")
ev, F = load()
cfg = Config()
a = pd.Timestamp("2023-01-01")
m = train_mask(ev, a, cfg)
etr, Ftr = ev[m], F[m]
fit, es, cal = inner_blocks(etr, a, cfg)
fe = fit | es
w = np.ones(len(etr))
w[fe] = uniqueness(etr["entry_pos"].to_numpy()[fe], etr["exit_pos"].to_numpy()[fe])
y = etr["win"].to_numpy()
mdl = fit_lgb(Ftr[fit], y[fit], w[fit], Ftr[es], y[es], w[es], cfg)
te = (ev["t"] >= a).to_numpy()
contrib = mdl.booster_.predict(F[te], pred_contrib=True)[:, :-1]
shap = pd.Series(np.abs(contrib).mean(0), index=F.columns).sort_values(ascending=False)
gain = pd.Series(mdl.booster_.feature_importance("gain"), index=F.columns)
out = pd.DataFrame({"mean_abs_shap": shap, "gain_share": (gain / gain.sum()).reindex(shap.index)})
out.to_csv(HERE / "output" / "importance_2023.csv")
print("best_iter", mdl.best_iteration_)
print(out.head(20).round(4).to_string())
