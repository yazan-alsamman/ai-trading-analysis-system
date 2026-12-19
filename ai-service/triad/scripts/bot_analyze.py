"""Analyse an MT5 account report of a third-party gold bot (2026-11-27). Account holder details are not stored or printed.
Times in the report are the MT5 server clock (Europe/Athens)."""
import html, re, sys
import numpy as np
import pandas as pd
from tsr import config
src = sys.argv[1]
t = open(src, "rb").read().decode("utf-16")
sec, tabs = None, {"Positions": [], "Orders": [], "Deals": []}
for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", t, flags=re.S | re.I):
    cells = [html.unescape(re.sub(r"<[^>]+>", "", c)).replace("\xa0", " ").strip() for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, flags=re.S | re.I)]
    if len(cells) == 1:
        sec = cells[0] if cells[0] in tabs else None; continue
    if sec and cells and re.match(r"\d{4}\.\d{2}\.\d{2}", cells[0]):
        tabs[sec].append(cells)
num = lambda x: float(str(x).replace(" ", "")) if str(x).strip() not in ("", "-") else np.nan  # noqa: E731
tz = lambda s: pd.to_datetime(s, format="%Y.%m.%d %H:%M:%S").dt.tz_localize("Europe/Athens", ambiguous="NaT").dt.tz_convert("UTC")  # noqa: E731
P = pd.DataFrame(tabs["Positions"], columns=["t_open", "pos", "sym", "side", "comment", "vol", "p_open", "sl_last", "tp_last", "t_close", "p_close", "comm", "swap", "profit"])
for c_ in ("vol", "p_open", "sl_last", "tp_last", "p_close", "comm", "swap", "profit"):
    P[c_] = P[c_].map(num)
P["t_open"], P["t_close"] = tz(P.t_open), tz(P.t_close)
O = pd.DataFrame(tabs["Orders"], columns=["t", "order", "sym", "type", "vol", "price", "sl", "tp", "t_done", "state", "comment"])
O["sl"], O["tp"] = O.sl.map(num), O.tp.map(num)
first = O.drop_duplicates("order").set_index("order")
P["sl_init"] = P.pos.map(first.sl)
P["tp_init"] = P.pos.map(first.tp)
P["otype"] = P.pos.map(first.type)
s = np.where(P.side == "buy", 1, -1)
P["s"] = s
P["risk_usd"] = (P.p_open - P.sl_init).abs() * P.vol * 100
P["R"] = (P.profit + P.comm + P.swap) / P.risk_usd
P["stop_pts"] = (P.p_open - P.sl_init).abs() / 0.10
P["tp_pts"] = (P.tp_init - P.p_open).abs() / 0.10
P["hold_min"] = (P.t_close - P.t_open).dt.total_seconds() / 60
# exit reason from the closing order comment
D = pd.DataFrame(tabs["Deals"], columns=["t", "deal", "sym", "type", "dir", "vol", "price", "order", "cost", "comm", "fee", "swap", "profit", "bal", "comment"])
outc = D[D.dir == "out"].copy()
reason = np.select([outc.comment.str.startswith("[sl"), outc.comment.str.startswith("[tp"), outc.comment.str.contains("so ")], ["SL", "TP", "stop-out"], "bot close")
P["exit"] = pd.Series(reason, index=outc.index).groupby(outc.order.map(lambda x: x)).first().reindex(P.pos).to_numpy() if False else None
# map out-deals to positions by matching close time + volume + price (MT5 positions table holds the closing price)
outc["key"] = outc.t + "|" + outc.price
P["key"] = pd.Series(tabs["Positions"]).map(lambda r: r[9] + "|" + r[10]).to_numpy()
P["exit"] = P.key.map(dict(zip(outc.key, reason)))
P["setup"] = P.comment.str.extract(r"(S\d+)")[0]
P["entry_kind"] = P.comment.str.extract(r"(E\d+)")[0]
bal = D[D.type == "balance"]
P.drop(columns=["key"]).to_parquet(config.DATA / "raw" / "bots" / "bot1_positions.parquet")
print("period", P.t_open.min(), "→", P.t_close.max(), "| positions", len(P))
print("deposits/withdrawals:", [num(x) for x in bal.profit])
print(P.groupby(["entry_kind", "otype"]).size())
print("exits:", P.exit.value_counts(dropna=False).to_dict())
print(P[["vol", "stop_pts", "tp_pts", "risk_usd", "R", "hold_min"]].describe().round(2).to_string())
