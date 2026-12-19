"""INTRA-F-6 FIX + arm F (consensus of the old strategies, scripts/oldsig_gen.py) live signal writer for the MT5 bridge EA (mql5_intraf/INTRAF_Bridge.mq5). FORWARD DEMO TEST (docs/INTRA_F.md
Phase F). This script NEVER sends orders itself.

Every closed M1 bar: six-family candidates at that bar (src/tsr/intraf.py) → Phase F rules (skip $15/H1 ATR < 0.6, no entry
≤ 5 min before a USD high-impact release) → best family score with models/intraf_live.pkl → if score ≥ the month's threshold,
keep the better side of that minute and append one line to <MT5 Common>/Files/intraf_signals.csv:
    id,sig_utc,side,sl_dist,exit_utc,score,ref_price          (times = UTC epoch seconds)
The EA opens it (fixed lot or risk %, stop $15, no TP) and closes it at exit_utc.
On the first poll of a new month the models are retrained (scripts/intraf_train_live.py).
usage: python scripts/run_intraf.py [--dry-run] [--interval 3]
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
from tsr import config, intra5, intraf
from tsr.live import push
from tsr.live import why as why_mod
from tsr.live.feed import MT5Feed
from tsr.live.notify import Notifier

MODEL = config.ROOT / "models" / "intraf_live.pkl"
LOG = config.DATA / "live" / "intraf_signals_log.csv"
HEADER = "id,sig_utc,side,sl_dist,exit_utc,score,ref_price\n"
WORK_DAYS = 130                     # arm F: the old-strategy moments were parity-checked on 130-day windows
MOM_DIR = config.DATA / "live" / "oldsig"
_MOM = {"upto": None, "M": None}


def moments_for(bars: pd.DataFrame) -> pd.DataFrame:
    """Old-strategy moments for arm F; regenerated only when a 5-minute close has passed since the last run."""
    last_close = bars.index[-1] + pd.Timedelta(minutes=1)
    last5 = last_close.floor("5min")
    if _MOM["M"] is None or _MOM["upto"] is None or _MOM["upto"] < last5:
        _MOM["M"] = intraf.old_moments(bars, MOM_DIR); _MOM["upto"] = last_close
    return _MOM["M"]


def load_model():
    with open(MODEL, "rb") as f:
        art = pickle.load(f)
    assert art["feat"] == intraf.FEAT and art["fams"] == intraf.FAMS, "feature/family list changed: retrain"
    return art


def ensure_month(art, nt):
    cur = str(pd.Timestamp.now(tz="UTC").tz_convert(None).to_period("M"))
    if art is not None and art["month"] == cur:
        return art
    nt.send(f"🔧 INTRA-F: تدريب نماذج شهر {cur} (6 عائلات) على آخر 12 شهر…")
    subprocess.run([sys.executable, str(config.ROOT / "scripts" / "intraf_train_live.py"), "--month", cur], check=True,
                   cwd=str(config.ROOT))
    art = load_model()
    nt.send(f"✅ INTRA-F: نماذج {art['month']} جاهزة — العتبة {art['thr']:.4f} (حوالي {intraf.PER_DAY} صفقات باليوم)")
    push.emit(push.model_event("SWARM", art))
    return art


def signals_at(bars: pd.DataFrame, new_idx: np.ndarray, cal, art, mom_fn=None, near: list | None = None) -> pd.DataFrame:
    """Selected signals on the given bar positions. `near` (optional list): gets (decision time, candidate_scored data)
    for each candidate minute without a signal (best scored family, or the entry rule that blocked it)."""
    b = intra5.base(bars)
    F = intraf.families(bars, b, start_i=int(new_idx.min()))
    F = F[F.i.isin(new_idx)]
    if F.empty:
        return pd.DataFrame(columns=["i", "side", "score", "family", "sl_dist", "force_exit", "sig_close", "stop_atr", "ref_price"])
    R = intraf.rows(bars, b, F, cal)
    R = intraf.add_consensus(R, (mom_fn or moments_for)(bars))
    best = intraf.best_scores(art["models"], R, F)
    S = intraf.select(best, art["thr"])
    if near is not None:
        try:
            close, taken = bars.close.to_numpy(), set(S.i.tolist())
            for i_ in sorted(set(R.i.tolist()) - taken):
                g = best[best.i == i_]
                if len(g):
                    k = g.score.idxmax(); fam = str(g.at[k, "family"])
                    w = why_mod.why_swarm(art["models"][fam], g.loc[[k], intraf.FEAT], fam, float(g.at[k, "score"]),
                                          art["thr"], art.get("month"))
                    near.append((g.at[k, "sig_close"], why_mod.near_miss(
                        "SWARM", int(g.at[k, "side"]), float(g.at[k, "score"]), art["thr"], float(close[i_]), w,
                        {"family": fam, "stop_atr": float(g.at[k, "stop_atr"]), "model_month": art["month"]})))
                else:                                   # every side blocked by the Phase F entry rules
                    r0 = R[R.i == i_].iloc[0]
                    why_blocked = ("news release within 5 min" if r0.news_block else
                                   f"$15 stop is only {r0.stop_atr:.2f} H1 ATR (< {intraf.SKIP_STOP_ATR})")
                    near.append((r0.sig_close, {"side": None, "score": None, "threshold": round(float(art["thr"]), 5),
                                                "gap": None, "ref_price": float(close[i_]), "reason": "blocked: " + why_blocked,
                                                "detail": {"model_month": art["month"]}, "why": None}))
        except Exception:  # noqa: BLE001 — near misses are optional; never cost a signal
            near.clear()
    if len(S):
        S = S.assign(ref_price=bars.close.to_numpy()[S.i.to_numpy()])
        S["why"] = [why_mod.why_swarm(art["models"][S.at[k, "family"]], S.loc[[k], intraf.FEAT], str(S.at[k, "family"]),
                                      float(S.at[k, "score"]), art["thr"], art.get("month")) for k in S.index]
    return S


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="no Telegram; signals are still written for the EA")
    ap.add_argument("--interval", type=float, default=3.0)
    a = ap.parse_args()
    nt = Notifier(dry_run=a.dry_run, log_path=config.DATA / "live" / "intraf_messages.log")
    push.enable()                       # outbox only; scripts/triad_push.py sends it
    hb = push.Heartbeat("SWARM", "run_intraf")
    cal = cal_mod.load_all()
    if cal.ts.max() < pd.Timestamp.now(tz="UTC") + pd.Timedelta(days=7):
        nt.send(f"⚠️ INTRA-F: ملف الأخبار بينتهي {cal.ts.max():%Y-%m-%d} — صدّر التقويم من MT5 من جديد")
        push.emit(push.alert_event("SWARM", "warn", f"news calendar ends {cal.ts.max():%Y-%m-%d}: re-export it from MT5"))
    art = ensure_month(load_model() if MODEL.exists() else None, nt)
    feed = MT5Feed(days=WORK_DAYS)
    common = Path(feed.mt5.terminal_info().commondata_path) / "Files"
    common.mkdir(parents=True, exist_ok=True)
    sig_file = common / "intraf_signals.csv"
    if not sig_file.exists():
        sig_file.write_text(HEADER, encoding="ascii")
    if not LOG.exists():
        LOG.parent.mkdir(parents=True, exist_ok=True)
        LOG.write_text("id,sig_utc,side,sl_dist,exit_utc,score,ref_price,family,stop_atr,sunday_eve\n", encoding="ascii")
    nt.send(f"🚀 INTRA-F forward test اشتغل — نماذج {art['month']}، الإشارات لـ {sig_file.name}. "
            f"آخر شمعة {feed.bars.index[-1]:%Y-%m-%d %H:%M} UTC")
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
                    push.emit(push.candidate_event("SWARM", t_, d_))
                for r in S.itertuples():
                    sig = int(pd.Timestamp(r.sig_close).timestamp())
                    sid = sig * 10 + (r.side + 1)
                    line = (f"{sid},{sig},{r.side},{r.sl_dist:.3f},{int(pd.Timestamp(r.force_exit).timestamp())},"
                            f"{r.score:.4f},{r.ref_price:.2f}")
                    ny = pd.Timestamp(r.sig_close).tz_convert("America/New_York")
                    sun = int(ny.dayofweek == 6 and ny.hour >= 18)
                    with open(sig_file, "a", encoding="ascii") as f:
                        f.write(line + "\n")
                    with open(LOG, "a", encoding="ascii") as f:
                        f.write(line + f",{r.family},{r.stop_atr:.3f},{sun}\n")
                    push.emit(push.event("SWARM", "signal", {
                        "side": "buy" if r.side > 0 else "sell", "ref_price": float(r.ref_price), "sl_dist": float(r.sl_dist),
                        "exit_utc": push.iso(r.force_exit), "score": float(r.score), "threshold": float(art["thr"]),
                        "weight": 1.0, "executed_by_ea": True,
                        "detail": {"family": str(r.family), "stop_atr": float(r.stop_atr), "sunday_eve": sun,
                                   "model_month": art["month"]},
                        "why": r.why},
                        ts=r.sig_close, sid=push.setup_id("SWARM", sid), seq=1))
                    nt.send(f"{'🟢 شراء' if r.side > 0 else '🔴 بيع'} INTRA-F GOLD @ {r.ref_price:.2f} — ستوب $15 ({r.family})، "
                            f"بدون هدف، خروج {pd.Timestamp(r.force_exit).tz_convert('America/New_York'):%H:%M} NY — "
                            f"R متوقع {r.score:+.3f}")
            hb.tick(last_bar_utc=push.iso(feed.bars.index[-1]), model_month=art["month"])
        except Exception as e:  # noqa: BLE001
            nt.send(f"⚠️ INTRA-F خطأ: {type(e).__name__}: {e}")
            hb.error()
            push.emit(push.alert_event("SWARM", "error", f"{type(e).__name__}: {e}"))
            time.sleep(30)
        time.sleep(a.interval)


if __name__ == "__main__":
    main()
