# ruff: noqa: E501  (embedded JavaScript, Markdown and sample payloads)
"""Single source of truth for the Postman collection.

Every endpoint of the API is one ``Req`` below, grouped in ``Folder``s in the order a
Collection Runner (and ``capture_examples.py``) executes them: each folder creates what it
needs, uses it and cleans up after itself.

* ``path`` uses Postman path variables (``:workspace_id``); their values default to the
  variable of the same name (``{{workspace_id}}``).
* ``captures`` store response values in the environment (``{"var": "items.0.id"}``).
* ``variants`` are extra saved examples (errors, alternative bodies) captured right after the
  main request; they never become requests of their own.

Run ``python docs/postman/tools/build_collection.py --check`` after adding an endpoint: it
fails if a route of the FastAPI app has no ``Req`` here.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Variant:
    name: str
    status: int
    body: Any = None  # replaces the request body (None = keep)
    query: dict[str, str] | None = None  # overrides query values
    path_vars: dict[str, str] | None = None
    headers: dict[str, str] | None = None
    auth: str | None = None  # override auth mode
    path: str | None = None  # another path of the API (e.g. to show a missing scope)
    files: dict[str, str] | None = None  # multipart: replaces these files (key -> file)


@dataclass
class Req:
    id: str
    name: str
    method: str
    path: str  # relative to {{api_url}} unless it starts with "/ws" or "{{"
    description: str
    auth: str = "user"  # user | admin | none | apikey
    query: list[tuple[str, str, str]] = field(default_factory=list)  # key, value, description
    optional_query: list[tuple[str, str, str]] = field(default_factory=list)  # disabled
    path_vars: dict[str, tuple[str, str]] = field(default_factory=dict)  # name -> value, desc
    headers: list[tuple[str, str, str]] = field(default_factory=list)
    body: Any = None
    form: list[tuple[str, str, str]] | None = None  # x-www-form-urlencoded (with files: text parts)
    files: list[tuple[str, str, str]] | None = None  # multipart: key, file under docs/postman, desc
    expect: list[int] = field(default_factory=lambda: [200])
    captures: dict[str, str] = field(default_factory=dict)
    pre: str = ""  # extra pre-request JS
    tests: str = ""  # extra test JS
    variants: list[Variant] = field(default_factory=list)
    cost: int = 1  # rate-limit cost, shown in the description


@dataclass
class Folder:
    name: str
    description: str
    items: list[Req | Folder]
    auth: str | None = None  # admin folders: bearer {{admin_access_token}}


# --- reusable bodies --------------------------------------------------------------------------

RSI_BOLLINGER = {
    "schema_version": 1,
    "category": "mean_reversion",
    "strength": "fixed",
    "buy": {
        "all": [
            {
                "left": {"type": "indicator", "name": "rsi", "params": {"length": 14}},
                "op": "<",
                "right": {"type": "constant", "value": 35},
            },
            {
                "left": {"type": "price", "field": "close"},
                "op": "<",
                "right": {
                    "type": "indicator",
                    "name": "bollinger",
                    "params": {"length": 20, "std": 2},
                    "output": "lower",
                },
            },
        ]
    },
    "sell": {
        "any": [
            {
                "left": {"type": "indicator", "name": "rsi", "params": {"length": 14}},
                "op": ">",
                "right": {"type": "constant", "value": 65},
            }
        ]
    },
}

EMA_CROSS = {
    "schema_version": 1,
    "category": "trend",
    "buy": {
        "all": [
            {
                "left": {"type": "indicator", "name": "ema", "params": {"length": 9}},
                "op": "crosses_above",
                "right": {"type": "indicator", "name": "ema", "params": {"length": 21}},
            }
        ]
    },
    "sell": {
        "all": [
            {
                "left": {"type": "indicator", "name": "ema", "params": {"length": 9}},
                "op": "crosses_below",
                "right": {"type": "indicator", "name": "ema", "params": {"length": 21}},
            }
        ]
    },
}

COMPOSITE = {
    "schema_version": 1,
    "members": [
        {"ref": "rsi_reversal", "params": {"oversold": 25}, "weight": 1.0},
        {"ref": "bollinger_reversion", "weight": 1.0},
        {"ref": "macd_cross", "weight": 2.0},
    ],
    "mode": "weighted",
    "window": 3,
    "threshold": 0.5,
}

WORKSPACE_STATE = {
    "layout": {"type": "1x2", "sizes": [0.6, 0.4]},
    "sync": {"crosshair": True, "timeframe": False, "instrument": False},
    "panels": [
        {
            "id": "p1",
            "instrument_id": "{{instrument_id}}",
            "timeframe": "1h",
            "chart_type": "candles",
            "indicators": [
                {
                    "id": "i1",
                    "name": "ema",
                    "params": {"length": 21},
                    "color": "#FF9800",
                },
                {"id": "i2", "name": "rsi", "params": {"length": 14}},
            ],
            "strategies": [{"id": "s1", "strategy_key": "ma_crossover", "params": {}}],
            "drawings": [
                {
                    "id": "d1",
                    "type": "horizontal",
                    "points": [{"time": 1760000000, "price": 60000}],
                    "style": {"color": "#4CAF50", "width": 2},
                }
            ],
        },
        {"id": "p2", "instrument_id": "{{instrument_id}}", "timeframe": "1d"},
    ],
    "watchlist": ["{{instrument_id}}"],
    "active_panel": "p1",
}

RISK_CONFIG = {
    "stop": {"type": "atr", "length": 14, "multiplier": 2.0},
    "trailing": {"type": "atr", "length": 14, "multiplier": 3.0, "breakeven_r": 1},
    "take_profit": {
        "type": "r_multiple",
        "levels": [{"r": 1, "close_pct": 50}, {"r": 2, "close_pct": 50}],
    },
    "sizing": {
        "mode": "risk",
        "risk_pct": 1.0,
        "max_position_pct": 100,
        "min_notional": 10,
    },
    "guards": {"max_daily_loss_pct": 3, "max_drawdown_pct": 10, "cooldown_bars": 5},
    "fee_bps": 10,
}

PAGE_QUERY = [
    ("limit", "20", "Page size"),
    ("offset", "0", "Items to skip"),
]

# --- JS snippets ------------------------------------------------------------------------------

BACKTEST_DATES = """// Last 14 days up to one hour ago: inside the data of a freshly seeded environment.
const end = new Date(Date.now() - 3600 * 1000);
const start = new Date(end.getTime() - 14 * 24 * 3600 * 1000);
pm.variables.set("backtest_start", start.toISOString().slice(0, 19) + "Z");
pm.variables.set("backtest_end", end.toISOString().slice(0, 19) + "Z");"""

POLL_BACKTEST = """// Collection Runner: poll until the worker has finished (max ~20 tries).
if (json && ["queued", "running"].includes(json.status)) {
    const tries = Number(pm.collectionVariables.get("backtest_poll") || 0);
    if (tries < 20) {
        pm.collectionVariables.set("backtest_poll", String(tries + 1));
        setTimeout(() => {}, 1500);
        pm.execution.setNextRequest(pm.info.requestId);
    }
} else {
    pm.collectionVariables.unset("backtest_poll");
}"""

WAIT_SECOND_BACKTEST = """// Compare needs completed backtests: wait (max ~30 s) until the second one has finished.
const poll = (attempt) => pm.sendRequest({
    url: pm.variables.replaceIn("{{api_url}}/backtests/{{backtest_id_2}}"),
    header: { Authorization: `Bearer ${pm.variables.get("access_token")}` },
}, (err, res) => {
    const status = !err && res.code === 200 ? res.json().status : null;
    if (["queued", "running"].includes(status) && attempt < 30) {
        setTimeout(() => poll(attempt + 1), 1000);
    }
});
if (pm.variables.get("backtest_id_2")) poll(0);"""

CANDLES_NOW = """// Three 1m candles ending at the current minute (UTC, aligned to the minute).
const minute = Math.floor(Date.now() / 60000) * 60000;
[2, 1, 0].forEach((back, i) => pm.variables.set(`candle_ts_${i}`,
    new Date(minute - back * 60000).toISOString().replace(".000", "")));"""

REGISTER_PRE = """// A unique e-mail per send, so the request can be repeated.
pm.variables.set("register_email", `qa.${Date.now()}@example.com`);"""

REGISTER_TESTS = """// Use the new account for the rest of the collection when no user is configured yet.
if (pm.response.code === 201 && !pm.environment.get("user_email")) {
    store.set("user_email", json.email);
    store.set("user_password", pm.variables.get("register_password"));
}"""

LOGIN_TESTS = """if (pm.response.code === 200) saveTokens("", json);"""

LOGOUT_TESTS = """// The refresh token is revoked: forget it (the access token stays valid until it expires).
if (pm.response.code === 204) store.unset("refresh_token");"""

PASSWORD_TESTS = """// Swap the passwords so the next run changes it back.
if (pm.response.code === 204) {
    const old = pm.variables.get("user_password");
    store.set("user_password", pm.variables.get("user_new_password"));
    store.set("user_new_password", old);
}"""

WORKSPACE_CLEANUP = """// Also remove the copies made by Duplicate / Import, so the runner stays under the limit.
["workspace_copy_id", "workspace_import_id"].forEach((name) => {
    const id = pm.variables.get(name);
    if (!id) return;
    pm.sendRequest({
        url: pm.variables.replaceIn(`{{api_url}}/me/workspaces/${id}`),
        method: "DELETE",
        header: { Authorization: `Bearer ${pm.variables.get("access_token")}` },
    }, () => store.unset(name));
});"""

CUSTOM_CLEANUP = """// Also remove the clones, so the runner stays under the per-role limit.
["custom_strategy_clone_id", "public_clone_id", "composite_strategy_id"].forEach((name) => {
    const id = pm.variables.get(name);
    if (!id) return;
    pm.sendRequest({
        url: pm.variables.replaceIn(`{{api_url}}/me/custom-strategies/${id}`),
        method: "DELETE",
        header: { Authorization: `Bearer ${pm.variables.get("access_token")}` },
    }, () => store.unset(name));
});"""

BACKTEST_CLEANUP = """const second = pm.variables.get("backtest_id_2");
if (second) {
    pm.sendRequest({
        url: pm.variables.replaceIn(`{{api_url}}/backtests/${second}`),
        method: "DELETE",
        header: { Authorization: `Bearer ${pm.variables.get("access_token")}` },
    }, () => store.unset("backtest_id_2"));
}"""

WORKSPACE_IDS = """if (pm.response.code === 200) store.set("workspace_ids", JSON.stringify(json.map((w) => w.id)));"""

WORKSPACE_REORDER_PRE = """// Current order reversed: the body must list exactly all of your workspace ids.
const ids = JSON.parse(pm.variables.get("workspace_ids") || "[]");
pm.variables.set("workspace_ids_reversed", JSON.stringify(ids.reverse()));"""

SHARE_TESTS = """// Traders cannot share: skip the two shared-link requests in the Collection Runner.
if (pm.response.code === 403) pm.execution.setNextRequest("Stop sharing");"""

ETAG_TESTS = """const etag = pm.response.headers.get("ETag");
pm.test("ETag carries the version", () => pm.expect(etag).to.eql(`"${json.version}"`));"""

FEED_TESTS = """// Another user's readable post (to report) and an analyst or expert (to follow); unset when none.
if (json && pm.response.code === 200) {
    const me = pm.variables.get("user_id");
    const other = json.items.find((p) => p.author.id !== me && !p.locked);
    const followable = json.items.find((p) => p.author.id !== me && ["analyst", "expert"].includes(p.author.role));
    other ? store.set("other_post_id", other.id) : store.unset("other_post_id");
    followable ? store.set("author_user_id", followable.author.id) : store.unset("author_user_id");
}"""

CREATE_POST_TESTS = """// A role outside POST_ROLES cannot publish: skip the requests that work on the new post.
if (pm.response.code === 403) {
    store.unset("post_id");
    pm.execution.setNextRequest("Follow user");
}"""

SKIP_NO_AUTHOR = """// No analyst or expert in the feed yet: nothing to follow.
if (!pm.variables.get("author_user_id")) pm.execution.skipRequest();"""

SKIP_NO_OTHER_POST = """// No post of another user in the feed yet: nothing to report.
if (!pm.variables.get("other_post_id")) pm.execution.skipRequest();"""

SKIP_NO_REPORT = """// Only when Community → Report post created a report in this run.
if (!pm.variables.get("report_id")) pm.execution.skipRequest();"""

ARTICLE = {
    "source_key": "postman",
    "external_id": "postman-demo-1",
    "url": "https://example.com/news/bitcoin-etf-inflows",
    "title": "Bitcoin climbs as spot ETF inflows hit a weekly record",
    "summary": "<p>Spot bitcoin ETFs took in <b>$1.2bn</b> this week, the most since launch.</p>",
    "published_at": "2026-10-16T12:30:00Z",
    "language": "en",
    "image_url": "https://example.com/img/btc-etf.jpg",
    "author": "Postman demo",
    "instruments": [
        {"symbol": "BTC/USDT", "relevance": 1.0},
        {"symbol": "ETH", "relevance": 0.4},
    ],
    "sentiment": {"label": "positive", "score": 0.71, "model": "finbert-ft-v1"},
}


def _triad(
    type_: str, brain: str, ts: str, data: dict, setup: str | None = None, seq: int | None = None
) -> dict[str, Any]:
    """One ``triad-push/0.1`` event as the engine sends it (docs/triad.md §2)."""
    event: dict[str, Any] = {
        "event_id": f"{setup}-{type_}" if setup else f"triad-{brain.lower()}-{type_}-{ts[:16]}",
        "schema": "triad-push/0.1",
        "type": type_,
        "brain": brain,
        "engine_version": "TRIAD v2",
        "magic": {"TREND": 550005, "LEVELS": 550012, "SWARM": 550020}[brain],
        "symbol": "XAUUSD",
    }
    if setup:
        event["setup_id"] = setup
        event["seq"] = seq
    return {**event, "ts": ts, "data": data}


def _why(score: float, threshold: float, factors: list[tuple[str, float, float, str]]) -> dict:
    """A SHAP ``why`` (ai-service/triad/docs/WHY_SHAP.md), shortened to three factors."""
    return {
        "schema": "triad-why/0.1",
        "method": "TreeSHAP (LightGBM pred_contrib, exact)",
        "output": "expected_net_R",
        "base_value": -0.019,
        "score": score,
        "threshold": threshold,
        "factors": [
            {
                "feature": f,
                "value": v,
                "shap": s,
                "effect": "for" if s > 0 else "against",
                "meaning": m,
            }
            for f, v, s, m in factors
        ],
    }


TREND_SETUP = "triad-trend-20261201T1342-buy"
LEVELS_SETUP = "triad-levels-20261203T0930-sell"
PAPER_SETUP = "triad-levels-compress-20261202T1100-buy"
TRIAD_EVENTS = [
    _triad(
        "signal",
        "TREND",
        "2026-12-01T13:42:00Z",
        {
            "side": "buy",
            "ref_price": 2650.5,
            "sl_dist": 6.2,
            "exit_utc": "2026-12-01T17:42:00Z",
            "score": 0.71,
            "threshold": 0.6,
            "detail": {"ctype": "pullback"},
            "why": _why(
                0.71,
                0.6,
                [
                    ("ret_1d_atr", 0.84, 0.21, "yesterday's move divided by the daily ATR"),
                    ("ema_slope_4h", 0.37, 0.12, "slope of the 4h EMA(50), in ATRs per bar"),
                    ("dist_vwap_atr", 1.9, -0.05, "distance from the session VWAP, in ATRs"),
                ],
            ),
        },
        TREND_SETUP,
        1,
    ),
    _triad(
        "trade_opened",
        "TREND",
        "2026-12-01T13:42:07Z",
        {"ticket": 1001, "side": "buy", "lots": 0.1, "entry_price": 2650.7, "sl": 2644.5},
        TREND_SETUP,
        2,
    ),
    _triad(
        "trade_closed",
        "TREND",
        "2026-12-01T17:42:01Z",
        {
            "ticket": 1001,
            "exit_price": 2659.0,
            "exit_reason": "time",
            "r": 1.34,
            "profit_usd": 83.0,
            "costs_usd": 2.1,
        },
        TREND_SETUP,
        3,
    ),
    _triad(
        "signal",
        "LEVELS",
        "2026-12-03T09:30:00Z",
        {
            "side": "sell",
            "ref_price": 2671.2,
            "sl_dist": 4.8,
            "exit_utc": "2026-12-03T13:30:00Z",
            "score": 0.52,
            "threshold": 0.46,
            "book": "V12",
        },
        LEVELS_SETUP,
        1,
    ),
    _triad(
        "trade_opened",
        "LEVELS",
        "2026-12-03T09:30:05Z",
        {"ticket": 1002, "side": "sell", "lots": 0.1, "entry_price": 2671.0, "sl": 2675.8},
        LEVELS_SETUP,
        2,
    ),
    _triad(
        "signal",
        "LEVELS",
        "2026-12-02T11:00:00Z",
        {
            "side": "buy",
            "ref_price": 2644.0,
            "sl_dist": 5.0,
            "exit_utc": "2026-12-02T15:00:00Z",
            "book": "COMPRESS",
        },
        PAPER_SETUP,
        1,
    ),
    _triad(
        "paper_closed",
        "LEVELS",
        "2026-12-02T12:10:00Z",
        {
            "book": "COMPRESS",
            "entry_price": 2644.0,
            "exit_price": 2639.0,
            "exit_reason": "sl",
            "r": -1.0,
            "weight": 1.0,
        },
        PAPER_SETUP,
        2,
    ),
    _triad(
        "candidate_scored",
        "TREND",
        "2026-12-02T09:15:00Z",
        {
            "side": "sell",
            "score": 0.41,
            "threshold": 0.46,
            "gap": -0.05,
            "reason": "below threshold",
            "why": _why(
                0.41,
                0.46,
                [
                    ("ret_1d_atr", -0.62, 0.09, "yesterday's move divided by the daily ATR"),
                    ("usd_event_next_60m", 1.0, -0.14, "a high-impact USD release within 60 min"),
                    ("ema_slope_4h", 0.12, -0.04, "slope of the 4h EMA(50), in ATRs per bar"),
                ],
            ),
        },
    ),
    _triad(
        "model_retrained",
        "TREND",
        "2026-12-01T00:05:00Z",
        {"model_month": "2026-12", "threshold": 0.6, "data_end": "2026-11-30"},
    ),
    _triad(
        "alert",
        "LEVELS",
        "2026-12-03T08:00:00Z",
        {"level": "warn", "message": "regime alarm on: daily range above 2x its 20-day mean"},
    ),
]
# sent with the current time, so the status shows a live (not stale) service
TRIAD_HEARTBEAT = {
    **_triad(
        "heartbeat",
        "LEVELS",
        "{{$isoTimestamp}}",
        {
            "service": "run_intra5",
            "last_bar_utc": "{{$isoTimestamp}}",
            "model_month": "2026-12",
            "open_positions": 1,
            "errors_since_last": 0,
        },
    ),
    "event_id": "triad-levels-heartbeat-postman",
}


def _apex(
    type_: str, ts: str, data: dict, setup: str | None = None, pillar: str | None = None
) -> dict[str, Any]:
    """One ``apex-push/1.0`` event as the VPS sidecar sends it (docs/apex-v506-deployment.md)."""
    event: dict[str, Any] = {
        "event_id": f"{setup}-{type_}" if setup else f"apex-xau-{type_}-{ts[:16]}",
        "schema": "apex-push/1.0",
        "engine_version": "5.06.0",
        "type": type_,
        "symbol": "XAUUSD",
    }
    if pillar:
        event["pillar"] = pillar
    if setup:
        event["setup_id"] = setup
    event["ts"] = ts
    event["data"] = data
    return event


APEX_OPEN = "apex-xau-p03-20261229T1342-buy"
APEX_CLOSED = "apex-xau-p10-20261229T0915-sell"
APEX_EVENTS = [
    _apex(
        "signal_detected",
        "2026-12-29T09:15:00Z",
        {
            "direction": "sell",
            "entry_price": 4140.0,
            "sl": 4160.0,
            "sl_dist": 20.0,
            "tp_price": 4090.0,
            "percentile_score": 0.81,
            "threshold": 0.7,
            "shap_why": {
                "method": "treeshap",
                "top_positive": [
                    {
                        "feature": "round100_reject",
                        "label_en": "Rejection at the 4,100 round number",
                        "label_ar": "رفض السعر عند الرقم المستدير 4100",
                        "contribution": 0.31,
                    }
                ],
                "top_negative": [],
            },
        },
        APEX_CLOSED,
        "P10_Round100_AI",
    ),
    _apex(
        "trade_opened",
        "2026-12-29T09:15:08Z",
        {
            "ticket": 778801,
            "direction": "sell",
            "entry_price": 4139.8,
            "sl": 4160.0,
            "sl_dist": 20.2,
        },
        APEX_CLOSED,
        "P10_Round100_AI",
    ),
    _apex(
        "trade_closed",
        "2026-12-29T10:40:00Z",
        {
            "ticket": 778801,
            "exit_price": 4099.8,
            "exit_reason": "tp",
            "realized_r": 1.98,
            "net_pnl_usd": 396.0,
            "slippage_pts": 6.0,
        },
        APEX_CLOSED,
        "P10_Round100_AI",
    ),
    _apex(
        "radar_snapshot",
        "2026-12-29T13:40:00Z",
        {
            "close_price": 4118.2,
            "near_misses": [
                {
                    "pillar": "P03_Round50_AI",
                    "direction": "buy",
                    "trigger_price": 4120.0,
                    "distance_usd": 1.8,
                    "condition_ar": "يحتاج إغلاق فوق 4120",
                    "condition_en": "Needs a close above 4120",
                },
                {
                    "pillar": "P05_StructLvl",
                    "direction": "sell",
                    "trigger_price": 4095.0,
                    "distance_usd": 23.2,
                    "condition_ar": "يحتاج كسر الدعم 4095",
                    "condition_en": "Needs a break of the 4095 support",
                },
            ],
        },
    ),
    _apex(
        "signal_detected",
        "2026-12-29T13:42:00Z",
        {
            "direction": "buy",
            "entry_price": 4120.5,
            "sl": 4095.5,
            "sl_dist": 25.0,
            "tp_price": 4183.0,
            "percentile_score": 0.89,
            "threshold": 0.72,
            "shap_why": {
                "method": "treeshap",
                "top_positive": [
                    {
                        "feature": "d1_trend_z",
                        "label_en": "Daily trend momentum",
                        "label_ar": "زخم الاتجاه اليومي",
                        "contribution": 0.42,
                    },
                    {
                        "feature": "round50_break",
                        "label_en": "Close above the 4,100 / 4,150 grid",
                        "label_ar": "إغلاق فوق شبكة 4100 / 4150",
                        "contribution": 0.18,
                    },
                ],
                "top_negative": [
                    {
                        "feature": "h1_rsi",
                        "label_en": "Hourly RSI already high",
                        "label_ar": "مؤشر RSI على الساعة مرتفع",
                        "contribution": -0.07,
                    }
                ],
            },
        },
        APEX_OPEN,
        "P03_Round50_AI",
    ),
    _apex(
        "trade_opened",
        "2026-12-29T13:42:10Z",
        {
            "ticket": 778899,
            "direction": "buy",
            "entry_price": 4120.6,
            "sl": 4095.5,
            "sl_dist": 25.1,
        },
        APEX_OPEN,
        "P03_Round50_AI",
    ),
    _apex(
        "trade_updated",
        "2026-12-29T13:58:00Z",
        {"ticket": 778899, "update_kind": "tp1_partial_closed", "new_sl": 4120.6},
        APEX_OPEN,
        "P03_Round50_AI",
    ),
]
APEX_HEARTBEAT = {
    **_apex(
        "heartbeat",
        "{{$isoTimestamp}}",
        {"active_symbols": ["XAUUSD"], "open_positions_count": 1},
    ),
    "event_id": "apex-xau-heartbeat-{{$timestamp}}",
}
APEX_CHALLENGER_PASS = {
    "version_id": "v5.07.0-postman-{{$timestamp}}",
    "train_cutoff_utc": "2026-12-31T23:59:59Z",
    "wf_metrics": {
        "pf": 1.39,
        "sharpe": 3.55,
        "max_dd_pct": 9.8,
        "fold_pfs": [1.18, 1.31, 1.42, 1.36],
    },
    "stress_metrics": {"pf_40pt": 1.23},
    "placebo_p": 0.006,
    "max_parity_err": 4.2e-11,
    "mqh_artifact_path": "models_challengers/v5.07.0/apex_v5_models_v5_07_0.mqh",
}
SKIP_NO_APEX_CHALLENGER = """// No Challenger registered in this run: nothing to promote or roll back.
if (!pm.variables.get("apex_challenger_id")) pm.execution.skipRequest();"""

EXPERTS_TESTS = """// Another expert (to subscribe to and chat with); unset when there is none.
if (json && pm.response.code === 200) {
    const me = pm.variables.get("user_id");
    const expert = json.items.find((e) => e.id !== me);
    expert ? store.set("expert_id", expert.id) : store.unset("expert_id");
}"""

EXPERT_TESTS = """if (json && pm.response.code === 200 && !_.get(json, "plans.0.id")) store.unset("plan_id");"""

SKIP_NO_PUBLIC_STRATEGY = """// Nobody has published a strategy yet: nothing to clone.
if (!pm.variables.get("public_strategy_id")) pm.execution.skipRequest();"""

SKIP_NO_EXPERT = """// No other expert listed yet: nothing to subscribe to.
if (!pm.variables.get("expert_id")) pm.execution.skipRequest();"""

SKIP_NO_PLAN = """// The expert has no active plan: nothing to buy.
if (!pm.variables.get("plan_id")) pm.execution.skipRequest();"""

SKIP_NO_CALENDAR_EVENT = """// No calendar event in the listed range yet (import the sample CSV in Admin): nothing to show.
if (!pm.variables.get("calendar_event_key")) pm.execution.skipRequest();"""

SKIP_NO_PHONE = """// No WhatsApp number set (fill user_phone, e.g. +963944123456, to receive a real code): skip.
if (!pm.variables.get("user_phone")) pm.execution.skipRequest();"""
SKIP_NO_OTP_CODE = """// No code yet: send the code request, then put the code from WhatsApp in otp_code. Skip.
if (!pm.variables.get("user_phone") || !pm.variables.get("otp_code")) pm.execution.skipRequest();"""
SKIP_NO_OTP_MESSAGE = """// No LightOTP message id (from the backend log line "WhatsApp code sent"): skip.
if (!pm.variables.get("otp_message_id")) pm.execution.skipRequest();"""
OTP_ERRORS = (
    "Errors (`detail.code`): 400 `invalid_code` (wrong, expired or used code, or too many wrong "
    "tries), 409 `phone_taken`, 422 `invalid_phone` (WhatsApp cannot reach it), 429 "
    "`otp_resend_wait` / `otp_too_many` / `otp_busy` (with `Retry-After`), 503 "
    "`otp_not_configured` (no `LIGHTOTP_TOKEN` on the server) / `otp_unavailable`."
)

# variables that are numbers: the body holds {{name}} without quotes
NUMERIC_VARS = (
    "custom_strategy_version",
    "paper_stop_loss",
    "paper_take_profit",
    "paper_limit_price",
    "paper_bad_price",
    "sim_stop_loss",
    "sim_take_profit",
    "sim_new_stop_loss",
    "sim_limit_price",
    "sim_bad_price",
)

SKIP_NO_NEWS_COMMENT = """// No comment created in this run (News → Comment on article not sent): skip.
if (!pm.variables.get("news_comment_id")) pm.execution.skipRequest();"""
SKIP_NO_NEWS_REPLY = """// No reply created in this run (News → Reply to comment not sent): skip.
if (!pm.variables.get("news_reply_id")) pm.execution.skipRequest();"""
NEWS_COMMENT_ID = ("{{news_comment_id}}", "From Comment on article")

PAPER_PRICES = """// Prices around the fill of Place market order, so they are valid on any instrument.
const fill = Number(pm.variables.get("paper_fill_price"));
if (!fill) { pm.execution.skipRequest(); } else {
  const d = (x) => Number(x.toPrecision(8));
  pm.variables.set("paper_stop_loss", d(fill * 0.95));
  pm.variables.set("paper_take_profit", d(fill * 1.05));
  pm.variables.set("paper_limit_price", d(fill * 0.9));
  pm.variables.set("paper_bad_price", d(fill * 1.1));
}"""
SKIP_NO_PAPER_POSITION = """// No position opened in this run (market closed or Place market order not sent): skip.
if (!pm.variables.get("paper_position_id")) pm.execution.skipRequest();"""
SKIP_NO_PAPER_ORDER = """// No pending order placed in this run: skip.
if (!pm.variables.get("paper_order_id")) pm.execution.skipRequest();"""
PAPER_ERRORS = (
    "Errors (`detail.code`): 409 `market_closed` (no 1m candle in the last 15 minutes), "
    "`no_price`, `too_many_positions`, `too_many_orders`; 422 `invalid_lots`, `invalid_price`, "
    "`invalid_stop_loss`, `invalid_take_profit`, `insufficient_margin`, `no_contract_spec`, "
    "`unsupported_currency` (only USD / USDT / USDC quotes), `inactive_instrument`; 503 "
    "`not_configured` (`PAPER_TRADING_ENABLED=false`)."
)

SIM_PRICES = """// Prices around the scenario's last revealed close (from Start session), valid on any scenario.
const last = Number(pm.variables.get("sim_last_price"));
if (!last || !pm.variables.get("sim_session_id")) { pm.execution.skipRequest(); } else {
  const d = (x) => Number(x.toFixed(2));
  pm.variables.set("sim_stop_loss", d(last - 8));
  pm.variables.set("sim_take_profit", d(last + 15));
  pm.variables.set("sim_new_stop_loss", d(last - 6));
  pm.variables.set("sim_limit_price", d(last - 20));
  pm.variables.set("sim_bad_price", d(last + 20));
}"""
SKIP_NO_SIM = """// No session started in this run (simulator off or scenario not imported): skip.
if (!pm.variables.get("sim_session_id")) pm.execution.skipRequest();"""
SKIP_NO_SIM_POSITION = """// No open simulator position in this run: skip.
if (!pm.variables.get("sim_session_id") || !pm.variables.get("sim_position_id")) pm.execution.skipRequest();"""
SKIP_NO_SIM_ORDER = """// No pending simulator order in this run: skip.
if (!pm.variables.get("sim_session_id") || !pm.variables.get("sim_order_id")) pm.execution.skipRequest();"""
SIM_START_TESTS = """// Off (503) or the scenario's bars not imported (409): the rest of the folder skips.
if (pm.response.code !== 201) store.set("sim_session_id", "");"""
SIM_ERRORS = (
    "Errors (`detail.code`): 404 `not_found`; 409 `finished`, `no_price`, `not_pending`; 422 "
    "`invalid_lots` (0.01 to 20 in steps of 0.01), `invalid_price`, `invalid_stop_loss`, "
    "`invalid_take_profit`, `insufficient_margin`; 503 `not_configured` "
    "(`SIM_COACH_ENABLED=false`)."
)

SKIP_NO_AI_SETUP = """// No AI setup id yet (send Admin → AI Engine → List AI setups, or set ai_setup_id): skip.
if (!pm.variables.get("ai_setup_id")) pm.execution.skipRequest();"""

# A gold_levels setup (contract 0.3.0 example): no tp, trailing stop moved twice, then CLOSED
GOLD_LEVELS_SETUP_ID = "xauusd-gold_levels-lvl4h-pdh-20261113"
AI_INSTRUMENT_FALLBACK = """// AI setups are on the instrument of Strategies & Signals → Get prediction; without one, the chart instrument.
if (!pm.variables.get("ai_instrument_id")) pm.environment.set("ai_instrument_id", pm.variables.get("instrument_id"));"""

SKIP_NO_CHART_ANALYSIS = """// No analysis stored in this run (chart analysis off, or Analyse chart image not sent): skip.
if (!pm.variables.get("chart_analysis_id")) pm.execution.skipRequest();"""

SKIP_NO_OUTBOX_ROW = """// No AI alert in the outbox yet (send Admin → AI Engine → List AI alert outbox first): skip.
if (!pm.variables.get("ai_outbox_id")) pm.execution.skipRequest();"""

SKIP_NO_CHECKOUT = """// No checkout was opened (no expert with an active plan yet): nothing to pay.
if (!pm.variables.get("checkout_id")) pm.execution.skipRequest();"""

CHECKOUT_TESTS = """// Already subscribed to this expert (one live subscription per expert): skip the payment.
if (pm.response.code === 409) pm.execution.setNextRequest("My subscriptions");"""

MY_SUBS_TESTS = """// The subscription to {{expert_id}} (a live one first) and its first invoice.
if (json && pm.response.code === 200) {
    const mine = json.filter((s) => s.expert.id === pm.variables.get("expert_id"));
    const sub = mine.find((s) => ["trialing", "active", "past_due"].includes(s.status)) || mine[0];
    if (sub) {
        store.set("subscription_id", sub.id);
        if (sub.invoices.length) store.set("invoice_id", sub.invoices[0].id);
    } else {
        store.unset("subscription_id");
    }
}"""

SKIP_NO_SUBSCRIPTION = """// No subscription to work on.
if (!pm.variables.get("subscription_id")) pm.execution.skipRequest();"""

OPEN_CONVERSATION_TESTS = """// No chat perk (403): skip the chat requests.
if (pm.response.code >= 300) store.unset("conversation_id");"""

SKIP_NO_CONVERSATION = """// No conversation (no subscription with the chat perk).
if (!pm.variables.get("conversation_id")) pm.execution.skipRequest();"""

CHAT_CLIENT_ID_PRE = """// One client_id per message, made by the app; a retry with the same one never duplicates.
pm.variables.set("chat_client_id", pm.variables.replaceIn("{{$guid}}"));
if (!pm.variables.get("conversation_id")) pm.execution.skipRequest();"""

EXPERT_PROFILE_TESTS = """// Only experts have a profile: skip the expert-side requests for other roles.
if (pm.response.code === 403) pm.execution.setNextRequest("Get notification preferences");"""

SKIP_NO_INVOICE = """// Only when Experts → My subscriptions found an invoice in this run.
if (!pm.variables.get("invoice_id")) pm.execution.skipRequest();"""

# --- the collection ---------------------------------------------------------------------------

FOLDERS: list[Folder] = [
    Folder(
        "Health",
        "Liveness and readiness probes. **Not authenticated and not rate limited**; used by the "
        "deploy workflow and Docker health checks.",
        [
            Req(
                "health",
                "Liveness",
                "GET",
                "/health",
                'Returns `200 {"status": "ok"}` while the API process is up. Does not touch '
                "the database or Redis.",
                auth="none",
            ),
            Req(
                "health_live",
                "Liveness probe",
                "GET",
                "/health/live",
                'Returns `200 {"status": "ok"}` as long as the process answers; no dependency is '
                "checked. Meant for container liveness probes (a slow database must not get the "
                "API restarted). Successful health calls are not written to the request log.",
                auth="none",
            ),
            Req(
                "health_ready",
                "Readiness (DB + Redis)",
                "GET",
                "/health/ready",
                "Checks PostgreSQL/TimescaleDB and Redis. `status` is `ok` or `degraded`; the "
                "per-dependency result is in `checks`. Always answers 200 so dashboards can read "
                "the body. `data` is the worst stored data-quality status (`ok`, `closed`, "
                "`degraded`, `no_data`, `unknown` or `disabled`; see **Data health**), for "
                "information only: it never changes `status` or the HTTP code.",
                auth="none",
            ),
            Req(
                "health_data",
                "Data health (market data quality)",
                "GET",
                "/health/data",
                "Data quality of every monitored instrument (`DATA_QUALITY_INSTRUMENTS`, default "
                "`fxpro:XAU/USD`): the latest report of the `data_quality.check` task, which runs "
                "every minute (computed now if there is none). Each instrument has `status` "
                "(`ok`, `closed`, `degraded` or `no_data`), `last_closed_bar`, `lag_seconds`, "
                "`next_open` and the `failed_checks` (lag, missing bars, spikes…). **503** when "
                "any instrument is `degraded` or `no_data`, 200 when all are `ok` or `closed`; "
                "the top-level `status` is the worst one (`disabled` when nothing is monitored). "
                "Public and read-only; `/health/ready` does not depend on it.",
                auth="none",
                expect=[200, 503],
            ),
        ],
    ),
    Folder(
        "Auth",
        "Registration and JWT sessions.\n\n"
        "* **Access token**: short lived (`expires_in` seconds, 30 min by default), sent as "
        "`Authorization: Bearer <token>`.\n"
        "* **Refresh token**: 14 days, **rotated** on every refresh (the old one stops working).\n"
        "* API keys are always refused here (403).\n\n"
        "**Per-IP limits** on top of the normal rate limit: login 10/min (and 5/min per e-mail), "
        "register 5/min, refresh 30/min. 10 failed logins for one e-mail within 15 min lock that "
        "e-mail for 15 min.\n\n"
        "> You rarely need to call Login yourself: the collection's pre-request script logs in "
        "with `user_email` / `user_password` and refreshes the token automatically.",
        [
            Req(
                "auth_register",
                "Register",
                "POST",
                "/auth/register",
                "Self-registration always creates a **trader** (a `role` field is ignored). "
                "Password: 8–128 characters with at least one letter and one digit. The e-mail is "
                "stored lowercase.\n\nThe pre-request script generates a unique "
                "`register_email`; if no `user_email` is configured yet, the new account becomes "
                "the collection's user.",
                auth="none",
                body={
                    "email": "{{register_email}}",
                    "password": "{{register_password}}",
                    "full_name": "Postman QA",
                },
                expect=[201],
                pre=REGISTER_PRE,
                tests=REGISTER_TESTS,
                variants=[
                    Variant(
                        "409 Email already registered",
                        409,
                        body={
                            "email": "{{user_email}}",
                            "password": "Secret123",
                            "full_name": "x",
                        },
                    ),
                    Variant(
                        "422 Weak password",
                        422,
                        body={"email": "weak@example.com", "password": "short"},
                    ),
                ],
            ),
            Req(
                "auth_login",
                "Login",
                "POST",
                "/auth/login",
                "Exchanges e-mail + password for a token pair and stores both tokens in the "
                "environment (`access_token`, `refresh_token`, `access_token_expires_at`).",
                auth="none",
                body={"email": "{{user_email}}", "password": "{{user_password}}"},
                tests=LOGIN_TESTS,
                variants=[
                    Variant(
                        "401 Wrong password",
                        401,
                        body={"email": "{{user_email}}", "password": "WrongPassword1"},
                    ),
                ],
            ),
            Req(
                "auth_token",
                "Login (OAuth2 form)",
                "POST",
                "/auth/token",
                "The same login as an OAuth2 password form (`username` = e-mail). It exists for "
                "the **Authorize** button of Swagger UI (`/docs`, served outside production only, or when "
                "`API_DOCS_ENABLED=true`); apps use `/auth/login`.",
                auth="none",
                form=[
                    ("username", "{{user_email}}", "The account e-mail"),
                    ("password", "{{user_password}}", ""),
                ],
            ),
            Req(
                "auth_refresh",
                "Refresh tokens",
                "POST",
                "/auth/refresh",
                "Rotates the refresh token: the response holds a **new** pair in the same login "
                "session (the access token keeps its `sid` claim) and the old refresh token is "
                "revoked. A refresh token presented again after its rotation is treated as "
                "stolen: it answers 401, **every** session of the user ends and their WebSockets "
                "close (4401 `session ended`).",
                auth="none",
                body={"refresh_token": "{{refresh_token}}"},
                tests=LOGIN_TESTS,
                variants=[
                    Variant(
                        "401 Invalid refresh token",
                        401,
                        body={"refresh_token": "not-a-jwt"},
                    )
                ],
            ),
            Req(
                "auth_logout",
                "Logout",
                "POST",
                "/auth/logout",
                "Ends this login session: its whole refresh-token family is revoked and its "
                "WebSockets close at once (4401 `session ended`). Sessions on other devices "
                "stay. Access tokens are stateless: REST calls with one keep working until it "
                "expires, so clients should simply drop it. Idempotent.",
                body={"refresh_token": "{{refresh_token}}"},
                expect=[204],
                tests=LOGOUT_TESTS,
            ),
        ],
    ),
    Folder(
        "Users (me)",
        "The logged-in user's own profile. JWT only: API keys get 403.",
        [
            Req(
                "users_me",
                "Get my profile",
                "GET",
                "/users/me",
                "The current user, including `role` (`trader`, `analyst`, `expert`, `admin`).",
                captures={"user_id": "id"},
                variants=[Variant("401 Not authenticated", 401, auth="none")],
            ),
            Req(
                "users_me_update",
                "Update my profile",
                "PATCH",
                "/users/me",
                "Only `full_name` (1–200 characters, or `null` to clear it) can be changed here; "
                "role and status are admin operations.",
                body={"full_name": "Yazan Alsamman"},
            ),
            Req(
                "users_me_password",
                "Change my password",
                "POST",
                "/users/me/password",
                "Needs the current password. Every login session ends (refresh tokens revoked) "
                "and every WebSocket opened with a login closes (4401 `session ended`); API keys "
                "and their sockets are not affected. The test script swaps `user_password` and "
                "`user_new_password`, so running it twice restores the original password.",
                body={
                    "current_password": "{{user_password}}",
                    "new_password": "{{user_new_password}}",
                },
                expect=[204],
                tests=PASSWORD_TESTS,
                variants=[
                    Variant(
                        "400 Current password is incorrect",
                        400,
                        body={
                            "current_password": "Nope12345",
                            "new_password": "Another123",
                        },
                    )
                ],
            ),
            Folder(
                "WhatsApp Number & Sign-in (OTP)",
                "One-time codes sent over WhatsApp by LightOTP (`docs/otp.md`): verify a phone "
                "number on your account, then sign in with a code instead of the password.\n\n"
                "Each send is a real WhatsApp message (and a LightOTP credit): these requests "
                "are skipped until you set `user_phone` (international, with the country code: "
                "`+963944123456`). Send **Send phone code**, put the code you receive in "
                "`otp_code`, then send **Verify phone**; for sign-in, **Send login code** and "
                "put the new code in `otp_code` before **Sign in with code**.\n\n"
                "Codes: 5 digits, valid 5 minutes, one use, 5 wrong tries. Per number one code "
                "every 60 s (`resend_in`) and 5 per hour; per client IP 5 send requests per "
                "minute. 503 `otp_not_configured` while `LIGHTOTP_TOKEN` is not set on the "
                "server.",
                [
                    Req(
                        "users_phone_request",
                        "Send phone code",
                        "POST",
                        "/users/me/phone",
                        "Add or change your WhatsApp number, step 1: a code is sent to it over "
                        "WhatsApp. Spaces, dashes, dots, brackets and a leading `00` are "
                        "accepted and normalized to E.164. 202 with `expires_in` and `resend_in` "
                        "(seconds). " + OTP_ERRORS,
                        body={"phone": "{{user_phone}}"},
                        expect=[202],
                        pre=SKIP_NO_PHONE,
                        variants=[
                            Variant("429 Wait before another code", 429),
                            Variant(
                                "422 Not an international number",
                                422,
                                body={"phone": "0944123456"},
                            ),
                        ],
                    ),
                    Req(
                        "users_phone_verify",
                        "Verify phone",
                        "POST",
                        "/users/me/phone/verify",
                        "Step 2: the code saves the number on your account and returns your "
                        "profile with `phone_e164` and `phone_verified_at`. You can then sign in "
                        "with Send login code + Sign in with code. A code works once; it is "
                        "bound to your account and is never a login code. " + OTP_ERRORS,
                        body={"phone": "{{user_phone}}", "code": "{{otp_code}}"},
                        pre=SKIP_NO_OTP_CODE,
                        variants=[
                            Variant(
                                "400 Wrong or used code",
                                400,
                                body={"phone": "{{user_phone}}", "code": "00000"},
                            ),
                        ],
                    ),
                    Req(
                        "auth_otp_request",
                        "Send login code",
                        "POST",
                        "/auth/otp/request",
                        "Sign in with WhatsApp, step 1 (no token): a code is sent to a number "
                        "verified on an account. The answer is the same 202 for a number "
                        "without an account (nothing is sent), so it does not reveal who is "
                        "registered. In the Runner it comes less than 60 s after Send phone code: "
                        "the collection waits out that 429 (`Retry-After`) and sends it again. "
                        + OTP_ERRORS,
                        auth="none",
                        body={"phone": "{{user_phone}}"},
                        expect=[202],
                        pre=SKIP_NO_PHONE,
                        variants=[
                            Variant(
                                "202 Number without an account (nothing sent)",
                                202,
                                body={"phone": "+963933000000"},
                            ),
                        ],
                    ),
                    Req(
                        "auth_otp_login",
                        "Sign in with code",
                        "POST",
                        "/auth/otp/login",
                        "Step 2: the code gives a token pair, exactly like Login. A wrong or "
                        "expired code is 400 `invalid_code`; after 5 wrong codes the code is "
                        "dropped and a new one must be requested. Shares the login per-IP "
                        "limit. The tokens are not stored by this request: the collection keeps "
                        "using the password login.",
                        auth="none",
                        body={"phone": "{{user_phone}}", "code": "{{otp_code}}"},
                        pre=SKIP_NO_OTP_CODE,
                        variants=[
                            Variant(
                                "400 Wrong or used code",
                                400,
                                body={"phone": "{{user_phone}}", "code": "00000"},
                            ),
                        ],
                    ),
                    Req(
                        "users_phone_remove",
                        "Remove phone",
                        "DELETE",
                        "/users/me/phone",
                        "Remove your WhatsApp number: WhatsApp sign-in stops working until you "
                        "verify a number again. Idempotent (204).",
                        expect=[204],
                        pre=SKIP_NO_PHONE,
                    ),
                ],
            ),
        ],
    ),
    Folder(
        "Market Data",
        "Instruments and OHLCV candles from TimescaleDB (1m hypertable + continuous aggregates "
        "for 5m, 15m, 1h, 4h, 1d).\n\n"
        "* JWT, or an API key with the `market:read` scope.\n"
        "* Candle `time` is the bucket start in **unix seconds (UTC)**: the format Lightweight "
        "Charts expects (`series.setData(candles)`).\n"
        "* Naive datetimes in queries are taken as UTC.\n"
        "* The **economic calendar** (`/calendar/*`) uses the same access.",
        [
            Req(
                "market_instruments",
                "List instruments",
                "GET",
                "/market/instruments",
                "Paginated (`Page`: `items`, `total`, `limit`, `offset`). The first match is "
                "stored as `instrument_id` for every chart request that follows.",
                query=[
                    ("limit", "50", "1–100"),
                    ("offset", "0", ""),
                    ("q", "BTC", "Symbol contains"),
                ],
                optional_query=[
                    ("market", "crypto", "crypto | forex | stock | index | commodity"),
                    ("source", "binance", "Data source"),
                    ("is_active", "true", ""),
                ],
                captures={"instrument_id": "items.0.id", "instrument_id_2": "items.1.id"},
            ),
            Req(
                "market_instrument",
                "Get instrument",
                "GET",
                "/market/instruments/:instrument_id",
                "One instrument by id.",
                path_vars={"instrument_id": ("{{instrument_id}}", "Instrument UUID")},
                variants=[
                    Variant(
                        "404 Instrument not found",
                        404,
                        path_vars={"instrument_id": "00000000-0000-0000-0000-000000000000"},
                    )
                ],
            ),
            Req(
                "market_candles",
                "Get candles",
                "GET",
                "/market/instruments/:instrument_id/candles",
                "Candles ascending by time. With `start`: the first `limit` candles from "
                "`start`; otherwise the latest `limit` candles (up to `end` if given). "
                "`limit` max 5,000. 1m candles also carry `spread` (price units) when the "
                "feed sent one.\n\n"
                "`closed_only=true` returns only bars that have ended (`time + timeframe` <= the "
                "end of the last closed 1m bar) and adds `last_closed_bar` (unix seconds). At "
                "10:07 with 1m data up to 10:06, the 15m bar of 10:00 is still forming and 09:45 "
                "is the last closed one. Strategies and analysis should use it; charts keep the "
                "default.",
                query=[
                    ("timeframe", "{{timeframe}}", "1m | 5m | 15m | 1h | 4h | 1d"),
                    ("limit", "200", "1–5000"),
                ],
                optional_query=[
                    ("start", "2026-10-01T00:00:00Z", "ISO 8601, inclusive"),
                    ("end", "2026-10-15T00:00:00Z", "ISO 8601, inclusive"),
                    (
                        "closed_only",
                        "true",
                        "Only bars that have ended (default false includes the forming bar); "
                        "adds `last_closed_bar`",
                    ),
                ],
                path_vars={"instrument_id": ("{{instrument_id}}", "Instrument UUID")},
                variants=[
                    Variant(
                        "200 Closed bars only",
                        200,
                        query={"timeframe": "15m", "limit": "3", "closed_only": "true"},
                    ),
                    Variant("422 Invalid timeframe", 422, query={"timeframe": "2h"}),
                ],
            ),
            Req(
                "market_quote",
                "Get quote (24 h change)",
                "GET",
                "/market/instruments/:instrument_id/quote",
                "The latest price with its 24 h change: `price` and `ts` (the newest 1m candle), "
                "`ref_price` / `ref_ts` (the 1m close at or before exactly 24 h earlier; null "
                "without data that far), `change_24h` (percent), `change_24h_abs` (price units), "
                "`high_24h`, `low_24h` and `market_closed` (newest candle older than 30 minutes: "
                "the last known price). The window ends at the newest candle, so a closed market "
                "shows its last trading day. The AI chat quotes the same numbers. 404 without any "
                "1m candle.",
                path_vars={"instrument_id": ("{{instrument_id}}", "Instrument UUID")},
                variants=[
                    Variant(
                        "404 Instrument not found",
                        404,
                        path_vars={"instrument_id": "00000000-0000-0000-0000-000000000000"},
                    )
                ],
            ),
            Req(
                "market_quotes",
                "Get quotes (several instruments)",
                "GET",
                "/market/quotes",
                "Quotes for up to 20 instruments in one call, as **Get quote**: repeat "
                "`instrument_id` (duplicates are ignored). Instruments without price data are "
                "left out; an unknown id is 404.",
                query=[("instrument_id", "{{instrument_id}}", "Instrument UUID; repeat it")],
                optional_query=[
                    ("instrument_id", "{{instrument_id_2}}", "another instrument (up to 20)")
                ],
                variants=[Variant("422 No instrument", 422, query={"instrument_id": ""})],
            ),
            Req(
                "calendar_events",
                "Economic calendar events",
                "GET",
                "/calendar/events",
                "Economic events (ForexFactory: CPI, NFP, FOMC…) scheduled between `start` and "
                "`end` (at most 31 days; default today 00:00 UTC + 7 days), sorted by time. "
                "Point in time: per event the newest version known at `as_of` (default now; "
                "`as_of` is honoured for admins only). `currencies` is a comma list (default "
                "`USD`; `ALL` = every currency); `min_impact` is `holiday` < `low` < `medium` < "
                "`high`. Events without a time (All Day, Tentative) have `scheduled_at: null` "
                "and are placed by their New York `scheduled_date`. `actual_value` / "
                "`forecast_value` / `previous_value` are parsed numbers (% stripped, K/M/B "
                "multiplied).\n\n"
                "Here: a past week of the sample history imported in **Admin → Market Data**.",
                query=[
                    ("start", "2024-12-16T00:00:00Z", "ISO 8601 (default today 00:00 UTC)"),
                    ("end", "2024-12-23T00:00:00Z", "ISO 8601 (default start + 7 days)"),
                    ("currencies", "USD", "comma list, or ALL"),
                    ("min_impact", "low", "holiday | low | medium | high"),
                ],
                optional_query=[
                    ("as_of", "2024-12-18T12:00:00Z", "admins only: what was known then"),
                ],
                captures={"calendar_event_key": "events.0.event_key"},
                variants=[
                    Variant(
                        "422 More than 31 days",
                        422,
                        query={"start": "2024-01-01T00:00:00Z", "end": "2024-03-01T00:00:00Z"},
                    )
                ],
            ),
            Req(
                "calendar_event_history",
                "Economic event history",
                "GET",
                "/calendar/events/:event_key/history",
                "Every stored version of one event, oldest first: the time moved, the actual was "
                "released, the impact changed. `event_key` comes from the list.",
                path_vars={"event_key": ("{{calendar_event_key}}", "From the events list")},
                pre=SKIP_NO_CALENDAR_EVENT,
                variants=[
                    Variant(
                        "404 Event not found",
                        404,
                        path_vars={"event_key": "unknown-event"},
                    )
                ],
            ),
            Folder(
                "Chart Image Analysis",
                "Upload a screenshot of a price chart and get a structured, checked analysis from "
                "Gemini (`docs/chart-analysis.md`): trend, patterns, support and resistance, "
                "indicators seen, an idea (buy, sell or wait, with a confidence) and a summary in "
                "Arabic or English. An educational aid, **not financial advice**: every result "
                "carries a fixed `disclaimer` added by the backend.\n\n"
                "* JWT only, with a daily quota per role (UTC day): trader 5, analyst 20, expert "
                "20, admin 100.\n"
                "* The image is **never stored**, only its SHA-256, size, dimensions and type.\n"
                "* Off until `GEMINI_API_KEY` is set: every request then answers 503 "
                "`not_configured` (the tests accept it).\n"
                "* Errors are `detail = {code, message, …}` and never a 500.\n"
                "* Recorded against `docs/postman/tools/fake_gemini.py`, a local stand-in for "
                "the Gemini API (no key, no paid call).",
                [
                    Req(
                        "chart_analysis_create",
                        "Analyse chart image",
                        "POST",
                        "/analysis/chart-image",
                        "Multipart upload, answered synchronously with the stored analysis: the "
                        "model takes up to `CHART_VISION_TIMEOUT_SECONDS` (45 s); with TRIAD "
                        "explain on, a gold chart can take up to 150 s, so clients wait that "
                        "long.\n\n"
                        "* `image`: PNG, JPEG or WebP (read from its bytes), at most 5 MB, at "
                        "least 200 × 200 px.\n"
                        "* `language`: `ar` or `en` (default: your profile's language, else "
                        "`ar`); `symbol` and `timeframe` are hints (the image wins).\n"
                        "* `result` (status `ok`): `is_chart`, `symbol_guess`, "
                        "`timeframe_guess`, `trend`, `trend_strength`, `patterns`, "
                        "`support_levels`, `resistance_levels`, `indicators_seen`, `idea` "
                        "(`risk_reward` is computed by the backend, never the model's; "
                        "`entry_low`..`entry_high` is the entry zone), `summary`, `reasoning`, "
                        "`warnings`, `disclaimer`.\n"
                        "* Also in `result`: `price_axis` (read axis labels with their height in "
                        "the image, 0 = top, for drawing the levels on it), `last_candle` (the "
                        "newest candle's OHLC, the alignment key) and `levels_source`. When the "
                        "platform has recent candles for the symbol and timeframe and one matches "
                        "`last_candle`, trend, levels and idea come from the platform's engine on "
                        "real candles (`levels_source: engine`, details in `engine`, the model's "
                        "own reading in `model_reading`); otherwise `engine_skipped` says why "
                        "(`not_covered`, `no_last_candle`, `no_alignment`, `error`). When the "
                        "engine was skipped and the chart reader is on (`CHART_READER_ENABLED`, "
                        "off by default), support and resistance are read from the image's pixels "
                        "without an LLM (`levels_source: reader`, details in `reader`: `version`, "
                        "`candles`, `last_close`, `atr`; the model's own reading in "
                        "`model_reading`); otherwise `reader_skipped` says why (`unavailable`, "
                        "`error`, `no_plot_area`, `no_axis`, `no_levels`). For an "
                        "aligned gold chart, `triad` holds TRIAD's own reading of the last candle "
                        "(demo forward test) or `triad_skipped` says why not.\n"
                        "* The same image, language and hints within 24 h returns the stored "
                        "result with `cached: true`: no new call and no quota.\n"
                        "* Each new call takes one unit of the daily quota; 422 `not_a_chart` "
                        "is counted too. 429 `quota_exceeded` with `Retry-After` (seconds to "
                        "00:00 UTC); 503 `busy`, `model_busy`, `model_unavailable` or `timeout` "
                        "with `Retry-After` (no quota taken). A request cancelled before a "
                        "result is stored (the client or a proxy hung up) gives the unit back.",
                        files=[
                            (
                                "image",
                                "samples/chart_sample.png",
                                "PNG, JPEG or WebP, at most 5 MB",
                            )
                        ],
                        form=[
                            ("language", "en", "ar | en"),
                            ("symbol", "XAU/USD", "Hint"),
                            ("timeframe", "15m", "Hint"),
                        ],
                        captures={"chart_analysis_id": "id"},
                        expect=[200, 503],
                        cost=5,
                        variants=[
                            Variant("200 Same image again (cached)", 200),
                            Variant(
                                "415 Not an image",
                                415,
                                files={"image": "samples/calendar_history_sample.csv"},
                            ),
                            Variant(
                                "422 Image too small",
                                422,
                                files={"image": "samples/tiny_image.png"},
                            ),
                            Variant(
                                "422 Not a chart (counted)",
                                422,
                                files={"image": "samples/not_a_chart.png"},
                            ),
                        ],
                    ),
                    Req(
                        "chart_analysis_quota",
                        "Chart analysis quota",
                        "GET",
                        "/analysis/chart-image/quota",
                        "Analyses used and left today for your role: `limit`, `used`, "
                        "`remaining` and `resets_at` (the next 00:00 UTC).",
                        expect=[200, 503],
                    ),
                    Req(
                        "chart_analysis_history",
                        "Chart analysis history",
                        "GET",
                        "/analysis/chart-image",
                        "Your analyses, newest first, every status (`ok`, `not_chart`, "
                        "`refused`, `error`; `error` holds `{code, message}` when it is not "
                        "`ok`). Paginated: `items`, `total`, `limit`, `offset`.",
                        query=[("limit", "20", "1–100"), ("offset", "0", "")],
                        expect=[200, 503],
                    ),
                    Req(
                        "chart_analysis_get",
                        "Get chart analysis",
                        "GET",
                        "/analysis/chart-image/:chart_analysis_id",
                        "One of your analyses (404 for anyone else's).",
                        path_vars={
                            "chart_analysis_id": (
                                "{{chart_analysis_id}}",
                                "From Analyse chart image",
                            )
                        },
                        expect=[200, 503],
                        pre=SKIP_NO_CHART_ANALYSIS,
                        variants=[
                            Variant(
                                "404 Analysis not found",
                                404,
                                path_vars={
                                    "chart_analysis_id": "00000000-0000-0000-0000-000000000000"
                                },
                            )
                        ],
                    ),
                    Req(
                        "chart_analysis_delete",
                        "Delete chart analysis",
                        "DELETE",
                        "/analysis/chart-image/:chart_analysis_id",
                        "Deletes one of your analyses (404 for anyone else's). The quota unit is "
                        "not given back.",
                        path_vars={
                            "chart_analysis_id": (
                                "{{chart_analysis_id}}",
                                "From Analyse chart image",
                            )
                        },
                        expect=[204, 503],
                        pre=SKIP_NO_CHART_ANALYSIS,
                        variants=[Variant("404 Already deleted", 404)],
                    ),
                ],
            ),
            Folder(
                "AI Assistant Chat",
                "A text assistant for questions about the markets (`docs/ai-chat.md`), answered "
                "by Gemini (the same `GEMINI_API_KEY` as chart analysis). Educational, **not "
                "financial advice**: every answer carries a `disclaimer` added by the backend.\n\n"
                "* **Stateless:** send the whole conversation each time (1–20 turns, oldest "
                "first, the last from the user, each at most 2000 characters). Nothing is "
                "stored on the server.\n"
                "* The backend adds the platform's live context before the conversation: the "
                "instrument's latest price and 24 h change (`instrument_id`, default the gold "
                "feed), news sentiment and the 5 latest headlines, high-impact USD events in the "
                "next 48 h.\n"
                "* JWT only, daily quota per role (UTC day): trader 30, analyst 100, expert 100, "
                "admin 300. A failed model call gives its unit back.\n"
                "* Off until `GEMINI_API_KEY` is set: 503 `not_configured` (the tests accept "
                "it).\n"
                "* Recorded against `docs/postman/tools/fake_gemini.py` (no key, no paid call).",
                [
                    Req(
                        "ai_chat_ask",
                        "Ask the assistant",
                        "POST",
                        "/ai/chat",
                        "`{messages, language?, instrument_id?}` → `reply` (plain text, may hold "
                        "simple Markdown: lists, bold), `language`, `model`, `usage` "
                        "(`input_tokens`, `output_tokens`, `latency_ms`), `quota` (after this "
                        "answer) and `disclaimer`. `language`: `ar` or `en` (default: your "
                        "notification language).\n\n"
                        "Errors (`detail.code`): 422 `blocked`, `empty_answer`, "
                        "`could_not_answer` (no usable answer) or an invalid conversation; 429 "
                        "`quota_exceeded` with `Retry-After` (seconds to 00:00 UTC); 503 "
                        "`not_configured`, `model_busy`, `model_unavailable`, `timeout` (with "
                        "`Retry-After`); 404 unknown `instrument_id`.\n\n"
                        "Optional `triad_setup_id` or `triad_at` add a TRIAD signal and its SHAP "
                        "factors to the context: see **TRIAD → Ask the assistant about a TRIAD "
                        "signal**. GOLD APEX context (live setups, Radar and your Trader DNA) "
                        "is attached by default (`include_apex_context`, true) and summarised "
                        "in `apex_context`; `apex_setup_id`, `apex_symbol` and `what_if_price` "
                        "focus it: see **GOLD APEX → Ask the assistant about an APEX setup**.",
                        body={
                            "messages": [{"role": "user", "content": "What moves gold today?"}],
                            "language": "en",
                        },
                        expect=[200, 503],
                        cost=3,
                        variants=[
                            Variant(
                                "200 Follow-up in Arabic, about one instrument",
                                200,
                                body={
                                    "messages": [
                                        {"role": "user", "content": "What moves gold today?"},
                                        {
                                            "role": "assistant",
                                            "content": "Mainly the US dollar and the Fed "
                                            "minutes on Wednesday.",
                                        },
                                        {"role": "user", "content": "وماذا عن البيتكوين؟"},
                                    ],
                                    "language": "ar",
                                    "instrument_id": "{{instrument_id}}",
                                },
                            ),
                            Variant(
                                "422 Last message is not the user's",
                                422,
                                body={
                                    "messages": [
                                        {"role": "user", "content": "What moves gold today?"},
                                        {"role": "assistant", "content": "The US dollar."},
                                    ]
                                },
                            ),
                        ],
                    ),
                    Req(
                        "ai_chat_quota",
                        "Assistant quota",
                        "GET",
                        "/ai/chat/quota",
                        "Questions used and left today for your role: `limit`, `used`, "
                        "`remaining` and `resets_at` (the next 00:00 UTC).",
                        expect=[200, 503],
                    ),
                ],
            ),
            Folder(
                "Signal BS Detector",
                "Paste a trade signal from a Telegram channel (Arabic, English or mixed) and get "
                "a credibility check (`docs/signal-detector.md`): a score out of 100, a verdict, "
                "red flags and an explanation in Arabic and English. Educational, **not financial "
                "advice**.\n\n"
                "* JWT only and **stateless**: nothing is stored.\n"
                "* The AI model only copies the signal's fields out of the text. Its answer is "
                "used only when every price and hype phrase in it is written in the message; "
                "otherwise (model off, busy, out of quota, invalid or invented values) the "
                "built-in rule parser reads it, so the endpoint always answers.\n"
                "* The score is plain arithmetic (7 rules taken off 100) on the XAU/USD scale "
                "1.00 USD = 100 points.\n"
                "* Recorded against `docs/postman/tools/fake_gemini.py` (no key, no paid call).",
                [
                    Req(
                        "signal_detector",
                        "Check a trade signal",
                        "POST",
                        "/ai/signal-detector",
                        "`{text, live_price?}`: `text` is the signal as pasted (1–800 "
                        "characters); `live_price` is the XAU/USD price the entry is compared "
                        "with (default: the platform's latest XAU/USD 1-minute close; with none, "
                        "the stale-entry rule is skipped).\n\n"
                        "* `extraction`: `symbol` (`XAUUSD` for every gold alias), `direction` "
                        "(`BUY`, `SELL`, `UNKNOWN`), `entry_price` or `entry_zone` "
                        "(`[low, high]`), `stop_loss`, `take_profits`, "
                        "`has_open_or_trailing_sl`, `hype_phrases` (as written), "
                        "`is_pure_advertisement`.\n"
                        "* `metrics`: `entry_reference` and `entry_source` (`entry`, `zone`, "
                        "`live`), `sl_points`, `tp1_points`, `risk_reward_ratio`, "
                        "`risk_reward_formatted`, `live_price`, `live_price_deviation` (USD, "
                        "positive: the entry is above the market) and "
                        "`live_price_deviation_points`.\n"
                        "* `flags`: each with `code` (`MISSING_STOP_LOSS`, `INVERTED_LEVELS`, "
                        "`RR_TRAP`, `WIDE_STOP_LOSS`, `STALE_ENTRY`, `HYPE_PHRASE`, "
                        "`PURE_ADVERTISEMENT`, `NO_DIRECTION`, `NO_TAKE_PROFIT`, "
                        "`ENTRY_FROM_LIVE_PRICE`), `severity` (`critical`, `high`, `warning`, "
                        "`info`), `penalty` (points taken off), `title` and the text in `en` and "
                        "`ar`.\n"
                        "* `credibility_score` 0–100 and `verdict`: `PROFESSIONAL_SETUP` (75 and "
                        "up), `HIGH_RISK_CAUTION` (45–74), `LIKELY_BS_TRAP` (under 45); "
                        "`explanation` in `en` and `ar`; `disclaimer`.\n"
                        "* `meta`: `method` (`model` or `rules`), `model`, `note` (why the rules "
                        "read it), `live_price_source` (`request`, `market` or null) and "
                        "`live_price_at`.\n\n"
                        "Asking the model takes one unit of the assistant's daily quota (**AI "
                        "Assistant Chat → Assistant quota**); with none left the rules still "
                        "answer. 422 for empty text, more than 800 characters, or "
                        "`live_price` <= 0.",
                        body={
                            "text": "🔥 GOLD BUY NOW @ 4120\nSL: 4105\nTP1: 4126\nTP2: 4135\n"
                            "مضمونة 100% 🚀 VIP",
                            "live_price": 4121.5,
                        },
                        cost=3,
                        variants=[
                            Variant(
                                "200 Read by the rules (model answer refused)",
                                200,
                                body={"text": "Gold sell 4140-4145\nSL 4152\nTP 4130"},
                            ),
                            Variant("422 Empty text", 422, body={"text": "   "}),
                        ],
                    ),
                ],
            ),
            Folder(
                "Trader Report Evaluation",
                "Upload a MetaTrader 5 History Report and get the Trader Scoring Engine's "
                "evaluation of your trading back (`docs/ai-contract.md`, section 15). The "
                "backend only forwards the file to ai-service and passes its report back "
                "unchanged. Not financial advice (the report says so).\n\n"
                "* JWT only and **stateless**: neither the file nor the report is stored.\n"
                "* Recorded against ai-service's own engine run locally, on "
                "`samples/mt5_report_sample.xlsx` (a synthetic FxPro demo account, no candle "
                "source, template narrative). Without ai-service the request answers 503 "
                "`trader_unavailable` (the tests accept it).",
                [
                    Req(
                        "trader_evaluate",
                        "Evaluate MT5 History Report",
                        "POST",
                        "/me/trader/evaluate",
                        "Multipart upload with one field, `file`: the MT5 History Report as "
                        "`.html`, `.htm` or `.xlsx` (MT5 → History → Report), at most 20 MB. "
                        "Answered synchronously, in up to about 90 s, so clients wait that "
                        "long.\n\n"
                        "* The answer is the engine's report JSON (schema v3) exactly as it sent "
                        "it, with the narrative in Arabic, always gzip-compressed "
                        "(`Content-Encoding: gzip`, `Cache-Control: no-store`; HTTP clients and "
                        "Postman decompress it). Query parameters are ignored.\n"
                        "* At most `TRADER_MAX_CONCURRENT` (2) reports at a time per API worker: "
                        "429 `busy` with `Retry-After` (no queue).\n"
                        "* Errors (`detail.code`): 400 `invalid_request` (not multipart, or no "
                        "single `file` field); 413 `file_too_large`; 422 `unsupported_file` (not "
                        "a readable MT5 History Report); 502 `analysis_failed`; 503 "
                        "`not_configured` (switched off with `TRADER_EVALUATE_ENABLED=false`), "
                        "`analysis_timeout` or `trader_unavailable` (ai-service unreachable or "
                        "too slow).",
                        files=[
                            (
                                "file",
                                "samples/mt5_report_sample.xlsx",
                                "MT5 History Report: .html, .htm or .xlsx, at most 20 MB",
                            )
                        ],
                        expect=[200, 503],
                        cost=5,
                        variants=[Variant("503 Engine unreachable", 503)],
                    ),
                ],
            ),
        ],
    ),
    Folder(
        "Indicators",
        "The shared technical-indicator library (`libs/indicators`): the same code runs in the "
        "API, the backtester and the live signal engine.\n\n"
        "JWT, or an API key with `indicators:read`. Computing costs **5** rate-limit units.",
        [
            Req(
                "indicators_catalog",
                "Indicator catalog",
                "GET",
                "/indicators",
                "Every indicator with its params (type, default, min, max), outputs, placement "
                "(`overlay` on the price chart or a separate `pane`), reference levels and warm-up "
                "(`lookback`). Editors are generated from this.",
            ),
            Req(
                "indicators_compute",
                "Compute indicators",
                "POST",
                "/market/instruments/:instrument_id/indicators",
                "Up to 10 indicators over the same window `GET …/candles` returns for these "
                "parameters. Warm-up history is loaded automatically, so a value is `null` only "
                "when not enough history exists. Points are `{time, value}` (Lightweight Charts "
                "line data).",
                path_vars={"instrument_id": ("{{instrument_id}}", "Instrument UUID")},
                body={
                    "timeframe": "{{timeframe}}",
                    "limit": 200,
                    "indicators": [
                        {"name": "rsi", "params": {"length": 14}},
                        {"name": "ema", "params": {"length": 21}},
                        {"name": "bollinger", "params": {"length": 20, "std": 2}},
                    ],
                },
                cost=5,
                variants=[
                    Variant(
                        "422 Unknown indicator",
                        422,
                        body={"timeframe": "1h", "indicators": [{"name": "nope"}]},
                    )
                ],
            ),
        ],
    ),
    Folder(
        "Strategies & Signals",
        "Global strategies (`libs/strategies`), per-user activations that the live signal "
        "engine runs on every closed bar, and the signals it produced.\n\n"
        "* Catalog and preview: JWT or API key `strategies:read`; signals and predictions: "
        "`signals:read`.\n"
        "* `/me/strategies`: JWT only.\n"
        "* A custom strategy works everywhere with the key `custom:<uuid>`.",
        [
            Req(
                "strategies_catalog",
                "Strategy catalog",
                "GET",
                "/strategies",
                "The global strategies: description, params (type, default, min, max), the "
                "indicator lines to draw with each one and the history (bars) it needs before its "
                "first signal.",
            ),
            Req(
                "strategies_preview",
                "Preview strategy on chart",
                "POST",
                "/strategies/:key/preview",
                "Runs a strategy over the same candle window `GET …/candles` returns. Response: "
                "`signals` (time, side, strength, price, reason, details), Lightweight Charts "
                "`markers` and the strategy's `indicators` lines.\n\n`key` is a global key "
                "(`ma_crossover`, `rsi_reversal`, `macd_cross`, `bollinger_reversion`, "
                "`supertrend_flip`, `donchian_breakout`) or `custom:<uuid>`.",
                path_vars={"key": ("{{strategy_key}}", "Global key or custom:<uuid>")},
                body={
                    "instrument_id": "{{instrument_id}}",
                    "timeframe": "{{timeframe}}",
                    "params": {"fast": 9, "slow": 21},
                    "limit": 300,
                },
                cost=5,
                variants=[
                    Variant(
                        "422 Unknown strategy",
                        422,
                        path_vars={"key": "does_not_exist"},
                    ),
                    Variant(
                        "422 Invalid params",
                        422,
                        body={
                            "instrument_id": "{{instrument_id}}",
                            "timeframe": "1h",
                            "params": {"fast": 50, "slow": 10},
                        },
                    ),
                ],
            ),
            Req(
                "me_strategies_create",
                "Activate strategy",
                "POST",
                "/me/strategies",
                "Runs a strategy live on one instrument + timeframe for the current user. With "
                "`notify: true` each new signal is pushed to the user's WebSocket topic, with a "
                "**trade plan** from `risk_override` (per-activation risk rules) or, when it is "
                "`null`, from the user's risk profile.",
                body={
                    "strategy_key": "{{strategy_key}}",
                    "instrument_id": "{{instrument_id}}",
                    "timeframe": "{{timeframe}}",
                    "params": {"fast": 9, "slow": 21},
                    "name": "BTC 1h EMA cross",
                    "is_active": True,
                    "notify": True,
                    "risk_override": None,
                },
                expect=[201],
                captures={"user_strategy_id": "id"},
            ),
            Req(
                "me_strategies_list",
                "List my strategies",
                "GET",
                "/me/strategies",
                "All activations of the current user (not paginated).",
            ),
            Req(
                "me_strategies_update",
                "Update activation",
                "PATCH",
                "/me/strategies/:user_strategy_id",
                "Change `name`, `params`, `is_active`, `notify` or `risk_override` (risk rules "
                "for this activation's plans; `null` = back to the risk profile). Only the "
                "fields sent change.",
                path_vars={"user_strategy_id": ("{{user_strategy_id}}", "Activation UUID")},
                body={
                    "params": {"fast": 12, "slow": 26},
                    "notify": False,
                    "risk_override": {
                        "stop": {"type": "percent", "value": 1.5},
                        "take_profit": {"type": "r_multiple", "value": 2},
                        "sizing": {"mode": "risk", "risk_pct": 0.5},
                    },
                },
            ),
            Req(
                "signals_list",
                "List signals",
                "GET",
                "/signals",
                "Signals you may see, newest bar first: global strategies and custom strategies "
                "you may use (your own or public ones). A private custom strategy's signals are "
                "left out of the page and of `total`; admins see every signal. `mine=true`: only "
                "signals of my active strategies. "
                "`time` is `bar_time` in unix seconds; a signal is actionable at the open of the "
                "next bar.",
                query=[("limit", "20", "1–100"), ("offset", "0", "")],
                optional_query=[
                    ("instrument_id", "{{instrument_id}}", ""),
                    ("timeframe", "{{timeframe}}", ""),
                    ("strategy_key", "{{strategy_key}}", ""),
                    ("since", "2026-10-01T00:00:00Z", "bar_time >= since"),
                    ("mine", "true", "Only my active strategies"),
                ],
            ),
            Req(
                "recommendations_strategies",
                "Recommended strategies for a market",
                "GET",
                "/recommendations/strategies",
                "Which strategy has worked on this instrument and timeframe "
                "(`docs/recommendations.md`): the built-in strategies and the custom ones you may "
                "use (your own and public ones), ranked by `hit_rate_lower`, the Wilson 95% lower "
                "bound of their prediction hit rate here. Fewer than `RECOMMENDATION_MIN_SAMPLES` "
                "(20) decided predictions: `insufficient_history` true, ranked last. Each entry "
                "also says `already_active` (you run it here) and carries your latest completed "
                "`backtest` here (information only, not ranked).\n\n"
                "Advisory only: past results, never a guarantee. JWT or API key "
                "`strategies:read`. 404 for an unknown instrument.",
                query=[
                    ("instrument_id", "{{instrument_id}}", "Required"),
                    ("timeframe", "{{timeframe}}", "Required: 1m | 5m | 15m | 1h | 4h | 1d"),
                    ("limit", "10", "1–20"),
                ],
                variants=[
                    Variant("422 Unknown timeframe", 422, query={"timeframe": "2h"}),
                    Variant(
                        "404 Instrument not found",
                        404,
                        query={"instrument_id": "00000000-0000-0000-0000-000000000000"},
                    ),
                ],
            ),
            Req(
                "me_strategies_delete",
                "Delete activation",
                "DELETE",
                "/me/strategies/:user_strategy_id",
                "Stops the live strategy. Signals already produced are kept.",
                path_vars={"user_strategy_id": ("{{user_strategy_id}}", "Activation UUID")},
                expect=[204],
            ),
            Folder(
                "Predictions",
                "How accurate our predictions are (`docs/predictions.md`): every published prediction "
                "with its outcome, and accuracy stats over them.\n\n"
                "* Two sources in one shape: **AI setups** that reached ARMED (`source=ai`, id "
                "`ai:<setup_id>`) and buy/sell **strategy signals** (`source=strategy`, id "
                "`sig:<uuid>`).\n"
                "* `outcome`: `open`, `tp_hit`, `sl_hit` or `expired`. A signal is resolved over the "
                "next `PREDICTION_HORIZON_BARS` (10) bars of its timeframe: `tp_hit` when the move beats "
                "the instrument's `cost_per_unit`, `sl_hit` otherwise, `expired` with a `note` over a "
                "data gap (left out of the stats).\n"
                "* JWT or API key `signals:read`. Rows you may not read (another user's private strategy) "
                "are left out of lists, totals and stats.\n"
                "* v1 has no model: `probability` is null, so `brier_score` is null and `calibration` "
                "`[]`. The recorded stats include one setup of the ai-service contract's example, which "
                "carries a probability.",
                [
                    Req(
                        "predictions_list",
                        "List predictions",
                        "GET",
                        "/predictions",
                        "`{items, total}`, newest first (`generated_at`). Each item: `id`, `source`, "
                        "`symbol`, `timeframe`, `strategy_key` (AI setups: their profile), `direction`, "
                        "`probability`, `risk_reward` (AI: r multiple), `generated_at`, `resolved_at`, "
                        "`outcome`, `realized_r` (AI), `return_pct` (signals: the move over the horizon, "
                        "signed in the signal's direction, %), `model_version`, `taken_by_user` and "
                        "`note`.",
                        query=[("limit", "20", "1–200"), ("offset", "0", "")],
                        optional_query=[
                            ("source", "strategy", "ai | strategy"),
                            ("instrument_id", "{{instrument_id}}", ""),
                            ("timeframe", "1h", "AI setups: 15m"),
                            ("strategy_key", "ma_crossover", "A strategy key, or an AI profile"),
                            ("profile", "intraday", "AI setups only"),
                            ("outcome", "tp_hit", "open | tp_hit | sl_hit | expired"),
                            ("from", "2026-10-01T00:00:00Z", "generated_at >= from"),
                            ("to", "2026-12-31T23:59:59Z", "generated_at <= to"),
                        ],
                        captures={"prediction_id": "items.1.id"},
                        variants=[
                            Variant("200 AI setups only", 200, query={"source": "ai"}),
                            Variant("422 Unknown outcome", 422, query={"outcome": "won"}),
                            Variant("422 limit above 200", 422, query={"limit": "500"}),
                        ],
                    ),
                    Req(
                        "predictions_stats",
                        "Prediction accuracy stats",
                        "GET",
                        "/predictions/stats",
                        "Accuracy over the same rows as the list, with the same filters, computed in "
                        "SQL: `total`, `open`, `resolved`, `hit_rate` = tp_hit / (tp_hit + sl_hit) "
                        "(expired rows are not in it), the counts per outcome, `excluded_count` (data "
                        "gaps), `mean_realized_r` (AI), `mean_return_pct` (signals), `brier_score` and "
                        "`calibration` (0.1 bins) over rows that have a probability, and `by_strategy`.",
                        optional_query=[
                            ("source", "strategy", "ai | strategy"),
                            ("instrument_id", "{{instrument_id}}", ""),
                            ("timeframe", "1h", "AI setups: 15m"),
                            ("strategy_key", "ma_crossover", "A strategy key, or an AI profile"),
                            ("profile", "intraday", "AI setups only"),
                            ("outcome", "tp_hit", "open | tp_hit | sl_hit | expired"),
                            ("from", "2026-10-01T00:00:00Z", "generated_at >= from"),
                            ("to", "2026-12-31T23:59:59Z", "generated_at <= to"),
                        ],
                        variants=[
                            Variant("200 Strategy signals only", 200, query={"source": "strategy"}),
                        ],
                    ),
                    Req(
                        "predictions_get",
                        "Get prediction",
                        "GET",
                        "/predictions/:prediction_id",
                        "One prediction with its details. A strategy signal adds `signal`: `bar_time`, "
                        "`price` (the entry the outcome is measured from), `strength` (0..1, not a "
                        "probability), `reason` and its `outcome` row (`horizon_bars`, `exit_ts`, "
                        "`exit_price`, `return_pct`, `mfe_pct`, `mae_pct`, `correct`, `cost_per_unit`, "
                        "`note`; null while open). An AI setup adds `ai`: `state`, `entry`, `sl`, `tp`, "
                        "`grade`, `ev_r`, `valid_until` and its state `events`; a setup without a target "
                        "(`gold_levels`) has `tp` and `risk_reward` null, `exit_type` (`trailing` "
                        "or `time`), `exit_reason`, `exit_label` (`ar`, `en`) and its stop moves "
                        "(`sl_history`; events with reason `sl_moved` carry the new `sl`).\n\n"
                        "404 when the id is unknown or not yours to read. The AI setup's instrument "
                        "is stored as `ai_instrument_id` for Risk Management → Follow AI setups.",
                        path_vars={
                            "prediction_id": (
                                "ai:{{ai_setup_id}}",
                                "ai:<setup_id> or sig:<uuid> (e.g. {{prediction_id}})",
                            )
                        },
                        pre=SKIP_NO_AI_SETUP,
                        captures={"ai_instrument_id": "instrument_id"},
                        variants=[
                            Variant(
                                "200 Strategy signal (resolved)",
                                200,
                                path_vars={"prediction_id": "{{prediction_id}}"},
                            ),
                            Variant(
                                "200 AI setup without a target (trailing stop)",
                                200,
                                path_vars={"prediction_id": f"ai:{GOLD_LEVELS_SETUP_ID}"},
                            ),
                            Variant(
                                "404 Prediction not found",
                                404,
                                path_vars={
                                    "prediction_id": "sig:00000000-0000-0000-0000-000000000000"
                                },
                            ),
                        ],
                    ),
                ],
            ),
        ],
    ),
    Folder(
        "Risk Management",
        "Stops, trailing stops, targets, position sizing and account guards "
        "(`docs/risk-management.md`). The same rules run in backtests and in the **trade plan** "
        "attached to every live signal (entry, stop, targets, quantity, money at risk, R:R).\n\n"
        "* Risk profile and signal plans: JWT only.\n"
        "* Schema and position-size calculator: JWT or API key `strategies:read`.\n"
        "* Templates: `conservative`, `balanced` (default), `aggressive`.\n"
        "* **AI setups** (`docs/risk-management.md#ai-setups`): the size of an AI setup for your "
        'account, "I took this trade", your taken trades and the instruments whose ARMED '
        "setups you are alerted about (follows). The setup id comes from "
        "**Admin → AI Engine → List AI setups** (`ai_setup_id`); the size also accepts an API "
        "key with `signals:read`.",
        [
            Req(
                "risk_schema",
                "Risk schema & templates",
                "GET",
                "/risk/schema",
                "JSON Schema of a risk config (`stop`, `trailing`, `take_profit`, `sizing`, "
                "`guards`, `fee_bps`) and the normalised templates. Editors are generated from "
                "this.",
            ),
            Req(
                "risk_profile_get",
                "Get my risk profile",
                "GET",
                "/me/risk-profile",
                "Created on first read with the `balanced` template, 10,000 USDT and leverage "
                "100. `account_size` is what the user declares; the platform never connects to an "
                "exchange. `template` is set while the config is unchanged from a template. "
                "`ai_risk` (read-only) holds the values AI setups are sized with (balance, "
                "currency, leverage, risk per trade, daily-loss limit, max drawdown) and where "
                "each comes from (`sources`: `profile`, `config` or `default`), with `error` "
                "set when the profile cannot be used.",
            ),
            Req(
                "risk_profile_put",
                "Update my risk profile",
                "PUT",
                "/me/risk-profile",
                "`{account_size, quote_currency, leverage, config}` or `{template}` (not both; "
                "neither changes only the account). The config is stored normalised. 422 lists "
                "every config error with its `path` (e.g. `stop.multiplier`). `leverage` (0–10,000) "
                "sets the margin of AI setups; a new `account_size` restarts their drawdown guard.",
                body={
                    "account_size": 25000,
                    "quote_currency": "USDT",
                    "leverage": 100,
                    "config": RISK_CONFIG,
                },
                variants=[
                    Variant(
                        "200 From a template",
                        200,
                        body={"account_size": 10000, "template": "conservative"},
                    ),
                    Variant(
                        "422 Invalid config (paths)",
                        422,
                        body={
                            "config": {
                                "stop": {"type": "atr", "length": 14, "multiplier": 0},
                                "take_profit": {"type": "r_multiple", "value": 2},
                            }
                        },
                    ),
                ],
            ),
            Req(
                "risk_position_size",
                "Position-size calculator",
                "POST",
                "/risk/position-size",
                "A trade plan on the **last closed bar**: stop, targets, quantity, notional, "
                "money at risk and R:R. Omitted `entry` / `stop` come from that bar (its close and "
                "the stop rule); omitted `config` / `account_size` from your risk profile. A "
                "`stop` price replaces the stop rule. On an instrument with contract specs the "
                "plan is sized in the account currency and adds `lots`, `lots_feasible`, "
                "`lots_risk_amount`, `conversion_rate` and `sizing_warnings`. An instrument with a "
                "fixed cost per unit (XAU/USD: 0.25) counts it in the risk per unit instead of "
                "`fee_bps` (the plan carries `cost_per_unit` and a warning).",
                body={
                    "instrument_id": "{{instrument_id}}",
                    "timeframe": "{{timeframe}}",
                    "side": "buy",
                },
                variants=[
                    Variant(
                        "200 Explicit entry, stop, rules and account",
                        200,
                        body={
                            "instrument_id": "{{instrument_id}}",
                            "timeframe": "{{timeframe}}",
                            "side": "sell",
                            "entry": 72000,
                            "stop": 73500,
                            "account_size": 5000,
                            "config": {
                                "take_profit": {
                                    "type": "r_multiple",
                                    "levels": [
                                        {"r": 1.5, "close_pct": 50},
                                        {"r": 3, "close_pct": 50},
                                    ],
                                },
                                "sizing": {"mode": "risk", "risk_pct": 2},
                            },
                        },
                    ),
                ],
            ),
            Req(
                "risk_signal_plans",
                "My signal trade plans",
                "GET",
                "/me/signal-plans",
                "The trade plans of your live signals (one per signal and activation), newest "
                "bar first, each with its `signal`. A plan with `invalid_reason` set (e.g. "
                "`stop_unavailable`) should not be traded. Each plan carries `risk_source` "
                "(`override`, `profile` or `default`) and the exact `risk_config` used. Plans of "
                "a strategy you may no longer use (made private by its author) are left out.",
                query=[("limit", "20", "1–100"), ("offset", "0", "")],
                optional_query=[
                    ("instrument_id", "{{instrument_id}}", ""),
                    ("timeframe", "{{timeframe}}", ""),
                    ("strategy_key", "{{strategy_key}}", ""),
                    ("since", "2026-10-01T00:00:00Z", "bar_time >= since"),
                ],
            ),
            Req(
                "ai_setup_size",
                "AI setup size for my account",
                "GET",
                "/ai/setups/:setup_id/size",
                "The setup sized for your account: by ai-service `/v1/size` or, when it is not "
                "available, by the backend (`source`: `remote` or `local`; a local size always has a "
                "warning saying so). The daily-loss "
                "and drawdown guards of your taken trades apply first. Returns `lots`, "
                "`risk_amount`, `margin_required`, `feasible`, `warnings`, the `inputs` used "
                "(with their `sources`) and whether you `taken` it. Stored and reused while the "
                "inputs are the same.\n\n"
                "409: the setup has no prices (not ARMED or ACTIVE) or its instrument no specs. "
                "422: your risk profile cannot be used. 502: ai-service answered outside the "
                "contract. 503: ai-service unavailable and `AI_SIZE_MODE=remote`.",
                path_vars={"setup_id": ("{{ai_setup_id}}", "From Admin → AI Engine")},
                pre=SKIP_NO_AI_SETUP,
                variants=[
                    Variant(
                        "404 Setup not found",
                        404,
                        path_vars={"setup_id": "unknown-setup"},
                    )
                ],
            ),
            Req(
                "ai_setup_explanation",
                "AI setup explanation",
                "GET",
                "/ai/setups/:setup_id/explanation",
                "The setup explained in `lang` (`ar` or `en`, default `en`), only when it may be "
                "shown: verified by ai-service against the setup's numbers "
                "(`explanation_status`: `verified`) or the fixed template filled with them "
                "(`template`). Otherwise `explanation` is null and `explanation_status` is "
                '`unavailable`: show "الشرح غير متاح" / "Explanation unavailable". No '
                "unverified number ever reaches a user. 404 unknown setup.",
                path_vars={"setup_id": ("{{ai_setup_id}}", "From Admin → AI Engine")},
                query=[("lang", "ar", "ar or en (default en)")],
                pre=SKIP_NO_AI_SETUP,
                variants=[
                    Variant(
                        "200 Unavailable (no shown explanation in English)",
                        200,
                        query={"lang": "en"},
                    ),
                    Variant(
                        "422 Unknown language",
                        422,
                        query={"lang": "fr"},
                    ),
                    Variant(
                        "404 Setup not found",
                        404,
                        path_vars={"setup_id": "unknown-setup"},
                    ),
                ],
            ),
            Req(
                "ai_setup_take",
                "I took this AI setup",
                "POST",
                "/ai/setups/:setup_id/take",
                "Only while the setup is ARMED or ACTIVE (409 otherwise). The body is optional: "
                "`lots` defaults to your stored size, `entry_price` to none. 201 the first time, "
                "200 with the same take afterwards. `realized_r` and `pnl` (realized R × "
                "`risk_amount`) are filled when the setup ends.",
                path_vars={"setup_id": ("{{ai_setup_id}}", "From Admin → AI Engine")},
                body={"lots": 0.2, "entry_price": 2400.5},
                expect=[201, 200],
                pre=SKIP_NO_AI_SETUP,
                variants=[Variant("200 Already taken (unchanged)", 200)],
            ),
            Req(
                "ai_follow",
                "Follow AI setups",
                "PUT",
                "/me/ai/follows/:instrument_id/:profile",
                "Alert me when a setup of this instrument and profile becomes **ARMED** (an "
                "`ai_setup` notification and, live, the `ai_setups` WebSocket topic), optionally "
                "only from `min_grade` (`A` best … `D`; null: all). Nobody follows anything until "
                "they ask. Idempotent: calling it again only changes `min_grade`. After ARMED "
                "you hear about a setup (ACTIVE, CLOSED, EXPIRED, INVALIDATED) only if you took "
                "it. 404 unknown instrument, 422 unknown profile (today: `intraday` and "
                "`gold_levels`).\n\n"
                "`min_grade` is always stored but applied only while grades are enabled "
                "(`AI_GRADES_ENABLED`): the response's `min_grade_active` says which. In v1 "
                "(rules only, no model) every grade is null, so `min_grade_active` is false and "
                'every follower gets every ARMED alert; show "grade filter available when grades '
                'are enabled".',
                path_vars={
                    "instrument_id": ("{{ai_instrument_id}}", "XAU/USD: the AI setup's instrument"),
                    "profile": ("intraday", "The ai-service profile"),
                },
                pre=AI_INSTRUMENT_FALLBACK,
                body={"min_grade": "B"},
                variants=[
                    Variant(
                        "422 Unknown profile",
                        422,
                        path_vars={"profile": "scalping"},
                    ),
                    Variant(
                        "404 Instrument not found",
                        404,
                        path_vars={"instrument_id": "00000000-0000-0000-0000-000000000000"},
                    ),
                ],
            ),
            Req(
                "ai_follows",
                "My AI setup follows",
                "GET",
                "/me/ai/follows",
                "The instruments and profiles whose ARMED setups you are alerted about, with "
                "their `min_grade` and `min_grade_active` (whether `min_grade` filters the alerts "
                "now; false in v1).",
            ),
            Req(
                "me_recommendations",
                "My recommendations",
                "GET",
                "/me/recommendations",
                "What to look at now, best `score` first, then newest (`docs/recommendations.md`): "
                "the open buy/sell signals of your **active** strategy activations, at most "
                "`RECOMMENDATION_MAX_AGE_BARS` (3) bars old, and the ARMED or ACTIVE AI setups of "
                "the instruments and profiles you follow.\n\n"
                "Each item: `id` (`sig:<uuid>` or `ai:<setup_id>`, the same id as "
                "`GET /predictions/:prediction_id`), `age_bars`, your stored `plan` (or "
                "`plan_missing_reason`: `no_plan_stored` or `not_sized_yet`; nothing is sized "
                "here), the `track_record` of its strategy or AI profile on that market, and "
                "`score` (0..1) with `score_reasons`: the hit rate's Wilson lower bound (or 0.5 "
                "with too little history) × 0.85 per bar of age, + 0.05 when your risk profile is "
                "complete.\n\n"
                "Advisory only: a ranking from past outcomes, not a probability and never a "
                "guarantee. JWT only.",
                query=[("limit", "20", "1–50")],
                variants=[Variant("422 limit above 50", 422, query={"limit": "100"})],
            ),
            Req(
                "ai_unfollow",
                "Unfollow AI setups",
                "DELETE",
                "/me/ai/follows/:instrument_id/:profile",
                "Stop the ARMED alerts of this instrument and profile (404 when not followed). "
                "Alerts of setups you took keep coming.",
                path_vars={
                    "instrument_id": ("{{ai_instrument_id}}", "XAU/USD: the AI setup's instrument"),
                    "profile": ("intraday", "The ai-service profile"),
                },
                pre=AI_INSTRUMENT_FALLBACK,
                expect=[204],
                variants=[Variant("404 Not followed", 404)],
            ),
            Req(
                "ai_trades",
                "My AI trades",
                "GET",
                "/me/ai/trades",
                "Your taken AI setups, newest first: the take (lots, risk, entry, result) with "
                "the setup's current `state`, direction and prices. A setup without a target "
                "(`gold_levels`, contract 0.3.0) has `tp` null, `exit_type` `trailing` or `time` "
                "(null or `target`: a normal tp), `exit_label` ready to show in Arabic and "
                "English, and once it ended `exit_reason` (e.g. `trailing_stop`, `time`, `stop`, "
                "`tp_hit`); `sl` is the current stop after its last move.",
                query=[("limit", "50", "1–100"), ("offset", "0", "")],
            ),
            Req(
                "ai_volatility_today",
                "Today's expected move",
                "GET",
                "/ai/volatility/today",
                'The card "توقع حركة اليوم" (B13, contract 0.3.0 `volatility`): the first `ok` '
                "answer of ai-service for today's New York trading day (window 02:00 to 16:45 "
                "America/New_York), fixed for the whole day. `status: ok` with `day`, `model`, "
                "`expected_move_pct`, `range_pct` and `range_usd` (`p20`, `p50`, `p80`), "
                "`level` with `level_label` (`ar`, `en`), the optional `cost_regime` (Y41: "
                "20-day `(median 15m spread + commission) / ATR(1h)`: `status` (`ok`, "
                "`insufficient_history`, `missing_spread`, `not_supported`), `version`, "
                "`cost_atr`, `threshold` (0.03), `state` `low_cost` / `high_cost` with "
                "`state_label` (`ar`, `en`), `atr_1h_usd`, `cost_usd`, `days`; null when "
                "ai-service did not send it; information only) and the day's high-impact "
                "`news`.\n\n"
                "Before it is known: `status: pending` with `reason` `before_window` (before "
                "02:00 New York), `weekend` or `not_received` (no answer yet). Any logged-in "
                "user. 404 unknown instrument.",
                query=[("instrument_id", "{{ai_instrument_id}}", "XAU/USD: the AI instrument")],
                pre=AI_INSTRUMENT_FALLBACK,
                variants=[
                    Variant(
                        "200 Pending (no answer for this instrument)",
                        200,
                        query={"instrument_id": "{{instrument_id}}"},
                    ),
                    Variant(
                        "404 Instrument not found",
                        404,
                        query={"instrument_id": "00000000-0000-0000-0000-000000000000"},
                    ),
                ],
            ),
            Req(
                "ai_volatility",
                "Expected move history",
                "GET",
                "/ai/volatility",
                "The stored days of an instrument (New York trading days), newest first, each "
                "as in Today's expected move (with `level_label` and `cost_regime`), paged. "
                "404 unknown instrument.",
                query=[
                    ("instrument_id", "{{ai_instrument_id}}", "XAU/USD: the AI instrument"),
                    ("limit", "30", "1–200"),
                    ("offset", "0", ""),
                ],
                optional_query=[
                    ("from", "2026-11-01", "day >= from"),
                    ("to", "2026-11-30", "day <= to"),
                ],
                pre=AI_INSTRUMENT_FALLBACK,
                variants=[
                    Variant(
                        "422 limit above 200",
                        422,
                        query={"limit": "500"},
                    ),
                ],
            ),
            Req(
                "ai_news_pre_release",
                "Expected range before USD releases",
                "GET",
                "/ai/news/pre-release",
                "Gold's expected 60-minute range after each USD high-impact release of the next "
                "`AI_NEWS_PRE_RELEASE_HOURS` (default 24): a **size estimate with no direction** "
                "(baseline B2, PREREG_NEWS_REVISED Addendum 2), from ai-service "
                "`POST /v1/news/pre-release`. The answer has `status` (`ok`, `disabled`, "
                "`not_ready`), `version`, `label` and `label_ar` (the size-estimate wording to "
                "show, in English and Arabic) and `clusters`: one per release time, with "
                "`scheduled_at`, `events` (titles), `lead`, `status` (`provisional` before the "
                "release minute, `ok` from then on, `hidden_coverage` when the lead's 2026 "
                "coverage is outside 45–65%, `no_lead`, `no_bars`), `released` (true for the "
                "hour after the release, when the cluster stays in the answer with its final "
                "numbers), `range_usd_q20` / `q50` / `q80`, `coverage_2026` and "
                "`reference_price`.\n\n"
                "Off by default: `status: disabled` with no clusters unless "
                "`AI_NEWS_PRE_RELEASE_ENABLED=true`; `not_ready` until ai-service holds the 2026 "
                "coverage. Any logged-in user. 503 when ai-service is unavailable or answers "
                "outside the contract; 404 when the XAU/USD instrument is missing.",
            ),
            Req(
                "ai_setup_untake",
                "Undo AI setup take",
                "DELETE",
                "/ai/setups/:setup_id/take",
                "Undo it while the setup has not ended (409 after it ended; 404 when not taken).",
                path_vars={"setup_id": ("{{ai_setup_id}}", "From Admin → AI Engine")},
                expect=[204],
                pre=SKIP_NO_AI_SETUP,
                variants=[Variant("404 Not taken", 404)],
            ),
        ],
    ),
    Folder(
        "Custom Strategies",
        "No-code strategies built by users (`docs/custom-strategies.md`):\n\n"
        "* **Builder**: indicator/price/constant conditions combined with `all` (AND) / `any` "
        "(OR).\n"
        "* **Composite**: 2–5 strategies (global or custom) that vote.\n\n"
        "A custom strategy has the key `custom:<uuid>` and works in preview, backtests and "
        "activations. Someone else's private strategy always answers **404**. Limits: trader 5, "
        "other roles 50; only analysts, experts and admins can publish.",
        [
            Req(
                "custom_schema",
                "Definition schema & editor catalog",
                "GET",
                "/custom-strategies/schema",
                "JSON Schema of both definitions plus everything an editor needs: indicators "
                "(params, outputs), price fields, ops with their operands, composite modes, the "
                "global strategies and every limit. JWT or API key `strategies:read`.",
            ),
            Req(
                "custom_validate",
                "Validate definition",
                "POST",
                "/custom-strategies/validate",
                "Checks a definition without saving it. **Always 200**: `{valid, errors[], "
                "history, definition, definition_hash}`; each error has the JSON path of the "
                "problem. Rate-limit cost 2.",
                body={"kind": "builder", "definition": RSI_BOLLINGER},
                cost=2,
                variants=[
                    Variant(
                        "200 Invalid definition (errors with paths)",
                        200,
                        body={
                            "kind": "builder",
                            "definition": {
                                "schema_version": 1,
                                "category": "trend",
                                "buy": {
                                    "all": [
                                        {
                                            "left": {
                                                "type": "indicator",
                                                "name": "rsi",
                                                "params": {"length": 0},
                                            },
                                            "op": "<",
                                            "right": {"type": "constant", "value": 30},
                                        }
                                    ]
                                },
                            },
                        },
                    )
                ],
            ),
            Req(
                "custom_from_text",
                "Build strategy from text (AI)",
                "POST",
                "/custom-strategies/from-text",
                "AI Strategy Builder: `prompt` (5–1500 characters, Arabic or English, e.g. "
                '"buy when RSI crosses under 30, sell above 70") is compiled into a Builder '
                "definition that already passed **Validate definition**. The language model "
                "refines it when `GEMINI_API_KEY` is set and its answer validates (`compiler`: "
                "`llm_verified`), otherwise the built-in rule compiler does it (`deterministic`).\n\n"
                "Answer: `name`, `description`, `kind` (`builder`), `definition`, `valid`, "
                "`history`, `definition_hash`, `compiler`, `explanation_ar` / `_en` and a "
                '`suggested_backtest_config` for **Queue backtest**. With `"save": true` '
                "(optional `name`) it is also saved to your library: `saved_strategy_id` and "
                "`saved_strategy_key` (`custom:<uuid>`; the per-role limit applies). Rate-limit "
                "cost 2.",
                body={"prompt": "شراء عند تقاطع RSI تحت 30 وبيع فوق 70", "save": False},
                cost=2,
                variants=[
                    Variant(
                        "200 English idea",
                        200,
                        body={
                            "prompt": "Buy when EMA 20 crosses above EMA 50 and RSI is above 50",
                            "save": False,
                        },
                    ),
                    Variant("422 Prompt too short", 422, body={"prompt": "RSI"}),
                ],
            ),
            Req(
                "custom_create",
                "Create custom strategy",
                "POST",
                "/me/custom-strategies",
                "`kind` = `builder` or `composite`. 422 lists every definition error, 409 name "
                "taken (case-insensitive), 400 over your limit, 403 `public` as a trader. The "
                "stored definition is normalised (defaults written out).",
                body={
                    "name": "RSI + Bollinger dip {{$timestamp}}",
                    "description": "Buy oversold closes under the lower band, sell RSI > 65.",
                    "kind": "builder",
                    "definition": RSI_BOLLINGER,
                    "visibility": "private",
                },
                expect=[201],
                captures={
                    "custom_strategy_id": "id",
                    "custom_strategy_key": "key",
                    "custom_strategy_version": "version",
                },
                variants=[
                    Variant(
                        "201 Composite strategy",
                        201,
                        body={
                            "name": "Reversal vote {{$timestamp}}",
                            "kind": "composite",
                            "definition": COMPOSITE,
                        },
                    ),
                    Variant(
                        "422 Invalid definition",
                        422,
                        body={
                            "name": "Broken",
                            "kind": "builder",
                            "definition": {"schema_version": 1, "category": "trend"},
                        },
                    ),
                ],
            ),
            Req(
                "custom_list",
                "List my custom strategies",
                "GET",
                "/me/custom-strategies",
                "Your strategies without definitions, newest first.",
                query=[("limit", "50", "1–100"), ("offset", "0", "")],
                optional_query=[("kind", "builder", "builder | composite")],
            ),
            Req(
                "custom_get",
                "Get custom strategy",
                "GET",
                "/me/custom-strategies/:strategy_id",
                "Full strategy: `key`, `definition`, `valid` + `errors` (false if a member was "
                "deleted or made private), `history` (warm-up bars) and `usage` counts.",
                path_vars={"strategy_id": ("{{custom_strategy_id}}", "Custom strategy UUID")},
            ),
            Req(
                "custom_replace",
                "Replace definition",
                "PUT",
                "/me/custom-strategies/:strategy_id",
                "Replaces the definition. `version` must be the version you edited: a change by "
                "another client in between answers **409** with `current_version`. Active setups "
                "follow the new definition from the next bar.",
                path_vars={"strategy_id": ("{{custom_strategy_id}}", "Custom strategy UUID")},
                body={
                    "version": "{{custom_strategy_version}}",
                    "definition": EMA_CROSS,
                },
                captures={"custom_strategy_version": "version"},
                variants=[
                    Variant(
                        "409 Stale version",
                        409,
                        body={"version": 1, "definition": EMA_CROSS},
                    )
                ],
            ),
            Req(
                "custom_update",
                "Update name / visibility",
                "PATCH",
                "/me/custom-strategies/:strategy_id",
                "`name`, `description`, `visibility` (`private` | `public`). Publishing needs the "
                "analyst, expert or admin role (403 for traders).",
                path_vars={"strategy_id": ("{{custom_strategy_id}}", "Custom strategy UUID")},
                body={
                    "description": "EMA 9/21 cross, shared with the team.",
                    "visibility": "public",
                },
                expect=[200, 403],
            ),
            Req(
                "custom_clone",
                "Clone my strategy",
                "POST",
                "/me/custom-strategies/:strategy_id/clone",
                'A private copy named `"<name> (copy)"`.',
                path_vars={"strategy_id": ("{{custom_strategy_id}}", "Custom strategy UUID")},
                expect=[201],
                captures={"custom_strategy_clone_id": "id"},
            ),
            Req(
                "custom_public",
                "Browse public strategies",
                "GET",
                "/custom-strategies/public",
                "Everyone's public strategies, most recently updated first, with the author's "
                "display name and role (never user ids). JWT or API key `strategies:read`.",
                query=[("limit", "20", "1–100"), ("offset", "0", "")],
                optional_query=[
                    ("search", "EMA", "Part of the name"),
                    ("kind", "builder", "builder | composite"),
                ],
                captures={"public_strategy_id": "items.0.id"},
            ),
            Req(
                "custom_public_clone",
                "Clone public strategy",
                "POST",
                "/custom-strategies/public/:strategy_id/clone",
                "Copies a public strategy into your list (private, `cloned_from` set; your limit "
                "applies).",
                path_vars={"strategy_id": ("{{public_strategy_id}}", "Public strategy UUID")},
                expect=[201],
                pre=SKIP_NO_PUBLIC_STRATEGY,
                captures={"public_clone_id": "id"},
            ),
            Req(
                "custom_delete",
                "Delete custom strategy",
                "DELETE",
                "/me/custom-strategies/:strategy_id",
                "Deactivates its activations; signals and backtests are kept. 409 if one of your "
                "composites uses it. The test script also deletes the clones made above.",
                path_vars={"strategy_id": ("{{custom_strategy_id}}", "Custom strategy UUID")},
                expect=[204],
                tests=CUSTOM_CLEANUP,
            ),
        ],
    ),
    Folder(
        "Backtests",
        "Historical simulation of a strategy (`docs/backtesting.md`). Runs on a dedicated "
        "Celery queue; progress is pushed on the user's WebSocket topic (`backtest_progress`, "
        "`backtest_completed`, `backtest_failed`) or can be polled.\n\n"
        "* Create, compare, cancel/delete: JWT. Reading: also API key `backtests:read`.\n"
        "* Creating costs **5** rate-limit units; per-role limits on running and daily "
        "backtests apply.",
        [
            Req(
                "backtests_create",
                "Queue backtest",
                "POST",
                "/backtests",
                "Answers **202** with the id while the worker runs it. `params` and `config` are "
                "optional (defaults are stored resolved). `config` takes the risk rules of "
                "`docs/risk-management.md` (`stop`, `trailing`, `take_profit` with partial "
                '`levels`, `sizing`, `guards`, `check_entry_bar`); `"risk_profile": true` uses '
                "your risk profile instead. An instrument with a fixed cost per unit (XAU/USD: "
                "0.25) gets `config.cost_per_unit` from the server and `fee_bps` / "
                "`slippage_bps` are then ignored; sending `cost_per_unit` yourself answers 422. "
                "422: unknown strategy, bad params or config (with "
                "`path`, e.g. `stop.multiplier`), `start ≥ end`, `end` in the future, no "
                "candles in the range.",
                body={
                    "instrument_id": "{{instrument_id}}",
                    "timeframe": "{{timeframe}}",
                    "strategy_key": "{{strategy_key}}",
                    "params": {"fast": 9, "slow": 21},
                    "start": "{{backtest_start}}",
                    "end": "{{backtest_end}}",
                    "config": {
                        "initial_capital": 10000,
                        "fee_bps": 10,
                        "slippage_bps": 5,
                        "direction": "long_only",
                        "sizing": {"mode": "risk", "risk_pct": 1.0},
                        "stop": {"type": "atr", "length": 14, "multiplier": 2},
                        "take_profit": {
                            "type": "r_multiple",
                            "levels": [
                                {"r": 1, "close_pct": 50},
                                {"r": 2, "close_pct": 50},
                            ],
                        },
                        "trailing": {"type": "atr", "length": 14, "multiplier": 3},
                        "guards": {"max_drawdown_pct": 15},
                        "check_entry_bar": True,
                        "exits": {
                            "max_bars_held": None,
                            "exit_on_opposite_signal": True,
                        },
                    },
                },
                expect=[202],
                captures={"backtest_id": "id"},
                pre=BACKTEST_DATES,
                cost=5,
                variants=[
                    Variant(
                        "422 start must be before end",
                        422,
                        body={
                            "instrument_id": "{{instrument_id}}",
                            "timeframe": "1h",
                            "strategy_key": "ma_crossover",
                            "start": "2026-10-10T00:00:00Z",
                            "end": "2026-10-01T00:00:00Z",
                        },
                    ),
                    Variant(
                        "422 cost_per_unit is set by the server",
                        422,
                        body={
                            "instrument_id": "{{instrument_id}}",
                            "timeframe": "{{timeframe}}",
                            "strategy_key": "{{strategy_key}}",
                            "start": "{{backtest_start}}",
                            "end": "{{backtest_end}}",
                            "config": {"cost_per_unit": 0.25},
                        },
                    ),
                ],
            ),
            Req(
                "backtests_get",
                "Get backtest result",
                "GET",
                "/backtests/:backtest_id",
                "Everything a results page needs: config, the cost model (`cost_model`: `bps` = "
                "`fee_bps` + `slippage_bps` of notional, or `fixed_per_unit` = the instrument's "
                "`cost_per_unit` × quantity per round trip), status/progress, metrics, equity and "
                "drawdown curves (at most 2,000 Lightweight Charts points) and entry/exit "
                "markers. In the Collection Runner this request repeats until the backtest has "
                "finished.",
                path_vars={"backtest_id": ("{{backtest_id}}", "Backtest UUID")},
                tests=POLL_BACKTEST,
            ),
            Req(
                "backtests_trades",
                "List trades",
                "GET",
                "/backtests/:backtest_id/trades",
                "The simulated trades, paginated (`limit` up to 500), with `initial_stop`, "
                "`risk_amount`, `r_multiple` and every exit `fill` (partial take-profits "
                "included).",
                path_vars={"backtest_id": ("{{backtest_id}}", "Backtest UUID")},
                query=[("limit", "100", "1–500"), ("offset", "0", "")],
            ),
            Req(
                "backtests_trades_csv",
                "Export trades (CSV)",
                "GET",
                "/backtests/:backtest_id/trades.csv",
                "All trades as `text/csv` (one header row, ISO 8601 UTC times), served as an "
                "attachment `backtest-<id>-trades.csv`.",
                path_vars={"backtest_id": ("{{backtest_id}}", "Backtest UUID")},
            ),
            Req(
                "backtests_audit",
                "Audit backtest",
                "POST",
                "/backtests/:backtest_id/audit",
                "Audits one of your **completed** backtests (409 while it is queued, running or "
                "failed; 404 for anyone else's): `verdict` (`robust`, `moderate`, `high_risk`), "
                "`overfitting_risk_score` (0–100), `statistics` (t-stat, p-value and more), "
                "`fxpro_cost_audit` (the result after realistic FxPro costs of 22 and 40 points), "
                "`apex_benchmark` (side by side with GOLD APEX v5.06), `flags_ar` / `flags_en` "
                "and a summary in Arabic and English. Nothing is stored.",
                path_vars={"backtest_id": ("{{backtest_id}}", "Backtest UUID")},
                expect=[200, 409],
            ),
            Req(
                "backtests_create_2",
                "Queue second backtest (for compare)",
                "POST",
                "/backtests",
                'Same endpoint as **Queue backtest**, with `rsi_reversal` and `"risk_profile": '
                "true` (the rules, fee and account size of your risk profile, snapshotted into "
                "`config.risk_profile`), so **Compare** has two backtests to put side by side.",
                body={
                    "instrument_id": "{{instrument_id}}",
                    "timeframe": "{{timeframe}}",
                    "strategy_key": "rsi_reversal",
                    "start": "{{backtest_start}}",
                    "end": "{{backtest_end}}",
                    "config": {"risk_profile": True},
                },
                expect=[202],
                captures={"backtest_id_2": "id"},
                pre=BACKTEST_DATES,
                cost=5,
            ),
            Req(
                "backtests_list",
                "List my backtests",
                "GET",
                "/backtests",
                "Newest first, with headline metrics once completed.",
                query=[("limit", "20", "1–100"), ("offset", "0", "")],
                optional_query=[
                    (
                        "status",
                        "completed",
                        "queued | running | completed | failed | cancelled",
                    ),
                    ("strategy_key", "{{strategy_key}}", ""),
                    ("instrument_id", "{{instrument_id}}", ""),
                ],
            ),
            Req(
                "backtests_compare",
                "Compare backtests",
                "POST",
                "/backtests/compare",
                "2–6 of your **completed** backtests: metrics side by side and equity normalised "
                "to 100 at the start.",
                body={"ids": ["{{backtest_id}}", "{{backtest_id_2}}"]},
                pre=WAIT_SECOND_BACKTEST,
            ),
            Req(
                "backtests_delete",
                "Cancel / delete backtest",
                "DELETE",
                "/backtests/:backtest_id",
                "Cancels a queued/running backtest (it stops at its next checkpoint); otherwise "
                "deletes it with its trades. The test script also deletes the second backtest.",
                path_vars={"backtest_id": ("{{backtest_id}}", "Backtest UUID")},
                expect=[204],
                tests=BACKTEST_CLEANUP,
            ),
        ],
    ),
    Folder(
        "Workspaces",
        "Saved trading screens shared by the web and mobile apps (`docs/workspaces.md`). JWT "
        "only.\n\n"
        "**Optimistic concurrency:** `version` goes up on every state change. `PUT` must say "
        'which version it edited (body `version` or `If-Match: "7"`); a stale version answers '
        "**409** with `current_version`, no version at all **428**.\n\n"
        "Limits: trader 5 workspaces, other roles 20. Sharing: analysts, experts, admins.",
        [
            Req(
                "ws_list",
                "List workspaces",
                "GET",
                "/me/workspaces",
                "Summaries in tab order. A user without any gets the default workspace created "
                "first, so the list is never empty.",
                tests=WORKSPACE_IDS,
            ),
            Req(
                "ws_create",
                "Create workspace",
                "POST",
                "/me/workspaces",
                "From a full `state`, or from a `template` (`default`, `blank`, `multi_chart`; "
                "`blank` if neither). 409 name exists, 400 over the limit.",
                body={"name": "Scalping {{$timestamp}}", "template": "multi_chart"},
                expect=[201],
                captures={"workspace_id": "id", "workspace_version": "version"},
                variants=[
                    Variant(
                        "201 From a full state",
                        201,
                        body={
                            "name": "BTC split {{$timestamp}}",
                            "state": WORKSPACE_STATE,
                        },
                    ),
                    Variant(
                        "422 Invalid state (paths in loc)",
                        422,
                        body={
                            "name": "Broken",
                            "state": {
                                "layout": {"type": "2x2"},
                                "panels": [{"id": "p1"}],
                                "active_panel": "p9",
                            },
                        },
                    ),
                ],
            ),
            Req(
                "ws_get",
                "Get workspace",
                "GET",
                "/me/workspaces/:workspace_id",
                'The full workspace with `ETag: "<version>"`. Panels carry read-only '
                "`instrument` info and `unavailable` flags.",
                path_vars={"workspace_id": ("{{workspace_id}}", "Workspace UUID")},
                captures={"workspace_version": "version"},
                tests=ETAG_TESTS,
            ),
            Req(
                "ws_replace",
                "Save workspace state",
                "PUT",
                "/me/workspaces/:workspace_id",
                "Replaces the whole `state` (layout, panels, indicators, strategy overlays, "
                "drawings, watchlist). Sends the edited version as `If-Match`; answers the new "
                "workspace with `version + 1`.",
                path_vars={"workspace_id": ("{{workspace_id}}", "Workspace UUID")},
                headers=[("If-Match", '"{{workspace_version}}"', "The version you edited")],
                body={"state": WORKSPACE_STATE},
                captures={"workspace_version": "version"},
                variants=[
                    Variant(
                        "409 Version conflict",
                        409,
                        headers={"If-Match": '"1"'},
                    ),
                    Variant(
                        "428 Version required",
                        428,
                        headers={"If-Match": ""},
                    ),
                ],
            ),
            Req(
                "ws_update",
                "Rename / make default",
                "PATCH",
                "/me/workspaces/:workspace_id",
                "`name` and/or `is_default: true` (the previous default is unset in the same "
                "transaction). Does not change `version`. An optional `version` in the body (or an "
                "`If-Match` header) is checked first: 409 if the workspace changed since.",
                path_vars={"workspace_id": ("{{workspace_id}}", "Workspace UUID")},
                body={"name": "Scalping BTC {{$timestamp}}", "is_default": True},
            ),
            Req(
                "ws_duplicate",
                "Duplicate workspace",
                "POST",
                "/me/workspaces/:workspace_id/duplicate",
                'A copy named `"<name> (copy)"`, not default and not shared.',
                path_vars={"workspace_id": ("{{workspace_id}}", "Workspace UUID")},
                expect=[201],
                captures={"workspace_copy_id": "id"},
            ),
            Req(
                "ws_list_2",
                "List workspaces (refresh ids)",
                "GET",
                "/me/workspaces",
                "Same as **List workspaces**; refreshes `workspace_ids` for the reorder below.",
                tests=WORKSPACE_IDS,
            ),
            Req(
                "ws_reorder",
                "Reorder tabs",
                "PUT",
                "/me/workspaces/order",
                "`ids` must contain **exactly** all of your workspace ids, in the new tab order. "
                "The pre-request script sends the current order reversed.",
                body='{\n    "ids": {{workspace_ids_reversed}}\n}',
                pre=WORKSPACE_REORDER_PRE,
            ),
            Req(
                "ws_share",
                "Share (read-only link)",
                "POST",
                "/me/workspaces/:workspace_id/share",
                "Analysts, experts and admins (403 for traders): returns the `share_slug` of "
                "the read-only link `/workspaces/shared/{slug}`.",
                path_vars={"workspace_id": ("{{workspace_id}}", "Workspace UUID")},
                expect=[200, 403],
                captures={"share_slug": "share_slug"},
                tests=SHARE_TESTS,
            ),
            Req(
                "ws_shared_get",
                "Open shared workspace",
                "GET",
                "/workspaces/shared/:slug",
                "Any logged-in user: a read-only copy with the owner's display name and role, "
                "never ids.",
                path_vars={"slug": ("{{share_slug}}", "share_slug from Share")},
            ),
            Req(
                "ws_shared_import",
                "Import shared workspace",
                "POST",
                "/workspaces/shared/:slug/import",
                "Copies a shared workspace into your own (`name` optional, made unique; your "
                "limit applies).",
                path_vars={"slug": ("{{share_slug}}", "share_slug from Share")},
                body={"name": "Imported {{$timestamp}}"},
                expect=[201],
                captures={"workspace_import_id": "id"},
            ),
            Req(
                "ws_unshare",
                "Stop sharing",
                "DELETE",
                "/me/workspaces/:workspace_id/share",
                "The old link answers 404 afterwards.",
                path_vars={"workspace_id": ("{{workspace_id}}", "Workspace UUID")},
            ),
            Req(
                "ws_delete",
                "Delete workspace",
                "DELETE",
                "/me/workspaces/:workspace_id",
                "Deleting the default makes the first remaining tab the default. The test script "
                "also deletes the duplicate and the imported copy.",
                path_vars={"workspace_id": ("{{workspace_id}}", "Workspace UUID")},
                expect=[204],
                tests=WORKSPACE_CLEANUP,
            ),
        ],
    ),
    Folder(
        "API Keys",
        "Personal API keys (`tk_…`) for bots, notebooks and scripts (`docs/api-keys.md`). "
        "Managed with a JWT only, never with another key.\n\n"
        "| Scope | Grants |\n|---|---|\n"
        "| `market:read` | instruments, candles |\n"
        "| `indicators:read` | indicator catalog + compute |\n"
        "| `strategies:read` | strategy catalog + preview, custom-strategy schema + public list |\n"
        "| `signals:read` | `GET /signals` |\n"
        "| `stream` | WebSocket `/ws/market` |\n"
        "| `backtests:read` | reading your backtests |\n"
        "| `news:read` | news list, article, sentiment; WebSocket `news` topics |\n"
        "| `news:write` | the news ingestion API (**admins only**; the key stops working if its "
        "owner is no longer an admin) |\n"
        "| `triad:write` | `POST /triad/events`, the TRIAD engine's push (**admins only**, same "
        "rule; see the **TRIAD** folder) |\n"
        "| `apex:write` | `POST /apex/events`, the GOLD APEX VPS push (**admins only**, same "
        "rule; see the **GOLD APEX** folder) |\n\n"
        "Active keys per account: trader 2, analyst/expert 5, admin 10. Each key has its own "
        "rate-limit bucket.",
        [
            Req(
                "keys_scopes",
                "List API key scopes",
                "GET",
                "/me/api-keys/scopes",
                "Every scope with its description, `admin_only`, and `grantable` (whether you may "
                "put it on a key: `news:write`, `triad:write` and `apex:write` are for admins only). For "
                "the key "
                "forms of the apps.",
            ),
            Req(
                "keys_create",
                "Create API key",
                "POST",
                "/me/api-keys",
                "The full `key` is in **this response only** (the server stores a SHA-256 hash). "
                "It is saved to the `api_key` environment variable for the requests in "
                "**Using an API key**.",
                body={
                    "name": "Postman bot {{$timestamp}}",
                    "scopes": [
                        "market:read",
                        "indicators:read",
                        "signals:read",
                        "news:read",
                        "stream",
                    ],
                    "expires_in_days": 30,
                    "rate_limit_per_minute": 30,
                },
                expect=[201],
                captures={"api_key_id": "id", "api_key": "key"},
            ),
            Req(
                "keys_list",
                "List my API keys",
                "GET",
                "/me/api-keys",
                "Prefix, name, scopes, limits, `last_used_at` (updated at most once a minute), "
                "`expires_at`, `revoked`. Never the key itself.",
            ),
            Req(
                "keys_update",
                "Update API key",
                "PATCH",
                "/me/api-keys/:key_id",
                "Change `name`, `scopes` or `rate_limit_per_minute` (`null` = back to your tier).",
                path_vars={"key_id": ("{{api_key_id}}", "API key UUID")},
                body={
                    "name": "Postman bot (market only)",
                    "scopes": ["market:read", "signals:read", "news:read", "stream"],
                    "rate_limit_per_minute": None,
                },
            ),
            Folder(
                "Using an API key",
                "Requests sent with `X-API-Key: {{api_key}}` instead of a JWT, as an external "
                "program would. The key needs the endpoint's scope; `/auth/*`, `/users/me`, "
                "`/me/*` and `/admin/*` never accept keys.",
                [
                    Req(
                        "apikey_instruments",
                        "List instruments (API key)",
                        "GET",
                        "/market/instruments",
                        "Needs `market:read`.",
                        auth="apikey",
                        query=[("q", "BTC", "Symbol contains"), ("limit", "5", "")],
                        optional_query=[
                            ("offset", "0", ""),
                            ("market", "crypto", "crypto | forex | stock | index | commodity"),
                            ("source", "binance", "Data source"),
                            ("is_active", "true", ""),
                        ],
                    ),
                    Req(
                        "apikey_candles",
                        "Get candles (API key)",
                        "GET",
                        "/market/instruments/:instrument_id/candles",
                        "Needs `market:read`.",
                        auth="apikey",
                        path_vars={"instrument_id": ("{{instrument_id}}", "Instrument UUID")},
                        query=[("timeframe", "1h", ""), ("limit", "3", "")],
                        optional_query=[
                            ("start", "2026-10-01T00:00:00Z", "ISO 8601, inclusive"),
                            ("end", "2026-10-15T00:00:00Z", "ISO 8601, inclusive"),
                            ("closed_only", "true", "Only bars that have ended"),
                        ],
                    ),
                    Req(
                        "apikey_signals",
                        "List signals (API key)",
                        "GET",
                        "/signals",
                        "Needs `signals:read`. `mine=true` = signals of the key owner's active "
                        "strategies.",
                        auth="apikey",
                        query=[("limit", "5", "")],
                        optional_query=[
                            ("offset", "0", ""),
                            ("instrument_id", "{{instrument_id}}", ""),
                            ("timeframe", "{{timeframe}}", ""),
                            ("strategy_key", "{{strategy_key}}", ""),
                            ("since", "2026-10-01T00:00:00Z", "bar_time >= since"),
                            ("mine", "true", "Only the key owner's active strategies"),
                        ],
                    ),
                    Req(
                        "apikey_news",
                        "List news (API key)",
                        "GET",
                        "/news",
                        "Needs `news:read`.",
                        auth="apikey",
                        query=[("limit", "3", "")],
                        optional_query=[
                            ("offset", "0", ""),
                            ("instrument_id", "{{instrument_id}}", "Only articles tagged with it"),
                            ("sentiment", "positive", "positive | neutral | negative"),
                            ("source", "coindesk_rss", "Source key"),
                            ("language", "en", ""),
                            ("since", "2026-10-01T00:00:00Z", "Published at or after"),
                            ("q", "bitcoin etf", "Full-text search"),
                        ],
                    ),
                    Req(
                        "apikey_forbidden",
                        "Account endpoint with a key (403)",
                        "GET",
                        "/users/me",
                        "Shows the refusal: account, `/me/*` and admin endpoints never accept "
                        "API keys, whatever the scopes.",
                        auth="apikey",
                        expect=[403],
                        variants=[Variant("403 Key lacks the scope", 403, path="/backtests")],
                    ),
                ],
            ),
            Req(
                "keys_usage",
                "API key usage (7 days)",
                "GET",
                "/me/api-keys/:key_id/usage",
                "Allowed requests and 429 rejections per UTC day for the last 7 days, oldest "
                "first.",
                path_vars={"key_id": ("{{api_key_id}}", "API key UUID")},
            ),
            Req(
                "keys_revoke",
                "Revoke API key",
                "DELETE",
                "/me/api-keys/:key_id",
                "Immediate and permanent. Requests with the key answer 401 afterwards, and open "
                "WebSocket connections using it get `auth_revoked` and are closed with 4401.",
                path_vars={"key_id": ("{{api_key_id}}", "API key UUID")},
                expect=[204],
            ),
        ],
    ),
    Folder(
        "News",
        "Market news from the built-in RSS fetcher and from the AI side's ingestion API, with "
        "FinBERT sentiment (`docs/news-posts.md`, `docs/news-ingestion.md`). Reading works with a "
        "login or an API key with `news:read`; new articles are also pushed on the WebSocket "
        "`news` topics.\n\n"
        "The first two requests are the **ingestion API of the AI side**: they need `news:write` "
        "(an admin key, or an admin's own login, used here). The demo article has a fixed "
        "`external_id`, so sending it again is `skipped`, not duplicated.\n\n"
        "> ⚠️ On the production environment the ingestion requests store a real (demo) article "
        "under the source `postman`.",
        [
            Req(
                "news_ingest",
                "Ingest articles (AI side)",
                "POST",
                "/ingest/news",
                "Upsert up to 200 articles, idempotent on `source_key` + `external_id`. An "
                "unknown `source_key` creates an `api` source. Each item is validated on its "
                "own: invalid ones are listed in `errors` by index and the rest is stored; "
                "unknown symbols are reported in `warnings`. HTML is stripped from titles and "
                "summaries. `instruments` (when given) replace the article's tags: `BTC/USDT` "
                "is that pair, `ETH` every pair with that base.\n\n"
                "Answer: `inserted`, `updated` (a field changed), `skipped` (identical).",
                auth="admin",
                body={"articles": [ARTICLE]},
                variants=[
                    Variant(
                        "200 Per-item errors and warnings",
                        200,
                        body={
                            "articles": [
                                {
                                    **ARTICLE,
                                    "external_id": "postman-demo-2",
                                    "instruments": [{"symbol": "DOGE/XYZ"}],
                                },
                                {
                                    **ARTICLE,
                                    "external_id": "postman-bad",
                                    "url": "ftp://x",
                                },
                            ]
                        },
                    ),
                    Variant(
                        "403 Missing news:write",
                        403,
                        auth="user",
                    ),
                ],
            ),
            Req(
                "news_ingest_sentiment",
                "Push sentiment (AI side)",
                "POST",
                "/ingest/news/sentiment",
                "Set the FinBERT sentiment of up to 500 existing articles, by `article_id` or by "
                "`source_key` + `external_id`; the last write wins. `score`: −1 (very negative) "
                "… +1 (very positive). Unknown articles are listed in `errors`.",
                auth="admin",
                body={
                    "items": [
                        {
                            "source_key": "postman",
                            "external_id": "postman-demo-1",
                            "label": "positive",
                            "score": 0.82,
                            "model": "finbert-ft-v1",
                        },
                        {
                            "article_id": "00000000-0000-0000-0000-000000000000",
                            "label": "neutral",
                            "score": 0.0,
                            "model": "finbert-ft-v1",
                        },
                    ]
                },
            ),
            Req(
                "news_list",
                "List news",
                "GET",
                "/news",
                "Newest first. `q` is a full-text search in title + summary (whole words, no "
                'stemming; `"exact phrase"`, `or` and `-word` work as in web searches). '
                "`summary` is plain text; `sentiment` is `null` until the AI side scores the "
                "article; `instruments` are the tags, most relevant first. The first article is "
                "stored as `article_id`.",
                query=[("limit", "10", "1–100 (default 30)"), ("offset", "0", "")],
                optional_query=[
                    (
                        "instrument_id",
                        "{{instrument_id}}",
                        "Only articles tagged with it",
                    ),
                    ("sentiment", "positive", "positive | neutral | negative"),
                    ("source", "coindesk_rss", "Source key"),
                    ("language", "en", ""),
                    ("since", "2026-10-01T00:00:00Z", "Published at or after"),
                    ("q", "bitcoin etf", "Full-text search"),
                ],
                captures={"article_id": "items.0.id"},
            ),
            Req(
                "news_get",
                "Get article",
                "GET",
                "/news/:article_id",
                "One article, same shape as in the list.",
                path_vars={"article_id": ("{{article_id}}", "Article UUID")},
                variants=[
                    Variant(
                        "404 Article not found",
                        404,
                        path_vars={"article_id": "00000000-0000-0000-0000-000000000000"},
                    )
                ],
            ),
            Req(
                "news_comment_create",
                "Comment on article",
                "POST",
                "/news/:article_id/comments",
                "A logged-in reader comments on an article (`docs/news-comments.md`). JWT only: "
                "API keys get 403. `body`: 1–2000 characters, trimmed. The article's "
                "`comments_count` (in the list and the detail) goes up at once. At most "
                "`COMMENTS_PER_HOUR` comments per user per hour (shared with post comments), "
                "else 429 with `Retry-After`. Stored as `news_comment_id`.\n\n"
                "A comment: `id`, `article_id`, `parent_id`, `author {id, display_name, role}`, "
                "`body`, `status` (`published`, `hidden`), `created_at`, `edited_at`, and for "
                "the reader `is_own`, `can_edit`, `can_delete`. 503 `not_configured` when "
                "`NEWS_COMMENTS_ENABLED=false`.",
                path_vars={"article_id": ("{{article_id}}", "Article UUID")},
                body={"body": "Good summary. Does the ETF news change the weekly outlook?"},
                expect=[201],
                captures={"news_comment_id": "id"},
                variants=[
                    Variant("422 Empty comment", 422, body={"body": "   "}),
                    Variant(
                        "404 Article not found",
                        404,
                        path_vars={"article_id": "00000000-0000-0000-0000-000000000000"},
                    ),
                ],
            ),
            Req(
                "news_comment_reply",
                "Reply to comment",
                "POST",
                "/news/:article_id/comments",
                "The same request with `parent_id`: a reply. Two levels only: a reply to a reply "
                "is stored under the top-level comment (`parent_id` is always a top-level "
                "comment). Stored as `news_reply_id`.",
                path_vars={"article_id": ("{{article_id}}", "Article UUID")},
                body={
                    "body": "Not by itself: the Fed minutes on Wednesday matter more.",
                    "parent_id": "{{news_comment_id}}",
                },
                expect=[201],
                captures={"news_reply_id": "id"},
                pre=SKIP_NO_NEWS_COMMENT,
            ),
            Req(
                "news_comments_list",
                "List article comments",
                "GET",
                "/news/:article_id/comments",
                "Newest first, top-level comments and replies together (a reply has "
                "`parent_id`). Deleted comments are left out; a hidden one is shown only to its "
                "author and to admins. Paginated: `items`, `total`, `limit`, `offset`.",
                path_vars={"article_id": ("{{article_id}}", "Article UUID")},
                query=[("limit", "30", "1–100"), ("offset", "0", "")],
            ),
            Req(
                "news_comment_replies",
                "List replies of a comment",
                "GET",
                "/news/:article_id/comments",
                "With `parent_id`: only the replies of that comment, **oldest first** (for a "
                "thread view).",
                path_vars={"article_id": ("{{article_id}}", "Article UUID")},
                query=[
                    ("parent_id", "{{news_comment_id}}", "A top-level comment"),
                    ("limit", "30", "1–100"),
                    ("offset", "0", ""),
                ],
                pre=SKIP_NO_NEWS_COMMENT,
            ),
            Req(
                "news_comment_update",
                "Edit comment",
                "PATCH",
                "/news/comments/:comment_id",
                "Only the author edits a published comment (404 for anyone else's); "
                "`edited_at` is set.",
                path_vars={"comment_id": NEWS_COMMENT_ID},
                body={
                    "body": "Good summary. Does the ETF news change the weekly outlook? (edited)"
                },
                pre=SKIP_NO_NEWS_COMMENT,
                variants=[
                    Variant(
                        "404 Comment not found",
                        404,
                        path_vars={"comment_id": "00000000-0000-0000-0000-000000000000"},
                    )
                ],
            ),
            Req(
                "news_comment_delete",
                "Delete comment",
                "DELETE",
                "/news/comments/:comment_id",
                "The author or an admin. A soft delete: the body is emptied, the comment leaves "
                "every list and `comments_count`, its replies stay. Here: the reply made "
                "above (the comment itself stays for **Admin → News & Moderation → Moderate "
                "news comment**).",
                path_vars={"comment_id": ("{{news_reply_id}}", "From Reply to comment")},
                expect=[204],
                pre=SKIP_NO_NEWS_REPLY,
                variants=[Variant("404 Already deleted", 404)],
            ),
            Req(
                "news_sentiment",
                "News sentiment",
                "GET",
                "/news/sentiment",
                "Aggregate for the dashboard over `1h`, `24h` (default) or `7d`: per instrument "
                "the articles published in the window, counts per label and the mean score of "
                "the scored ones (`weighted_score`: weighted by tag relevance); `overall` covers "
                "every article of the window.",
                query=[("window", "7d", "1h | 24h | 7d")],
                optional_query=[("instrument_id", "{{instrument_id}}", "One instrument only")],
                variants=[Variant("422 Unknown window", 422, query={"window": "30d"})],
            ),
            Req(
                "news_classify",
                "Classify headline sentiment (FinBERT)",
                "POST",
                "/news/sentiment/classify",
                "Type a headline and get its sentiment **for gold**: `positive`, `negative` or "
                "`neutral`, with the probability of each class and `score` = P(positive) - "
                "P(negative). The model is the frozen F2 FinBERT (`finbert-gold-v1`, macro-F1 0.891 "
                "on the held-out test split; docs/news-nlp.md). Send one headline in `text` or up "
                "to 32 in `texts`. Nothing is stored. The probabilities are overconfident, so the "
                "product shows the label only. 503 while `NEWS_NLP_ENABLED=false` or the model is "
                "not loaded. Login or an API key with `news:read`.",
                body={"text": "Gold rises as dollar weakens after soft US jobs data"},
                cost=5,
                variants=[
                    Variant("422 Both text and texts", 422, body={"text": "a", "texts": ["b"]}),
                ],
            ),
            Req(
                "news_sources",
                "List news sources",
                "GET",
                "/news/sources",
                "RSS feeds and API sources with their state (`is_active`, "
                "`fetch_interval_minutes`, `last_fetched_at`, `last_error`) and stored article "
                "count. Admins change them in **Admin → News & Moderation**. The first source is "
                "stored as `news_source_id`. JWT only.",
                captures={"news_source_id": "0.id"},
            ),
        ],
    ),
    Folder(
        "Community",
        "Posts, comments, likes, follows, public profiles and reports (`docs/news-posts.md`). JWT "
        "only.\n\n"
        "- The roles in `POST_ROLES` publish posts (default: traders, analysts, experts and "
        "admins; any other role gets 403, and the runner skips to **Follow user**); everyone "
        "can read, comment and like.\n"
        "- `visibility`: `public`, `followers`, or `subscribers` (experts only): readers without "
        "the expert's `premium_posts` perk get a teaser (`locked: true`, the first 200 "
        "characters, no attachments, comments hidden and closed).\n"
        "- Bodies are **Markdown stored as written**: render them with raw HTML disabled. Raw "
        "HTML and `javascript:` links are refused (422).\n"
        "- Comments have two levels: a reply to a reply is stored under the top-level "
        "comment.\n"
        "- Followers get `new_post`, authors `comment_reply` and a batched `post_liked` "
        "notification; nobody is notified about their own actions.\n\n"
        "Daily limits: 10 posts per 24 h, 60 comments per hour, 20 reports per day (429 with "
        "`Retry-After`).",
        [
            Req(
                "posts_feed",
                "Feed",
                "GET",
                "/posts",
                "Newest first. `scope=following`: only authors you follow. Followers-only posts "
                "appear for the author's followers; your own hidden posts appear with "
                '`status: "hidden"`. `attachments` are resolved (`available: false` once the '
                "target is gone or private). No e-mail addresses are ever returned.\n\n"
                "Stores another user's post as `other_post_id` and an analyst or expert as "
                "`author_user_id` for the requests below.",
                query=[
                    ("scope", "all", "all | following"),
                    ("limit", "20", "1–50"),
                    ("offset", "0", ""),
                ],
                optional_query=[
                    ("instrument_id", "{{instrument_id}}", ""),
                    ("author_id", "{{author_user_id}}", ""),
                    ("direction", "bullish", "bullish | bearish | neutral"),
                ],
                tests=FEED_TESTS,
            ),
            Req(
                "posts_create",
                "Create post",
                "POST",
                "/posts",
                "The roles in `POST_ROLES` (default: traders, analysts, experts and admins; 403 "
                "otherwise). `title` one line (≤ 140), `body` Markdown "
                "(≤ 20,000), optional `instrument_id` / `timeframe` / `direction`, up to 5 "
                "`attachments` (`backtest` and `custom_strategy` of your own or a public "
                "strategy, a shared workspace, any `signal`), `visibility` `public` or "
                "`followers`. Your followers get a `new_post` notification.",
                body={
                    "title": "BTC: range break or fake-out?",
                    "body": "## Plan\n\nWatching **64k** as resistance. A 1h close above it "
                    "targets 66k; below 61.5k the idea is invalid.\n\n- Entry: retest of 64k\n"
                    "- Stop: 62.8k",
                    "instrument_id": "{{instrument_id}}",
                    "timeframe": "1h",
                    "direction": "bullish",
                    "attachments": [],
                    "visibility": "public",
                },
                expect=[201, 403],
                captures={"post_id": "id"},
                tests=CREATE_POST_TESTS,
                cost=2,
                variants=[
                    Variant(
                        "422 Raw HTML and bad attachment",
                        422,
                        body={
                            "title": "Hello",
                            "body": "<script>alert(1)</script> [click](javascript:alert(1))",
                            "attachments": [
                                {
                                    "type": "backtest",
                                    "id": "00000000-0000-0000-0000-000000000000",
                                }
                            ],
                        },
                    )
                ],
            ),
            Req(
                "posts_get",
                "Get post",
                "GET",
                "/posts/:post_id",
                "404 when you may not see it (deleted, hidden, followers-only). `can_edit` tells "
                "the UI whether **Update post** is allowed.",
                path_vars={"post_id": ("{{post_id}}", "Post UUID")},
            ),
            Req(
                "posts_update",
                "Update post",
                "PATCH",
                "/posts/:post_id",
                "Any subset of the create fields. The author within **24 hours** of publishing, "
                "admins at any time (403 otherwise); `edited_at` is set.",
                path_vars={"post_id": ("{{post_id}}", "Post UUID")},
                body={"direction": "neutral", "visibility": "followers"},
            ),
            Req(
                "posts_like",
                "Like post",
                "POST",
                "/posts/:post_id/like",
                "Idempotent. The author gets one batched `post_liked` notification per post and "
                'day ("N people liked your post"). 409 on a post that is not published.',
                path_vars={"post_id": ("{{post_id}}", "Post UUID")},
            ),
            Req(
                "comments_create",
                "Add comment",
                "POST",
                "/posts/:post_id/comments",
                "1–2,000 characters, same Markdown rules as posts. The post's author is notified "
                "(`comment_reply`). 409 on a post that is not published.",
                path_vars={"post_id": ("{{post_id}}", "Post UUID")},
                body={"body": "What about ETH? Same structure on the 4h."},
                expect=[201],
                captures={"comment_id": "id"},
                cost=2,
            ),
            Req(
                "comments_reply",
                "Reply to comment",
                "POST",
                "/posts/:post_id/comments",
                "With `parent_id`: a reply. A reply to a reply is stored under the top-level "
                "comment, and the author of the comment you answered is notified.",
                path_vars={"post_id": ("{{post_id}}", "Post UUID")},
                body={
                    "body": "Similar, but weaker: waiting for 2.6k.",
                    "parent_id": "{{comment_id}}",
                },
                expect=[201],
                captures={"reply_id": "id"},
                cost=2,
            ),
            Req(
                "comments_list",
                "List comments",
                "GET",
                "/posts/:post_id/comments",
                "Top-level comments **oldest first**, each with its first 20 replies inline "
                "(`replies_count`, `more_replies`). With `parent_id`: all replies of one "
                "top-level comment, paginated. Deleted comments keep a placeholder (`author` and "
                "`body` null); hidden ones show `body: null` to everyone but their author.",
                path_vars={"post_id": ("{{post_id}}", "Post UUID")},
                query=PAGE_QUERY,
                optional_query=[("parent_id", "{{comment_id}}", "Replies of this comment")],
            ),
            Req(
                "comments_update",
                "Update comment",
                "PATCH",
                "/comments/:comment_id",
                "The author, at any time while it is published; `edited_at` is set.",
                path_vars={"comment_id": ("{{reply_id}}", "Comment UUID")},
                body={"body": "Similar, but weaker: waiting for a close above 2.6k."},
            ),
            Req(
                "comments_delete",
                "Delete comment",
                "DELETE",
                "/comments/:comment_id",
                "The author or an admin. Soft delete: the thread keeps a placeholder.",
                path_vars={"comment_id": ("{{reply_id}}", "Comment UUID")},
                expect=[204],
            ),
            Req(
                "posts_unlike",
                "Unlike post",
                "DELETE",
                "/posts/:post_id/like",
                "Idempotent.",
                path_vars={"post_id": ("{{post_id}}", "Post UUID")},
            ),
            Req(
                "posts_delete",
                "Delete post",
                "DELETE",
                "/posts/:post_id",
                "The author or an admin. Soft delete: 404 for everyone afterwards (admins still "
                'get it by id with `status: "deleted"`). Does not refill the daily limit.',
                path_vars={"post_id": ("{{post_id}}", "Post UUID")},
                expect=[204],
            ),
            Req(
                "users_follow",
                "Follow user",
                "POST",
                "/users/:user_id/follow",
                "Idempotent. Only analysts and experts can be followed: 400 for yourself or "
                "another role, 404 for an unknown user. Their new posts then appear with "
                "`scope=following` and notify you (`new_post`).",
                path_vars={"user_id": ("{{author_user_id}}", "User UUID (analyst or expert)")},
                pre=SKIP_NO_AUTHOR,
            ),
            Req(
                "users_profile",
                "Public profile",
                "GET",
                "/users/:user_id/profile",
                "Display name, role, counters, `followable` / `is_following`, up to 5 recent "
                "posts you may see and the user's public strategies. No e-mail. 404 for unknown "
                "or deactivated users.",
                path_vars={"user_id": ("{{author_user_id}}", "User UUID")},
                pre=SKIP_NO_AUTHOR,
            ),
            Req(
                "me_following",
                "Who I follow",
                "GET",
                "/me/following",
                "Newest first: `{user: {id, display_name, role}, since}`.",
                query=PAGE_QUERY,
            ),
            Req(
                "me_followers",
                "My followers",
                "GET",
                "/me/followers",
                "The people following you, newest first.",
                query=PAGE_QUERY,
            ),
            Req(
                "users_unfollow",
                "Unfollow user",
                "DELETE",
                "/users/:user_id/follow",
                "Idempotent.",
                path_vars={"user_id": ("{{author_user_id}}", "User UUID")},
                pre=SKIP_NO_AUTHOR,
            ),
            Req(
                "reports_create",
                "Report post",
                "POST",
                "/reports",
                "Report a post, comment or chat message (`target_type` `post` | `comment` | "
                "`message`) to the moderators. "
                "201 for a new report, 200 with the existing one if you already reported it. "
                "400 for your own content, 404 for content you cannot see. Stored as "
                "`report_id` for **Admin → News & Moderation**.",
                body={
                    "target_type": "post",
                    "target_id": "{{other_post_id}}",
                    "reason": "Promises guaranteed profits (pump and dump).",
                },
                expect=[201, 200],
                captures={"report_id": "id"},
                pre=SKIP_NO_OTHER_POST,
                cost=2,
            ),
        ],
    ),
    Folder(
        "Price Alerts",
        "Alerts on a price, checked on every **closed 1m candle** about 10 s after the minute "
        "(`docs/price-alerts.md`). A fired alert is a `price_alert` notification (in-app, push, "
        "Telegram by default) and a `price_alert` WebSocket message. JWT only.\n\n"
        "| `condition` | `value` | fires when |\n|---|---|---|\n"
        "| `above` | price | the bar's high ≥ value |\n"
        "| `below` | price | the bar's low ≤ value |\n"
        "| `crosses_above` | price | previous close < value ≤ close |\n"
        "| `crosses_below` | price | previous close > value ≥ close |\n"
        "| `change_pct` | percent (0–100] + `window_minutes` | \\|close / close `window_minutes` ago − 1\\| ≥ value % |\n\n"
        "`repeat`: `once` (then switched off) or `every` (after `cooldown_minutes`, default 60). "
        "Active alerts: trader 20, analyst / expert / admin 100.",
        [
            Req(
                "alerts_create",
                "Create price alert",
                "POST",
                "/me/price-alerts",
                "201 with `current_price` (close of the latest 1m candle) and "
                "`would_trigger_now` (an above/below alert the latest price already meets: it "
                "is created anyway and fires on the next closed minute). 400 over your limit, "
                "404 for an unknown instrument. `expires_at` (optional, future) switches it "
                "off.",
                body={
                    "instrument_id": "{{instrument_id}}",
                    "condition": "crosses_above",
                    "value": 70000,
                    "repeat": "every",
                    "cooldown_minutes": 120,
                    "note": "breakout above 70k",
                    "expires_at": "2027-12-31T00:00:00Z",
                },
                expect=[201],
                captures={"price_alert_id": "id"},
                variants=[
                    Variant(
                        "422 Invalid combination",
                        422,
                        body={
                            "instrument_id": "{{instrument_id}}",
                            "condition": "change_pct",
                            "value": 2.5,
                            "repeat": "once",
                            "cooldown_minutes": 30,
                        },
                    )
                ],
            ),
            Req(
                "alerts_list",
                "List price alerts",
                "GET",
                "/me/price-alerts",
                "Newest first, with `trigger_count` and `last_triggered_at`.",
                query=[("limit", "50", "1–100"), ("offset", "0", "")],
                optional_query=[
                    ("instrument_id", "{{instrument_id}}", ""),
                    ("is_active", "true", ""),
                ],
            ),
            Req(
                "alerts_update",
                "Update price alert",
                "PATCH",
                "/me/price-alerts/:alert_id",
                'Any field; the combination is checked again as a whole. `{"is_active": '
                "false}` pauses an alert (it no longer counts against the limit); switching to "
                "`change_pct` needs `window_minutes`.",
                path_vars={"alert_id": ("{{price_alert_id}}", "Price alert UUID")},
                body={
                    "condition": "change_pct",
                    "value": 2.5,
                    "window_minutes": 15,
                    "note": "volatility",
                },
                variants=[
                    Variant(
                        "404 Price alert not found",
                        404,
                        path_vars={"alert_id": "00000000-0000-0000-0000-000000000000"},
                    )
                ],
            ),
            Req(
                "alerts_history",
                "Price alert history",
                "GET",
                "/me/price-alerts/history",
                "The last triggers with the price that met the condition and the bar, newest "
                "first (from your notifications: kept 90 days after reading, 180 unread).",
                query=[("limit", "50", "1–100"), ("offset", "0", "")],
                optional_query=[("alert_id", "{{price_alert_id}}", "One alert only")],
            ),
            Req(
                "alerts_delete",
                "Delete price alert",
                "DELETE",
                "/me/price-alerts/:alert_id",
                "404 if it is not yours.",
                path_vars={"alert_id": ("{{price_alert_id}}", "Price alert UUID")},
                expect=[204],
            ),
        ],
    ),
    Folder(
        "Paper Trading",
        "A simulated account in **virtual USD** (`docs/paper-trading.md`): market, limit and "
        "stop orders, stop loss and take profit, positions and a portfolio summary. **No broker "
        "and no real money**: fills use the platform's own 1m candles. JWT only.\n\n"
        "* The account is created on first use with 10,000 USD and leverage 100.\n"
        "* A **market order** fills at once at the latest 1m close, which must be at most 15 "
        "minutes old (else 409 `market_closed`: on a closed market the runner skips the "
        "position requests).\n"
        "* **Limit / stop orders** wait; the engine (every minute) fills them on closed 1m bars "
        "and closes positions at their stop loss or take profit (the stop loss wins when one bar "
        "reaches both). Each fill, rejection and SL/TP close is a `paper_trade` notification.\n"
        "* P/L = (exit − entry) × lots × contract size (sell: opposite sign); margin = entry × "
        "lots × contract size / leverage; only instruments quoted in USD, USDT or USDC.\n"
        "* Prices of the stop loss, take profit and limit order are set from the market fill "
        "(±5 %, −10 %) by the requests' pre-request scripts.\n\n"
        "> The folder ends with **Reset account**: every order and position of the user is "
        "deleted.",
        [
            Req(
                "paper_account",
                "Get portfolio",
                "GET",
                "/me/paper/account",
                "The summary, all in `currency` (USD): `initial_balance`, `balance` (cash: "
                "initial balance + realized P/L), `equity` (balance + open P/L), "
                "`unrealized_pnl`, `realized_pnl`, `margin_used`, `free_margin`, "
                "`margin_level_pct` (`null` with nothing open), `leverage`, `return_pct`, "
                "`today_pnl` and `today_pnl_pct` (closed today UTC + open P/L), "
                "`open_positions`, `pending_orders`, `created_at`, `reset_at`.",
            ),
            Req(
                "paper_leverage",
                "Change leverage",
                "PATCH",
                "/me/paper/account",
                "1..`PAPER_MAX_LEVERAGE` (500); applies to new positions. Answers the summary.",
                body={"leverage": 100},
                variants=[
                    Variant("422 Leverage too high", 422, body={"leverage": 900}),
                ],
            ),
            Req(
                "paper_order_market",
                "Place market order",
                "POST",
                "/me/paper/orders",
                "`{instrument_id, side: buy|sell, type: market|limit|stop, lots, price?, "
                "stop_loss?, take_profit?}`. A market order answers 201 with the filled order: "
                "`status: filled`, `fill_price`, and `position_id` (the new position). "
                "`lots`: the instrument's min / step / max (default 0.01 / 0.01 / 100). Stores "
                "`paper_position_id` and `paper_fill_price`.\n\n" + PAPER_ERRORS,
                body={
                    "instrument_id": "{{instrument_id}}",
                    "side": "buy",
                    "type": "market",
                    "lots": 0.01,
                },
                expect=[201, 409],
                captures={"paper_position_id": "position_id", "paper_fill_price": "fill_price"},
                variants=[
                    Variant(
                        "422 Lots above the maximum",
                        422,
                        body={
                            "instrument_id": "{{instrument_id}}",
                            "side": "buy",
                            "type": "market",
                            "lots": 1000,
                        },
                    ),
                    Variant(
                        "422 Market order with a price",
                        422,
                        body={
                            "instrument_id": "{{instrument_id}}",
                            "side": "buy",
                            "type": "market",
                            "lots": 0.01,
                            "price": 100,
                        },
                    ),
                ],
            ),
            Req(
                "paper_order_limit",
                "Place limit order",
                "POST",
                "/me/paper/orders",
                "A limit or stop order is `pending` until the engine fills it on a closed 1m bar "
                "at the order price (or the bar's open on a gap). A limit buy must be below the "
                "price, a stop buy above (the opposite for sells), else 422 `invalid_price` "
                "with `current_price`. Here: a buy limit 10 % below the market fill, stored as "
                "`paper_order_id`.",
                body={
                    "instrument_id": "{{instrument_id}}",
                    "side": "buy",
                    "type": "limit",
                    "lots": 0.01,
                    "price": "{{paper_limit_price}}",
                },
                expect=[201],
                captures={"paper_order_id": "id"},
                pre=PAPER_PRICES,
                variants=[
                    Variant(
                        "422 Limit buy above the price",
                        422,
                        body={
                            "instrument_id": "{{instrument_id}}",
                            "side": "buy",
                            "type": "limit",
                            "lots": 0.01,
                            "price": "{{paper_bad_price}}",
                        },
                    ),
                ],
            ),
            Req(
                "paper_orders",
                "List orders",
                "GET",
                "/me/paper/orders",
                "Newest first; `status` filters (`pending`, `filled`, `cancelled`, `rejected`; "
                "`reject_reason` tells why). Paginated.",
                query=[
                    ("status", "pending", "pending | filled | cancelled | rejected"),
                    ("limit", "30", "1–100"),
                    ("offset", "0", ""),
                ],
            ),
            Req(
                "paper_order_cancel",
                "Cancel order",
                "DELETE",
                "/me/paper/orders/:order_id",
                "Cancels a pending order and answers it (`status: cancelled`).",
                path_vars={"order_id": ("{{paper_order_id}}", "From Place limit order")},
                pre=SKIP_NO_PAPER_ORDER,
                variants=[Variant("409 Not pending", 409)],
            ),
            Req(
                "paper_positions",
                "List open positions",
                "GET",
                "/me/paper/positions",
                "Open positions (the default) with `current_price` (latest 1m close) and "
                "`unrealized_pnl`, plus `contract_size`, `margin` and `cost` (round trip, taken "
                "at close). Paginated.",
                query=[
                    ("status", "open", "open | closed"),
                    ("limit", "30", "1–100"),
                    ("offset", "0", ""),
                ],
            ),
            Req(
                "paper_position_update",
                "Set stop loss / take profit",
                "PATCH",
                "/me/paper/positions/:position_id",
                "Moves (or removes with `null`) the stop loss and take profit of an open "
                "position. For a buy the stop loss must be below the price and the take profit "
                "above (the opposite for a sell), else 422 `invalid_stop_loss` / "
                "`invalid_take_profit`. Here: −5 % / +5 % of the fill.",
                path_vars={"position_id": ("{{paper_position_id}}", "From Place market order")},
                body={"stop_loss": "{{paper_stop_loss}}", "take_profit": "{{paper_take_profit}}"},
                pre=PAPER_PRICES + "\n" + SKIP_NO_PAPER_POSITION,
                variants=[
                    Variant(
                        "422 Stop loss above the price",
                        422,
                        body={"stop_loss": "{{paper_bad_price}}", "take_profit": None},
                    ),
                ],
            ),
            Req(
                "paper_position_close",
                "Close position",
                "POST",
                "/me/paper/positions/:position_id/close",
                "Closes at the latest 1m close: `status: closed`, `close_price`, "
                "`close_reason: manual` and `pnl` (realized, net of cost). 409 `market_closed` "
                "without a live price.",
                path_vars={"position_id": ("{{paper_position_id}}", "From Place market order")},
                pre=SKIP_NO_PAPER_POSITION,
                variants=[Variant("409 Already closed", 409)],
            ),
            Req(
                "paper_history",
                "List closed positions",
                "GET",
                "/me/paper/positions",
                "The history (`status=closed`), newest first, with `close_reason` (`manual`, "
                "`stop_loss`, `take_profit`, `reset`) and `pnl`.",
                query=[
                    ("status", "closed", "open | closed"),
                    ("limit", "30", "1–100"),
                    ("offset", "0", ""),
                ],
            ),
            Req(
                "paper_reset",
                "Reset account",
                "POST",
                "/me/paper/account/reset",
                "Deletes every order and position and starts again, with `initial_balance` "
                "(100–10,000,000; default 10,000) or without a body. Answers the summary "
                "(`reset_at` set).",
                body={"initial_balance": 10000},
                variants=[
                    Variant("422 Balance too small", 422, body={"initial_balance": 50}),
                ],
            ),
        ],
    ),
    Folder(
        "Coach Simulator",
        "A training mode (`docs/coach-simulator.md`): a historical gold market (the NFP day of "
        "August 2024, the 2020 crash, the 2022 rate crisis, ...) replayed **bar by bar** on a "
        "virtual account, then a **score out of 100** computed by rules and an **AI coaching "
        "report in Arabic**. No real money, no broker, nothing about today's market. JWT only.\n\n"
        "* Off unless `SIM_COACH_ENABLED=true` (503 `not_configured`); a scenario is "
        "`available` only once its bars are imported on the server (else 409 `not_available`). "
        "In both cases the runner skips the rest of the folder.\n"
        "* Each session starts with 10,000 USD, leverage 1:100, 1 lot = 100 oz. The server owns "
        "the cursor: bars are never sent past it, and an event's `actual` stays hidden until "
        "its release.\n"
        "* Pending orders and SL/TP run on every revealed 1m bar; the cost per lot is the "
        "larger of 30 USD and the bar's spread × 100 oz, doubled within 5 minutes of a "
        "high-impact USD release.\n"
        "* At most `SIM_MAX_ACTIVE_SESSIONS` (3) active sessions per user (409 "
        "`too_many_sessions`); finish or abandon one first.\n"
        "* Order prices are set from the session's last close (`sim_last_price`) by the "
        "requests' pre-request scripts.\n\n" + SIM_ERRORS,
        [
            Req(
                "sim_scenarios",
                "List scenarios",
                "GET",
                "/me/sim/scenarios",
                "Every scenario with its Arabic and English title and briefing (the market at "
                "the start only), `difficulty`, `skills_ar`, `start` / `end` / `history_start`, "
                "the account (`initial_balance`, `leverage`, `contract_size`, `cost_per_lot`, "
                "lots `min_lot` / `lot_step` / `max_lot`), `available` and `coverage_pct` "
                "(share of the window's bars imported).",
                expect=[200, 503],
            ),
            Req(
                "sim_start",
                "Start session",
                "POST",
                "/me/sim/sessions",
                "`{scenario_key, step}`: `step` is the bar revealed by each advance (`1m`, `5m`, "
                "`15m`, `1h`; default `5m`). A fresh account, the cursor at the scenario's "
                "start. Answers the session: `scenario`, `status` (`active`, `finished`, "
                "`abandoned`), `cursor`, `progress_pct`, `account` (`balance`, `equity`, "
                "`open_pnl`, `margin_used`, `free_margin`, `margin_level_pct`, `return_pct`, "
                "`max_drawdown_pct`, `last_price`, `last_time`), `positions`, pending `orders`, "
                "`trades`, the last 50 `log` entries, the high-impact USD `events` with "
                "`next_event`, `equity_curve`, `score` and `report` (null until finished). "
                "Stores `sim_session_id` and `sim_last_price`.",
                body={"scenario_key": "gold-nfp-2024-08", "step": "5m"},
                expect=[201, 409, 503],
                captures={"sim_session_id": "id", "sim_last_price": "account.last_price"},
                tests=SIM_START_TESTS,
                variants=[
                    Variant(
                        "404 Unknown scenario",
                        404,
                        body={"scenario_key": "gold-moon-2030", "step": "5m"},
                    ),
                    Variant(
                        "422 Unknown step",
                        422,
                        body={"scenario_key": "gold-nfp-2024-08", "step": "1d"},
                    ),
                ],
            ),
            Req(
                "sim_session_get",
                "Get session",
                "GET",
                "/me/sim/sessions/:session_id",
                "The session as Start session answers it. Only its owner sees it (404).",
                path_vars={"session_id": ("{{sim_session_id}}", "From Start session")},
                pre=SKIP_NO_SIM,
                variants=[
                    Variant(
                        "404 Not found",
                        404,
                        path_vars={"session_id": "00000000-0000-0000-0000-000000000000"},
                    ),
                ],
            ),
            Req(
                "sim_bars",
                "Get bars",
                "GET",
                "/me/sim/sessions/:session_id/bars",
                "Every bar from the scenario's history start up to the cursor, **never after "
                "it**: `[{ts, open, high, low, close}]`. `timeframe`: 1m, 5m, 15m, 1h, 4h.",
                path_vars={"session_id": ("{{sim_session_id}}", "From Start session")},
                query=[("timeframe", "5m", "1m | 5m | 15m | 1h | 4h")],
                pre=SKIP_NO_SIM,
            ),
            Req(
                "sim_order_market",
                "Place market order",
                "POST",
                "/me/sim/sessions/:session_id/orders",
                "`{side: buy|sell, type: market|limit|stop, lots, price?, stop_loss?, "
                "take_profit?, note?, tags?}`. A market order fills at the last revealed close "
                "and answers the session with the new position. `note` (≤ 280) and `tags` "
                "(`trend`, `level`, `news`, `pattern`, `gut`) are the reason, kept in the "
                "decision log. Here: a buy with a stop 8 USD below and a target 15 USD above. "
                "Stores `sim_position_id`.",
                path_vars={"session_id": ("{{sim_session_id}}", "From Start session")},
                body={
                    "side": "buy",
                    "type": "market",
                    "lots": 0.1,
                    "stop_loss": "{{sim_stop_loss}}",
                    "take_profit": "{{sim_take_profit}}",
                    "note": "Uptrend into the London open, stop under the Asian low",
                    "tags": ["trend", "level"],
                },
                captures={"sim_position_id": "positions.0.id"},
                pre=SIM_PRICES,
                variants=[
                    Variant(
                        "422 Lots not a multiple of the step",
                        422,
                        body={"side": "buy", "type": "market", "lots": 0.015},
                    ),
                    Variant(
                        "422 Stop loss above the price",
                        422,
                        body={
                            "side": "buy",
                            "type": "market",
                            "lots": 0.1,
                            "stop_loss": "{{sim_bad_price}}",
                        },
                    ),
                ],
            ),
            Req(
                "sim_order_limit",
                "Place limit order",
                "POST",
                "/me/sim/sessions/:session_id/orders",
                "A limit or stop order waits in `orders` until a revealed 1m bar reaches its "
                "price (a gap fills at the open). A limit buy must be below the price, a stop "
                "buy above (the opposite for sells). Here: a buy limit 20 USD below, stored as "
                "`sim_order_id`.",
                path_vars={"session_id": ("{{sim_session_id}}", "From Start session")},
                body={"side": "buy", "type": "limit", "lots": 0.1, "price": "{{sim_limit_price}}"},
                captures={"sim_order_id": "orders.0.id"},
                pre=SIM_PRICES,
            ),
            Req(
                "sim_order_cancel",
                "Cancel order",
                "DELETE",
                "/me/sim/sessions/:session_id/orders/:order_id",
                "Cancels a pending order and answers the session.",
                path_vars={
                    "session_id": ("{{sim_session_id}}", "From Start session"),
                    "order_id": ("{{sim_order_id}}", "From Place limit order"),
                },
                pre=SKIP_NO_SIM_ORDER,
                variants=[Variant("409 Not pending", 409)],
            ),
            Req(
                "sim_position_update",
                "Set stop loss / take profit",
                "PATCH",
                "/me/sim/sessions/:session_id/positions/:position_id",
                "Moves (or removes with `null`) the stop loss and take profit. A **widened or "
                "removed stop costs discipline points** in the score. Here: the stop tightened "
                "to 6 USD below the entry.",
                path_vars={
                    "session_id": ("{{sim_session_id}}", "From Start session"),
                    "position_id": ("{{sim_position_id}}", "From Place market order"),
                },
                body={"stop_loss": "{{sim_new_stop_loss}}", "take_profit": "{{sim_take_profit}}"},
                pre=SIM_PRICES + "\n" + SKIP_NO_SIM_POSITION,
                variants=[
                    Variant(
                        "422 Stop loss above the price",
                        422,
                        body={"stop_loss": "{{sim_bad_price}}", "take_profit": None},
                    ),
                ],
            ),
            Req(
                "sim_position_close_part",
                "Close part of a position",
                "POST",
                "/me/sim/sessions/:session_id/positions/:position_id/close",
                "`{lots}` closes only that part at the last revealed close (taking some profit "
                "or cutting some risk; scored as trade management): the rest stays open on the "
                "same levels, and the part goes to `trades` with `partial: true` and the "
                "`position_id` that stays open. `lots` follows the lot step and the rest must be at "
                "least the minimum lot (422 `invalid_lots`). Here: 0.04 of the 0.1 lot.",
                path_vars={
                    "session_id": ("{{sim_session_id}}", "From Start session"),
                    "position_id": ("{{sim_position_id}}", "From Place market order"),
                },
                body={"lots": 0.04},
                expect=[200, 404],
                pre=SKIP_NO_SIM_POSITION,
                variants=[
                    Variant("422 Lots not a multiple of the step", 422, body={"lots": 0.045}),
                ],
            ),
            Req(
                "sim_position_close",
                "Close position",
                "POST",
                "/me/sim/sessions/:session_id/positions/:position_id/close",
                "Without a body, closes the whole (remaining) position at the last revealed "
                "close; the trade moves to `trades` with its "
                "`pnl`. 404 when a revealed bar already closed it at its stop or target.",
                path_vars={
                    "session_id": ("{{sim_session_id}}", "From Start session"),
                    "position_id": ("{{sim_position_id}}", "From Place market order"),
                },
                expect=[200, 404],
                pre=SKIP_NO_SIM_POSITION,
            ),
            Req(
                "sim_advance",
                "Advance",
                "POST",
                "/me/sim/sessions/:session_id/advance",
                "`{steps}` reveals the next 1–500 bars of the session's step (weekends and gaps "
                'skipped); `{to: "next_event"}` jumps to 15 minutes before the next high-impact '
                "USD release. Answers `{session, bars, log}`: the new bars and what this advance "
                "did (`order_filled`, `position_closed` with `reason` `stop_loss` / "
                "`take_profit` / `stop_out`, ...). Reaching the end finishes the session.",
                path_vars={"session_id": ("{{sim_session_id}}", "From Start session")},
                body={"steps": 6},
                pre=SKIP_NO_SIM,
                variants=[
                    Variant("200 Jump to the next event", 200, body={"to": "next_event"}),
                    Variant("422 Too many steps", 422, body={"steps": 501}),
                ],
            ),
            Req(
                "sim_finish",
                "Finish session",
                "POST",
                "/me/sim/sessions/:session_id/finish",
                "Ends now: open positions close at the last revealed price, then `score` "
                "(`total` out of 100, `grade` A–F, `axes` risk / execution / discipline / "
                "outcome, each rule in `findings` with its points, every lost point in "
                "`mistakes` with its trade and time, `capped` when one risky trade capped the "
                "total at 55, plus `return_pct`, `total_r`, `win_rate_pct`, `buy_hold_pct`; a "
                "session without a trade is not scored) and `report` (Arabic `summary`, "
                "`strengths`, up to 3 `mistakes`, 3 `drills`; `source`: `model` or "
                "`template`).",
                path_vars={"session_id": ("{{sim_session_id}}", "From Start session")},
                pre=SKIP_NO_SIM,
                variants=[Variant("409 Already finished", 409)],
            ),
            Req(
                "sim_report",
                "Regenerate report",
                "POST",
                "/me/sim/sessions/:session_id/report",
                "Asks the model again for a finished session (when the first report came from "
                "the template). A model answer is kept only when every number in it appears in "
                "the facts. 409 `not_finished` on an active session.",
                path_vars={"session_id": ("{{sim_session_id}}", "From Start session")},
                pre=SKIP_NO_SIM,
            ),
            Req(
                "sim_sessions",
                "List sessions",
                "GET",
                "/me/sim/sessions",
                "My sessions, newest first: `scenario_key`, `title_ar`, `status`, `step`, "
                "`total`, `grade`, `return_pct`. Paginated.",
                query=[("limit", "20", "1–100"), ("offset", "0", "")],
                expect=[200, 503],
            ),
            Req(
                "sim_start_2",
                "Start another session",
                "POST",
                "/me/sim/sessions",
                "A second session for Abandon session (`step: 1h`). Stores `sim_session_id`.",
                body={"scenario_key": "gold-nfp-2024-08", "step": "1h"},
                expect=[201, 409, 503],
                captures={"sim_session_id": "id"},
                tests=SIM_START_TESTS,
                pre=SKIP_NO_SIM,
            ),
            Req(
                "sim_abandon",
                "Abandon session",
                "POST",
                "/me/sim/sessions/:session_id/abandon",
                "Drops the session without a score (`status: abandoned`) and frees an active slot.",
                path_vars={"session_id": ("{{sim_session_id}}", "From Start another session")},
                pre=SKIP_NO_SIM,
                variants=[Variant("409 Already ended", 409)],
            ),
        ],
    ),
    Folder(
        "TRIAD",
        "TRIAD is the MT5 gold engine on Fadi's VPS (`docs/triad.md`, contract "
        "`triad-push/0.1`). It trades a **demo account** and pushes what it does here; the app "
        "and the website read it. **Advisory only, not financial advice:** every read carries "
        "an `advisory` text. Data flows one way: nothing is ever sent back to the engine.\n\n"
        "* **Push** (`POST /triad/events`): only an API key with `triad:write` in `X-API-Key`. "
        "Only admins can put that scope on a key, and a login token is refused. 503 while "
        "`TRIAD_ENABLED=false`.\n"
        "* **Reads** (`/triad/*`): a login, never an API key. Every user while "
        "`TRIAD_READS_FOR_ALL_USERS=true` (the default), else admins only (403).\n"
        "* **Raw events** (`/admin/triad/events`) and the engine's `alerts`: admins only.\n\n"
        "This folder creates a `triad:write` key for the admin, pushes a demo batch (a TREND "
        "trade closed on the demo account, a LEVELS trade still open, a LEVELS observation-book "
        "paper result, a near miss, a heartbeat, a retrain and an alert), reads it back and "
        "revokes the key.\n\n"
        "> ⚠️ On production, only Fadi's VPS may post to `/triad/events`: Nginx answers 403 to "
        "any other address (the tests accept it), and the reads show the real forward test.",
        [
            Req(
                "triad_key_create",
                "Create TRIAD push key (admin)",
                "POST",
                "/me/api-keys",
                "An admin creates the engine's key with **only** `triad:write` (`docs/triad.md` "
                "§1). Sent with the admin's login. The full key is in this response only; it is "
                "saved as `triad_api_key` (and its id as `triad_key_id`) for **Push TRIAD "
                "events**. On the VPS the key lives in `.env` (`TSR_BACKEND_KEY`), never in git.",
                auth="admin",
                body={
                    "name": "triad vps (Postman) {{$timestamp}}",
                    "scopes": ["triad:write"],
                    "rate_limit_per_minute": 60,
                },
                expect=[201],
                captures={"triad_key_id": "id", "triad_api_key": "key"},
                variants=[
                    Variant(
                        "403 triad:write on a non-admin's key",
                        403,
                        auth="user",
                    )
                ],
            ),
            Req(
                "triad_push",
                "Push TRIAD events",
                "POST",
                "/triad/events",
                "Store 1–500 events, upserting on `event_id`: an event stored exactly as sent is "
                "a `duplicate`, a changed one replaces the stored version (`updated`). Events may "
                "arrive in any order: a setup's state comes from `ts`. Answer: `accepted` (new + "
                "changed), `duplicates`, `updated`.\n\n"
                "Each event: `event_id`, `schema` (`triad-push/0.x`), `type`, `brain` (`LEVELS`, "
                "`TREND`, `SWARM`), `symbol`, `ts` (with a time zone, at most 5 minutes ahead), "
                "`data` (at most 32 KB), and `setup_id` for `signal`, `signal_skipped`, "
                "`trade_opened`, `trade_closed` and `paper_closed`; optional `engine_version`, "
                "`magic`, `seq`. Required `data` keys per type:\n\n"
                "| `type` | `data` must have |\n|---|---|\n"
                "| `signal` | `side`, `ref_price`, `sl_dist` (its SHAP `why` rides along) |\n"
                "| `signal_skipped` | `side`, `reason` |\n"
                "| `trade_opened` | `ticket`, `side`, `lots`, `entry_price` |\n"
                "| `trade_closed` | `ticket`, `exit_price`, `exit_reason` (`r` may be `null`) |\n"
                "| `paper_closed` | `book`, `exit_price`, `exit_reason` |\n"
                "| `heartbeat` | `service` |\n"
                "| `model_retrained` | `model_month` |\n"
                "| `candidate_scored` | `side`, `score`, `reason` (a near miss, no `setup_id`) |\n"
                "| `alert` | `level` (`info`, `warn`, `error`), `message` |\n\n"
                "`exit_reason`: `sl`, `tp`, `time`, `ea`, `manual`, `stop_out`. Keys that look "
                "like account details (`account`, `login`, `password`, `balance`, `token`, …) "
                "are refused at any depth.\n\n"
                "One bad event answers **422 and stores nothing**; each error's `loc` is "
                '`["body", "events", <index>, …]`. 401: no key, an unknown or revoked key, '
                "or the key sent as Bearer. 403: no `triad:write`, an owner who is not an "
                "admin, or a login token. 429: more than `TRIAD_PUSH_PER_MINUTE` (60) pushes a "
                "minute. 503: `TRIAD_ENABLED=false`.",
                auth="none",
                headers=[
                    (
                        "X-API-Key",
                        "{{triad_api_key}}",
                        "Key with `triad:write` from **Create TRIAD push key (admin)**",
                    )
                ],
                body={"events": TRIAD_EVENTS + [TRIAD_HEARTBEAT]},
                expect=[200, 403, 503],
                variants=[
                    Variant(
                        "200 Same events again (duplicates)",
                        200,
                        body={"events": TRIAD_EVENTS},
                    ),
                    Variant(
                        "422 Bad event (nothing stored)",
                        422,
                        body={
                            "events": [
                                TRIAD_EVENTS[0],
                                {
                                    **TRIAD_EVENTS[0],
                                    "event_id": "triad-trend-20261201T1342-buy-signal-v2",
                                    "data": {"side": "long", "ref_price": "2650.5"},
                                },
                            ]
                        },
                    ),
                    Variant(
                        "403 Login token instead of a key",
                        403,
                        auth="admin",
                        headers={"X-API-Key": ""},
                    ),
                    Variant(
                        "401 No key",
                        401,
                        headers={"X-API-Key": ""},
                    ),
                ],
            ),
            Req(
                "triad_status",
                "TRIAD status",
                "GET",
                "/triad/status",
                "Service health: the last `heartbeat` of each brain and service, with "
                "`age_seconds` and `stale` (no heartbeat for `stale_after_seconds`, 180), the "
                "latest `model_retrained` per brain (`models`), `last_event_at` and "
                "`open_setups`. `enabled` is `TRIAD_ENABLED`. `alerts` (the engine's latest 20 "
                "messages) is filled for admins only.",
                variants=[Variant("200 As an admin (with alerts)", 200, auth="admin")],
            ),
            Req(
                "triad_setups_open",
                "Open TRIAD setups",
                "GET",
                "/triad/setups/open",
                "Signalled setups with no trade yet (`expired: true` once the signal's "
                "`exit_utc` time stop passed) and setups with an open trade on the demo "
                "account, newest activity first.\n\n"
                "A setup: `setup_id`, `brain`, `symbol`, `magic`, `state` (`signalled`, `open`, "
                "`skipped`, `closed`), `expired`, and the `data` of its latest `signal` (with "
                "its SHAP `why`), `skipped`, `opened` and `closed` event with their times, "
                "`first_ts`, `last_ts`, `events`, `result_source` and `paper`.",
                query=[("limit", "20", "1–200 (default 50)"), ("offset", "0", "")],
                optional_query=[
                    ("brain", "LEVELS", "LEVELS | TREND | SWARM"),
                    ("symbol", "XAUUSD", ""),
                ],
            ),
            Req(
                "triad_setups_closed",
                "Closed TRIAD trades",
                "GET",
                "/triad/setups/closed",
                "Closed trades with their R, newest first, and a `summary` over **every** "
                "match (`trades`, `wins`, `losses`, `total_r`, `mean_r`, `profit_usd`). "
                "`source`: `demo_account` (MT5 fills on the demo account, the default), "
                "`paper` (LEVELS' virtual tracker, including the observation books that never "
                "reach MT5) or `all`. Never mix the two in one figure unless asked.",
                query=[("limit", "20", "1–200 (default 50)"), ("offset", "0", "")],
                optional_query=[
                    ("source", "demo_account", "demo_account | paper | all"),
                    ("brain", "TREND", "LEVELS | TREND | SWARM"),
                    ("symbol", "XAUUSD", ""),
                    ("since", "2026-12-01T00:00:00Z", "Closed at or after"),
                ],
                variants=[
                    Variant(
                        "200 Paper results (LEVELS tracker)",
                        200,
                        query={"source": "paper"},
                    )
                ],
            ),
            Req(
                "triad_setup_get",
                "Get TRIAD setup",
                "GET",
                "/triad/setups/:triad_setup_id",
                "One setup, same shape as in the lists. `closed` is the MT5 `trade_closed` when "
                "there is one, else the `paper_closed`; `result_source` says which and `paper` "
                "always holds the paper result.",
                path_vars={
                    "triad_setup_id": (
                        "triad-trend-20261201T1342-buy",
                        "`setup_id` as the engine sent it",
                    )
                },
                variants=[
                    Variant(
                        "404 Setup not found",
                        404,
                        path_vars={"triad_setup_id": "triad-unknown-setup"},
                    )
                ],
            ),
            Req(
                "triad_chat",
                "Ask the assistant about a TRIAD signal",
                "POST",
                "/ai/chat",
                "**AI Assistant Chat** with `triad_setup_id` (or `triad_at`, a UTC minute: "
                "every signal or near miss within one minute of it): the setup's signal and "
                "its SHAP `why` are added to the context, so the answer explains that decision. "
                "Only while TRIAD reads are open to the user. Same quota, errors and "
                "`disclaimer` as **Ask the assistant**.",
                body={
                    "messages": [{"role": "user", "content": "Why did TRIAD buy gold at 13:42?"}],
                    "language": "en",
                    "triad_setup_id": "triad-trend-20261201T1342-buy",
                },
                expect=[200, 503],
                cost=3,
                variants=[
                    Variant(
                        "200 About a minute (triad_at)",
                        200,
                        body={
                            "messages": [
                                {"role": "user", "content": "لماذا لم يدخل TRIAD في هذه الدقيقة؟"}
                            ],
                            "language": "ar",
                            "triad_at": "2026-12-02T09:15:00Z",
                        },
                    ),
                    Variant(
                        "422 triad_at without a time zone",
                        422,
                        body={
                            "messages": [{"role": "user", "content": "Why?"}],
                            "triad_at": "2026-12-02T09:15:00",
                        },
                    ),
                ],
            ),
            Req(
                "triad_admin_events",
                "List TRIAD events (admin)",
                "GET",
                "/admin/triad/events",
                "The raw events exactly as sent (plus `received_at`), newest `ts` first. "
                "Admins only, whatever `TRIAD_READS_FOR_ALL_USERS` says.",
                auth="admin",
                query=[("limit", "20", "1–200 (default 50)"), ("offset", "0", "")],
                optional_query=[
                    (
                        "type",
                        "signal",
                        "signal | signal_skipped | trade_opened | trade_closed | paper_closed "
                        "| heartbeat | model_retrained | candidate_scored | alert",
                    ),
                    ("brain", "TREND", "LEVELS | TREND | SWARM"),
                    ("setup_id", "triad-trend-20261201T1342-buy", ""),
                    ("since", "2026-12-01T00:00:00Z", "ts at or after"),
                ],
                variants=[Variant("403 Not an admin", 403, auth="user")],
            ),
            Req(
                "triad_key_revoke",
                "Revoke TRIAD push key (admin)",
                "DELETE",
                "/me/api-keys/:key_id",
                "Cleans up the key created above. The engine's pushes answer 401 from then on.",
                auth="admin",
                path_vars={"key_id": ("{{triad_key_id}}", "From Create TRIAD push key")},
                expect=[204],
            ),
        ],
    ),
    Folder(
        "GOLD APEX",
        "GOLD APEX v5.06 is the live gold engine on the Windows VPS (`docs/apex-v506-deployment.md`, "
        "contract `apex-push/1.0`): the MT5 EA trades and the `apex-live-service` sidecar pushes "
        "its signals, trade updates, Near-Miss Radar snapshots and heartbeats here. Users read "
        "them with a **personal plan** (Fit Score, lot size, Multi-TP) from their Trader DNA "
        "profile. **Decision support only, not financial advice:** every read carries an "
        "`advisory` text. Data flows one way: nothing is sent back to the VPS.\n\n"
        "* **Push** (`POST /apex/events`): only an API key with `apex:write` in `X-API-Key`. "
        "Only admins can put that scope on a key; a login token is refused. 503 while "
        "`APEX_ENABLED=false`.\n"
        "* **Reads** (`/apex/*`): a login. With `APEX_REQUIRE_SUBSCRIPTION=true` (the default) "
        "the live details need an active subscription with the `signals_feed` perk (admins and "
        "experts always pass): others get open setups with `locked: true` and no prices, and "
        "403 on Radar and What-If. The closed track record is open to everyone.\n"
        "* **Admin** (`/admin/apex/*`): raw events, the Pillar Health Monitor and the "
        "Champion/Challenger model runs.\n"
        "* Live frames on the `apex` WebSocket topic (see **Realtime (WebSocket)**).\n\n"
        "This folder creates an `apex:write` key for the admin, pushes a demo batch (a P10 sell "
        "closed at its target, a P03 buy still open after its first partial take-profit, a "
        "Radar snapshot and a heartbeat), reads it back and revokes the key.",
        [
            Req(
                "apex_key_create",
                "Create APEX push key (admin)",
                "POST",
                "/me/api-keys",
                "An admin creates the VPS key with **only** `apex:write`. Sent with the admin's "
                "login. The full key is in this response only; it is saved as `apex_api_key` (and "
                "its id as `apex_key_id`) for **Push APEX events**. On the VPS the key lives in "
                "`apex_vps\\.env` (`APEX_API_KEY`), never in git.",
                auth="admin",
                body={
                    "name": "apex vps (Postman) {{$timestamp}}",
                    "scopes": ["apex:write"],
                    "rate_limit_per_minute": 120,
                },
                expect=[201],
                captures={"apex_key_id": "id", "apex_api_key": "key"},
                variants=[Variant("403 apex:write on a non-admin's key", 403, auth="user")],
            ),
            Req(
                "apex_push",
                "Push APEX events",
                "POST",
                "/apex/events",
                "Store 1–500 events idempotently on `event_id` (an event already stored is a "
                "`duplicate` and changes nothing), update the setups and the Radar, and send the "
                "personal notifications (inbox, push, Telegram, WebSocket) to entitled users. "
                "Answer: `accepted`, `duplicates`, `setups_upserted`, `notifications_queued`. A "
                "`signal_detected` or `trade_opened` older than 5 minutes (a backlog replay) is "
                "stored without alerting anyone, and such a signal is stored as `expired`. A "
                "`be_pyramid_added` update joins the signal with the same MT5 ticket, so a "
                "pyramid trade stays one setup. The sample events carry fixed times on 29 Dec 2026, "
                "so a replay after that stores them without alerts (the example was recorded "
                "live).\n\n"
                "Each event: `event_id`, `schema` (`apex-push/1.x`), `engine_version`, `type`, "
                "`symbol` (broker suffixes and `/` are stripped), optional `pillar`, a time as "
                "`ts` or `ts_iso` (ISO 8601; without a zone it is UTC) or `ts_utc` (unix seconds), "
                "at most 5 minutes ahead, and `data` (at most 128 KB). `setup_id` is required for "
                "`signal_detected`, `trade_opened`, `trade_updated` and `trade_closed`.\n\n"
                "| `type` | `data` |\n|---|---|\n"
                "| `signal_detected` | `direction`, `entry_price`, `sl`, `sl_dist`, `tp_price`, "
                "`percentile_score`, `threshold`, `shap_why` (TreeSHAP drivers) |\n"
                "| `trade_opened` | `ticket`, `direction`, `entry_price`, `sl`, `sl_dist` |\n"
                "| `trade_updated` | `ticket`, `update_kind` (e.g. `tp1_partial_closed`), "
                "`new_sl` |\n"
                "| `trade_closed` | `ticket`, `exit_price`, `exit_reason`, `realized_r`, "
                "`net_pnl_usd`, `slippage_pts` |\n"
                "| `radar_snapshot` | `close_price`, `near_misses` (pillar, direction, "
                "`trigger_price`, `distance_usd`, `condition_ar` / `condition_en`) |\n"
                "| `heartbeat` | `active_symbols`, `open_positions_count` |\n\n"
                "Keys that look like credentials (`account`, `login`, `password`, `token`, "
                "`api_key`, …) are refused at any depth. One bad event answers **422 and stores "
                "nothing**. 401: no key or an unknown, revoked key. 403: no `apex:write`, an "
                "owner who is not an admin, or a login token. 429: more than "
                "`APEX_PUSH_PER_MINUTE` (120) pushes a minute. 503: `APEX_ENABLED=false`.",
                auth="none",
                headers=[
                    (
                        "X-API-Key",
                        "{{apex_api_key}}",
                        "Key with `apex:write` from **Create APEX push key (admin)**",
                    )
                ],
                body={"events": APEX_EVENTS + [APEX_HEARTBEAT]},
                expect=[200, 403, 503],
                variants=[
                    Variant(
                        "200 Same events again (duplicates)",
                        200,
                        body={"events": APEX_EVENTS},
                    ),
                    Variant(
                        "422 Bad event (nothing stored)",
                        422,
                        body={
                            "events": [
                                APEX_EVENTS[0],
                                {
                                    **_apex(
                                        "signal_detected",
                                        "2026-12-29T14:05:00Z",
                                        {"direction": "buy", "entry_price": 4125.0},
                                        pillar="P03_Round50_AI",
                                    ),
                                },
                            ]
                        },
                    ),
                    Variant(
                        "403 Login token instead of a key",
                        403,
                        auth="admin",
                        headers={"X-API-Key": ""},
                    ),
                    Variant("401 No key", 401, headers={"X-API-Key": ""}),
                ],
            ),
            Req(
                "apex_overview",
                "APEX overview",
                "GET",
                "/apex/overview",
                "`enabled` (`APEX_ENABLED`), `engine_version`, `active_symbols` "
                "(`APEX_ACTIVE_SYMBOLS`), your `entitled` and `subscription_required`, the "
                "engine's liveness (`last_heartbeat_at`, `heartbeat_age_seconds`, "
                "`heartbeat_stale` after `APEX_HEARTBEAT_STALE_SECONDS`, 180), `last_event_at`, "
                "`open_setups_count`, the verified `closed_summary` and whether you finished the "
                "Trader DNA onboarding (`onboarding_completed`).",
            ),
            Req(
                "apex_setups_open",
                "Open APEX setups",
                "GET",
                "/apex/setups/open",
                "Signalled and open setups, newest first: `setup_id`, `symbol`, `pillar` (with "
                "`pillar_title_en` / `_ar`), `direction`, `state` (`signalled`, `open`, "
                "`partial_be`, `trailing`; a signal the EA has not filled within 15 minutes becomes "
                "`expired` and leaves this list), `entry_price`, `initial_sl`, `current_sl`, "
                "`tp_price`, `partial_tp1_price`, `multi_tp`, `percentile_score`, `threshold`, "
                "`shap_why`, `explanation_ar` / `_en`, `updates` (timeline) and your "
                "`personal_plan`: `fit_score` (0–100) and `fit_grade` (`excellent`, `good`, "
                "`caution`, `skip`), `recommended_lots`, `effective_risk_usd` / `_pct`, margin, "
                "micro-account taper and warnings in Arabic and English.\n\n"
                "Without the entitlement each item has `locked: true` and no prices or plan "
                "(`entitled: false`).",
                query=[("limit", "20", "1–200 (default 50)"), ("offset", "0", "")],
                optional_query=[
                    ("symbol", "XAUUSD", ""),
                    ("pillar", "P03_Round50_AI", ""),
                ],
            ),
            Req(
                "apex_setups_closed",
                "Closed APEX trades",
                "GET",
                "/apex/setups/closed",
                "The verified track record, newest first, open to every user: each trade with "
                "`exit_price`, `exit_reason`, `realized_r`, `net_pnl_usd` and `slippage_pts`, and "
                "a `summary` over every match (`trades`, `wins`, `losses`, `win_rate_pct`, "
                "`profit_factor`, `total_r`, `mean_r`, `net_pnl_usd`).",
                query=[("limit", "20", "1–200 (default 50)"), ("offset", "0", "")],
                optional_query=[
                    ("symbol", "XAUUSD", ""),
                    ("pillar", "P10_Round100_AI", ""),
                    ("since", "2026-12-01T00:00:00Z", "Closed at or after"),
                ],
            ),
            Req(
                "apex_setup_get",
                "Get APEX setup",
                "GET",
                "/apex/setups/:apex_setup_id",
                "One setup, same shape as in the lists, with its whole `updates` timeline and "
                "your `personal_plan`.",
                path_vars={
                    "apex_setup_id": (APEX_OPEN, "`setup_id` as the engine sent it"),
                },
                variants=[
                    Variant(
                        "404 Setup not found",
                        404,
                        path_vars={"apex_setup_id": "apex-unknown-setup"},
                    )
                ],
            ),
            Req(
                "apex_radar",
                "Near-Miss Radar",
                "GET",
                "/apex/radar",
                "The latest Radar snapshot for a symbol: `ts`, `close_price` and `data` (the "
                "`near_misses`: pillars close to triggering, with the price and the condition "
                "they wait for). Each near miss carries the level as both `trigger_price` and "
                "`trigger_level`, and `condition_ar` / `condition_en` are plain market wording: "
                "text that names internal model scores, gates or pillar codes is replaced, and "
                "`blocking_gate` is dropped. Entitled users only (403 otherwise); 404 when no "
                "snapshot has arrived for the symbol.",
                query=[("symbol", "XAUUSD", "An active symbol (default XAUUSD)")],
                expect=[200, 403],
            ),
            Req(
                "apex_what_if",
                "What-If simulation",
                "POST",
                "/apex/what-if",
                "Stateless: which pillars would trigger if the price closed at "
                "`hypothetical_close` (optional `hypothetical_high` / `_low`), checked against "
                "the latest Radar. Answer: `reference_close`, `delta_usd`, `scenarios` and a "
                "summary in Arabic and English. Entitled users only (403 otherwise).",
                body={"symbol": "XAUUSD", "hypothetical_close": 4122.0},
                expect=[200, 403],
                variants=[
                    Variant(
                        "422 Price not positive",
                        422,
                        body={"symbol": "XAUUSD", "hypothetical_close": 0},
                    )
                ],
            ),
            Req(
                "apex_profile_get",
                "Get Trader DNA profile",
                "GET",
                "/apex/trader-profile",
                "Your Trader DNA (created with defaults on first read) together with the account "
                "size, currency and leverage of your risk profile: `style`, `tp_preference`, "
                "`risk_tolerance`, `risk_pct`, the loss limits, `notify_mode`, "
                "`min_fit_score`, `preferred_pillars`, `onboarding_completed`, and "
                "`is_micro_account` / `micro_graduation_pct` for small accounts.",
            ),
            Req(
                "apex_profile_put",
                "Save Trader DNA profile",
                "PUT",
                "/apex/trader-profile",
                "The onboarding wizard. Every field has a default: `style` (`scalp`, "
                "`intraday_balanced`, `selective_trend`), `tp_preference` (`conservative`, "
                "`balanced`, `runner`), `risk_tolerance` (`low`, `medium`, `high`), `risk_pct` "
                "0.1–5, `daily_loss_limit_pct` 0.5–20, `max_net_dir_risk_pct` 0.5–25, "
                "`max_sl_pct_accept` 0.3–5, `notify_mode` (`all` or `matched_only`: only setups "
                "with a Fit Score of at least `min_fit_score`), `notify_open_updates`, "
                "`preferred_pillars`. Optional `account_size` and `leverage` also update your "
                "risk profile.",
                body={
                    "style": "intraday_balanced",
                    "tp_preference": "balanced",
                    "risk_tolerance": "medium",
                    "risk_pct": 0.5,
                    "daily_loss_limit_pct": 3.0,
                    "max_net_dir_risk_pct": 4.5,
                    "max_sl_pct_accept": 1.6,
                    "notify_mode": "matched_only",
                    "notify_open_updates": True,
                    "min_fit_score": 60,
                    "preferred_pillars": ["P03_Round50_AI", "P10_Round100_AI"],
                    "onboarding_completed": True,
                    "account_size": 5000,
                    "leverage": 100,
                },
                variants=[
                    Variant(
                        "422 Risk per trade above 5%",
                        422,
                        body={"risk_pct": 8},
                    )
                ],
            ),
            Req(
                "apex_risk_preview",
                "Preview personal risk plan",
                "POST",
                "/apex/risk-preview",
                "Your `personal_plan` (Fit Score, lots, risk in USD and %, margin, micro-account "
                "warnings) and the three `multi_tp` plans for a hypothetical setup, without "
                "saving anything. `account_size`, `risk_pct` and `leverage` override your "
                "profile for this preview only.",
                body={
                    "symbol": "XAUUSD",
                    "pillar": "P03_Round50_AI",
                    "direction": "buy",
                    "entry_price": 4120.5,
                    "sl_price": 4095.5,
                    "conviction_mult": 1.0,
                },
                variants=[
                    Variant(
                        "200 A $1,000 micro account",
                        200,
                        body={
                            "symbol": "XAUUSD",
                            "pillar": "P03_Round50_AI",
                            "direction": "buy",
                            "entry_price": 4120.5,
                            "sl_price": 4095.5,
                            "account_size": 1000,
                            "risk_pct": 1.0,
                            "leverage": 100,
                        },
                    )
                ],
            ),
            Req(
                "apex_chat_suggestions",
                "Chat quick prompts",
                "GET",
                "/ai/chat/suggestions",
                "Quick-prompt chips for **AI Assistant Chat**, built from the live APEX setups "
                "and the Radar: each with a `label`, the `prompt` to send and, when it is about "
                "a setup or a price, the `apex_setup_id` or `what_if_price` to send with it. "
                "`language`: `ar` or `en` (default: your notification language).",
                query=[("symbol", "XAUUSD", "Default XAUUSD")],
                optional_query=[("language", "ar", "ar | en")],
            ),
            Req(
                "apex_chat",
                "Ask the assistant about an APEX setup",
                "POST",
                "/ai/chat",
                "**AI Assistant Chat** with GOLD APEX context: `apex_setup_id` focuses on one "
                "setup (its TreeSHAP drivers, Multi-TP, updates and your personal plan when "
                "entitled), `apex_symbol` picks the symbol (default XAUUSD), `what_if_price` "
                "adds a What-If check, and `include_apex_context` (default true) attaches the "
                "live setups, the Radar and your Trader DNA. The answer adds `apex_context` "
                "(what was attached). Same quota, errors and `disclaimer` as **Ask the "
                "assistant**.",
                body={
                    "messages": [{"role": "user", "content": "Why did APEX buy gold at 13:42?"}],
                    "language": "en",
                    "apex_setup_id": APEX_OPEN,
                },
                expect=[200, 503],
                cost=3,
                variants=[
                    Variant(
                        "200 What if gold closes at 4,125?",
                        200,
                        body={
                            "messages": [
                                {"role": "user", "content": "ماذا يحدث لو أغلق الذهب عند 4125؟"}
                            ],
                            "language": "ar",
                            "apex_symbol": "XAUUSD",
                            "what_if_price": 4125.0,
                        },
                    )
                ],
            ),
            Req(
                "apex_admin_events",
                "List APEX events (admin)",
                "GET",
                "/admin/apex/events",
                "The raw events as received (plus `received_at`), newest first. Admins only.",
                auth="admin",
                query=[("limit", "20", "1–200 (default 50)"), ("offset", "0", "")],
                optional_query=[
                    (
                        "type",
                        "signal_detected",
                        "signal_detected | trade_opened | trade_updated | trade_closed | "
                        "radar_snapshot | heartbeat",
                    ),
                    ("symbol", "XAUUSD", ""),
                    ("setup_id", APEX_OPEN, ""),
                    ("since", "2026-12-01T00:00:00Z", "ts at or after"),
                ],
                variants=[Variant("403 Not an admin", 403, auth="user")],
            ),
            Req(
                "apex_admin_health",
                "Pillar health (admin)",
                "GET",
                "/admin/apex/health",
                "The Self-Learning Pillar Health Monitor, one row per pillar: `window_trades`, "
                "`live_pf`, `live_avg_r`, `cusum_score`, `bayesian_edge_prob`, "
                "`avg_slippage_pts`, `status` (`healthy`, `watch`, `dampened`, `shadow`), "
                "`suggested_weight` and any manual `override_weight` / `override_status`. Under "
                "15 closed trades a pillar is in warm-up: only severe slippage changes its "
                "status. "
                "Recomputed daily at 22:15 UTC by the worker.",
                auth="admin",
            ),
            Req(
                "apex_admin_health_evaluate",
                "Evaluate pillar health now (admin)",
                "POST",
                "/admin/apex/health/evaluate",
                "Runs the CUSUM, Bayesian edge and slippage-drift audit over every pillar now "
                "and answers the new rows.",
                auth="admin",
            ),
            Req(
                "apex_admin_health_override",
                "Override pillar health (admin)",
                "PUT",
                "/admin/apex/health/:pillar",
                "Sets a pillar's `override_weight` (0–1.5) and/or `override_status` (`healthy`, "
                "`watch`, `dampened`, `shadow`) with `notes`; `null` clears an override. The "
                "weight scales that pillar's personal lot sizes.",
                auth="admin",
                path_vars={"pillar": ("P10_Round100_AI", "Pillar id")},
                body={
                    "override_weight": 0.8,
                    "override_status": "watch",
                    "notes": "Slippage above plan this week (Postman demo).",
                },
                variants=[
                    Variant(
                        "200 Clear the override",
                        200,
                        body={"override_weight": None, "override_status": None, "notes": None},
                    )
                ],
            ),
            Req(
                "apex_admin_challenger_create",
                "Register Challenger model (admin)",
                "POST",
                "/admin/apex/challengers",
                "Registers a retrained Challenger (e.g. v5.07 trained through 2026) and checks "
                "its 7 gates: walk-forward PF ≥ 1.25, Sharpe ≥ 1.8, max drawdown ≤ 16%, every "
                "fold PF ≥ 1.05, PF ≥ 1.15 with 40-point costs, placebo p < 0.05, and MQL5 tree "
                "parity ≤ 1e-8. `status`: `passed_gates` or `failed_gates` (the checks are in "
                "`wf_metrics.gate_checks`). 409 for a `version_id` that exists. Saves the id as "
                "`apex_challenger_id`.",
                auth="admin",
                body=APEX_CHALLENGER_PASS,
                expect=[201],
                captures={"apex_challenger_id": "id"},
                variants=[
                    Variant(
                        "201 Failed gates",
                        201,
                        body={
                            **APEX_CHALLENGER_PASS,
                            "version_id": "v5.07.0-weak-{{$timestamp}}",
                            "wf_metrics": {"pf": 1.05, "sharpe": 1.1, "max_dd_pct": 22.0},
                            "stress_metrics": {"pf_40pt": 0.94},
                            "placebo_p": 0.21,
                        },
                    )
                ],
            ),
            Req(
                "apex_admin_challengers",
                "List Challenger models (admin)",
                "GET",
                "/admin/apex/challengers",
                "Every Challenger run, newest first, with its gate metrics, status (`passed_gates`, "
                "`failed_gates`, `promoted`, `rolled_back`), `approved_by` and `promoted_at`.",
                auth="admin",
            ),
            Req(
                "apex_admin_challenger_promote",
                "Promote Challenger (admin)",
                "POST",
                "/admin/apex/challengers/:apex_challenger_id/promote",
                "Human-in-the-loop approval: a `passed_gates` Challenger becomes `promoted` (the "
                "one promoted before is marked `rolled_back`). When ai-service hot-swaps its model "
                "bundle, `wf_metrics` adds `runtime_reloaded` and `active_runtime_version`. 409 "
                "for any other status; 404 for an unknown id. The VPS still needs the exported "
                "`.mqh` compiled into its EA.",
                auth="admin",
                path_vars={
                    "apex_challenger_id": (
                        "{{apex_challenger_id}}",
                        "From Register Challenger model",
                    )
                },
                pre=SKIP_NO_APEX_CHALLENGER,
                variants=[Variant("409 Already promoted", 409)],
            ),
            Req(
                "apex_admin_challenger_rollback",
                "Roll back Challenger (admin)",
                "POST",
                "/admin/apex/challengers/:apex_challenger_id/rollback",
                "Rolls a `promoted` Challenger back to the frozen Champion (v5.06.0): status "
                "`rolled_back`; when ai-service reloads the baseline, `wf_metrics` adds "
                "`runtime_reloaded` and `rolled_back_to_version`. 409 when it is not the promoted "
                "one.",
                auth="admin",
                path_vars={
                    "apex_challenger_id": (
                        "{{apex_challenger_id}}",
                        "From Register Challenger model",
                    )
                },
                pre=SKIP_NO_APEX_CHALLENGER,
                variants=[Variant("409 Not promoted", 409)],
            ),
            Req(
                "apex_key_revoke",
                "Revoke APEX push key (admin)",
                "DELETE",
                "/me/api-keys/:key_id",
                "Cleans up the key created above. The VPS pushes answer 401 from then on.",
                auth="admin",
                path_vars={"key_id": ("{{apex_key_id}}", "From Create APEX push key")},
                expect=[204],
            ),
        ],
    ),
    Folder(
        "Experts & Subscriptions",
        "The experts directory and buying a subscription (`docs/subscriptions.md`). **Payments "
        "are demo only: no real money.** The flow still works like a real provider: a hosted "
        "checkout page, a signed webhook, renewals, failed payments, cancellation, refunds and "
        "invoices.\n\n"
        "A subscription unlocks the perks of its plan: `premium_posts` (posts with visibility "
        "`subscribers`; others get a teaser with `locked: true`), `chat` (the **Chat** folder) and "
        "`signals_feed`. Statuses: `trialing` and `active` (access), `past_due` (access during a "
        "3-day grace period), `canceled` and `expired` (no access).\n\n"
        "| Test card | Result |\n|---|---|\n"
        "| `4242 4242 4242 4242` | succeeds, renewals succeed |\n"
        "| `4000 0000 0000 0002` | declined at checkout |\n"
        "| `4000 0000 0000 9995` | succeeds now, renewals fail |\n\n"
        "Any future expiry (MM/YY) and any 3-digit CVC. In the runner the payment requests are "
        "skipped when you already have a live subscription with the expert (409).",
        [
            Req(
                "experts_list",
                "Experts directory",
                "GET",
                "/experts",
                "Listed experts, most subscribers first, with their cheapest plan and "
                "`is_subscribed`. `rating` is a placeholder (null). No e-mails. Stores the first "
                "other expert as `expert_id`.",
                query=[("limit", "20", "1–50"), ("offset", "0", "")],
                optional_query=[
                    (
                        "market",
                        "crypto",
                        "crypto | forex | gold | commodities | stocks | indices",
                    ),
                    ("language", "ar", "ar | en | fr | de | es | tr"),
                    ("q", "gold", "Name or headline"),
                ],
                tests=EXPERTS_TESTS,
            ),
            Req(
                "experts_get",
                "Expert profile",
                "GET",
                "/experts/:expert_id",
                "The card plus `bio`, the active `plans`, **your `entitlements`** "
                "(`premium_posts`, `chat`, `signals_feed`) and 5 recent posts (subscriber posts "
                "as teasers unless you are entitled). Unlisted experts are still reachable by "
                "id. Stores the first plan as `plan_id`.",
                path_vars={"expert_id": ("{{expert_id}}", "Expert (user) UUID")},
                captures={"plan_id": "plans.0.id"},
                tests=EXPERT_TESTS,
                pre=SKIP_NO_EXPERT,
            ),
            Req(
                "subs_checkout",
                "Start checkout",
                "POST",
                "/subscriptions/checkout",
                "Opens a checkout (valid 30 minutes): send the user to `checkout_url` (browser "
                "or WebView). `checkout_url` is absolute when the server sets "
                "`PUBLIC_BASE_URL`, otherwise prefix the path with the API origin. "
                "`return_url` (optional) must be on an allowed origin (`CORS_ORIGINS`), else "
                "422. The result comes back through the payment webhook: follow it with **My "
                "subscriptions** (and the `subscription_started` notification).\n\n"
                "404 unknown or inactive plan, 400 your own plan, 409 you already have a live "
                "subscription with this expert.",
                body={"plan_id": "{{plan_id}}"},
                expect=[201, 409],
                captures={"checkout_id": "checkout_id"},
                tests=CHECKOUT_TESTS,
                pre=SKIP_NO_PLAN,
                variants=[
                    Variant(
                        "422 Return URL not allowed",
                        422,
                        body={
                            "plan_id": "{{plan_id}}",
                            "return_url": "https://evil.example/x",
                        },
                    )
                ],
            ),
            Req(
                "pay_page",
                "Demo payment page",
                "GET",
                "/pay/demo/:checkout_id",
                "The demo provider's hosted payment page (HTML, no login), titled **\"Demo "
                'payment — no real money"**: the plan, the amount due today (0.00 during a '
                "trial), a card form and the test cards. 409 page for a completed, declined or "
                "expired checkout. Open it in a browser to see it as users do.",
                auth="none",
                path_vars={"checkout_id": ("{{checkout_id}}", "Checkout UUID")},
                pre=SKIP_NO_CHECKOUT,
            ),
            Req(
                "pay_confirm",
                "Pay with a test card",
                "POST",
                "/pay/demo/:checkout_id/confirm",
                "The form of the payment page (no login). The demo provider charges the test "
                "card, sends the signed `checkout.completed` / `checkout.failed` event to the "
                "payment webhook handler, then redirects (**303**) to `return_url` (or the "
                "result page) with `?checkout_id=…&status=succeeded|failed`. Postman follows the "
                "redirect, so it shows the result page (200). Unknown cards or bad fields "
                "re-show the form (422). Only the brand and last 4 digits are kept.",
                auth="none",
                path_vars={"checkout_id": ("{{checkout_id}}", "Checkout UUID")},
                pre=SKIP_NO_CHECKOUT,
                form=[
                    (
                        "card_number",
                        "4242 4242 4242 4242",
                        "A test card (see the folder)",
                    ),
                    ("expiry", "12/30", "MM/YY in the future"),
                    ("cvc", "123", "3 or 4 digits"),
                    ("name", "Sara Trader", "Name on the card"),
                ],
                expect=[303, 200],
            ),
            Req(
                "pay_done",
                "Payment result page",
                "GET",
                "/pay/demo/:checkout_id/done",
                "The default return page (HTML, no login) when the checkout had no "
                '`return_url`: "Payment successful" with the period end, or the failure '
                "reason.",
                auth="none",
                path_vars={"checkout_id": ("{{checkout_id}}", "Checkout UUID")},
                pre=SKIP_NO_CHECKOUT,
            ),
            Req(
                "subs_mine",
                "My subscriptions",
                "GET",
                "/me/subscriptions",
                "Newest first: `status`, the price bought at, the period, `next_charge_at`, "
                "`grace_ends_at`, `payment_method` (brand, last 4, test behavior), the copied "
                "`perks` and the `invoices` (`INV-2026-000123`, kind `trial` | `initial` | "
                "`renewal`, status `open` | `paid` | `failed` | `refunded` | `void`). Stores the "
                "subscription to `expert_id` as `subscription_id` and its first invoice as "
                "`invoice_id`.",
                tests=MY_SUBS_TESTS,
            ),
            Req(
                "experts_signals",
                "Expert signals feed",
                "GET",
                "/experts/:expert_id/signals",
                "Signals of the expert's public custom strategies that the expert runs, newest "
                "first, with the expert's trade plan. Subscribers with the `signals_feed` perk "
                "(403 otherwise).",
                path_vars={"expert_id": ("{{expert_id}}", "Expert (user) UUID")},
                query=[("limit", "50", "1–100"), ("offset", "0", "")],
                expect=[200, 403],
                pre=SKIP_NO_EXPERT,
            ),
            Req(
                "subs_cancel",
                "Cancel subscription",
                "POST",
                "/me/subscriptions/:subscription_id/cancel",
                "At period end: access continues until `current_period_end` "
                "(`cancel_at_period_end: true`), then the status becomes `canceled`. 409 if it "
                "already ended.",
                path_vars={"subscription_id": ("{{subscription_id}}", "Subscription UUID")},
                pre=SKIP_NO_SUBSCRIPTION,
            ),
            Req(
                "subs_resume",
                "Resume subscription",
                "POST",
                "/me/subscriptions/:subscription_id/resume",
                "Undo the cancel before the period ends: it renews again.",
                path_vars={"subscription_id": ("{{subscription_id}}", "Subscription UUID")},
                pre=SKIP_NO_SUBSCRIPTION,
            ),
            Req(
                "pay_webhook",
                "Payment webhook (provider)",
                "POST",
                "/payments/webhook/:provider",
                "Called by the payment provider, not by the apps (no login). Events: "
                "`checkout.completed`, `checkout.failed`, `invoice.paid`, "
                "`invoice.payment_failed`. Every event is signed with HMAC-SHA256: "
                '`Demo-Signature: t=<unix>,v1=<hex(hmac(secret, "<t>." + body))>`, 5-minute '
                'tolerance; a repeated event id answers `{"status": "duplicate"}`. Sent here '
                "with a wrong signature, so it shows the 401.",
                auth="none",
                path_vars={"provider": ("demo", "Payment provider (demo)")},
                headers=[("Demo-Signature", "t=1792170000,v1=0000", "HMAC signature")],
                body={
                    "id": "evt_demo_1",
                    "type": "invoice.paid",
                    "data": {"invoice_id": "00000000-0000-0000-0000-000000000000"},
                },
                expect=[401],
            ),
        ],
    ),
    Folder(
        "Chat",
        "One conversation per expert and subscriber (`docs/chat.md`). REST for sending and "
        "history; live delivery on the WebSocket topic `chat:<conversation id>` "
        "(`chat_message`, `chat_message_updated`, `chat_read`, `chat_typing`; see the "
        "**Realtime** folder).\n\n"
        "- A subscriber with the `chat` perk opens the conversation and writes; the expert can "
        "always reply. When the subscription ends the conversation is read-only for the "
        "subscriber.\n"
        "- Either side can block; only the side that blocked unblocks. Admins read every "
        "conversation but do not write.\n"
        "- The recipient gets a `chat_message` notification only while none of their "
        "connections is subscribed to the conversation (at most one external notification per "
        "conversation per 5 minutes).\n\n"
        "Limits: 30 messages per minute, 2,000 per day (429).",
        [
            Req(
                "chat_open",
                "Open conversation",
                "POST",
                "/conversations",
                "Opens (201) or returns (200) your conversation with an expert. 403 without a "
                "subscription with the `chat` perk or when the expert disabled chat; 404 unknown "
                "expert.",
                body={"expert_id": "{{expert_id}}"},
                expect=[201, 200],
                captures={"conversation_id": "id"},
                tests=OPEN_CONVERSATION_TESTS,
                pre=SKIP_NO_EXPERT,
            ),
            Req(
                "chat_send",
                "Send message",
                "POST",
                "/conversations/:conversation_id/messages",
                "1–4,000 characters (plain text or light Markdown, raw HTML refused) and up to 5 "
                "`attachments` (`signal`, `backtest`, `post`, `custom_strategy`). **Idempotent "
                "on `client_id`**: the app makes one UUID per message and keeps it until the "
                "server confirms; a retry answers 200 with the first message. Render the "
                "message at once (optimistic, keyed by `client_id`); the `chat_message` event "
                "confirms it on every device.\n\n"
                "403 read-only, blocked or admin; 429 over the limits.",
                path_vars={"conversation_id": ("{{conversation_id}}", "Conversation UUID")},
                body={
                    "body": "Hi! What is your stop for the BTC long you posted?",
                    "client_id": "{{chat_client_id}}",
                    "attachments": [],
                },
                expect=[201, 200],
                captures={"message_id": "id"},
                pre=CHAT_CLIENT_ID_PRE,
                variants=[Variant("200 Retry with the same client_id", 200)],
            ),
            Req(
                "chat_history",
                "Message history",
                "GET",
                "/conversations/:conversation_id/messages",
                "Newest first. Pass `next_before` as `before` for older messages (`null` at the "
                "start). Deleted messages stay as tombstones (`deleted: true`, `body: null`); "
                "`client_id` is only returned to its sender.",
                path_vars={"conversation_id": ("{{conversation_id}}", "Conversation UUID")},
                query=[("limit", "50", "1–100")],
                optional_query=[("before", "{{message_id}}", "A message id (exclusive)")],
                pre=SKIP_NO_CONVERSATION,
            ),
            Req(
                "chat_edit",
                "Edit message",
                "PATCH",
                "/messages/:message_id",
                "The sender, within **15 minutes** (403 after); `edited_at` is set and the "
                "other side gets `chat_message_updated`.",
                path_vars={"message_id": ("{{message_id}}", "Message UUID")},
                body={"body": "Hi! What is your stop for the BTC long from this morning?"},
                pre=SKIP_NO_CONVERSATION,
            ),
            Req(
                "chat_read",
                "Mark as read",
                "POST",
                "/conversations/:conversation_id/read",
                "Moves your read marker to a message (or to now without a body); markers only "
                'move forward. The other side gets `chat_read` ("seen" ticks).',
                path_vars={"conversation_id": ("{{conversation_id}}", "Conversation UUID")},
                body={"message_id": "{{message_id}}"},
                pre=SKIP_NO_CONVERSATION,
            ),
            Req(
                "chat_get",
                "Get conversation",
                "GET",
                "/conversations/:conversation_id",
                "`other` (the other participant), `my_role`, `can_send` and "
                "`read_only_reason`, `unread`, `last_message`, `other_last_read_at`. 404 if you "
                "are not a participant.",
                path_vars={"conversation_id": ("{{conversation_id}}", "Conversation UUID")},
                pre=SKIP_NO_CONVERSATION,
            ),
            Req(
                "chat_list",
                "List conversations",
                "GET",
                "/conversations",
                "Yours, as subscriber or expert, most recent first.",
            ),
            Req(
                "chat_block",
                "Block conversation",
                "POST",
                "/conversations/:conversation_id/block",
                "Either side: no new messages from anyone until the side that blocked unblocks.",
                path_vars={"conversation_id": ("{{conversation_id}}", "Conversation UUID")},
                pre=SKIP_NO_CONVERSATION,
            ),
            Req(
                "chat_unblock",
                "Unblock conversation",
                "POST",
                "/conversations/:conversation_id/unblock",
                "Only the side that blocked (or an admin).",
                path_vars={"conversation_id": ("{{conversation_id}}", "Conversation UUID")},
                pre=SKIP_NO_CONVERSATION,
            ),
            Req(
                "chat_delete",
                "Delete message",
                "DELETE",
                "/messages/:message_id",
                "The sender. A tombstone stays in the history and the other side gets "
                "`chat_message_updated`. Messages can also be reported (`POST /reports` with "
                '`target_type: "message"`).',
                path_vars={"message_id": ("{{message_id}}", "Message UUID")},
                expect=[204],
                pre=SKIP_NO_CONVERSATION,
            ),
        ],
    ),
    Folder(
        "Expert Studio",
        "The expert side (role `expert`; other roles get 403 and the runner skips this "
        "folder): the public profile, up to 3 active plans and the earnings.\n\n"
        "A new price never changes a running period: a subscription keeps the price it was "
        "bought at and moves to the plan's current price and perks at its next renewal. Plans "
        "are never deleted, only deactivated.",
        [
            Req(
                "expert_profile_put",
                "Update my expert profile",
                "PUT",
                "/me/expert-profile",
                "Created on the first PUT. `bio` is Markdown (≤ 5,000, same input rules as "
                "posts); `markets`: crypto, forex, gold, commodities, stocks, indices; "
                "`languages`: ar, en, fr, de, es, tr. `is_listed: false` hides you from the "
                "directory (still reachable by id).",
                body={
                    "headline": "Swing trader · BTC & gold · 8 years",
                    "bio": "I trade **4h–1d** structure with strict risk: 1% per trade.\n\n"
                    "- Weekly outlook every Sunday\n- Live trade plans in the chat",
                    "markets": ["crypto", "gold"],
                    "languages": ["ar", "en"],
                    "chat_enabled": True,
                    "response_time_hint": "usually within a few hours",
                    "is_listed": True,
                },
                expect=[200, 403],
                tests=EXPERT_PROFILE_TESTS,
            ),
            Req(
                "expert_profile_get",
                "Get my expert profile",
                "GET",
                "/me/expert-profile",
                "404 until created.",
            ),
            Req(
                "plans_create",
                "Create plan",
                "POST",
                "/me/plans",
                "`price` as a decimal string (≤ 100,000), `currency` USD | EUR, `interval` month "
                "| year, `trial_days` 0–30, `perks` (`premium_posts`, `chat`, `signals_feed`). "
                "**At most 3 active plans** (409).",
                body={
                    "name": "Pro monthly",
                    "description": "Premium analyses, chat and my live signals.",
                    "price": "29.00",
                    "currency": "USD",
                    "interval": "month",
                    "trial_days": 7,
                    "perks": {
                        "premium_posts": True,
                        "chat": True,
                        "signals_feed": True,
                    },
                },
                expect=[201],
                captures={"my_plan_id": "id"},
            ),
            Req(
                "plans_list",
                "List my plans",
                "GET",
                "/me/plans",
                "Active and inactive.",
            ),
            Req(
                "plans_update",
                "Update plan",
                "PATCH",
                "/me/plans/:plan_id",
                "Any field except `currency` and `interval`. A new price applies to new "
                "subscriptions and to each subscription's next renewal.",
                path_vars={"plan_id": ("{{my_plan_id}}", "Plan UUID")},
                body={"price": "24.00", "trial_days": 3},
            ),
            Req(
                "experts_earnings",
                "My earnings",
                "GET",
                "/me/earnings",
                "Active subscribers by status, **MRR** (paying subscriptions; yearly prices / 12; "
                "trials excluded), 30-day churn, the last 12 months (gross, platform fee 20 %, "
                "net, refunded) and recent invoices. Subscribers appear by display name only.",
            ),
            Req(
                "experts_subscribers",
                "My subscribers",
                "GET",
                "/me/subscribers",
                "My subscribers, newest first: subscription id, subscriber (display name only, "
                "never the email), plan `{id, name}`, status, price, interval, the current period, "
                "`cancel_at_period_end`, `past_due_since` and `ended_at`. Experts only (403).",
                query=[("limit", "50", "1–100"), ("offset", "0", "")],
                optional_query=[
                    ("status", "active", "trialing | active | past_due | canceled | expired"),
                ],
            ),
            Req(
                "plans_deactivate",
                "Deactivate plan",
                "DELETE",
                "/me/plans/:plan_id",
                "Deactivates the plan (it is never deleted). Existing subscriptions keep "
                "renewing at their price.",
                path_vars={"plan_id": ("{{my_plan_id}}", "Plan UUID")},
                expect=[204],
            ),
        ],
    ),
    Folder(
        "Notifications",
        "The notification inbox, per-event / per-channel preferences, the Telegram link and push "
        "devices (`docs/notifications.md`). JWT only: API keys get 403.\n\n"
        "| `type` | Produced by |\n|---|---|\n"
        "| `signal` | live signal engine, for your activations with `notify: true` (carries your trade plan) |\n"
        "| `backtest_completed` / `backtest_failed` | backtest worker |\n"
        "| `security` | sign-in from a new IP / device, password changed, API key created or revoked, account locked |\n"
        "| `system` | admin broadcast, test messages |\n"
        "| `new_post` / `comment_reply` | someone you follow published / a comment on your post or a reply to yours |\n"
        '| `post_liked` | "N people liked your post": one row per post and day, **in-app only** |\n'
        "| `content_hidden` | moderation hid your post or comment |\n"
        "| `price_alert` | one of your price alerts fired |\n"
        "| `chat_message` | a chat message while you are not looking at the conversation (one external notification per conversation per 5 min) |\n"
        "| `subscription_started` / `_renewed` / `_payment_failed` / `_canceled` | your subscription to an expert |\n"
        "| `new_subscriber` | someone subscribed to your plan (experts) |\n"
        "| `ai_setup` | an AI setup became ARMED on an instrument you follow, or one you took "
        "changed state (carries your size) |\n"
        "| `paper_trade` | paper trading: a limit / stop order filled or rejected, a stop loss or "
        "take profit hit (`data.event`: `order_filled`, `order_rejected`, `stop_loss`, "
        "`take_profit`); push and in-app only by default |\n\n"
        "Every event is stored in the inbox and pushed on the WebSocket as `notification`. "
        "Telegram, email and push follow your preferences: event on for the channel → signal "
        "filters → quiet hours → hourly cap (held deliveries go out later as one digest). A "
        "channel the server has no settings for reports `enabled_on_server: false` and its "
        "deliveries are `skipped`.\n\n"
        "By the time the Collection Runner gets here, the inbox already holds real events from "
        "the folders before (password changed, API key created / revoked, backtest completed).\n\n"
        "The Telegram webhook (`POST /telegram/webhook/{secret}`) is called by Telegram itself, "
        "only in `TELEGRAM_MODE=webhook` behind HTTPS, and is not a client endpoint: the server "
        "uses long polling for now.",
        [
            Req(
                "notif_prefs_get",
                "Get notification preferences",
                "GET",
                "/me/notification-preferences",
                "Created with the defaults on first read: Telegram for signals and system "
                "messages, push for signals, backtests and system messages, email for security "
                "events; no quiet hours, 30 per hour per channel, Arabic.",
            ),
            Req(
                "notif_prefs_put",
                "Update notification preferences",
                "PUT",
                "/me/notification-preferences",
                "The whole document: a missing field takes its default, and a missing matrix "
                "entry keeps the default for that event and channel. `quiet_hours` is local "
                "time in `tz` (`23:00`–`07:00` spans midnight); deliveries held by quiet hours "
                "or by `max_per_hour` are sent later as one digest. `critical` events ignore "
                "both.\n\n"
                "A 422 lists every error with its path in `loc`. **Reset preferences** at the end "
                "of the folder puts the defaults back.",
                body={
                    "matrix": {
                        "signal": {"telegram": True, "email": True, "push": True},
                        "backtest_completed": {"telegram": True},
                    },
                    "min_signal_strength": 0.6,
                    "only_valid_plans": True,
                    "quiet_hours": {
                        "start": "23:00",
                        "end": "07:00",
                        "tz": "Asia/Damascus",
                    },
                    "language": "en",
                    "max_per_hour": {"telegram": 20},
                },
                variants=[
                    Variant(
                        "422 Invalid quiet hours",
                        422,
                        body={
                            "quiet_hours": {
                                "start": "25:00",
                                "end": "07:00",
                                "tz": "Mars/Olympus",
                            },
                            "max_per_hour": {"push": 0},
                        },
                    )
                ],
            ),
            Req(
                "notif_channels",
                "Notification channels",
                "GET",
                "/me/notifications/channels",
                "What each channel can do for you: configured on this server "
                "(`enabled_on_server`), the linked Telegram account, the email address, the "
                "number of push devices. Show a channel with `enabled_on_server: false` as "
                '"not available".',
            ),
            Req(
                "notif_test",
                "Send test notification",
                "POST",
                "/me/notifications/test",
                "A `system` test message on one channel (`in_app`, `telegram`, `email`, "
                "`push`), ignoring preferences, quiet hours and caps. A channel the server has "
                "no settings for gives a `skipped` delivery; Telegram without a linked chat or "
                "push without a device answers 409. The new notification is stored as "
                "`notification_id`.",
                body={"channel": "in_app"},
                expect=[201],
                captures={"notification_id": "notification_id"},
                cost=5,
                variants=[
                    Variant("409 Telegram not linked", 409, body={"channel": "telegram"}),
                    Variant("422 Unknown channel", 422, body={"channel": "sms"}),
                ],
            ),
            Req(
                "notif_list",
                "List notifications",
                "GET",
                "/me/notifications",
                "Your inbox, newest first. `title` and `body` are rendered in your language when "
                "the event is stored; `data` carries the event's details (the signal and your "
                "trade plan, the backtest metrics, the security event).\n\n"
                "Read notifications are deleted after 90 days, unread ones after 180.",
                query=PAGE_QUERY,
                optional_query=[
                    (
                        "type",
                        "security",
                        "signal | backtest_completed | backtest_failed | security | system",
                    ),
                    ("unread", "true", "true = unread only, false = read only"),
                ],
            ),
            Req(
                "notif_unread_count",
                "Unread count",
                "GET",
                "/me/notifications/unread-count",
                "For the bell badge. Live updates arrive on the WebSocket as `notification` "
                "messages.",
            ),
            Req(
                "notif_read",
                "Mark notification as read",
                "POST",
                "/me/notifications/:notification_id/read",
                "Idempotent. Another user's notification answers 404. Push messages carry "
                "`notification_id` in their `data`, so the app can mark them read.",
                path_vars={"notification_id": ("{{notification_id}}", "Notification UUID")},
                expect=[204],
                variants=[
                    Variant(
                        "404 Notification not found",
                        404,
                        path_vars={"notification_id": "00000000-0000-0000-0000-000000000000"},
                    )
                ],
            ),
            Req(
                "notif_read_all",
                "Mark all as read",
                "POST",
                "/me/notifications/read-all",
                "Every unread notification of yours.",
                expect=[204],
            ),
            Req(
                "notif_telegram_link",
                "Get Telegram link code",
                "POST",
                "/me/notifications/telegram/link",
                "A one-time code, valid for 10 minutes. Open `deep_link` in Telegram (or send "
                "`/start <code>` to the bot): the bot links that chat to your account, and "
                "**Notification channels** then shows `telegram.linked: true`. `/stop` in the "
                "bot or **Unlink Telegram** removes the link.\n\n"
                "409 when the server has no bot configured.",
                expect=[200, 409],
            ),
            Req(
                "notif_telegram_unlink",
                "Unlink Telegram",
                "DELETE",
                "/me/notifications/telegram",
                "Idempotent (204 also when nothing was linked). Blocking the bot unlinks "
                "automatically.",
                expect=[204],
            ),
            Req(
                "notif_device_register",
                "Register push device",
                "POST",
                "/me/devices",
                "Registers an FCM registration token for push (Flutter app). Call it on every "
                "app start and whenever FCM rotates the token: **201** the first time, **200** "
                "for a known token (refreshed, and moved to this account if another one had "
                "it). The response never contains the token, only `token_suffix`. "
                "`platform`: `android`, `ios` or `web`.\n\n"
                "Tokens FCM reports as invalid are deleted by the server.",
                body={
                    "token": "postman-demo-fcm-token-{{$timestamp}}",
                    "platform": "android",
                    "app_version": "1.0.0",
                    "locale": "ar",
                },
                expect=[201, 200],
                captures={"device_id": "id"},
                variants=[
                    Variant(
                        "422 Unknown platform",
                        422,
                        body={"token": "postman-demo-fcm-token", "platform": "windows"},
                    )
                ],
            ),
            Req(
                "notif_devices",
                "List push devices",
                "GET",
                "/me/devices",
                "Your registered devices, oldest first.",
            ),
            Req(
                "notif_device_delete",
                "Delete push device",
                "DELETE",
                "/me/devices/:device_id",
                "Call it on sign-out so the device stops receiving your notifications.",
                path_vars={"device_id": ("{{device_id}}", "Device UUID")},
                expect=[204],
                variants=[
                    Variant(
                        "404 Device not found",
                        404,
                        path_vars={"device_id": "00000000-0000-0000-0000-000000000000"},
                    )
                ],
            ),
            Req(
                "notif_delete",
                "Delete notification",
                "DELETE",
                "/me/notifications/:notification_id",
                "Removes it from your inbox (here: the test notification sent above).",
                path_vars={"notification_id": ("{{notification_id}}", "Notification UUID")},
                expect=[204],
            ),
            Req(
                "notif_prefs_reset",
                "Reset preferences",
                "PUT",
                "/me/notification-preferences",
                "An empty document puts every field back to its default (it undoes **Update "
                "notification preferences**).",
                body={},
            ),
        ],
    ),
    Folder(
        "Admin",
        "Admin-only endpoints (role `admin`; everyone else gets 403). Authenticated with "
        "`{{admin_access_token}}`, obtained automatically from `admin_email` / "
        "`admin_password`.\n\n"
        "> ⚠️ On the production environment these requests change real data (roles, "
        "instruments, candles). Review the body before sending.",
        [
            Folder(
                "Users",
                "User management.",
                [
                    Req(
                        "admin_users",
                        "List users",
                        "GET",
                        "/admin/users",
                        "Filter by `role`, `is_active` or e-mail (`q`). The first match is stored as "
                        "`target_user_id`.",
                        auth="admin",
                        query=[
                            ("limit", "20", "1–100"),
                            ("offset", "0", ""),
                            ("q", "{{user_email}}", "E-mail contains"),
                        ],
                        optional_query=[
                            ("role", "trader", "trader | analyst | expert | admin"),
                            ("is_active", "true", ""),
                        ],
                        captures={"target_user_id": "items.0.id"},
                    ),
                    Req(
                        "admin_user_role",
                        "Change user role",
                        "PATCH",
                        "/admin/users/:user_id/role",
                        "Takes effect on existing tokens at once (the role is read from the "
                        "database on every request). Admins cannot demote themselves.",
                        auth="admin",
                        path_vars={"user_id": ("{{target_user_id}}", "User UUID")},
                        body={"role": "analyst"},
                        variants=[
                            Variant(
                                "422 Unknown role",
                                422,
                                body={"role": "superuser"},
                            )
                        ],
                    ),
                    Req(
                        "admin_user_status",
                        "Activate / deactivate user",
                        "PATCH",
                        "/admin/users/:user_id/status",
                        "An inactive user gets 403 on every request and cannot log in. Admins "
                        "cannot deactivate themselves.",
                        auth="admin",
                        path_vars={"user_id": ("{{target_user_id}}", "User UUID")},
                        body={"is_active": True},
                    ),
                ],
            ),
            Folder(
                "Market Data",
                "Instrument catalogue, candle ingestion (backfill scripts, collectors) and the "
                "economic calendar (live refresh, CSV history import).",
                [
                    Req(
                        "admin_instrument_create",
                        "Create instrument",
                        "POST",
                        "/admin/instruments",
                        "`symbol` + `source` are unique. `BASE/QUOTE` symbols derive "
                        "`base_asset` / `quote_asset`; other symbols must send both.\n\n"
                        "Contract specs are optional (null = unknown): `contract_size` (units "
                        "per lot), `tick_size`, `lot_step`, `min_lot`, `max_lot`, "
                        "`quote_currency` (P&L currency, default `quote_asset`), `margin_rate` "
                        "(0–1, 0.01 = 1:100), `price_basis` (`bid` | `mid` | `last`) and "
                        "`session_calendar` (IANA `tz`, `week_open` / `week_close`, "
                        "`daily_breaks`, `holidays`) and `cost_per_unit` (fixed round-trip trading "
                        "cost per unit of quantity in price units, e.g. 0.25 for XAU/USD; "
                        "backtests and sizing then use it instead of `fee_bps` / "
                        "`slippage_bps`). Specs sent here get `spec_source` = `manual`.",
                        auth="admin",
                        body={
                            "symbol": "PM{{$timestamp}}/USDT",
                            "source": "postman",
                            "market": "crypto",
                            "price_precision": 2,
                            "quantity_precision": 6,
                            "is_active": True,
                            "contract_size": 1.0,
                            "tick_size": 0.01,
                            "lot_step": 0.000001,
                            "min_lot": 0.000001,
                            "max_lot": 1000.0,
                            "price_basis": "last",
                            "cost_per_unit": 0.02,
                            "session_calendar": {
                                "tz": "UTC",
                                "daily_breaks": [{"start": "23:55", "end": "00:05"}],
                                "holidays": [{"name": "Maintenance", "date": "2026-12-25"}],
                            },
                        },
                        expect=[201],
                        captures={"admin_instrument_id": "id"},
                        variants=[
                            Variant(
                                "422 Assets required",
                                422,
                                body={
                                    "symbol": "AAPL",
                                    "source": "nasdaq",
                                    "market": "stock",
                                },
                            ),
                            Variant(
                                "422 min_lot above max_lot",
                                422,
                                body={
                                    "symbol": "PM{{$timestamp}}/USDT",
                                    "source": "postman",
                                    "market": "crypto",
                                    "min_lot": 10,
                                    "max_lot": 1,
                                },
                            ),
                        ],
                    ),
                    Req(
                        "admin_instrument_update",
                        "Update instrument",
                        "PATCH",
                        "/admin/instruments/:instrument_id",
                        "Precisions, assets, `is_active` and the contract specs (see Create). "
                        "Changing any spec sets `spec_source` to `manual`; send null to clear a "
                        "spec. Here: sets a margin rate and deactivates the instrument created "
                        "above (it disappears from charts and live feeds).",
                        auth="admin",
                        path_vars={
                            "instrument_id": (
                                "{{admin_instrument_id}}",
                                "Instrument UUID",
                            )
                        },
                        body={"price_precision": 4, "margin_rate": 0.5, "is_active": False},
                    ),
                    Req(
                        "admin_candles_upsert",
                        "Upsert 1m candles",
                        "POST",
                        "/admin/instruments/:instrument_id/candles",
                        "Bulk upsert of **1m** candles (max 5,000 per request). `ts` (alias "
                        "`time`) is the UTC minute start, ISO 8601 or unix seconds. Old batches "
                        "also refresh the higher-timeframe aggregates; recent candles are pushed "
                        "to WebSocket subscribers. Optional per candle: `spread` (price units), "
                        "`source` (e.g. `fxpro_ctrader`, `binance`) and `received_at` (default: "
                        "now).",
                        auth="admin",
                        path_vars={
                            "instrument_id": (
                                "{{admin_instrument_id}}",
                                "Instrument UUID",
                            )
                        },
                        body={
                            "candles": [
                                {
                                    "ts": "{{candle_ts_0}}",
                                    "open": 100.0,
                                    "high": 101.5,
                                    "low": 99.8,
                                    "close": 101.2,
                                    "volume": 12.5,
                                    "trades": 41,
                                    "spread": 0.02,
                                    "source": "postman",
                                },
                                {
                                    "ts": "{{candle_ts_1}}",
                                    "open": 101.2,
                                    "high": 102.0,
                                    "low": 100.9,
                                    "close": 101.7,
                                    "volume": 9.1,
                                    "trades": 33,
                                },
                                {
                                    "ts": "{{candle_ts_2}}",
                                    "open": 101.7,
                                    "high": 101.9,
                                    "low": 100.4,
                                    "close": 100.6,
                                    "volume": 15.0,
                                    "trades": 52,
                                },
                            ]
                        },
                        pre=CANDLES_NOW,
                        variants=[
                            Variant(
                                "422 Invalid candle",
                                422,
                                body={
                                    "candles": [
                                        {
                                            "ts": "2026-10-16T10:00:30Z",
                                            "open": 1,
                                            "high": 0.5,
                                            "low": 1,
                                            "close": 1,
                                            "volume": 1,
                                        }
                                    ]
                                },
                            )
                        ],
                    ),
                    Req(
                        "admin_calendar_refresh",
                        "Refresh economic calendar now",
                        "POST",
                        "/admin/calendar/refresh",
                        "Fetches the ForexFactory week now (one request), whatever the interval "
                        "(`CALENDAR_FETCH_INTERVAL_MINUTES`, default 240), and stores the new "
                        "versions. `status`: `ok`, `not_modified`, `blocked` (429/403, starts a "
                        "back-off), `backoff` (still backing off, with `until`), `error`, "
                        "`locked` (a fetch is already running) or `disabled`. The last success, "
                        "error and back-off are in **System status** → `calendar`.",
                        auth="admin",
                    ),
                    Req(
                        "admin_calendar_import",
                        "Import economic calendar CSV",
                        "POST",
                        "/admin/calendar/import",
                        "Loads calendar history from a CSV sent as the multipart field `file` "
                        "(UTF-8, header row first, at most 50 MB; 413 above). Same import as "
                        "`scripts/load_calendar_csv.py`: idempotent (a second upload inserts "
                        "nothing), read in batches, never held in memory.\n\n"
                        "* `tz`: timezone of the CSV times (required unless the times carry "
                        "offsets). The Kaggle ForexFactory export is `America/New_York`.\n"
                        "* `from`: skip rows before this date (default 2018-01-01).\n"
                        "* `source`: `forexfactory_kaggle` (default) or `manual`.\n"
                        "* `map`: column mapping `field=Column,…` (e.g. `title=Name`); "
                        "`date_format` for unusual dates.\n"
                        "* `dry_run=true` parses and reports without writing.\n\n"
                        "The response counts rows read, versions inserted / unchanged, skipped "
                        "rows by reason (with examples) and shows the first parsed rows. The "
                        "file is `docs/postman/samples/calendar_history_sample.csv`: run Newman "
                        "with `--working-dir docs/postman`, or pick the file in Postman.",
                        auth="admin",
                        query=[
                            ("tz", "America/New_York", "IANA timezone of the CSV times"),
                            ("from", "2018-01-01", "skip rows before this date"),
                            ("dry_run", "false", "true: parse and report only"),
                        ],
                        optional_query=[
                            ("source", "forexfactory_kaggle", "forexfactory_kaggle | manual"),
                            ("map", "title=Event", "field=Column,…"),
                            ("date_format", "%Y-%m-%d", "strptime format of the date column"),
                        ],
                        files=[
                            (
                                "file",
                                "samples/calendar_history_sample.csv",
                                "the CSV (UTF-8, header row first)",
                            )
                        ],
                        variants=[
                            Variant(
                                "422 Unknown time zone",
                                422,
                                query={"tz": "Mars/Olympus_Mons"},
                            )
                        ],
                    ),
                ],
            ),
            Folder(
                "cTrader Feed",
                "The live XAU/USD feed from the cTrader Open API (FxPro; `docs/ctrader-feed.md`): "
                "its status, linking the cTrader account by OAuth (view-only scope `accounts`), "
                "choosing the trader account and a long backfill of M1 bars. Tokens are stored "
                "encrypted and **never returned**. The feed ships disabled "
                "(`CTRADER_ENABLED=false`): until the app credentials are set and an account is "
                "linked, Connect and Choose account answer 409.\n\n"
                "Linking: send **Connect**, open its `url` in a browser and approve; "
                "cTrader sends you back to **OAuth callback** with `?code=&state=`. When the "
                "redirect cannot reach the server, paste the code into **Link with a code** "
                "(it lives one minute).",
                [
                    Req(
                        "admin_feed_status",
                        "cTrader feed status",
                        "GET",
                        "/admin/feeds/ctrader",
                        "`enabled`, `env` (demo/live), `symbol`, `instrument`, whether the app "
                        "credentials are set (`app_credentials`), the `redirect_uri` to register "
                        "in the cTrader app, `linked` and the `link` (account, accounts the token "
                        "sees, scope, linked/refreshed time, token expiry), what the running "
                        "feed reports (`state`, `connected`, `last_tick_at`, `last_bar`, "
                        "`reconnects_24h`, `last_error`, `updated_at`) and the last manual "
                        "`backfill`. Never the tokens. Also in System status (`feeds.ctrader`).",
                        auth="admin",
                    ),
                    Req(
                        "admin_feed_connect",
                        "Connect cTrader account",
                        "GET",
                        "/admin/feeds/ctrader/connect",
                        "The cTrader authorization URL to open (`url`, scope "
                        "`accounts`: view only) with a one-time `state` valid 10 minutes and the "
                        "`redirect_uri` it returns to (register it in the cTrader app first). "
                        "409 when `CTRADER_CLIENT_ID` / `CTRADER_CLIENT_SECRET` are not set on "
                        "the server (the saved example).",
                        auth="admin",
                        expect=[200, 409],
                    ),
                    Req(
                        "admin_feed_callback",
                        "OAuth callback (cTrader redirect)",
                        "GET",
                        "/admin/feeds/ctrader/callback",
                        "Where cTrader sends the admin's browser back with `?code=&state=`. **No "
                        "JWT**: the one-time `state` issued by Connect authorises it. Exchanges "
                        "the code, stores the tokens encrypted, lists the accounts and chooses "
                        "one when it can. 400: unknown or expired state, no code, or cTrader "
                        "answered `?error=`; 502: cTrader refused the code. You normally never "
                        "send this by hand.",
                        auth="none",
                        query=[
                            ("code", "authorization-code-from-ctrader", "From the redirect"),
                            ("state", "state-from-connect", "From Connect"),
                        ],
                        expect=[200, 400],
                        variants=[
                            Variant(
                                "400 cTrader answered an error",
                                400,
                                query={"code": "", "state": "", "error": "access_denied"},
                            )
                        ],
                    ),
                    Req(
                        "admin_feed_code",
                        "Link with a code",
                        "POST",
                        "/admin/feeds/ctrader/code",
                        "The same as the callback for a code pasted by hand (when the redirect "
                        "cannot reach the server, or came back without state). The code lives "
                        "one minute; the state must be one Connect issued (400 otherwise).",
                        auth="admin",
                        body={
                            "code": "authorization-code-from-ctrader",
                            "state": "state-from-connect",
                        },
                        expect=[200, 400],
                        variants=[
                            Variant(
                                "422 Empty code",
                                422,
                                body={"code": "", "state": "state-from-connect"},
                            )
                        ],
                    ),
                    Req(
                        "admin_feed_account",
                        "Choose cTrader account",
                        "PATCH",
                        "/admin/feeds/ctrader",
                        "Choose the trader account to stream: one of the linked token's "
                        "`link.accounts` (422 otherwise). Restart `feed-ctrader` afterwards. "
                        "`CTRADER_ACCOUNT_ID`, when set on the server, wins. 409 when no account "
                        "is linked (the saved example).",
                        auth="admin",
                        body={"account_id": 12345678},
                        expect=[200, 409],
                        variants=[
                            Variant("422 Invalid account id", 422, body={"account_id": 0}),
                        ],
                    ),
                    Req(
                        "admin_feed_backfill",
                        "Backfill cTrader bars",
                        "POST",
                        "/admin/feeds/ctrader/backfill",
                        "Backfill M1 bars for `[from, to]` (time zone required, at most 400 "
                        "days, `to` capped at now) as a background task, a day per request; a "
                        "bar built live (with a spread) is never overwritten. Answers 202 with "
                        "the `task_id`, the range and its length in `days`; progress is in the "
                        "status (`backfill`). The task fails when no account is linked, or while "
                        "the live feed is running on the same account.\n\n"
                        "> On production this starts a real backfill against cTrader.",
                        auth="admin",
                        body={"from": "2026-10-01T00:00:00Z", "to": "2026-10-02T00:00:00Z"},
                        expect=[202],
                        variants=[
                            Variant(
                                "422 from after to",
                                422,
                                body={"from": "2026-10-02T00:00:00Z", "to": "2026-10-01T00:00:00Z"},
                            ),
                            Variant(
                                "422 More than 400 days",
                                422,
                                body={"from": "2025-01-01T00:00:00Z", "to": "2026-10-01T00:00:00Z"},
                            ),
                        ],
                    ),
                ],
            ),
            Folder(
                "API Keys & Rate Limits",
                "Every user's keys, rate-limit monitoring and the system status.",
                [
                    Req(
                        "admin_keys",
                        "List all API keys",
                        "GET",
                        "/admin/api-keys",
                        "All keys with `user_id` and `owner_email`.",
                        auth="admin",
                        query=[("limit", "50", "1–100"), ("offset", "0", "")],
                        optional_query=[
                            ("user_id", "{{target_user_id}}", "Owner"),
                            ("revoked", "false", ""),
                        ],
                        captures={"admin_api_key_id": "items.0.id"},
                    ),
                    Req(
                        "admin_key_revoke",
                        "Revoke any API key",
                        "DELETE",
                        "/admin/api-keys/:key_id",
                        "Revokes another user's key (e.g. a leaked one); its open WebSocket "
                        "connections are closed at once. Points at `api_key_id` "
                        "(the key created in **API Keys**, already revoked there), so running the "
                        "collection never revokes someone else's key by accident.",
                        auth="admin",
                        path_vars={"key_id": ("{{api_key_id}}", "API key UUID")},
                        expect=[204],
                        variants=[
                            Variant(
                                "404 API key not found",
                                404,
                                path_vars={"key_id": "00000000-0000-0000-0000-000000000000"},
                            )
                        ],
                    ),
                    Req(
                        "admin_rate_limits",
                        "Rate-limit stats",
                        "GET",
                        "/admin/rate-limits/stats",
                        "429s of the last hour by tier and route group (all API processes, from "
                        "Redis), and requests let through while Redis was unreachable (this "
                        "process only).",
                        auth="admin",
                    ),
                    Req(
                        "admin_realtime",
                        "WebSocket hub stats",
                        "GET",
                        "/admin/realtime/stats",
                        "Connections, subscriptions and message counters of the WebSocket hub of "
                        "the API process that serves the request.",
                        auth="admin",
                    ),
                    Req(
                        "admin_system_status",
                        "System status",
                        "GET",
                        "/admin/system/status",
                        "The operations view in one call: version, uptime and the public HTTPS name "
                        "(`public_hostname`, null when unset), database (size, "
                        "connections, migration, slowest queries when `pg_stat_statements` is "
                        "installed), Redis, Celery (queue lengths, live workers, last run of each "
                        "scheduled task), market data freshness per active instrument, the "
                        "data-quality report of every monitored instrument (`data_quality`), "
                        "the economic-calendar refresh (`calendar`: last success, last error, "
                        "back-off, stored rows), the AI alert outbox (`ai_alerts`: rows per "
                        "status, oldest pending in seconds, `grades_enabled`: whether follows' `min_grade` "
                        "is applied, false in v1), the periodic AI evaluation "
                        "(`ai_evaluate`: enabled, each profile's decision timeframe, instruments and "
                        "bars (`profile_settings`), the last run of every instrument and profile "
                        "with status, reason, duration, request size and bars sent, counts of "
                        "the last 24 h, the last contract error, and `volatility`: the last "
                        "stored day and the last status received), the cTrader live feed (`feeds.ctrader`: "
                        "enabled, linked, connected, last tick and bar, reconnects, token expiry, "
                        "last error; never the tokens), chart image analysis (`chart_analysis`: "
                        "enabled or why not, model, prompt version, and per status of the last 24 h "
                        "the count, tokens and mean latency), "
                        "WebSocket "
                        "clients summed over every API process (each reports every 30 s), "
                        "notification channels, unhandled errors in "
                        "the last hour and the last daily summary.",
                        auth="admin",
                    ),
                ],
            ),
            Folder(
                "AI Engine",
                "What the backend stored from ai-service (`docs/ai-contract.md`): trade setups "
                "with their state events, and the model registry. Read-only for setups; the "
                "backend writes them from each evaluate response. User-facing reads come later. "
                "Also the resolver that scores strategy signals for Predictions.",
                [
                    Req(
                        "admin_ai_setups",
                        "List AI setups",
                        "GET",
                        "/admin/ai/setups",
                        "Newest first. A setup is one trade idea of the engine: direction, entry, "
                        "stop (`sl`), target (`tp`), `probability`, expected value in R (`ev_r`, "
                        "`ev_r_lower`), `grade`, validity window, `exit_type` (`target`, or for "
                        "`gold_levels` `trailing` / `time` with `tp` null), `exit_reason`, "
                        "`exit_label` and its `state` (DEVELOPING → "
                        "ARMED → ACTIVE → CLOSED, or EXPIRED / INVALIDATED). `realized_r` is set "
                        "once it closes; the strategy, model and features versions that produced "
                        "it are kept. While ai-service runs the rules alone (v1, no model: "
                        "`model_version` null), `probability`, `ev_r`, `ev_r_lower` and `grade` "
                        'are null and alerts read "Probability n/a". The first one is stored as '
                        "`ai_setup_id`.",
                        auth="admin",
                        query=[("limit", "50", "1–200")],
                        optional_query=[
                            (
                                "state",
                                "ARMED",
                                "DEVELOPING | ARMED | ACTIVE | CLOSED | EXPIRED | INVALIDATED",
                            ),
                            ("instrument_id", "{{instrument_id}}", "Instrument UUID"),
                        ],
                        captures={"ai_setup_id": "0.setup_id"},
                        variants=[
                            Variant(
                                "422 Unknown state",
                                422,
                                query={"limit": "50", "state": "OPEN"},
                            )
                        ],
                    ),
                    Req(
                        "admin_ai_setup",
                        "Get AI setup",
                        "GET",
                        "/admin/ai/setups/:setup_id",
                        "A setup with its `evidence`, `features`, the payload exactly as "
                        "ai-service last returned it (`last_payload`), every state event, "
                        "oldest first (`from_state` null: the setup appeared; `reason` and "
                        "`realized_r` on the move that closed it; `sl_moved` events, same state, "
                        "carry the new `sl`), its stop moves (`sl_history`), the stored per-user "
                        "sizes "
                        "(`sizes`), how many users took it (`takes_count`) and its alerts "
                        "(`outbox`, oldest first).",
                        auth="admin",
                        path_vars={"setup_id": ("{{ai_setup_id}}", "From the setups list")},
                        pre=SKIP_NO_AI_SETUP,
                        variants=[
                            Variant(
                                "200 Setup with a trailing stop (gold_levels)",
                                200,
                                path_vars={"setup_id": GOLD_LEVELS_SETUP_ID},
                            ),
                            Variant(
                                "404 Setup not found",
                                404,
                                path_vars={"setup_id": "unknown-setup"},
                            ),
                        ],
                    ),
                    Req(
                        "admin_ai_outbox",
                        "List AI alert outbox",
                        "GET",
                        "/admin/ai/outbox",
                        "The AI setup alerts, newest first: one row per setup state change "
                        "(DEVELOPING excepted), written with the change and sent by the "
                        "`ai_alerts.dispatch` task to followers (ARMED) and takers (later "
                        "states), plus the `ai_setups` WebSocket topic. `status`: `pending` "
                        "(due at `next_attempt_at`), `done`, `skipped` (`last_error` says why, "
                        "e.g. an ARMED alert older than `AI_ALERTS_MAX_AGE_SECONDS`) or "
                        "`failed` after `AI_ALERTS_MAX_ATTEMPTS`. The first row is stored as "
                        "`ai_outbox_id`.",
                        auth="admin",
                        query=[("limit", "50", "1–200"), ("offset", "0", "")],
                        optional_query=[("status", "failed", "pending | done | skipped | failed")],
                        captures={"ai_outbox_id": "items.0.id"},
                        variants=[
                            Variant(
                                "422 Unknown status",
                                422,
                                query={"limit": "50", "offset": "0", "status": "sent"},
                            )
                        ],
                    ),
                    Req(
                        "admin_ai_outbox_retry",
                        "Retry AI alert",
                        "POST",
                        "/admin/ai/outbox/:row_id/retry",
                        "Puts a `failed` alert back to `pending`, due now (`attempts` kept), and "
                        "starts a dispatch. 409 when the row is not `failed` (sending it twice "
                        "gives 409 the second time).",
                        auth="admin",
                        path_vars={"row_id": ("{{ai_outbox_id}}", "From the outbox list")},
                        expect=[200, 409],
                        pre=SKIP_NO_OUTBOX_ROW,
                        variants=[
                            Variant(
                                "404 Outbox row not found",
                                404,
                                path_vars={"row_id": "999999999"},
                            )
                        ],
                    ),
                    Req(
                        "admin_ai_models",
                        "List AI models",
                        "GET",
                        "/admin/ai/models",
                        "The model registry, newest first, with training window, data hash, "
                        "metrics and notes; the one model in use has `is_active: true`. A model "
                        "named in an evaluate response is registered automatically.",
                        auth="admin",
                    ),
                    Req(
                        "admin_ai_model_register",
                        "Register AI model",
                        "POST",
                        "/admin/ai/models",
                        "Registers a model as **inactive**, or updates the description of a known "
                        "`model_id` (letters, digits, `.`, `_`, `:`, `-`). Stored as "
                        "`ai_model_id`.",
                        auth="admin",
                        body={
                            "model_id": "postman-demo-model",
                            "training_from": "2018-01-01T00:00:00Z",
                            "training_to": "2026-09-30T00:00:00Z",
                            "data_hash": "sha256:5f2c0e",
                            "metrics": {"auc": 0.61, "brier": 0.231, "ev_r_test": 0.18},
                            "notes": "Registered from Postman.",
                        },
                        captures={"ai_model_id": "model_id"},
                        variants=[
                            Variant(
                                "422 Invalid model_id",
                                422,
                                body={"model_id": "my model!"},
                            )
                        ],
                    ),
                    Req(
                        "admin_ai_model_activate",
                        "Activate AI model",
                        "POST",
                        "/admin/ai/models/:model_id/activate",
                        "Makes this model the only active one (every other one is deactivated).\n\n"
                        "> ⚠️ On production this switches the model the engine reports as in use: "
                        "set `model_id` to the model you mean.",
                        auth="admin",
                        path_vars={"model_id": ("{{ai_model_id}}", "From Register AI model")},
                        variants=[
                            Variant(
                                "404 Model not found",
                                404,
                                path_vars={"model_id": "unknown-model"},
                            )
                        ],
                    ),
                    Req(
                        "admin_predictions_resolver",
                        "Prediction resolver status",
                        "GET",
                        "/admin/predictions/resolver",
                        "The `predictions.resolve_signals` beat task (maintenance queue, every "
                        "`PREDICTION_RESOLVE_INTERVAL_SECONDS`): the settings in use "
                        "(`horizon_bars`, `batch`, `interval_seconds`), its last run (`last_run_at`, "
                        "`last_status`, `last_resolved`, `last_gaps`, `last_waiting` for the market "
                        "to reopen, `last_duration_ms`, `last_error` and `last_error_at`), "
                        "`backlog` (signals without an outcome) and `resolved_total`.",
                        auth="admin",
                    ),
                ],
            ),
            Folder(
                "News & Moderation",
                "News sources and the report queue of the community.",
                [
                    Req(
                        "admin_news_source",
                        "Update news source",
                        "PATCH",
                        "/admin/news/sources/:source_id",
                        "Enable or disable a source and change how often an RSS feed is fetched "
                        "(5–1440 minutes). A disabled RSS source is not fetched; a disabled `api` "
                        "source refuses ingested items. Existing articles stay listed. Here: the "
                        "first source of **News → List news sources**, kept active at the default "
                        "15 minutes.",
                        auth="admin",
                        path_vars={"source_id": ("{{news_source_id}}", "News source UUID")},
                        body={"is_active": True, "fetch_interval_minutes": 15},
                        variants=[
                            Variant(
                                "422 Interval out of range",
                                422,
                                body={"fetch_interval_minutes": 2},
                            )
                        ],
                    ),
                    Req(
                        "admin_news_comment_moderate",
                        "Moderate news comment",
                        "POST",
                        "/admin/news/comments/:comment_id/moderate",
                        "`hidden: true` hides a comment on an article: only its author (who sees "
                        '`status: "hidden"`) and admins still see it, and it leaves '
                        "`comments_count`. `hidden: false` publishes it again. Here: the comment of "
                        "**News → Comment on article**, hidden and then (the example below) "
                        "published again.",
                        auth="admin",
                        path_vars={"comment_id": NEWS_COMMENT_ID},
                        body={"hidden": True},
                        expect=[204],
                        pre=SKIP_NO_NEWS_COMMENT,
                        variants=[
                            Variant("204 Publish again", 204, body={"hidden": False}),
                            Variant(
                                "404 Comment not found",
                                404,
                                path_vars={"comment_id": "00000000-0000-0000-0000-000000000000"},
                            ),
                        ],
                    ),
                    Req(
                        "admin_reports",
                        "List reports",
                        "GET",
                        "/admin/reports",
                        "Newest first, with the reporter, an excerpt of the reported content and "
                        "the number of open reports on it.",
                        auth="admin",
                        query=[
                            ("status", "open", "open | resolved | all"),
                            ("limit", "50", "1–100"),
                            ("offset", "0", ""),
                        ],
                    ),
                    Req(
                        "admin_report_resolve",
                        "Resolve report",
                        "POST",
                        "/admin/reports/:report_id/resolve",
                        "`hide`: the post or comment disappears for everyone but its author, who "
                        "gets a `content_hidden` notification (with `note` as the reason); "
                        "`dismiss`: no change. Every open report on the same content is resolved. "
                        "409 if already resolved. Points at the report made in **Community → "
                        "Report post**, and dismisses it (409 on a repeated run: reporting the "
                        "same post again returns the first, resolved report).",
                        auth="admin",
                        path_vars={"report_id": ("{{report_id}}", "Report UUID")},
                        body={
                            "action": "dismiss",
                            "note": "Opinion, not a scam: no action.",
                        },
                        expect=[200, 409],
                        pre=SKIP_NO_REPORT,
                        variants=[
                            Variant(
                                "409 Already resolved",
                                409,
                            )
                        ],
                    ),
                ],
            ),
            Folder(
                "Subscriptions & Chat",
                "Subscriptions, demo payments and conversations.",
                [
                    Req(
                        "admin_subscriptions",
                        "List subscriptions",
                        "GET",
                        "/admin/subscriptions",
                        "Every subscription with subscriber, expert, status and period.",
                        auth="admin",
                        query=[("limit", "50", "1–100"), ("offset", "0", "")],
                        optional_query=[
                            (
                                "status",
                                "active",
                                "trialing | active | past_due | canceled | expired",
                            ),
                            ("expert_id", "{{expert_id}}", ""),
                            ("user_id", "{{user_id}}", ""),
                        ],
                    ),
                    Req(
                        "admin_payment_stats",
                        "Payment stats",
                        "GET",
                        "/admin/payments/stats",
                        "Invoices per status (count, amount), platform fees, subscriptions per "
                        "status and MRR across experts.",
                        auth="admin",
                    ),
                    Req(
                        "admin_fast_forward",
                        "Fast-forward subscription (demo)",
                        "POST",
                        "/admin/subscriptions/:subscription_id/fast-forward",
                        "**Demo only**, to show renewals without waiting a month: `period_end` "
                        "ends the current period now and processes it like the hourly task "
                        "(renewal, failed payment or cancel); `grace_end` ends the grace period "
                        "of a `past_due` one. 403 in production unless `PAYMENT_DEMO_TOOLS=true`. "
                        "Points at the subscription of **Experts & Subscriptions**.",
                        auth="admin",
                        path_vars={
                            "subscription_id": (
                                "{{subscription_id}}",
                                "Subscription UUID",
                            )
                        },
                        body={"to": "period_end"},
                        expect=[200, 403],
                        pre=SKIP_NO_SUBSCRIPTION,
                    ),
                    Req(
                        "admin_refund",
                        "Refund invoice",
                        "POST",
                        "/admin/invoices/:invoice_id/refund",
                        "A paid invoice becomes `refunded` and its subscription ends **now** "
                        "(`canceled`, the subscriber is notified). 409 if the invoice is not "
                        "paid. Points at the invoice of **Experts & Subscriptions → My "
                        "subscriptions**, so a later run can subscribe again.",
                        auth="admin",
                        path_vars={"invoice_id": ("{{invoice_id}}", "Invoice UUID")},
                        expect=[200, 409],
                        pre=SKIP_NO_INVOICE,
                        variants=[
                            Variant(
                                "404 Invoice not found",
                                404,
                                path_vars={"invoice_id": "00000000-0000-0000-0000-000000000000"},
                            )
                        ],
                    ),
                    Req(
                        "admin_conversations",
                        "List conversations",
                        "GET",
                        "/admin/conversations",
                        "E.g. `status=blocked`. Admins read any conversation through the normal "
                        "chat endpoints (read-only).",
                        auth="admin",
                        query=[("limit", "50", "1–100"), ("offset", "0", "")],
                        optional_query=[("status", "blocked", "open | closed | blocked")],
                    ),
                ],
            ),
            Folder(
                "Notifications",
                "Broadcasts and delivery monitoring.",
                [
                    Req(
                        "admin_notif_broadcast",
                        "Broadcast notification",
                        "POST",
                        "/admin/notifications/broadcast",
                        "A `system` notification to every active user, or only to `roles`, sent "
                        "in batches by a background task (202 with the number of recipients). "
                        "Sending the same `id` again creates nothing new.\n\n"
                        '> ⚠️ Here limited to `roles: ["admin"]`: remove `roles` to reach every '
                        "user.",
                        auth="admin",
                        body={
                            "title": "Scheduled maintenance",
                            "body": "The platform will be unavailable on Saturday from 02:00 to 02:30 (Damascus time).",
                            "severity": "warning",
                            "roles": ["admin"],
                        },
                        expect=[202],
                        variants=[
                            Variant(
                                "422 Empty title",
                                422,
                                body={"title": "", "body": "…", "severity": "urgent"},
                            )
                        ],
                    ),
                    Req(
                        "admin_notif_stats",
                        "Notification stats",
                        "GET",
                        "/admin/notifications/stats",
                        "Last 24 h: deliveries per channel and status, the circuit breaker of "
                        "each channel (open for 5 minutes after 5 consecutive failures), "
                        "deliveries held by quiet hours / caps / an open circuit, and the "
                        "length of the `notifications` queue.",
                        auth="admin",
                    ),
                ],
            ),
            Folder(
                "WhatsApp Codes (OTP)",
                "LightOTP, which sends the WhatsApp one-time codes (`docs/otp.md`): the settings "
                "and the delivery status of a sent code. The key is never returned.",
                [
                    Req(
                        "admin_otp_status",
                        "OTP status",
                        "GET",
                        "/admin/otp/status",
                        "Whether `LIGHTOTP_TOKEN` is set on the server (`configured`), the "
                        "LightOTP `base_url` and template `language`, and the code settings: "
                        "`code_length`, `ttl_seconds`, `max_attempts`, `resend_seconds`, "
                        "`per_phone_per_hour`. The key itself is never returned.",
                        auth="admin",
                    ),
                    Req(
                        "admin_otp_message",
                        "OTP message delivery status",
                        "GET",
                        "/admin/otp/messages/:message_id",
                        "LightOTP's delivery status of a sent code: `message_status` (`Pending`, "
                        "`Sent`, `Delivered`, `Read`, `Failed`, `Deleted`), `to_phone_e164`, "
                        "`created_at` and, when it failed, `failure_code`, `failure_title`, "
                        "`failure_reason`, `failed_at`. The message id is in the backend log "
                        'line "WhatsApp code sent". 404 `message_not_found`, 503 '
                        "`otp_not_configured` / `otp_unavailable`.",
                        auth="admin",
                        path_vars={"message_id": ("{{otp_message_id}}", "From the backend log")},
                        pre=SKIP_NO_OTP_MESSAGE,
                        variants=[
                            Variant(
                                "404 Message not found",
                                404,
                                path_vars={"message_id": "unknown-message"},
                            ),
                        ],
                    ),
                ],
            ),
        ],
        auth="admin",
    ),
]

# Documented in the collection but not executable as HTTP requests (Postman collection format
# v2.1 cannot store WebSocket requests): rendered as the "Realtime (WebSocket)" folder text.
WEBSOCKET_DOC = """Live candles, signals and user notifications over **one** WebSocket connection. \
Postman collections (v2.1) cannot store WebSocket requests: open **New → WebSocket** in Postman \
and use the URL and messages below. Full protocol: `docs/websocket.md`.

### Connect

```
{{ws_url}}/ws/market?token={{access_token}}     # user (access JWT)
{{ws_url}}/ws/market?api_key={{api_key}}        # external program (key with the `stream` scope)
```

Invalid/expired credentials: the server accepts, then closes with **4401**. Refresh the token \
and reconnect. Open sockets are re-checked on every heartbeat and at once when the API key is \
revoked (or loses `stream`), the user is deactivated or deleted, logs out (that session only), \
changes the password or a stolen refresh token is detected (every login socket; API-key sockets \
stay): `error` `auth_revoked` (message = the reason, e.g. `session ended`, `user not found`), \
then **4401**. A topic the role or key scopes no longer allow is dropped with \
`unsubscribed` + `reason: "forbidden"`.

### Client → server (JSON text frames, max 4 KB)

```json
{"op": "subscribe",   "topic": "candles", "instrument_id": "{{instrument_id}}", "timeframe": "1m"}
{"op": "unsubscribe", "topic": "candles", "instrument_id": "{{instrument_id}}", "timeframe": "1m"}
{"op": "subscribe",   "topic": "signals", "instrument_id": "{{instrument_id}}"}
{"op": "subscribe",   "topic": "news"}                                    # every new article
{"op": "subscribe",   "topic": "news", "instrument_id": "{{instrument_id}}"}  # articles tagged with it
{"op": "subscribe",   "topic": "chat", "conversation_id": "{{conversation_id}}"}  # participants and admins
{"op": "subscribe",   "topic": "ai_setups", "instrument_id": "{{instrument_id}}"}  # AI setup state changes
{"op": "subscribe",   "topic": "apex"}                                    # GOLD APEX live frames
{"op": "typing",      "conversation_id": "{{conversation_id}}"}               # while the user types, ≤ 1 per 3 s
{"op": "ping"}
```

### Server → client

```json
{"type": "subscribed", "topic": "candles:<uuid>:1m"}
{"type": "unsubscribed", "topic": "candles:<uuid>:1m"}
{"type": "unsubscribed", "topic": "chat:<uuid>", "reason": "forbidden"}   # dropped by the server
{"type": "snapshot",   "topic": "candles:<uuid>:1m", "candle": {"time": 1760000000, "open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0, "volume": 1.0, "spread": 0.02}}
{"type": "candle",     "topic": "candles:<uuid>:1m", "instrument_id": "<uuid>", "timeframe": "1m", "candle": {"time": 1760000040, "open": 1.0, "high": 1.2, "low": 0.9, "close": 1.1, "volume": 3.5, "spread": 0.02}, "sent_at": 1760000041234}
{"type": "signal",     "topic": "signals:<uuid>", "signal": {"strategy_key": "rsi_reversal", "side": "buy", "time": 1760000000, "price": 61234.5, "...": "..."}}
{"type": "news",       "topic": "news", "article": {"id": "<uuid>", "source": {"key": "coindesk_rss", "name": "CoinDesk"}, "title": "…", "url": "…", "sentiment": {"label": "positive", "score": 0.82}, "instruments": [{"instrument_id": "<uuid>", "symbol": "BTC/USDT", "relevance": 1.0}], "...": "..."}}
{"type": "chat_message",         "topic": "chat:<uuid>", "conversation_id": "<uuid>", "message": {"id": "<uuid>", "sender_id": "<uuid>", "body": "…", "attachments": [], "client_id": "<uuid>", "edited_at": null, "deleted": false, "created_at": "…"}}
{"type": "chat_message_updated", "topic": "chat:<uuid>", "conversation_id": "<uuid>", "message": {"...": "edited, or a tombstone with deleted: true"}}
{"type": "chat_read",            "topic": "chat:<uuid>", "conversation_id": "<uuid>", "user_id": "<uuid>", "read_at": "…"}
{"type": "chat_typing",          "topic": "chat:<uuid>", "conversation_id": "<uuid>", "user_id": "<uuid>"}
{"type": "ai_setup",   "topic": "ai:setups:<uuid>", "setup": {"setup_id": "xauusd-intraday-2026-10-19T14:15:00Z-buy", "state": "ARMED", "direction": "buy", "entry": 2400.0, "sl": 2395.0, "tp": 2410.0, "grade": "B", "...": "..."}, "transition": {"setup_id": "…", "from": null, "to": "ARMED", "at": "2026-10-19T14:15:00Z", "reason": null, "realized_r": null}}
{"type": "apex_setup",     "topic": "apex:live", "event_kind": "signal_detected", "setup_id": "apex-xau-p03-20261229T1342-buy", "symbol": "XAUUSD", "pillar": "P03_Round50_AI", "direction": "buy", "state": "signalled"}
{"type": "apex_radar",     "topic": "apex:live", "symbol": "XAUUSD", "ts": "…", "close_price": 4118.2, "near_misses_count": 2}
{"type": "apex_heartbeat", "topic": "apex:live", "symbol": "XAUUSD", "ts": "…", "engine_version": "5.06.0", "open_positions_count": 1}
{"type": "pong"}
{"type": "heartbeat"}
{"type": "error", "code": "unknown_instrument", "message": "instrument not found"}
{"type": "error", "code": "auth_revoked", "message": "API key revoked"}  # then close 4401
```

`ai_setups` is open to whoever may read signals (otherwise `error` `forbidden`); no snapshot, \
the REST API lists past setups.

`apex` needs the GOLD APEX entitlement for a login (an active `signals_feed` subscription; admins \
and experts always pass), otherwise `error` `forbidden`. Its frames carry no prices: read the \
setup with **GOLD APEX → Get APEX setup**.

A private custom strategy's signals reach only its owner and admins on `signals:<uuid>` (same \
frame and topic); public and global strategies reach every subscriber.

`spread` (price units) is only present on 1m candles that have one.

Pushed to the user's own topic without subscribing: `notification` (every inbox item, see \
the **Notifications** folder), `signal` (with `user_strategy_ids`, the user's trade `plan` and \
`plans` per activation) for activations with `notify: true`, `price_alert` (a fired alert: \
`alert_id`, `instrument`, `condition`, `value`, `price`, `bar_time`, `note`), \
`workspace_updated`, `backtest_progress`, `backtest_completed`, `backtest_failed`.

```json
{"type": "notification", "topic": "user:<uuid>", "sent_at": 1792156510640, "notification": {"id": "<uuid>", "type": "signal", "title": "SELL signal: BTC/USDT 1m", "body": "…", "data": {"...": "..."}, "severity": "info", "created_at": "…", "read_at": null}}
```

A participant subscribed to a `chat` topic counts as **present**: no `chat_message` \
notifications for that conversation. Ignore `chat_typing` with your own `user_id` and hide the \
indicator after ~5 s without a new one.

### Limits and close codes

| | |
|---|---|
| Subscriptions per connection | 50 (candles, signals, news, chat and ai_setups topics) |
| Server heartbeat | every 25 s; send `{"op":"ping"}` every ~30 s |
| Idle timeout | 75 s without a client frame → **1001** |
| Slow consumer | > 256 undelivered messages → **1013** |
| Bad / expired / revoked token or key, deactivated or deleted user, login session ended (logout, password change, stolen refresh token) | **4401** |
| Connections | 5 per identity, 20 new per minute per IP → **4429** |
| Server error on the connection (also when its periodic re-check stops) | **1011** |

Reconnect with exponential backoff (1 s → 30 s, with jitter) and send your `subscribe` ops \
again after every reconnect."""
