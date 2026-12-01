"""MT5-style account backtest of the whole book (v1.2 + INTRA-5 C+D TP2 + INTRA-F-6 FIX + arm F) on a $10,000 account,
2026-01-01 → 2026-11-05 (the common end of the three books). Research trades (FxPro Raw costs inside R); risk % of the BALANCE
at entry (compounding), lots = floor(risk $ / (stop × 100 oz) / 0.01) × 0.01, a trade is SKIPPED below 0.01 lot (as the EA:
"lot-below-min"); no cap. Equity = balance + floating P&L at each M1 close (bid/ask via spread not modelled in floating).
Writes reports/account_backtest_2026.md."""
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, "scripts")
from factory_common import load  # noqa: E402
from tsr import config  # noqa: E402

P = config.DATA / "processed"
D = load(); bars = D["bars"]; idx = bars.index; c = bars.close.to_numpy(); A = D["A"]
START, END = pd.Timestamp("2026-01-01", tz="UTC"), pd.Timestamp("2026-11-06", tz="UTC")
DEPOSIT = 10_000.0; OZ_PER_LOT = 100.0; STEP = 0.01

# --- trades: entry bar, exit bar, side, stop $ (per oz), net R, weight, book
v = pd.read_csv(config.REPORTS / "lockbox_v12_trades.csv")
V = pd.DataFrame({"book": "v1.2", "e": v.entry_idx, "x": v.exit_idx, "side": v.side, "stop": v.risk, "r": v.r, "w": v.w})
i5 = pd.read_parquet(P / "intra5_cd_tp2_book.parquet")
I = pd.DataFrame({"book": "INTRA-5", "e": i5.entry_idx, "x": i5.exit_idx_tp2, "side": i5.side, "stop": A[i5.entry_idx.to_numpy() - 1],
                  "r": i5.r_tp2, "w": 1.0})
af = pd.read_parquet(P / "intra_fx_step3_books.parquet"); af = af[af.book.str.startswith("ARM F")]
R0 = pd.read_parquet(P / "intra_f_e2m_rows.parquet", columns=["i", "side"]); L2 = pd.read_parquet(P / "intra_f_stop_labels.parquet")
xmap = pd.Series(L2.x_F15.to_numpy(), index=pd.MultiIndex.from_arrays([R0.i, R0.side]))
F = pd.DataFrame({"book": "INTRA-F", "e": af.entry_idx, "x": xmap.reindex(list(zip(af.i, af.side))).to_numpy(), "side": af.side,
                  "stop": 15.0, "r": af.r, "w": 1.0})
T = pd.concat([V, I, F], ignore_index=True).dropna(subset=["e", "x", "r", "stop"])
T["e"] = T.e.astype(int); T["x"] = T.x.astype(int)
T["t_in"] = idx[T.e]; T["t_out"] = idx[np.minimum(T.x, len(idx) - 1)]
T = T[(T.t_in >= START) & (T.t_in < END)].sort_values(["e", "book"]).reset_index(drop=True)
T["ep"] = bars.open.to_numpy()[T.e]


def run(pct, round_up=False):
    """pct: % risk per book. Event loop: exits before entries on the same bar."""
    ev = sorted([(x, 0, k) for k, x in enumerate(T.x)] + [(e, 1, k) for k, e in enumerate(T.e)])
    bal = DEPOSIT; lots = np.zeros(len(T)); pnl = np.zeros(len(T)); why = np.array([""] * len(T), dtype=object)
    for bar, kind, k in ev:
        if kind == 1:
            risk = bal * pct[T.book[k]] / 100 * T.w[k]
            lt = np.floor(risk / (T.stop[k] * OZ_PER_LOT) / STEP + 1e-9) * STEP
            if lt < STEP:
                if not round_up:
                    why[k] = "lot-below-min"; continue
                lt = STEP                                          # user: open at the minimum lot anyway
            lots[k] = lt; why[k] = "opened"
        elif lots[k] > 0:
            pnl[k] = T.r[k] * T.stop[k] * OZ_PER_LOT * lots[k]; bal += pnl[k]
    X = T.assign(lots=lots, pnl=pnl, status=why)
    # balance and equity curves on M1
    a0, a1 = idx.searchsorted(START), idx.searchsorted(END)
    closed = np.zeros(a1 - a0); flo = np.zeros(a1 - a0)
    for r in X[X.lots > 0].itertuples():
        xo = min(r.x, a1) - a0; ei = r.e - a0
        if xo < len(closed):
            closed[max(xo, 0):] += r.pnl
        seg = slice(max(ei, 0), max(min(xo, len(flo)), 0))
        flo[seg] += r.side * (c[a0:a1][seg] - r.ep) * OZ_PER_LOT * r.lots
    balance = DEPOSIT + closed; equity = balance + flo
    return X, pd.Series(balance, index=idx[a0:a1]), pd.Series(equity, index=idx[a0:a1])


def report(name, pct, round_up=False):
    X, bal, eq = run(pct, round_up)
    O = X[X.lots > 0]; win, loss = O[O.pnl > 0], O[O.pnl <= 0]
    bdd = (bal - bal.cummax()); edd = (eq - eq.cummax())
    bdd_pct = (bdd / bal.cummax()).min() * 100; edd_pct = (edd / eq.cummax()).min() * 100
    seq = np.sign(O.sort_values("t_out").pnl.to_numpy()); runs = []
    cur, n = 0, 0
    for sgn in seq:
        n = n + 1 if sgn == cur else 1; cur = sgn; runs.append((cur, n))
    maxw = max([n for s_, n in runs if s_ > 0], default=0); maxl = max([n for s_, n in runs if s_ <= 0], default=0)
    dly = bal.resample("D").last().dropna().diff().dropna()
    net = bal.iloc[-1] - DEPOSIT
    S = {"scenario": name, "risk % (v1.2 / INTRA-5 / INTRA-F)": f"{pct['v1.2']} / {pct['INTRA-5']} / {pct['INTRA-F']}",
         "signals": len(X), "trades opened": len(O), "skipped (lot < 0.01)": int((X.status == "lot-below-min").sum()),
         "net profit $": net, "return %": 100 * net / DEPOSIT, "gross profit $": win.pnl.sum(), "gross loss $": loss.pnl.sum(),
         "profit factor": win.pnl.sum() / -loss.pnl.sum() if len(loss) else np.nan, "expected payoff $": O.pnl.mean(),
         "win %": 100 * len(win) / max(len(O), 1), "avg win $": win.pnl.mean(), "avg loss $": loss.pnl.mean(),
         "largest win $": O.pnl.max(), "largest loss $": O.pnl.min(), "max consec. wins": maxw, "max consec. losses": maxl,
         "balance DD max $": bdd.min(), "balance DD max %": bdd_pct, "equity DD max $": edd.min(), "equity DD max %": edd_pct,
         "recovery factor": net / -edd.min() if edd.min() < 0 else np.nan, "Sharpe (daily, ann.)": dly.mean() / dly.std() * np.sqrt(252),
         "max open positions": int(max_open(O)), "final balance $": bal.iloc[-1]}
    book = O.groupby("book").agg(trades=("pnl", "size"), net=("pnl", "sum"), win=("pnl", lambda z: 100 * (z > 0).mean()),
                                 avg_lots=("lots", "mean")).round(2)
    skipped = X.groupby("book").status.apply(lambda z: int((z == "lot-below-min").sum())).rename("skipped")
    book = book.join(skipped, how="outer").fillna(0)
    mon = bal.resample("ME").last(); mret = (mon / mon.shift(1).fillna(DEPOSIT) - 1) * 100
    meq = (edd / eq.cummax()).resample("ME").min() * 100
    M = pd.DataFrame({"end balance $": mon.round(0), "return %": mret.round(2), "worst equity DD in month %": meq.round(2)})
    M.index = M.index.strftime("%Y-%m")
    return S, book, M


def max_open(O):
    ev = np.r_[O.e.to_numpy(), O.x.to_numpy() + 0.5]; w = np.r_[np.ones(len(O)), -np.ones(len(O))]
    return np.cumsum(w[np.argsort(ev, kind="stable")]).max() if len(O) else 0


SC = {"A — current EA settings": {"v1.2": 0.25, "INTRA-5": 0.125, "INTRA-F": 0.0625},
      "A+ — current settings, below-min lots OPENED at 0.01": {"v1.2": 0.25, "INTRA-5": 0.125, "INTRA-F": 0.0625},
      "B — smallest workable on $10k (same 4:2:1 ratio)": {"v1.2": 0.60, "INTRA-5": 0.30, "INTRA-F": 0.15}}
md = ["# Account backtest 2026 — v1.2 + INTRA-5 + INTRA-F (+ arm F), $10,000, 2026-01-01 → 2026-11-05\n",
      "Research trades with FxPro Raw costs, compounding on the balance, EA lot rule (floor to 0.01, skip below 0.01), no cap. "
      "Equity = balance + floating P&L on M1 closes. v1.2 = the 2026 lockbox trades (weight 2 = double risk); INTRA-5 = C+D TP2; "
      "INTRA-F = arm F (2026 one-test book). Not a tick replay: fills / spreads at the research model.\n"]
summ = []
for nm, pct in SC.items():
    S, book, M = report(nm, pct, round_up=nm.startswith("A+")); summ.append(S)
    md += [f"\n## {nm}\n", "### By book\n", book.to_markdown(), "\n### By month\n", M.to_markdown()]
md.insert(2, pd.DataFrame(summ).set_index("scenario").T.to_markdown())
(config.REPORTS / "account_backtest_2026.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md))
