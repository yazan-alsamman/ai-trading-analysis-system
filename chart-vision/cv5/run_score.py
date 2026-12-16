"""CV-5 driver: joins the three outputs with the Binance archive and scores them (PREREG_CV5 5-6).

Glue only; every rule is in the frozen ``cv5/read.py``, ``cv5/score.py``, ``cv1/extract.py``,
``cv1/score.py`` and ``chartvision/levels.py``.

    python cv5/run_score.py --llm llm.jsonl --read read.jsonl --checks t1_checks.csv --out OUTDIR
    python cv5/run_score.py --list cv5/gold_list.csv ...   # the gold shots, reported on their own

Needs network access to data.binance.vision.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from chartvision.levels import Bars
from cv1.extract import llm_levels, sides, usable_axis
from cv1.run_score import archive, rows, summary, ticks
from cv1.score import cell_signs, error, false_levels
from cv5.score import median_ci, supported, truth


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--llm", type=Path, required=True)
    ap.add_argument("--read", type=Path, required=True)
    ap.add_argument("--checks", type=Path, default=HERE / "t1_checks.csv")
    ap.add_argument("--list", type=Path, default=HERE / "t1_list.csv")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    cache = a.out / "archive"
    cache.mkdir(parents=True, exist_ok=True)

    items = rows(a.list)
    checks = {r["id"]: r for r in rows(a.checks)}
    llm = {r["id"]: r for r in map(json.loads, a.llm.open())}
    rd = {r["id"]: r for r in map(json.loads, a.read.open())}
    assert len(items) == len(checks) == len(llm) == len(rd), "need every row in every file"

    per = []
    for item in items:
        k, sym, tf = item["id"], item["symbol"], item["timeframe"]
        if checks[k]["close_ok"] != "yes":
            continue
        b = archive(cache, sym, tf, datetime.fromisoformat(item["last_bar_utc"]))
        bars = Bars([r[2] for r in b], [r[3] for r in b], [r[4] for r in b])
        ref = bars.close[-1]
        assert math.isclose(ref, float(checks[k]["archive_close"])), k
        t150, atr150, _ = truth(bars, 150)
        t300, atr300, _ = truth(bars, 300)
        lr = llm[k]
        p_llm = llm_levels(lr.get("support") or [], lr.get("resistance") or [], ref)
        p_rd = sides(rd[k]["prices"], ref)
        last = rd[k]["last_close"]
        # Fadi r1 (beside, not gating): production has no archive close, so also split the
        # reader's levels around its own read last close.
        p_own = sides(rd[k]["prices"], last) if last is not None else p_rd
        per.append(
            {
                "id": k,
                "cell": f"{sym}-{tf}",
                "model": lr.get("model") or "none (error)",
                "live_label": checks[k]["live_label_in_range"],
                "llm_axis": bool(usable_axis(ticks(lr.get("price_axis")))),
                "read_axis": rd[k]["axis"],
                "candles": rd[k]["candles"],
                "last_close_err_atr": abs(last - ref) / atr150 if last is not None else None,
                "e_llm": error(t150, p_llm, atr150),
                "e_read": error(t150, p_rd, atr150),
                "e_read_own": error(t150, p_own, atr150),
                "e_llm300": error(t300, p_llm, atr300),
                "e_read300": error(t300, p_rd, atr300),
                "false_llm": false_levels(t150, p_llm, atr150),
                "false_read": false_levels(t150, p_rd, atr150),
            }
        )

    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "per_shot.json").write_text(json.dumps(per, indent=1))
    with (a.out / "per_shot.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, list(per[0]))
        w.writeheader()
        w.writerows(per)

    def block(sel, el="e_llm", er="e_read") -> dict:
        d = [r[el] - r[er] for r in sel]
        s = summary(d, [r["cell"] for r in sel]) if len(sel) >= 2 else {"n": len(sel)}
        s["median_llm"] = statistics.median([r[el] for r in sel]) if sel else None
        s["median_read"] = statistics.median([r[er] for r in sel]) if sel else None
        return s

    res = {
        "primary": block(per),
        "reader_median_CI95": median_ci([r["e_read"] for r in per]),
        "reader_own_close": block(per, "e_llm", "e_read_own"),
        "cell_HL": cell_signs([r["e_llm"] - r["e_read"] for r in per], [r["cell"] for r in per]),
        "cell_median_read": {
            c: statistics.median([r["e_read"] for r in per if r["cell"] == c])
            for c in sorted({r["cell"] for r in per})
        },
        "D1": block([r for r in per if r["cell"].endswith("D1")]),
        "4h": block([r for r in per if r["cell"].endswith("4h")]),
        "live_label_yes": block([r for r in per if r["live_label"] == "yes"]),
        "truth300": block(per, "e_llm300", "e_read300"),
        "by_model": {
            m: block([r for r in per if r["model"] == m]) for m in sorted({r["model"] for r in per})
        },
        "no_axis": {
            "llm": sum(not r["llm_axis"] for r in per),
            "read": sum(not r["read_axis"] for r in per),
        },
        "false_levels": {
            "llm": sum(r["false_llm"] for r in per),
            "read": sum(r["false_read"] for r in per),
        },
        "n_scored": len(per),
    }
    res["H_CV5_supported"] = supported(res["primary"]["p"], [r["e_read"] for r in per])
    (a.out / "results.json").write_text(json.dumps(res, indent=1, default=float))
    print(json.dumps(res, indent=1, default=float))


if __name__ == "__main__":
    main()
