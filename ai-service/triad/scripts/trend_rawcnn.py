"""TREND RAW-CNN (user idea 2026-12-02): can a deep network that reads the RAW candles before the signal find patterns our
hand-made features miss? Research only; the live stack is not touched.

Input per candidate (signal bar s = entry_idx - 1): the last 960 M1 bars cut into 192 five-minute blocks (16 h), 6 channels:
open/high/low/close of each block minus the signal close, divided by H1 ATR at s, multiplied by the trade side (high/low swapped
for shorts, so "up" always means "in the trade's favour"); log tick volume z-scored inside the window; spread / ATR.
Model: small 1D CNN (3 conv layers, global avg+max pool) -> head. Target = live target (net R, clipped -1.2..4, MSE).
Walk-forward exactly like LIVE: refit every month on the trailing 12 months (last 2 of them = early-stopping validation),
3 seeds averaged. Selection = the live rule (previous 3 months' scores -> 5/day threshold, one side per minute); judged on TP2 R.
Arms:
  RAW     CNN on the raw window only (side is inside the flipped channels)
  HYBRID  CNN on the raw window + the 29 live features
  TABNN   control: the same head on the 29 live features only (no raw) - separates "neural net vs LightGBM" from "raw adds info"
REGISTERED RULE (written before running): RAW or HYBRID replaces LIVE only if R/trade AND daily Sharpe beat LIVE in BOTH
2017-04..2023 and 2024..2026-11. Informative only: RAW picks vs same-day random picks (does raw carry any edge at all?).
usage: python scripts/trend_rawcnn.py [--smoke]  -> reports/trend_rawcnn.md
"""
import sys
import time

import os

import numpy as np
import pandas as pd

# torch is borrowed read-only from the user's other venv (CUDA 12.8 build); appended LAST so our own packages win.
sys.path.append(os.environ.get("TORCH_SITE", r"C:\Users\LENOVO\Desktop\ai_model\.venv\Lib\site-packages"))
import torch  # noqa: E402
import torch.nn as nn  # noqa: E402

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402
from tsr import config, intra5  # noqa: E402

P = config.DATA / "processed"
DEV = torch.device("cuda" if torch.cuda.is_available() else "cpu")
NB, BLK = 192, 5
SEEDS = (0, 1, 2)
ARMS = ("RAW", "HYBRID", "TABNN")
SMOKE = "--smoke" in sys.argv


# ------------------------------------------------------------------ data
def raw_windows(R):
    f = P / "trend_rawcnn_windows.npy"
    if f.exists():
        return np.load(f, mmap_mode="r")
    D = load(); bars = D["bars"]; A = D["A"]
    vcol = next(c for c in ("tick_volume", "tickvol", "volume", "real_volume") if c in bars.columns)
    o, h, l, c = (bars[k].to_numpy(np.float64) for k in ("open", "high", "low", "close"))
    v = np.log1p(bars[vcol].to_numpy(np.float64)); sp = bars["spread"].to_numpy(np.float64)
    s = R.entry_idx.to_numpy() - 1
    assert (bars.index[R.entry_idx.to_numpy()[:1000]] == R.entry_time.to_numpy()[:1000]).all(), "bar index mismatch"
    W = np.zeros((len(R), 6, NB), np.float16)
    L = NB * BLK
    for a in range(0, len(R), 20000):
        ss = s[a:a + 20000]
        ix = ss[:, None] - np.arange(L - 1, -1, -1)[None, :]           # oldest .. signal bar
        ok = ix >= 0; ix = np.clip(ix, 0, None)
        C = c[ss][:, None]; At = A[ss][:, None]; sd = R.side.to_numpy()[a:a + 20000][:, None]
        oo, hh, ll, cc = o[ix].reshape(-1, NB, BLK), h[ix].reshape(-1, NB, BLK), l[ix].reshape(-1, NB, BLK), c[ix].reshape(-1, NB, BLK)
        bo, bh, bl, bc = oo[:, :, 0], hh.max(2), ll.min(2), cc[:, :, -1]
        up, dn = np.where(sd > 0, bh, bl), np.where(sd > 0, bl, bh)      # favour / against extremes
        vv = v[ix].reshape(-1, NB, BLK).sum(2); vz = (vv - vv.mean(1, keepdims=True)) / (vv.std(1, keepdims=True) + 1e-6)
        spb = sp[ix].reshape(-1, NB, BLK).mean(2) / At
        ch = [sd * (bo - C) / At, sd * (up - C) / At, sd * (dn - C) / At, sd * (bc - C) / At, vz, spb]
        blk_ok = ok.reshape(-1, NB, BLK).all(2)
        X = np.stack([np.where(blk_ok, np.clip(x, -50, 50), 0.0) for x in ch], 1)
        W[a:a + 20000] = np.nan_to_num(X).astype(np.float16)
        print(f"windows {a + len(ss)}/{len(R)}", flush=True)
    np.save(f, W)
    return np.load(f, mmap_mode="r")


# ------------------------------------------------------------------ model
class Net(nn.Module):
    def __init__(self, n_tab, use_raw):
        super().__init__()
        self.use_raw = use_raw
        if use_raw:
            self.cnn = nn.Sequential(nn.Conv1d(6, 32, 5, padding=2), nn.GELU(), nn.Conv1d(32, 32, 5, stride=2, padding=2), nn.GELU(),
                                     nn.Conv1d(32, 64, 5, stride=2, padding=2), nn.GELU())
        d = (128 if use_raw else 0) + n_tab
        self.head = nn.Sequential(nn.Linear(d, 64), nn.GELU(), nn.Dropout(0.2), nn.Linear(64, 1))

    def forward(self, w, t):
        z = [t] if t.shape[1] else []
        if self.use_raw:
            q = self.cnn(w); z = [q.mean(2), q.amax(2)] + z
        return self.head(torch.cat(z, 1)).squeeze(1)


def fit_predict(arm, W, T, y, tr, va, te, seed):
    torch.manual_seed(seed); np.random.seed(seed)
    use_raw, n_tab = arm != "TABNN", (0 if arm == "RAW" else T.shape[1])
    mu, sd = T[tr].mean(0), T[tr].std(0) + 1e-6
    Tn = ((T - mu) / sd).astype(np.float32) if n_tab else np.zeros((len(T), 0), np.float32)
    net = Net(n_tab, use_raw).to(DEV)
    opt = torch.optim.AdamW(net.parameters(), lr=1e-3, weight_decay=1e-4)

    def tens(ix):
        w = torch.from_numpy(np.asarray(W[ix], dtype=np.float32)).to(DEV) if use_raw else torch.zeros((len(ix), 0), device=DEV)
        return w, torch.from_numpy(Tn[ix]).to(DEV)

    trw, trt = tens(tr); vaw, vat = tens(va)
    ytr = torch.from_numpy(y[tr].astype(np.float32)).to(DEV); yva = torch.from_numpy(y[va].astype(np.float32)).to(DEV)
    best, state, bad = np.inf, None, 0
    for ep in range(30):
        net.train(); perm = torch.randperm(len(tr), device=DEV)
        for b in range(0, len(tr), 512):
            k = perm[b:b + 512]
            loss = ((net(trw[k], trt[k]) - ytr[k]) ** 2).mean()
            opt.zero_grad(); loss.backward(); opt.step()
        net.eval()
        with torch.no_grad():
            vl = float(((net(vaw, vat) - yva) ** 2).mean())
        if vl < best - 1e-5:
            best, bad = vl, 0; state = {k: v.detach().clone() for k, v in net.state_dict().items()}
        else:
            bad += 1
            if bad >= 3:
                break
    net.load_state_dict(state); net.eval()
    tew, tet = tens(te)
    with torch.no_grad():
        return net(tew, tet).cpu().numpy()


# ------------------------------------------------------------------ walk-forward, selection, metrics
def main():
    R = pd.read_parquet(P / "intra5_rows.parquet")
    R["m"] = R.entry_time.dt.tz_convert(None).dt.to_period("M")
    R["d"] = R.entry_time.dt.tz_convert("America/New_York").dt.date
    R["r2"] = np.load(P / "intra5_dev_tp2_r.npy")
    W = raw_windows(R)
    T = R[intra5.FEAT].to_numpy(np.float64); T = np.nan_to_num(T)
    y = R.r.clip(-1.2, 4.0).to_numpy()
    months = pd.period_range("2017-01", "2026-11", freq="M")
    if SMOKE:
        months = months[96:98]
    print("device", DEV, "rows", len(R), flush=True)
    sc = {}
    for arm in ARMS:
        f = P / f"trend_rawcnn_{arm}.npy"
        if f.exists() and not SMOKE:
            sc[arm] = np.load(f); continue
        ps = []
        for seed in SEEDS:
            p = np.full(len(R), np.nan); t0 = time.time()
            for M in months:
                tr_all = ((R.m >= M - 12) & (R.m < M)).to_numpy() & np.isfinite(y)
                te = np.flatnonzero((R.m == M).to_numpy())
                if len(te) == 0 or tr_all.sum() < 2000:
                    continue
                va = np.flatnonzero(tr_all & (R.m >= M - 2).to_numpy()); tr = np.flatnonzero(tr_all & (R.m < M - 2).to_numpy())
                p[te] = fit_predict(arm, W, T, y, tr, va, te, seed)
            ps.append(p); print(f"{arm} seed {seed} {time.time() - t0:.0f}s", flush=True)
        sc[arm] = np.nanmean(np.vstack(ps), axis=0)
        if not SMOKE:
            np.save(f, sc[arm])
    if SMOKE:
        live = np.load(P / "intra5_scores_regens.npy")
        te = (R.m.isin(months)).to_numpy()
        for arm in ARMS:
            ok = te & np.isfinite(sc[arm])
            print(arm, "rank corr with r2", pd.Series(sc[arm][ok]).rank().corr(pd.Series(R.r2.to_numpy()[ok]).rank()),
                  "with LIVE", np.corrcoef(sc[arm][ok], live[ok])[0, 1])
        return
    import triad_oracle_rank as OR
    U = R[["entry_idx", "entry_time", "m", "d"]].assign(r=R.r2, pr=R.groupby("d").r2.rank(pct=True))
    sc = {"LIVE": np.load(P / "intra5_scores_regens.npy"), **sc}
    books = {k: OR.book(U, v, intra5.PER_DAY, pd.Period("2017-04", "M")) for k, v in sc.items()}
    wins = {"2017-23": ("2017-04", "2023-12"), "2024->end": ("2024-01", "2026-11")}
    rows = [{"model": k, "window": w, **OR.metrics(U, B, lo, hi)} for k, B in books.items() for w, (lo, hi) in wins.items()]
    Tb = pd.DataFrame(rows)
    yr = pd.DataFrame({k: B.groupby(pd.DatetimeIndex(B.d).year).r.mean() for k, B in books.items()})
    # informative: RAW picks vs same-day random picks
    rng = np.random.default_rng(5); B = books["RAW"]; B = B[B.m >= pd.Period("2024-01", "M")]
    g = U[U.m >= pd.Period("2024-01", "M")].groupby("d").r
    rnd = [np.mean(np.concatenate([rng.choice(g.get_group(d).to_numpy(), n) for d, n in B.groupby("d").size().items()])) for _ in range(100)]
    L = Tb[Tb.model == "LIVE"].set_index("window")
    verdict = []
    for k in ("RAW", "HYBRID", "TABNN"):
        x = Tb[Tb.model == k].set_index("window")
        ok = all(x.loc[w, "R/trade"] > L.loc[w, "R/trade"] and x.loc[w, "Sharpe"] > L.loc[w, "Sharpe"] for w in wins)
        sh = len(set(books[k].entry_idx) & set(books["LIVE"].entry_idx)) / len(books["LIVE"])
        verdict.append(f"- {k}: {'PASS' if ok else 'FAIL'}{' (control, not eligible)' if k == 'TABNN' else ''} - picks shared with LIVE {sh:.0%}")
    md = [__doc__, f"device {DEV}", Tb.round(3).to_markdown(index=False), "### R/trade by year", yr.round(3).to_markdown(),
          f"### RAW 2024->end picks vs same-day random picks: RAW {B.r.mean():+.3f}, random mean {np.mean(rnd):+.3f}, p95 {np.quantile(rnd, .95):+.3f}",
          "### Verdict (registered rule)", "\n".join(verdict)]
    (config.REPORTS / "trend_rawcnn.md").write_text("\n\n".join(md), encoding="utf-8")
    pd.set_option("display.width", 250)
    print(Tb.round(3).to_string(index=False)); print(yr.round(3).to_string()); print("\n".join(md[-3:]))


if __name__ == "__main__":
    main()
