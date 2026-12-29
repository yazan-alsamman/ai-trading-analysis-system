"""
Layer 0 — Unified Strictly-Causal Data, Session Clock, Cross-Asset & Calendar Loader.

Guarantees:
  1. Single canonical UTC epoch-second index (`utc_s`) aligned from MT5 `Europe/Athens` server time.
  2. Single canonical NY trading day (`ny_day_id`, 17:00 NY rollover) AND server day (`srv_day_id`).
  3. Exact holiday/Friday/normal intraday flatten bar flag (zero accidental overnight/weekend holds!).
  4. All 5 Cross-Assets (`XAGUSD, EURUSD, USDJPY, USDCAD, USDCHF`) aligned strictly BACKWARD (`<= utc_s`).
  5. USD High-Impact news schedule (`calendar.parquet`, `revised` already stripped) mapped strictly causally.
"""
from __future__ import annotations

from dataclasses import dataclass
import numpy as np
import pandas as pd

from apex.config import CROSS_DIR, DEFAULT_RISK, GOLD_PARQUET, REQUIRED_CROSS_SYMBOLS, US_EARLY_CLOSE_MD
from src.cross_data import _backward_asof_close, mt5_ts_to_utc_seconds


@dataclass
class ApexMarketData:
    df: pd.DataFrame                # Gold M1 bars with canonical time columns
    utc_s: np.ndarray               # int64 UTC epoch seconds
    ny_day_id: np.ndarray           # int32 NY trading day id (18:00->17:00 NY)
    ny_date: np.ndarray             # datetime64[ns] NY trading date (normalized)
    ny_mod: np.ndarray              # int16 minutes since 00:00 NY [0..1439]
    ny_mins: np.ndarray             # int16 minutes since 18:00 NY reopen [0..1439]
    srv_day_id: np.ndarray          # int32 MT5 server trading day id
    srv_mod: np.ndarray             # int16 minutes since 00:00 Athens server time
    dow: np.ndarray                 # int8 day of week (0=Mon..4=Fri)
    year: np.ndarray                # int16 calendar year
    force_flat_mask: np.ndarray     # bool: bar >= mandatory intraday flatten minute or day end
    cross_px: dict[str, np.ndarray] # Strictly backward-aligned close prices for 5 cross-assets
    usd_hi_utc_s: np.ndarray        # Sorted unique int64 UTC epoch seconds of USD importance==3 releases
    usd_hi_impact: np.ndarray       # +1 good for USD (bearish Gold), -1 bad for USD, 0 neutral (past only!)


def _compute_ny_clock(utc_s: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Fast vectorized UTC -> America/New_York clock without hanging pandas 3.0 tz_convert on 4M rows."""
    utc_dt = pd.to_datetime(utc_s, unit="s")
    # Localize only unique UTC dates at noon to get exact EST (-5h) / EDT (-4h) offset!
    # Check both 00:00 and 12:00 UTC? Better: use exact DST transition timestamps via unique UTC hours (~95k -> <0.15s)!
    uhours = pd.Series(utc_dt.floor("h").unique()).sort_values()
    ny_h = uhours.dt.tz_localize("UTC").dt.tz_convert("America/New_York").dt.tz_localize(None)
    off_s = (ny_h - uhours).dt.total_seconds().astype(np.int64)
    omap = dict(zip(uhours.astype("datetime64[s]").astype(np.int64), off_s))

    hr_key = (utc_s // 3600) * 3600
    ny_off = pd.Series(hr_key).map(omap).to_numpy(dtype=np.int64)
    ny_s = utc_s + ny_off

    ny_mod = ((ny_s % 86400) // 60).astype(np.int16)
    ny_mins = (((ny_mod - 18 * 60) % 1440)).astype(np.int16)
    # NY trading day rolls at 18:00 NY (same as TRIAD & BookV11!)
    shifted_days = (ny_s + 6 * 3600) // 86400
    ny_day_id, uniques = pd.factorize(shifted_days, sort=False)
    ny_date = pd.to_datetime(shifted_days * 86400, unit="s").to_numpy()
    return ny_day_id.astype(np.int32), ny_date, ny_mod, ny_mins


def load_apex_data(end_date: str | None = None, max_bars: int | None = None) -> ApexMarketData:
    """Load clean Gold M1 + 5 Cross-Assets + USD High-Impact Calendar into unified causal store."""
    df = pd.read_parquet(GOLD_PARQUET)
    if end_date is not None:
        df = df[df["ts"] <= pd.Timestamp(end_date) + pd.Timedelta(days=1) - pd.Timedelta(seconds=1)].reset_index(drop=True)
    if max_bars is not None:
        df = df.iloc[:max_bars].reset_index(drop=True)

    # Contiguous server day_id & day_end
    srv_day_id, _ = pd.factorize(df["day_id"], sort=False)
    srv_day_id = srv_day_id.astype(np.int32)
    df["day_id"] = srv_day_id
    is_srv_day_end = (srv_day_id != np.r_[srv_day_id[1:], -1]).astype(np.bool_)
    df["is_day_end"] = is_srv_day_end

    utc_s = mt5_ts_to_utc_seconds(df["ts"])
    ny_day_id, ny_date, ny_mod, ny_mins = _compute_ny_clock(utc_s)
    is_ny_day_end = (ny_day_id != np.r_[ny_day_id[1:], -1]).astype(np.bool_)

    srv_mod = df["minute_of_day"].to_numpy(dtype=np.int16)
    dow = df["dow"].to_numpy(dtype=np.int8)
    year = df["year"].to_numpy(dtype=np.int16)
    month = df["month"].to_numpy(dtype=np.int8)
    day_of_mo = df["ts"].dt.day.to_numpy(dtype=np.int8)

    # Holiday & Friday early-close flatten mask (eliminates accidental overnight/weekend holds!)
    is_holiday = np.zeros(len(df), dtype=np.bool_)
    for m_, d_ in US_EARLY_CLOSE_MD:
        is_holiday |= (month == m_) & (day_of_mo == d_)
    # Also US Thanksgiving Thursday (4th Thursday of November) & day after (Black Friday)
    is_thanksgiving_wk = (month == 11) & (day_of_mo >= 22) & (day_of_mo <= 29) & ((dow == 3) | (dow == 4))
    is_holiday |= is_thanksgiving_wk

    flat_limit = np.full(len(df), DEFAULT_RISK.flatten_server_min, dtype=np.int16)
    flat_limit = np.where(dow == 4, np.minimum(flat_limit, DEFAULT_RISK.friday_flatten_min), flat_limit)
    flat_limit = np.where(is_holiday, np.minimum(flat_limit, DEFAULT_RISK.holiday_flatten_min), flat_limit)
    force_flat_mask = (srv_mod >= flat_limit) | is_srv_day_end | is_ny_day_end

    # Strictly backward-aligned cross-asset close prices (<= utc_s, zero future leak!)
    cross_px: dict[str, np.ndarray] = {}
    for sym in REQUIRED_CROSS_SYMBOLS:
        p = CROSS_DIR / f"{sym}_m1.parquet"
        adf = pd.read_parquet(p, columns=["ts_utc", "close"])
        src_s = adf["ts_utc"].dt.tz_localize(None).astype("datetime64[s]").astype(np.int64).to_numpy()
        src_c = adf["close"].to_numpy(dtype=np.float64)
        px, _ = _backward_asof_close(utc_s, src_s, src_c)
        cross_px[sym] = px

    # Strictly causal USD High-Impact Economic Calendar (importance == 3)
    cal = pd.read_parquet(CROSS_DIR / "calendar.parquet")
    usd_hi = cal[(cal["currency"] == "USD") & (cal["importance"] == 3)].copy()
    usd_hi["ev_s"] = usd_hi["ts_utc"].dt.tz_localize(None).astype("datetime64[s]").astype(np.int64)
    # Aggregate multiple simultaneous releases at the exact same timestamp
    if "impact" in usd_hi.columns:
        agg = usd_hi.groupby("ev_s")["impact"].apply(
            lambda x: int(np.sign((x == 1).sum() - (x == 2).sum()))
        ).sort_index()
        usd_hi_utc_s = agg.index.to_numpy(dtype=np.int64)
        usd_hi_impact = agg.to_numpy(dtype=np.int8)
    else:
        usd_hi_utc_s = np.sort(usd_hi["ev_s"].unique()).astype(np.int64)
        usd_hi_impact = np.zeros(len(usd_hi_utc_s), dtype=np.int8)

    return ApexMarketData(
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
