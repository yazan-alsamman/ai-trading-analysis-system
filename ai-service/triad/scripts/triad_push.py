"""TRIAD → backend sender (docs/BACKEND_PUSH.md). The fourth VPS service; it never touches orders.

Every few seconds:
  1. MT5 deal history of the three TRIAD magics (read-only) → trade_opened / trade_closed events in the outbox;
  2. every complete outbox line not yet acknowledged → POST TSR_BACKEND_URL in batches of ≤ 500 (Bearer TSR_BACKEND_KEY).
On any send failure the outbox is kept and the next try waits 5 s, 10, 20, … ≤ 5 min. Nothing is ever dropped
except events the backend rejects with 422 (kept in data/live/outbox/rejected.jsonl).
Config: TSR_BACKEND_URL and TSR_BACKEND_KEY in triad/.env (never in git) or the environment. Without them it only
collects deal events (no sending), so the outbox is complete once the backend is ready.

usage: python scripts/triad_push.py [--interval 5] [--no-mt5] [--once]
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

import pandas as pd

from tsr import config
from tsr.live import push
from tsr.live.notify import load_env

STATE = config.DATA / "live" / "outbox" / "deals_state.json"


class StopCache:
    """setup_id → sl_dist from the signal events in the outbox (so trade_closed can carry R). Reads only new lines."""

    def __init__(self, outbox: Path):
        self.dir, self.pos, self.map = outbox, {}, {}

    def update(self) -> dict:
        for f in self.dir.glob("*.jsonl"):
            if f.name == "rejected.jsonl":
                continue
            with open(f, "rb") as fh:
                fh.seek(self.pos.get(f.name, 0))
                raw = fh.read()
            cut = raw.rfind(b"\n") + 1
            self.pos[f.name] = self.pos.get(f.name, 0) + cut
            for line in raw[:cut].splitlines():
                try:
                    e = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if e.get("type") == "signal" and e.get("setup_id") and e["data"].get("sl_dist"):
                    self.map[e["setup_id"]] = float(e["data"]["sl_dist"])
        return self.map


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--interval", type=float, default=5.0)
    ap.add_argument("--no-mt5", action="store_true", help="send the outbox only; no deal history")
    ap.add_argument("--once", action="store_true", help="one pass, then exit (for checks)")
    a = ap.parse_args()
    env = load_env()
    url = os.environ.get("TSR_BACKEND_URL") or env.get("TSR_BACKEND_URL")
    key = os.environ.get("TSR_BACKEND_KEY") or env.get("TSR_BACKEND_KEY")
    push.enable()
    sender = push.Sender(url, key) if url and key else None
    stops = StopCache(push.OUTBOX)
    watcher = None
    if not a.no_mt5:
        import MetaTrader5 as mt5
        if not mt5.initialize():
            raise SystemExit(f"MT5 initialize failed: {mt5.last_error()}")
        watcher = push.DealWatcher(lambda f, t: mt5.history_deals_get(f, t), STATE)
    print(f"triad_push: {'sending to ' + url if sender else 'NO TSR_BACKEND_URL/KEY: collecting only'}; "
          f"MT5 deals {'on' if watcher else 'off'}")
    failures, next_try = 0, 0.0
    while True:
        try:
            if watcher is not None:
                watcher.sl_dist = stops.update()
                for ev in watcher.poll():
                    push.emit(ev)
            if sender is not None and time.time() >= next_try:
                n = sender.flush()
                if n:
                    print(f"{pd.Timestamp.now(tz='UTC'):%Y-%m-%d %H:%M:%S} sent {n}")
                failures = 0
        except push.PostError as e:
            failures += 1
            wait = push.backoff(failures)
            next_try = time.time() + wait
            print(f"{pd.Timestamp.now(tz='UTC'):%Y-%m-%d %H:%M:%S} send failed ({e}); retry in {wait:.0f} s")
        except Exception as e:  # noqa: BLE001  (keep running)
            print(f"triad_push error: {type(e).__name__}: {e}")
            time.sleep(30)
        if a.once:
            return
        time.sleep(a.interval)


if __name__ == "__main__":
    main()
