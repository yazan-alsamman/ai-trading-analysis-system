"""Parse an MT5 'Trade History Report' (HTML, UTF-16) into positions / deals tables. usage: python scripts/bot_report.py <file> <slug>
Account holder details are not stored or printed."""
import html, re, sys
import pandas as pd
from tsr import config
src, slug = sys.argv[1], sys.argv[2]
t = open(src, "rb").read().decode("utf-16")
rows = []
for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", t, flags=re.S | re.I):
    cells = [html.unescape(re.sub(r"<[^>]+>", "", c)).replace("\xa0", " ").strip()
             for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, flags=re.S | re.I)]
    rows.append(cells)
sec, out = None, {"Positions": [], "Orders": [], "Deals": []}
for r in rows:
    if len(r) == 1 and r[0] in out:
        sec = r[0]; continue
    if len(r) == 1 and r[0] in ("Results", "Open Positions", "Working Orders", "Summary"):
        sec = None; continue
    if sec and r and re.match(r"\d{4}\.\d{2}\.\d{2}", r[0]):
        out[sec].append(r)
print({k: len(v) for k, v in out.items()})
print("sample position row:", out["Positions"][0])
print("sample deal row:", out["Deals"][1] if len(out["Deals"]) > 1 else None)
P = pd.DataFrame(out["Positions"])
D = pd.DataFrame(out["Deals"])
P.to_parquet(config.DATA / "raw" / "bots" / f"{slug}_positions_raw.parquet")
D.to_parquet(config.DATA / "raw" / "bots" / f"{slug}_deals_raw.parquet")
print(P.shape, D.shape)
print(P.head(3).to_string())
