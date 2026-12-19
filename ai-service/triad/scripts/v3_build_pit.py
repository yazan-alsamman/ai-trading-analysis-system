"""TRIAD v3: build the point-in-time store from raw downloads (research_v3/TRIAD_V3_DATA_POLICY.md) + Q5 (TRIAD vs real yields).
Raw files are read as data only. Writes research_v3/datasets/point_in_time/*.parquet and
research_v3/reports/final/TRIAD_V3_Q5_real_yields.md."""
import glob
import io
import zipfile

import numpy as np
import pandas as pd

ROOT = "research_v3"
RAW = f"{ROOT}/datasets/raw"
PIT = f"{ROOT}/datasets/point_in_time"
NY = "America/New_York"
INGEST = pd.Timestamp("2026-12-02 05:30", tz="UTC")
L = ["# TRIAD v3 — point-in-time store + Q5 (real yields)\n"]


def treasury():
    out = {}
    for kind, pat in (("real", "par-real-yield-curve-rates-*.csv"), ("nominal", "par-yield-curve-rates-*.csv")):
        fs = [f for f in glob.glob(f"{RAW}/treasury/2026-12-02/{pat}") if "current" not in f and "2003-2023" not in f]
        d = pd.concat([pd.read_csv(f).rename(columns=lambda c: c.strip().lower()) for f in fs], ignore_index=True)
        d["date"] = pd.to_datetime(d["date"], format="mixed", errors="coerce")
        d = d[d.date.notna()]
        out[kind] = d.drop_duplicates("date").set_index("date").sort_index()
    r, n = out["real"], out["nominal"]
    T = pd.DataFrame({"real10": r["10 yr"], "real5": r["5 yr"]}).join(
        pd.DataFrame({"nom10": n["10 yr"], "nom2": n["2 yr"], "nom5": n["5 yr"]}), how="outer")
    T["be10"] = T.nom10 - T.real10
    T = T.astype(float)
    # PIT: Treasury par yields use ~3:30 pm ET quotes and post that evening; conservative publication = next calendar day 08:00 ET.
    T["event_time"] = (T.index + pd.Timedelta(hours=15, minutes=30)).tz_localize(NY).tz_convert("UTC")
    T["publication_time"] = (T.index + pd.Timedelta(days=1, hours=8)).tz_localize(NY).tz_convert("UTC")
    T["ingestion_time"] = INGEST; T["revision_time"] = pd.NaT
    T.index.name = "obs_date"
    T.to_parquet(f"{PIT}/treasury_yields.parquet")
    q = dict(rows=len(T), first=str(T.index.min().date()), last=str(T.index.max().date()),
             missing_real10=int(T.real10.isna().sum()), missing_nom10=int(T.nom10.isna().sum()),
             dup_dates=int(T.index.duplicated().sum()),
             max_abs_daily_change_real10_bp=float(T.real10.diff().abs().max() * 100))
    L.append("## Treasury yields (source: home.treasury.gov par yield curve archives; FRED blocked automated access)\n")
    L.append("Quality: " + ", ".join(f"{k} {v}" for k, v in q.items()) + ".\n")
    L.append("PIT rule used: value for date D usable from D+1 08:00 New York (conservative; verify Treasury's posting time).\n")
    return T


def cot():
    rows = []
    for f in sorted(glob.glob(f"{RAW}/cftc/2026-12-02/*.zip")):
        with zipfile.ZipFile(f) as z:
            for name in z.namelist():
                d = pd.read_csv(io.BytesIO(z.read(name)), low_memory=False)
                d.columns = [c.strip() for c in d.columns]
                nm = [c for c in d.columns if c.lower().startswith("market_and_exchange")][0]
                d = d[d[nm].str.upper().str.startswith("GOLD - COMMODITY EXCHANGE")]
                rows.append(d)
    C = pd.concat(rows, ignore_index=True)
    dc = [c for c in C.columns if "Report_Date_as_YYYY" in c][0]
    C["report_date"] = pd.to_datetime(C[dc])
    keep = {"Open_Interest_All": "oi", "Prod_Merc_Positions_Long_All": "pm_long", "Prod_Merc_Positions_Short_All": "pm_short",
            "Swap_Positions_Long_All": "sw_long", "Swap__Positions_Short_All": "sw_short",
            "M_Money_Positions_Long_All": "mm_long", "M_Money_Positions_Short_All": "mm_short",
            "Other_Rept_Positions_Long_All": "or_long", "Other_Rept_Positions_Short_All": "or_short"}
    have = {k: v for k, v in keep.items() if k in C.columns}
    C = C.drop_duplicates("report_date").set_index("report_date").sort_index()[list(have)].rename(columns=have).astype(float)
    C["mm_net"] = C.mm_long - C.mm_short
    C["mm_net_oi"] = C.mm_net / C.oi
    # PIT: positions as of Tuesday; released Friday 15:30 ET, one business day later in holiday weeks.
    # Conservative: usable from report date + 6 days 16:00 ET (covers a Monday release after a holiday).
    C["event_time"] = (C.index + pd.Timedelta(hours=16)).tz_localize(NY).tz_convert("UTC")
    C["publication_time"] = (C.index + pd.Timedelta(days=6, hours=16)).tz_localize(NY).tz_convert("UTC")
    C["ingestion_time"] = INGEST; C["revision_time"] = pd.NaT
    C.to_parquet(f"{PIT}/cot_gold_disagg.parquet")
    gaps = C.index.to_series().diff().dt.days
    L.append("## CFTC COT — gold (COMEX), disaggregated futures-only\n")
    L.append(f"Rows {len(C)}, {C.index.min().date()} → {C.index.max().date()}; weekly gaps ≠ 7 days: {int((gaps.dropna() != 7).sum())}; "
             f"columns {list(have.values())}; missing in kept columns {int(C[list(have.values())].isna().sum().sum())}.\n")
    L.append("PIT rule used: report (Tuesday) usable from Tuesday + 6 days 16:00 New York (conservative; verify against CFTC's release schedule).\n")
    return C


def q5(T):
    B = pd.read_parquet(f"{ROOT}/portfolio/attribution/triad_daily_2019_2026.parquet")
    B.index = pd.to_datetime(B.index)
    Y = T[["real10", "nom10", "be10"]].copy()
    d = Y.diff() * 100                                           # bp change on date D (close D vs close D-1)
    z = (d - d.rolling(250, min_periods=120).mean().shift(1)) / d.rolling(250, min_periods=120).std().shift(1)   # past-only scale
    X = B.join(d.add_prefix("d_"), how="left").join(z.add_prefix("z_"), how="left")
    X["z_real_prev"] = X.z_real10.shift(1)                       # known before day D trades (published D-1 → usable on D)
    L.append("## Q5 — TRIAD daily R vs 10Y real-yield change\n")
    L.append("Same-day change (D close vs D−1) is NOT known while trading day D runs: it is attribution only. "
             "The previous day's change (published by D 08:00 NY) is the tradable version.\n")
    for col, lab, lo in (("TRIAD2", "TRIAD-2 (LEVELS+TREND) 2019–26", "2019-01-01"), ("TRIAD", "TRIAD-3 2025-04→", "2025-04-01")):
        Z = X[(X.index >= lo) & X.z_real10.notna()].copy()
        Z["shock"] = pd.cut(Z.z_real10, [-99, -1.5, -0.5, 0.5, 1.5, 99], labels=["real yield ↓↓ (z<−1.5)", "↓", "flat", "↑", "real yield ↑↑ (z>1.5)"])
        Z["absq"] = pd.cut(Z.z_real10.abs(), [0, 0.5, 1, 1.5, 99], labels=["|z|<0.5", "0.5–1", "1–1.5", ">1.5"], include_lowest=True)
        g = Z.groupby("shock", observed=True)[col].agg(days="size", total="sum", mean="mean", losing_share=lambda s: (s < 0).mean())
        g2 = Z.groupby("absq", observed=True)[col].agg(days="size", total="sum", mean="mean", losing_share=lambda s: (s < 0).mean())
        Z["prev"] = pd.cut(Z.z_real_prev, [-99, -1.5, -0.5, 0.5, 1.5, 99], labels=["prev ↓↓", "prev ↓", "prev flat", "prev ↑", "prev ↑↑"])
        g3 = Z.groupby("prev", observed=True)[col].agg(days="size", total="sum", mean="mean", losing_share=lambda s: (s < 0).mean())
        L.append(f"### {lab}\n\nSame-day real-yield shock (attribution):\n\n{g.to_markdown(floatfmt='.3f')}\n\nShock size:\n\n{g2.to_markdown(floatfmt='.3f')}\n\n"
                 f"Previous day's shock (known before trading):\n\n{g3.to_markdown(floatfmt='.3f')}\n\n"
                 f"corr(day R, same-day Δreal bp) {Z[col].corr(Z.d_real10):+.3f}; corr(day R, |z|) {Z[col].corr(Z.z_real10.abs()):+.3f}; "
                 f"corr(day R, prev-day z) {Z[col].corr(Z.z_real_prev):+.3f}; corr(day R, same-day Δbreakeven) {Z[col].corr(Z.d_be10):+.3f}.\n")


if __name__ == "__main__":
    T = treasury(); cot(); q5(T)
    open(f"{ROOT}/reports/final/TRIAD_V3_Q5_real_yields.md", "w", encoding="utf-8").write("\n".join(L))
    print("\n".join(L))
