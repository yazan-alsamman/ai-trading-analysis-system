"""Gold headline dataset commands and validation-only baselines.

    python -m app research sentiment download [--prices-from PATH]  # raw files + SHA-256 check
    python -m app research sentiment data    # verify, clean, dedupe, split, prices -> processed/
    python -m app research sentiment gates   # G1-G5 -> docs/sentiment/gates.md, class weights
    python -m app research sentiment pin deberta        # fetch + pin a checkpoint
    python -m app research sentiment finetune F1        # F1 / F2 / D1, train + validation only
    python -m app research sentiment select             # chosen model by mean validation F1
    python -m app research sentiment s1-test            # the one S1 / S3 test read (approved)

Every command stops if a raw file differs from its SHA-256 in ``app/config/sentiment.toml``."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from app.research.sentiment import data as sd


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(
        prog="python -m app research sentiment",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = ap.add_subparsers(dest="cmd", required=True)
    dl = sub.add_parser("download", help="fetch the raw files and check their SHA-256")
    dl.add_argument(
        "--prices-from",
        type=Path,
        default=None,
        help="the Dukascopy CSV made with the command in sentiment.toml",
    )
    sub.add_parser("data", help="verify, clean, dedupe, split, prices -> data/sentiment/processed")
    sub.add_parser("gates", help="G1-G5 -> docs/sentiment/gates.md")
    baseline = sub.add_parser("baselines", help="score C0-C4 on the validation split only")
    baseline.add_argument(
        "--run-gemini", action="store_true", help="send validation headlines to the Gemini API"
    )
    sub.add_parser("gemini-check", help="check Gemini using a synthetic headline")
    pn = sub.add_parser("pin", help="fetch a checkpoint and pin its revision (before training)")
    pn.add_argument("model", choices=("finbert", "deberta"))
    ft = sub.add_parser("finetune", help="F1 / F2 / D1 on train, chosen on validation only")
    ft.add_argument("candidate", choices=("F1", "F2", "D1"))
    ft.add_argument("--smoke", action="store_true", help="1 rate, 1 seed, 1 epoch, 256 rows")
    sub.add_parser("select", help="mean validation macro-F1 per candidate -> the chosen model")
    sub.add_parser("s1-test", help="the one S1 / S3 read of the test split (PREREG §4.3, §8)")
    dg = sub.add_parser("diagnose", help="one train batch, gradients under several settings")
    dg.add_argument("candidate", choices=("F1", "F2", "D1"), nargs="?", default="D1")
    baseline.add_argument(
        "--models",
        nargs="+",
        choices=("C0", "C1", "C2", "C3", "C4"),
        default=("C0", "C1", "C2", "C3", "C4"),
    )
    args = ap.parse_args(argv)
    cfg = sd.load_config()
    try:
        if args.cmd == "download":
            for key, status in sd.download(cfg, args.prices_from).items():
                print(f"{key}: {status}")
        elif args.cmd == "data":
            built = sd.build(cfg)
            sd.save(cfg, built)
            g, sp, pr = built.manifest["gold"], built.manifest["split"], built.manifest["prices"]
            gi = g["index_set"]
            print(
                f"gold: {g['rows_raw']} rows, {g['unparsable_dates']} unparsable dates "
                f"({g['recovered']} recovered from the URL, {g['date_dropped']} dropped)"
            )
            print(
                f"classifier set: {g['dup_exact']} exact + {g['dup_near']} near duplicates, "
                f"{g['kept']} kept"
            )
            print(
                f"index set: {gi['dup_exact']} exact + {gi['dup_near']} near duplicates, "
                f"{gi['kept']} kept ({gi['kept_test_years']} in the test years)"
            )
            print(f"split: {sp['chosen']} {sp['counts']}")
            print(
                f"prices: {pr['bars_from_first']} bars from 2003, "
                f"{pr['ohlc_violations']} OHLC violations, {pr['gk_nonpositive']} gk_var <= 0"
            )
            print(f"wrote {cfg.processed}")
        elif args.cmd == "gates":
            from app.research.sentiment import gates

            gates.run(cfg)
            print(f"wrote {cfg.report} and the class weights in {cfg.path.name}")
        elif args.cmd == "baselines":
            from app.research.sentiment import baselines

            results = baselines.run(cfg, tuple(args.models), run_gemini=args.run_gemini)
            print(json.dumps(results, indent=2))
        elif args.cmd == "s1-test":
            from app.research.sentiment import heldout

            print(json.dumps(heldout.run(cfg), indent=2, default=str))
        elif args.cmd in ("pin", "finetune", "select", "diagnose"):
            from app.research.sentiment import finetune as ft

            if args.cmd == "pin":
                result = ft.pin(cfg, args.model)
            elif args.cmd == "finetune":
                result = ft.finetune(cfg, args.candidate, smoke=args.smoke)
            elif args.cmd == "diagnose":
                result = ft.diagnose(cfg, args.candidate)
            else:
                result = ft.select(cfg)
            print(json.dumps(result, indent=2, default=str))
        else:
            from app.research.sentiment import baselines

            key = baselines.gemini_key(cfg)
            if not key:
                print("Gemini research key is missing", file=sys.stderr)
                return 1
            try:
                labels, version = baselines.gemini_requests(
                    ["Gold rose as the dollar weakened."], key
                )
            except RuntimeError as exc:
                print(str(exc), file=sys.stderr)
                return 1
            print(
                json.dumps(
                    {"model": baselines.GEMINI_MODEL, "version": version, "label": labels[0]}
                )
            )
    except sd.ChecksumError as e:
        print(f"stopped: {e}", file=sys.stderr)
        return 1
    return 0
