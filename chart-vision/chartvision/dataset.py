"""Builds a YOLO dataset of rendered charts.

    python -m chartvision.dataset --store ../ai-service/data/processed --out build/ds \\
        --symbols XAUUSD EURUSD GBPUSD --train 20000 --val 2000 --seed 20261203
    python -m chartvision.dataset --csv-dir build/candles --out build/ds --train 20000 --val 2000

Writes ``images/<split>/*.jpg``, ``labels/<split>/*.txt`` (YOLO boxes), ``meta/<split>/*.json``
(the price scale and the levels, to score level errors in price), ``data.yaml`` and
``build.json`` (inputs, seed, counts). The same inputs and seed give the same images.

``--test N`` builds the test split. Leave it out until the registration says when the test set
is read: it is read once.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

from chartvision.data import SPLITS, TIMEFRAMES, Candles, clean, load, split_of
from chartvision.levels import Bars, atr
from chartvision.render import CLASSES, render

MIN_BARS, MAX_BARS = 60, 220
PRECISION = {"XAUUSD": 2, "XAGUSD": 3, "USDJPY": 3, "PAXGUSDT": 2, "BTCUSDT": 2, "ETHUSDT": 2}
PRECISION["BNBUSDT"] = 2


def sources(args) -> list[Candles]:
    out: list[Candles] = []
    for sym in (args.symbols or []) if args.store else []:
        for tf in args.timeframes:
            path = Path(args.store) / sym / f"{tf}.parquet"
            if path.exists():
                out.append(load(path, sym, tf))
    for path in sorted(Path(args.csv_dir).glob("*_*.csv")) if args.csv_dir else []:
        sym, tf = path.stem.rsplit("_", 1)
        if tf in args.timeframes and (not args.symbols or sym in args.symbols):
            out.append(load(path, sym, tf))
    for spec in args.csv or []:
        sym, tf, path = spec.split(":", 2)
        out.append(load(Path(path), sym, tf))
    return out


def ends_in(c: Candles, split: str) -> np.ndarray:
    a, b = SPLITS[split]
    lo, hi = int(a.timestamp() * 1e9), int(b.timestamp() * 1e9)
    idx = np.nonzero((c.ts >= lo) & (c.ts < hi))[0] + 1  # window end (exclusive)
    return idx[idx >= MAX_BARS]


def build(
    cands: list[Candles], out: Path, counts: dict[str, int], seed: int, app: float = 0.0
) -> dict:
    """``app``: share of images drawn inside an app window (see ``render``); 0 keeps v0-v3 images."""
    rng = np.random.default_rng(seed)
    made: dict[str, int] = {}
    for split, want in counts.items():
        if want <= 0:
            continue
        pools = [(c, ends_in(c, split)) for c in cands]
        pools = [(c, e) for c, e in pools if len(e)]
        print(f"{split}: {len(pools)} usable inputs of {len(cands)}", flush=True)
        if not pools:
            raise SystemExit(f"no candles in the {split} period {SPLITS[split]}")
        for sub in ("images", "labels", "meta"):
            (out / sub / split).mkdir(parents=True, exist_ok=True)
        k = tries = 0
        while k < want:
            tries += 1
            if tries > want * 60:
                raise SystemExit(f"{split}: too many unusable windows")
            c, ends = pools[rng.integers(len(pools))]
            w = c.window(int(rng.choice(ends)), int(rng.integers(MIN_BARS, MAX_BARS + 1)))
            if split_of(w.end_time()) != split or not clean(w, atr(Bars(w.high, w.low, w.close))):
                continue
            in_app = app > 0 and rng.random() < app  # no draw at 0: old datasets stay identical
            r = render(w, rng, PRECISION.get(c.symbol, 5), app=in_app)
            name = f"{split}_{k:06d}"
            W, H = r.meta["size"]
            r.image.save(out / "images" / split / f"{name}.jpg", quality=95)
            (out / "labels" / split / f"{name}.txt").write_text(
                "\n".join(b.yolo(W, H) for b in r.boxes) + "\n"
            )
            (out / "meta" / split / f"{name}.json").write_text(json.dumps(r.meta))
            k += 1
        made[split] = k
    return made


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--store", type=Path, help="ai-service research store (data/processed)")
    ap.add_argument("--symbols", nargs="*", default=[])
    ap.add_argument("--timeframes", nargs="*", default=list(TIMEFRAMES))
    ap.add_argument(
        "--csv", action="append", help="SYMBOL:TF:path.csv (ts_utc,open,high,low,close)"
    )
    ap.add_argument("--csv-dir", type=Path, help="SYMBOL_TF.csv files (chartvision.dukascopy)")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--train", type=int, default=0)
    ap.add_argument("--val", type=int, default=0)
    ap.add_argument("--test", type=int, default=0, help="only when the registration says so")
    ap.add_argument("--seed", type=int, default=20261203)
    ap.add_argument("--app", type=float, default=0.0, help="share of images inside an app window")
    args = ap.parse_args(argv)

    cands = sources(args)
    if not cands:
        print("no input candles found", file=sys.stderr)
        return 1
    counts = {"train": args.train, "val": args.val, "test": args.test}
    made = build(cands, args.out, counts, args.seed, args.app)
    yaml = [f"path: {args.out.resolve()}"]
    yaml += [f"{s}: images/{s}" for s in made]
    yaml += [f"names: {{{', '.join(f'{i}: {n}' for i, n in enumerate(CLASSES))}}}"]
    (args.out / "data.yaml").write_text("\n".join(yaml) + "\n")
    record = {
        "seed": args.seed,
        "app": args.app,
        "inputs": [f"{c.symbol}/{c.timeframe} {len(c)} bars" for c in cands],
        "splits": {k: [a.isoformat(), b.isoformat()] for k, (a, b) in SPLITS.items()},
        "made": made,
    }
    (args.out / "build.json").write_text(json.dumps(record, indent=2) + "\n")
    print(json.dumps(record["made"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
