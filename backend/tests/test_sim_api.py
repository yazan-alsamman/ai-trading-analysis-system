"""Coach simulator API (docs/coach-simulator.md): the flag, scenario availability, starting a
session, revealing bars without ever sending one past the cursor, orders and SL on revealed
bars, "next event", finishing with a score and a report, ownership and limits."""

import gzip
from datetime import UTC, date, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import create_access_token
from app.models.economic_event import EconomicEvent
from app.models.sim import SimCandle
from app.sim import importer
from app.sim.engine import Bar
from app.sim.scenarios import BY_KEY
from tests.utils import bearer

BASE = "/api/v1/me/sim"
SC = BY_KEY["gold-nfp-2024-08"]
NFP = datetime(2024, 8, 2, 12, 30, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _enabled(monkeypatch):
    monkeypatch.setattr(get_settings(), "sim_coach_enabled", True)
    monkeypatch.setattr(get_settings(), "ai_llm_provider", "gemini")
    monkeypatch.setattr(get_settings(), "gemini_api_key", "")  # the template writes the report


@pytest.fixture
async def alice(make_user):
    user = await make_user("sim-alice@example.com")
    return bearer(create_access_token(user))


@pytest.fixture
async def bob(make_user):
    user = await make_user("sim-bob@example.com")
    return bearer(create_access_token(user))


def _bar(ts: datetime, price: float) -> Bar:
    return Bar(ts=ts, open=price, high=price + 1, low=price - 1, close=price)


@pytest.fixture
async def bars(session: AsyncSession):
    """Thursday 20:00 to Friday 20:00 UTC: 2400 rising 0.1 a minute to 08:00, then flat."""
    out = []
    t = datetime(2024, 8, 1, 20, 0, tzinfo=UTC)
    price = 2400.0
    while t < SC.end:
        out.append(_bar(t, round(price, 2)))
        if t < datetime(2024, 8, 2, 8, 0, tzinfo=UTC):
            price += 0.1
        t += timedelta(minutes=1)
    stored = await importer.upsert(session, SC.symbol, out)
    session.add(
        EconomicEvent(
            event_key="nfp-2024-08",
            source="forexfactory_kaggle",
            currency="USD",
            title="Non-Farm Employment Change",
            impact="high",
            scheduled_at=NFP,
            scheduled_date=date(2024, 8, 2),
            actual="114K",
            forecast="176K",
            previous="206K",
            fetched_at=datetime(2024, 8, 3, tzinfo=UTC),
            content_hash="x" * 64,
        )
    )
    await session.commit()
    return stored


async def test_off_by_default(client: AsyncClient, alice, monkeypatch):
    monkeypatch.setattr(get_settings(), "sim_coach_enabled", False)
    r = await client.get(f"{BASE}/scenarios", headers=alice)
    assert r.status_code == 503 and r.json()["detail"]["code"] == "not_configured"


async def test_scenarios_and_not_available(client: AsyncClient, alice):
    r = await client.get(f"{BASE}/scenarios", headers=alice)
    assert r.status_code == 200
    items = {s["key"]: s for s in r.json()}
    assert set(items) >= {"gold-covid-2020-03", "gold-nfp-2024-08"}
    assert not items["gold-nfp-2024-08"]["available"]
    r = await client.post(
        f"{BASE}/sessions", json={"scenario_key": "gold-nfp-2024-08"}, headers=alice
    )
    assert r.status_code == 409 and r.json()["detail"]["code"] == "not_available"


async def test_full_session(client: AsyncClient, alice, bob, bars):
    r = await client.get(f"{BASE}/scenarios", headers=alice)
    assert {s["key"]: s for s in r.json()}["gold-nfp-2024-08"]["available"]

    r = await client.post(
        f"{BASE}/sessions", json={"scenario_key": SC.key, "step": "5m"}, headers=alice
    )
    assert r.status_code == 201, r.text
    sim = r.json()
    sid = sim["id"]
    assert sim["status"] == "active" and sim["cursor"].startswith("2024-08-02T06:00")
    # the warm-up price: the 05:59 close
    assert sim["account"]["last_price"] == pytest.approx(2400 + 0.1 * 599, abs=0.01)
    # the NFP actual is hidden until the release
    assert sim["next_event"]["title"].startswith("Non-Farm") and sim["next_event"]["actual"] is None

    # the chart never goes past the cursor
    r = await client.get(f"{BASE}/sessions/{sid}/bars", params={"timeframe": "1m"}, headers=alice)
    chart = r.json()
    assert chart[-1]["ts"].startswith("2024-08-02T05:59")

    # a buy with a stop and a target 2 dollars up: reached on the revealed bars
    price = sim["account"]["last_price"]
    r = await client.post(
        f"{BASE}/sessions/{sid}/orders",
        json={"side": "buy", "lots": 0.1, "stop_loss": price - 5, "take_profit": price + 2,
              "note": "trend", "tags": ["trend"]},
        headers=alice,
    )  # fmt: skip
    assert r.status_code == 200, r.text
    assert len(r.json()["positions"]) == 1

    r = await client.post(f"{BASE}/sessions/{sid}/advance", json={"steps": 6}, headers=alice)
    assert r.status_code == 200, r.text
    body = r.json()
    assert len(body["bars"]) == 6 and body["session"]["cursor"].startswith("2024-08-02T06:30")
    assert any(e["kind"] == "position_closed" for e in body["log"])
    assert body["session"]["trades"][0]["reason"] == "take_profit"

    # bob cannot see or touch alice's session
    assert (await client.get(f"{BASE}/sessions/{sid}", headers=bob)).status_code == 404
    r = await client.post(f"{BASE}/sessions/{sid}/advance", json={}, headers=bob)
    assert r.status_code == 404

    # next event: stops 15 minutes before the NFP release
    r = await client.post(
        f"{BASE}/sessions/{sid}/advance", json={"to": "next_event"}, headers=alice
    )
    assert r.json()["session"]["cursor"].startswith("2024-08-02T12:15")
    # an invalid stop is refused with its code
    r = await client.post(
        f"{BASE}/sessions/{sid}/orders",
        json={"side": "sell", "lots": 0.1, "stop_loss": 1.0},
        headers=alice,
    )
    assert r.status_code == 422 and r.json()["detail"]["code"] == "invalid_stop_loss"
    # past the release the actual shows
    r = await client.post(f"{BASE}/sessions/{sid}/advance", json={"steps": 4}, headers=alice)
    nfp = next(e for e in r.json()["session"]["events"] if e["title"].startswith("Non-Farm"))
    assert nfp["released"] and nfp["actual"] == "114K"

    # a partial close keeps the rest open; no body closes the whole position
    r = await client.post(
        f"{BASE}/sessions/{sid}/orders", json={"side": "buy", "lots": 0.1}, headers=alice
    )
    (pos,) = r.json()["positions"]
    r = await client.post(
        f"{BASE}/sessions/{sid}/positions/{pos['id']}/close", json={"lots": 0.04}, headers=alice
    )
    assert r.status_code == 200, r.text
    (rest,) = r.json()["positions"]
    assert rest["lots"] == pytest.approx(0.06)
    assert r.json()["trades"][-1]["partial"] and r.json()["trades"][-1]["position_id"] == pos["id"]
    r = await client.post(f"{BASE}/sessions/{sid}/positions/{pos['id']}/close", headers=alice)
    assert r.status_code == 200 and r.json()["positions"] == []

    r = await client.post(f"{BASE}/sessions/{sid}/finish", headers=alice)
    assert r.status_code == 200, r.text
    done = r.json()
    assert done["status"] == "finished"
    assert done["score"]["status"] == "scored" and 0 <= done["score"]["total"] <= 100
    assert done["report"]["source"] == "template" and done["report"]["summary"]
    # finished: no more actions
    r = await client.post(f"{BASE}/sessions/{sid}/advance", json={}, headers=alice)
    assert r.status_code == 409

    r = await client.get(f"{BASE}/sessions", headers=alice)
    assert r.json()["total"] == 1 and r.json()["items"][0]["grade"] == done["score"]["grade"]


async def test_reaching_the_end_finishes(client: AsyncClient, alice, bars):
    r = await client.post(
        f"{BASE}/sessions", json={"scenario_key": SC.key, "step": "1h"}, headers=alice
    )
    sid = r.json()["id"]
    r = await client.post(f"{BASE}/sessions/{sid}/advance", json={"steps": 500}, headers=alice)
    s = r.json()["session"]
    assert s["status"] == "finished" and s["score"]["status"] == "no_trades"
    assert s["cursor"].startswith(SC.end.isoformat()[:16])


async def test_active_session_limit(client: AsyncClient, alice, bars, monkeypatch):
    monkeypatch.setattr(get_settings(), "sim_max_active_sessions", 1)
    body = {"scenario_key": SC.key}
    assert (await client.post(f"{BASE}/sessions", json=body, headers=alice)).status_code == 201
    r = await client.post(f"{BASE}/sessions", json=body, headers=alice)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "too_many_sessions"
    sid = (await client.get(f"{BASE}/sessions", headers=alice)).json()["items"][0]["id"]
    r = await client.post(f"{BASE}/sessions/{sid}/abandon", headers=alice)
    assert r.json()["status"] == "abandoned"
    assert (await client.post(f"{BASE}/sessions", json=body, headers=alice)).status_code == 201


def test_parse_mt5_export_and_csv():
    lines = [
        "<DATE>\t<TIME>\t<OPEN>\t<HIGH>\t<LOW>\t<CLOSE>\t<TICKVOL>\t<VOL>\t<SPREAD>",
        "2020.03.09\t02:00:00\t1680.10\t1681.00\t1679.50\t1680.70\t120\t0\t30",
    ]
    (b,) = importer.parse_lines(lines, "Europe/Athens")
    assert b.ts == datetime(2020, 3, 9, 0, 0, tzinfo=UTC)  # Athens is UTC+2 in March
    (c,) = importer.parse_lines(["time,open,high,low,close", "2020-03-09T00:01:00Z,1,2,0.5,1.5"])
    assert c.ts == datetime(2020, 3, 9, 0, 1, tzinfo=UTC) and c.high == 2
    with pytest.raises(ValueError):
        importer.parse_lines(["time,open,high,low,close", "2020-03-09T00:01:00Z,1,1,0.5,1.5"])
    assert importer.in_scenarios("XAUUSD", datetime(2020, 3, 10, tzinfo=UTC))
    assert not importer.in_scenarios("XAUUSD", datetime(2019, 1, 1, tzinfo=UTC))


async def test_upsert_many_bars_in_chunks(session: AsyncSession):
    """More rows than one statement can carry (asyncpg: 32,767 parameters)."""
    start = SC.start
    many = [_bar(start + timedelta(minutes=i), 2400.0) for i in range(9_000)]
    stored = await importer.upsert(session, SC.symbol, many, keep_all=True)
    assert stored == len(many) > 4_000
    again = await importer.upsert(session, SC.symbol, many, keep_all=True)  # idempotent
    assert again == stored


async def test_import_fadi_csv_gz_with_spread(session: AsyncSession, tmp_path):
    """Fadi's export: UTC ``YYYY-MM-DD HH:MM:SS`` open minute, spread in USD, gzipped."""
    path = tmp_path / "xau_m1.csv.gz"
    body = "time,open,high,low,close,spread\n2020-03-10 00:00:00,1650,1652,1649,1651,0.25\n"
    path.write_bytes(gzip.compress(body.encode()))
    read, kept = await importer.from_file(session, path, "XAUUSD", None, False)
    assert (read, kept) == (1, 1)
    row = (
        await session.execute(
            select(SimCandle).where(
                SimCandle.symbol == "XAUUSD", SimCandle.ts == datetime(2020, 3, 10, tzinfo=UTC)
            )
        )
    ).scalar_one()
    assert row.spread == 0.25 and row.close == 1651
