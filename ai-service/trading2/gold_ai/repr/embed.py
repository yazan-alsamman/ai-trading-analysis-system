"""E6 embeddings of every DEV+VAL decision (plan: gold_ai/plans/E6_PLAN.md sections 3-4).

For each encoder file {dev|val}_{trained|random}.pt: mean-pooled token output of the BUY view and of the
mirror (SELL) view, projected on the encoder's own PCA(32).
Run: python -m gold_ai.repr.embed
Output: gold_ai/datasets/e6_embed/{name}.parquet  columns g, b0..b31 (BUY view), s0..s31 (SELL view)
"""
from __future__ import annotations

import json
import time

import numpy as np
import pandas as pd
import torch

from ..data.bars import load_m1
from ..experiments.common import decisions
from ..labeling.sampler import prepare_bars
from ..registry import git_commit, log_run, verify
from ..settings import PKG
from .encoder import Encoder
from .pretrain import OUT as ENC, PLAN
from .sequences import Source, bar_arrays, valid

OUT = PKG / "datasets" / "e6_embed"
NAMES = ("dev_trained", "dev_random", "val_trained", "val_random")
K = 32


@torch.no_grad()
def project(model: Encoder, pca: dict, src: Source, idx: np.ndarray, mirror: bool) -> np.ndarray:
    model.eval()
    mean, comp = pca["mean"].cuda(), pca["comp"].cuda()
    out = []
    for s in range(0, len(idx), 2048):
        x1, x15 = src.windows(torch.as_tensor(idx[s:s + 2048], device="cuda"), mirror=mirror)
        e = model.embed(x1, x15).float()
        out.append(((e - mean) @ comp.T).cpu().numpy())
    return np.concatenate(out).astype(np.float32)


def main() -> None:
    plan_sha = verify(PLAN)
    log_run("E6_embed", "started", plan=plan_sha[:12], commit=git_commit())
    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    b = prepare_bars(load_m1())
    g = decisions()
    g = g[g["period"].isin(["DEV", "VAL"])].reset_index(drop=True)
    i = g["i"].to_numpy()
    t_close = b.index[i] + pd.Timedelta(minutes=1)
    if not (t_close == pd.DatetimeIndex(g["t_dec"])).all():
        raise RuntimeError("decision bar index does not match t_dec")
    arr = bar_arrays(b)
    ok = valid(arr, i)
    src = Source(arr, "cuda")
    stats = {"decisions": int(len(i)), "without_full_history": int((~ok).sum())}
    for name in NAMES:
        ck = torch.load(ENC / f"{name}.pt", map_location="cuda")
        m = Encoder().cuda()
        m.load_state_dict(ck["state"])
        cols = {}
        for pre, mir in (("b", False), ("s", True)):
            e = np.full((len(i), K), np.nan, np.float32)
            e[ok] = project(m, ck["pca"], src, i[ok], mir)
            cols.update({f"{pre}{k}": e[:, k] for k in range(K)})
        df = pd.DataFrame({"g": g["g"].to_numpy(), **cols})
        df.to_parquet(OUT / f"{name}.parquet", index=False)
        stats[name] = {"pca_explained": round(ck["pca"]["explained"], 4), "seconds": round(time.time() - t0)}
        print(name, stats[name], flush=True)
    (OUT / "manifest.json").write_text(json.dumps({"plan_sha256": plan_sha, "commit": git_commit(), **stats},
                                                  indent=2), encoding="utf-8")
    log_run("E6_embed", "ok", **{k: v for k, v in stats.items() if isinstance(v, int)})


if __name__ == "__main__":
    main()
