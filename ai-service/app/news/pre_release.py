"""B2 before a scheduled USD release (PREREG_NEWS_REVISED Addendum 2, PREREG_E7_FINAL P2.7).

Shows the 20-80 range of gold's 60-minute move after a USD high-impact release, in dollars, from
the frozen B2 in ``app/config/news_b2_v1.json``: a descriptive baseline and size estimate, never a
direction and never a model that passed. Stateless: the caller (the backend) sends the upcoming
events and the last minute bars.

Off unless ``NEWS_B2_ENABLED`` is true. Even then it shows nothing until the params file holds the
2026 cTrader coverage written after the single read (P2.7 (2)); a lead whose coverage is outside
45-65% is hidden (P2.7 (3)). Inputs as in the research: clusters = USD high releases in the same
minute, lead by ``LEAD_PRIORITY``, log_rv_hour from the closes of [t0-60m, t0), P = close of the
bar at t0-1m. Before t0-1m the hour is not complete: the answer then uses the last 60 minutes
available and says ``provisional``. A cluster stays in the answer for ``SHOW_AFTER`` (the hour the
estimate describes) after its release, with ``released`` true and the final ``ok`` numbers, which
are fixed from t0 on (they use only the hour before t0).

The live calendar is ForexFactory; the research used the MT5 calendar. ``FF_TO_MT5`` maps the
lead titles; an unmapped cluster is not shown."""

from __future__ import annotations

import json
import math
import os
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, Field

PARAMS = Path(__file__).resolve().parents[1] / "config" / "news_b2_v1.json"
LEAD_PRIORITY = (  # app.research.news_impact.LEAD_PRIORITY (§4), in this order
    "Fed Interest Rate Decision",
    "Nonfarm Payrolls",
    "Core CPI m/m",
    "CPI m/m",
    "Core PCE Price Index m/m",
    "GDP q/q",
    "Retail Sales m/m",
    "ISM Manufacturing PMI",
    "ISM Non-Manufacturing PMI",
    "Durable Goods Orders m/m",
    "Initial Jobless Claims",
)
FF_TO_MT5 = {  # ForexFactory title -> MT5 event name, lead events only
    "Federal Funds Rate": "Fed Interest Rate Decision",
    "Non-Farm Employment Change": "Nonfarm Payrolls",
    "Core CPI m/m": "Core CPI m/m",
    "CPI m/m": "CPI m/m",
    "Core PCE Price Index m/m": "Core PCE Price Index m/m",
    "Advance GDP q/q": "GDP q/q",
    "Prelim GDP q/q": "GDP q/q",
    "Final GDP q/q": "GDP q/q",
    "Retail Sales m/m": "Retail Sales m/m",
    "ISM Manufacturing PMI": "ISM Manufacturing PMI",
    "ISM Services PMI": "ISM Non-Manufacturing PMI",
    "Durable Goods Orders m/m": "Durable Goods Orders m/m",
    "Unemployment Claims": "Initial Jobless Claims",
}
MINUTE = timedelta(minutes=1)
HOUR = timedelta(minutes=60)
SHOW_AFTER = HOUR  # a cluster stays shown for the hour after its release that it describes


class Event(BaseModel):
    title: str
    currency: str
    impact: str  # ForexFactory: high, medium, low, holiday
    scheduled_at: datetime


class Bar(BaseModel):
    ts: datetime  # minute open, UTC
    close: float


class PreReleaseRequest(BaseModel):
    symbol: str = "XAUUSD"
    now: datetime
    events: list[Event]
    bars: list[Bar] = Field(description="XAU/USD 1m bars, at least the last 61 minutes")


class Cluster(BaseModel):
    scheduled_at: datetime
    events: list[str]
    lead: str | None
    status: str  # ok | provisional | hidden_coverage | no_lead | no_bars
    released: bool = False  # now >= scheduled_at: the hour it describes is under way
    range_usd_q20: float | None = None
    range_usd_q50: float | None = None
    range_usd_q80: float | None = None
    coverage_2026: float | None = None
    reference_price: float | None = None


class PreReleaseResponse(BaseModel):
    status: str  # ok | disabled | not_ready (no 2026 coverage yet)
    version: str | None
    label: str
    label_ar: str = ""
    clusters: list[Cluster]


LABEL = "Size estimate of the 60-minute range after the release; no direction (baseline B2)."
LABEL_AR = (
    "تقدير لحجم مدى حركة الذهب (بين أعلى وأدنى سعر) خلال الساعة التي تلي صدور الخبر، "
    "دون أي اتجاه (خط أساس وصفي B2)."
)


def enabled() -> bool:
    return os.environ.get("NEWS_B2_ENABLED", "false").lower() in ("1", "true", "yes")


@lru_cache(maxsize=1)
def load(path: Path = PARAMS) -> dict | None:
    return json.loads(path.read_text()) if path.exists() else None


def lead_of(names: set[str]) -> str | None:
    for name in LEAD_PRIORITY:
        if name in names:
            return name
    return None


def clusters(events: list[Event], now: datetime) -> list[tuple[datetime, list[str], str | None]]:
    """USD high-impact releases grouped by minute, upcoming or released within ``SHOW_AFTER``."""
    by_minute: dict[datetime, list[str]] = {}
    for e in events:
        if e.currency.upper() != "USD" or e.impact.lower() != "high":
            continue
        t0 = e.scheduled_at.astimezone(UTC).replace(second=0, microsecond=0)
        if t0 > now - SHOW_AFTER:
            by_minute.setdefault(t0, []).append(e.title)
    out = []
    for t0 in sorted(by_minute):
        titles = sorted(by_minute[t0])
        out.append((t0, titles, lead_of({FF_TO_MT5.get(t, "") for t in titles})))
    return out


def log_rv(closes: list[float]) -> float | None:
    if len(closes) < 2:
        return None
    rv = sum(math.log(b / a) ** 2 for a, b in zip(closes, closes[1:], strict=False))
    return math.log(rv) if rv > 0 else None


def forecast(params: dict, lead: str, rv: float | None) -> tuple[float, float, float]:
    b = params["b2"]
    med = b["lead_median"].get(lead, b["pooled_median"])
    x = b["log_rv_hour_fill"] if rv is None else rv
    mean = b["intercept"] + b["coef_lead_median"] * med + b["coef_log_rv_hour"] * x
    q = sorted((mean + b["resid_q20"], mean, mean + b["resid_q80"]))
    return q[0], q[1], q[2]


def pre_release(req: PreReleaseRequest, params: dict | None = None) -> PreReleaseResponse:
    if not enabled():
        return PreReleaseResponse(
            status="disabled", version=None, label=LABEL, label_ar=LABEL_AR, clusters=[]
        )
    params = params if params is not None else load()
    if params is None or not params.get("coverage"):
        version = params.get("version") if params else None
        return PreReleaseResponse(
            status="not_ready", version=version, label=LABEL, label_ar=LABEL_AR, clusters=[]
        )
    now = req.now.astimezone(UTC)
    bars = sorted(req.bars, key=lambda b: b.ts)
    by_lead = params["coverage"]["by_lead"]
    out = []
    for t0, titles, lead in clusters(req.events, now):
        c = Cluster(scheduled_at=t0, events=titles, lead=lead, status="no_lead", released=now >= t0)
        if lead is None:
            out.append(c)
            continue
        cov = by_lead.get(lead)
        if cov is None or not cov["inside_45_65"]:
            c.status = "hidden_coverage"
            c.coverage_2026 = cov["coverage"] if cov else None
            out.append(c)
            continue
        end = min(t0, now.replace(second=0, microsecond=0))  # bars opening before this minute
        hour = [b.close for b in bars if end - HOUR <= b.ts.astimezone(UTC) < end]
        if len(hour) < 2:
            c.status = "no_bars"
            out.append(c)
            continue
        p = hour[-1]
        q = forecast(params, lead, log_rv(hour))
        c.status = "ok" if end >= t0 else "provisional"
        c.reference_price = p
        c.range_usd_q20, c.range_usd_q50, c.range_usd_q80 = (round(p * math.exp(v), 2) for v in q)
        c.coverage_2026 = cov["coverage"]
        out.append(c)
    return PreReleaseResponse(
        status="ok", version=params["version"], label=LABEL, label_ar=LABEL_AR, clusters=out
    )
