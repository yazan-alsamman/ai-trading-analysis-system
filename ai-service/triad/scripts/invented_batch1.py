"""Invented ideas, batch 1 (gold M1, dev data only: DISCOVERY 2016–2022, VALIDATION 2023–2025).
Rules were written BEFORE looking at any result. Screen = "+X before −X" in the predicted direction from the next
bar's open, X in H1 ATR (0.5 main, 1.0 also shown). Baseline = random bars of the same year and side (gold drifts up,
so longs beat 0.50 by a little). z = (rate − baseline) / binomial s.e. (overlapping events inflate z a bit).

PASS (fixed now): discovery z ≥ 3 at 0.5 ATR, AND validation in the same direction with z ≥ 2, AND each of 2023, 2024,
2025 on the right side of its baseline.

1 CANDLE ALPHABET  M15 candle → letter = colour (up/down) × size (body ≥ median body of the previous 96 M15 candles).
                   Word = last 3 letters (64 words). Each M15 close is an event. Long side measured; a word "predicts"
                   if it deviates from baseline either way (direction taken from discovery).
2 VOTES vs WEIGHT  last 60 M1 candles: ≥34 up candles but net move ≤ −0.5 ATR (or ≤26 up and net ≥ +0.5 ATR).
                   Sides: VOTES win (go with the majority of candles) / WEIGHT wins (go with the net move). 60-min gap.
3 STAIRS/ELEVATOR  price is 1 ATR below its 4-hour high (or above its 4-hour low). How long did that move take since the
                   extreme? ELEVATOR ≤ 15 min, MIDDLE, STAIRS ≥ 90 min. Sides: CONTINUE / REVERSE. 60-min gap.
6 LEVEL FATIGUE    $5 price levels. A touch = a candle's range contains the level after ≥10 candles without touching it.
                   Touches counted per level per trading day (N = 1, 2, 3, 4, 5+). Side = BREAK through (approach
                   direction); a value below baseline means the level holds.
8 SILENCE          silent candle = range ≤ 0.35× and tick volume ≤ 0.5× their medians over the previous 1,440 candles.
                   After ≥ S silent candles in a row (S = 5, 10), the first candle with body ≥ 1× median range wakes up.
                   Sides: CONTINUE / REVERSE its direction.
P PLACEBOS         (meant to be nonsense) A: one random prime minute-of-hour per hour, follow that candle's colour.
                   B: moon — buy at 03:00 NY while the moon is waxing, sell while waning.
"""
import numpy as np
import pandas as pd

from tsr import config
from tsr.data import load_bars
from tsr.excursion import scan
from tsr.levels import build_levels, htf_atr

bars = load_bars("XAUUSD")
bars = bars[bars.index < pd.Timestamp("2026-01-01", tz="UTC")]
lv = build_levels(bars, round_step=25.0)
mins, day = lv["mins"].to_numpy(), lv["day"].to_numpy()
A = htf_atr(bars, "1h", 24).to_numpy()
o, h, l, c = (bars[k].to_numpy() for k in ("open", "high", "low", "close"))
tv = bars.tick_volume.to_numpy().astype(float)
N = len(bars)
year = bars.index.year.to_numpy()
allowed = (mins >= 30) & (mins < 22 * 60) & np.isfinite(A) & (np.arange(N) < N - 1500)
rng = np.random.default_rng(11)

# ---- baseline: random longs per year
rs = np.sort(rng.choice(np.flatnonzero(allowed), 300_000, replace=False))
fb = scan(bars, rs + 1, np.ones(len(rs), int), A[rs], max_bars=1440)[3]
base = {}
for q, X in ((0, 0.5), (1, 1.0)):
    f = fb[:, q]
    base[X] = {y: (f[(year[rs] == y) & (f >= 0)] == 1).mean() for y in np.unique(year)}


def gap(idx, g=60):
    keep, last = [], -10 ** 9
    for x in idx:
        if x - last >= g:
            keep.append(x)
            last = x
    return np.array(keep, dtype=int)


def evaluate(i, side):
    i, side = np.asarray(i, int), np.asarray(side, int)
    ok = allowed[i]
    i, side = i[ok], side[ok]
    first = scan(bars, i + 1, side, A[i], max_bars=1440)[3]
    out = {}
    for per, yrs in (("disc", range(2016, 2023)), ("val", range(2023, 2026))):
        for q, X in ((0, 0.5), (1, 1.0)):
            m = np.isin(year[i], list(yrs)) & (first[:, q] >= 0)
            hit = (first[m, q] == 1)
            b = np.array([base[X][y] if s > 0 else 1 - base[X][y] for y, s in zip(year[i][m], side[m])])
            n = m.sum()
            p, bb = (hit.mean(), b.mean()) if n else (np.nan, np.nan)
            out[f"{per}_n"] = int(n) if q == 0 else out.get(f"{per}_n")
            out[f"{per}_{X:g}"] = p
            out[f"{per}_base_{X:g}"] = bb
            out[f"{per}_z_{X:g}"] = (p - bb) / np.sqrt(bb * (1 - bb) / n) if n > 30 else np.nan
    m = (first[:, 0] >= 0)
    for y in (2023, 2024, 2025):
        my = m & (year[i] == y)
        b = np.array([base[0.5][y] if s > 0 else 1 - base[0.5][y] for s in side[my]])
        out[f"edge_{y}"] = (first[my, 0] == 1).mean() - b.mean() if my.sum() > 20 else np.nan
    return out


rows = []


def add(idea, variant, i, side):
    r = evaluate(i, side)
    rows.append({"idea": idea, "variant": variant, **r})


# ---- 1 candle alphabet
tf = bars.resample("15min", label="left", closed="left").agg({"open": "first", "close": "last"}).dropna()
body = (tf.close - tf.open).abs()
big = (body >= body.rolling(96, min_periods=48).median().shift(1)).to_numpy()
up = (tf.close > tf.open).to_numpy()
letter = 2 * up + big
word = letter[:-2] * 16 + letter[1:-1] * 4 + letter[2:]
close_t = tf.index[2:] + pd.Timedelta("15min")
iw = bars.index.searchsorted(close_t, side="left") - 1
names = {0: "d", 1: "D", 2: "u", 3: "U"}          # lower = small, upper = big
for w in range(64):
    sel = (word == w) & (iw >= 0)
    lab = names[w // 16] + names[(w // 4) % 4] + names[w % 4]
    add("1 alphabet", lab, iw[sel], np.ones(sel.sum(), int))

# ---- 2 votes vs weight
upc = pd.Series((c > o).astype(float)).rolling(60).sum().to_numpy()
dnc = pd.Series((c < o).astype(float)).rolling(60).sum().to_numpy()
net = c - np.r_[np.full(60, np.nan), c[:-60]]
bv = gap(np.flatnonzero(allowed & (upc >= 34) & (net <= -0.5 * A)))   # bullish votes, bearish weight
bw = gap(np.flatnonzero(allowed & (dnc >= 34) & (net >= 0.5 * A)))    # bearish votes, bullish weight
i2 = np.r_[bv, bw]
votes = np.r_[np.ones(len(bv), int), -np.ones(len(bw), int)]
add("2 votes/weight", "VOTES win", i2, votes)
add("2 votes/weight", "WEIGHT wins", i2, -votes)

# ---- 3 stairs vs elevator
hmax = pd.Series(h).rolling(240).max().to_numpy()
lmin = pd.Series(l).rolling(240).min().to_numpy()
dcond = allowed & (c <= hmax - A)
ucond = allowed & (c >= lmin + A)
de = gap(np.flatnonzero(dcond & ~np.r_[False, dcond[:-1]]))
ue = gap(np.flatnonzero(ucond & ~np.r_[False, ucond[:-1]]))
dur_d = np.array([x - (x - 239 + int(np.argmax(h[x - 239:x + 1]))) for x in de])
dur_u = np.array([x - (x - 239 + int(np.argmax(-l[x - 239:x + 1]))) for x in ue])
i3 = np.r_[de, ue]
dur = np.r_[dur_d, dur_u]
cont = np.r_[-np.ones(len(de), int), np.ones(len(ue), int)]
for lab, msk in (("ELEVATOR ≤15m", dur <= 15), ("MIDDLE", (dur > 15) & (dur < 90)), ("STAIRS ≥90m", dur >= 90)):
    add("3 stairs/elevator", f"{lab} CONTINUE", i3[msk], cont[msk])
    add("3 stairs/elevator", f"{lab} REVERSE", i3[msk], -cont[msk])

# ---- 6 level fatigue ($5)
lvl = np.ceil(l / 5) * 5
touch = (lvl <= h) & (h - l < 5)
ti = np.flatnonzero(touch)
tl = lvl[ti]
df = pd.DataFrame({"i": ti, "L": tl, "day": day[ti]}).sort_values(["L", "i"])
df["prev"] = df.groupby("L").i.shift()
df = df[(df.prev.isna()) | (df.i - df.prev > 10)]
df = df.sort_values("i")
df["N"] = df.groupby(["day", "L"]).cumcount() + 1
pc = c[np.clip(df.i.to_numpy() - 1, 0, None)]
appr = np.sign(df.L.to_numpy() - pc)        # +1 = came from below → break = up
df["side"] = appr.astype(int)
df = df[df.side != 0]
for n_ in (1, 2, 3, 4, 5):
    s = df[(df.N == n_) if n_ < 5 else (df.N >= 5)]
    add("6 level fatigue", f"touch #{n_}{'+' if n_ == 5 else ''} BREAK", s.i.to_numpy(), s.side.to_numpy())

# ---- 8 silence before the move
rngb = h - l
med_r = pd.Series(rngb).rolling(1440, min_periods=500).median().shift(1).to_numpy()
med_v = pd.Series(tv).rolling(1440, min_periods=500).median().shift(1).to_numpy()
silent = (rngb <= 0.35 * med_r) & (tv <= 0.5 * med_v)
grp = np.cumsum(~silent)
streak = pd.Series(silent.astype(int)).groupby(grp).cumsum().to_numpy()
prev_streak = np.r_[0, streak[:-1]]
wake = ~silent & (np.abs(c - o) >= med_r)
for S in (5, 10):
    i8 = gap(np.flatnonzero(allowed & wake & (prev_streak >= S)), 30)
    sd = np.sign(c[i8] - o[i8]).astype(int)
    add("8 silence", f"after ≥{S} silent CONTINUE", i8, sd)
    add("8 silence", f"after ≥{S} silent REVERSE", i8, -sd)

# ---- placebos
primes = np.array([2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53, 59])
hour_id = (bars.index.floor("h").asi8 // 3_600_000_000_000)
pick = rng.choice(primes, size=hour_id.max() - hour_id.min() + 1)[hour_id - hour_id.min()]
ip = np.flatnonzero(allowed & (bars.index.minute.to_numpy() == pick) & (c != o))
add("P placebo", "prime minute colour", ip, np.sign(c[ip] - o[ip]).astype(int))
ny = bars.index.tz_convert("America/New_York")
im = np.flatnonzero(allowed & (ny.hour == 3) & (ny.minute == 0))
age = ((bars.index[im] - pd.Timestamp("2000-01-06 18:14", tz="UTC")) / pd.Timedelta(days=1)) % 29.530589
add("P placebo", "moon waxing=buy / waning=sell", im, np.where(age < 14.765, 1, -1))

R = pd.DataFrame(rows)
R["dir"] = np.sign(R["disc_0.5"] - R["disc_base_0.5"])
R["PASS"] = ((R["disc_z_0.5"].abs() >= 3) & (np.sign(R["val_0.5"] - R["val_base_0.5"]) == R.dir)
             & (R["val_z_0.5"].abs() >= 2)
             & (np.sign(R[["edge_2023", "edge_2024", "edge_2025"]]).eq(R.dir, axis=0).all(axis=1)))
cols = ["idea", "variant", "disc_n", "disc_0.5", "disc_base_0.5", "disc_z_0.5", "disc_1", "disc_z_1",
        "val_n", "val_0.5", "val_base_0.5", "val_z_0.5", "val_1", "edge_2023", "edge_2024", "edge_2025", "PASS"]
R.to_csv(config.REPORTS / "invented_batch1.csv", index=False)
alpha = R[R.idea == "1 alphabet"].reindex(R[R.idea == "1 alphabet"]["disc_z_0.5"].abs().sort_values(ascending=False).index)
rest = R[R.idea != "1 alphabet"]
md = ["# Invented ideas — batch 1 (gold, dev data)\n", __doc__.replace("\n", "  \n"),
      f"Tests in this batch: {len(R)} (64 of them are alphabet words). With pure chance, expect ~{len(R) * 0.0027:.1f} "
      f"tests with |z| ≥ 3 in discovery.\n",
      f"Discovery |z| ≥ 3: {int((R['disc_z_0.5'].abs() >= 3).sum())} tests; PASS: {int(R.PASS.sum())}.\n",
      "## Ideas 2, 3, 6, 8 and placebos\n", rest[cols].round(3).to_markdown(index=False),
      "\n## Idea 1 — the 10 strongest words in discovery (u/d = small up/down candle, U/D = big)\n",
      alpha[cols].head(10).round(3).to_markdown(index=False)]
(config.REPORTS / "invented_batch1.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[2:]))
