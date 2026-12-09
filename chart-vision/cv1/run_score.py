"""CV1 driver: joins the two arms' outputs with the Binance archive and scores them.

Glue only. Every rule (truth, extraction, error, statistics) is called from the frozen
``cv1/extract.py``, ``cv1/score.py`` and ``chartvision/levels.py``; this file reads the inputs,
cuts the bar windows and writes the tables. Written after both arms ran, before any scoring.

    python cv1/run_score.py --llm llm_t1.jsonl --detect detect_t1.jsonl --out OUTDIR

Needs network access to data.binance.vision (monthly kline zips, cached in OUTDIR/archive).
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from chartvision.binance import URL, parse
from chartvision.dukascopy import fetch
from chartvision.levels import Bars, compute_levels
from cv1.extract import (
    MAX_PER_SIDE,
    Box,
    Sides,
    detector_levels,
    llm_levels,
    usable_axis,
)
from cv1.score import (
    block_bootstrap_ci,
    bootstrap_ci,
    cell_signs,
    error,
    false_levels,
    hodges_lehmann,
    truth,
    wilcoxon_pratt_greater,
)

IV = {"4h": ("4h", timedelta(hours=4)), "D1": ("1d", timedelta(days=1))}
LOCKBOX = datetime(2026, 1, 9, 22, tzinfo=UTC)
BARS_NEEDED = 300


def rows(path: Path) -> list[dict]:
    return list(csv.DictReader(path.open()))


def months(start: datetime, end: datetime) -> list[tuple[int, int]]:
    out, y, m = [], start.year, start.month
    while (y, m) <= (end.year, end.month):
        out.append((y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def archive(cache: Path, symbol: str, tf: str, last: datetime) -> list[tuple]:
    iv, step = IV[tf]
    start = last - step * (BARS_NEEDED + 40)
    out = []
    for y, m in months(start, last):
        f = cache / f"{symbol}-{iv}-{y}-{m:02d}.zip"
        if not f.exists():
            raw = fetch(URL.format(s=symbol, i=iv, y=y, m=m))
            if not raw:
                raise SystemExit(f"archive missing: {f.name}")
            f.write_bytes(raw)
        out += parse(f.read_bytes())
    bars = sorted(r for r in out if r[0] <= last and r[0] < LOCKBOX)
    if bars[-1][0] != last:
        raise SystemExit(
            f"{symbol} {tf}: last archive bar {bars[-1][0]} != list {last}"
        )
    return bars[-BARS_NEEDED:]


def ticks(axis) -> list[tuple[float, float]]:
    return [(float(p), float(y)) for p, y in (axis or [])]


def fmt(x: float) -> str:
    return f"{x:.3f}"


def summary(d: list[float], cells: list[str]) -> dict:
    w, p = wilcoxon_pratt_greater(d)
    return {
        "n": len(d),
        "W+": w,
        "p": p,
        "HL": hodges_lehmann(d),
        "CI95": bootstrap_ci(d),
        "block_CI95": block_bootstrap_ci(d, cells) if len(set(cells)) > 1 else None,
    }


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--llm", type=Path, required=True)
    ap.add_argument("--detect", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    cache = a.out / "archive"
    cache.mkdir(parents=True, exist_ok=True)

    lists = rows(HERE / "t1_list.csv") + rows(HERE / "t1b_list.csv")
    checks = {r["id"]: r for r in rows(HERE / "t1_checks.csv")}
    llm = {r["id"]: r for r in map(json.loads, a.llm.open())}
    det = {r["id"]: r for r in map(json.loads, a.detect.open())}
    assert len(lists) == len(checks) == len(llm) == len(det) == 90, "need all 90 rows"

    per = []
    for item in lists:
        k, sym, tf = item["id"], item["symbol"], item["timeframe"]
        if checks[k]["close_ok"] != "yes":
            continue
        last = datetime.fromisoformat(item["last_bar_utc"].replace("Z", "+00:00"))
        b = archive(cache, sym, tf, last)
        bars = Bars([r[2] for r in b], [r[3] for r in b], [r[4] for r in b])
        ref = bars.close[-1]
        assert math.isclose(ref, float(checks[k]["archive_close"])), k
        t150, atr150, _ = truth(bars, 150)
        t300, atr300, _ = truth(bars, 300)
        # Not pre-registered, sensitivity only: the same truth without compute_levels' default
        # rounding to 2 decimals (matters for XRP and ADA, priced below 4).
        lv = compute_levels(
            Bars(bars.high[-150:], bars.low[-150:], bars.close[-150:]), 8
        )
        t150_fine = Sides(lv.support[:MAX_PER_SIDE], lv.resistance[:MAX_PER_SIDE])

        lr = llm[k]
        axis = ticks(lr.get("price_axis"))
        p_llm = llm_levels(lr.get("support") or [], lr.get("resistance") or [], ref)
        boxes = [Box(x["cls"], x["conf"], *x["xyxy"]) for x in det[k]["boxes"]]
        p_det = detector_levels(boxes, det[k]["height"], axis, ref)
        usable = bool(usable_axis(axis))
        per.append(
            {
                "id": k,
                "set": "T1a" if int(k[3:]) <= 60 else "T1b",
                "cell": f"{sym}-{tf}",
                "model": lr.get("model") or "none (error)",
                "error_msg": lr.get("error", ""),
                "live_label": checks[k]["live_label_in_range"],
                "axis_usable": usable,
                "ref": ref,
                "atr150": atr150,
                "true150": [t150.support, t150.resistance],
                "llm": [p_llm.support, p_llm.resistance],
                "det": [p_det.support, p_det.resistance],
                "e_llm": error(t150, p_llm, atr150),
                "e_det": error(t150, p_det, atr150),
                "e_llm300": error(t300, p_llm, atr300),
                "e_det300": error(t300, p_det, atr300),
                "e_llm_fine": error(t150_fine, p_llm, atr150),
                "e_det_fine": error(t150_fine, p_det, atr150),
                "false_llm": false_levels(t150, p_llm, atr150),
                "false_det": false_levels(t150, p_det, atr150),
            }
        )

    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "per_shot.json").write_text(json.dumps(per, indent=1))
    with (a.out / "per_shot.csv").open("w", newline="") as f:
        w = csv.writer(f)
        cols = [
            "id",
            "set",
            "cell",
            "model",
            "live_label",
            "axis_usable",
            "e_llm",
            "e_det",
            "e_llm300",
            "e_det300",
            "e_llm_fine",
            "e_det_fine",
            "false_llm",
            "false_det",
        ]
        w.writerow(cols)
        for r in per:
            w.writerow([fmt(r[c]) if isinstance(r[c], float) else r[c] for c in cols])

    def block(sel, el="e_llm", ed="e_det") -> dict:
        d = [r[el] - r[ed] for r in sel]
        s = summary(d, [r["cell"] for r in sel]) if len(sel) >= 2 else {"n": len(sel)}
        s["median_llm"] = statistics.median([r[el] for r in sel]) if sel else None
        s["median_det"] = statistics.median([r[ed] for r in sel]) if sel else None
        return s

    res = {
        "primary": block(per),
        "cell_HL": cell_signs(
            [r["e_llm"] - r["e_det"] for r in per], [r["cell"] for r in per]
        ),
        "T1a": block([r for r in per if r["set"] == "T1a"]),
        "T1b": block([r for r in per if r["set"] == "T1b"]),
        "live_label_yes": block([r for r in per if r["live_label"] == "yes"]),
        "truth300": block(per, "e_llm300", "e_det300"),
        "sensitivity_unrounded_truth": block(per, "e_llm_fine", "e_det_fine"),
        "by_model": {
            m: block([r for r in per if r["model"] == m])
            for m in sorted({r["model"] for r in per})
        },
        "no_usable_axis": sum(not r["axis_usable"] for r in per),
        "false_levels": {
            "llm": sum(r["false_llm"] for r in per),
            "det": sum(r["false_det"] for r in per),
        },
        "n_scored": len(per),
    }
    p = res["primary"]
    res["H_CV1_supported"] = bool(p["p"] < 0.05 and p["median_det"] <= 0.5)
    (a.out / "results.json").write_text(json.dumps(res, indent=1, default=float))
    print(json.dumps(res, indent=1, default=float))


if __name__ == "__main__":
    main()
