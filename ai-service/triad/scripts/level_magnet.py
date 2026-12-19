"""Do v1.2's levels ATTRACT price more than chance? (user idea: trade the space between levels) — gold, dev data.
Rules fixed before running.

Sample: 200,000 random minutes in London + New York morning (02:00–13:00 NY), 2019–2025.
At each minute: nearest known level ABOVE and nearest BELOW the close, from v1.2's set (previous day / week high-low,
Asia high-low, previous 4h block high-low, $25 round numbers). Variant without round numbers too.
Outcome: which is touched first (M1 highs/lows) before 16:55 NY. Both in the same minute or neither → dropped.
Chance benchmark (random walk, no drift): P(up first) = d_below / (d_above + d_below).
Control: the same test with FAKE levels at the same distances, taken from another random minute (keeps the distance
mix, removes the real levels) — this measures drift / discreteness effects that are not "magnetism".
Magnet effect = (actual − chance) for real levels minus the same for fake levels. Reported overall, by distance ratio,
and by the TYPE of the level (does price reach a PDH more often than chance says?).
"""
import numpy as np
import pandas as pd
from numba import njit

from tsr import config
from tsr.data import load_bars
from tsr.features import LEVEL_COLS
from tsr.levels import build_levels

bars = load_bars("XAUUSD")
lv = build_levels(bars, round_step=25.0)
mins = lv["mins"].to_numpy()
day = lv["day"].to_numpy()
h, l, c = bars.high.to_numpy(), bars.low.to_numpy(), bars.close.to_numpy()
year = bars.index.year.to_numpy()
N = len(bars)
# end of scan: last bar of the same trading day before 16:55 NY (mins < 1375)
day_code = pd.factorize(day)[0]
end_idx = np.empty(N, np.int64)
last = N - 1
for k in range(N - 1, -1, -1):
    if k == N - 1 or day_code[k] != day_code[k + 1]:
        last = k
    end_idx[k] = last


@njit(cache=True)
def first_touch(h, l, mins, start, up, dn, end):
    out = np.full(start.shape[0], -1)
    for s in range(start.shape[0]):
        for j in range(start[s] + 1, end[s] + 1):
            if mins[j] >= 1375:
                break
            hu, hd = h[j] >= up[s], l[j] <= dn[s]
            if hu and hd:
                out[s] = 2
                break
            if hu:
                out[s] = 1
                break
            if hd:
                out[s] = 0
                break
    return out


rng = np.random.default_rng(5)
elig = np.flatnonzero((mins >= 480) & (mins < 1140) & (year >= 2019) & (year <= 2025))
smp = np.sort(rng.choice(elig, 200_000, replace=False))
mat = np.column_stack([lv[col].to_numpy()[smp] for col in LEVEL_COLS])
types = np.array(LEVEL_COLS)
price = c[smp]


def nearest(mat, price, cols_ok):
    m = np.where(cols_ok[None, :], mat, np.nan)
    above = np.where(m > price[:, None], m, np.inf)
    below = np.where(m < price[:, None], m, -np.inf)
    ia, ib = above.argmin(1), below.argmax(1)
    up, dn = above[np.arange(len(price)), ia], below[np.arange(len(price)), ib]
    return up, dn, ia, ib


rows, by_type, by_ratio = [], [], []
for variant, ok in (("all levels", np.ones(len(LEVEL_COLS), bool)),
                    ("without round numbers", ~np.isin(types, ["rnd_up", "rnd_dn"]))):
    up, dn, ia, ib = nearest(mat, price, ok)
    good = np.isfinite(up) & np.isfinite(dn)
    s, up_, dn_, ia_, ib_, p_ = smp[good], up[good], dn[good], ia[good], ib[good], price[good]
    res = first_touch(h, l, mins, s, up_, dn_, end_idx[s])
    d_up, d_dn = up_ - p_, p_ - dn_
    chance = d_dn / (d_up + d_dn)
    # fake levels: distances from another random sample
    perm = rng.permutation(len(s))
    f_up, f_dn = p_ + d_up[perm], p_ - d_dn[perm]
    fres = first_touch(h, l, mins, s, f_up, f_dn, end_idx[s])
    f_chance = d_dn[perm] / (d_up[perm] + d_dn[perm])
    per = np.where(year[s] <= 2022, "OOS 2019-22", "VALID 2023-25")
    for pname in ("OOS 2019-22", "VALID 2023-25", "all"):
        m = (per == pname) if pname != "all" else np.ones(len(s), bool)
        r, fr = m & (res >= 0) & (res < 2), m & (fres >= 0) & (fres < 2)
        real_ex = (res[r] == 1).mean() - chance[r].mean()
        fake_ex = (fres[fr] == 1).mean() - f_chance[fr].mean()
        rows.append({"levels": variant, "period": pname, "samples": int(r.sum()),
                     "decided_share": r.sum() / m.sum(), "actual_up_first": (res[r] == 1).mean(),
                     "chance_up_first": chance[r].mean(), "real_minus_chance": real_ex,
                     "fake_minus_chance": fake_ex, "MAGNET_effect": real_ex - fake_ex,
                     "median_dist_up_$": np.median(d_up[r]), "median_dist_down_$": np.median(d_dn[r])})
    # by level type: attraction = P(this level is hit first) − chance it is hit first, minus fake baseline of that side
    r = (res >= 0) & (res < 2)
    fake_up_ex = (fres[(fres >= 0) & (fres < 2)] == 1).mean() - f_chance[(fres >= 0) & (fres < 2)].mean()
    for side_name, idxs, hit_val, ch, base in (("as the level ABOVE", ia_, 1, chance, fake_up_ex),
                                               ("as the level BELOW", ib_, 0, 1 - chance, -fake_up_ex)):
        for k, tname in enumerate(types):
            m = r & (idxs == k)
            if m.sum() < 500:
                continue
            for pname in ("OOS 2019-22", "VALID 2023-25"):
                mm = m & (per == pname)
                ex = (res[mm] == hit_val).mean() - ch[mm].mean()
                by_type.append({"levels": variant, "level": tname, "position": side_name, "period": pname,
                                "n": int(mm.sum()), "hit_first": (res[mm] == hit_val).mean(), "chance": ch[mm].mean(),
                                "attraction_vs_chance": ex, "attraction_minus_fake": ex - base})
    if variant == "without round numbers":
        b = pd.cut(chance[r], [0, .2, .4, .6, .8, 1.0])
        g = pd.DataFrame({"bin": b, "act": (res[r] == 1).astype(float), "ch": chance[r], "per": per[r]})
        by_ratio = g.groupby(["per", "bin"], observed=True).agg(n=("act", "size"), actual_up_first=("act", "mean"),
                                                               chance_up_first=("ch", "mean")).reset_index()

R = pd.DataFrame(rows)
BT = pd.DataFrame(by_type)
md = ["# Do levels attract price? (gold, 2019–2025)\n", __doc__.replace("\n", "  \n"),
      "## Overall\n", R.round(4).to_markdown(index=False),
      "\n## By distance ratio (levels without round numbers)\n", by_ratio.round(3).to_markdown(index=False),
      "\n## By level type (attraction = how much more often THIS level is reached first than chance says)\n",
      BT.round(4).to_markdown(index=False)]
(config.REPORTS / "level_magnet.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[2:4]))
print(BT[BT.levels == "without round numbers"].round(3).to_string())
