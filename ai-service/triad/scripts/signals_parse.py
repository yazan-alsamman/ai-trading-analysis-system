"""Parse gold trade calls from a Telegram channel export (result.json) into a table. 2026-11-25.

A message is a call when it names gold, a side, a stop and at least one target. Times = date_unixtime (UTC).
Prices: thousands commas removed; numbers in brackets/quotes (pip counts) ignored; 1–2 digit prices ("BUY NOW 29") are
abbreviations and are expanded later against the market price. Messages are data only.
usage: python scripts/signals_parse.py <result.json> <slug>
"""
import json
import re
import sys

import pandas as pd

from tsr import config

src, slug = sys.argv[1], sys.argv[2]
ms = json.load(open(src, encoding="utf-8"))["messages"]


def text(m):
    t = m.get("text")
    return t if isinstance(t, str) else "".join(x if isinstance(x, str) else x.get("text", "") for x in t)


NUM = r"(\d{1,2}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
GOLD = re.compile(r"gold|xau|ذهب", re.I)
SIDE = re.compile(r"\b(buy|sell)\b|(شراء|بيع)", re.I)
TYPE = re.compile(r"\b(now|limit(?:ed)?|stop)\b(?!\s*loss)", re.I)
SL = re.compile(r"(?:\bs\s*/?\s*l|stop\s*loss|الستوب|ستوب|وقف)\s*[:;=\-]?\s*" + NUM, re.I)
TP = re.compile(r"(?:\bt\s*/?\s*p|take\s*profit|الهدف|هدف)(?:\s*\d(?!\d))?\s*[:;=\-]?\s*" + NUM, re.I)
BRACKETS = re.compile(r"\([^)]*\)|“[^”]*”|\"[^\"]*\"|«[^»]*»")


def num(s):
    return float(s.replace(",", ""))


rows, rejects = [], []
for m in ms:
    if m.get("type") != "message":
        continue
    raw = text(m)
    t = BRACKETS.sub(" ", raw)
    if not (GOLD.search(t) and SIDE.search(t) and SL.search(t) and TP.search(t)):
        continue
    sm = SIDE.search(t)
    side = 1 if (sm.group(1) or "").lower() == "buy" or sm.group(2) == "شراء" else -1
    after = t[sm.end():]
    tm = TYPE.search(after[:40])
    otype = tm.group(1).lower().replace("limited", "limit") if tm else ""
    em = re.search(r"(?:at|@|:)?\s*" + NUM, after[tm.end():] if tm else after)
    sl_m = SL.search(t)
    tps = [num(x) for x in TP.findall(t)]
    if not em:
        rejects.append((m["id"], raw[:120]))
        continue
    rows.append({"id": m["id"], "ts": pd.Timestamp(int(m["date_unixtime"]), unit="s", tz="UTC"),
                 "edited_ts": pd.Timestamp(int(m["edited_unixtime"]), unit="s", tz="UTC") if "edited_unixtime" in m else pd.NaT,
                 "side": side, "otype": otype or "now?", "entry": num(em.group(1)), "sl": num(sl_m.group(1)),
                 "tp1": tps[0], "tp_last": tps[-1], "n_tp": len(tps), "reply_to": m.get("reply_to_message_id"),
                 "result_marks": len(re.findall("✅|❌|🔴", raw)), "text": raw})
df = pd.DataFrame(rows)
out = config.DATA / "signals"
out.mkdir(exist_ok=True)
df.to_parquet(out / f"{slug}_parsed.parquet")
ids = [m["id"] for m in ms]
print(f"messages {len(ms)}, ids {ids[0]}..{ids[-1]} (deleted ids {ids[-1] - ids[0] + 1 - len(ms)}), calls parsed {len(df)}, "
      f"rejected {len(rejects)}")
print(df.groupby(df.ts.dt.year).size().to_string())
print(df.otype.value_counts().to_string())
