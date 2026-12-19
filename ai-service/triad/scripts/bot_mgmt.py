"""Management variants on the bot replica (user 2026-11-27): no filter, only HOW the trade is managed. Fixed before running.
Candidates and book as bot_filter.py (2024-01 → 2026-11-26, STANDARD costs, one setup at a time).
Grid: target {0.4, 0.6, 1.0} × stop  ×  E2 {none, same lot ×1, double ×2}  ×  break-even {off, SL → entry after +0.5 × stop}.
Choose on SELECT (2024-01 → 2025-06: best avg R with ≥ 4 setups/day), check VALIDATE (2025 H2), then TEST 2026 once.
GATE: VALIDATE avg R > replica's; TEST avg R ≥ +0.05, t ≥ 2, ≥ 4/day, and above the replica (0.4 / ×2 / off) in TEST."""
import io, sys
from contextlib import redirect_stdout
import numpy as np, pandas as pd
from numba import njit
sys.path.insert(0, "scripts")
import importlib
src = open("scripts/bot_filter.py", encoding="utf-8").read()
cut = src.index("@njit(cache=True)" + chr(10) + "def candidates")
ns = {}
with redirect_stdout(io.StringIO()):
    exec(compile(src[:cut], "bot_filter_head", "exec"), ns)      # data + arrays only
o, h, l, c, spr, A, end_i, ok, idx, STD = (ns[k] for k in ("o", "h", "l", "c", "spr", "A", "end_i", "ok", "idx", "STD"))
from tsr import config


@njit(cache=True)
def cands(o, h, l, c, spr, A, end_i, ok, slip, tpm, e2m, be):
    n = len(c); out = []
    for i in range(61, n - 2):
        if not ok[i] or not np.isfinite(A[i]):
            continue
        m60, m15, m5 = c[i] - c[i - 60], c[i] - c[i - 15], c[i] - c[i - 5]
        s = 1 if (m60 >= 0.3 * A[i] and m15 > 0 and m5 < 0) else (-1 if (m60 <= -0.3 * A[i] and m15 < 0 and m5 > 0) else 0)
        if s == 0:
            continue
        k = i + 1
        e1 = o[k] + (spr[k] if s > 0 else 0.0) + s * slip
        stop = (l[i - 44:i + 1].min() - 0.05 * A[i]) if s > 0 else (h[i - 44:i + 1].max() + spr[i] + 0.05 * A[i])
        d = min(max(s * (e1 - stop), 0.3 * A[i]), 1.5 * A[i])
        stop = e1 - s * d; tp = e1 + s * tpm * d; e2p = e1 - s * 0.15 * d
        e2 = 0.0; f2 = False; pnl1 = 0.0; pnl2 = 0.0; done = False; moved = False
        last = end_i[k]; j = k
        while j <= last:
            if e2m > 0 and not f2 and j > k and not moved:
                if (s > 0 and l[j] + spr[j] <= e2p) or (s < 0 and h[j] >= e2p):
                    f2 = True; e2 = min(e2p, o[j] + spr[j]) if s > 0 else max(e2p, o[j])
            adv = l[j] if s > 0 else h[j] + spr[j]
            fav = h[j] if s > 0 else l[j] + spr[j]
            if s * (adv - stop) <= 0:
                px = stop - s * slip; pnl1 = s * (px - e1); pnl2 = s * (px - e2) if f2 else 0.0; done = True; break
            if j > k and s * (fav - tp) >= 0:
                pnl1 = s * (tp - e1); pnl2 = s * (tp - e2) if f2 else 0.0; done = True; break
            if be and not moved and s * (fav - e1) >= 0.5 * d:
                stop = e1; moved = True
            j += 1
        if not done:
            j = min(last + 1, n - 1); px = o[j] + (spr[j] if s < 0 else 0.0) - s * slip
            pnl1 = s * (px - e1); pnl2 = s * (px - e2) if f2 else 0.0
        risk = d + (e2m * s * (e2 - (e1 - s * d)) if f2 else 0.0)
        out.append((i, (pnl1 + e2m * pnl2) / risk, j))
    return out


def book(C):
    take, busy = [], -1
    for r in C.itertuples():
        if r.i <= busy:
            continue
        take.append(r.Index); busy = r.j
    return C.loc[take]


rows = []
for tpm in (0.4, 0.6, 1.0):
    for e2m in (0.0, 1.0, 2.0):
        for be in (False, True):
            C = pd.DataFrame(cands(o, h, l, c, spr, A, end_i, ok, STD.slip_market, tpm, e2m, be), columns=["i", "R", "j"])
            Bk = book(C)
            ts = idx[Bk.i.to_numpy()]
            day = ts.tz_convert("America/New_York").date
            row = {"target": tpm, "E2 lot": e2m, "BE at +0.5": be}
            for pn, m in (("SELECT", ts < pd.Timestamp("2025-07-01", tz="UTC")),
                          ("VALIDATE", (ts >= pd.Timestamp("2025-07-01", tz="UTC")) & (ts < pd.Timestamp("2026-01-01", tz="UTC"))),
                          ("TEST", ts >= pd.Timestamp("2026-01-01", tz="UTC"))):
                r = Bk.R.to_numpy()[m]
                row[f"{pn} avg R"] = r.mean(); row[f"{pn} t"] = r.mean() / (r.std() / np.sqrt(len(r)))
                row[f"{pn} /day"] = len(r) / len(set(np.asarray(day)[m]))
            rows.append(row)
            print(row, flush=True)
T = pd.DataFrame(rows)
base = T[(T.target == 0.4) & (T["E2 lot"] == 2.0) & (~T["BE at +0.5"])].iloc[0]
cand = T[T["SELECT /day"] >= 4].sort_values("SELECT avg R", ascending=False).iloc[0]
ok_ = cand["VALIDATE avg R"] > base["VALIDATE avg R"] and cand["TEST avg R"] >= 0.05 and cand["TEST t"] >= 2 and cand["TEST /day"] >= 4 \
    and cand["TEST avg R"] > base["TEST avg R"]
md = [__doc__.replace("\n", "  \n"), T.round(3).to_markdown(index=False),
      f"\nChosen on SELECT: target {cand.target}, E2 ×{cand['E2 lot']}, BE {cand['BE at +0.5']} → **{'PASS' if ok_ else 'FAIL'}**"]
(config.REPORTS / "bot_mgmt.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[1:]))
