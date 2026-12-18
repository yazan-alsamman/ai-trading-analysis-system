"""E6 self-supervised pretraining (plan: gold_ai/plans/E6_PLAN.md section 3).

Two encoders, each trained only on DEV bars before its test folds:
  dev: 2016-01-08 .. 2018-12-28  (used for F1-F5)      val: 2016-01-08 .. 2023-12-29  (used for F6-F7)
Samples: every 2nd M1 bar with a full history; each batch = 256 bars shown as BUY view and mirror (512).
AdamW lr 1e-3, cosine decay (500 warm-up steps), bf16, seed 0, <= 20 epochs, early stop on the last 10%
(chronological) with patience 3. Then PCA(32) on embeddings of up to 200k training bars (both views).
The random control = the same architecture with the same seed-0 initialisation, untrained, own PCA.
Run: python -m gold_ai.repr.pretrain dev|val
Output: gold_ai/datasets/e6_encoders/{name}_{trained|random}.pt
"""
from __future__ import annotations

import math
import sys
import time

import numpy as np
import pandas as pd
import torch

from ..data.bars import load_m1
from ..labeling.sampler import prepare_bars
from ..registry import git_commit, log_run, verify
from ..settings import PKG, REPORTS
from .encoder import Encoder
from .sequences import Source, bar_arrays, valid

PLAN = PKG / "plans" / "E6_PLAN.md"
OUT = PKG / "datasets" / "e6_encoders"
RANGES = {"dev": ("2016-01-08", "2018-12-28"), "val": ("2016-01-08", "2023-12-29")}
BATCH, EPOCHS, PATIENCE, LR, WARM = 256, 20, 3, 1e-3, 500


def sample_bars(b: pd.DataFrame, arr: dict, name: str) -> np.ndarray:
    a, z = RANGES[name]
    t = b.index
    pos = np.flatnonzero((t >= pd.Timestamp(a, tz="UTC")) & (t < pd.Timestamp(z, tz="UTC") + pd.Timedelta(days=1)))
    pos = pos[::2]
    return pos[valid(arr, pos)]


def both_views(src: Source, idx: torch.Tensor):
    i2 = torch.cat([idx, idx])
    m = torch.cat([torch.zeros(len(idx), dtype=torch.bool, device=idx.device),
                   torch.ones(len(idx), dtype=torch.bool, device=idx.device)])
    return src.windows(i2, mirror=m)


@torch.no_grad()
def eval_loss(model, src, idx, dev) -> float:
    model.eval()
    gen = torch.Generator(device=dev).manual_seed(123)
    tot, n = 0.0, 0
    for k in range(0, len(idx), BATCH):
        x1, x15 = both_views(src, idx[k:k + BATCH])
        with torch.autocast("cuda", dtype=torch.bfloat16):
            loss = model.pretrain_loss(x1, x15, gen=gen)
        tot += loss.item() * len(x1)
        n += len(x1)
    return tot / n


@torch.no_grad()
def fit_pca(model, src, idx, dev, k: int = 32) -> dict:
    model.eval()
    rng = np.random.default_rng(0)
    pick = torch.as_tensor(np.sort(rng.choice(len(idx), min(200_000, len(idx)), replace=False)), device=dev)
    sub = idx[pick]
    embs = []
    for s in range(0, len(sub), 1024):
        x1, x15 = both_views(src, sub[s:s + 1024])
        embs.append(model.embed(x1, x15).float())
    e = torch.cat(embs)
    mean = e.mean(0)
    _, sv, v = torch.linalg.svd(e - mean, full_matrices=False)
    var = sv ** 2 / (len(e) - 1)
    return {"mean": mean.cpu(), "comp": v[:k].cpu(), "explained": (var[:k].sum() / var.sum()).item()}


def main(name: str) -> None:
    plan_sha = verify(PLAN)
    log_run(f"E6_pretrain_{name}", "started", plan=plan_sha[:12], commit=git_commit())
    OUT.mkdir(parents=True, exist_ok=True)
    dev = "cuda"
    t0 = time.time()
    b = prepare_bars(load_m1())
    arr = bar_arrays(b)
    src = Source(arr, dev)
    pos = sample_bars(b, arr, name)
    del b
    n_val = int(len(pos) * 0.1)
    tr = torch.as_tensor(pos[:-n_val], device=dev)
    va = torch.as_tensor(pos[-n_val:][:50_000], device=dev)
    log = REPORTS / f"e6_pretrain_{name}_log.txt"
    with open(log, "w", encoding="utf-8") as fh:
        fh.write(f"{name}: {len(tr):,} train bars, {n_val:,} early-stop bars (first {len(va):,} used), "
                 f"setup {time.time() - t0:.0f}s\n")

    torch.manual_seed(0)
    model = Encoder().to(dev)
    torch.manual_seed(0)
    rand = Encoder().to(dev)                        # identical initialisation, never trained
    assert all(torch.equal(p, q) for p, q in zip(model.state_dict().values(), rand.state_dict().values()))
    opt = torch.optim.AdamW(model.parameters(), lr=LR, weight_decay=0.05)
    steps = EPOCHS * math.ceil(len(tr) / BATCH)
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda s: min(1.0, (s + 1) / WARM) * 0.5 * (1 + math.cos(math.pi * min(s, steps) / steps)))
    gen = torch.Generator(device=dev).manual_seed(0)
    best, bad, best_state = math.inf, 0, None
    base_loss = eval_loss(model, src, va, dev)
    with open(log, "a", encoding="utf-8") as fh:
        fh.write(f"epoch 0 (untrained): val {base_loss:.5f}\n")
    for ep in range(1, EPOCHS + 1):
        model.train()
        perm = tr[torch.randperm(len(tr), device=dev, generator=gen)]
        te, run = time.time(), 0.0
        for k in range(0, len(perm), BATCH):
            x1, x15 = both_views(src, perm[k:k + BATCH])
            with torch.autocast("cuda", dtype=torch.bfloat16):
                loss = model.pretrain_loss(x1, x15, gen=gen)
            opt.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            sched.step()
            run += loss.item()
        vl = eval_loss(model, src, va, dev)
        line = (f"epoch {ep}: train {run / math.ceil(len(perm) / BATCH):.5f} val {vl:.5f} "
                f"lr {sched.get_last_lr()[0]:.2e} ({time.time() - te:.0f}s)")
        with open(log, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
        print(line, flush=True)
        if vl < best - 1e-5:
            best, bad = vl, 0
            best_state = {k: v.detach().clone() for k, v in model.state_dict().items()}
        else:
            bad += 1
            if bad >= PATIENCE:
                break
    model.load_state_dict(best_state)
    for kind, m in (("trained", model), ("random", rand)):
        pca = fit_pca(m, src, tr, dev)
        torch.save({"state": m.state_dict(), "pca": pca, "range": RANGES[name], "best_val": best if kind == "trained"
                    else base_loss, "plan_sha": plan_sha, "commit": git_commit()}, OUT / f"{name}_{kind}.pt")
        with open(log, "a", encoding="utf-8") as fh:
            fh.write(f"{kind}: PCA(32) explained variance {pca['explained']:.3f}\n")
    with open(log, "a", encoding="utf-8") as fh:
        fh.write(f"best val {best:.5f} vs untrained {base_loss:.5f}; total {time.time() - t0:.0f}s\n")
    log_run(f"E6_pretrain_{name}", "ok", best_val=round(best, 5), untrained=round(base_loss, 5))


if __name__ == "__main__":
    main(sys.argv[1])
