"""Old-project strategy MOMENTS for INTRA-F arm F (docs/INTRA_FX.md), with the old project's own signal code (read-only import).
Input: UTC M1 bars written by OUR side (parquet, index ts, columns open/high/low/close/tick_volume/spread in price units) — the
same bars INTRA-F uses, so no clock conversion happens here. Frames are built with the old project's own `aggregate`; the current
(unfinished) trading day gets its D1 row from the bars so far (as of the 17:00 New York close), as a completed day has.
Run with ai-service's interpreter from the ai-service folder (this triad/ sits inside it):
    cd ai-service
    .venv\\Scripts\\python.exe triad\\scripts\\oldsig_gen.py --bars IN.parquet --out OUT.parquet [--from UTC]
Output: family, group, time_utc (close of the 5m signal bar), dir — only the 37 families that passed the step-1 feed parity."""
import argparse
import json
import os
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path.cwd()))
HERE = Path(__file__).resolve().parent                          # <project>/scripts (any drive / VPS)
sys.path.insert(0, str(HERE))
from app.data.aggregate import aggregate  # noqa: E402
from app.data.importer import M1  # noqa: E402
from app.research import gold_lab as gl  # noqa: E402
from app.strategies import frames as F  # noqa: E402
from intra_fx_signals import lab_moments, level_moments, six_moments, strat_moments  # noqa: E402

DATA = Path(os.environ.get("TSR_DATA", HERE.parent / "data"))  # same rule as tsr.config.DATA
FAMS = json.loads((DATA / "processed" / "intra_fx_families_kept_parity.json").read_text())


def frames_from_utc(b: pd.DataFrame) -> dict:
    m1 = pd.DataFrame({"ts_utc": b.index.tz_convert("UTC").as_unit("ns"), "open": b.open.to_numpy(), "high": b.high.to_numpy(),
                       "low": b.low.to_numpy(), "close": b.close.to_numpy(),
                       "tick_volume": b.tick_volume.fillna(0).astype("int64").to_numpy(), "spread": b.spread.to_numpy()})
    last = m1.ts_utc.iloc[-1]
    ny = last.tz_convert("America/New_York")
    day_end = (ny.normalize() + pd.Timedelta(hours=17))
    if ny >= day_end:
        day_end += pd.Timedelta(days=1)
    out = {}
    for tf in F.FRAMES:
        out[tf] = aggregate(m1, tf, M1, as_of=day_end.tz_convert("UTC") if tf == "D1" else None).reset_index(drop=True)
    return out


def moments(b: pd.DataFrame) -> pd.DataFrame:
    fr = frames_from_utc(b)
    cx = gl.context(fr)
    S = pd.concat([lab_moments(fr, cx), strat_moments(fr, cx), level_moments(fr, cx)], ignore_index=True)
    S["time_utc"] = pd.to_datetime(cx.m["close_utc"].to_numpy()[S.i.to_numpy().astype(int)], utc=True)
    try:
        p, cx6 = six_moments(fr, cx, pd.Timestamp(cx.m["close_utc"].iloc[0]))
        p["time_utc"] = pd.to_datetime(cx6.m["close_utc"].to_numpy()[p.i.to_numpy()], utc=True)
        S = pd.concat([S, p], ignore_index=True)
    except Exception as e:  # noqa: BLE001
        print("six failed:", type(e).__name__, e, flush=True)
    last_close = b.index[-1] + pd.Timedelta(minutes=1)
    S = S[S.family.isin(FAMS) & (S.time_utc <= last_close)]
    return S[["family", "group", "time_utc", "dir"]].sort_values("time_utc").reset_index(drop=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bars", required=True); ap.add_argument("--out", required=True); ap.add_argument("--from", dest="frm")
    a = ap.parse_args()
    b = pd.read_parquet(a.bars)
    S = moments(b)
    if a.frm:
        S = S[S.time_utc >= pd.Timestamp(a.frm, tz="UTC")]
    S.to_parquet(a.out)
    print("moments", len(S), "bars", b.index[0], "->", b.index[-1])


if __name__ == "__main__":
    main()
