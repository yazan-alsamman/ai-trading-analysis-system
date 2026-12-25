"""The synthetic trader generator (steps E3a and E3a2; decisions 73, 74, 83; guide Section 6).

One trader = one ``Spec`` (split, index, archetype or blend pair, target length, strata) and one
random stream from ``SeedSequence([split seed, index])``. ``simulate`` trades it on the split's
M1 bars (``prices.SplitPrices``) through its history window and its hidden 6-month future window,
and returns the history in the engine's own ``History`` structure plus the future label. The rules
are written in docs/trader/generator.md and the values in config/generator_v1*.toml.

Version 1.2 (E3a2) adds the broker's costs (commission per deal, swap), sizing modes, a skill per
archetype, narrow session windows and the regime of the 20 trading days ending at the history's
last trade. Every v1.2 rule is keyed on the configuration (``is_v12``), so v1.1 still reproduces
the E3a dataset unchanged.

Only this module looks at prices after an entry (the skill peek and the exit path). The feature
engine never imports it; it reads the history through ``ClippedPrices``, which refuses any bar
after the history's last close.
"""

import heapq
import math
import tomllib
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from itertools import combinations
from pathlib import Path

import numpy as np

from app.trader.engine.config import file_hash
from app.trader.engine.history import Trade, normalise
from tools.trader_synth.prices import SplitPrices, to_minute, to_time

CONFIG_DIR = Path(__file__).resolve().parent / "config"
GENERATOR_V1_PATH = CONFIG_DIR / "generator_v1.toml"
# The E3a dataset uses version 1.1: the correction the pre-registration allows (see generator.md).
GENERATOR_PATH = CONFIG_DIR / "generator_v1_1.toml"
PREREG_PATH = CONFIG_DIR / "preregistration_E3.toml"
# The E3a2 dataset uses version 1.2 under its own pre-registration; E3a3 uses version 1.3.
GENERATOR_V12_PATH = CONFIG_DIR / "generator_v1_2.toml"
PREREG_E3A2_PATH = CONFIG_DIR / "preregistration_E3a2.toml"
GENERATOR_V13_PATH = CONFIG_DIR / "generator_v1_3.toml"
PREREG_E3A3_PATH = CONFIG_DIR / "preregistration_E3a3.toml"

SESSIONS = ["asia", "london", "london_new_york_overlap", "new_york", "late"]
TRENDS = ["up", "down", "range"]
VOLS = ["high", "low"]
DAY = 1440


def is_v12(gcfg: dict) -> bool:
    return "sizing" in gcfg


def load_toml(path: Path) -> tuple[dict, str]:
    raw = path.read_bytes()
    return tomllib.loads(raw.decode("utf-8")), file_hash(raw)


def months_later(day: date, months: int) -> date:
    y, m = divmod(day.month - 1 + months, 12)
    year, month = day.year + y, m + 1
    for d in (day.day, 30, 29, 28):
        try:
            return date(year, month, d)
        except ValueError:
            continue
    raise ValueError(day)


# --- the plan: who is generated (pre-registered counts and strata) --------------------------------


@dataclass(frozen=True)
class Spec:
    split: str
    index: int
    trader_id: str
    kind: str  # "pure" or "blend"
    first: str  # archetype (pure) or the pair's first archetype
    second: str | None
    target: int
    year: int
    regime: tuple[str, str]  # planned (trend, volatility)
    seed: int


def split_years(start: date, end: date) -> list[int]:
    latest = months_later(end + timedelta(days=1), -6) - timedelta(days=1)
    return list(range(start.year, latest.year + 1))


def plan_split(prereg: dict, split: str) -> list[Spec]:
    s = prereg["splits"][split]
    start, end = date.fromisoformat(s["start"]), date.fromisoformat(s["end"])
    years = split_years(start, end)
    targets = prereg["strata"]["history_targets"]
    cells = [(t, v) for t in TRENDS for v in VOLS]
    counts = prereg["counts"]
    archetypes = counts["archetypes"]
    groups: list[tuple[str, str, str | None, int]] = [
        ("pure", a, None, counts["pure_per_archetype"][split]) for a in archetypes
    ]
    groups += [
        ("blend", a, b, counts["blends_per_pair"][split]) for a, b in combinations(archetypes, 2)
    ]
    out, index = [], 0
    for kind, a, b, n in groups:
        for k in range(n):
            out.append(
                Spec(
                    split=split,
                    index=index,
                    trader_id=f"{split}-{index:05d}",
                    kind=kind,
                    first=a,
                    second=b,
                    target=targets[k % len(targets)],
                    year=years[(k // len(targets)) % len(years)],
                    regime=cells[(k // (len(targets) * len(years))) % len(cells)],
                    seed=int(s["seed"]),
                )
            )
            index += 1
    return out


def plan_candidates(prereg: dict, split: str) -> list[Spec]:
    """E3a2 (B7): about ``candidate_factor`` x the needed traders of every group (archetype or
    blend pair), with the same strata cycle as ``plan_split``; quota selection keeps the counts."""
    factor = prereg["selection"]["candidate_factor"]
    counts = dict(prereg["counts"])
    counts["pure_per_archetype"] = {
        k: math.ceil(factor * v) for k, v in counts["pure_per_archetype"].items()
    }
    counts["blends_per_pair"] = {
        k: math.ceil(factor * v) for k, v in counts["blends_per_pair"].items()
    }
    return plan_split({**prereg, "counts": counts}, split)


def group_of(spec: Spec) -> str:
    return spec.first if spec.kind == "pure" else f"{spec.first}+{spec.second}"


def rng_for(spec: Spec, salt: int = 0) -> np.random.Generator:
    seq = np.random.SeedSequence([spec.seed, spec.index] + ([salt] if salt else []))
    return np.random.Generator(np.random.PCG64(seq))


# --- trader parameters ----------------------------------------------------------------------------


def draw_params(gcfg: dict, archetype: str, rng: np.random.Generator) -> dict:
    """One draw of every behaviour parameter of ``archetype`` (common values where the archetype
    names none). Keys are visited in sorted order, so the draw is stable."""
    ranges = {**gcfg["common"], **gcfg["archetypes"][archetype]}
    logs = set(gcfg["draw"]["log_uniform"])
    out: dict = {}
    for key in sorted(ranges):
        value = ranges[key]
        if key in ("primary_session", "account_size"):
            continue
        if isinstance(value, list) and len(value) == 2:
            lo, hi = value
            if isinstance(lo, int) and isinstance(hi, int):
                out[key] = int(rng.integers(lo, hi + 1))
            elif key in logs and lo > 0:
                out[key] = float(math.exp(rng.uniform(math.log(lo), math.log(hi))))
            else:
                out[key] = float(rng.uniform(lo, hi))
        else:
            out[key] = value
    if "fixed_risk_share" in out:  # v1 / v1.1
        out["fixed_risk"] = bool(rng.random() < out.pop("fixed_risk_share"))
    return out


def draw_shared_v12(gcfg: dict, spec: "Spec", weight: float | None, rng) -> dict:
    """v1.2 and v1.3: the trader-level values. The skill is centred on the archetype's (for a
    blend, the weighted mean of its two centres) with a uniform spread, clipped to the config's
    range (v1.3: [0, 1], and a per-archetype half-width with the novice at 0); the sizing mode
    follows the shares (novice's own, guide: "unstable"; a blend mixes its two archetypes' shares
    by its weight); session preference and the narrow window are independent of the archetype."""
    lo, hi = gcfg["common"]["account_size"]
    sk, sz, common = gcfg["skill"], gcfg["sizing"], gcfg["common"]
    account = float(round(math.exp(rng.uniform(math.log(lo), math.log(hi))), 2))
    primary = SESSIONS[int(rng.integers(len(SESSIONS)))]
    centre = sk["centre"][spec.first]
    if spec.kind == "blend":
        centre = weight * centre + (1 - weight) * sk["centre"][spec.second]
    half = sk["half_width"]
    by = sk.get("half_width_by_archetype")  # v1.3: novice 0; absent in v1.2 (scalar, unchanged)
    if by is not None:
        half = by[spec.first]
        if spec.kind == "blend":
            half = weight * half + (1 - weight) * by[spec.second]
    u = rng.uniform(-1.0, 1.0)
    skill = float(min(max(centre + half * u, sk["clip"][0]), sk["clip"][1]))  # v1.3 clip [0, 1]

    def shares(a: str) -> np.ndarray:
        return np.array(sz["novice_shares"] if a == "novice" else sz["shares"], dtype=float)

    mix = shares(spec.first)
    if spec.kind == "blend":
        mix = weight * mix + (1 - weight) * shares(spec.second)
    mode = sz["modes"][int(np.searchsorted(np.cumsum(mix / mix.sum()), rng.random(), "right"))]
    narrow = bool(rng.random() < common["narrow_window_share"])
    h_lo, h_hi = common["narrow_window_hours"]
    hours = int(rng.integers(h_lo, h_hi + 1))
    start = int(rng.integers(1, 24 - hours + 1))  # server hours 01:00-24:00
    return {
        "account_size": account,
        "primary_session": primary,
        "skill": skill,
        "skill_u": float(u),
        "sizing": mode,
        "window": (start, hours) if narrow else None,
    }


def deal_commission(lots: float, per_deal: float) -> float:
    """One deal's commission (positive), rounded to the cent half up (broker specification)."""
    raw = Decimal(str(per_deal)) * Decimal(str(lots))
    return float(raw.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def round_cent(x: float) -> float:
    return float(Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def last_bar_at_or_before(t: np.ndarray, x: float) -> int:
    """Index of the last bar whose minute ``t`` is at or before ``x`` (-1 if none), the value of
    ``searchsorted(t, x, side="right") - 1``. ``t`` holds whole minutes (int64), so ``t <= x``
    exactly when ``t <= floor(x)``: searching for the integer ``floor(x)`` gives the same index
    without numpy converting all of ``t`` to float on every call (E3a2 performance fix, no
    behaviour change; evidence in docs/trader/registry.md)."""
    return int(np.searchsorted(t, math.floor(x), side="right")) - 1


def weekday_of_day(day: int) -> int:
    """Monday = 0 for a day number counted from 1970-01-01 (a Thursday)."""
    return (day + 3) % 7


def swap_nights(open_server_minute: float, close_server_minute: float) -> int:
    """Nights charged to a position open across server day changes (00:00): one for each day
    change that ends a Monday to Friday, three for the one that ends a Wednesday; none for a
    position closed before 00:00. Arguments are minutes on the server clock."""
    first = math.floor(open_server_minute / DAY) + 1
    last = math.ceil(close_server_minute / DAY) - 1
    nights = 0
    for day in range(first, last + 1):
        ended = weekday_of_day(day - 1)
        if ended <= 4:
            nights += 3 if ended == 2 else 1
    return nights


def swap_money(side: int, lots: float, nights: int, costs: dict) -> float:
    rate = costs["swap_long_per_lot_night"] if side > 0 else costs["swap_short_per_lot_night"]
    return round_cent(rate * lots * nights)


def nearest_listed_lot(wanted: float, listed: list[float], cap: float) -> float:
    """The listed fixed lot nearest to ``wanted`` in log, never above the margin cap (a fixed-lot
    trader picks a round lot its account can hold), at least the smallest listed lot."""
    allowed = [v for v in listed if v <= cap] or [min(listed)]
    w = max(wanted, 1e-9)
    return min(allowed, key=lambda v: (abs(math.log(v / w)), v))


def draw_shared(gcfg: dict, rng: np.random.Generator) -> dict:
    lo, hi = gcfg["common"]["account_size"]
    return {
        "account_size": float(round(math.exp(rng.uniform(math.log(lo), math.log(hi))), 2)),
        "primary_session": SESSIONS[int(rng.integers(len(SESSIONS)))],
        "skill": float(rng.uniform(*gcfg["skill"]["range"])),
    }


# --- market helpers -------------------------------------------------------------------------------


@dataclass
class Market:
    """Per-split helpers: bar sessions, day index, news minutes, regimes."""

    prices: SplitPrices
    sessions_cfg: dict
    news: np.ndarray  # minutes (UTC) of counted High releases inside the split
    regimes: "Regimes"
    trailing: "Trailing | None" = None  # v1.2 regime (B6)
    _session: np.ndarray | None = None
    _days: np.ndarray | None = None
    _server_hour: np.ndarray | None = None

    @property
    def server_hour(self) -> np.ndarray:
        """Hour of each bar on the server clock (0-23)."""
        if self._server_hour is None:
            self._server_hour = (server_minutes(self.prices, self.prices.t) // 60) % 24
        return self._server_hour

    @property
    def session(self) -> np.ndarray:
        if self._session is None:
            self._session = bar_sessions(self.prices.t, self.sessions_cfg)
        return self._session

    @property
    def day_starts(self) -> np.ndarray:
        """Index of the first bar of each UTC day number (day = minute // 1440)."""
        if self._days is None:
            self._days = self.prices.t // DAY
        return self._days


def server_minutes(prices: SplitPrices, utc: np.ndarray) -> np.ndarray:
    """UTC minutes to server-clock minutes with the export's measured offsets."""
    starts = np.array([a for a, _ in prices.offsets], dtype=np.int64)
    hours = np.array([h for _, h in prices.offsets], dtype=np.int64)
    k = np.clip(np.searchsorted(starts, utc, side="right") - 1, 0, len(starts) - 1)
    return utc + 60 * hours[k]


def bar_sessions(t: np.ndarray, sessions: dict) -> np.ndarray:
    """The engine's session of each bar (v2 A4), as an index into SESSIONS."""
    import pandas as pd

    stamps = pd.to_datetime(t.astype("int64") * 60, unit="s", utc=True)

    def inside(spec: dict) -> np.ndarray:
        local = stamps.tz_convert(spec["zone"])
        minute = np.asarray(local.hour) * 60 + np.asarray(local.minute)
        a = int(spec["start"][:2]) * 60 + int(spec["start"][3:])
        b = int(spec["end"][:2]) * 60 + int(spec["end"][3:])
        return (minute >= a) & (minute < b)

    london, new_york, late = (inside(sessions[k]) for k in ("london", "new_york", "late"))
    out = np.zeros(len(t), dtype=np.int8)  # asia
    out[late] = 4
    out[new_york] = 3
    out[london] = 1
    out[london & new_york] = 2
    return out


@dataclass
class Regimes:
    """Trend and volatility of a window of UTC days, from daily closes (pre-registered rule)."""

    days: np.ndarray  # UTC day numbers that have bars
    log_close: np.ndarray
    t_low: float
    t_high: float
    v_mid: float
    _cum: np.ndarray = field(default=None, repr=False)
    _cum2: np.ndarray = field(default=None, repr=False)

    def __post_init__(self) -> None:
        r = np.r_[0.0, np.diff(self.log_close)]
        self._cum, self._cum2 = np.cumsum(r), np.cumsum(r * r)

    @staticmethod
    def daily(prices: SplitPrices) -> tuple[np.ndarray, np.ndarray]:
        days = prices.t // DAY
        last = np.flatnonzero(np.r_[days[1:] != days[:-1], True])
        return days[last], np.log(prices.c[last])

    def stats(self, a: np.ndarray, b: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """(trend statistic, annualised volatility) of day positions a..b (inclusive)."""
        n = b - a
        total = self.log_close[b] - self.log_close[a]
        s1 = self._cum[b] - self._cum[a]
        s2 = self._cum2[b] - self._cum2[a]
        with np.errstate(invalid="ignore", divide="ignore"):
            var = (s2 - s1 * s1 / n) / np.maximum(n - 1, 1)
            sd = np.sqrt(np.maximum(var, 1e-18))
            trend = total / (sd * np.sqrt(n))
        return trend, sd * math.sqrt(252)

    def label(self, trend: float, vol: float) -> tuple[str, str]:
        t = "up" if trend > self.t_high else "down" if trend < self.t_low else "range"
        return t, "high" if vol > self.v_mid else "low"

    def window(self, first_day: int, last_day: int) -> tuple[str, str] | None:
        a = int(np.searchsorted(self.days, first_day))
        b = int(np.searchsorted(self.days, last_day, side="right")) - 1
        if b - a < 3:
            return None
        trend, vol = self.stats(np.array([a]), np.array([b]))
        return self.label(float(trend[0]), float(vol[0]))


def regime_thresholds(prices: SplitPrices, spans=(30, 90, 180, 365)) -> dict:
    """Pre-registered thresholds from TRAINING prices: terciles of the trend statistic and the
    median volatility over every training window of the given calendar spans."""
    days, logc = Regimes.daily(prices)
    tool = Regimes(days, logc, 0.0, 0.0, 0.0)
    trends, vols = [], []
    for span in spans:
        ends = np.searchsorted(days, days + span, side="right") - 1
        keep = days + span <= days[-1]
        a = np.flatnonzero(keep)
        b = ends[keep]
        good = b - a >= 3
        t, v = tool.stats(a[good], b[good])
        trends.append(t)
        vols.append(v)
    trend, vol = np.concatenate(trends), np.concatenate(vols)
    return {
        "t_low": float(np.percentile(trend, 100 / 3)),
        "t_high": float(np.percentile(trend, 200 / 3)),
        "v_mid": float(np.median(vol)),
        "windows": int(len(trend)),
    }


@dataclass
class Trailing:
    """v1.2 regime (B6): trend and volatility of the ``days`` trading days (server days, Monday to
    Friday) ending at a given moment, from past daily closes only; thresholds from the training
    price period (``trailing_thresholds``)."""

    days: np.ndarray  # server day numbers with bars
    log_close: np.ndarray
    window: int
    t_low: float
    t_high: float
    v_mid: float
    trend: np.ndarray = field(default=None, repr=False)  # per day position (nan before the window)
    vol: np.ndarray = field(default=None, repr=False)

    def __post_init__(self) -> None:
        tool = Regimes(self.days, self.log_close, 0.0, 0.0, 0.0)
        b = np.arange(self.window, len(self.days))
        self.trend = np.full(len(self.days), np.nan)
        self.vol = np.full(len(self.days), np.nan)
        if len(b):
            t, v = tool.stats(b - self.window, b)
            self.trend[b], self.vol[b] = t, v

    @staticmethod
    def daily(prices: SplitPrices) -> tuple[np.ndarray, np.ndarray]:
        days = server_minutes(prices, prices.t) // DAY
        last = np.flatnonzero(np.r_[days[1:] != days[:-1], True])
        return days[last], np.log(prices.c[last])

    def label_at(self, pos: int) -> tuple[str, str] | None:
        if pos < self.window or np.isnan(self.trend[pos]):
            return None
        t, v = self.trend[pos], self.vol[pos]
        trend = "up" if t > self.t_high else "down" if t < self.t_low else "range"
        return trend, "high" if v > self.v_mid else "low"

    def position(self, server_day: int) -> int:
        """The last trading day at or before ``server_day``."""
        return int(np.searchsorted(self.days, server_day, side="right")) - 1

    def at(self, server_minute: float) -> tuple[str, str] | None:
        return self.label_at(self.position(int(server_minute // DAY)))


def trailing_thresholds(prices: SplitPrices, window: int = 20) -> dict:
    """Terciles of the trend statistic and the median volatility over every window of ``window``
    trading days of the TRAINING price period (E3a2 B6)."""
    days, logc = Trailing.daily(prices)
    tool = Trailing(days, logc, window, 0.0, 0.0, 0.0)
    t, v = tool.trend[window:], tool.vol[window:]
    return {
        "t_low": float(np.percentile(t, 100 / 3)),
        "t_high": float(np.percentile(t, 200 / 3)),
        "v_mid": float(np.median(v)),
        "windows": int(len(t)),
        "window_trading_days": window,
    }


# --- one position's path --------------------------------------------------------------------------


@dataclass
class Exit:
    index: int
    price: float
    minute: float  # UTC minutes (fractional: inside the bar)
    reason: str  # stop, target, early, cut, pain, time, end
    stop_final: float | None


def walk(
    p: SplitPrices,
    i0: int,
    side: int,
    entry: float,
    stop: float | None,
    target: float | None,
    early: float | None,
    cut: float | None,
    pain: float | None,
    widen: float | None,
    end_minute: int,
    *,
    start: int | None = None,
) -> Exit:
    """The exit of one position opened at bar ``i0``: stop / target orders and the trader's own
    levels (early, cut, pain) checked on M1 ranges from ``start`` (default ``i0``) to the last bar
    that opens before ``end_minute``. A buy is valued at the bid, a sell at the ask (bid + the
    bar's spread). Loss-side levels are taken first inside one bar; a bar that opens beyond a
    level fills at its open. ``widen``: the stop is moved there at its first touch (hope)."""
    first = i0 if start is None else start
    last = max(int(np.searchsorted(p.t, end_minute, side="left")), first + 1)
    last = min(last, len(p.t))
    sl = slice(first, last)
    if side > 0:
        o, hi, lo, cl = p.o[sl], p.h[sl], p.lo[sl], p.c[sl]
    else:
        spr = p.spread[sl]
        o, hi, lo, cl = p.o[sl] + spr, p.h[sl] + spr, p.lo[sl] + spr, p.c[sl] + spr

    def first_hit(level: float | None, adverse: bool) -> int:
        if level is None:
            return 1 << 60
        if side > 0:
            hit = lo <= level if adverse else hi >= level
        else:
            hit = hi >= level if adverse else lo <= level
        k = int(np.argmax(hit))
        return k if hit[k] else 1 << 60

    loss_levels = {"stop": stop, "cut": cut, "pain": pain}
    gain_levels = {"target": target, "early": early}
    loss = {name: first_hit(v, True) for name, v in loss_levels.items()}
    gain = {name: first_hit(v, False) for name, v in gain_levels.items()}
    lname = min(loss, key=lambda k: (loss[k], ["stop", "cut", "pain"].index(k)))
    gname = min(gain, key=lambda k: (gain[k], ["target", "early"].index(k)))
    lk, gk = loss[lname], gain[gname]
    if lname == "stop" and widen is not None and lk < (1 << 60) and lk <= gk:
        return walk(
            p, i0, side, entry, widen, target, early, cut, pain, None, end_minute,
            start=first + lk,
        )  # fmt: skip
    if lk >= (1 << 60) and gk >= (1 << 60):
        k = len(cl) - 1
        return Exit(first + k, float(cl[k]), float(p.t[first + k] + 1), "time", stop)
    if lk <= gk:
        k, level, reason = lk, loss_levels[lname], lname
        fill = min(o[k], level) if side > 0 else max(o[k], level)
    else:
        k, level, reason = gk, gain_levels[gname], gname
        fill = max(o[k], level) if side > 0 else min(o[k], level)
    return Exit(first + k, float(fill), float(p.t[first + k] + 0.5), reason, stop)


# --- the simulation -------------------------------------------------------------------------------


@dataclass
class Open:
    trade: dict
    exit_minute: float


@dataclass
class Result:
    spec: Spec
    shared: dict
    params: list[dict]  # [A] or [A, B]
    weight: float | None
    history: list[dict]  # trade dicts closed by the history end
    future_pnl: list[tuple[float, float]]  # (close minute, net pnl) in the future window
    history_start: datetime
    history_end: datetime
    future_end: datetime
    blown_in_history: bool
    blown_in_future: bool
    balance_at_history_end: float
    label: dict
    regime: tuple[str, str] | None
    start_balance: float
    human: dict | None = None  # the human layer's summary (step E4d); None with h off


def _round_lot(volume: float, costs: dict) -> float:
    step = costs["lot_step"]
    return round(min(max(round(volume / step) * step, 0.0), costs["max_lot"]), 2)


def final_lot_v12(wanted: float, cap: float, costs: dict) -> float | None:
    """B3: the wanted lot rounded to the lot step, never above the margin cap; a wanted lot below
    the minimum is traded AS the minimum (the trader takes the higher risk). None only when the
    margin does not allow even the minimum lot."""
    if cap < costs["min_lot"]:
        return None
    return max(_round_lot(min(wanted, cap), costs), costs["min_lot"])


class Trader:
    """The running state of one trader (guide 6.2: params + state)."""

    def __init__(self, spec: Spec, gcfg: dict, market: Market, rng: np.random.Generator) -> None:
        self.spec, self.g, self.m, self.rng = spec, gcfg, market, rng
        self.p = market.prices
        self.costs = gcfg["costs"]
        self.v12 = is_v12(gcfg)
        if self.v12:
            self.weight = None
            if spec.kind == "blend":
                self.weight = float(rng.uniform(*gcfg["blend"]["weight"]))
            self.shared = draw_shared_v12(gcfg, spec, self.weight, rng)
            self.params = [draw_params(gcfg, spec.first, rng)]
            if spec.kind == "blend":
                self.params.append(draw_params(gcfg, spec.second, rng))
        else:
            self.shared = draw_shared(gcfg, rng)
            self.params = [draw_params(gcfg, spec.first, rng)]
            self.weight = None
            if spec.kind == "blend":
                self.params.append(draw_params(gcfg, spec.second, rng))
                self.weight = float(rng.uniform(*gcfg["blend"]["weight"]))
        self.start_balance = self.shared["account_size"]
        self.balance = self.start_balance
        self.loss_streak = 0
        self.tilt = 0.0
        self.tilt_at = 0.0
        self.fixed_lot: dict[int, float] = {}
        self.open: list[Open] = []
        self.closed: list[dict] = []
        self.n = 0
        self.blown = False
        self.h = None  # the human layer (step E4d); None = generator v1.3 unchanged

    # -- per-day mode ------------------------------------------------------------------------------
    def mode_for_day(self) -> int:
        if self.weight is None:
            return 0
        return 0 if self.rng.random() < self.weight else 1

    def expected_rate(self) -> float:
        rates = [q["trades_per_day"] for q in self.params]
        if self.weight is None:
            return rates[0]
        return self.weight * rates[0] + (1 - self.weight) * rates[1]

    # -- state updates -----------------------------------------------------------------------------
    def tilt_level(self, minute: float, q: dict) -> float:
        half = q["tilt_half_life_minutes"]
        return self.tilt * 0.5 ** (max(minute - self.tilt_at, 0.0) / half)

    def close(self, o: Open, q: dict, pending: list) -> None:
        t = o.trade
        self.balance += t["net_pnl"]
        self.closed.append(t)
        if t["net_pnl"] < 0:
            self.loss_streak += 1
            self.tilt = self.tilt_level(o.exit_minute, q) + 1.0
            self.tilt_at = o.exit_minute
            if self.rng.random() < q["revenge_rate"]:
                gap = self.rng.uniform(1.0, q["revenge_gap_minutes"])
                side = 1 if t["side"] == "buy" else -1
                heapq.heappush(pending, (o.exit_minute + gap, 1, side))
            if self.h is not None:
                self.h.after_loss(self, o.exit_minute, pending)
        else:
            self.loss_streak = 0
        if self.balance <= self.g["simulation"]["blown_fraction"] * self.start_balance:
            self.blown = True

    # -- one entry ---------------------------------------------------------------------------------
    def enter(self, i0: int, q: dict, mode: int, forced_side: int | None, end_minute: int):
        p, rng, costs = self.p, self.rng, self.costs
        burst = None
        if isinstance(forced_side, tuple):  # an H2 burst entry of the human layer
            forced_side, mult, omit = forced_side
            burst = (mult, omit)
        if not p.is_open[i0]:  # never an entry while the market is closed
            return []
        minute = int(p.t[i0])
        atr = p.atr_at(minute)
        if atr is None or atr <= 0:
            return []
        tilted = self.tilt_level(minute, q) >= 2.0
        stop_use = q["stop_use"] * (1 - q["tilt_stop_drop"] if tilted else 1)
        has_stop = rng.random() < stop_use
        noise = math.exp(rng.normal(0, q["risk_noise"]))
        risk = q["risk_pct"] * noise
        extra = 1.0  # rule breaks and tilt, on top of the trader's normal size
        if rng.random() < q["rule_break_rate"]:
            has_stop = not has_stop
            factor = rng.uniform(0.5, 3.0)
            risk *= factor
            extra *= factor
        if tilted:
            risk *= q["tilt_risk_multiple"]
            extra *= q["tilt_risk_multiple"]
        dist = round(max(q["stop_atr"] * atr * math.exp(rng.normal(0, 0.15)), 0.05), 2)
        hold = max(1.0, q["hold_minutes"] * math.exp(rng.normal(0, 0.5)))
        has_target = rng.random() < q["target_use"]
        plan, codes = None, []
        if self.h is not None:  # human layer: its own random stream, never rng
            plan = self.h.trade_plan(minute, self.h.archetype_now() in self.h.cfg["careful"])
            if burst is not None:
                codes.append("H2")
                has_stop = has_stop and not burst[1]
            if plan["omit_stop"] and has_stop:
                has_stop = False
                codes.append("H3o")
            if plan["no_target"] and has_target:
                has_target = False
                codes.append("H6t")
            if i0 in self.h.off_session:
                codes.append("H4o")

        # direction: forced (revenge), peek (skill), trend, random
        if self.v12:
            side = self._side_v12(i0, minute, hold, forced_side)
        elif forced_side is not None:
            side = forced_side
        elif rng.random() < self.shared["skill"]:
            j = max(int(np.searchsorted(p.t, minute + hold, side="right")) - 1, i0)
            side = 1 if p.c[j] >= p.o[i0] else -1
        elif rng.random() < q["trend_follow_weight"] and (s := p.slope_at(minute)):
            side = 1 if s > 0 else -1
        else:
            side = 1 if rng.random() < 0.5 else -1

        # size
        contract = self.g["generator"]["contract_size"]
        if self.v12:
            lots = self._lots_v12(i0, q, mode, risk, extra, dist, side)
            if lots is None:
                return []
        elif q["fixed_risk"]:
            lots = self.balance * risk / 100 / (dist * contract)
        else:
            if mode not in self.fixed_lot:  # a fixed lot, set from the starting balance
                self.fixed_lot[mode] = self.start_balance * q["risk_pct"] / 100 / (dist * contract)
            lots = self.fixed_lot[mode] * risk / q["risk_pct"]
        if not self.v12:
            lots = self._adjust(lots, q)
        if burst is not None:
            lots *= burst[0]
        entry = float(p.o[i0] + (p.spread[i0] if side > 0 else 0.0))
        cap = costs["leverage"] * self.balance / (entry * self.g["generator"]["contract_size"])
        if self.v12:
            lots = final_lot_v12(lots, cap, costs)
            if lots is None:
                return []
        else:
            lots = _round_lot(min(lots, cap), costs)
            if lots < costs["min_lot"]:
                return []
        if plan is not None and (plan["round_common"] or plan["fat_finger"]):
            lots, more = self.h.size(lots, plan, cap, costs)
            codes += more

        stop = round(entry - side * dist, 2) if has_stop else None
        tdist = q["rr"] * dist
        target = round(entry + side * tdist, 2) if has_target else None
        early = (
            round(entry + side * q["early_close_fraction"] * tdist, 2)
            if rng.random() < q["early_close_rate"]
            else None
        )
        cut = (
            round(entry - side * q["cut_at_r"] * dist, 2)
            if rng.random() < q["cut_loss_rate"]
            else None
        )
        pain = None if has_stop else round(entry - side * q["pain_r"] * dist, 2)
        widen = (
            round(entry - side * q["widen_factor"] * dist, 2)
            if has_stop and rng.random() < q["stop_widen_rate"]
            else None
        )
        limit = min(minute + int(math.ceil(hold)), end_minute)
        if plan is not None:
            if plan["close_early"]:
                limit = min(limit, minute + max(1, int(math.ceil(plan["early_fraction"] * hold))))
                codes.append("H3e")
            if plan["friday_hold"]:
                day = minute // DAY
                monday = (day + 7 - weekday_of_day(day)) * DAY + 120
                limit = min(max(limit, monday + int(math.ceil(hold))), end_minute)
                codes.append("H6f")
        if q["grid_adds"] > 0 and rng.random() < q["grid_rate"]:
            out = self._grid(i0, side, entry, lots, atr, dist, stop, tdist, has_target, q, limit)
            return self._tag(out, codes, minute)
        if plan is not None and plan["move_away"] and stop is not None:
            near = round(entry - side * 0.7 * dist, 2)  # price within 30% of the stop distance
            moved = round(entry - side * plan["f_move"] * dist, 2)
            ex = walk(p, i0, side, entry, near, target, early, cut, pain, moved, limit)
            if ex.stop_final == moved:
                codes.append("H3m")
            else:  # never came near: the stop never moved
                ex = Exit(ex.index, ex.price, ex.minute, ex.reason, stop)
        else:
            ex = walk(p, i0, side, entry, stop, target, early, cut, pain, widen, limit)
        return self._tag([self._trade(i0, side, entry, lots, stop, target, ex, target)], codes,
                         minute)  # fmt: skip

    def _tag(self, trades: list[dict], codes: list[str], minute: float) -> list[dict]:
        """With the human layer on, each trade records the h codes applied to it."""
        if self.h is not None:
            for code in codes:
                self.h.note(minute, code)
            for t in trades:
                t["h"] = ",".join(codes)
        return trades

    def _adjust(self, lots: float, q: dict) -> float:
        """Martingale escalation or the size after a loss, then a size error."""
        rng = self.rng
        if q["max_steps"] > 0:
            if self.loss_streak > q["max_steps"]:
                self.loss_streak = 0
            lots *= q["martingale_multiplier"] ** self.loss_streak
        elif self.loss_streak > 0:
            lots *= q["size_after_loss"]
        if rng.random() < q["size_error_rate"]:
            lots *= 10.0 if rng.random() < 0.5 else 0.1
        return lots

    def _side_v12(self, i0: int, minute: int, hold: float, forced_side: int | None) -> int:
        """B1 / B5: a revenge re-entry keeps the losing side; else with probability |skill| the
        trader peeks at the move over its planned holding time and takes its direction (skill > 0)
        or the opposite (skill < 0); otherwise a fair coin. Both draws are always made."""
        p, rng = self.p, self.rng
        peek = rng.random() < abs(self.shared["skill"])
        coin = 1 if rng.random() < 0.5 else -1
        if forced_side is not None:
            return forced_side
        if peek:
            j = max(last_bar_at_or_before(p.t, minute + hold), i0)
            move = 1 if p.c[j] >= p.o[i0] else -1
            return move if self.shared["skill"] > 0 else -move
        return coin

    def _lots_v12(self, i0, q, mode, risk, extra, dist, side) -> float | None:
        """B2 / B3: the wanted lot of the trader's sizing mode, before the 0.01 floor and the
        margin cap. fixed_lot: a listed lot set at the first trade of the day mode from the
        percent risk it would give, then constant except for rule breaks and tilt; percent: the
        closed balance x risk / stop distance; erratic: percent x a lognormal factor."""
        contract = self.g["generator"]["contract_size"]
        sz = self.g["sizing"]
        erratic = math.exp(self.rng.normal(0, sz["erratic_sigma"]))
        mode_name = self.shared["sizing"]
        if mode_name == "fixed_lot":
            if mode not in self.fixed_lot:
                p = self.p
                entry = float(p.o[i0] + (p.spread[i0] if side > 0 else 0.0))
                cap = self.costs["leverage"] * self.start_balance / (entry * contract)
                wanted = self.start_balance * q["risk_pct"] / 100 / (dist * contract)
                self.fixed_lot[mode] = nearest_listed_lot(wanted, sz["fixed_lots"], cap)
            lots = self.fixed_lot[mode] * extra
        else:
            lots = self.balance * risk / 100 / (dist * contract)
            if mode_name == "erratic":
                lots *= erratic
        return self._adjust(lots, q)

    def _grid(self, i0, side, entry, lots, atr, dist, stop, tdist, has_target, q, limit):
        """Averaging down: while the position is open, up to grid_adds more legs of the same size
        open at grid_spacing_atr x ATR steps against the first entry. All legs close together:
        at the target measured from the average entry, at the common stop, at the pain level of
        the whole position (pain_r x the first leg's planned risk), or at the time limit."""
        p, contract = self.p, self.g["generator"]["contract_size"]
        spacing = q["grid_spacing_atr"] * atr
        legs = [(i0, entry, lots)]
        start = i0
        while True:
            total = sum(v for _, _, v in legs)
            avg = sum(e * v for _, e, v in legs) / total
            target = round(avg + side * tdist, 2) if has_target else None
            pain = None
            if stop is None:
                pain = round(avg - side * q["pain_r"] * dist * legs[0][2] / total, 2)
            ex = walk(p, i0, side, avg, stop, target, None, None, pain, None, limit, start=start)
            if len(legs) > q["grid_adds"]:
                break
            level = entry - side * len(legs) * spacing
            if stop is not None and side * (level - stop) <= 0:
                break
            last = min(ex.index + 1, len(p.t))
            if side > 0:
                hit = np.flatnonzero(p.lo[start + 1 : last] + p.spread[start + 1 : last] <= level)
            else:
                hit = np.flatnonzero(p.h[start + 1 : last] >= level)
            if not len(hit):
                break
            j = start + 1 + int(hit[0])
            if side > 0:
                price = min(float(p.o[j] + p.spread[j]), level)
            else:
                price = max(float(p.o[j]), level)
            legs.append((j, round(price, 2), lots))
            start = j
        out = []
        for i, e, v in legs:
            leg_target = round(e + side * tdist, 2) if has_target else None
            out.append(self._trade(i, side, e, v, stop, leg_target, ex, target))
        del contract
        return out

    def costs_of(self, side: int, lots: float, open_minute: float, close_minute: float):
        """(commission, swap) of one position, both signed (a cost is negative)."""
        c = self.costs
        if "commission_per_lot_per_deal" in c:  # v1.2: per deal, entry and exit, rounded each
            commission = -2 * deal_commission(lots, c["commission_per_lot_per_deal"])
            s0 = server_minutes(self.p, np.array([int(open_minute)]))[0] + open_minute % 1
            s1 = server_minutes(self.p, np.array([int(close_minute)]))[0] + close_minute % 1
            swap = swap_money(side, lots, swap_nights(s0, s1), c)
        else:  # v1 / v1.1
            commission = -round(c["commission_per_lot_round_trip"] * lots, 2)
            swap = 0.0
        return round(commission, 2), swap

    def _trade(self, i0, side, entry, lots, stop, tp_initial, ex: Exit, tp_final) -> dict:
        contract = self.g["generator"]["contract_size"]
        open_minute = float(self.p.t[i0])
        close_minute = max(ex.minute, open_minute + 0.5)
        commission, swap = self.costs_of(side, lots, open_minute, close_minute)
        exit_price = round(ex.price, 2)
        gross = side * (exit_price - entry) * lots * contract
        k_spread = i0 if side > 0 else min(ex.index, len(self.p.t) - 1)
        spread_cost = float(self.p.spread[k_spread]) * lots * contract
        self.n += 1
        extra = {"swap": swap, "spread_cost": round(spread_cost, 2)} if self.v12 else {}
        return {
            "trade_id": f"{self.n}",
            "side": "buy" if side > 0 else "sell",
            "volume": lots,
            "open_minute": open_minute,
            "close_minute": close_minute,
            "entry_price": round(entry, 2),
            "exit_price": exit_price,
            "sl_initial": stop,
            "tp_initial": tp_initial,
            "sl_final": ex.stop_final,
            "tp_final": tp_final,
            "commission": commission,
            "net_pnl": round(gross + commission + swap, 2),
            "reason": ex.reason,
            **extra,
        }


def _day_entries(trader: Trader, day: int, q: dict, rng) -> list[int]:
    """Bar indexes of the planned entries of one UTC day (sorted)."""
    p, m = trader.p, trader.m
    a = int(np.searchsorted(p.t, day * DAY))
    b = int(np.searchsorted(p.t, (day + 1) * DAY))
    if b <= a:
        return []
    activity = rng.gamma(q["day_dispersion"], 1.0 / q["day_dispersion"])
    n = int(rng.poisson(q["trades_per_day"] * activity * (b - a) / 1380.0))
    if n == 0:
        return []
    window = trader.shared.get("window")
    if window is not None:  # v1.2 (B4): every entry inside the trader's one daily window
        start, hours = window
        hour = m.server_hour[a:b]
        inside = np.flatnonzero((hour >= start) & (hour < start + hours))
        if not len(inside):
            return []
        return sorted(a + int(inside[int(rng.integers(len(inside)))]) for _ in range(n))
    sessions = m.session[a:b]
    primary = SESSIONS.index(trader.shared["primary_session"])
    in_primary = np.flatnonzero(sessions == primary)
    news = m.news[(m.news >= day * DAY - 15) & (m.news < (day + 1) * DAY + 15)]
    out = []
    for _ in range(n):
        u = rng.random()
        if u < q["news_share"] and len(news):
            when = news[int(rng.integers(len(news)))] + rng.uniform(-15, 15)
            k = int(np.searchsorted(p.t, when))
            if a <= k < b and p.t[k] - when <= 2:
                out.append(k)
                continue
        if rng.random() < q["session_concentration"] and len(in_primary):
            out.append(a + int(in_primary[int(rng.integers(len(in_primary)))]))
        else:
            out.append(a + int(rng.integers(b - a)))
    return sorted(out)


def choose_start(spec: Spec, trader: Trader, market: Market, start: date, latest_end: date) -> int:
    """The history's first UTC day number: in the planned year, among the days whose window over
    the trader's expected span has the planned regime (pre-registered strata rule)."""
    rng, reg = trader.rng, market.regimes
    span = max(7.0, spec.target / (trader.expected_rate() * 5 / 7))
    first_day = to_minute(datetime(start.year, start.month, start.day)) // DAY + 4  # ATR warm-up
    last_day = to_minute(datetime(latest_end.year, latest_end.month, latest_end.day)) // DAY
    y0 = max(first_day, to_minute(datetime(spec.year, 1, 1)) // DAY)
    y1 = min(last_day, to_minute(datetime(spec.year, 12, 31)) // DAY)
    days = reg.days[(reg.days >= y0) & (reg.days <= y1)]
    if not len(days):
        days = reg.days[(reg.days >= first_day) & (reg.days <= last_day)]
    fits = days[days + span <= last_day]
    pool = fits if len(fits) else days[:1]
    a = np.searchsorted(reg.days, pool)
    b = np.searchsorted(reg.days, np.minimum(pool + span, last_day), side="right") - 1
    good = b - a >= 3
    trend, vol = reg.stats(a[good], b[good])
    labels = [reg.label(float(t), float(v)) for t, v in zip(trend, vol, strict=True)]
    match = pool[good][[lab == spec.regime for lab in labels]]
    final = match if len(match) else pool
    return int(final[int(rng.integers(len(final)))])


def choose_start_v12(
    spec: Spec, trader: Trader, market: Market, start: date, latest_end: date, warm_up: int
) -> int:
    """v1.2: the history's first UTC day number, in the planned year (at least ``warm_up`` days
    after the split's start), preferring days whose expected END day has the planned trailing
    regime (B6/B7: the regime is measured at the history's last trade)."""
    rng, tr = trader.rng, market.trailing
    span = max(1.0, spec.target / (trader.expected_rate() * 5 / 7))
    first_day = to_minute(datetime(start.year, start.month, start.day)) // DAY + warm_up
    last_day = to_minute(datetime(latest_end.year, latest_end.month, latest_end.day)) // DAY
    y0 = max(first_day, to_minute(datetime(spec.year, 1, 1)) // DAY)
    y1 = min(last_day, to_minute(datetime(spec.year, 12, 31)) // DAY)
    days = tr.days[(tr.days >= y0) & (tr.days <= y1)]
    if not len(days):
        days = tr.days[(tr.days >= first_day) & (tr.days <= last_day)]
    fits = days[days + span <= last_day]
    pool = fits if len(fits) else days[:1]
    ends = np.minimum(pool + math.ceil(span), last_day)
    labels = [tr.label_at(tr.position(int(e))) for e in ends]
    match = pool[[lab == spec.regime for lab in labels]]
    final = match if len(match) else pool
    return int(final[int(rng.integers(len(final)))])


def simulate(
    spec: Spec, gcfg: dict, prereg: dict, market: Market, *, salt: int = 0,
    human: dict | None = None,
) -> Result:  # fmt: skip
    """Trade one synthetic trader through its history and hidden future window. ``human``:
    {"cfg": the E4d pre-registration's [human] table, "severity": light | medium | heavy} turns
    the human layer on (tools/trader_synth/human.py); None (the default) is generator v1.3."""
    s = prereg["splits"][spec.split]
    start, end = date.fromisoformat(s["start"]), date.fromisoformat(s["end"])
    latest_end = months_later(end + timedelta(days=1), -6) - timedelta(days=1)
    latest_end_minute = to_minute(datetime(latest_end.year, latest_end.month, latest_end.day)) + DAY
    split_end_minute = to_minute(datetime(end.year, end.month, end.day)) + DAY
    rng = rng_for(spec, salt)
    trader = Trader(spec, gcfg, market, rng)
    if human is not None:
        from tools.trader_synth.human import Human

        trader.h = Human(human["cfg"], human["severity"], spec.seed, spec.index, spec.first,
                         list(prereg["counts"]["archetypes"]), gcfg)  # fmt: skip
    if trader.v12:
        warm_up = int(gcfg["simulation"]["history_warm_up_days"])
        day = choose_start_v12(spec, trader, market, start, latest_end, warm_up)
    else:
        day = choose_start(spec, trader, market, start, latest_end)
    history_start_minute = day * DAY

    history_end: float | None = None
    future_end: float | None = None
    blown_history = False
    pending: list = []  # (minute, priority, side) of revenge re-entries
    closes_in_history = 0
    mode, q = 0, trader.params[0]

    def settle(until: float) -> None:
        nonlocal history_end, future_end, closes_in_history, blown_history
        trader.open.sort(key=lambda o: o.exit_minute)
        while trader.open and trader.open[0].exit_minute <= until and not trader.blown:
            o = trader.open.pop(0)
            trader.close(o, q, pending)
            if history_end is None:
                closes_in_history += 1
                if trader.blown:
                    blown_history = True
                if closes_in_history >= spec.target or trader.blown:
                    history_end = o.exit_minute
                    future_end = _future_end(history_end, split_end_minute)

    while not trader.blown:
        if history_end is None and day * DAY >= latest_end_minute:
            history_end = float(latest_end_minute)
            future_end = _future_end(history_end, split_end_minute)
        if future_end is not None and day * DAY >= future_end:
            break
        if day * DAY >= split_end_minute:
            break
        if trader.h is not None and history_end is None:
            trader.h.day_start(day, trader.balance, closes_in_history, spec.target)
        mode = trader.mode_for_day()
        q = trader.params[mode]
        if trader.h is not None and trader.h.switched:
            q = trader.h.second_params
        planned = _day_entries(trader, day, q, rng)
        if trader.h is not None:
            planned = trader.h.day_entries(day, planned, trader)
        entries = [(float(trader.p.t[k]), 0, None, k) for k in planned]
        heap = [(m_, pr, side, k) for m_, pr, side, k in entries]
        heapq.heapify(heap)
        day_end = (day + 1) * DAY
        while (heap or pending) and not trader.blown:
            while pending and pending[0][0] < day_end:
                when, pr, side = heapq.heappop(pending)
                k = int(np.searchsorted(trader.p.t, when))
                if k < len(trader.p.t) and trader.p.t[k] - when <= 30:
                    heapq.heappush(heap, (float(trader.p.t[k]), pr, side, k))
            if not heap:
                break
            minute, pr, side, k = heapq.heappop(heap)
            if future_end is not None and minute >= future_end:
                heap.clear()
                break
            settle(minute)
            if trader.blown:
                break
            if history_end is None and minute >= latest_end_minute:
                break
            if len(trader.open) >= q["max_open"] and pr != 2:  # H2 bursts ignore max_open
                continue
            horizon = future_end if future_end is not None else split_end_minute
            for t in trader.enter(k, q, mode, side, int(min(horizon, split_end_minute))):
                trader.open.append(Open(t, t["close_minute"]))
        pending = [x for x in pending if x[0] >= day_end]
        heapq.heapify(pending)
        day += 1
    if not trader.blown:
        settle(future_end if future_end is not None else float(split_end_minute))
    if history_end is None:
        history_end = float(latest_end_minute)
        future_end = _future_end(history_end, split_end_minute)

    # positions still open at the end of the future window close there (marked to the bid / ask)
    for o in trader.open:
        if o.exit_minute > future_end and not trader.blown:
            t = o.trade
            k = max(int(np.searchsorted(trader.p.t, future_end)) - 1, 0)
            side = 1 if t["side"] == "buy" else -1
            price = float(trader.p.c[k] + (trader.p.spread[k] if side < 0 else 0.0))
            gross = (
                side * (price - t["entry_price"]) * t["volume"] * gcfg["generator"]["contract_size"]
            )
            close = float(trader.p.t[k] + 1)
            commission, swap = trader.costs_of(side, t["volume"], t["open_minute"], close)
            if trader.v12:
                t["swap"] = swap
                if side < 0:  # a sell pays the spread when it buys back, here at bar k
                    contract = gcfg["generator"]["contract_size"]
                    t["spread_cost"] = round(float(trader.p.spread[k]) * t["volume"] * contract, 2)
            t.update(close_minute=close, exit_price=round(price, 2), commission=commission,
                     net_pnl=round(gross + commission + swap, 2), reason="window_end")  # fmt: skip
            trader.closed.append(t)
            trader.balance += t["net_pnl"]

    history = [t for t in trader.closed if t["close_minute"] <= history_end]
    future = [t for t in trader.closed if history_end < t["close_minute"] <= future_end]
    balance_h = trader.start_balance + sum(t["net_pnl"] for t in history)
    label = future_label(balance_h, future, gcfg, trader.start_balance, blown_history)
    first_day = int(min((t["open_minute"] for t in history), default=history_start_minute) // DAY)
    if trader.v12:  # B6: the 20 trading days ending at the history's last trade
        last = max((t["close_minute"] for t in history), default=history_end)
        regime = market.trailing.at(float(server_minutes(market.prices, np.array([int(last)]))[0]))
    else:
        regime = market.regimes.window(first_day, int(history_end // DAY))
    return Result(
        spec=spec,
        shared=trader.shared,
        params=trader.params,
        weight=trader.weight,
        history=history,
        future_pnl=[(t["close_minute"], t["net_pnl"]) for t in future],
        history_start=to_time(first_day * DAY),
        history_end=to_time(int(history_end)),
        future_end=to_time(int(future_end)),
        blown_in_history=blown_history,
        blown_in_future=label["blown"] and not blown_history,
        balance_at_history_end=round(balance_h, 2),
        label=label,
        regime=regime,
        start_balance=trader.start_balance,
        human=None if trader.h is None else trader.h.summary(),
    )


def _future_end(history_end: float, split_end_minute: int) -> float:
    when = to_time(int(history_end))
    later = months_later(when.date(), 6)
    end = to_minute(datetime(later.year, later.month, later.day, when.hour, when.minute))
    return float(min(end, split_end_minute))


def future_label(
    balance: float, future: list[dict], gcfg: dict, start_balance: float, blown_history: bool
) -> dict:
    """good = 1 if the closed-balance drawdown stayed <= 30% and the net return was > 0 over the
    future window; blown (balance <= 10% of the starting balance) is good = 0."""
    lab = gcfg["label"]
    peak, dd, bal, blown = balance, 0.0, balance, blown_history
    for t in sorted(future, key=lambda t: t["close_minute"]):
        bal += t["net_pnl"]
        peak = max(peak, bal)
        if peak > 0:
            dd = max(dd, (peak - bal) / peak)
        if bal <= lab["blown_fraction"] * start_balance:
            blown = True
            break
    ret = (bal / balance - 1) if balance > 0 else -1.0
    good = (not blown) and dd <= lab["max_drawdown"] and ret > lab["net_return_above"]
    return {
        "good": int(good),
        "future_return": round(ret, 6),
        "future_max_drawdown": round(dd, 6),
        "future_trades": len(future),
        "blown": bool(blown),
    }


def to_history(result: Result, prices: SplitPrices, gcfg: dict):
    """The history in the engine's own structure (decision 83): server-clock times from the
    export's measured offset, UTC times, stops and targets at entry and at closing."""
    return history_from_trades(result.history, result.start_balance, prices, gcfg)


def history_from_trades(rows, start_balance: float, prices: SplitPrices, gcfg: dict):
    """``to_history`` from stored trade rows (the dataset's trades table; step E3b rebuilds each
    trader's history this way). A missing stop or target may come back from Parquet as NaN: it is
    read as None, as the simulation wrote it."""

    def opt(value):
        return None if value is None or value != value else value

    trades = []
    for t in rows:
        open_utc = to_time(0) + timedelta(minutes=t["open_minute"])
        close_utc = to_time(0) + timedelta(minutes=t["close_minute"])
        off_o = timedelta(hours=prices.server_offset_hours(int(t["open_minute"])))
        off_c = timedelta(hours=prices.server_offset_hours(int(t["close_minute"])))
        trades.append(
            Trade(
                trade_id=t["trade_id"],
                side=t["side"],
                volume=t["volume"],
                open_time=open_utc + off_o,
                close_time=close_utc + off_c,
                entry_price=t["entry_price"],
                exit_price=t["exit_price"],
                initial_known=True,
                sl_initial=opt(t["sl_initial"]),
                tp_initial=opt(t["tp_initial"]),
                sl_final=opt(t["sl_final"]),
                tp_final=opt(t["tp_final"]),
                commission=t["commission"],
                swap=t.get("swap", 0.0),
                net_pnl=t["net_pnl"],
                open_utc=open_utc,
                close_utc=close_utc,
                source="manual",
            )
        )
    return normalise(
        trades,
        currency=gcfg["generator"]["currency"],
        contract_size=gcfg["generator"]["contract_size"],
        starting_balance=start_balance,
    )


def soft_label(spec: Spec, weight: float | None, archetypes: list[str]) -> dict[str, float]:
    out = dict.fromkeys(archetypes, 0.0)
    if spec.kind == "pure":
        out[spec.first] = 1.0
    else:
        out[spec.first] += weight
        out[spec.second] += 1.0 - weight
    return out
