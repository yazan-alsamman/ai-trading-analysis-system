"""``/v1/trade/check`` and ``/v1/strategy/review`` (stories 1, 2, 6, 7, 11) on hand-built
inputs: every verdict, the numbers behind it, and the same answer for the same request."""

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.check.models import StrategyReviewRequest, TradeCheckRequest
from app.check.review import review
from app.check.trade import check_trade
from app.main import app
from app.scoring import volatility as vs
from tests.test_volatility_outlook import bars15

client = TestClient(app)
NY = vs.NY
XAU_SPEC = {"contract_size": 100, "tick_size": 0.01, "lot_step": 0.01, "min_lot": 0.01,
            "max_lot": 100, "price_basis": "bid"}  # fmt: skip
FX_SPEC = XAU_SPEC | {"contract_size": 100000, "tick_size": 0.00001}
AS_OF = "2024-02-02T15:00:00Z"  # 10:00 New York, a Friday


def req(**kw) -> dict:
    body = {
        "instrument": "XAUUSD",
        "as_of": AS_OF,
        "direction": "buy",
        "entry": 2400.0,
        "sl": 2390.0,
        "spread": 0.3,
        "instrument_spec": XAU_SPEC,
        "account": {"balance": 10000, "currency": "USD", "leverage": 100},
        "risk": {"risk_per_trade_pct": 0.5},
    }
    return body | kw


def check(body: dict, cid: str):
    out = check_trade(TradeCheckRequest.model_validate(body))
    return next(c for c in out.checks if c.id == cid), out


# --- story 1: cost --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("sl", "verdict", "cost_r"),
    [(2390.0, "support", 0.047), (2395.0, "caution", 0.094), (2397.0, "against", 0.1567)],
)
def test_cost_is_spread_commission_and_slippage_over_the_stop(sl, verdict, cost_r) -> None:
    c, _ = check(req(sl=sl), "cost")
    assert c.verdict == verdict
    assert c.numbers["cost"] == pytest.approx(0.3 + 0.07 + 0.10)
    assert c.numbers["commission_source"] == "config"
    assert c.numbers["cost_r"] == pytest.approx(cost_r, abs=1e-4)


def test_cost_takes_the_request_commission_and_the_last_bar_spread() -> None:
    bar = {"ts": "2024-02-02T14:45:00Z", "o": 2400, "h": 2401, "l": 2399, "c": 2400,
           "spread": 0.5}  # fmt: skip
    c, _ = check(req(spread=None, commission_per_unit=0.0, bars={"15m": [bar]}), "cost")
    assert c.numbers["cost"] == pytest.approx(0.6)
    assert c.numbers["spread_bar_ts"] == "2024-02-02T14:45:00Z"
    assert c.numbers["commission_source"] == "request"


def test_cost_without_a_spread_is_unavailable_not_guessed() -> None:
    c, out = check(req(spread=None), "cost")
    assert (c.verdict, c.reason) == ("unavailable", "no_spread")
    assert "cost_r" not in c.numbers


def test_an_fx_pair_without_a_known_commission_says_so() -> None:
    body = req(instrument="EURUSD", entry=1.1, sl=1.098, spread=0.00008, instrument_spec=FX_SPEC)
    c, _ = check(body, "cost")
    assert any("no commission" in n for n in c.notes)
    assert c.numbers["cost"] == pytest.approx(0.00008 + 0.00002)


# --- story 6: size --------------------------------------------------------------------------


def test_size_puts_the_cost_in_the_risk() -> None:
    c, _ = check(req(entry=4000.0, sl=3970.0), "size")
    assert c.verdict == "support"
    assert c.numbers["risk_per_lot"] == pytest.approx((30 + 0.47) * 100)
    assert c.numbers["lots"] == 0.01


def test_below_the_minimum_lot_the_check_says_what_it_would_risk() -> None:
    c, _ = check(req(entry=4000.0, sl=3970.0, risk={"risk_per_trade_pct": 0.1}), "size")
    assert (c.verdict, c.reason) == ("against", "below_min_lot")
    assert c.numbers["min_lot_risk"] == pytest.approx(30.47)
    assert c.numbers["min_lot_risk_pct"] == pytest.approx(0.305, abs=1e-3)
    assert c.numbers["balance_for_min_lot"] == pytest.approx(30470.0)


# --- story 7: exposure ----------------------------------------------------------------------


def test_exposure_adds_up_each_currency() -> None:
    open_ = [
        {"instrument": "XAUUSD", "direction": "buy", "entry": 2400, "sl": 2390, "lots": 0.1},
        {"instrument": "EURUSD", "direction": "buy", "entry": 1.1, "sl": 1.09, "lots": 0.1},
    ]
    c, _ = check(req(open_positions=open_), "exposure")
    # before: XAU +100, EUR +100, USD -200; the new trade (0.04 lots) adds $40 of price risk to
    # XAU and USD (exposure is the distance to the stop: open positions come without costs)
    assert c.numbers["before_pct"] == {"EUR": 1.0, "USD": -2.0, "XAU": 1.0}
    assert c.numbers["after_pct"]["USD"] == pytest.approx(-2.4)
    assert c.numbers["same_side_open"] == 2
    assert c.verdict == "support"
    c2, _ = check(req(open_positions=open_, max_currency_risk_pct=2.0), "exposure")
    assert (c2.verdict, c2.numbers["over_limit"]) == ("caution", ["USD"])


def test_a_short_usdjpy_is_long_jpy_in_usd() -> None:
    open_ = [{"instrument": "USDJPY", "direction": "sell", "entry": 150.0, "sl": 151.5,
              "lots": 0.1}]  # fmt: skip
    c, _ = check(req(open_positions=open_), "exposure")
    assert c.numbers["before_pct"]["USD"] == pytest.approx(-1.0)  # 1.5 x 10,000 / 150 = $100
    assert c.numbers["same_side_open"] == 1


def test_an_unknown_instrument_is_a_422() -> None:
    open_ = [{"instrument": "BTCUSD", "direction": "buy", "entry": 1, "sl": 0.9, "lots": 1}]
    r = client.post("/v1/trade/check", json=req(open_positions=open_))
    assert r.status_code == 422
    assert r.json()["detail"][0]["loc"] == ["body", "open_positions"]


# --- story 2: range -------------------------------------------------------------------------


def gold_bars() -> list[dict]:
    m = bars15()
    m = m[m["close_utc"] <= pd.Timestamp(AS_OF)]
    return [{"ts": t.strftime("%Y-%m-%dT%H:%M:%SZ"), "o": o, "h": h, "l": lo, "c": c,
             "spread": 0.3}
            for t, o, h, lo, c in zip(m["ts_utc"], m["open"], m["high"], m["low"], m["close"],
                                      strict=True)]  # fmt: skip


def test_the_range_is_the_served_outlook_and_flags_far_targets() -> None:
    bars = gold_bars()
    entry = bars[-1]["c"]
    near, _ = check(req(entry=entry, sl=entry - 5, tp=entry + 1, bars={"15m": bars}), "range")
    assert near.verdict == "support" and near.numbers["model"] == "vol-m3-15m-v1"
    p80 = near.numbers["range_usd_p80"]
    far, _ = check(req(entry=entry, sl=entry - 5, tp=entry + p80 + 1, bars={"15m": bars}),
                   "range")  # fmt: skip
    assert (far.verdict, far.reason) == ("caution", "tp_beyond_p80")
    assert far.numbers["range_usd_p80"] == p80


def test_the_range_is_unavailable_without_a_target_history_or_gold() -> None:
    assert check(req(tp=2410.0), "range")[0].reason == "not_supported"  # no bars
    bars = gold_bars()
    assert check(req(bars={"15m": bars}), "range")[0].reason == "no_tp"
    body = req(instrument="EURUSD", entry=1.1, sl=1.098, tp=1.11, instrument_spec=FX_SPEC)
    assert check(body, "range")[0].reason == "not_supported"


# --- the answer -----------------------------------------------------------------------------


def test_the_overall_verdict_is_the_worst_check_that_ran() -> None:
    _, out = check(req(sl=2397.0), "cost")
    assert out.verdict == "against"
    _, out = check(req(), "cost")
    assert out.verdict == "support"  # range unavailable (no bars): not counted


def test_bad_prices_are_refused() -> None:
    assert client.post("/v1/trade/check", json=req(sl=2410.0)).status_code == 422
    assert client.post("/v1/trade/check", json=req(tp=2390.0)).status_code == 422


def test_the_same_request_gives_the_same_bytes() -> None:
    body = req(open_positions=[{"instrument": "EURUSD", "direction": "sell", "entry": 1.1,
                                "sl": 1.11, "lots": 0.2}])  # fmt: skip
    a = client.post("/v1/trade/check", json=body)
    b = client.post("/v1/trade/check", json=body)
    assert a.status_code == 200 and a.content == b.content


# --- story 11: review -----------------------------------------------------------------------


def trades(rs: list[float], start: str = "2025-01-06") -> list[dict]:
    t = pd.date_range(start, periods=len(rs), freq="1D", tz="UTC")
    return [{"entry_ts": x.strftime("%Y-%m-%dT%H:%M:%SZ"), "net_r": r}
            for x, r in zip(t, rs, strict=True)]  # fmt: skip


def run(rs: list[float]):
    return review(StrategyReviewRequest.model_validate({"strategy": "s", "trades": trades(rs)}))


def test_too_few_trades_give_no_interval() -> None:
    out = run([1.0, -0.5] * 10)
    assert (out.verdict, out.reason) == ("unavailable", "too_few_trades")
    assert "ci95_low" not in out.numbers and out.numbers["win_rate"] == 0.5


def test_a_clear_edge_is_shown_and_a_small_one_is_not_yet() -> None:
    clear = run([1.0, -0.5] * 60)
    assert (clear.verdict, clear.reason) == ("support", "edge_shown")
    assert clear.numbers["ci95_low"] > 0
    assert clear.numbers["breakeven_win_rate"] == pytest.approx(1 / 3, abs=1e-4)
    small = run([1.0, -0.95] * 30)
    assert (small.verdict, small.reason) == ("caution", "not_shown_yet")
    assert small.numbers["trades_needed"] > small.numbers["trades"]
    assert run([0.5, -1.0] * 30).reason == "no_edge"


def test_net_r_from_prices_takes_the_cost() -> None:
    body = {"strategy": "s", "trades": [
        {"entry_ts": "2025-01-06T10:00:00Z", "direction": "sell", "entry": 2400, "sl": 2410,
         "exit": 2380, "cost_per_unit": 0.5}]}  # fmt: skip
    out = review(StrategyReviewRequest.model_validate(body))
    assert out.numbers["mean_r"] == pytest.approx(2.0 - 0.05)
    with pytest.raises(ValueError):
        StrategyReviewRequest.model_validate(
            {"strategy": "s", "trades": [{"entry_ts": "2025-01-06T10:00:00Z", "entry": 1}]}
        )


def test_the_review_endpoint_is_deterministic() -> None:
    body = {"strategy": "s", "trades": trades([1.0, -0.6, 0.2] * 20)}
    a = client.post("/v1/strategy/review", json=body)
    b = client.post("/v1/strategy/review", json=body)
    assert a.status_code == 200 and a.content == b.content
