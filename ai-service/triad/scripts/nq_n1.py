"""NQ path N1 — how Nasdaq moves (docs/NQ_DESIGN.md §1). DESCRIPTION ONLY, design years 2016-03 → 2021-12. No trading.

Units: A = H1 ATR(24) at the time; D = daily ATR(14) of full sessions. Cash session = 09:30–16:00 New York; overnight =
18:00–09:30. Baselines: random walk (variance ratio = 1, autocorrelation = 0); a within-day shuffle of 1-min returns for
close-location / trend-day shares; fake levels (real level shifted by a random 0.3–1.5 A) for level reactions.
"""
import numpy as np
import pandas as pd

from tsr import config
from tsr.data import load_bars
from tsr.levels import htf_atr

END = pd.Timestamp("2022-01-01", tz="UTC")
nq = load_bars("NAS100", end="2022-01-01")
nq = nq[nq.index < END]
idx = nq.index
ny = idx.tz_convert("America/New_York")
tod = ny.hour * 60 + ny.minute                                   # NY clock minutes
sess_day = (ny + pd.Timedelta(hours=6)).tz_localize(None).normalize()   # trading day (18:00 → 17:00), = cash date
o, h, l, c = (nq[k].to_numpy() for k in ("open", "high", "low", "close"))
A = htf_atr(nq, "1h", 24).to_numpy()
lr = np.r_[np.nan, np.diff(np.log(c))]
same_day = np.r_[False, sess_day[1:] == sess_day[:-1]]
lr[~same_day] = np.nan
cash = (tod >= 570) & (tod < 960)
on = ~cash & ~((tod >= 960) & (tod < 1080))                      # 18:00–09:30
F = pd.DataFrame({"day": sess_day, "tod": tod, "o": o, "h": h, "l": l, "c": c, "A": A, "lr": lr, "cash": cash, "on": on,
                  "spr": nq.spread.to_numpy(), "tv": nq.tick_volume.to_numpy()}, index=idx)
md = [__doc__.replace("\n", "  \n"), f"Data: {idx[0]:%Y-%m-%d} → {idx[-1]:%Y-%m-%d}, {F.day.nunique()} trading days.\n"]

# daily table
g = F.groupby("day")
Dd = pd.DataFrame({"h": g.h.max(), "l": g.l.min(), "c": g.c.last()})
tr = np.maximum(Dd.h - Dd.l, np.maximum((Dd.h - Dd.c.shift()).abs(), (Dd.l - Dd.c.shift()).abs()))
Dd["D"] = tr.ewm(alpha=1 / 14, adjust=False, min_periods=5).mean().shift(1)
Cs = F[F.cash].groupby("day")
Dd["co"], Dd["ch"], Dd["cl"], Dd["cc"] = Cs.o.first(), Cs.h.max(), Cs.l.min(), Cs.c.last()
Dd["c1030"] = F[F.cash & (F.tod < 630)].groupby("day").c.last()
Os = F[F.on].groupby("day")
Dd["onh"], Dd["onl"] = Os.h.max(), Os.l.min()
Dd["pcc"], Dd["pch"], Dd["pcl"] = Dd.cc.shift(1), Dd.ch.shift(1), Dd.cl.shift(1)
Dd["volq"] = pd.qcut(Dd.D.rank(method="first"), 3, labels=["low vol", "mid vol", "high vol"])
Dd["year"] = Dd.index.year
F["D"] = Dd.D.reindex(F.day.to_numpy()).to_numpy()

# ---------------------------------------------------------------- 1. where is the movement + costs
F["b30"] = (F.tod // 30) * 30
act = F.groupby("b30").agg(abs_ret_bp=("lr", lambda x: 1e4 * np.nanmean(np.abs(x))), n=("lr", "size"),
                           spread_over_A_pct=("spr", "median"))
act["spread_over_A_pct"] = 100 * F.groupby("b30").apply(lambda x: np.nanmedian(x.spr / x.A))
act["share_of_|move|_%"] = 100 * F.groupby("b30").lr.apply(lambda x: np.nansum(np.abs(x))) / np.nansum(np.abs(F.lr))
act.index = [f"{m // 60:02d}:{m % 60:02d}" for m in act.index]
seg = pd.Series({"overnight 18:00–09:30": np.nansum(F.lr[F.on] ** 2), "cash 09:30–16:00": np.nansum(F.lr[F.cash] ** 2),
                 "16:00–17:00": np.nansum(F.lr[~F.on & ~F.cash] ** 2)})
md += ["## 1. Where the movement is (NY clock, 30-min buckets)\n", act.drop(columns="n").round(3).to_markdown(),
       "\nShare of daily variance by segment: " + ", ".join(f"{k} {v / seg.sum():.0%}" for k, v in seg.items()), ""]

# ---------------------------------------------------------------- 2. trend or reversion
def vr_table(mask, name):
    rows = []
    sub = F[mask]
    for q in (5, 15, 30, 60):
        blk = sub.groupby(["day", sub.tod // q]).lr.sum(min_count=q // 2)
        one = sub.lr.dropna()
        vr = blk.var() / (q * one.var())
        nxt = blk.groupby(level=0).shift(-1)
        ac = pd.concat([blk, nxt], axis=1).dropna().corr().iloc[0, 1]
        rows.append({"session": name, "minutes": q, "variance ratio (1 = random)": vr, "autocorr next block (0 = random)": ac,
                     "blocks": blk.notna().sum()})
    return rows


VR = pd.DataFrame(vr_table(F.cash, "cash") + vr_table(F.on, "overnight"))
fh = Dd.dropna(subset=["co", "c1030", "cc", "D"])
first = np.sign(fh.c1030 - fh.co)
rest = (fh.cc - fh.c1030) / fh.D
same = (np.sign(fh.cc - fh.c1030) == first).mean()
cloc = ((Dd.cc - Dd.cl) / (Dd.ch - Dd.cl)).dropna()
# shuffle baseline for close location (within-day shuffled cash returns)
rng = np.random.default_rng(0)
sh = []
for d, x in F[F.cash].groupby("day").lr:
    x = x.dropna().to_numpy()
    if len(x) > 100:
        p = np.cumsum(rng.permutation(x))
        sh.append((p[-1] - p.min()) / (p.max() - p.min() + 1e-12))
sh = np.array(sh)
md += ["## 2. Trend or reversion?\n", VR.round(3).to_markdown(index=False),
       f"\nFirst hour (09:30→10:30) direction vs the rest of the cash session: same sign {same:.1%} (random = 50%); "
       f"rest-of-day move in the first hour's direction {np.mean(first * rest):+.3f} D (t {np.mean(first * rest) / (np.std(first * rest) / np.sqrt(len(rest))):.2f}).",
       f"\nCash close location in the cash range: top/bottom 20% on {((cloc > 0.8) | (cloc < 0.2)).mean():.1%} of days "
       f"vs {((sh > 0.8) | (sh < 0.2)).mean():.1%} for shuffled returns (trend days if higher).", ""]

# ---------------------------------------------------------------- 3. the opening: gaps and opening range
gp = Dd.dropna(subset=["pcc", "co", "D"]).copy()
gp["gap_D"] = (gp.co - gp.pcc) / gp.D
cash_rows = F[F.cash]
lo_by = cash_rows.groupby("day").l.cummin()
hi_by = cash_rows.groupby("day").h.cummax()
fill_t, cont_t = {}, {}
for d, x in cash_rows.groupby("day"):
    if d not in gp.index:
        continue
    pcc_, gap, co_ = gp.at[d, "pcc"], gp.at[d, "gap_D"], gp.at[d, "co"]
    mirror = co_ + (co_ - pcc_)                                   # same distance from the open, the other way
    hit = (x.l.to_numpy() <= pcc_) if gap > 0 else (x.h.to_numpy() >= pcc_)
    hit2 = (x.h.to_numpy() >= mirror) if gap > 0 else (x.l.to_numpy() <= mirror)
    fill_t[d] = x.tod.to_numpy()[np.argmax(hit)] if hit.any() else np.nan
    cont_t[d] = x.tod.to_numpy()[np.argmax(hit2)] if hit2.any() else np.nan
gp["fill_tod"] = pd.Series(fill_t)
gp["cont_tod"] = pd.Series(cont_t)
gp["fill_first"] = np.where(gp.fill_tod.notna() & (gp.cont_tod.isna() | (gp.fill_tod < gp.cont_tod)), 1.0,
                            np.where(gp.cont_tod.notna(), 0.0, np.nan))
gp["bucket"] = pd.cut(gp.gap_D.abs(), [0, 0.05, 0.15, 0.3, 0.6, 99], labels=["<0.05 D", "0.05–0.15", "0.15–0.3", "0.3–0.6", ">0.6"])
gp["go"] = np.sign(gp.cc - gp.co) == np.sign(gp.gap_D)
GT = gp.groupby("bucket", observed=True).agg(days=("gap_D", "size"), filled_by_10_30=("fill_tod", lambda x: (x < 630).mean()),
                                             filled_by_16_00=("fill_tod", lambda x: x.notna().mean()),
                                             same_distance_other_way_by_16_00=("cont_tod", lambda x: x.notna().mean()),
                                             fill_first_of_the_two=("fill_first", "mean"),
                                             cash_closes_in_gap_direction=("go", "mean"))
ORB = []
for n in (5, 15, 30):
    res = []
    for d, x in cash_rows.groupby("day"):
        a_ = x.A.iloc[0]
        if not np.isfinite(a_):
            continue
        orw = x[x.tod < 570 + n]
        rest_ = x[(x.tod >= 570 + n) & (x.tod < 930)]
        if len(orw) < n * 0.8 or rest_.empty:
            continue
        H_, L_ = orw.h.max(), orw.l.min()
        cc_ = rest_.c.to_numpy()
        up, dn = np.flatnonzero(cc_ > H_), np.flatnonzero(cc_ < L_)
        if not len(up) and not len(dn):
            res.append({"broke": 0})
            continue
        k, s = (up[0], 1) if (len(up) and (not len(dn) or up[0] < dn[0])) else (dn[0], -1)
        e = cc_[k]
        hh, ll = rest_.h.to_numpy()[k + 1:], rest_.l.to_numpy()[k + 1:]
        fav = (hh - e) if s > 0 else (e - ll)
        adv = (e - ll) if s > 0 else (hh - e)
        t1 = np.argmax(fav >= 0.5 * a_) if (fav >= 0.5 * a_).any() else 10**9
        t2 = np.argmax(adv >= 0.5 * a_) if (adv >= 0.5 * a_).any() else 10**9
        back = (ll <= L_) if s > 0 else (hh >= H_)
        res.append({"broke": 1, "win": float(t1 < t2) if min(t1, t2) < 10**9 else np.nan,
                    "fail_to_other_side": back.any(), "to_close_A": s * (x.c.iloc[-1] - e) / a_,
                    "or_A": (H_ - L_) / a_})
    r = pd.DataFrame(res)
    b = r[r.broke == 1]
    ORB.append({"opening range": f"{n} min", "days with a break": f"{r.broke.mean():.0%}", "+0.5A before −0.5A": b.win.mean(),
                "reaches the other side": b.fail_to_other_side.mean(), "break → 16:00, in A": b.to_close_A.mean(),
                "median OR width (A)": b.or_A.median()})
md += ["## 3. The opening\n### Gaps (cash open vs previous cash close, in daily ATR)\n", GT.round(3).to_markdown(),
       "\n### Opening-range breaks (first M1 close beyond the range, until 15:30; no costs)\n",
       pd.DataFrame(ORB).round(3).to_markdown(index=False), ""]

# ---------------------------------------------------------------- 4. reactions at levels vs fake levels
def level_reaction(names):
    out = []
    for d, x in cash_rows.groupby("day"):
        if d not in Dd.index:
            continue
        x = x[(x.tod >= 575) & (x.tod < 930)]
        if len(x) < 50:
            continue
        hh, ll, cc_, aa = x.h.to_numpy(), x.l.to_numpy(), x.c.to_numpy(), x.A.to_numpy()
        for nm in names:
            if nm == "round100":
                ref = cc_[0]
                lvls = [np.floor(ref / 100) * 100, np.ceil(ref / 100) * 100]
            else:
                lvls = [Dd.at[d, nm]]
            for L0 in lvls:
                for fake in (False, True):
                    L_ = L0 + (rng.choice([-1, 1]) * rng.uniform(0.3, 1.5) * aa[0] if fake else 0)
                    if not np.isfinite(L_) or not np.isfinite(aa[0]):
                        continue
                    touch = np.flatnonzero((ll <= L_) & (hh >= L_))
                    if not len(touch) or touch[0] == 0:
                        continue
                    k = touch[0]
                    s = 1 if cc_[k - 1] < L_ else -1           # direction of approach
                    a_ = aa[k]
                    fav = (hh[k + 1:] - L_) * s if s > 0 else (L_ - ll[k + 1:])
                    adv = (L_ - ll[k + 1:]) if s > 0 else (hh[k + 1:] - L_)
                    t1 = np.argmax(fav >= 0.5 * a_) if (fav >= 0.5 * a_).any() else 10**9
                    t2 = np.argmax(adv >= 0.5 * a_) if (adv >= 0.5 * a_).any() else 10**9
                    if min(t1, t2) < 10**9:
                        out.append({"level": nm, "fake": fake, "continue": float(t1 < t2)})
    return pd.DataFrame(out)


LR = level_reaction(["pch", "pcl", "pcc", "onh", "onl", "round100"])
LT = LR.groupby(["level", "fake"])["continue"].agg(["size", "mean"]).unstack("fake")
LT.columns = ["n real", "n fake", "P(continue through) real", "P(continue through) fake"] if LT.shape[1] == 4 else LT.columns
LT = LT[[c for c in LT.columns]]
md += ["## 4. First touch of a level in the cash session (09:35–15:30): continue +0.5A through it before −0.5A back?\n",
       LT.round(3).to_markdown(), ""]

# ---------------------------------------------------------------- 5. regime: by volatility tercile and by year
reg = []
for key in ("volq", "year"):
    for kv, dd in Dd.groupby(key, observed=True):
        days = set(dd.index)
        sub = fh[fh.index.isin(days)]
        f_ = np.sign(sub.c1030 - sub.co)
        gsub = gp[gp.index.isin(days) & (gp.gap_D.abs() < 0.3)]
        cl = cloc[cloc.index.isin(days)]
        blk = F[F.cash & F.day.isin(days)].groupby(["day", F.tod // 30]).lr.sum(min_count=15)
        one = F.lr[F.cash & F.day.isin(days)].dropna()
        reg.append({"split": key, "value": str(kv), "days": len(dd),
                    "first-hour continues %": 100 * (np.sign(sub.cc - sub.c1030) == f_).mean(),
                    "small-gap fill by 16:00 %": 100 * gsub.fill_tod.notna().mean(),
                    "trend-day close %": 100 * ((cl > 0.8) | (cl < 0.2)).mean(),
                    "VR 30-min cash": blk.var() / (30 * one.var())})
md += ["## 5. Does it change with volatility and over the years?\n", pd.DataFrame(reg).round(3).to_markdown(index=False)]
(config.REPORTS / "nq_n1_microstructure.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[1:]))
