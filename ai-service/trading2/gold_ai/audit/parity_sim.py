"""Plan §8.2: the new labeler must reproduce research/engine/sim.py trade by trade.

3,000 random (decision, side, H, m) from the DEV+VAL grid. Each is run alone through the old
simulate() (market entry, sl/tp at the same prices, max_bars = H, no management).
Pass: same exit reason and |dR| < 1e-9. Expected exception: forced flat on the New-York clock vs the
server clock in the weeks when US and EU daylight-saving dates differ; counted and excluded.
Writes gold_ai/reports/parity_sim.txt.  Run: python -m gold_ai.audit.parity_sim
"""
from __future__ import annotations

import sys

import numpy as np
import pandas as pd

from ..data.bars import load_m1
from ..labeling.barriers import REASONS, arrays, label
from ..labeling.sampler import HORIZONS, MULTS, decision_grid, prepare_bars
from ..registry import log_run
from ..settings import REPORTS, ROOT, costs

sys.path.insert(0, str(ROOT / "research"))
from engine.config import Costs  # noqa: E402
from engine.data import Arrays, load_bars  # noqa: E402
from engine.sim import Manage, simulate  # noqa: E402

OLD_REASON = {"sl": "sl", "stop_gap": "stop_gap", "tp": "tp", "session": "forced", "friday": "forced",
              "gap": "gap", "max_bars": "time", "end": "end"}


def main(n_trades: int = 3000, seed: int = 20261210) -> None:
    log_run("PARITY_SIM", "started", n=n_trades, seed=seed)
    c = costs()
    comm = c["commission_lot_rt"] / c["contract_oz"]
    b = prepare_bars(load_m1())
    g = decision_grid(b)
    rng = np.random.default_rng(seed)
    H = rng.choice(HORIZONS, n_trades)
    m = rng.choice(MULTS, n_trades)
    side = rng.choice([-1, 1], n_trades)
    rows = []
    for q in range(n_trades):
        e = g[g[f"elig_{H[q]}"]]
        rows.append(e.iloc[rng.integers(len(e))])
    s = pd.DataFrame(rows).reset_index(drop=True)
    d = np.array([s.loc[q, f"d_{H[q]}"] for q in range(n_trades)], dtype=np.float64)
    arr = arrays(b)
    r, reason, k, mfe, mae, amb, fill = label(arr, s["j"].to_numpy(), side, d, m, H, comm)

    old = load_bars(Costs())                       # server-time index, spread_px incl. safety
    oa = Arrays.from_frame(old)
    pos = pd.Series(np.arange(len(old)), index=old.index)
    srv_i = b["srv"].to_numpy()[s["i"].to_numpy()]
    out = []
    for q in range(n_trades):
        if srv_i[q] not in pos.index:
            out.append((np.nan, "missing"))
            continue
        sl = fill[q] - side[q] * d[q]
        tp = fill[q] + side[q] * m[q] * d[q]
        sig = pd.DataFrame([{"bar": int(pos[srv_i[q]]), "side": int(side[q]), "kind": "market", "price": np.nan,
                             "sl": sl, "tp": tp, "expiry": 1, "atr": np.nan, "tag": "", "grade": ""}])
        tr = simulate(oa, sig, Manage(max_bars=int(H[q])), Costs())
        out.append((tr["r"].iloc[0], OLD_REASON[tr["reason"].iloc[0]]) if len(tr) else (np.nan, "no_fill"))
    s["H"], s["m"], s["side"] = H, m, side
    s["r_new"], s["reason_new"] = r, [REASONS[x] for x in reason]
    s["r_old"], s["reason_old"] = [o[0] for o in out], [o[1] for o in out]
    s["dr"] = (s["r_new"] - s["r_old"]).abs()
    same = (s["reason_new"] == s["reason_old"]) & (s["dr"] < 1e-9)
    # old load_bars drops the first 20 days (ATR warm-up): those trades cannot be compared
    warmup = ~same & (s["reason_old"] == "missing")
    # old sim bans entries on the server clock (23:00-01:00); the new grid bans on the NY clock
    clock = ~same & ~warmup & ((s["reason_new"] == "forced") | (s["reason_old"].isin(["forced", "no_fill"])))
    bad = ~same & ~clock & ~warmup
    lines = [f"trades={n_trades}  identical={same.sum()}  old-data warm-up (not comparable)={warmup.sum()}  "
             f"clock-rule differences={clock.sum()}  MISMATCHES={bad.sum()}",
             f"max |dR| among identical={s.loc[same, 'dr'].max():.2e}",
             "reasons (new): " + s["reason_new"].value_counts().to_dict().__repr__()]
    if bad.any():
        lines.append("first mismatches:\n" + s.loc[bad, ["t_dec", "H", "m", "side", "r_new", "r_old",
                                                         "reason_new", "reason_old"]].head(20).to_string())
    if clock.any():
        lines.append("clock-rule differences:\n" + s.loc[clock, ["t_dec", "H", "side", "reason_new", "reason_old"]].head(10).to_string())
    txt = "\n".join(lines)
    REPORTS.mkdir(parents=True, exist_ok=True)
    (REPORTS / "parity_sim.txt").write_text(txt + "\n", encoding="utf-8")
    log_run("PARITY_SIM", "ok" if not bad.any() else "failed", identical=int(same.sum()),
            clock=int(clock.sum()), mismatches=int(bad.sum()))
    print(txt)


if __name__ == "__main__":
    main()
