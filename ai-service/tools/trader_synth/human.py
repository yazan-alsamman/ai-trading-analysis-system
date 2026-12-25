"""The human layer "h" of the synthetic trader generator (step E4d, preregistration
E4d-robustness-v1): imperfect, human-like behaviour on top of generator v1.3.

Off by default: ``generator.simulate(..., human=None)`` runs v1.3 unchanged. With a ``Human``
attached, the trader keeps every base decision of v1.3 (its own random stream is untouched) and
h intervenes from its own stream, seeded from the trader's seed and the label "h":

    H1 drift       switch to a second archetype after a 10% drawdown of the closed balance, or at
                   a point drawn in 30-70% of the history's target trades, whichever comes first
    H2 tilt        after a losing streak of 3, a burst of 3-8 trades within 60 minutes, size
                   x1.5-3, stop omitted with probability 0.5
    H3 stops       stop omitted at entry, moved away once when price comes within 30% of the stop
                   distance, or the trade closed early by hand
    H4 activity    skipped weeks, skipped days, entries moved off the trader's session
    H5 sizing      lots rounded to common values, a rare fat-finger x5 (always within the broker
                   specification and the margin cap)
    H6 careful     a careful type's trade without target, or held through the Friday close

Probabilities per severity come from the pre-registration's [human] tables. Every trade h
touches carries an ``h`` field with the codes applied (it is not part of the engine's input).
"""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass, field

import numpy as np

SEVERITIES = ("light", "medium", "heavy")
H_LABEL = int.from_bytes(hashlib.sha256(b"h").digest()[:4], "big")
DAY = 1440
FRIDAY = 4


def h_rng(seed: int, index: int) -> np.random.Generator:
    """The h stream of one trader: SeedSequence([trader seed, trader index, H_LABEL])."""
    return np.random.Generator(np.random.PCG64(np.random.SeedSequence([seed, index, H_LABEL])))


def _weekday(day: int) -> int:
    return (day + 3) % 7  # Monday = 0; day 0 = 1970-01-01, a Thursday


@dataclass
class Human:
    """The h state of one trader. ``cfg``: the pre-registration's [human] table."""

    cfg: dict
    severity: str
    seed: int
    index: int
    first: str
    archetypes: list[str]
    gcfg: dict
    rng: np.random.Generator = field(init=False)
    events: list[tuple[float, str]] = field(default_factory=list)  # (minute, code)
    switched_at: float | None = None
    switched_after_closes: int | None = None
    switch_reason: str | None = None
    bursts: list[float] = field(default_factory=list)  # loss-close minutes that began a burst
    weeks: dict = field(default_factory=dict)
    off_session: set = field(default_factory=set)

    def __post_init__(self) -> None:
        if self.severity not in SEVERITIES:
            raise ValueError(f"unknown severity {self.severity!r}")
        from tools.trader_synth.generator import draw_params

        self.level = SEVERITIES.index(self.severity)
        self.rng = h_rng(self.seed, self.index)
        r = self.rng
        # per trader, always drawn in this order (the same draws at every severity)
        self.drift_u = float(r.random())
        others = [a for a in self.archetypes if a != self.first]
        self.second = others[int(r.integers(len(others)))]
        self.second_params = draw_params(self.gcfg, self.second, r)
        self.drift_point = float(r.uniform(0.30, 0.70))
        self.drifts = self.drift_u < self.p("h1_drift", "per_trader")
        self.peak = None

    def p(self, table: str, key: str) -> float:
        return float(self.cfg[table][key][self.level])

    def note(self, minute: float, code: str) -> None:
        self.events.append((float(minute), code))

    @property
    def first_minute(self) -> float | None:
        return min((m for m, _ in self.events), default=None)

    @property
    def switched(self) -> bool:
        return self.switched_at is not None

    def archetype_now(self) -> str:
        return self.second if self.switched else self.first

    # -- H1: drift, checked at the start of each UTC day of the history window --------------------
    def day_start(self, day: int, balance: float, closes: int, target: int) -> None:
        if not self.drifts or self.switched:
            return
        self.peak = balance if self.peak is None else max(self.peak, balance)
        reason = None
        if balance <= 0.9 * self.peak:
            reason = "drawdown"
        elif closes >= math.ceil(self.drift_point * target):
            reason = "point"
        if reason is not None:
            self.switched_at = float(day * DAY)
            self.switched_after_closes = closes
            self.switch_reason = reason
            self.note(day * DAY, "H1")

    # -- H4: the day's planned entries ------------------------------------------------------------
    def day_entries(self, day: int, entries: list[int], trader) -> list[int]:
        r = self.rng
        week = day - _weekday(day)
        if week not in self.weeks:
            self.weeks[week] = float(r.random()) < self.p("h4_activity", "skip_week")
        skip_day = float(r.random()) < self.p("h4_activity", "skip_day")
        if not entries:
            return entries
        if self.weeks[week] or skip_day:
            self.note(day * DAY, "H4w" if self.weeks[week] else "H4d")
            return []
        out = []
        for k in entries:
            u = float(r.random())
            if u < self.p("h4_activity", "off_session"):
                moved = self._off_session_bar(day, trader)
                if moved is not None:
                    self.off_session.add(moved)
                    self.note(day * DAY, "H4o")  # the day it was planned
                    out.append(moved)
                    continue
            out.append(k)
        return sorted(out)

    def _off_session_bar(self, day: int, trader) -> int | None:
        p, m = trader.p, trader.m
        a = int(np.searchsorted(p.t, day * DAY))
        b = int(np.searchsorted(p.t, (day + 1) * DAY))
        if b <= a:
            return None
        window = trader.shared.get("window")
        if window is not None:
            start, hours = window
            hour = m.server_hour[a:b]
            outside = (hour < start) | (hour >= start + hours)
        else:
            from tools.trader_synth.generator import SESSIONS

            outside = m.session[a:b] != SESSIONS.index(trader.shared["primary_session"])
        idx = np.flatnonzero(outside & p.is_open[a:b])
        if not len(idx):
            return None
        return a + int(idx[int(self.rng.integers(len(idx)))])

    # -- H2: a burst after a losing streak --------------------------------------------------------
    def after_loss(self, trader, close_minute: float, pending: list) -> None:
        import heapq

        if trader.loss_streak < 3:
            return
        if self.bursts and close_minute - self.bursts[-1] < DAY:
            return
        r = self.rng
        if float(r.random()) >= self.p("h2_tilt", "per_loss_streak"):
            return
        cfg = self.cfg["h2_tilt"]
        n = int(r.integers(cfg["burst_trades"][0], cfg["burst_trades"][1] + 1))
        times = np.sort(close_minute + r.uniform(0.0, cfg["burst_window_minutes"], n))
        mult = float(r.uniform(*cfg["size_multiple"]))
        self.bursts.append(float(close_minute))
        self.note(close_minute, "H2")
        for when in times:
            side = 1 if r.random() < 0.5 else -1
            omit = bool(r.random() < cfg["stop_omitted"])
            heapq.heappush(pending, (float(when), 2, (side, mult, omit)))

    # -- H3, H5, H6: one entry ---------------------------------------------------------------------
    def trade_plan(self, minute: float, careful: bool) -> dict:
        """Every per-trade draw, always made in this order."""
        r = self.rng
        u = r.random(7)
        f_move = float(r.uniform(1.5, 2.5))
        frac = float(r.uniform(0.1, 0.5))
        friday = _weekday(int(minute // DAY)) == FRIDAY
        return {
            "omit_stop": u[0] < self.p("h3_stops", "omit_at_entry"),
            "move_away": u[1] < self.p("h3_stops", "move_away_once"),
            "close_early": u[2] < self.p("h3_stops", "close_early_by_hand"),
            "round_common": u[3] < self.p("h5_sizing", "round_common"),
            "fat_finger": u[4] < self.p("h5_sizing", "fat_finger"),
            "no_target": careful and u[5] < self.p("h6_careful", "no_target"),
            "friday_hold": careful and friday and u[6] < self.p("h6_careful", "friday_hold"),
            "f_move": f_move,
            "early_fraction": frac,
        }

    def size(self, lots: float, plan: dict, cap: float, costs: dict) -> tuple[float, list[str]]:
        """H5 on a lot that already passed v1.3's rounding and margin cap."""
        codes = []
        if plan["round_common"]:
            common = self.cfg["h5_sizing"]["common_lots"]
            allowed = [v for v in common if v <= cap] or [costs["min_lot"]]
            new = min(allowed, key=lambda v: (abs(math.log(v / max(lots, 1e-9))), v))
            if new != lots:
                codes.append("H5r")
            lots = new
        if plan["fat_finger"]:
            lots *= 5.0
            codes.append("H5f")
        step = costs["lot_step"]
        lots = min(lots, cap, costs["max_lot"])
        lots = round(math.floor(lots / step + 1e-9) * step, 2)
        return max(lots, costs["min_lot"]), codes

    def summary(self) -> dict:
        return {
            "severity": self.severity,
            "drift_drawn": self.drifts,
            "drift": self.switched,
            "second": self.second if self.switched else None,
            "switched_at": self.switched_at,
            "switched_after_closes": self.switched_after_closes,
            "switch_reason": self.switch_reason,
            "bursts": len(self.bursts),
            "first_intervention": self.first_minute,
            "events": len(self.events),
        }
