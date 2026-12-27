"""Gold signal service (signals only; nothing is ever sent to the broker).

Live:    python scripts/run_live.py                 (MT5 must be open; Telegram from .env, else dry-run)
Dry-run: python scripts/run_live.py --dry-run       (prints messages, writes data/live/messages.log)
Replay:  python scripts/run_live.py --replay 2025-10-01 2025-12-31 --state data/live_replay --fresh
         (historical bars served day by day; never sends to Telegram)
"""
import argparse
import json
import sys
import time
from pathlib import Path

import pandas as pd

from tsr import calendar as cal_mod
from tsr import config
from tsr.levels import htf_atr
from tsr.live.engine import Signal, SignalEngine
from tsr.live.feed import MT5Feed, ReplayFeed
from tsr.live import push
from tsr.live.notify import Notifier, brief_text, close_text, signal_text, skip_text
from tsr.live.tracker import Tracker


def stats(tr: Tracker) -> dict:
    out = {}
    for b in ("V12", "COMPRESS", "REV2", "ADD"):
        h = tr.history(b)
        r = (h.r.astype(float) * (h.weight.astype(float) if len(h) else 1)) if len(h) else pd.Series(dtype=float)
        out[b] = {"n": len(h), "sum": r.sum() if len(h) else 0.0, "avg": h.r.astype(float).mean() if len(h) else 0.0}
    h = tr.history("V12")
    if len(h) and "info" in h:                     # confidence sizing (observation): same trades, model-based size
        cw = h["info"].map(lambda s: json.loads(s).get("conf_size") if isinstance(s, str) else None).astype(float)
        out["V12 👁 بحجم الثقة"] = {"n": int(cw.notna().sum()), "sum": float((h.r.astype(float) * cw).sum()),
                                    "avg": float((h.r.astype(float) * cw).mean())}
    return out


BRIDGE = {"path": None}          # <MT5 Common>/Files/v12_signals.csv when live (EA instance #2 executes V12; 2026-11-27)
BRIDGE_HEADER = "id,sig_utc,side,sl_dist,exit_utc,score,ref_price,weight\n"


def v12_id(sig: Signal, pos) -> int:
    """Bridge id of an accepted V12 signal; several V12 positions may share a minute and side."""
    return int(pd.Timestamp(sig.ts).timestamp()) * 100 + (pos.pid % 100)


def levels_sid(sig: Signal, pos) -> str:
    """Backend setup_id: V12 = the bridge id (the EA's order comment); observation books = book + tracker id."""
    return push.setup_id("LEVELS", v12_id(sig, pos) if sig.book == "V12" else f"{sig.book.lower()}-{pos.pid}")


def push_signal(sig: Signal, pos, why) -> None:
    side = "buy" if sig.side > 0 else "sell"
    if pos is None:
        push.emit(push.event("LEVELS", "signal_skipped", {"book": sig.book, "side": side, "ref_price": sig.ref_price,
                                                          "reason": why, "detail": sig.info, "why": sig.why}, ts=sig.ts))  # detail
        # (level, group…) keeps two skips of the same minute apart: their event_id hashes the data
        return
    push.emit(push.event("LEVELS", "signal", {
        "book": sig.book, "side": side, "ref_price": sig.ref_price, "sl_dist": sig.sl_dist, "tp_dist": sig.tp_dist,
        "exit_utc": push.iso(sig.force_exit), "score": sig.info.get("score"), "weight": sig.weight,
        "executed_by_ea": sig.book == "V12", "detail": sig.info, "why": sig.why}, ts=sig.ts, sid=levels_sid(sig, pos), seq=1))


def push_paper_close(p) -> None:
    """Tracker (virtual) result; for V12 the real fill comes separately as trade_closed from MT5."""
    sid = push.setup_id("LEVELS", (int(pd.Timestamp(p.signal_ts).timestamp()) * 100 + p.pid % 100) if p.book == "V12"
                        else f"{p.book.lower()}-{p.pid}")
    push.emit(push.event("LEVELS", "paper_closed", {"book": p.book, "entry_price": p.entry, "exit_price": p.exit,
                                                    "exit_reason": p.reason, "r": p.r, "weight": p.weight},
                         ts=p.exit_ts, sid=sid, seq=4))


def bridge_v12(sig: Signal, pos) -> None:
    """Append an accepted V12 signal for the MT5 bridge EA (same format as INTRA-5 + weight column: 2.0 for v1.2's top 2%)."""
    path = BRIDGE["path"]
    if path is None or sig.book != "V12" or pos is None:
        return
    sig_utc = int(pd.Timestamp(sig.ts).timestamp())
    sid = v12_id(sig, pos)
    line = (f"{sid},{sig_utc},{sig.side},{sig.sl_dist:.3f},{int(pd.Timestamp(sig.force_exit).timestamp())},"
            f"{float(sig.info.get('score', 0.0)):.4f},{sig.ref_price:.2f},{sig.weight:g}")
    with open(path, "a", encoding="ascii") as f:
        f.write(line + "\n")


def step(feed, engine: SignalEngine, tr: Tracker, nt: Notifier, replay: bool = False) -> int:
    new = feed.poll()
    if new.empty:
        return 0
    bars = feed.bars
    after = new.index[0] - pd.Timedelta(minutes=1)
    sigs, brief = engine.evaluate(bars, after)
    for t_, d_ in engine.near:                 # near misses (push is off in replays)
        push.emit(push.candidate_event("LEVELS", t_, d_))
    by_bar = {}
    for s in sigs:
        by_bar.setdefault(s.bar_ts, []).append(s)
    atr = htf_atr(bars, "1h", 24)
    for ts, row in new.iterrows():
        for p in tr.on_bar(ts, row.open, row.high, row.low, row.close, row.spread):
            if p.extra.get("closed"):
                nt.send(close_text(p))
                push_paper_close(p)
                if p.book == "COMPRESS":
                    msg = tr.compress_check()
                    if msg:
                        nt.send(msg)
            p.extra.pop("filled", None)
        a_ = float(atr.get(ts, float("nan")))
        for ad in tr.scan_adds(ts, row.high, row.low, row.close, a_):        # ADD observation (docs/SYSTEM_SPEC.md)
            close_ts = ts + pd.Timedelta(minutes=1)
            day = (ts.tz_convert("America/New_York") + pd.Timedelta(hours=6)).tz_localize(None).normalize()
            fe = engine._news_exit(pd.DatetimeIndex([close_ts]), pd.DatetimeIndex([day]))[0]
            s = Signal("ADD", ts=close_ts, bar_ts=ts, side=ad["side"], ref_price=float(row.close), sl_dist=1.5 * a_,
                       tp_dist=None, weight=0.5, force_exit=fe, info={"parent": ad["parent"], "depth": ad["depth"]})
            pos, why = tr.accept(s)
            nt.send(signal_text(s, pos, nt.risk_usd) if pos else skip_text(s, why))
            push_signal(s, pos, why)
        for s in by_bar.get(ts, []):
            pos, why = tr.accept(s)
            nt.send(signal_text(s, pos, nt.risk_usd) if pos else skip_text(s, why))
            push_signal(s, pos, why)
            if not replay:
                bridge_v12(s, pos)
    if brief:
        nt.send(brief_text(brief, tr.open, stats(tr)))
    tr.save()
    return len(new)


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")   # Arabic text on a Windows console
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--replay", nargs=2, metavar=("START", "END"))
    ap.add_argument("--state", default=str(config.DATA / "live"))
    ap.add_argument("--fresh", action="store_true", help="ignore saved open positions")
    ap.add_argument("--interval", type=float, default=5.0)
    ap.add_argument("--lockbox", action="store_true", help="replay may read 2026 data (gold lockbox already spent)")
    ap.add_argument("--no-bridge", action="store_true", help="do not write V12 signals for the MT5 bridge EA")
    a = ap.parse_args()
    cal = cal_mod.load_all()          # includes 2026 and scheduled future releases
    engine = SignalEngine(cal)
    tr = Tracker(Path(a.state), fresh=a.fresh)
    if a.replay:
        nt = Notifier(dry_run=True, log_path=Path(a.state) / "messages.log", quiet=True)
        feed = ReplayFeed(*a.replay, allow_lockbox=a.lockbox)
        while not feed.done():
            step(feed, engine, tr, nt, replay=True)
        print("replay done:", stats(tr))
        return
    nt = Notifier(dry_run=a.dry_run)
    push.enable()                        # outbox only (scripts/triad_push.py sends it); replays never push
    hb = push.Heartbeat("LEVELS", "run_live")
    feed = MT5Feed()
    if not a.no_bridge:
        BRIDGE["path"] = Path(feed.mt5.terminal_info().commondata_path) / "Files" / "v12_signals.csv"
        BRIDGE["path"].parent.mkdir(parents=True, exist_ok=True)
        if not BRIDGE["path"].exists():
            BRIDGE["path"].write_text(BRIDGE_HEADER, encoding="ascii")
    last_cal = cal.ts.max()
    nt.send(f"🚀 خدمة إشارات الذهب اشتغلت ({'تجربة بدون إرسال' if nt.dry else 'تليجرام'}). "
            f"آخر حدث بالأجندة الاقتصادية: {pd.Timestamp(last_cal):%Y-%m-%d}.")
    if tr.last_bar:                      # catch up on bars missed while the service was off
        missed = feed.bars[feed.bars.index > pd.Timestamp(tr.last_bar)]
        for ts, row in missed.iterrows():
            for p in tr.on_bar(ts, row.open, row.high, row.low, row.close, row.spread):
                if p.extra.get("closed"):
                    nt.send(close_text(p))
                    push_paper_close(p)
        tr.save()
    while True:
        try:
            step(feed, engine, tr, nt)
            hb.tick(last_bar_utc=push.iso(feed.bars.index[-1]), open_positions=len(tr.open))
        except Exception as e:  # noqa: BLE001  (keep running; report once)
            nt.send(f"⚠️ خطأ بالخدمة: {type(e).__name__}: {e}")
            hb.error()
            push.emit(push.alert_event("LEVELS", "error", f"{type(e).__name__}: {e}"))
            time.sleep(30)
        time.sleep(a.interval)


if __name__ == "__main__":
    main()
