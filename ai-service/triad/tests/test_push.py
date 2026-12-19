"""TRIAD → backend push (src/tsr/live/push.py) against a local mock of POST /api/v1/triad/events."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace

import pandas as pd
import pytest

from tsr.live import push


class Mock:
    """Backend stand-in: stores events by event_id (upsert), can fail the next N requests with a status code."""

    def __init__(self):
        self.events, self.requests, self.fail = {}, 0, []
        mock = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                mock.requests += 1
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if self.headers.get("X-API-Key") != "tk_test" or self.headers.get("Authorization"):
                    return self._send(401, {"detail": "bad key"})
                if mock.fail:
                    return self._send(mock.fail.pop(0), {"detail": "planned failure"})
                bad = [i for i, e in enumerate(body["events"]) if "event_id" not in e or e.get("schema") != push.SCHEMA]
                if bad:
                    return self._send(422, {"bad": bad})
                dup = sum(1 for e in body["events"] if e["event_id"] in mock.events)
                for e in body["events"]:
                    mock.events[e["event_id"]] = e
                self._send(200, {"accepted": len(body["events"]) - dup, "duplicates": dup})

            def _send(self, code, obj):
                raw = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        self.srv = HTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_port}/api/v1/triad/events"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()


@pytest.fixture
def mock():
    m = Mock()
    yield m
    m.srv.shutdown()


@pytest.fixture
def outbox(tmp_path):
    push.enable(tmp_path)
    yield tmp_path
    push.disable()


def sig(n, brain="TREND"):
    return push.event(brain, "signal", {"side": "buy", "ref_price": 2650.0 + n, "sl_dist": 10.0},
                      ts=pd.Timestamp("2026-12-01 13:00", tz="UTC") + pd.Timedelta(minutes=n),
                      sid=push.setup_id(brain, 1000 + n), seq=1)


def test_emit_off_by_default_and_never_raises(tmp_path):
    push.disable()
    push.emit(sig(1))                                    # replay / tests: nothing written
    assert not list(tmp_path.iterdir())
    push.enable(tmp_path / "x")
    (tmp_path / "x").rmdir()                             # outbox vanished: emit prints and returns
    push.emit(sig(1))
    push.disable()


def test_event_shape(outbox):
    e = sig(3)
    assert e["event_id"] == "triad-trend-1003-signal" and e["setup_id"] == "triad-trend-1003"
    assert e["magic"] == 550005 and e["schema"] == "triad-push/0.1" and e["ts"] == "2026-12-01T13:03:00Z"
    assert push.iso(1764594000) == "2025-12-01T13:00:00Z"
    push.emit(e)
    assert json.loads((outbox / "trend.jsonl").read_text(encoding="utf-8"))["event_id"] == e["event_id"]


def test_send_all_then_nothing_left(mock, outbox):
    for n in range(7):
        push.emit(sig(n))
    push.emit(sig(0, "SWARM"))
    s = push.Sender(mock.url, "tk_test", outbox, batch=3)
    assert s.pending() == 8
    assert s.flush() == 8
    assert len(mock.events) == 8 and mock.requests == 4    # 1 swarm batch + 3 trend batches of ≤ 3
    assert s.pending() == 0 and s.flush() == 0 and mock.requests == 4


def test_failure_keeps_outbox_and_retry_is_idempotent(mock, outbox):
    for n in range(4):
        push.emit(sig(n))
    s = push.Sender(mock.url, "tk_test", outbox, batch=2)
    mock.fail = [503]
    with pytest.raises(push.PostError) as e:
        s.flush()
    assert e.value.status == 503 and s.pending() == 4      # nothing acknowledged, nothing lost
    assert s.flush() == 4 and len(mock.events) == 4
    s.offsets = {}                                         # lost sent.json: everything is resent …
    assert s.flush() == 4 and len(mock.events) == 4        # … and the backend dedupes on event_id


def test_partial_success_resumes_after_restart(mock, outbox):
    for n in range(4):
        push.emit(sig(n))
    s = push.Sender(mock.url, "tk_test", outbox, batch=2)
    real = s.post

    def first_ok_then_down(url, key, payload):            # backend dies after the first batch
        if mock.requests >= 1:
            raise push.PostError(500)
        return real(url, key, payload)

    s.post = first_ok_then_down
    with pytest.raises(push.PostError):
        s.flush()
    assert len(mock.events) == 2
    s2 = push.Sender(mock.url, "tk_test", outbox, batch=2)  # new process reads sent.json
    assert s2.pending() == 2 and s2.flush() == 2 and len(mock.events) == 4


def test_bad_key_raises_and_keeps(mock, outbox):
    push.emit(sig(1))
    s = push.Sender(mock.url, "tk_wrong", outbox)
    with pytest.raises(push.PostError) as e:
        s.flush()
    assert e.value.status == 401 and s.pending() == 1


def test_network_down_raises(outbox):
    push.emit(sig(1))
    s = push.Sender("http://127.0.0.1:9/api/v1/triad/events", "tk_test", outbox)
    with pytest.raises(push.PostError) as e:
        s.flush()
    assert e.value.status is None and s.pending() == 1


def test_422_moves_batch_aside(mock, outbox):
    bad = sig(1)
    bad["schema"] = "other"
    push.emit(bad)
    push.emit(sig(2))
    s = push.Sender(mock.url, "tk_test", outbox, batch=1)
    assert s.flush() == 2
    assert list(mock.events) == ["triad-trend-1002-signal"]
    assert "triad-trend-1001-signal" in (outbox / "rejected.jsonl").read_text(encoding="utf-8")
    assert s.pending() == 0


def test_torn_last_line_waits(mock, outbox):
    push.emit(sig(1))
    with open(outbox / "trend.jsonl", "a", encoding="utf-8") as f:
        f.write('{"event_id": "half')                    # a writer died mid-line
    s = push.Sender(mock.url, "tk_test", outbox)
    assert s.flush() == 1
    with open(outbox / "trend.jsonl", "a", encoding="utf-8") as f:
        f.write('"x\n')                                   # line completed later, still broken JSON → skipped
    push.emit(sig(2))
    assert s.flush() == 1 and len(mock.events) == 2


def test_rate_limit_60_per_minute(mock, outbox):
    for n in range(5):
        push.emit(sig(n))
    waits = []
    s = push.Sender(mock.url, "tk_test", outbox, batch=1, sleep=waits.append)
    assert s.flush() == 5 and mock.requests == 5
    assert len(waits) == 4 and all(0.9 < w <= 1.0 for w in waits)     # ≥ 1 s between requests


def test_backoff():
    assert [push.backoff(k) for k in (1, 2, 3, 7, 20)] == [5, 10, 20, 300, 300]


def test_heartbeat_once_per_minute(outbox):
    t = [1764594000.0]
    hb = push.Heartbeat("LEVELS", "run_live", clock=lambda: t[0])
    hb.tick(open_positions=1)
    t[0] += 30
    hb.error()
    hb.tick(open_positions=1)
    t[0] += 31
    hb.tick(open_positions=2)
    rows = [json.loads(x) for x in (outbox / "levels.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [r["event_id"] for r in rows] == ["triad-levels-hb-202512011300", "triad-levels-hb-202512011301"]
    assert rows[1]["data"]["errors_since_last"] == 1 and rows[1]["data"]["open_positions"] == 2


def deal(ticket, pos, magic, entry, typ, price, t, comment="", reason=3, profit=0.0):
    return SimpleNamespace(ticket=ticket, position_id=pos, magic=magic, symbol="GOLD", entry=entry, type=typ,
                           reason=reason, volume=0.05, price=price, profit=profit, commission=-0.35, swap=0.0, fee=0.0,
                           time=t, comment=comment)


def test_deal_watcher(tmp_path):
    t0 = 1764594000
    deals = [deal(1, 77, 550005, 0, 0, 2650.0, t0, "I5_17645940002"),
             deal(2, 77, 550005, 1, 1, 2665.0, t0 + 600, "[tp]", reason=3, profit=75.0),
             deal(3, 88, 550020, 0, 1, 2660.0, t0 + 60, "IF_17645940600"),
             deal(4, 99, 123456, 0, 0, 2660.0, t0 + 60, "other EA")]
    w = push.DealWatcher(lambda f, t: [d for d in deals if f.timestamp() <= d.time <= t.timestamp()],
                         tmp_path / "deals.json")
    w.sl_dist = {"triad-trend-17645940002": 10.0}
    ev = w.poll(pd.Timestamp(t0 + 900, unit="s", tz="UTC"))
    assert [(e["type"], e["setup_id"]) for e in ev] == [
        ("trade_opened", "triad-trend-17645940002"), ("trade_opened", "triad-swarm-17645940600"),
        ("trade_closed", "triad-trend-17645940002")]
    closed = ev[2]["data"]
    assert closed["r"] == 1.5 and closed["exit_reason"] == "ea" and closed["costs_usd"] == -0.35
    assert w.poll(pd.Timestamp(t0 + 900, unit="s", tz="UTC")) == []          # already done
    deals.append(deal(5, 88, 550020, 1, 0, 2675.0, t0 + 1200, "[sl 2675.00]", reason=4, profit=-75.0))
    w2 = push.DealWatcher(w.deals_fn, tmp_path / "deals.json")                # restart keeps the open map
    ev = w2.poll(pd.Timestamp(t0 + 1300, unit="s", tz="UTC"))
    assert len(ev) == 1 and ev[0]["setup_id"] == "triad-swarm-17645940600" and ev[0]["data"]["exit_reason"] == "sl"
    assert ev[0]["data"]["r"] is None                                         # stop unknown: backend can join on signal
