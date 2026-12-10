"""TRIAD push (docs/triad.md): triad:write (admin keys only), the feature flag, validation of
the whole batch (422 with indexes, nothing stored), idempotent upserts, out-of-order events,
the per-key push limit, and who reads (every login, or admins only by setting)."""

from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import create_access_token
from app.models.triad import TriadEvent
from app.models.user import UserRole
from tests.api_key_utils import create_key, xkey
from tests.utils import bearer

PUSH = "/api/v1/triad/events"
READ = "/api/v1/triad"
ADMIN = "/api/v1/admin/triad"
NOW = datetime.now(UTC).replace(microsecond=0)


def iso(moment: datetime) -> str:
    return moment.isoformat().replace("+00:00", "Z")


def event(type_: str, setup: str | None = "triad-trend-20261201T1342-buy", **over) -> dict:
    data = {
        "signal": {
            "side": "buy",
            "ref_price": 2650.5,
            "sl_dist": 6.2,
            "exit_utc": iso(NOW + timedelta(hours=4)),
            "score": 0.71,
            "threshold": 0.6,
            "weight": 1.0,
            "detail": {"ctype": "pullback"},
        },
        "signal_skipped": {"side": "sell", "ref_price": 2650.5, "reason": "tracker full"},
        "trade_opened": {
            "ticket": 1001,
            "side": "buy",
            "lots": 0.1,
            "entry_price": 2650.7,
            "sl": 2644.5,
            "tp": None,
        },
        "trade_closed": {
            "ticket": 1001,
            "exit_price": 2659.0,
            "exit_reason": "time",
            "r": 1.3,
            "profit_usd": 83.0,
            "costs_usd": 2.1,
        },
        "heartbeat": {
            "service": "run_intra5",
            "last_bar_utc": iso(NOW),
            "model_month": "2026-12",
            "open_positions": 1,
            "errors_since_last": 0,
        },
        "model_retrained": {"model_month": "2026-12", "threshold": 0.6, "data_end": "2026-11-30"},
        "paper_closed": {
            "book": "V12",
            "entry_price": 2650.7,
            "exit_price": 2659.0,
            "exit_reason": "time",
            "r": 1.2,
            "weight": 1.0,
        },
        "candidate_scored": {"side": "buy", "score": 0.4, "threshold": 0.46, "reason": "x"},
        "alert": {"level": "warn", "message": "regime alarm on"},
    }[type_]
    body = {
        "event_id": f"{setup}-{type_}" if setup else f"triad-trend-{type_}-{NOW:%Y%m%d%H%M}",
        "schema": "triad-push/0.1",
        "type": type_,
        "brain": "TREND",
        "engine_version": "TRIAD v2",
        "magic": 550005,
        "symbol": "XAUUSD",
        "setup_id": setup,
        "seq": {"signal": 1, "trade_opened": 2, "trade_closed": 3}.get(type_),
        "ts": iso(NOW - timedelta(minutes=10)),
        "data": data,
    }
    body.update(over)
    return body


@pytest.fixture(autouse=True)
def enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "triad_enabled", True)


@pytest.fixture
async def admin(make_user):
    user = await make_user("admin@example.com", role=UserRole.admin)
    return user, bearer(create_access_token(user))


@pytest.fixture
async def pusher(client: AsyncClient, admin) -> dict[str, str]:
    """The VPS key: an admin's key with triad:write only."""
    key = await create_key(client, admin[1], scopes=("triad:write",), rate_limit_per_minute=60)
    return xkey(key["key"])


async def count(session: AsyncSession) -> int:
    return await session.scalar(select(func.count()).select_from(TriadEvent))


# --- push -----------------------------------------------------------------------------------------


async def test_push_is_idempotent(client: AsyncClient, session: AsyncSession, pusher) -> None:
    batch = [event("signal"), event("heartbeat", setup=None)]
    res = await client.post(PUSH, json={"events": batch}, headers=pusher)
    assert res.status_code == 200, res.text
    assert res.json() == {"accepted": 2, "duplicates": 0, "updated": 0}

    res = await client.post(PUSH, json={"events": batch}, headers=pusher)
    assert res.json() == {"accepted": 0, "duplicates": 2, "updated": 0}
    assert await count(session) == 2

    changed = event("signal", data={**batch[0]["data"], "score": 0.8})
    res = await client.post(PUSH, json={"events": [changed, changed]}, headers=pusher)
    assert res.json() == {"accepted": 1, "duplicates": 1, "updated": 1}
    stored = await session.scalar(select(TriadEvent).where(TriadEvent.type == "signal"))
    assert stored.data["score"] == 0.8 and stored.schema == "triad-push/0.1"


async def test_bad_events_reject_the_batch_with_their_index(
    client: AsyncClient, session: AsyncSession, pusher
) -> None:
    good = event("signal")
    no_setup = event("trade_opened", setup=None, event_id="x-opened")
    account = event("heartbeat", setup=None, data={"service": "a", "balance": 1000})
    naive_ts = event("alert", setup=None, ts="2026-12-01T10:00:00")
    bad_side = event("signal", setup="s2", data={**good["data"], "side": "long"})
    res = await client.post(
        PUSH, json={"events": [good, no_setup, account, naive_ts, bad_side]}, headers=pusher
    )
    assert res.status_code == 422
    bad = sorted({e["loc"][2] for e in res.json()["detail"]})
    assert bad == [1, 2, 3, 4]
    assert await count(session) == 0  # nothing stored, the good event included

    for body in ({"events": []}, {"events": [good] * 501}):
        assert (await client.post(PUSH, json=body, headers=pusher)).status_code == 422


async def test_out_of_order_events_give_the_right_state(client: AsyncClient, pusher, admin):
    closed, opened, signal = event("trade_closed"), event("trade_opened"), event("signal")
    closed["ts"] = iso(NOW - timedelta(minutes=1))
    opened["ts"] = iso(NOW - timedelta(minutes=9))
    for e in (closed, opened, signal):  # newest first
        res = await client.post(PUSH, json={"events": [e]}, headers=pusher)
        assert res.status_code == 200, res.text

    res = await client.get(f"{READ}/setups/closed", headers=admin[1])
    assert res.status_code == 200, res.text
    page = res.json()
    assert page["total"] == 1 and page["items"][0]["state"] == "closed"
    item = page["items"][0]
    assert item["signal"]["side"] == "buy" and item["closed"]["r"] == 1.3 and item["events"] == 3
    assert page["summary"] == {
        "trades": 1,
        "wins": 1,
        "losses": 0,
        "total_r": 1.3,
        "mean_r": 1.3,
        "profit_usd": 83.0,
    }
    assert (await client.get(f"{READ}/setups/open", headers=admin[1])).json()["total"] == 0


async def test_open_setups_and_expiry(client: AsyncClient, pusher, admin) -> None:
    live = event("signal", setup="triad-levels-1")
    old = event("signal", setup="triad-levels-2")
    old["data"] = {**old["data"], "exit_utc": iso(NOW - timedelta(minutes=1))}
    trade = event("trade_opened", setup="triad-levels-3")
    skipped = event("signal_skipped", setup="triad-levels-4")
    for e in (live, old, trade, skipped):
        e["brain"] = "LEVELS"
    res = await client.post(PUSH, json={"events": [live, old, trade, skipped]}, headers=pusher)
    assert res.status_code == 200, res.text

    page = (await client.get(f"{READ}/setups/open?brain=LEVELS", headers=admin[1])).json()
    states = {i["setup_id"]: (i["state"], i["expired"]) for i in page["items"]}
    assert states == {
        "triad-levels-1": ("signalled", False),
        "triad-levels-2": ("signalled", True),
        "triad-levels-3": ("open", False),
    }
    one = await client.get(f"{READ}/setups/triad-levels-4", headers=admin[1])
    assert one.status_code == 200 and one.json()["state"] == "skipped"
    assert (await client.get(f"{READ}/setups/nope", headers=admin[1])).status_code == 404
    events = (await client.get(f"{ADMIN}/events?type=signal", headers=admin[1])).json()
    assert events["total"] == 2 and events["items"][0]["schema"] == "triad-push/0.1"


def why(brain: str = "TREND", factors: int = 8) -> dict:
    """A SHAP `why` the size TRIAD sends (ai-service/triad/docs/WHY_SHAP.md §3)."""
    return {
        "schema": "triad-why/0.1",
        "method": "TreeSHAP (LightGBM pred_contrib, exact)",
        "brain": brain,
        "output": "expected_net_R",
        "base_value": -0.019,
        "score": 0.495,
        "threshold": 0.463,
        "sum_for": 0.594,
        "sum_against": -0.08,
        "factors": [
            {
                "feature": f"feature_{i}",
                "value": 0.1 * i,
                "shap": 0.2 / (i + 1),
                "effect": "for",
                "top": True,
                "meaning": "yesterday's move divided by the daily ATR (trade-relative)" * 2,
            }
            for i in range(factors)
        ],
    }


async def test_events_of_the_agreed_contract_are_accepted(
    client: AsyncClient, session: AsyncSession, pusher
) -> None:
    """triad-push/0.1 as TRIAD sends it now: SHAP `why` on signals (over 4 KB with the rest),
    near misses, paper results, MT5 closes by the EA or a stop-out, and r unknown."""
    signal = event("signal", setup="triad-trend-7")
    signal["data"] = {**signal["data"], "why": why(factors=24)}
    assert len(str(signal["data"])) > 4096
    near = event(
        "candidate_scored",
        setup=None,
        event_id=f"triad-trend-cand-{NOW:%Y%m%d%H%M}",
        seq=None,
        data={
            "side": "buy",
            "score": -0.015,
            "threshold": 0.463,
            "gap": -0.478,
            "ref_price": 4084.15,
            "reason": "below threshold",
            "detail": {"ctype": 0, "with_trigger": 1, "model_month": "2026-11"},
            "why": why(),
        },
    )
    blocked = event(
        "candidate_scored",
        setup=None,
        brain="SWARM",
        event_id=f"triad-swarm-cand-{NOW:%Y%m%d%H%M}",
        data={
            "side": "sell",
            "score": 0.02,
            "threshold": 0.11,
            "gap": -0.09,
            "ref_price": 4084.0,
            "reason": "blocked: news release within 5 min",
            "detail": {},
            "why": None,
        },
    )
    paper = event(
        "paper_closed",
        setup="triad-levels-compress-12",
        brain="LEVELS",
        seq=4,
        data={
            "book": "COMPRESS",
            "entry_price": 4080.0,
            "exit_price": 4090.0,
            "exit_reason": "time",
            "r": 0.8,
            "weight": 1.0,
        },
    )
    closes = [
        event(
            "trade_closed",
            setup=f"triad-trend-{reason}",
            data={"ticket": 7, "exit_price": 4090.0, "exit_reason": reason, "r": r},
        )
        for reason, r in (("ea", 0.4), ("stop_out", None), ("manual", -0.2))
    ]
    batch = [signal, near, blocked, paper, *closes]
    res = await client.post(PUSH, json={"events": batch}, headers=pusher)
    assert res.status_code == 200, res.text
    assert res.json()["accepted"] == len(batch)
    stored = await session.scalar(select(TriadEvent).where(TriadEvent.type == "candidate_scored"))
    assert stored.setup_id is None and stored.data["why"]["schema"] == "triad-why/0.1"

    # still refused: a paper result without its setup, an unknown exit reason, a non-numeric gap
    bad = [
        event("paper_closed", setup=None, event_id="p-1", data=paper["data"]),
        event("trade_closed", setup="s-9", data={**closes[0]["data"], "exit_reason": "tp1"}),
        event("candidate_scored", setup=None, event_id="c-1", data={**near["data"], "gap": "x"}),
    ]
    res = await client.post(PUSH, json={"events": bad}, headers=pusher)
    assert res.status_code == 422
    assert sorted({e["loc"][2] for e in res.json()["detail"]}) == [0, 1, 2]


async def test_paper_results_close_setups_apart_from_the_demo_account(
    client: AsyncClient, pusher, admin
) -> None:
    """LEVELS' observation books close on paper only; V12 has both, and MT5 wins. The closed
    list and its summary show the demo account unless asked for paper or all."""
    paper_data = {"book": "COMPRESS", "entry_price": 4080.0, "exit_price": 4090.0}
    obs = [
        event("signal", setup="triad-levels-compress-1", brain="LEVELS"),
        event(
            "paper_closed",
            setup="triad-levels-compress-1",
            brain="LEVELS",
            data={**paper_data, "exit_reason": "tp", "r": 1.5, "weight": 1.0},
        ),
    ]
    v12 = [
        event("signal", setup="triad-levels-178", brain="LEVELS"),
        event("trade_opened", setup="triad-levels-178", brain="LEVELS"),
        event("trade_closed", setup="triad-levels-178", brain="LEVELS"),
        event(
            "paper_closed",
            setup="triad-levels-178",
            brain="LEVELS",
            data={**paper_data, "book": "V12", "exit_reason": "sl", "r": -1.0, "weight": 1.0},
        ),
    ]
    assert (await client.post(PUSH, json={"events": obs + v12}, headers=pusher)).status_code == 200

    assert (await client.get(f"{READ}/setups/open", headers=admin[1])).json()["total"] == 0
    one = (await client.get(f"{READ}/setups/triad-levels-compress-1", headers=admin[1])).json()
    assert one["state"] == "closed" and one["result_source"] == "paper"
    assert one["closed"]["r"] == 1.5 and one["paper"]["r"] == 1.5
    real = (await client.get(f"{READ}/setups/triad-levels-178", headers=admin[1])).json()
    assert real["result_source"] == "demo_account"
    assert real["closed"]["r"] == 1.3 and real["paper"]["r"] == -1.0

    def closed(source: str | None = None):
        query = "" if source is None else f"?source={source}"
        return client.get(f"{READ}/setups/closed{query}", headers=admin[1])

    default = (await closed()).json()
    assert [i["setup_id"] for i in default["items"]] == ["triad-levels-178"]
    assert default["summary"]["total_r"] == 1.3
    paper = (await closed("paper")).json()
    assert [i["setup_id"] for i in paper["items"]] == ["triad-levels-compress-1"]
    assert paper["summary"]["total_r"] == 1.5 and paper["summary"]["profit_usd"] == 0.0
    assert (await closed("all")).json()["summary"]["trades"] == 2
    assert (await closed("live")).status_code == 422


async def test_status_marks_stale_services(client: AsyncClient, pusher, admin) -> None:
    now = datetime.now(UTC)  # NOW is set at import: minutes old in a full run
    fresh = event("heartbeat", setup=None, event_id="triad-trend-hb-1", ts=iso(now))
    stale = event(
        "heartbeat",
        setup=None,
        event_id="triad-swarm-hb-1",
        brain="SWARM",
        ts=iso(now - timedelta(minutes=10)),
    )
    batch = [fresh, stale, event("model_retrained", setup=None), event("alert", setup=None)]
    assert (await client.post(PUSH, json={"events": batch}, headers=pusher)).status_code == 200

    res = await client.get(f"{READ}/status", headers=admin[1])
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["enabled"] is True and body["stale_after_seconds"] == 180
    stale_by_brain = {s["brain"]: s["stale"] for s in body["services"]}
    assert stale_by_brain == {"SWARM": True, "TREND": False}
    assert [m["data"]["model_month"] for m in body["models"]] == ["2026-12"]
    assert body["alerts"][0]["data"]["level"] == "warn"


# --- access ---------------------------------------------------------------------------------------


async def test_push_is_off_by_default(
    client: AsyncClient, pusher, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "triad_enabled", False)
    res = await client.post(PUSH, json={"events": [event("signal")]}, headers=pusher)
    assert res.status_code == 503


async def test_triad_write_is_admin_only(client: AsyncClient, make_user, login, admin) -> None:
    await make_user("analyst@example.com", role=UserRole.analyst)
    analyst = bearer((await login("analyst@example.com"))["access_token"])
    res = await client.post(
        "/api/v1/me/api-keys", json={"name": "x", "scopes": ["triad:write"]}, headers=analyst
    )
    assert res.status_code == 403 and "triad:write" in res.json()["detail"]
    # a key without the scope, and a non-admin login, cannot push
    reader = await create_key(client, admin[1], scopes=("market:read",))
    body = {"events": [event("signal")]}
    assert (await client.post(PUSH, json=body, headers=xkey(reader["key"]))).status_code == 403
    assert (await client.post(PUSH, json=body, headers=analyst)).status_code == 403
    assert (await client.post(PUSH, json=body)).status_code == 401  # no key


async def test_push_takes_the_key_in_x_api_key_only(client: AsyncClient, admin, pusher) -> None:
    """Bearer is refused: a triad key sent as a bearer token is not a JWT (401), and even an
    admin's own login token cannot push (403)."""
    body = {"events": [event("signal")]}
    key = pusher["X-API-Key"]
    res = await client.post(PUSH, json=body, headers={"Authorization": f"Bearer {key}"})
    assert res.status_code == 401
    res = await client.post(PUSH, json=body, headers=admin[1])
    assert res.status_code == 403 and "X-API-Key" in res.json()["detail"]
    assert (await client.post(PUSH, json=body, headers=pusher)).status_code == 200


async def test_key_stops_when_owner_is_no_longer_admin(
    client: AsyncClient, session: AsyncSession, admin, pusher
) -> None:
    admin[0].role = UserRole.trader
    await session.commit()
    res = await client.post(PUSH, json={"events": [event("signal")]}, headers=pusher)
    assert res.status_code == 403


@pytest.fixture
async def regular_users(make_user, login) -> list[dict[str, str]]:
    users = []
    for role in (UserRole.trader, UserRole.analyst, UserRole.expert):
        await make_user(f"{role.value}@example.com", role=role)
        users.append(bearer((await login(f"{role.value}@example.com"))["access_token"]))
    return users


READS = ("/status", "/setups/open", "/setups/closed")


async def test_every_login_reads_with_the_notice(
    client: AsyncClient, admin, regular_users, pusher
) -> None:
    batch = [event("signal"), event("alert", setup=None)]
    assert (await client.post(PUSH, json={"events": batch}, headers=pusher)).status_code == 200
    reader = await create_key(client, admin[1], scopes=("signals:read", "market:read"))
    for path in READS:
        for headers in regular_users:
            res = await client.get(READ + path, headers=headers)
            assert res.status_code == 200, res.text
        # never with an API key (not even signals:read), never anonymous
        assert (await client.get(READ + path, headers=xkey(reader["key"]))).status_code == 403
        assert (await client.get(READ + path, headers=pusher)).status_code == 403
        assert (await client.get(READ + path)).status_code == 401
    trader = regular_users[0]
    page = (await client.get(f"{READ}/setups/open", headers=trader)).json()
    assert "Advisory only" in page["items"][0]["advisory"]
    closed = (await client.get(f"{READ}/setups/closed", headers=trader)).json()
    assert "not guaranteed" in closed["advisory"]
    # the engine's alert messages and the raw events are for admins
    trader_status = (await client.get(f"{READ}/status", headers=trader)).json()
    admin_status = (await client.get(f"{READ}/status", headers=admin[1])).json()
    assert trader_status["alerts"] == [] and len(admin_status["alerts"]) == 1
    assert (await client.get(f"{ADMIN}/events", headers=trader)).status_code == 403
    assert (await client.get(f"{ADMIN}/events", headers=pusher)).status_code == 403
    assert (await client.get(f"{ADMIN}/events", headers=admin[1])).status_code == 200


async def test_reads_can_be_admin_only(
    client: AsyncClient, admin, regular_users, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "triad_reads_for_all_users", False)
    for path in (*READS, "/setups/triad-trend-x"):
        for headers in regular_users:
            assert (await client.get(READ + path, headers=headers)).status_code == 403
    for path in READS:
        assert (await client.get(READ + path, headers=admin[1])).status_code == 200


async def test_push_limit_per_key(client: AsyncClient, pusher, rate_limits, monkeypatch) -> None:
    monkeypatch.setattr(rate_limits, "triad_push_per_minute", 2)
    body = {"events": [event("heartbeat", setup=None)]}
    codes = [(await client.post(PUSH, json=body, headers=pusher)).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
