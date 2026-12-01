"""What do the REAL bot's entry minutes look like vs other minutes (bot flat)? Indicator fingerprint, Oct 14 – Nov 26 2026."""
import numpy as np, pandas as pd
from sklearn.tree import DecisionTreeClassifier, export_text
from tsr import config
from tsr.levels import htf_atr
P = pd.read_parquet(config.DATA / "raw" / "bots" / "bot1_positions.parquet")
bot = P[P.entry_kind.notna()]
E1 = P[P.entry_kind == "E1"]
b = pd.read_parquet(config.DATA / "raw" / "bots" / "gold_m1_2026oct_nov.parquet")
b = b[~b.index.duplicated()].sort_index()
idx = b.index
A = htf_atr(b, "1h", 24)

def ind(x, tag):
    c = x.close
    out = {}
    for n in (9, 21, 50, 200):
        out[f"{tag}_c_ema{n}"] = (c - c.ewm(span=n, adjust=False).mean())
    d = c.diff(); up = d.clip(lower=0).ewm(alpha=1/14, adjust=False).mean(); dn = (-d.clip(upper=0)).ewm(alpha=1/14, adjust=False).mean()
    out[f"{tag}_rsi14"] = 100 - 100 / (1 + up / dn.replace(0, np.nan))
    m, sd = c.rolling(20).mean(), c.rolling(20).std()
    out[f"{tag}_bb_pctb"] = (c - (m - 2*sd)) / (4*sd)
    ll, hh = x.low.rolling(14).min(), x.high.rolling(14).max()
    out[f"{tag}_stoch"] = 100 * (c - ll) / (hh - ll)
    e12, e26 = c.ewm(span=12, adjust=False).mean(), c.ewm(span=26, adjust=False).mean()
    mac = e12 - e26; out[f"{tag}_macd_hist"] = mac - mac.ewm(span=9, adjust=False).mean()
    out[f"{tag}_ema9_21"] = c.ewm(span=9, adjust=False).mean() - c.ewm(span=21, adjust=False).mean()
    return pd.DataFrame(out, index=x.index)

F1 = ind(b, "m1")
m5 = b.resample("5min", label="left", closed="left").agg({"open":"first","high":"max","low":"min","close":"last"}).dropna()
F5 = ind(m5, "m5"); F5.index = F5.index + pd.Timedelta(minutes=4)            # known at the M5 bar's last minute
F5 = F5.reindex(idx, method="ffill")
m15 = b.resample("15min", label="left", closed="left").agg({"open":"first","high":"max","low":"min","close":"last"}).dropna()
F15 = ind(m15, "m15"); F15.index = F15.index + pd.Timedelta(minutes=14); F15 = F15.reindex(idx, method="ffill")
F = pd.concat([F1, F5, F15], axis=1)
price_like = [c_ for c_ in F.columns if any(k in c_ for k in ("c_ema", "macd", "ema9_21"))]
F[price_like] = F[price_like].div(A, axis=0)
c = b.close
for n in (1, 5, 15, 60, 240):
    F[f"mom{n}"] = (c - c.shift(n)) / A
F["hi60_dist"] = (b.high.rolling(60).max() - c) / A; F["lo60_dist"] = (c - b.low.rolling(60).min()) / A
F["hour_ny"] = idx.tz_convert("America/New_York").hour
# flat minutes (no bot setup open)
win = (idx >= "2026-10-14 15:00") & (idx <= "2026-11-26 08:00")
busy = np.zeros(len(idx), bool)
for s_, g in bot.groupby("sl_init"):
    i0, i1 = idx.searchsorted(g.t_open.min()), idx.searchsorted(g.t_close.max())
    busy[i0:i1 + 1] = True
ei = idx.searchsorted(E1.t_open.dt.floor("min")) - 1
lab = np.zeros(len(idx), int); lab[ei] = 1
sidev = np.zeros(len(idx)); sidev[ei] = E1.s.to_numpy()
pool = win & (~busy | (lab == 1))
D = F[pool].copy(); D["y"] = lab[pool]; D["side"] = sidev[pool]
D = D.dropna()
# orient: compare BUY entries vs flat minutes and SELL entries vs flat minutes separately, mirror the sells
rows = []
pos_b, pos_s, neg = D[(D.y == 1) & (D.side > 0)], D[(D.y == 1) & (D.side < 0)], D[D.y == 0]
for f in [c_ for c_ in D.columns if c_ not in ("y", "side")]:
    sd = neg[f].std()
    rows.append({"feature": f, "BUY entries median": pos_b[f].median(), "SELL entries median": pos_s[f].median(), "all flat minutes median": neg[f].median(),
                 "buy z": (pos_b[f].mean() - neg[f].mean()) / sd, "sell z": (pos_s[f].mean() - neg[f].mean()) / sd})
Z = pd.DataFrame(rows); Z["|z| max"] = Z[["buy z", "sell z"]].abs().max(1)
print(Z.sort_values("|z| max", ascending=False).head(20).round(3).to_string(index=False))
for sd_, name in ((1, "BUY"), (-1, "SELL")):
    Dx = pd.concat([D[(D.y == 1) & (D.side == sd_)], neg.sample(20000, random_state=0)])
    cols = [c_ for c_ in D.columns if c_ not in ("y", "side")]
    t = DecisionTreeClassifier(max_depth=3, min_samples_leaf=20, class_weight="balanced", random_state=0).fit(Dx[cols], Dx.y)
    print(f"\n{name} tree:\n" + export_text(t, feature_names=cols, decimals=2))
