"""Replay a channel's calls WITH the channel's own trade management, applied at the time it was posted. 2026-11-25.

Management messages (data only):
  replies to a call, and (variant ALL) also non-reply messages posted while a call is open, when they name no other market;
  they are given to the most recent gold call still open.
  BE     "تأمين/امن/على الدخول/BE/break even"         → SL moved to the entry (if price is already through it: exit now)
  SLPX   "الستوب على 4620 / انقل الستوب ل 4620"        → SL moved to that price
  CLOSE  "اغلق/اغلاق/سكر/close/نخرج"                   → exit at the next open
  HALF   "احجز/حجز ربح/جزئي"                           → half closed at the next open, rest runs
Exits otherwise: SL, TP1 (variant T1) or the last TP (variant TL), or a 48 h time stop. Costs ≈ FxPro Raw (bar spread + $0.05
buffer, commission $0.07 round trip per oz, slippage). Auto-BE rows: SL to entry once the trade showed +N points, no messages.
usage: python scripts/signals_managed.py <slug> <result.json>
"""
import json
import re
import sys

import numpy as np
import pandas as pd

from tsr import config
from tsr.costs import INSTRUMENTS
from tsr.data import load_bars

slug, src = sys.argv[1], sys.argv[2]
RAW = INSTRUMENTS["XAUUSD"]["cost"]
df = pd.read_parquet(config.DATA / "signals" / f"{slug}_replay.parquet")
df = df[df.filled & (df.rr1 > 0) & (df.rr1 <= 20)].reset_index(drop=True)
bars = load_bars("XAUUSD", allow_lockbox=True)
idx = bars.index
O, H, L = bars.open.to_numpy(), bars.high.to_numpy(), bars.low.to_numpy()
SPR = np.asarray(RAW.effective_spread(bars["spread"]), dtype=float)
COMM = 2 * RAW.commission_per_unit_side

ms = json.load(open(src, encoding="utf-8"))["messages"]


def text(m):
    t = m.get("text")
    return t if isinstance(t, str) else "".join(x if isinstance(x, str) else x.get("text", "") for x in t)


BE = re.compile(r"تأمين|تامين|امن|أمن|على الدخول|ع الدخول|break ?even|\bBE\b", re.I)
SLPX = re.compile(r"(?:الستوب|ستوب|sl)\s*(?:على|ل|الى|إلى|to)\s*(\d{3,4}(?:\.\d+)?)", re.I)
CLOSE = re.compile(r"اغلق|اغلاق|إغلاق|سكر|\bclose\b|نخرج", re.I)
HALF = re.compile(r"احجز|حجز|جزئي|partial", re.I)
INFO = re.compile(r"ضرب\w*\s*(ال)?(تأمين|تامين)|حرامات|رجعت", re.I)     # reports, not instructions
OTHER = re.compile(r"eur|gbp|jpy|aud|nzd|cad|chf|us30|nas|dow|داو|نفط|oil|btc|بيتكوين|يورو|باوند|مؤشر", re.I)


def action(t):
    if INFO.search(t):
        return None
    m = SLPX.search(t)
    if m:
        return ("SLPX", float(m.group(1)))
    if CLOSE.search(t) and not BE.search(t):
        return ("CLOSE", None)
    if HALF.search(t):
        return ("HALF", None)
    if BE.search(t) or (CLOSE.search(t) and BE.search(t)):
        return ("BE", None)
    return None


call_ids = dict(zip(df.id, df.index))
ev_reply, ev_loose = [], []
for m in ms:
    if m.get("type") != "message" or m["id"] in call_ids:
        continue
    t = text(m)
    a = action(t)
    if a is None:
        continue
    ts = pd.Timestamp(int(m["date_unixtime"]), unit="s", tz="UTC")
    r = m.get("reply_to_message_id")
    if r in call_ids:
        ev_reply.append((call_ids[r], ts, *a))
    elif r is None and len(t) < 300 and not OTHER.search(t):
        ev_loose.append((ts, *a))

df_t = df.ts.dt.tz_convert(None).to_numpy("datetime64[ns]")
assert (np.diff(df_t) >= np.timedelta64(0)).all()
loose_assigned = []
for ts, kind, px in ev_loose:          # most recent call posted within the previous 24 h
    j = np.searchsorted(df_t, ts.tz_convert(None).to_datetime64(), side="right") - 1
    if j >= 0 and ts - df.ts[j] <= pd.Timedelta(hours=24):
        loose_assigned.append((j, ts, kind, px))
print(f"calls {len(df)} | reply actions {len(ev_reply)} on {len({e[0] for e in ev_reply})} calls | "
      f"loose actions given to a call {len(loose_assigned)}")
print("reply action kinds:", pd.Series([e[2] for e in ev_reply]).value_counts().to_dict())


def run(events, target="T1", auto_be_pts=None):
    evs = {}
    for k, ts, kind, px in events:
        evs.setdefault(k, []).append((idx.searchsorted(ts.floor("min"), side="right"), kind, px))
    out = np.full(len(df), np.nan)
    outcome = np.empty(len(df), object)
    for k, c in df.iterrows():
        s = c.side
        i = idx.searchsorted(c.ts.floor("min"), side="right")
        if c.otype in ("now", "now?"):
            e = O[i] + (SPR[i] if s > 0 else 0) + s * RAW.slip_market
            ent = i
        else:
            pend = c.entry
            ent = None
            for q in range(i, min(i + 1440, len(O))):
                if (s > 0 and L[q] <= pend) or (s < 0 and H[q] >= pend):
                    if (pend - O[q]) * s > 0 if c.otype != "stop" else (O[q] - pend) * s > 0:
                        pend_fill = O[q]
                    else:
                        pend_fill = pend
                    e = pend_fill + (SPR[q] if s > 0 else 0)
                    ent = q
                    break
            if ent is None:
                continue
        risk = (e - c.sl) * s
        if risk <= 0:
            continue
        sl, tp = c.sl, (c.tp1 if target == "T1" else (c.tp_last if (c.tp_last - c.entry) * s > (c.tp1 - c.entry) * s else c.tp1))
        size, booked = 1.0, 0.0
        todo = sorted(evs.get(k, []))
        end = min(ent + 2880, len(O) - 1)
        res = None
        mfe = 0.0
        for q in range(ent, end + 1):
            while todo and todo[0][0] <= q:
                _, kind, px = todo.pop(0)
                px_now = O[q] - (SPR[q] if s < 0 else 0)
                if kind == "CLOSE":
                    res = (booked + size * (px_now - e) * s, "msg close"); break
                if kind == "HALF" and size == 1.0:
                    booked += 0.5 * (px_now - e) * s; size = 0.5
                if kind in ("BE", "SLPX"):
                    new = e if kind == "BE" else px
                    if (px_now - new) * s <= 0:
                        res = (booked + size * (px_now - e) * s, "msg BE/SL→exit now"); break
                    sl = new
            if res:
                break
            if auto_be_pts and mfe * 10 >= auto_be_pts and (sl - e) * s < 0:
                sl = e
            lo_ = L[q] if s > 0 else H[q] + SPR[q]
            hi_ = H[q] if s > 0 else L[q] + SPR[q]
            if (lo_ - sl) * s <= 0 or (s < 0 and H[q] + SPR[q] >= sl):
                fill = min(sl, O[q]) if s > 0 else max(sl, O[q] + SPR[q])
                fill -= s * RAW.slip_stop
                res = (booked + size * (fill - e) * s, "SL" if abs(sl - c.sl) < 1e-9 else "BE/moved SL"); break
            if q > ent and ((s > 0 and H[q] >= tp) or (s < 0 and L[q] + SPR[q] <= tp)):
                res = (booked + size * (tp - e) * s, "TP"); break
            mfe = max(mfe, ((H[q] if s > 0 else L[q] + SPR[q]) - e) * s)
        if res is None:
            px_now = O[end] - (SPR[end] if s < 0 else 0)
            res = (booked + size * (px_now - e) * s, "time")
        out[k] = (res[0] - COMM) / risk
        outcome[k] = res[1]
    return out, outcome


rows = []
for name, evs, tgt, ab in (("no management (TP1/SL)", [], "T1", None),
                           ("channel msgs: replies only, TP1", ev_reply, "T1", None),
                           ("channel msgs: replies + loose, TP1", ev_reply + loose_assigned, "T1", None),
                           ("channel msgs: replies + loose, last TP", ev_reply + loose_assigned, "TL", None),
                           ("auto BE at +30 points, TP1", [], "T1", 30),
                           ("auto BE at +50 points, TP1", [], "T1", 50),
                           ("auto BE at +30 points, last TP", [], "TL", 30)):
    r, oc = run(evs, tgt, ab)
    ok = np.isfinite(r)
    oc_s = pd.Series(oc[ok])
    rows.append({"variant": name, "trades": int(ok.sum()), "win% (R>0.05)": np.mean(r[ok] > 0.05),
                 "≈0 (|R|≤0.05)": np.mean(np.abs(r[ok]) <= 0.05), "loss% (R<−0.05)": np.mean(r[ok] < -0.05),
                 "avg R": r[ok].mean(), "total R": r[ok].sum(),
                 "exits": ", ".join(f"{k} {v:.0%}" for k, v in oc_s.value_counts(normalize=True).head(4).items())})
T = pd.DataFrame(rows)
print(T.round(3).to_string(index=False))
T.to_csv(config.REPORTS / f"signals_{slug}_managed.csv", index=False)
