"""Parse MT5 Strategy Tester HTML reports (stdlib only): summary lines and the Deals table -> CSV next to this script."""
import csv, re, sys
from html.parser import HTMLParser

class P(HTMLParser):
    def __init__(s):
        super().__init__(); s.rows = []; s.row = None; s.cell = None
    def handle_starttag(s, t, a):
        if t == "tr": s.row = []
        elif t in ("td", "th") and s.row is not None: s.cell = []
    def handle_endtag(s, t):
        if t in ("td", "th") and s.cell is not None and s.row is not None:
            s.row.append(" ".join("".join(s.cell).split())); s.cell = None
        elif t == "tr" and s.row is not None:
            s.rows.append(s.row); s.row = None
    def handle_data(s, d):
        if s.cell is not None: s.cell.append(d)

for path, tag in zip(sys.argv[1::2], sys.argv[2::2]):
    b = open(path, "rb").read()
    t = b.decode("utf-16" if b[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8", errors="replace")
    p = P(); p.feed(t)
    keys = ("Total Net Profit", "Gross Profit", "Gross Loss", "Profit Factor", "Recovery Factor", "Sharpe Ratio",
            "Balance Drawdown Maximal", "Equity Drawdown Maximal", "Equity Drawdown Relative", "Total Trades", "Initial Deposit",
            "Expert", "Period", "Inputs")
    print("==", tag)
    for r in p.rows:
        for k_i, c in enumerate(r):
            if any(c.startswith(k) for k in keys) and k_i + 1 < len(r):
                print("  ", c, "|", r[k_i + 1])
    hdr = None; deals = []
    for r in p.rows:
        if r[:3] == ["Time", "Deal", "Symbol"]:
            hdr = r; continue
        if hdr and len(r) == len(hdr) and re.match(r"\d{4}\.\d{2}\.\d{2}", r[0] or ""):
            deals.append(r)
    with open(f"deals_{tag}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(hdr); w.writerows(deals)
    print("  deals rows:", len(deals), "header:", hdr)
