"""
GOLD APEX v4 — Unified Strictly-Causal Data Loader (7 Live Cross-Assets + Exact NY-Clock Flatten).

Cross-Assets (all non-expiring live FxPro MT5 FX/Metals symbols):
  XAGUSD (SILVER), EURUSD, USDJPY, USDCAD, USDCHF, AUDUSD, GBPUSD
Plus exact zero-overhead mathematical synthetics:
  EURJPY = EURUSD * USDJPY
  GBPJPY = GBPUSD * USDJPY
  XAU_XAG = GOLD / XAGUSD

Flatten Clock (100% identical to MT5 v3.01/v4 NY-Session Clock):
  - Normal Mon-Thu : 16:45 NY (ny_mins >= 1365)
  - Friday         : 14:00 NY (ny_mins >= 1200)
  - US Holidays    : 12:30 NY (ny_mins >= 1110) — incl. MLK, Pres, Memorial, Juneteenth, Jul 3-4, Labor, Thanksgiving, Xmas Eve, NYE, Good Friday (Computus) & Maundy Thursday!
"""
from __future__ import annotations

from dataclasses import dataclass
import numpy as np
import pandas as pd

from apex.config import CROSS_DIR, GOLD_PARQUET
from apex.data import _compute_ny_clock
from src.cross_data import _backward_asof_close, mt5_ts_to_utc_seconds

V4_CROSS_SYMBOLS: tuple[str, ...] = (
    "XAGUSD", "EURUSD", "USDJPY", "USDCAD", "USDCHF", "AUDUSD", "GBPUSD",
)

# Strictly locked development/validation cutoff so FULL 2026 stays 100% unseen on MT5 real ticks!
V4_DEV_END = "2025-12-31"


def _good_friday_md(year: int) -> tuple[int, int]:
    """Exact Anonymous Gregorian Computus -> Good Friday (month, day)."""
    a = year % 19
    b = year // 100
    c = year % 100
    d = b // 4
    e = b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i = c // 4
    k = c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    em = (h + l - 7 * m + 114) // 31
    ed = ((h + l - 7 * m + 114) % 31) + 1
    gd = ed - 2
    gm = em
    if gd <= 0:
        gm = 3
        gd += 31
    return gm, gd


def _is_us_early_close_ny(ny_year: np.ndarray, ny_mon: np.ndarray, ny_day: np.ndarray, ny_dow: np.ndarray) -> np.ndarray:
    """Exact mirror of MQL5 IsUsEarlyCloseHoliday() on NY trading date."""
    hol = (
        ((ny_mon == 12) & ((ny_day == 24) | (ny_day == 31)))
        | ((ny_mon == 7) & ((ny_day == 3) | (ny_day == 4)))
        | ((ny_mon == 6) & (ny_day == 19))
        | ((ny_mon == 1) & (ny_dow == 0) & (ny_day >= 15) & (ny_day <= 21))    # MLK
        | ((ny_mon == 2) & (ny_dow == 0) & (ny_day >= 15) & (ny_day <= 21))    # Presidents
        | ((ny_mon == 5) & (ny_dow == 0) & (ny_day >= 25))                     # Memorial
        | ((ny_mon == 9) & (ny_dow == 0) & (ny_day <= 7))                      # Labor
        | ((ny_mon == 11) & (ny_day >= 22) & (ny_day <= 29) & ((ny_dow == 3) | (ny_dow == 4)))  # Thanksgiving
    )
    for yr in np.unique(ny_year):
        gm, gd = _good_friday_md(int(yr))
        # Good Friday AND Maundy Thursday (day before)
        tm, td = (gm, gd - 1) if gd > 1 else (3, 31)
        hol |= (ny_year == yr) & (((ny_mon == gm) & (ny_day == gd)) | ((ny_mon == tm) & (ny_day == td)))
    return hol


@dataclass
class ApexV4Data:
    df: pd.DataFrame
    utc_s: np.ndarray
    ny_day_id: np.ndarray
    ny_date: np.ndarray
    ny_mod: np.ndarray
    ny_mins: np.ndarray
    srv_day_id: np.ndarray
    srv_mod: np.ndarray
    dow: np.ndarray
    year: np.ndarray
    force_flat_mask: np.ndarray
    cross_px: dict[str, np.ndarray]  # 7 live FX/Metals + synthetics EURJPY, GBPJPY, XAU_XAG
    usd_hi_utc_s: np.ndarray
    usd_hi_impact: np.ndarray


def load_v4_data(end_date: str | None = V4_DEV_END, max_bars: int | None = None) -> ApexV4Data:
    """Load GOLD M1 + 7 live cross-assets + synthetics + USD high-impact calendar with NY-Clock flatten."""
    df = pd.read_parquet(GOLD_PARQUET)
    if end_date is not None:
        df = df[df["ts"] <= pd.Timestamp(end_date) + pd.Timedelta(days=1) - pd.Timedelta(seconds=1)].reset_index(drop=True)
    if max_bars is not None:
        df = df.iloc[:max_bars].reset_index(drop=True)

    srv_day_id, _ = pd.factorize(df["day_id"], sort=False)
    srv_day_id = srv_day_id.astype(np.int32)
    df["day_id"] = srv_day_id
    is_srv_day_end = (srv_day_id != np.r_[srv_day_id[1:], -1]).astype(np.bool_)
    df["is_day_end"] = is_srv_day_end

    utc_s = mt5_ts_to_utc_seconds(df["ts"])
    ny_day_id, ny_date, ny_mod, ny_mins = _compute_ny_clock(utc_s)
    is_ny_day_end = (ny_day_id != np.r_[ny_day_id[1:], -1]).astype(np.bool_)

    ny_dt = pd.to_datetime(ny_date)
    ny_yr = ny_dt.year.to_numpy(dtype=np.int16)
    ny_mo = ny_dt.month.to_numpy(dtype=np.int8)
    ny_dy = ny_dt.day.to_numpy(dtype=np.int8)
    ny_dw = ny_dt.dayofweek.to_numpy(dtype=np.int8)

    # Exact NY-Clock Flatten: 16:45 NY (1365m) Mon-Thu | 14:00 NY (1200m) Fri | 12:30 NY (1110m) Holiday
    is_hol = _is_us_early_close_ny(ny_yr, ny_mo, ny_dy, ny_dw)
    flat_ny_mins = np.full(len(df), 1365, dtype=np.int16)
    flat_ny_mins = np.where(ny_dw == 4, np.minimum(flat_ny_mins, 1200), flat_ny_mins)
    flat_ny_mins = np.where(is_hol, np.minimum(flat_ny_mins, 1110), flat_ny_mins)
    force_flat_mask = (ny_mins >= flat_ny_mins) | is_ny_day_end | is_srv_day_end

    srv_mod = df["minute_of_day"].to_numpy(dtype=np.int16)
    dow = df["dow"].to_numpy(dtype=np.int8)
    year = df["year"].to_numpy(dtype=np.int16)

    # Strictly backward-aligned 7 cross-assets (<= utc_s)
    cross_px: dict[str, np.ndarray] = {}
    for sym in V4_CROSS_SYMBOLS:
        p = CROSS_DIR / f"{sym}_m1.parquet"
        adf = pd.read_parquet(p, columns=["ts_utc", "close"])
        src_s = adf["ts_utc"].dt.tz_localize(None).astype("datetime64[s]").astype(np.int64).to_numpy()
        src_c = adf["close"].to_numpy(dtype=np.float64)
        px, _ = _backward_asof_close(utc_s, src_s, src_c)
        cross_px[sym] = px

    # Exact zero-cost synthetics (100% identical in MQL5!)
    cross_px["EURJPY"] = cross_px["EURUSD"] * cross_px["USDJPY"]
    cross_px["GBPJPY"] = cross_px["GBPUSD"] * cross_px["USDJPY"]
    g_close = df["close"].to_numpy(dtype=np.float64)
    with np.errstate(divide="ignore", invalid="ignore"):
        cross_px["XAU_XAG"] = np.where(cross_px["XAGUSD"] > 1e-6, g_close / cross_px["XAGUSD"], np.nan)

    # Strictly causal USD High-Impact Calendar
    cal = pd.read_parquet(CROSS_DIR / "calendar.parquet")
    usd_hi = cal[(cal["currency"] == "USD") & (cal["importance"] == 3)].copy()
    usd_hi["ev_s"] = usd_hi["ts_utc"].dt.tz_localize(None).astype("datetime64[s]").astype(np.int64)
    if "impact" in usd_hi.columns:
        agg = usd_hi.groupby("ev_s")["impact"].apply(
            lambda x: int(np.sign((x == 1).sum() - (x == 2).sum()))
        ).sort_index()
        usd_hi_utc_s = agg.index.to_numpy(dtype=np.int64)
        usd_hi_impact = agg.to_numpy(dtype=np.int8)
    else:
        usd_hi_utc_s = np.sort(usd_hi["ev_s"].unique()).astype(np.int64)
        usd_hi_impact = np.zeros(len(usd_hi_utc_s), dtype=np.int8)

    return ApexV4Data(
        df=df,
        utc_s=utc_s,
        ny_day_id=ny_day_id,
        ny_date=ny_date,
        ny_mod=ny_mod,
        ny_mins=ny_mins,
        srv_day_id=srv_day_id,
        srv_mod=srv_mod,
        dow=dow,
        year=year,
        force_flat_mask=force_flat_mask,
        cross_px=cross_px,
        usd_hi_utc_s=usd_hi_utc_s,
        usd_hi_impact=usd_hi_impact,
    )
