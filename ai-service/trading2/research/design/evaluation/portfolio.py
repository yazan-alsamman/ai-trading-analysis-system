"""Multi-position portfolio simulator with the SPEC section 9 risk caps.

Prototype for the evaluation design (research/design/evaluation/DESIGN.md).
It reuses the price rules of research/engine/sim.py (bid bars, ask = bid +
spread, commission per closed part, stop-first inside a bar, BE/trailing from
the next bar, time exits at the bar close) but keeps MANY positions open at
the same time and sizes each one in money with real lot rounding.

Order of events inside one M1 bar k (all positions, deterministic):
  1. day roll-over: remember the day-start equity, clear the daily block.
  2. gap at the open: positions whose stop is beyond the open exit at the open.
  3. entries: orders whose window covers bar k, highest p_win first (tie:
     event_id). Risk caps are checked with the state at the bar open, after 2.
  4. stops inside the bar, for every open position (losses first).
  5. partials and targets inside the bar (not on the fill bar of stop/limit
     orders), for the positions still open.
  6. MFE/MAE, break-even and trailing updates (apply from bar k+1).
  7. time exits at the bar close (session, Friday, gap, news, max_bars, time stop).
  8. mark-to-market at the close; daily-loss block and max-drawdown halt
     (they act from bar k+1, or close everything at this close).

Candidates (one row per candidate event, only rows with selected=True trade):
  event_id, pos (decision bar, fills from pos+1), side (+1/-1), entry_kind
  (market|stop|limit), entry_price, sl, tp, expiry (bars, default 1),
  max_bars (optional), atr_ref, p_win, grade (A|B|C), selected, setup.
"""
from __future__ import annotations

import math
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))   # research/
from engine.config import CONTRACT, FORBIDDEN_ENTRY, LOT_STEP, POINT, Costs  # noqa: E402
from engine.data import Arrays  # noqa: E402
from engine.sim import Manage  # noqa: E402


@dataclass
class RiskSettings:
    """SPEC section 9, per account. Percent values are % of balance."""
    start_balance: float = 10_000.0
    risk_pct: float = 1.0
    grade_mult: dict = field(default_factory=lambda: {"A": 1.5, "B": 1.0, "C": 0.5})
    max_risk_per_trade: float = 2.0
    max_open_risk: float = 3.0          # sum of risk of positions whose stop is still below break-even
    max_daily_loss: float = 4.0         # vs the day-start equity, checked at each bar close
    max_drawdown: float = 15.0          # vs the equity peak (bar closes) -> close all and halt
    max_positions: int = 3
    max_spread_pts: float = 60.0        # bar spread incl. safety, in points
    allow_scale_in: bool = True
    scale_in_rule: str = "stop_at_be"   # stop_at_be (SPEC) | none (stack freely; diagnostics)
    hedge_policy: str = "block"         # block | allow (opposite side while a position is open)
    daily_loss_action: str = "block"    # block new entries | close_all and block
    slip_margin_pts: float = 0.0        # added to the loss per lot when sizing (SPEC lot formula)


@dataclass
class _Pos:
    eid: object
    side: int
    fill: float
    sl0: float
    sl: float
    tp: float
    r_px: float
    lots0: float
    lots: float
    j: int
    i: int
    max_bars: int | None
    atr_ref: float
    grade: str
    p_win: float
    setup: str
    kind: str
    pnl_usd: float = 0.0
    best: float = -math.inf
    worst: float = math.inf
    moved: bool = False
    partial_done: bool = False
    partial_lots: float = 0.0

    def net_r(self, px: float, comm: float) -> float:
        return (self.side * (px - self.fill) - comm) / self.r_px

    def level(self, r: float, comm: float) -> float:
        return self.fill + self.side * (comm + r * self.r_px)

    def risk_usd(self, comm: float) -> float:
        """Money lost if the CURRENT stop is hit (0 when the stop is at/after break-even)."""
        return max(0.0, self.lots * CONTRACT * (self.side * (self.fill - self.sl) + comm))


def _floor_lots(x: float) -> float:
    return math.floor(x / LOT_STEP + 1e-9) * LOT_STEP


def _forbidden(mod: int) -> bool:
    a, b = FORBIDDEN_ENTRY
    return (mod >= a or mod < b) if a > b else (a <= mod < b)


def simulate_portfolio(arr: Arrays, cands: pd.DataFrame, manage: Manage, costs: Costs,
                       risk: RiskSettings | None = None) -> dict:
    """Returns {"trades", "blocked", "daily", "equity_low"}.
    trades: one row per filled position (money and R). blocked: selected
    candidates that did not trade and why. daily: per visited server day."""
    risk = risk or RiskSettings()
    n = len(arr.open)
    comm, slip = costs.comm_px, costs.slip_px
    max_sp = risk.max_spread_pts * POINT
    c = cands[cands["selected"].astype(bool)].copy() if "selected" in cands else cands.copy()
    for col, default in (("expiry", 1), ("p_win", 0.5), ("grade", "B"), ("setup", ""), ("max_bars", np.nan),
                         ("atr_ref", np.nan), ("entry_kind", "market"), ("entry_price", np.nan), ("tp", np.nan)):
        if col not in c:
            c[col] = default
    c["expiry"] = c["expiry"].fillna(1).astype(int)
    c = c.sort_values(["pos", "p_win", "event_id"], ascending=[True, False, True], kind="stable")
    queue = list(c.itertuples(index=False))
    qi = 0
    pending: list = []
    open_: list[_Pos] = []
    trades, blocked = [], []
    balance = risk.start_balance
    peak = balance
    halted = False
    day = None
    day_start = balance
    day_blocked = False
    daily = {}
    eq_low = balance
    day_of = arr.time.astype("datetime64[D]")

    def close(p: _Pos, k: int, px: float, reason: str):
        nonlocal balance
        pnl = p.lots * CONTRACT * (p.side * (px - p.fill) - comm)
        balance += pnl
        p.pnl_usd += pnl
        best = max(p.best, p.net_r(px, comm)) if p.best > -math.inf else p.net_r(px, comm)
        worst = min(p.worst, p.net_r(px, comm))
        trades.append({
            "event_id": p.eid, "setup": p.setup, "side": p.side, "grade": p.grade, "p_win": p.p_win,
            "signal_time": arr.time[p.i], "entry_time": arr.time[p.j], "exit_time": arr.time[k],
            "entry": p.fill, "exit": px, "sl0": p.sl0, "tp": p.tp, "r_px": p.r_px, "lots": p.lots0,
            "partial_lots": p.partial_lots, "risk_usd": p.lots0 * CONTRACT * p.r_px, "pnl_usd": p.pnl_usd,
            "r": p.pnl_usd / (p.lots0 * CONTRACT * p.r_px), "mfe_r": best, "mae_r": worst,
            "bars": k - p.j + 1, "reason": reason, "balance_after": balance,
        })
        open_.remove(p)

    def floating(price_of) -> float:
        return sum(p.lots * CONTRACT * (p.side * (price_of(p) - p.fill) - comm) for p in open_)

    k = 0
    while True:
        if not open_ and not pending:
            if qi >= len(queue):
                break
            k = max(k, int(queue[qi].pos) + 1)
        if k >= n:
            break
        # admit orders decided at bar k-1 or earlier
        while qi < len(queue) and int(queue[qi].pos) + 1 <= k:
            s = queue[qi]
            qi += 1
            last = min(int(s.pos) + int(s.expiry), n - 1)
            if last >= k:
                pending.append((s, last))
        sp, o, h, l, cl = arr.spread[k], arr.open[k], arr.high[k], arr.low[k], arr.close[k]

        def exit_side(p: _Pos, px: float) -> float:
            return px if p.side > 0 else px + sp

        # 1. day roll-over
        d = day_of[k]
        if d != day:
            day = d
            day_start = balance + floating(lambda p: exit_side(p, o))
            day_blocked = False
            daily.setdefault(d, {"start_equity": day_start, "entries": 0, "blocked": 0})

        # 2. gap through the stop at the open
        for p in list(open_):
            ex_o = exit_side(p, o)
            if k > p.j and ((p.side > 0 and ex_o <= p.sl) or (p.side < 0 and ex_o >= p.sl)):
                close(p, k, ex_o - p.side * slip, "stop_gap")

        # 3. entries, best p_win first
        pending.sort(key=lambda x: (-float(x[0].p_win), str(x[0].event_id)))
        keep = []
        for s, last in pending:
            side = int(s.side)
            mf = "news_window" if arr.blocked[k] else "forbidden_hours" if _forbidden(arr.mod[k]) \
                else "max_spread" if sp > max_sp else None
            if mf:                                       # same as the engine: the order is cancelled
                blocked.append({"event_id": s.event_id, "time": arr.time[k], "reason": mf})
                continue
            kind, price = s.entry_kind, s.entry_price
            fill = ref = None
            if kind == "market":
                ref = o + sp if side > 0 else o
                fill = ref + side * slip
            elif kind == "stop":
                if side > 0 and h + sp >= price:
                    ref = max(price, o + sp)
                elif side < 0 and l <= price:
                    ref = min(price, o)
                if ref is not None:
                    fill = ref + side * slip
            elif kind == "limit":
                if side > 0 and l + sp <= price:
                    fill = ref = min(price, o + sp)
                elif side < 0 and h >= price:
                    fill = ref = max(price, o)
            if fill is None:
                if k < last:
                    keep.append((s, last))
                else:
                    blocked.append({"event_id": s.event_id, "time": arr.time[k], "reason": "not_filled"})
                continue
            reason = _gate(s, side, fill, ref, open_, risk, balance, halted, day_blocked, comm)
            if isinstance(reason, str):
                blocked.append({"event_id": s.event_id, "time": arr.time[k], "reason": reason})
                daily[d]["blocked"] += 1
                continue
            lots = reason
            dist = side * (fill - float(s.sl))
            mb = None if pd.isna(s.max_bars) else int(s.max_bars)
            open_.append(_Pos(eid=s.event_id, side=side, fill=fill, sl0=float(s.sl), sl=float(s.sl),
                              tp=float(s.tp) if not pd.isna(s.tp) else math.nan, r_px=dist + comm, lots0=lots,
                              lots=lots, j=k, i=int(s.pos), max_bars=mb if mb is not None else manage.max_bars,
                              atr_ref=float(s.atr_ref) if not pd.isna(s.atr_ref) else math.nan,
                              grade=str(s.grade), p_win=float(s.p_win), setup=str(s.setup), kind=kind))
            daily[d]["entries"] += 1
        pending = keep

        # 4. stops inside the bar (all positions, before any favourable event)
        for p in list(open_):
            adv = exit_side(p, l if p.side > 0 else h)
            if (p.side > 0 and adv <= p.sl) or (p.side < 0 and adv >= p.sl):
                close(p, k, p.sl - p.side * slip, "stop_moved" if p.moved else "sl")

        # 5. partials and targets
        for p in list(open_):
            fav = exit_side(p, h if p.side > 0 else l)
            ex_o = exit_side(p, o)
            mid_fill = (k == p.j and p.kind != "market")
            if mid_fill:
                continue
            if manage.partial_at_r is not None and not p.partial_done:
                lv = p.level(manage.partial_at_r, comm)
                if (p.side > 0 and fav >= lv) or (p.side < 0 and fav <= lv):
                    px = (max(lv, ex_o) if p.side > 0 else min(lv, ex_o)) if k > p.j else lv
                    cut = _floor_lots(p.lots * manage.partial_frac)
                    p.partial_done = True
                    if LOT_STEP <= cut < p.lots - 1e-9:      # real lot rounding: 0.01 lot cannot be split
                        pnl = cut * CONTRACT * (p.side * (px - p.fill) - comm)
                        balance += pnl
                        p.pnl_usd += pnl
                        p.lots = round(p.lots - cut, 2)
                        p.partial_lots = cut
            if not math.isnan(p.tp) and ((p.side > 0 and fav >= p.tp) or (p.side < 0 and fav <= p.tp)):
                px = (max(p.tp, ex_o) if p.side > 0 else min(p.tp, ex_o)) if k > p.j else p.tp
                close(p, k, px, "tp")

        # 6. stats, break-even and trailing (from the next bar)
        for p in open_:
            fav = exit_side(p, h if p.side > 0 else l)
            adv = exit_side(p, l if p.side > 0 else h)
            p.best = max(p.best, p.net_r(fav, comm))
            p.worst = min(p.worst, p.net_r(adv, comm))
            if manage.be_at_r is not None and p.best >= manage.be_at_r:
                new = p.level(manage.be_lock_r, comm)
                if (p.side > 0 and new > p.sl) or (p.side < 0 and new < p.sl):
                    p.sl, p.moved = new, True
            if manage.trail_start_r is not None and p.best >= manage.trail_start_r and not math.isnan(p.atr_ref):
                new = p.level(p.best, comm) - p.side * manage.trail_atr * p.atr_ref
                if (p.side > 0 and new > p.sl) or (p.side < 0 and new < p.sl):
                    p.sl, p.moved = new, True

        # 7. time exits at the close (market orders: slippage applies)
        nxt_gap = (k + 1 >= n) or ((arr.time[k + 1] - arr.time[k]) > np.timedelta64(manage.exit_on_gap_min, "m"))
        for p in list(open_):
            ex_c = exit_side(p, cl)
            held = k - p.j + 1
            why = None
            if manage.flat_minute is not None and arr.mod[k] >= manage.flat_minute:
                why = "session"
            elif manage.friday_flat_minute is not None and arr.dow[k] == 4 and arr.mod[k] >= manage.friday_flat_minute:
                why = "friday"
            elif nxt_gap:
                why = "gap"
            elif manage.news_policy != "none" and arr.mins_to_a[k] <= manage.news_lead_min and (
                    manage.news_policy == "close" or p.net_r(ex_c, comm) <= 0):
                why = "news"
            if why is None and manage.news_policy == "be" and arr.mins_to_a[k] <= manage.news_lead_min:
                new = p.level(0.0, comm)                 # engine bug fixed: BE move no longer skips max_bars
                if (p.side > 0 and new > p.sl) or (p.side < 0 and new < p.sl):
                    p.sl, p.moved = new, True
            if why is None and p.max_bars is not None and held >= p.max_bars:
                why = "max_bars"
            elif why is None and manage.time_stop_bars is not None and held >= manage.time_stop_bars \
                    and p.best < manage.time_stop_min_r:
                why = "time_stop"
            if why is not None:
                close(p, k, ex_c - p.side * slip, why)

        # 8. mark-to-market and account-level stops
        eq_close = balance + floating(lambda p: exit_side(p, cl))
        eq_worst = balance + floating(lambda p: exit_side(p, l if p.side > 0 else h))
        eq_low = min(eq_low, eq_worst)
        peak = max(peak, eq_close)
        daily[d]["end_equity"] = eq_close
        daily[d]["min_equity"] = min(daily[d].get("min_equity", eq_close), eq_worst)
        if not halted and (eq_close / peak - 1) * 100 <= -risk.max_drawdown:
            halted = True
            for p in list(open_):
                close(p, k, exit_side(p, cl) - p.side * slip, "dd_halt")
        if not day_blocked and (eq_close / day_start - 1) * 100 <= -risk.max_daily_loss:
            day_blocked = True
            if risk.daily_loss_action == "close_all":
                for p in list(open_):
                    close(p, k, exit_side(p, cl) - p.side * slip, "daily_loss")
        k += 1

    if open_:                                            # ran out of data
        k = n - 1
        for p in list(open_):
            close(p, k, arr.close[k] if p.side > 0 else arr.close[k] + arr.spread[k], "end")
    dl = pd.DataFrame.from_dict(daily, orient="index")
    dl.index.name = "day"
    return {"trades": pd.DataFrame(trades), "blocked": pd.DataFrame(blocked, columns=["event_id", "time", "reason"]),
            "daily": dl, "equity_low": eq_low, "final_balance": balance, "halted": halted}


def _gate(s, side, fill, ref, open_, risk: RiskSettings, balance, halted, day_blocked, comm):
    """Risk caps in a fixed order. Returns the lot size, or the name of the blocking rule."""
    if halted:
        return "halted"
    if day_blocked:
        return "daily_loss"
    if len(open_) >= risk.max_positions:
        return "max_positions"
    same = [p for p in open_ if p.side == side]
    if any(p.side != side for p in open_) and risk.hedge_policy == "block":
        return "hedge"
    if same:
        if not risk.allow_scale_in:
            return "scale_in_off"
        if risk.scale_in_rule == "stop_at_be" and any(p.risk_usd(comm) > 1e-6 for p in same):
            return "scale_in_not_be"
    sl = float(s.sl)
    if not side * (fill - sl) > 0:
        return "bad_stop"
    pct = min(risk.risk_pct * risk.grade_mult.get(str(s.grade), 1.0), risk.max_risk_per_trade)
    loss_per_lot = (side * (ref - sl) + comm + risk.slip_margin_pts * POINT) * CONTRACT
    lots = _floor_lots(balance * pct / 100 / loss_per_lot)
    if lots < LOT_STEP:
        return "lot_min"
    new_risk = lots * CONTRACT * (side * (fill - sl) + comm)
    open_risk = sum(p.risk_usd(comm) for p in open_)
    if open_risk + new_risk > risk.max_open_risk / 100 * balance + 1e-9:
        return "open_risk"
    return lots
