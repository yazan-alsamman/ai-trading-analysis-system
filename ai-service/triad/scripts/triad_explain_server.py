"""POST /explain on the TRIAD VPS (contract triad-explain/0.1, docs/TRIAD_EXPLAIN.md).

The one inbound door on the VPS, so it is deliberately narrow:
- its own process, READ-ONLY: M1 bars and open GOLD positions from the MT5 terminal, the model files, the calendar.
  It never sends orders, never writes the EA bridge files, never touches the live services' state or outbox;
- the client IP must be in TSR_EXPLAIN_ALLOW (comma-separated) and the X-API-Key header must equal TSR_EXPLAIN_KEY
  (both in triad/.env or the environment; the server refuses to start without them);
- one request at a time (the CPU is shared with the live bots): a second one waits ≤ 5 s, then 429; ≤ 10 requests a
  minute; body ≤ 8 KB;
- HTTPS when vps/explain_cert.pem + vps/explain_key.pem exist (scripts/triad_explain_cert.py makes them), else HTTP.

usage:  .venv\\Scripts\\python.exe scripts\\triad_explain_server.py [--port 8443] [--offline-until 2025-12-01]
        (vps\\start_triad.bat starts it through vps\\run_service.bat, auto-restart)
"""
from __future__ import annotations

import argparse
import hmac
import json
import os
import ssl
import sys
import threading
import time
import traceback
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import triad_explain as TE  # noqa: E402
import triad_why as TW  # noqa: E402

from tsr import calendar as cal_mod  # noqa: E402
from tsr import config, intraf  # noqa: E402
from tsr.live import push  # noqa: E402
from tsr.live.notify import load_env  # noqa: E402

MAX_BODY = 8 * 1024
WAIT_S = 5.0
PER_MIN = 10
CERT = config.ROOT / "vps" / "explain_cert.pem"
KEY = config.ROOT / "vps" / "explain_key.pem"
LOG = config.DATA / "live" / "explain.log"
MOM_DIR = config.DATA / "live" / "oldsig_explain"          # never the live SWARM folder (data/live/oldsig)


def _empty_moments() -> pd.DataFrame:
    return pd.DataFrame({"group": pd.Series(dtype=str), "dir": pd.Series(dtype=float),
                         "time_utc": pd.Series(dtype="datetime64[ns, UTC]")})


class MT5Source:
    """Read-only: a rolling M1 buffer (refreshed per request) and TRIAD's open GOLD positions."""

    def __init__(self, days: int = TW.DAYS):
        from tsr.live.feed import MT5Feed
        self.feed = MT5Feed(days=days)

    def bars(self) -> pd.DataFrame:
        self.feed.poll()
        return self.feed.bars

    def positions(self) -> list[dict]:
        mt5 = self.feed.mt5
        out = []
        for p in mt5.positions_get() or []:
            if p.magic in push.BRAIN_OF_MAGIC and str(p.symbol).upper().startswith(("GOLD", "XAU")):
                out.append({"brain": push.BRAIN_OF_MAGIC[p.magic], "side": "buy" if p.type == 0 else "sell",
                            "lots": float(p.volume), "entry_price": float(p.price_open),
                            "stop": float(p.sl) or None, "opened_utc": push.iso(pd.Timestamp(p.time, unit="s", tz="UTC"))})
        return out


class ParquetSource:
    """Offline test source: research bars up to a fixed time (no MT5, no positions)."""

    def __init__(self, until: str, days: int = TW.DAYS):
        end = pd.Timestamp(until, tz="UTC")
        from tsr.data import lockbox_path
        self.b = TW.load_bars("XAUUSD", start=str((end - pd.Timedelta(days=days)).tz_convert(None)),
                              allow_lockbox=lockbox_path("XAUUSD").exists())
        self.b = self.b[self.b.index < end]

    def bars(self) -> pd.DataFrame:
        return self.b

    def positions(self):
        return None


class ExplainApp:
    """Transport-free core, so it can be tested without sockets or MT5."""

    def __init__(self, key: str, allow: set[str], source, cal, arts: dict, mom_fn=None, clock=time.monotonic):
        if not key or len(key) < 20:
            raise SystemExit("TSR_EXPLAIN_KEY missing or shorter than 20 characters")
        if not allow:
            raise SystemExit("TSR_EXPLAIN_ALLOW is empty: list the backend server IP(s)")
        self.key, self.allow, self.src, self.cal, self.arts = key, allow, source, cal, arts
        self.mom_fn = mom_fn
        self.clock = clock
        self.lock = threading.Lock()
        self.calls: deque[float] = deque()
        self.mtimes = {br: self._mtime(br) for br in arts}

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _mtime(br):
        p = TW.MODELS.get(br)
        return p.stat().st_mtime if p is not None and p.exists() else None

    def _reload_models(self):
        """The live services retrain monthly; pick up the new files without a restart."""
        for br in list(self.arts):
            m = self._mtime(br)
            if m is not None and m != self.mtimes.get(br):
                self.arts[br] = TW._load(br)
                self.mtimes[br] = m

    def _rate_ok(self) -> bool:
        now = self.clock()
        while self.calls and now - self.calls[0] > 60:
            self.calls.popleft()
        if len(self.calls) >= PER_MIN:
            return False
        self.calls.append(now)
        return True

    @staticmethod
    def _err(http, code, msg, cid=None):
        return http, {"schema": TE.SCHEMA, "chart_analysis_id": cid, "error": code, "http": http, "detail": msg}

    # ------------------------------------------------------------------ main
    def handle(self, method: str, path: str, client_ip: str, headers: dict, body: bytes) -> tuple[int, dict]:
        if client_ip not in self.allow:
            return 403, {"error": "forbidden"}                      # say nothing else to strangers
        if not hmac.compare_digest(str(headers.get("x-api-key", "")), self.key):
            return self._err(401, "bad_key", "X-API-Key missing or wrong")
        if method == "GET" and path == "/health":
            return 200, {"ok": True, "schema": TE.SCHEMA, "models": {b: a.get("month", a.get("train_end"))
                                                                    for b, a in self.arts.items()}}
        if method != "POST" or path != "/explain":
            return self._err(404, "not_found", "POST /explain or GET /health")
        if len(body) > MAX_BODY:
            return self._err(400, "body_too_large", f"≤ {MAX_BODY} bytes")
        try:
            req = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return self._err(400, "bad_json", "body is not JSON")
        cid = req.get("chart_analysis_id") if isinstance(req, dict) else None
        if not isinstance(req, dict):
            return self._err(400, "bad_json", "body must be a JSON object")
        if not self._rate_ok():
            return self._err(429, "busy", f"more than {PER_MIN} requests a minute", cid)
        if not self.lock.acquire(timeout=WAIT_S):
            return self._err(429, "busy", "another explain is running", cid)
        try:
            TE.validate(req)
            self._reload_models()
            bars = self.src.bars()
            try:
                pos = self.src.positions()
            except Exception:  # noqa: BLE001
                pos = None
            return 200, TE.build(req, bars, self.cal, self.arts, mom_fn=self.mom_fn, open_positions=pos)
        except TE.ExplainError as e:
            detail = e.message
            try:
                detail = json.loads(detail)
            except (TypeError, ValueError):
                pass
            return self._err(e.http, e.code, detail, cid)
        except Exception as e:  # noqa: BLE001
            _log(f"error {cid}: {type(e).__name__}: {e}\n{traceback.format_exc()}")
            return self._err(500, "internal", type(e).__name__, cid)
        finally:
            self.lock.release()


def _log(line: str) -> None:
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(f"{pd.Timestamp.now(tz='UTC'):%Y-%m-%d %H:%M:%S} {line}\n")
    except OSError:
        pass


def make_handler(app: ExplainApp):
    class H(BaseHTTPRequestHandler):
        server_version = "triad-explain"
        sys_version = ""

        def _go(self, method):
            t0 = time.perf_counter()
            n = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(min(n, MAX_BODY + 1)) if n else b""
            hdrs = {k.lower(): v for k, v in self.headers.items()}
            code, out = app.handle(method, self.path.split("?")[0], self.client_address[0], hdrs, body)
            data = json.dumps(out, ensure_ascii=False, default=str).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            _log(f"{self.client_address[0]} {method} {self.path} {code} {out.get('error', out.get('verdict', ''))} "
                 f"{int((time.perf_counter() - t0) * 1000)}ms {out.get('chart_analysis_id', '')}")

        def do_POST(self):  # noqa: N802
            self._go("POST")

        def do_GET(self):  # noqa: N802
            self._go("GET")

        def log_message(self, *a):          # no stderr noise; explain.log has one line per request
            pass

    return H


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8443)
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--offline-until", help="TEST ONLY: serve research bars up to this UTC time instead of MT5")
    a = ap.parse_args()
    env = load_env()
    key = os.environ.get("TSR_EXPLAIN_KEY") or env.get("TSR_EXPLAIN_KEY", "")
    allow = {x.strip() for x in (os.environ.get("TSR_EXPLAIN_ALLOW") or env.get("TSR_EXPLAIN_ALLOW", "")).split(",")
             if x.strip()}
    arts = {br: TW._load(br) for br in ("LEVELS", "TREND", "SWARM") if TW.MODELS[br].exists()}

    def mom_fn(bars):
        try:
            return intraf.old_moments(bars, MOM_DIR)
        except Exception:  # noqa: BLE001
            return _empty_moments()

    src = ParquetSource(a.offline_until) if a.offline_until else MT5Source()
    app = ExplainApp(key, allow, src, cal_mod.load_all(), arts, mom_fn=mom_fn)
    srv = ThreadingHTTPServer((a.host, a.port), make_handler(app))
    scheme = "http"
    if CERT.exists() and KEY.exists():
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        ctx.load_cert_chain(CERT, KEY)
        srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
        scheme = "https"
    msg = (f"triad-explain on {scheme}://{a.host}:{a.port}/explain — allow {sorted(allow)}, models "
           f"{ {b: x.get('month', x.get('train_end')) for b, x in arts.items()} }")
    print(msg)
    _log("start " + msg)
    srv.serve_forever()


if __name__ == "__main__":
    main()
