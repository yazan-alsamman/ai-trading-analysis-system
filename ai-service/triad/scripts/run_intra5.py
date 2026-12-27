"""INTRA-5 live signal writer for the MT5 bridge EA (mql5/INTRA5_Bridge.mq5). This script NEVER sends orders itself.

Every closed M1 bar: candidates at that bar (src/tsr/intra5.py) → score with models/intra5_live.pkl → if score ≥ the month's
threshold, keep the better side of that minute and append one line to <MT5 Common>/Files/intra5_signals.csv:
    id,sig_utc,side,sl_dist,exit_utc,score,ref_price          (times = UTC epoch seconds)
The EA opens it (risk % of equity, stop = sl_dist, no TP) and closes it at exit_utc.
On the first poll of a new month the model is retrained (scripts/intra5_train_live.py).
usage: python scripts/run_intra5.py [--dry-run] [--interval 3]
"""
import argparse
import pickle
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

from tsr import calendar as cal_mod
from tsr import config, intra5
from tsr.live import push
from tsr.live import why as why_mod
from tsr.live.feed import MT5Feed
from tsr.live.notify import Notifier

MODEL = config.ROOT / "models" / "intra5_live.pkl"
LOG = config.DATA / "live" / "intra5_signals_log.csv"
HEADER = "id,sig_utc,side,sl_dist,exit_utc,score,ref_price\n"
WORK_DAYS = 120                     # bars used for features (daily ATR EWM needs ~3 months to converge)


def load_model():
    with open(MODEL, "rb") as f:
        art = pickle.load(f)
    assert art["feat"] == intra5.FEAT, "feature list changed: retrain"
    if art.get("kind") != "regens3":
        return None                                   # old single-classifier model: retrain as C+D
    return art


def ensure_month(art, nt):
    cur = str(pd.Timestamp.now(tz="UTC").tz_convert(None).to_period("M"))
    if art is not None and art["month"] == cur and art.get("kind") == "regens3":
        return art
    nt.send(f"🔧 INTRA-5: تدريب نموذج شهر {cur} على آخر 12 شهر…")
    subprocess.run([sys.executable, str(config.ROOT / "scripts" / "intra5_train_live.py"), "--month", cur], check=True)
    art = load_model()
    nt.send(f"✅ INTRA-5: نموذج {art['month']} جاهز — العتبة {art['thr']:.4f} (حوالي {intra5.PER_DAY} صفقات باليوم)")
    push.emit(push.model_event("TREND", art))
    return art


def signals_at(bars: pd.DataFrame, new_idx: np.ndarray, cal, art, near: list | None = None) -> pd.DataFrame:
    """Scored candidates on the given bar positions; returns the selected (one side per minute) rows.
    `near` (optional list): gets (decision time, candidate_scored data) for each minute with candidates but no signal."""
    b = intra5.base(bars)
    C = intra5.candidates(bars, b, start_i=int(new_idx.min()))
    C = C[C.i.isin(new_idx)]
    if C.empty:
        return C
    R = intra5.rows(bars, b, C, cal)
    models = art.get("models", art.get("model"))
    R["score"] = intra5.predict(models, R[intra5.FEAT])
    if near is not None:
        try:
            close = bars.close.to_numpy()
            for i_, g in R.groupby("i", sort=True):
                if (g.score >= art["thr"]).any():
                    continue
                k = g.score.idxmax()
                w = why_mod.why_trend(models, R.loc[[k], intra5.FEAT], float(R.at[k, "score"]), art["thr"], art.get("month"))
                near.append((R.at[k, "sig_close"], why_mod.near_miss(
                    "TREND", int(R.at[k, "side"]), float(R.at[k, "score"]), art["thr"], float(close[i_]), w,
                    {"ctype": int(R.at[k, "ctype"]), "with_trigger": int(R.at[k, "with_trigger"]), "model_month": art["month"]})))
        except Exception:  # noqa: BLE001 — near misses are optional; never cost a signal
            near.clear()
    R = R[R.score >= art["thr"]]
    if R.empty:
        return R
    R = R.sort_values(["i", "score"], ascending=[True, False]).drop_duplicates("i")
    R["ref_price"] = bars.close.to_numpy()[R.i.to_numpy()]
    R["why"] = [why_mod.why_trend(models, R.loc[[k], intra5.FEAT], float(R.at[k, "score"]), art["thr"], art.get("month"))
                for k in R.index]
    return R


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="no Telegram; signals are still written for the EA")
    ap.add_argument("--interval", type=float, default=3.0)
    a = ap.parse_args()
    nt = Notifier(dry_run=a.dry_run, log_path=config.DATA / "live" / "intra5_messages.log")
    push.enable()                       # outbox only; scripts/triad_push.py sends it
    hb = push.Heartbeat("TREND", "run_intra5")
    cal = cal_mod.load_all()
    art = load_model() if MODEL.exists() else None
    art = ensure_month(art, nt)
    feed = MT5Feed(days=WORK_DAYS)
    common = Path(feed.mt5.terminal_info().commondata_path) / "Files"
    common.mkdir(parents=True, exist_ok=True)
    sig_file = common / "intra5_signals.csv"
    if not sig_file.exists():
        sig_file.write_text(HEADER, encoding="ascii")
    if not LOG.exists():
        LOG.parent.mkdir(parents=True, exist_ok=True)
        LOG.write_text("id,sig_utc,side,sl_dist,exit_utc,score,ref_price,ctype,with_trigger\n", encoding="ascii")
    nt.send(f"🚀 INTRA-5 اشتغل — نموذج {art['month']}، الإشارات بتنكتب لـ {sig_file.name} للـ EA. آخر شمعة {feed.bars.index[-1]:%Y-%m-%d %H:%M} UTC")
    while True:
        try:
            art = ensure_month(art, nt)
            new = feed.poll()
            if len(new):
                bars = feed.bars
                age = (pd.Timestamp.now(tz="UTC") - (bars.index[-1] + pd.Timedelta(minutes=1))).total_seconds()
                if age > 180:                      # stale catch-up bars: never signal the past
                    continue
                pos = np.arange(len(bars) - len(new), len(bars))
                near = []
                S = signals_at(bars, pos, cal, art, near=near)
                for t_, d_ in near:                 # near misses: the app can answer "why no trade?" for these minutes
                    push.emit(push.candidate_event("TREND", t_, d_))
                for r in S.itertuples():
                    sig = int(pd.Timestamp(r.sig_close).timestamp())
                    sid = sig * 10 + (r.side + 1)
                    line = f"{sid},{sig},{r.side},{r.sl_dist:.3f},{int(pd.Timestamp(r.force_exit).timestamp())},{r.score:.4f},{r.ref_price:.2f}"
                    with open(sig_file, "a", encoding="ascii") as f:
                        f.write(line + "\n")
                    with open(LOG, "a", encoding="ascii") as f:
                        f.write(line + f",{r.ctype},{r.with_trigger}\n")
                    push.emit(push.event("TREND", "signal", {
                        "side": "buy" if r.side > 0 else "sell", "ref_price": float(r.ref_price), "sl_dist": float(r.sl_dist),
                        "exit_utc": push.iso(r.force_exit), "score": float(r.score), "threshold": float(art["thr"]),
                        "weight": 1.0, "executed_by_ea": True,
                        "detail": {"ctype": int(r.ctype), "with_trigger": int(r.with_trigger), "model_month": art["month"]},
                        "why": r.why},
                        ts=r.sig_close, sid=push.setup_id("TREND", sid), seq=1))
                    nt.send(f"{'🟢 شراء' if r.side > 0 else '🔴 بيع'} INTRA-5 GOLD @ {r.ref_price:.2f} — ستوب ${r.sl_dist:.2f} "
                            f"({'كسر مستوى' if r.ctype else 'تراجع بترند'})، بدون هدف، خروج "
                            f"{pd.Timestamp(r.force_exit).tz_convert('America/New_York'):%H:%M} NY — R متوقع {r.score:+.3f}")
            hb.tick(last_bar_utc=push.iso(feed.bars.index[-1]), model_month=art["month"])
        except Exception as e:  # noqa: BLE001
            nt.send(f"⚠️ INTRA-5 خطأ: {type(e).__name__}: {e}")
            hb.error()
            push.emit(push.alert_event("TREND", "error", f"{type(e).__name__}: {e}"))
            time.sleep(30)
        time.sleep(a.interval)


if __name__ == "__main__":
    main()
