"""/explain service core (scripts/triad_explain_server.py): allow-list, key, limits, errors. No sockets, no MT5."""
import importlib.util
import json
import threading
from pathlib import Path

import pandas as pd
import pytest

from test_chart import _bars

ROOT = Path(__file__).resolve().parents[1]


def _load():
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    spec = importlib.util.spec_from_file_location("tes", ROOT / "scripts" / "triad_explain_server.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


S = _load()
KEY = "tx_" + "a" * 40
IP = "203.0.113.7"
B = _bars(days=30)
B = B[B.index <= B.index[-1] - pd.Timedelta(hours=10)]
CAL = pd.DataFrame({"ts": pd.to_datetime(["2025-04-10 12:30"], utc=True), "currency": ["USD"], "importance": [3],
                    "event": ["CPI"], "value_id": [1]})


class Src:
    def bars(self):
        return B

    def positions(self):
        return [{"brain": "TREND", "side": "buy", "lots": 0.01, "entry_price": 3000.0, "stop": 2990.0,
                 "opened_utc": "2025-04-01T10:00:00Z"}]


def _app(clock=None):
    kw = {"clock": clock} if clock else {}
    return S.ExplainApp(KEY, {IP}, Src(), CAL, {}, **kw)


def _req(minutes_back=120, close_shift=0.0):
    t = B.index[-15:][0].floor("15min")
    m = B[(B.index >= t) & (B.index < t + pd.Timedelta(minutes=15))]
    return {"schema": "triad-explain/0.1", "chart_analysis_id": "t1", "symbol": "XAUUSD", "timeframe": "M15",
            "last_candle": {"open_utc": t.strftime("%Y-%m-%dT%H:%M:%SZ"), "open": float(m.open.iloc[0]),
                            "high": float(m.high.max()), "low": float(m.low.min()),
                            "close": float(m.close.iloc[-1]) + close_shift},
            "range_start_utc": (t - pd.Timedelta(minutes=minutes_back)).strftime("%Y-%m-%dT%H:%M:%SZ")}


def _call(app, req=None, ip=IP, key=KEY, path="/explain", method="POST"):
    body = json.dumps(req or _req()).encode()
    return app.handle(method, path, ip, {"x-api-key": key}, body)


def test_refuses_to_start_without_key_or_allow_list():
    with pytest.raises(SystemExit):
        S.ExplainApp("", {IP}, Src(), CAL, {})
    with pytest.raises(SystemExit):
        S.ExplainApp(KEY, set(), Src(), CAL, {})


def test_ip_and_key():
    app = _app()
    assert _call(app, ip="198.51.100.1")[0] == 403
    assert _call(app, key="tx_wrong")[0] == 401
    code, out = _call(app, path="/health", method="GET")
    assert code == 200 and out["ok"]


def test_ok_response_and_positions():
    code, out = _call(_app())
    assert code == 200, out
    assert out["schema"] == "triad-explain/0.1" and out["verdict"] in ("SIGNAL", "NO_TRADE")
    assert out["alignment"]["ok"] and out["open_positions"][0]["brain"] == "TREND"
    json.dumps(out)


def test_errors():
    app = _app()
    code, out = _call(app, _req(close_shift=5.0))
    assert code == 409 and out["error"] == "alignment_failed" and "triad_candle" in out["detail"]
    r = _req(); r["symbol"] = "EURUSD"
    assert _call(app, r)[1]["error"] == "unsupported_symbol"
    assert _call(app, _req(minutes_back=5 * 1440))[1]["error"] == "range_too_long"
    assert app.handle("POST", "/explain", IP, {"x-api-key": KEY}, b"{not json")[0] == 400
    assert app.handle("POST", "/explain", IP, {"x-api-key": KEY}, b"x" * 9000)[1]["error"] == "body_too_large"


def test_rate_limit_and_busy():
    t = [0.0]
    app = _app(clock=lambda: t[0])
    for _ in range(S.PER_MIN):
        app._rate_ok()
    assert _call(app)[0] == 429
    t[0] = 61.0
    app.lock.acquire()                     # another request running
    S.WAIT_S = 0.05
    try:
        code, out = _call(app)
        assert code == 429 and "running" in out["detail"]
    finally:
        app.lock.release()
