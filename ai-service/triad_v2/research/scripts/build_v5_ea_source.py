"""Surgically construct `d:\t\mt5\GOLD_APEX_v5_EA.mq5` (17 Verified Champions, 20 Native LightGBM Heads) from proven `GOLD_APEX_v4_EA.mq5`."""
from __future__ import annotations

from pathlib import Path

SRC_V4 = Path(r"d:\t\mt5\GOLD_APEX_v4_EA.mq5")
DST_V5 = Path(r"d:\t\mt5\GOLD_APEX_v5_EA.mq5")


def rep(txt: str, old: str, new: str, label: str) -> str:
    assert old in txt, f"ANCHOR NOT FOUND: {label}"
    assert txt.count(old) == 1, f"ANCHOR NOT UNIQUE ({txt.count(old)}x): {label}"
    return txt.replace(old, new)


def main():
    s = SRC_V4.read_text(encoding="utf-8")

    # 1. Header, #property, #include, Inputs, Pillar defines & globals
    old_top = '''//+------------------------------------------------------------------+
//|                                             GOLD_APEX_v4_EA.mq5  |
//|  GOLD APEX v4 — 13-Pillar Post-2024 Regime-Adaptive Orthogonal   |
//|    AI System (9 Native MQL5 LightGBM Heads | Zero Python/DLLs)   |
//|                                                                  |
//| 13 Independent Orthogonal Pillars (Magics 4001..4013):           |
//|   4001 P2_GlobalMacro    : Ex-USD Intrinsic + Native 1.6R TP     |
//|   4002 P3a_InstBO_L      : High-Eff Vol-Surge BO + Causal Trail  |
//|   4003 P3c_MacroConfBO   : Silver+USD Confirmed M15 Donchian BO  |
//|   4004 P4_TrendDip       : Multi-Day Clean Trend Vol-Gated Dip   |
//|   4005 P5_Round50_AI     : $50 Magnet + Partial + 22f Binary AI  |
//|   4006 P6_MACD_MetaAI    : M15 MACD + VG/Macro + 36f Huber AI    |
//|   4007 P7_StructLvl_AI   : Pure PD/PW/Asia/H4 + 36f Dual-Head AI |
//|   4008 P8_FixPM_London   : LBMA 15:00 Fix + 2R TP + VG28 Rule    |
//|   4009 P9_Ext10d_Trail   : 10-Day High/Low BO + 50% Partial+Trl  |
//|   4010 P10_TSMOM_NY_AI   : NY-Clock TSMOM + VG28 + 36f Huber AI  |
//|   4011 P11_AsiaSGE_AI    : Asia/Shanghai Flow + VG28 + 36f AI    |
//|   4012 P12_DipH4_AI      : 4-Sub H4 Trend Dip + 36f Dual-Head AI |
//|   4013 P13_Swarm_AI      : 12-Sig Consensus + VG28 + 36f Bin AI  |
//+------------------------------------------------------------------+
#property copyright "GOLD APEX v4.01 — 9-Pillar Verified Real-Tick Orthogonal AI Champion"
#property version   "4.01"
#property description "9 Real-Tick Verified Pillars (+4 Optional Toggles) | 9 Compiled LightGBM Heads | Fixed Synth-Vol & Year-Reset Calibration."

#include "apex_v4_models.mqh"

//--- Safety & Mode
input group "=== Safety & Live Guard ==="
input bool   InpAllowReal          = false;     // SAFETY LOCK: must be true on REAL accounts (Demo & Tester always allowed)
input bool   InpShowDashboard      = true;      // Show compact on-chart status panel (live/demo & visual tester)
input bool   InpVerboseLog         = false;     // Print detailed signal & governor logs

//--- Pillar Selection (13 Orthogonal Pillars — Individual 1-Click Toggles)
input group "=== Upgraded Core Pillars (Magics 4001..4006) ==="
input bool   InpEnable_P2_Macro    = true;      // Magic 4001: P2 Global Ex-USD Intrinsic + Native 1.6R TP (verified!)
input bool   InpEnable_P3a_InstBO  = true;      // Magic 4002: P3a Institutional Vol-Surge Breakout + Trail
input bool   InpEnable_P3c_MacroBO = false;     // Magic 4003: [OPTIONAL] P3c Silver+USD Donchian BO (thinner on FxPro spreads)
input bool   InpEnable_P4_TrendDip = false;     // Magic 4004: [OPTIONAL] P4 Trend Dip (weak in 2026 bear correction)
input bool   InpEnable_P5_Round50  = true;      // Magic 4005: P5 $50 Magnet + 50% Partial + 22f Binary AI
input bool   InpEnable_P6_MACD_AI  = true;      // Magic 4006: P6 M15 MACD + VolGate/Macro + 36f Huber Meta-AI (PF 1.50/1.88!)

input group "=== Post-2024 Rescued & New Orthogonal Pillars (Magics 4007..4013) ==="
input bool   InpEnable_P7_StructLv = true;      // Magic 4007: P7 Pure Structural Levels (PD/PW/Asia/H4) + Dual-Head AI
input bool   InpEnable_P8_FixPM    = false;     // Magic 4008: [OPTIONAL] P8 LBMA London Fix (thin on FxPro spreads)
input bool   InpEnable_P9_Ext10d   = true;      // Magic 4009: P9 10-Day Extreme Breakout + 50% Partial+Trail Rule
input bool   InpEnable_P10_TSMOM   = false;     // Magic 4010: [OPTIONAL] P10 TSMOM (disabled — weak on live open spreads)
input bool   InpEnable_P11_AsiaSGE = true;      // Magic 4011: P11 Asia/Shanghai SGE Flow + VG28 + 36f Huber AI (PF 1.40!)
input bool   InpEnable_P12_DipH4   = true;      // Magic 4012: P12 Rescued DIP8 H4 Pullbacks + Dual-Head AI (2026 PF 1.21!)
input bool   InpEnable_P13_Swarm   = true;      // Magic 4013: P13 Rescued 12-Sig Swarm Consensus + VG28 + Bin AI (2026 PF 1.28!)

//--- Portfolio Risk Governor & AI Conviction Sizing
input group "=== Portfolio Risk Governor & AI Conviction Sizing ==="
input double InpRiskPct            = 0.45;      // Base risk per trade (% equity: 0.40=low DD, 0.45=balanced, 0.50=max growth)
input bool   InpConvictionSizing   = true;      // AI Conviction Sizing: top tier 1.30x, mid 1.00x, lower 0.70x
input bool   InpCompounded         = true;      // true = Compounded Day-Start Equity, false = Fixed Initial Balance
input double InpDailyLossLimitPct  = 3.00;      // Hard Account-Wide Daily Realized Loss Stop (%)
input double InpMaxNetDirRiskPct   = 3.00;      // Max Net Open Directional Risk (%) across active pillars
input int    InpClusterMode        = 0;         // 30m Same-Side Cluster: 0=Cap2 (1+1), 1=Merge135 (1+0.35), 2=Cap1
input int    InpClusterWindowMin   = 30;        // Anti-cluster lookback window (minutes)
input int    InpMaxDailyTrades     = 16;        // Hard portfolio daily trade cap
input double InpMaxLot             = 25.0;      // Hard maximum lot cap per trade
input int    InpMaxSpreadPts       = 90;        // Max allowed spread in points at entry (0 = disable)
input int    InpSlippagePts        = 30;        // Max order deviation in points'''

    new_top = '''//+------------------------------------------------------------------+
//|                                             GOLD_APEX_v5_EA.mq5  |
//|  GOLD APEX v5.00 — 17-Pillar Post-2024 Orthogonal AI Champion    |
//|    (20 Native MQL5 LightGBM Heads | 44f Brain v3 | Zero DLLs!)   |
//+------------------------------------------------------------------+
#property copyright "GOLD APEX v5.00 — 17-Pillar Orthogonal AI Champion (20 Native LightGBM Heads)"
#property version   "5.00"
#property description "9 Verified v4.01 Champions + 8 Placebo-Verified FxPro-32pt v5 Champions | 20 Compiled LightGBM Heads | Zero Python/DLLs."

#include "apex_v5_models.mqh"

//--- Safety & Mode
input group "=== Safety & Live Guard ==="
input bool   InpAllowReal          = false;     // SAFETY LOCK: must be true on REAL accounts (Demo & Tester always allowed)
input bool   InpShowDashboard      = true;      // Show compact on-chart status panel (live/demo & visual tester)
input bool   InpVerboseLog         = false;     // Print detailed signal & governor logs

//--- Proven v4.01 9-Champion Core (Magics 5001..5009)
input group "=== Proven v4.01 9-Champion Core (Magics 5001..5009) ==="
input bool   InpEnable_P2_Macro    = true;      // 5001: P01 Global Ex-USD Intrinsic + Native 1.6R TP
input bool   InpEnable_P3a_InstBO  = true;      // 5002: P02 Institutional Vol-Surge Breakout Long + Trail
input bool   InpEnable_P5_Round50  = true;      // 5003: P03 $50 Magnet + 50% Partial + 22f Binary AI
input bool   InpEnable_P6_MACD_AI  = true;      // 5004: P04 M15 MACD + VG/Macro + 36f Huber Meta-AI
input bool   InpEnable_P7_StructLv = true;      // 5005: P05 Pure Structural Levels (PD/PW/Asia/H4) + 36f Dual AI
input bool   InpEnable_P9_Ext10d   = true;      // 5006: P06 10-Day Extreme Breakout + 50% Partial+Trail Rule
input bool   InpEnable_P11_AsiaSGE = true;      // 5007: P07 Asia/Shanghai SGE Flow + VG28 + 36f Huber AI
input bool   InpEnable_P12_DipH4   = true;      // 5008: P08 Rescued DIP8 H4 Pullbacks + 36f Dual AI
input bool   InpEnable_P13_Swarm   = true;      // 5009: P09 Rescued 12-Sig Swarm Consensus + VG28 + 36f Bin AI

//--- Brand-New Placebo-Verified v5 Champions (Magics 5010..5017 — Trained on FXPRO 32-pt!)
input group "=== Brand-New Placebo-Verified v5 Champions (Magics 5010..5017) ==="
input bool   InpEnable_V10_R100    = true;      // 5010: P10 $100 Option-Strike Gamma (2R TP) + CHOP + 36f Multi-Depth CONS
input bool   InpEnable_V11_NAsia   = true;      // 5011: P11 Narrow-Asia London Expansion (EOD) + VG28 + 44f BIN AI
input bool   InpEnable_V12_VolSpk  = true;      // 5012: P12 Asymmetric Down/Up Vol-Spike (1.6R TP) + VG28+CHOP + 44f DUAL AI
input bool   InpEnable_V13_Squeeze = true;      // 5013: P13 M15 BB-in-KC Squeeze Release (2R TP) + VG28+CHOP + 44f BIN AI
input bool   InpEnable_V14_H1Kelt  = true;      // 5014: P14 H1 Keltner Channel Ignition (EOD) + CHOP + 44f BIN AI
input bool   InpEnable_V15_VWAPRec = true;      // 5015: P15 Institutional VWAP Reclaim (EOD) + VG28 + 44f Multi-Depth CONS
input bool   InpEnable_V16_Turt5d  = true;      // 5016: P16 5-Day Sovereign Donchian (Partial+Trail) + CHOP + 44f REG AI
input bool   InpEnable_V17_Turt20d = true;      // 5017: P17 20-Day Sovereign Turtle (Partial+Trail) + CHOP PURE RULE (0 ML!)

//--- Portfolio Risk Governor, AI Conviction Sizing & Power #5 Meta-Gates
input group "=== Portfolio Risk Governor & Power #5 Meta-Gates ==="
input double InpRiskPct            = 0.40;      // Base risk per trade (% equity: 0.35=low DD, 0.40=balanced 17P, 0.45=high growth)
input bool   InpConvictionSizing   = true;      // AI Conviction Sizing: top tier 1.30x, mid 1.00x, lower 0.70x
input bool   InpCompounded         = true;      // true = Compounded Day-Start Equity, false = Fixed Initial Balance
input double InpDailyLossLimitPct  = 3.00;      // Hard Account-Wide Daily Realized Loss Stop (%)
input double InpMaxNetDirRiskPct   = 3.50;      // Max Net Open Directional Risk (%) across 17 active pillars
input int    InpClusterMode        = 0;         // 30m Same-Side Cluster: 0=Cap2 (1+1), 1=Merge135 (1+0.35), 2=Cap1
input int    InpClusterWindowMin   = 30;        // Anti-cluster lookback window (minutes)
input int    InpConflictBlockMin   = 15;        // Power #5A: Anti-Whipsaw opposite-side block window in minutes (0=disable)
input double InpSoftDdThrottlePct  = 0.0;       // Power #5B: Soft DD Throttle trigger % (0.0=max growth, 4.0=0.75x DD shield)
input int    InpMaxDailyTrades     = 18;        // Hard portfolio daily trade cap
input double InpMaxLot             = 25.0;      // Hard maximum lot cap per trade
input int    InpMaxSpreadPts       = 90;        // Max allowed spread in points at entry (0 = disable)
input int    InpSlippagePts        = 30;        // Max order deviation in points'''
    s = rep(s, old_top, new_top, "header & inputs")

    # 2. MagicBase + Pillar indices & specs
    old_pil = '''//--- Magic Numbers
input group "=== Magic Numbers ==="
input long   InpMagicBase          = 4001;      // Base Magic (4001..4013)

//--- Pillar Indices
#define PIL_P2    0
#define PIL_P3A   1
#define PIL_P3C   2
#define PIL_P4    3
#define PIL_P5    4
#define PIL_P6    5
#define PIL_P7    6
#define PIL_P8    7
#define PIL_P9    8
#define PIL_P10   9
#define PIL_P11  10
#define PIL_P12  11
#define PIL_P13  12
#define NUM_PIL  13

#define MAX_PART_TRACK 24
#define MAX_CL_REC     64

//--- Global Pillar Specs
long   g_magic[NUM_PIL];
string g_pil_name[NUM_PIL] = {
   "P2_GlobalMacro",   "P3a_InstBO_L", "P3c_MacroConfBO", "P4_TrendDip",
   "P5_Round50_AI",    "P6_MACD_MetaAI", "P7_StructLvl_AI", "P8_FixPM_London",
   "P9_Ext10d_Trail",  "P10_TSMOM_NY_AI", "P11_AsiaSGE_AI", "P12_DipH4_AI", "P13_Swarm_AI"
};
int g_pil_max_conc[NUM_PIL] = {1, 1, 1, 1, 2, 1, 2, 1, 1, 2, 1, 1, 1};
int g_pil_max_day[NUM_PIL]  = {1, 2, 2, 2, 3, 2, 3, 1, 2, 3, 2, 3, 3};
int g_pil_cd_min[NUM_PIL]   = {30, 30, 30, 30, 15, 30, 15, 60, 30, 30, 45, 30, 30};'''

    new_pil = '''//--- Magic Numbers
input group "=== Magic Numbers ==="
input long   InpMagicBase          = 5001;      // Base Magic (5001..5017)

//--- Pillar Indices (17 Verified Champions!)
#define PIL_P2    0
#define PIL_P3A   1
#define PIL_P5    2
#define PIL_P6    3
#define PIL_P7    4
#define PIL_P9    5
#define PIL_P11   6
#define PIL_P12   7
#define PIL_P13   8
#define PIL_V10   9
#define PIL_V11  10
#define PIL_V12  11
#define PIL_V13  12
#define PIL_V14  13
#define PIL_V15  14
#define PIL_V16  15
#define PIL_V17  16
#define NUM_PIL  17

#define MAX_PART_TRACK 32
#define MAX_CL_REC     96

//--- Global Pillar Specs
long   g_magic[NUM_PIL];
string g_pil_name[NUM_PIL] = {
   "P01_GlobalMacro", "P02_InstBO_L",     "P03_Round50_AI",    "P04_MACD_MetaAI",
   "P05_StructLvl",   "P06_Ext10d_Trail", "P07_AsiaSGE_AI",    "P08_DipH4_AI",
   "P09_Swarm_AI",    "P10_Round100_AI",  "P11_NarrowAsia_AI", "P12_VolSpike_AI",
   "P13_Squeeze_AI",  "P14_H1Keltner_AI", "P15_VWAPRec_AI",    "P16_Turtle5d_AI",
   "P17_Turtle20d"
};
int g_pil_max_conc[NUM_PIL] = {1, 1, 2, 1, 2, 1, 1, 1, 1,  1, 1, 1, 1, 1, 1, 1, 1};
int g_pil_max_day[NUM_PIL]  = {1, 2, 3, 2, 3, 2, 2, 3, 3,  2, 2, 2, 2, 2, 2, 2, 2};
int g_pil_cd_min[NUM_PIL]   = {30, 30, 15, 30, 15, 30, 45, 30, 30,  30, 30, 30, 30, 30, 30, 30, 30};'''
    s = rep(s, old_pil, new_pil, "pillar indices")

    # 3. Extra state variables & 20 calibration buffers
    old_state = '''// 20-Day NY Range Ring (for 20d Median Room + 5d/20d Expansion Ratio + 10d High/Low!)
double g_ny_rng_ring[20], g_d_hi_ring[20], g_d_lo_ring[20];
int    g_ny_rng_cnt = 0;
double g_ny_med20_rng = 0.0, g_atr_expand = 1.0, g_d10_h = 0.0, g_d10_l = 0.0;
bool   g_has_d10 = false;

// Per-Day Trigger Flags
bool   g_p7_used[8];       // 4 structural levels x (up, dn)
bool   g_p8_fixpm_done = false;
bool   g_p9_u_done = false, g_p9_d_done = false;
double g_r50_lvl[32]; bool g_r50_armed[32]; int g_r50_cnt = 0;
int    g_swarm_prev_score = 0;
long   g_p11_dedup_p = -1000000000, g_p11_dedup_n = -1000000000;
long   g_p12_dedup_p = -1000000000, g_p12_dedup_n = -1000000000;
long   g_p12_sub_p[4], g_p12_sub_n[4];
long   g_p13_dedup_p = -1000000000, g_p13_dedup_n = -1000000000;

// P10 TSMOM Fixed NY Clocks (03:00 [179], 08:00 [479], 09:30 [569], 13:00 [779])
int    g_ts_mods[4] = {179, 479, 569, 779};
double g_ts_prev_c[4]; bool g_ts_has_prev[4]; int g_ts_last_day[4];
double g_ts_ret_ring[4][60]; int g_ts_ret_cnt[4];
long   g_p10_dedup_p = -1000000000, g_p10_dedup_n = -1000000000;

// Incremental HTF Indicators: M5, M15, H1, H4, M1 ATR, 20d Spread
long   g_m5_bucket = -1; double g_m5_c = 0.0; bool g_m5_has = false;
double g_m5_lc = 0.0, g_m5_rg = 0.0, g_m5_rl = 0.0, g_m5_rsi14 = 50.0; int g_m5_rc = 0; bool g_m5_init = false;

long   g_m15_bucket = -1; double g_m15_c = 0.0; bool g_m15_has = false;
double g_m15_e20 = 0.0, g_m15_e50 = 0.0, g_m15_e12 = 0.0, g_m15_e26 = 0.0, g_m15_sig9 = 0.0;
double g_m15_mh = 0.0, g_m15_mhp = 0.0, g_m15_rg = 0.0, g_m15_rl = 0.0, g_m15_lc = 0.0, g_m15_rsi = 50.0;
double g_m15_r2g = 0.0, g_m15_r2l = 0.0, g_m15_rsi2 = 50.0; bool g_m15_r2_init = false;
int    g_m15_rc = 0; bool g_m15_init = false;'''

    new_state = '''// 20-Day NY Range Ring (20d Median Room + 5d/20d Expansion + 5d / 10d / 20d Turtle High/Low!)
double g_ny_rng_ring[20], g_d_hi_ring[20], g_d_lo_ring[20];
int    g_ny_rng_cnt = 0;
double g_ny_med20_rng = 0.0, g_atr_expand = 1.0;
double g_d5_h = 0.0, g_d5_l = 0.0, g_d10_h = 0.0, g_d10_l = 0.0, g_d20_h = 0.0, g_d20_l = 0.0;
bool   g_has_d5 = false, g_has_d10 = false, g_has_d20 = false;

// Power #5B Soft DD Throttle state
double g_eq_peak = 0.0;
bool   g_dd_throttled = false;

// Per-Day Trigger Flags (v4.01 + v5!)
bool   g_p7_used[8];
bool   g_p9_u_done = false, g_p9_d_done = false;
bool   g_v11_u_done = false, g_v11_d_done = false;
bool   g_v16_u_done = false, g_v16_d_done = false;
bool   g_v17_u_done = false, g_v17_d_done = false;
double g_r50_lvl[32];  bool g_r50_armed[32];  int g_r50_cnt = 0;
double g_r100_lvl[16]; bool g_r100_armed[16]; int g_r100_cnt = 0;
int    g_swarm_prev_score = 0;
int    g_kelt_prev_st = 0;
long   g_p11_dedup_p = -1000000000, g_p11_dedup_n = -1000000000;
long   g_p12_dedup_p = -1000000000, g_p12_dedup_n = -1000000000;
long   g_p12_sub_p[4], g_p12_sub_n[4];
long   g_p13_dedup_p = -1000000000, g_p13_dedup_n = -1000000000;
long   g_v10_dedup_p = -1000000000, g_v10_dedup_n = -1000000000;
long   g_v12_dedup_p = -1000000000, g_v12_dedup_n = -1000000000;
long   g_v13_dedup_p = -1000000000, g_v13_dedup_n = -1000000000;
long   g_v15_dedup_p = -1000000000, g_v15_dedup_n = -1000000000;

// Incremental v5 Brain-v3 State: Asymmetric Down/Up Vol, Morning VWAP & Efficiency, M5/M15 Squeeze/Box
double g_down_var = 0.0, g_up_var = 0.0, g_down_up_vol = 1.0; bool g_var_init = false;
long   g_prev_m1_utc = 0;
int    g_morn_bars = 0, g_morn_above = 0;
double g_morn_start_c = 0.0; bool g_morn_has_start = false;
double g_morn_vwap_frac = 0.0, g_morn_eff = 0.0;

// Incremental HTF Indicators: M5 (OHLC + RSI14), M15 (OHLC + Squeeze/Box + EMA/MACD/RSI), H1, H4
long   g_m5_bucket = -1; double g_m5_o = 0.0, g_m5_h = -1e18, g_m5_l = 1e18, g_m5_c = 0.0; bool g_m5_has = false;
double g_m5_co = 0.0, g_m5_ch = 0.0, g_m5_cl = 0.0, g_m5_cc = 0.0;
double g_m5_lc = 0.0, g_m5_rg = 0.0, g_m5_rl = 0.0, g_m5_rsi14 = 50.0; int g_m5_rc = 0; bool g_m5_init = false;

long   g_m15_bucket = -1; double g_m15_o = 0.0, g_m15_h = -1e18, g_m15_l = 1e18, g_m15_c = 0.0; bool g_m15_has = false;
double g_m15_co = 0.0, g_m15_ch = 0.0, g_m15_cl = 0.0, g_m15_cc = 0.0;
double g_m15_e20 = 0.0, g_m15_e50 = 0.0, g_m15_e12 = 0.0, g_m15_e26 = 0.0, g_m15_sig9 = 0.0;
double g_m15_mh = 0.0, g_m15_mhp = 0.0, g_m15_rg = 0.0, g_m15_rl = 0.0, g_m15_lc = 0.0, g_m15_rsi = 50.0;
double g_m15_r2g = 0.0, g_m15_r2l = 0.0, g_m15_rsi2 = 50.0; bool g_m15_r2_init = false;
int    g_m15_rc = 0; bool g_m15_init = false;
double g_m15_c_ring[20], g_m15_h_ring[16], g_m15_l_ring[16];
int    g_m15_cnt = 0, g_m15_sqz_run = 0, g_m15_prev_sqz = 0;
double g_m15_atr20 = 0.0, g_m15_box_hi = 0.0, g_m15_box_lo = 0.0, g_m15_prev_box_hi = 0.0, g_m15_prev_box_lo = 0.0;'''
    s = rep(s, old_state, new_state, "state globals")

    # 4. Calibration buffers (20 heads!)
    old_cal = '''//--- Causal Daily-Updated `side='left'` OOS Calibration Buffers (ALL 9 Heads!)
double g_p5_buf[],   g_p5_srt[],   g_p5_dp[];   int g_p5_yr   = -1;
double g_p6_buf[],   g_p6_srt[],   g_p6_dp[];   int g_p6_yr   = -1;
double g_p7c_buf[],  g_p7c_srt[],  g_p7c_dp[];  int g_p7c_yr  = -1;
double g_p7r_buf[],  g_p7r_srt[],  g_p7r_dp[];  int g_p7r_yr  = -1;
double g_p10_buf[],  g_p10_srt[],  g_p10_dp[];  int g_p10_yr  = -1;
double g_p11_buf[],  g_p11_srt[],  g_p11_dp[];  int g_p11_yr  = -1;
double g_p12c_buf[], g_p12c_srt[], g_p12c_dp[]; int g_p12c_yr = -1;
double g_p12r_buf[], g_p12r_srt[], g_p12r_dp[]; int g_p12r_yr = -1;
double g_p13_buf[],  g_p13_srt[],  g_p13_dp[];  int g_p13_yr  = -1;'''

    new_cal = '''//--- Causal Daily-Updated `side='left'` OOS Calibration Buffers (ALL 20 Heads!)
double g_p5_buf[],    g_p5_srt[],    g_p5_dp[];    int g_p5_yr    = -1;
double g_p6_buf[],    g_p6_srt[],    g_p6_dp[];    int g_p6_yr    = -1;
double g_p7c_buf[],   g_p7c_srt[],   g_p7c_dp[];   int g_p7c_yr   = -1;
double g_p7r_buf[],   g_p7r_srt[],   g_p7r_dp[];   int g_p7r_yr   = -1;
double g_p11_buf[],   g_p11_srt[],   g_p11_dp[];   int g_p11_yr   = -1;
double g_p12c_buf[],  g_p12c_srt[],  g_p12c_dp[];  int g_p12c_yr  = -1;
double g_p12r_buf[],  g_p12r_srt[],  g_p12r_dp[];  int g_p12r_yr  = -1;
double g_p13_buf[],   g_p13_srt[],   g_p13_dp[];   int g_p13_yr   = -1;
double g_v10_2_buf[], g_v10_2_srt[], g_v10_2_dp[]; int g_v10_2_yr = -1;
double g_v10_3_buf[], g_v10_3_srt[], g_v10_3_dp[]; int g_v10_3_yr = -1;
double g_v10_r_buf[], g_v10_r_srt[], g_v10_r_dp[]; int g_v10_r_yr = -1;
double g_v11_3_buf[], g_v11_3_srt[], g_v11_3_dp[]; int g_v11_3_yr = -1;
double g_v12_3_buf[], g_v12_3_srt[], g_v12_3_dp[]; int g_v12_3_yr = -1;
double g_v12_r_buf[], g_v12_r_srt[], g_v12_r_dp[]; int g_v12_r_yr = -1;
double g_v13_3_buf[], g_v13_3_srt[], g_v13_3_dp[]; int g_v13_3_yr = -1;
double g_v14_3_buf[], g_v14_3_srt[], g_v14_3_dp[]; int g_v14_3_yr = -1;
double g_v15_2_buf[], g_v15_2_srt[], g_v15_2_dp[]; int g_v15_2_yr = -1;
double g_v15_3_buf[], g_v15_3_srt[], g_v15_3_dp[]; int g_v15_3_yr = -1;
double g_v15_r_buf[], g_v15_r_srt[], g_v15_r_dp[]; int g_v15_r_yr = -1;
double g_v16_r_buf[], g_v16_r_srt[], g_v16_r_dp[]; int g_v16_r_yr = -1;'''
    s = rep(s, old_cal, new_cal, "calibration buffers")

    # 5. PassCHOP, ComputeConsScore, IsNewsSensitivePillar
    old_vg = '''bool PassVG28(const double close_px)
{
   if(!g_daily_valid || g_datr <= 0.0 || close_px <= 0.0) return false;
   double bps = (g_datr / close_px) * 10000.0;
   return (g_datr >= InpVgMinDatrUsd && bps >= InpVgMinDatrBps);
}'''
    new_vg = '''bool PassVG28(const double close_px)
{
   if(!g_daily_valid || g_datr <= 0.0 || close_px <= 0.0) return false;
   double bps = (g_datr / close_px) * 10000.0;
   return (g_datr >= InpVgMinDatrUsd && bps >= InpVgMinDatrBps);
}

bool PassCHOP(const int ny_mins)
{
   if(ny_mins < 540 || !MathIsValidNumber(g_morn_eff)) return true;
   return (g_morn_eff >= 0.25);
}

double ComputeConsScore(const double p2, const double p3, const double pr)
{
   double mu = (p2 + p3 + pr) / 3.0;
   double sd = MathSqrt(((p2 - mu) * (p2 - mu) + (p3 - mu) * (p3 - mu) + (pr - mu) * (pr - mu)) / 3.0);
   return MathMax(0.0, MathMin(1.0, mu - 0.50 * sd));
}'''
    s = rep(s, old_vg, new_vg, "PassCHOP & ComputeConsScore")

    old_ns = '''bool IsNewsSensitivePillar(const int idx)
{
   return (idx == PIL_P5 || idx == PIL_P7 || idx == PIL_P10 || idx == PIL_P12 || idx == PIL_P13);
}'''
    new_ns = '''bool IsNewsSensitivePillar(const int idx)
{
   return (idx == PIL_P5 || idx == PIL_P7 || idx == PIL_P12 || idx == PIL_P13 || idx >= PIL_V10);
}'''
    s = rep(s, old_ns, new_ns, "IsNewsSensitivePillar")

    # 6. LiveCrossSnap: add rates60, rates_br60, safehaven60 (exact match to features_v5.py!)
    old_snap = '''struct LiveCrossSnap
{
   bool   ok_core;
   double xag15, xag60, usd60, usd6_15;
   double aud60, gbp60, ejpy60, gjpy60, gsr60;
};

void ComputeLiveCrossSnapshot(const MqlRates &m1[], LiveCrossSnap &sn)
{
   sn.ok_core = false;
   sn.xag15 = g_nan; sn.xag60 = g_nan; sn.usd60 = g_nan; sn.usd6_15 = g_nan;
   sn.aud60 = g_nan; sn.gbp60 = g_nan; sn.ejpy60 = g_nan; sn.gjpy60 = g_nan; sn.gsr60 = g_nan;
   if(!g_cross_ready || !g_ca_daily_valid) return;

   datetime t0 = m1[0].time, t15 = m1[15].time, t60 = m1[60].time;
   double x0, x15, x60, e0, e15, e60, j0, j15, j60, c0, c15, c60, f0, f15, f60;
   bool ok0 = GetBackwardCloseM1(g_sym_xag, t0, x0) && GetBackwardCloseM1(g_sym_eur, t0, e0) &&
              GetBackwardCloseM1(g_sym_jpy, t0, j0) && GetBackwardCloseM1(g_sym_cad, t0, c0) &&
              GetBackwardCloseM1(g_sym_chf, t0, f0);
   if(!ok0) return;

   // 60m returns
   if(GetBackwardCloseM1(g_sym_xag, t60, x60) && GetBackwardCloseM1(g_sym_eur, t60, e60) &&
      GetBackwardCloseM1(g_sym_jpy, t60, j60) && GetBackwardCloseM1(g_sym_cad, t60, c60) &&
      GetBackwardCloseM1(g_sym_chf, t60, f60))
   {
      double rx60 = ((x0 / x60) - 1.0) / g_dvol_xag;
      double re60 = ((e0 / e60) - 1.0) / g_dvol_eur;
      double rj60 = ((j0 / j60) - 1.0) / g_dvol_jpy;
      double rc60 = ((c0 / c60) - 1.0) / g_dvol_cad;
      double rf60 = ((f0 / f60) - 1.0) / g_dvol_chf;
      sn.xag60 = rx60;
      sn.usd60 = -0.68 * re60 + 0.16 * rj60 + 0.11 * rc60 + 0.05 * rf60;
      sn.ok_core = true;
      if(g_dvol_ejpy > 1e-6 && e60 * j60 > 0.0) sn.ejpy60 = (((e0 * j0) / (e60 * j60)) - 1.0) / g_dvol_ejpy;
      if(g_dvol_gsr > 1e-6 && x0 > 0.0 && x60 > 0.0 && m1[60].close > 0.0)
         sn.gsr60 = (((m1[0].close / x0) / (m1[60].close / x60)) - 1.0) / g_dvol_gsr;
   }

   // Optional AUD & GBP 60m
   double a0 = 0.0, a15 = 0.0, a60 = 0.0, g0 = 0.0, g15 = 0.0, g60 = 0.0;
   bool has_a0 = g_aud_ready && g_dvol_aud > 1e-6 && GetBackwardCloseM1(g_sym_aud, t0, a0);
   bool has_g0 = g_gbp_ready && g_dvol_gbp > 1e-6 && GetBackwardCloseM1(g_sym_gbp, t0, g0);
   if(has_a0 && GetBackwardCloseM1(g_sym_aud, t60, a60) && a60 > 0.0) sn.aud60 = ((a0 / a60) - 1.0) / g_dvol_aud;
   if(has_g0 && GetBackwardCloseM1(g_sym_gbp, t60, g60) && g60 > 0.0)
   {
      sn.gbp60 = ((g0 / g60) - 1.0) / g_dvol_gbp;
      if(g_dvol_gjpy > 1e-6 && GetBackwardCloseM1(g_sym_jpy, t60, j60) && g60 * j60 > 0.0)
         sn.gjpy60 = (((g0 * j0) / (g60 * j60)) - 1.0) / g_dvol_gjpy;
   }'''

    new_snap = '''struct LiveCrossSnap
{
   bool   ok_core;
   double xag15, xag60, usd60, usd6_15;
   double aud60, gbp60, ejpy60, gjpy60, gsr60;
   double rates60, rates_br60, safehaven60;
};

void ComputeLiveCrossSnapshot(const MqlRates &m1[], LiveCrossSnap &sn)
{
   sn.ok_core = false;
   sn.xag15 = g_nan; sn.xag60 = g_nan; sn.usd60 = g_nan; sn.usd6_15 = g_nan;
   sn.aud60 = g_nan; sn.gbp60 = g_nan; sn.ejpy60 = g_nan; sn.gjpy60 = g_nan; sn.gsr60 = g_nan;
   sn.rates60 = g_nan; sn.rates_br60 = g_nan; sn.safehaven60 = g_nan;
   if(!g_cross_ready || !g_ca_daily_valid) return;

   datetime t0 = m1[0].time, t15 = m1[15].time, t60 = m1[60].time;
   double x0, x15, x60, e0, e15, e60, j0, j15, j60, c0, c15, c60, f0, f15, f60;
   bool ok0 = GetBackwardCloseM1(g_sym_xag, t0, x0) && GetBackwardCloseM1(g_sym_eur, t0, e0) &&
              GetBackwardCloseM1(g_sym_jpy, t0, j0) && GetBackwardCloseM1(g_sym_cad, t0, c0) &&
              GetBackwardCloseM1(g_sym_chf, t0, f0);
   if(!ok0) return;

   double re60 = g_nan, rj60 = g_nan, rc60 = g_nan, rf60 = g_nan;
   // 60m returns
   if(GetBackwardCloseM1(g_sym_xag, t60, x60) && GetBackwardCloseM1(g_sym_eur, t60, e60) &&
      GetBackwardCloseM1(g_sym_jpy, t60, j60) && GetBackwardCloseM1(g_sym_cad, t60, c60) &&
      GetBackwardCloseM1(g_sym_chf, t60, f60))
   {
      double rx60 = ((x0 / x60) - 1.0) / g_dvol_xag;
      re60 = ((e0 / e60) - 1.0) / g_dvol_eur;
      rj60 = ((j0 / j60) - 1.0) / g_dvol_jpy;
      rc60 = ((c0 / c60) - 1.0) / g_dvol_cad;
      rf60 = ((f0 / f60) - 1.0) / g_dvol_chf;
      sn.xag60 = rx60;
      sn.usd60 = -0.68 * re60 + 0.16 * rj60 + 0.11 * rc60 + 0.05 * rf60;
      sn.ok_core = true;
      if(g_dvol_ejpy > 1e-6 && e60 * j60 > 0.0) sn.ejpy60 = (((e0 * j0) / (e60 * j60)) - 1.0) / g_dvol_ejpy;
      if(g_dvol_gsr > 1e-6 && x0 > 0.0 && x60 > 0.0 && m1[60].close > 0.0)
         sn.gsr60 = (((m1[0].close / x0) / (m1[60].close / x60)) - 1.0) / g_dvol_gsr;
   }

   // Optional AUD & GBP 60m
   double a0 = 0.0, a15 = 0.0, a60 = 0.0, g0 = 0.0, g15 = 0.0, g60 = 0.0;
   bool has_a0 = g_aud_ready && g_dvol_aud > 1e-6 && GetBackwardCloseM1(g_sym_aud, t0, a0);
   bool has_g0 = g_gbp_ready && g_dvol_gbp > 1e-6 && GetBackwardCloseM1(g_sym_gbp, t0, g0);
   if(has_a0 && GetBackwardCloseM1(g_sym_aud, t60, a60) && a60 > 0.0) sn.aud60 = ((a0 / a60) - 1.0) / g_dvol_aud;
   if(has_g0 && GetBackwardCloseM1(g_sym_gbp, t60, g60) && g60 > 0.0)
   {
      sn.gbp60 = ((g0 / g60) - 1.0) / g_dvol_gbp;
      if(g_dvol_gjpy > 1e-6 && GetBackwardCloseM1(g_sym_jpy, t60, j60) && g60 * j60 > 0.0)
         sn.gjpy60 = (((g0 * j0) / (g60 * j60)) - 1.0) / g_dvol_gjpy;
   }

   // v5 Orthogonal 60m Macro Factors (Rates Shock + Breadth + Pure Safe-Haven!)
   if(sn.ok_core)
   {
      double fxv[6]; int fxc = 0;
      fxv[fxc++] = -re60; fxv[fxc++] = rj60; fxv[fxc++] = rc60; fxv[fxc++] = rf60;
      if(MathIsValidNumber(sn.gbp60)) fxv[fxc++] = -sn.gbp60;
      if(MathIsValidNumber(sn.aud60)) fxv[fxc++] = -sn.aud60;
      if(fxc >= 4)
      {
         double sv = 0.0, np = 0.0, nn = 0.0;
         for(int k = 0; k < fxc; k++) { sv += fxv[k]; if(fxv[k] > 0.03) np += 1.0; else if(fxv[k] < -0.03) nn += 1.0; }
         sn.rates60 = sv / (double)fxc;
         sn.rates_br60 = (np - nn) / (double)fxc;
      }
      double car60 = g_nan;
      if(MathIsValidNumber(sn.ejpy60) && MathIsValidNumber(sn.gjpy60)) car60 = 0.5 * (sn.ejpy60 + sn.gjpy60);
      else if(MathIsValidNumber(sn.ejpy60)) car60 = sn.ejpy60;
      else if(MathIsValidNumber(sn.gjpy60)) car60 = sn.gjpy60;
      double snum = -0.35 * rj60 - 0.20 * rf60, sden = 0.55;
      if(MathIsValidNumber(sn.aud60)) { snum += -0.20 * sn.aud60; sden += 0.20; }
      if(MathIsValidNumber(car60))    { snum += -0.25 * car60;    sden += 0.25; }
      if(sden >= 0.55) sn.safehaven60 = snum / sden;
   }'''
    s = rep(s, old_snap, new_snap, "LiveCrossSnap macro factors")

    # 7. Bootstrap 5d/10d/20d Turtle highs/lows in RefreshDailyIndicators
    old_d10b = '''      double s20 = 0.0, s5 = 0.0, h10 = -1e18, l10 = 1e18;
      for(int k = 0; k < nr; k++)
      {
         int id = cnt - nr + k;
         double r = d1[id].high - d1[id].low;
         g_ny_rng_ring[k] = r; g_d_hi_ring[k] = d1[id].high; g_d_lo_ring[k] = d1[id].low;
         tmp[k] = r; s20 += r;
         if(k >= nr - 5) s5 += r;
         if(k >= nr - 10) { if(d1[id].high > h10) h10 = d1[id].high; if(d1[id].low < l10) l10 = d1[id].low; }
      }
      g_ny_rng_cnt = nr; ArraySort(tmp);
      g_ny_med20_rng = (nr % 2 == 0) ? 0.5 * (tmp[nr/2 - 1] + tmp[nr/2]) : tmp[nr/2];
      if(s20 > 1e-9 && nr >= 20) g_atr_expand = (s5 / 5.0) / (s20 / 20.0);
      if(nr >= 10) { g_d10_h = h10; g_d10_l = l10; g_has_d10 = true; }'''

    new_d10b = '''      double s20 = 0.0, s5 = 0.0, h5 = -1e18, l5 = 1e18, h10 = -1e18, l10 = 1e18, h20 = -1e18, l20 = 1e18;
      for(int k = 0; k < nr; k++)
      {
         int id = cnt - nr + k;
         double r = d1[id].high - d1[id].low;
         g_ny_rng_ring[k] = r; g_d_hi_ring[k] = d1[id].high; g_d_lo_ring[k] = d1[id].low;
         tmp[k] = r; s20 += r;
         if(d1[id].high > h20) h20 = d1[id].high; if(d1[id].low < l20) l20 = d1[id].low;
         if(k >= nr - 5)  { s5 += r; if(d1[id].high > h5)  h5  = d1[id].high; if(d1[id].low < l5)  l5  = d1[id].low; }
         if(k >= nr - 10) {          if(d1[id].high > h10) h10 = d1[id].high; if(d1[id].low < l10) l10 = d1[id].low; }
      }
      g_ny_rng_cnt = nr; ArraySort(tmp);
      g_ny_med20_rng = (nr % 2 == 0) ? 0.5 * (tmp[nr/2 - 1] + tmp[nr/2]) : tmp[nr/2];
      if(s20 > 1e-9 && nr >= 20) g_atr_expand = (s5 / 5.0) / (s20 / 20.0);
      if(nr >= 5)  { g_d5_h  = h5;  g_d5_l  = l5;  g_has_d5  = true; }
      if(nr >= 10) { g_d10_h = h10; g_d10_l = l10; g_has_d10 = true; }
      if(nr >= 20) { g_d20_h = h20; g_d20_l = l20; g_has_d20 = true; }'''
    s = rep(s, old_d10b, new_d10b, "bootstrap 5d/10d/20d")

    # 8. BootstrapIndicators: add M15 squeeze/box rings + remove obsolete TSMOM M30 bootstrap
    old_boot_m15 = '''      g_m15_init = false; g_m15_rc = 0; g_m15_rg = 0.0; g_m15_rl = 0.0; g_m15_r2_init = false;
      for(int k = 0; k < n15; k++)
      {
         if(m15[k].time + 900 > t_cur) break;
         double mc = m15[k].close;
         if(!g_m15_init)'''

    new_boot_m15 = '''      g_m15_init = false; g_m15_rc = 0; g_m15_rg = 0.0; g_m15_rl = 0.0; g_m15_r2_init = false;
      g_m15_cnt = 0; g_m15_sqz_run = 0; g_m15_prev_sqz = 0;
      for(int k = 0; k < n15; k++)
      {
         if(m15[k].time + 900 > t_cur) break;
         double mc = m15[k].close, mh = m15[k].high, ml = m15[k].low;
         double tr15 = mh - ml;
         if(g_m15_cnt > 0) { tr15 = MathMax(tr15, MathMax(MathAbs(mh - g_m15_lc), MathAbs(ml - g_m15_lc))); g_m15_atr20 = g_m15_atr20 + (tr15 - g_m15_atr20) / 20.0; }
         else g_m15_atr20 = tr15;
         g_m15_c_ring[g_m15_cnt % 20] = mc; g_m15_h_ring[g_m15_cnt % 16] = mh; g_m15_l_ring[g_m15_cnt % 16] = ml;
         g_m15_cnt++;
         if(g_m15_cnt >= 20)
         {
            double sc = 0.0, vc = 0.0, bh = -1e18, bl = 1e18;
            for(int j = 0; j < 20; j++) sc += g_m15_c_ring[j];
            double mu = sc / 20.0;
            for(int j = 0; j < 20; j++) { double dv = g_m15_c_ring[j] - mu; vc += dv * dv; }
            g_m15_prev_sqz = g_m15_sqz_run;
            g_m15_sqz_run = (2.0 * MathSqrt(vc / 20.0) < 1.5 * g_m15_atr20) ? (g_m15_sqz_run + 1) : 0;
            for(int j = 0; j < 16; j++) { if(g_m15_h_ring[j] > bh) bh = g_m15_h_ring[j]; if(g_m15_l_ring[j] < bl) bl = g_m15_l_ring[j]; }
            g_m15_prev_box_hi = g_m15_box_hi; g_m15_prev_box_lo = g_m15_box_lo;
            g_m15_box_hi = bh; g_m15_box_lo = bl;
         }
         if(!g_m15_init)'''
    s = rep(s, old_boot_m15, new_boot_m15, "bootstrap M15 squeeze/box")

    old_boot_ts = '''   // Bootstrap TSMOM 60-day clock return rings from M30 history
   MqlRates m30[]; ArraySetAsSeries(m30, false);
   int n30 = CopyRates(_Symbol, PERIOD_M30, 1, 3200, m30);
   if(n30 > 100)
   {
      for(int k = 0; k < n30; k++)
      {
         if(m30[k].time + 1800 > t_cur) break;
         long u_ = 0; int ny_d = 0, ny_m = 0, ny_ms = 0, uhr = 0, pdw = 0, nyr = 0;
         ServerToNYClock(m30[k].time + 29 * 60, u_, ny_d, ny_m, ny_ms, uhr, pdw, nyr);
         for(int ci = 0; ci < 4; ci++)
         {
            if(ny_m == g_ts_mods[ci] && ny_d != g_ts_last_day[ci])
            {
               if(g_ts_has_prev[ci])
               {
                  g_ts_ret_ring[ci][g_ts_ret_cnt[ci] % 60] = m30[k].close - g_ts_prev_c[ci];
                  g_ts_ret_cnt[ci]++;
               }
               g_ts_prev_c[ci] = m30[k].close; g_ts_has_prev[ci] = true; g_ts_last_day[ci] = ny_d;
            }
         }
      }
   }'''
    new_boot_ts = '''   // Initialize H1 Keltner state from bootstrapped H1 EMA20 & ATR24
   if(g_h1_cnt >= 24 && g_h1_atr24 > 1e-9)
   {
      if(g_h1_last_c > g_h1_ema20 + 1.25 * g_h1_atr24) g_kelt_prev_st = 1;
      else if(g_h1_last_c < g_h1_ema20 - 1.25 * g_h1_atr24) g_kelt_prev_st = -1;
      else g_kelt_prev_st = 0;
   }'''
    s = rep(s, old_boot_ts, new_boot_ts, "replace TSMOM bootstrap")

    # 9. EnsureCalibrationLoaded (ALL 20 heads!)
    old_ens = '''void EnsureCalibrationLoaded(const int ny_year)
{
   // Reload year-matched strictly-OOS inner-validation buffer whenever ny_year rolls -> ZERO Huber drift!
   if(g_p5_yr   != ny_year) { LoadInitBuf_P5(ny_year,   g_p5_buf);   ArrayCopy(g_p5_srt,   g_p5_buf);   ArraySort(g_p5_srt);   ArrayResize(g_p5_dp,   0); g_p5_yr   = ny_year; }
   if(g_p6_yr   != ny_year) { LoadInitBuf_P6(ny_year,   g_p6_buf);   ArrayCopy(g_p6_srt,   g_p6_buf);   ArraySort(g_p6_srt);   ArrayResize(g_p6_dp,   0); g_p6_yr   = ny_year; }
   if(g_p7c_yr  != ny_year) { LoadInitBuf_P7C(ny_year,  g_p7c_buf);  ArrayCopy(g_p7c_srt,  g_p7c_buf);  ArraySort(g_p7c_srt);  ArrayResize(g_p7c_dp,  0); g_p7c_yr  = ny_year; }
   if(g_p7r_yr  != ny_year) { LoadInitBuf_P7R(ny_year,  g_p7r_buf);  ArrayCopy(g_p7r_srt,  g_p7r_buf);  ArraySort(g_p7r_srt);  ArrayResize(g_p7r_dp,  0); g_p7r_yr  = ny_year; }
   if(g_p10_yr  != ny_year) { LoadInitBuf_P10(ny_year,  g_p10_buf);  ArrayCopy(g_p10_srt,  g_p10_buf);  ArraySort(g_p10_srt);  ArrayResize(g_p10_dp,  0); g_p10_yr  = ny_year; }
   if(g_p11_yr  != ny_year) { LoadInitBuf_P11(ny_year,  g_p11_buf);  ArrayCopy(g_p11_srt,  g_p11_buf);  ArraySort(g_p11_srt);  ArrayResize(g_p11_dp,  0); g_p11_yr  = ny_year; }
   if(g_p12c_yr != ny_year) { LoadInitBuf_P12C(ny_year, g_p12c_buf); ArrayCopy(g_p12c_srt, g_p12c_buf); ArraySort(g_p12c_srt); ArrayResize(g_p12c_dp, 0); g_p12c_yr = ny_year; }
   if(g_p12r_yr != ny_year) { LoadInitBuf_P12R(ny_year, g_p12r_buf); ArrayCopy(g_p12r_srt, g_p12r_buf); ArraySort(g_p12r_srt); ArrayResize(g_p12r_dp, 0); g_p12r_yr = ny_year; }
   if(g_p13_yr  != ny_year) { LoadInitBuf_P13(ny_year,  g_p13_buf);  ArrayCopy(g_p13_srt,  g_p13_buf);  ArraySort(g_p13_srt);  ArrayResize(g_p13_dp,  0); g_p13_yr  = ny_year; }
}'''

    new_ens = '''void EnsureCalibrationLoaded(const int ny_year)
{
   if(g_p5_yr    != ny_year) { LoadInitBuf_P5(ny_year,    g_p5_buf);    ArrayCopy(g_p5_srt,    g_p5_buf);    ArraySort(g_p5_srt);    ArrayResize(g_p5_dp,    0); g_p5_yr    = ny_year; }
   if(g_p6_yr    != ny_year) { LoadInitBuf_P6(ny_year,    g_p6_buf);    ArrayCopy(g_p6_srt,    g_p6_buf);    ArraySort(g_p6_srt);    ArrayResize(g_p6_dp,    0); g_p6_yr    = ny_year; }
   if(g_p7c_yr   != ny_year) { LoadInitBuf_P7C(ny_year,   g_p7c_buf);   ArrayCopy(g_p7c_srt,   g_p7c_buf);   ArraySort(g_p7c_srt);   ArrayResize(g_p7c_dp,   0); g_p7c_yr   = ny_year; }
   if(g_p7r_yr   != ny_year) { LoadInitBuf_P7R(ny_year,   g_p7r_buf);   ArrayCopy(g_p7r_srt,   g_p7r_buf);   ArraySort(g_p7r_srt);   ArrayResize(g_p7r_dp,   0); g_p7r_yr   = ny_year; }
   if(g_p11_yr   != ny_year) { LoadInitBuf_P11(ny_year,   g_p11_buf);   ArrayCopy(g_p11_srt,   g_p11_buf);   ArraySort(g_p11_srt);   ArrayResize(g_p11_dp,   0); g_p11_yr   = ny_year; }
   if(g_p12c_yr  != ny_year) { LoadInitBuf_P12C(ny_year,  g_p12c_buf);  ArrayCopy(g_p12c_srt,  g_p12c_buf);  ArraySort(g_p12c_srt);  ArrayResize(g_p12c_dp,  0); g_p12c_yr  = ny_year; }
   if(g_p12r_yr  != ny_year) { LoadInitBuf_P12R(ny_year,  g_p12r_buf);  ArrayCopy(g_p12r_srt,  g_p12r_buf);  ArraySort(g_p12r_srt);  ArrayResize(g_p12r_dp,  0); g_p12r_yr  = ny_year; }
   if(g_p13_yr   != ny_year) { LoadInitBuf_P13(ny_year,   g_p13_buf);   ArrayCopy(g_p13_srt,   g_p13_buf);   ArraySort(g_p13_srt);   ArrayResize(g_p13_dp,   0); g_p13_yr   = ny_year; }
   if(g_v10_2_yr != ny_year) { LoadInitBuf_V10_2(ny_year, g_v10_2_buf); ArrayCopy(g_v10_2_srt, g_v10_2_buf); ArraySort(g_v10_2_srt); ArrayResize(g_v10_2_dp, 0); g_v10_2_yr = ny_year; }
   if(g_v10_3_yr != ny_year) { LoadInitBuf_V10_3(ny_year, g_v10_3_buf); ArrayCopy(g_v10_3_srt, g_v10_3_buf); ArraySort(g_v10_3_srt); ArrayResize(g_v10_3_dp, 0); g_v10_3_yr = ny_year; }
   if(g_v10_r_yr != ny_year) { LoadInitBuf_V10_R(ny_year, g_v10_r_buf); ArrayCopy(g_v10_r_srt, g_v10_r_buf); ArraySort(g_v10_r_srt); ArrayResize(g_v10_r_dp, 0); g_v10_r_yr = ny_year; }
   if(g_v11_3_yr != ny_year) { LoadInitBuf_V11_3(ny_year, g_v11_3_buf); ArrayCopy(g_v11_3_srt, g_v11_3_buf); ArraySort(g_v11_3_srt); ArrayResize(g_v11_3_dp, 0); g_v11_3_yr = ny_year; }
   if(g_v12_3_yr != ny_year) { LoadInitBuf_V12_3(ny_year, g_v12_3_buf); ArrayCopy(g_v12_3_srt, g_v12_3_buf); ArraySort(g_v12_3_srt); ArrayResize(g_v12_3_dp, 0); g_v12_3_yr = ny_year; }
   if(g_v12_r_yr != ny_year) { LoadInitBuf_V12_R(ny_year, g_v12_r_buf); ArrayCopy(g_v12_r_srt, g_v12_r_buf); ArraySort(g_v12_r_srt); ArrayResize(g_v12_r_dp, 0); g_v12_r_yr = ny_year; }
   if(g_v13_3_yr != ny_year) { LoadInitBuf_V13_3(ny_year, g_v13_3_buf); ArrayCopy(g_v13_3_srt, g_v13_3_buf); ArraySort(g_v13_3_srt); ArrayResize(g_v13_3_dp, 0); g_v13_3_yr = ny_year; }
   if(g_v14_3_yr != ny_year) { LoadInitBuf_V14_3(ny_year, g_v14_3_buf); ArrayCopy(g_v14_3_srt, g_v14_3_buf); ArraySort(g_v14_3_srt); ArrayResize(g_v14_3_dp, 0); g_v14_3_yr = ny_year; }
   if(g_v15_2_yr != ny_year) { LoadInitBuf_V15_2(ny_year, g_v15_2_buf); ArrayCopy(g_v15_2_srt, g_v15_2_buf); ArraySort(g_v15_2_srt); ArrayResize(g_v15_2_dp, 0); g_v15_2_yr = ny_year; }
   if(g_v15_3_yr != ny_year) { LoadInitBuf_V15_3(ny_year, g_v15_3_buf); ArrayCopy(g_v15_3_srt, g_v15_3_buf); ArraySort(g_v15_3_srt); ArrayResize(g_v15_3_dp, 0); g_v15_3_yr = ny_year; }
   if(g_v15_r_yr != ny_year) { LoadInitBuf_V15_R(ny_year, g_v15_r_buf); ArrayCopy(g_v15_r_srt, g_v15_r_buf); ArraySort(g_v15_r_srt); ArrayResize(g_v15_r_dp, 0); g_v15_r_yr = ny_year; }
   if(g_v16_r_yr != ny_year) { LoadInitBuf_V16_R(ny_year, g_v16_r_buf); ArrayCopy(g_v16_r_srt, g_v16_r_buf); ArraySort(g_v16_r_srt); ArrayResize(g_v16_r_dp, 0); g_v16_r_yr = ny_year; }
}'''
    s = rep(s, old_ens, new_ens, "EnsureCalibrationLoaded")

    # 10. UpdateIncrementalState: add out_h1_ended + Down/Up Vol + 5d/10d/20d + Morning VWAP/Eff + M5 OHLC + M15 Squeeze/Box + 20 buffers roll
    old_uis_sig = '''void UpdateIncrementalState(const MqlRates &b1, const long utc_s, const int ny_day,
                            const int ny_mod, const int ny_mins, const int py_dow, const int ny_year,
                            bool &out_m5_ended, bool &out_m15_ended)
{
   out_m5_ended = false; out_m15_ended = false;
   double o = b1.open, h = b1.high, l = b1.low, c = b1.close;

   double tr_m1 = h - l;
   if(g_m1_atr_cnt > 0)
   {
      tr_m1 = MathMax(tr_m1, MathMax(MathAbs(h - g_m1_prev_c), MathAbs(l - g_m1_prev_c)));
      g_m1_atr14 = g_m1_atr14 + (tr_m1 - g_m1_atr14) / 14.0;
   }
   else g_m1_atr14 = tr_m1;
   g_m1_prev_c = c; g_m1_atr_cnt++;'''

    new_uis_sig = '''void UpdateIncrementalState(const MqlRates &b1, const long utc_s, const int ny_day,
                            const int ny_mod, const int ny_mins, const int py_dow, const int ny_year,
                            bool &out_m5_ended, bool &out_m15_ended, bool &out_h1_ended)
{
   out_m5_ended = false; out_m15_ended = false; out_h1_ended = false;
   double o = b1.open, h = b1.high, l = b1.low, c = b1.close;

   // Asymmetric Downside vs Upside Realized Vol (EMA 60 — exact match to features_v5.py!)
   if(g_m1_atr_cnt > 0 && g_m1_prev_c > 0.0 && g_prev_m1_utc > 0 && (utc_s - g_prev_m1_utc) <= 600)
   {
      double r1 = (c - g_m1_prev_c) / g_m1_prev_c;
      double r2 = r1 * r1;
      double av = 2.0 / 61.0;
      if(!g_var_init)
      {
         g_down_var = (r1 < 0.0) ? r2 : 1e-10;
         g_up_var   = (r1 > 0.0) ? r2 : 1e-10;
         g_var_init = true;
      }
      else
      {
         if(r1 < 0.0)      { g_down_var = av * r2 + (1.0 - av) * g_down_var; g_up_var = (1.0 - av) * g_up_var; }
         else if(r1 > 0.0) { g_up_var   = av * r2 + (1.0 - av) * g_up_var;   g_down_var = (1.0 - av) * g_down_var; }
      }
      double rat = MathSqrt((g_down_var + 1e-12) / (g_up_var + 1e-12));
      g_down_up_vol = MathMax(0.25, MathMin(4.0, rat));
   }
   g_prev_m1_utc = utc_s;

   double tr_m1 = h - l;
   if(g_m1_atr_cnt > 0)
   {
      tr_m1 = MathMax(tr_m1, MathMax(MathAbs(h - g_m1_prev_c), MathAbs(l - g_m1_prev_c)));
      g_m1_atr14 = g_m1_atr14 + (tr_m1 - g_m1_atr14) / 14.0;
   }
   else g_m1_atr14 = tr_m1;
   g_m1_prev_c = c; g_m1_atr_cnt++;'''
    s = rep(s, old_uis_sig, new_uis_sig, "UpdateIncrementalState header + down_up_vol")

    # 11. NY Day Roll: 5d/10d/20d + 20 buffers + reset v5 daily flags & morning counters
    old_ny_roll = '''         int kr = MathMin(20, g_ny_rng_cnt);
         if(kr >= 10)
         {
            double tmp[]; ArrayResize(tmp, kr);
            double s20 = 0.0, s5 = 0.0, h10 = -1e18, l10 = 1e18;
            for(int k = 0; k < kr; k++) { tmp[k] = g_ny_rng_ring[k]; s20 += g_ny_rng_ring[k]; }
            ArraySort(tmp);
            g_ny_med20_rng = (kr % 2 == 0) ? 0.5 * (tmp[kr/2 - 1] + tmp[kr/2]) : tmp[kr/2];
            if(kr >= 20 && s20 > 1e-9)
            {
               for(int k = 1; k <= 5; k++) s5 += g_ny_rng_ring[(g_ny_rng_cnt - k) % 20];
               g_atr_expand = (s5 / 5.0) / (s20 / 20.0);
            }
            for(int k = 1; k <= 10; k++)
            {
               int idx10 = (g_ny_rng_cnt - k) % 20;
               if(g_d_hi_ring[idx10] > h10) h10 = g_d_hi_ring[idx10];
               if(g_d_lo_ring[idx10] < l10) l10 = g_d_lo_ring[idx10];
            }
            g_d10_h = h10; g_d10_l = l10; g_has_d10 = true;
         }

         if(g_sp_day_cnt > 0)
         {
            g_sp_20d_ring[g_sp_20d_cnt % 20] = g_sp_day_sum / (double)g_sp_day_cnt; g_sp_20d_cnt++;
            int ks = MathMin(20, g_sp_20d_cnt); double ss = 0.0;
            for(int k = 0; k < ks; k++) ss += g_sp_20d_ring[k];
            g_sp_20d_mean = MathMax(ss / (double)ks, 10.0);
         }
         g_sp_day_sum = 0.0; g_sp_day_cnt = 0;

         // Roll ALL 9 strictly causal daily OOS calibration buffers!
         RollCalibrationDay(g_p5_buf,   g_p5_srt,   g_p5_dp,   800);
         RollCalibrationDay(g_p6_buf,   g_p6_srt,   g_p6_dp,   800);
         RollCalibrationDay(g_p7c_buf,  g_p7c_srt,  g_p7c_dp,  800);
         RollCalibrationDay(g_p7r_buf,  g_p7r_srt,  g_p7r_dp,  800);
         RollCalibrationDay(g_p10_buf,  g_p10_srt,  g_p10_dp,  800);
         RollCalibrationDay(g_p11_buf,  g_p11_srt,  g_p11_dp,  800);
         RollCalibrationDay(g_p12c_buf, g_p12c_srt, g_p12c_dp, 800);
         RollCalibrationDay(g_p12r_buf, g_p12r_srt, g_p12r_dp, 800);
         RollCalibrationDay(g_p13_buf,  g_p13_srt,  g_p13_dp,  800);
      }

      // Detect new trading week (weekend gap > 30h or weekday wrapped)
      if(g_wk_has && ((g_last_ny_utc > 0 && (utc_s - g_last_ny_utc) > 30 * 3600) || (py_dow < g_last_ny_dow)))
      {
         g_pwh = g_wk_h; g_pwl = g_wk_l; g_has_pw = true;
         g_wk_h = -1e18; g_wk_l = 1e18; g_wk_has = false;
      }

      EnsureCalibrationLoaded(ny_year);

      g_ny_day_key = ny_day;
      g_ny_d_o = o; g_ny_d_h = h; g_ny_d_l = l; g_ny_d_c = c;
      g_ny_vw_pv = 0.0; g_ny_vw_v = 0.0;
      g_ash = -1e18; g_asl = 1e18; g_as_has = false;
      g_asia_has_c = false; g_asia_ret = 0.0;
      g_sge_hi = -1e18; g_sge_lo = 1e18; g_sge_has = false; g_sge_u_done = false; g_sge_d_done = false;
      g_r50_cnt = 0; g_p8_fixpm_done = false; g_p9_u_done = false; g_p9_d_done = false;
      g_swarm_prev_score = 0;
      for(int k = 0; k < 8; k++) g_p7_used[k] = false;'''

    new_ny_roll = '''         int kr = MathMin(20, g_ny_rng_cnt);
         if(kr >= 5)
         {
            double h5 = -1e18, l5 = 1e18;
            for(int k = 1; k <= 5; k++) { int idx5 = (g_ny_rng_cnt - k) % 20; if(g_d_hi_ring[idx5] > h5) h5 = g_d_hi_ring[idx5]; if(g_d_lo_ring[idx5] < l5) l5 = g_d_lo_ring[idx5]; }
            g_d5_h = h5; g_d5_l = l5; g_has_d5 = true;
         }
         if(kr >= 10)
         {
            double tmp[]; ArrayResize(tmp, kr);
            double s20 = 0.0, s5 = 0.0, h10 = -1e18, l10 = 1e18, h20 = -1e18, l20 = 1e18;
            for(int k = 0; k < kr; k++)
            {
               tmp[k] = g_ny_rng_ring[k]; s20 += g_ny_rng_ring[k];
               if(g_d_hi_ring[k] > h20) h20 = g_d_hi_ring[k];
               if(g_d_lo_ring[k] < l20) l20 = g_d_lo_ring[k];
            }
            ArraySort(tmp);
            g_ny_med20_rng = (kr % 2 == 0) ? 0.5 * (tmp[kr/2 - 1] + tmp[kr/2]) : tmp[kr/2];
            if(kr >= 20 && s20 > 1e-9)
            {
               for(int k = 1; k <= 5; k++) s5 += g_ny_rng_ring[(g_ny_rng_cnt - k) % 20];
               g_atr_expand = (s5 / 5.0) / (s20 / 20.0);
               g_d20_h = h20; g_d20_l = l20; g_has_d20 = true;
            }
            for(int k = 1; k <= 10; k++)
            {
               int idx10 = (g_ny_rng_cnt - k) % 20;
               if(g_d_hi_ring[idx10] > h10) h10 = g_d_hi_ring[idx10];
               if(g_d_lo_ring[idx10] < l10) l10 = g_d_lo_ring[idx10];
            }
            g_d10_h = h10; g_d10_l = l10; g_has_d10 = true;
         }

         if(g_sp_day_cnt > 0)
         {
            g_sp_20d_ring[g_sp_20d_cnt % 20] = g_sp_day_sum / (double)g_sp_day_cnt; g_sp_20d_cnt++;
            int ks = MathMin(20, g_sp_20d_cnt); double ss = 0.0;
            for(int k = 0; k < ks; k++) ss += g_sp_20d_ring[k];
            g_sp_20d_mean = MathMax(ss / (double)ks, 10.0);
         }
         g_sp_day_sum = 0.0; g_sp_day_cnt = 0;

         // Roll ALL 20 strictly causal daily OOS calibration buffers!
         RollCalibrationDay(g_p5_buf,    g_p5_srt,    g_p5_dp,    800);
         RollCalibrationDay(g_p6_buf,    g_p6_srt,    g_p6_dp,    800);
         RollCalibrationDay(g_p7c_buf,   g_p7c_srt,   g_p7c_dp,   800);
         RollCalibrationDay(g_p7r_buf,   g_p7r_srt,   g_p7r_dp,   800);
         RollCalibrationDay(g_p11_buf,   g_p11_srt,   g_p11_dp,   800);
         RollCalibrationDay(g_p12c_buf,  g_p12c_srt,  g_p12c_dp,  800);
         RollCalibrationDay(g_p12r_buf,  g_p12r_srt,  g_p12r_dp,  800);
         RollCalibrationDay(g_p13_buf,   g_p13_srt,   g_p13_dp,   800);
         RollCalibrationDay(g_v10_2_buf, g_v10_2_srt, g_v10_2_dp, 800);
         RollCalibrationDay(g_v10_3_buf, g_v10_3_srt, g_v10_3_dp, 800);
         RollCalibrationDay(g_v10_r_buf, g_v10_r_srt, g_v10_r_dp, 800);
         RollCalibrationDay(g_v11_3_buf, g_v11_3_srt, g_v11_3_dp, 800);
         RollCalibrationDay(g_v12_3_buf, g_v12_3_srt, g_v12_3_dp, 800);
         RollCalibrationDay(g_v12_r_buf, g_v12_r_srt, g_v12_r_dp, 800);
         RollCalibrationDay(g_v13_3_buf, g_v13_3_srt, g_v13_3_dp, 800);
         RollCalibrationDay(g_v14_3_buf, g_v14_3_srt, g_v14_3_dp, 800);
         RollCalibrationDay(g_v15_2_buf, g_v15_2_srt, g_v15_2_dp, 800);
         RollCalibrationDay(g_v15_3_buf, g_v15_3_srt, g_v15_3_dp, 800);
         RollCalibrationDay(g_v15_r_buf, g_v15_r_srt, g_v15_r_dp, 800);
         RollCalibrationDay(g_v16_r_buf, g_v16_r_srt, g_v16_r_dp, 800);
      }

      if(g_wk_has && ((g_last_ny_utc > 0 && (utc_s - g_last_ny_utc) > 30 * 3600) || (py_dow < g_last_ny_dow)))
      {
         g_pwh = g_wk_h; g_pwl = g_wk_l; g_has_pw = true;
         g_wk_h = -1e18; g_wk_l = 1e18; g_wk_has = false;
      }

      EnsureCalibrationLoaded(ny_year);

      g_ny_day_key = ny_day;
      g_ny_d_o = o; g_ny_d_h = h; g_ny_d_l = l; g_ny_d_c = c;
      g_ny_vw_pv = 0.0; g_ny_vw_v = 0.0;
      g_ash = -1e18; g_asl = 1e18; g_as_has = false;
      g_asia_has_c = false; g_asia_ret = 0.0;
      g_sge_hi = -1e18; g_sge_lo = 1e18; g_sge_has = false; g_sge_u_done = false; g_sge_d_done = false;
      g_r50_cnt = 0; g_r100_cnt = 0;
      g_p9_u_done = false; g_p9_d_done = false;
      g_v11_u_done = false; g_v11_d_done = false;
      g_v16_u_done = false; g_v16_d_done = false;
      g_v17_u_done = false; g_v17_d_done = false;
      g_morn_bars = 0; g_morn_above = 0; g_morn_has_start = false; g_morn_vwap_frac = g_nan; g_morn_eff = g_nan;
      g_swarm_prev_score = 0;
      for(int k = 0; k < 8; k++) g_p7_used[k] = false;'''
    s = rep(s, old_ny_roll, new_ny_roll, "NY day roll")

    # 12. Morning VWAP/Eff + M5 OHLC + H1 ended + M15 Squeeze/Box inside UpdateIncrementalState
    old_vw = '''   double tp = (h + l + c) / 3.0;
   double tv = (b1.tick_volume > 0) ? (double)b1.tick_volume : 1.0;
   g_ny_vw_pv += tp * tv; g_ny_vw_v += tv;

   // Completed M5 (RSI14 for P12_DipH4!)
   long bm5 = utc_s / 300;
   if(g_m5_has && bm5 != g_m5_bucket)
   {
      double mc = g_m5_c;
      if(!g_m5_init) { g_m5_lc = mc; g_m5_init = true; }
      else
      {
         double dc = mc - g_m5_lc, gv = (dc > 0.0) ? dc : 0.0, lv = (dc < 0.0) ? -dc : 0.0;
         if(g_m5_rc < 14) { g_m5_rg += gv; g_m5_rl += lv; g_m5_rc++; if(g_m5_rc == 14) { g_m5_rg /= 14.0; g_m5_rl /= 14.0; } }
         else { g_m5_rg = (g_m5_rg * 13.0 + gv) / 14.0; g_m5_rl = (g_m5_rl * 13.0 + lv) / 14.0; }
         if(g_m5_rc >= 14) g_m5_rsi14 = (g_m5_rl <= 1e-12) ? 100.0 : (100.0 - 100.0 / (1.0 + g_m5_rg / g_m5_rl));
         g_m5_lc = mc;
      }
      g_m5_has = false;
   }
   g_m5_bucket = bm5; g_m5_c = c; g_m5_has = true;
   if(((utc_s / 60) % 5) == 4)
   {
      double mc = g_m5_c;
      if(!g_m5_init) { g_m5_lc = mc; g_m5_init = true; }
      else
      {
         double dc = mc - g_m5_lc, gv = (dc > 0.0) ? dc : 0.0, lv = (dc < 0.0) ? -dc : 0.0;
         if(g_m5_rc < 14) { g_m5_rg += gv; g_m5_rl += lv; g_m5_rc++; if(g_m5_rc == 14) { g_m5_rg /= 14.0; g_m5_rl /= 14.0; } }
         else { g_m5_rg = (g_m5_rg * 13.0 + gv) / 14.0; g_m5_rl = (g_m5_rl * 13.0 + lv) / 14.0; }
         if(g_m5_rc >= 14) g_m5_rsi14 = (g_m5_rl <= 1e-12) ? 100.0 : (100.0 - 100.0 / (1.0 + g_m5_rg / g_m5_rl));
         g_m5_lc = mc;
      }
      g_m5_has = false; out_m5_ended = true;
   }'''

    new_vw = '''   double tp = (h + l + c) / 3.0;
   double tv = (b1.tick_volume > 0) ? (double)b1.tick_volume : 1.0;
   g_ny_vw_pv += tp * tv; g_ny_vw_v += tv;

   // Morning VWAP Persistence & Range Efficiency (ny_mins >= 480 — exact match to features_v5.py!)
   if(ny_mins >= 480)
   {
      if(!g_morn_has_start) { g_morn_start_c = c; g_morn_has_start = true; }
      g_morn_bars++;
      double vw_cur = (g_ny_vw_v > 0.0) ? (g_ny_vw_pv / g_ny_vw_v) : c;
      if(c > vw_cur) g_morn_above++;
      if(g_morn_bars >= 30)
      {
         g_morn_vwap_frac = (double)g_morn_above / (double)g_morn_bars;
         if(g_ny_d_h > g_ny_d_l + 1e-9) g_morn_eff = MathAbs(c - g_morn_start_c) / (g_ny_d_h - g_ny_d_l);
      }
   }

   // Completed M5 (OHLC for P15_VWAPRec + RSI14 for P12_DipH4!)
   long bm5 = utc_s / 300;
   if(g_m5_has && bm5 != g_m5_bucket)
   {
      double mc = g_m5_c;
      if(!g_m5_init) { g_m5_lc = mc; g_m5_init = true; }
      else
      {
         double dc = mc - g_m5_lc, gv = (dc > 0.0) ? dc : 0.0, lv = (dc < 0.0) ? -dc : 0.0;
         if(g_m5_rc < 14) { g_m5_rg += gv; g_m5_rl += lv; g_m5_rc++; if(g_m5_rc == 14) { g_m5_rg /= 14.0; g_m5_rl /= 14.0; } }
         else { g_m5_rg = (g_m5_rg * 13.0 + gv) / 14.0; g_m5_rl = (g_m5_rl * 13.0 + lv) / 14.0; }
         if(g_m5_rc >= 14) g_m5_rsi14 = (g_m5_rl <= 1e-12) ? 100.0 : (100.0 - 100.0 / (1.0 + g_m5_rg / g_m5_rl));
         g_m5_lc = mc;
      }
      g_m5_has = false;
   }
   if(!g_m5_has) { g_m5_bucket = bm5; g_m5_o = o; g_m5_h = h; g_m5_l = l; g_m5_c = c; g_m5_has = true; }
   else { if(h > g_m5_h) g_m5_h = h; if(l < g_m5_l) g_m5_l = l; g_m5_c = c; }
   if(((utc_s / 60) % 5) == 4)
   {
      g_m5_co = g_m5_o; g_m5_ch = g_m5_h; g_m5_cl = g_m5_l; g_m5_cc = g_m5_c;
      double mc = g_m5_c;
      if(!g_m5_init) { g_m5_lc = mc; g_m5_init = true; }
      else
      {
         double dc = mc - g_m5_lc, gv = (dc > 0.0) ? dc : 0.0, lv = (dc < 0.0) ? -dc : 0.0;
         if(g_m5_rc < 14) { g_m5_rg += gv; g_m5_rl += lv; g_m5_rc++; if(g_m5_rc == 14) { g_m5_rg /= 14.0; g_m5_rl /= 14.0; } }
         else { g_m5_rg = (g_m5_rg * 13.0 + gv) / 14.0; g_m5_rl = (g_m5_rl * 13.0 + lv) / 14.0; }
         if(g_m5_rc >= 14) g_m5_rsi14 = (g_m5_rl <= 1e-12) ? 100.0 : (100.0 - 100.0 / (1.0 + g_m5_rg / g_m5_rl));
         g_m5_lc = mc;
      }
      g_m5_has = false; out_m5_ended = true;
   }'''
    s = rep(s, old_vw, new_vw, "Morning VWAP/Eff + M5 OHLC")

    # Set out_h1_ended = true on H1 close
    old_h1end = '''      if(g_h1_cnt >= 24) { g_h1_abase = g_h1_abase_init ? (g_h1_abase + (g_h1_atr24 - g_h1_abase) / 240.0) : g_h1_atr24; g_h1_abase_init = true; }
      g_h1_last_c = g_h1_c; g_h1_cnt++; g_h1_has = false;
   }

   // Completed H4'''
    new_h1end = '''      if(g_h1_cnt >= 24) { g_h1_abase = g_h1_abase_init ? (g_h1_abase + (g_h1_atr24 - g_h1_abase) / 240.0) : g_h1_atr24; g_h1_abase_init = true; }
      g_h1_last_c = g_h1_c; g_h1_cnt++; g_h1_has = false; out_h1_ended = true;
   }

   // Completed H4'''
    s = rep(s, old_h1end, new_h1end, "H1 ended flag")

    # Update M15 block inside UpdateIncrementalState to also maintain exact Squeeze + 16-bar Box!
    old_m15_blk = '''   // Completed M15 (EMA20/50, MACD 12/26/9, RSI14, RSI2!)
   long bm15 = utc_s / 900;
   if(g_m15_has && bm15 != g_m15_bucket)
   {
      double mc = g_m15_c;
      if(!g_m15_init) { g_m15_e20 = mc; g_m15_e50 = mc; g_m15_e12 = mc; g_m15_e26 = mc; g_m15_sig9 = 0.0; g_m15_mh = 0.0; g_m15_mhp = 0.0; g_m15_lc = mc; g_m15_init = true; }
      else
      {
         g_m15_e20 = (2.0 / 21.0) * mc + (19.0 / 21.0) * g_m15_e20; g_m15_e50 = (2.0 / 51.0) * mc + (49.0 / 51.0) * g_m15_e50;
         g_m15_e12 = (2.0 / 13.0) * mc + (11.0 / 13.0) * g_m15_e12; g_m15_e26 = (2.0 / 27.0) * mc + (25.0 / 27.0) * g_m15_e26;
         double macd = g_m15_e12 - g_m15_e26; g_m15_sig9 = (2.0 / 10.0) * macd + (8.0 / 10.0) * g_m15_sig9;
         g_m15_mhp = g_m15_mh; g_m15_mh = macd - g_m15_sig9;
         double dc = mc - g_m15_lc, gv = (dc > 0.0) ? dc : 0.0, lv = (dc < 0.0) ? -dc : 0.0;
         if(g_m15_rc < 14) { g_m15_rg += gv; g_m15_rl += lv; g_m15_rc++; if(g_m15_rc == 14) { g_m15_rg /= 14.0; g_m15_rl /= 14.0; } }
         else { g_m15_rg = (g_m15_rg * 13.0 + gv) / 14.0; g_m15_rl = (g_m15_rl * 13.0 + lv) / 14.0; }
         if(g_m15_rc >= 14) g_m15_rsi = (g_m15_rl <= 1e-12) ? 100.0 : (100.0 - 100.0 / (1.0 + g_m15_rg / g_m15_rl));
         if(!g_m15_r2_init) { g_m15_r2g = gv; g_m15_r2l = lv; g_m15_r2_init = true; }
         else { g_m15_r2g = 0.5 * g_m15_r2g + 0.5 * gv; g_m15_r2l = 0.5 * g_m15_r2l + 0.5 * lv; }
         g_m15_rsi2 = (g_m15_r2l <= 1e-12) ? 100.0 : (100.0 - 100.0 / (1.0 + g_m15_r2g / g_m15_r2l));
         g_m15_lc = mc;
      }
      g_m15_has = false;
   }
   g_m15_bucket = bm15; g_m15_c = c; g_m15_has = true;
   if(((utc_s / 60) % 15) == 14)
   {
      double mc = g_m15_c;
      if(!g_m15_init) { g_m15_e20 = mc; g_m15_e50 = mc; g_m15_e12 = mc; g_m15_e26 = mc; g_m15_sig9 = 0.0; g_m15_mh = 0.0; g_m15_mhp = 0.0; g_m15_lc = mc; g_m15_init = true; }
      else
      {
         g_m15_e20 = (2.0 / 21.0) * mc + (19.0 / 21.0) * g_m15_e20; g_m15_e50 = (2.0 / 51.0) * mc + (49.0 / 51.0) * g_m15_e50;
         g_m15_e12 = (2.0 / 13.0) * mc + (11.0 / 13.0) * g_m15_e12; g_m15_e26 = (2.0 / 27.0) * mc + (25.0 / 27.0) * g_m15_e26;
         double macd = g_m15_e12 - g_m15_e26; g_m15_sig9 = (2.0 / 10.0) * macd + (8.0 / 10.0) * g_m15_sig9;
         g_m15_mhp = g_m15_mh; g_m15_mh = macd - g_m15_sig9;
         double dc = mc - g_m15_lc, gv = (dc > 0.0) ? dc : 0.0, lv = (dc < 0.0) ? -dc : 0.0;
         if(g_m15_rc < 14) { g_m15_rg += gv; g_m15_rl += lv; g_m15_rc++; if(g_m15_rc == 14) { g_m15_rg /= 14.0; g_m15_rl /= 14.0; } }
         else { g_m15_rg = (g_m15_rg * 13.0 + gv) / 14.0; g_m15_rl = (g_m15_rl * 13.0 + lv) / 14.0; }
         if(g_m15_rc >= 14) g_m15_rsi = (g_m15_rl <= 1e-12) ? 100.0 : (100.0 - 100.0 / (1.0 + g_m15_rg / g_m15_rl));
         if(!g_m15_r2_init) { g_m15_r2g = gv; g_m15_r2l = lv; g_m15_r2_init = true; }
         else { g_m15_r2g = 0.5 * g_m15_r2g + 0.5 * gv; g_m15_r2l = 0.5 * g_m15_r2l + 0.5 * lv; }
         g_m15_rsi2 = (g_m15_r2l <= 1e-12) ? 100.0 : (100.0 - 100.0 / (1.0 + g_m15_r2g / g_m15_r2l));
         g_m15_lc = mc;
      }
      g_m15_has = false; out_m15_ended = true;
   }'''

    new_m15_blk = '''   // Completed M15 (OHLC + BB/KC Squeeze + 16-bar Box + EMA20/50 + MACD + RSI14 + RSI2!)
   long bm15 = utc_s / 900;
   if(g_m15_has && bm15 != g_m15_bucket)
   {
      double mc = g_m15_c, mh = g_m15_h, ml = g_m15_l;
      double tr15 = mh - ml;
      if(g_m15_cnt > 0) { tr15 = MathMax(tr15, MathMax(MathAbs(mh - g_m15_lc), MathAbs(ml - g_m15_lc))); g_m15_atr20 = g_m15_atr20 + (tr15 - g_m15_atr20) / 20.0; }
      else g_m15_atr20 = tr15;
      g_m15_c_ring[g_m15_cnt % 20] = mc; g_m15_h_ring[g_m15_cnt % 16] = mh; g_m15_l_ring[g_m15_cnt % 16] = ml;
      g_m15_cnt++;
      if(g_m15_cnt >= 20)
      {
         double sc = 0.0, vc = 0.0, bh = -1e18, bl = 1e18;
         for(int j = 0; j < 20; j++) sc += g_m15_c_ring[j];
         double mu = sc / 20.0;
         for(int j = 0; j < 20; j++) { double dv = g_m15_c_ring[j] - mu; vc += dv * dv; }
         g_m15_sqz_run = (2.0 * MathSqrt(vc / 20.0) < 1.5 * g_m15_atr20) ? (g_m15_sqz_run + 1) : 0;
         for(int j = 0; j < 16; j++) { if(g_m15_h_ring[j] > bh) bh = g_m15_h_ring[j]; if(g_m15_l_ring[j] < bl) bl = g_m15_l_ring[j]; }
         g_m15_box_hi = bh; g_m15_box_lo = bl;
      }
      if(!g_m15_init) { g_m15_e20 = mc; g_m15_e50 = mc; g_m15_e12 = mc; g_m15_e26 = mc; g_m15_sig9 = 0.0; g_m15_mh = 0.0; g_m15_mhp = 0.0; g_m15_lc = mc; g_m15_init = true; }
      else
      {
         g_m15_e20 = (2.0 / 21.0) * mc + (19.0 / 21.0) * g_m15_e20; g_m15_e50 = (2.0 / 51.0) * mc + (49.0 / 51.0) * g_m15_e50;
         g_m15_e12 = (2.0 / 13.0) * mc + (11.0 / 13.0) * g_m15_e12; g_m15_e26 = (2.0 / 27.0) * mc + (25.0 / 27.0) * g_m15_e26;
         double macd = g_m15_e12 - g_m15_e26; g_m15_sig9 = (2.0 / 10.0) * macd + (8.0 / 10.0) * g_m15_sig9;
         g_m15_mhp = g_m15_mh; g_m15_mh = macd - g_m15_sig9;
         double dc = mc - g_m15_lc, gv = (dc > 0.0) ? dc : 0.0, lv = (dc < 0.0) ? -dc : 0.0;
         if(g_m15_rc < 14) { g_m15_rg += gv; g_m15_rl += lv; g_m15_rc++; if(g_m15_rc == 14) { g_m15_rg /= 14.0; g_m15_rl /= 14.0; } }
         else { g_m15_rg = (g_m15_rg * 13.0 + gv) / 14.0; g_m15_rl = (g_m15_rl * 13.0 + lv) / 14.0; }
         if(g_m15_rc >= 14) g_m15_rsi = (g_m15_rl <= 1e-12) ? 100.0 : (100.0 - 100.0 / (1.0 + g_m15_rg / g_m15_rl));
         if(!g_m15_r2_init) { g_m15_r2g = gv; g_m15_r2l = lv; g_m15_r2_init = true; }
         else { g_m15_r2g = 0.5 * g_m15_r2g + 0.5 * gv; g_m15_r2l = 0.5 * g_m15_r2l + 0.5 * lv; }
         g_m15_rsi2 = (g_m15_r2l <= 1e-12) ? 100.0 : (100.0 - 100.0 / (1.0 + g_m15_r2g / g_m15_r2l));
         g_m15_lc = mc;
      }
      g_m15_has = false;
   }
   if(!g_m15_has) { g_m15_bucket = bm15; g_m15_o = o; g_m15_h = h; g_m15_l = l; g_m15_c = c; g_m15_has = true; }
   else { if(h > g_m15_h) g_m15_h = h; if(l < g_m15_l) g_m15_l = l; g_m15_c = c; }
   if(g_m15_cnt >= 20) { g_m15_prev_sqz = g_m15_sqz_run; g_m15_prev_box_hi = g_m15_box_hi; g_m15_prev_box_lo = g_m15_box_lo; }
   if(((utc_s / 60) % 15) == 14)
   {
      g_m15_co = g_m15_o; g_m15_ch = g_m15_h; g_m15_cl = g_m15_l; g_m15_cc = g_m15_c;
      // Preserve strictly-prior squeeze/box BEFORE folding current breakout bar!
      if(g_m15_cnt >= 20) { g_m15_prev_sqz = g_m15_sqz_run; g_m15_prev_box_hi = g_m15_box_hi; g_m15_prev_box_lo = g_m15_box_lo; }
      double mc = g_m15_c, mh = g_m15_h, ml = g_m15_l;
      double tr15 = mh - ml;
      if(g_m15_cnt > 0) { tr15 = MathMax(tr15, MathMax(MathAbs(mh - g_m15_lc), MathAbs(ml - g_m15_lc))); g_m15_atr20 = g_m15_atr20 + (tr15 - g_m15_atr20) / 20.0; }
      else g_m15_atr20 = tr15;
      g_m15_c_ring[g_m15_cnt % 20] = mc; g_m15_h_ring[g_m15_cnt % 16] = mh; g_m15_l_ring[g_m15_cnt % 16] = ml;
      g_m15_cnt++;
      if(g_m15_cnt >= 20)
      {
         double sc = 0.0, vc = 0.0, bh = -1e18, bl = 1e18;
         for(int j = 0; j < 20; j++) sc += g_m15_c_ring[j];
         double mu = sc / 20.0;
         for(int j = 0; j < 20; j++) { double dv = g_m15_c_ring[j] - mu; vc += dv * dv; }
         g_m15_sqz_run = (2.0 * MathSqrt(vc / 20.0) < 1.5 * g_m15_atr20) ? (g_m15_sqz_run + 1) : 0;
         for(int j = 0; j < 16; j++) { if(g_m15_h_ring[j] > bh) bh = g_m15_h_ring[j]; if(g_m15_l_ring[j] < bl) bl = g_m15_l_ring[j]; }
         g_m15_box_hi = bh; g_m15_box_lo = bl;
      }
      if(!g_m15_init) { g_m15_e20 = mc; g_m15_e50 = mc; g_m15_e12 = mc; g_m15_e26 = mc; g_m15_sig9 = 0.0; g_m15_mh = 0.0; g_m15_mhp = 0.0; g_m15_lc = mc; g_m15_init = true; }
      else
      {
         g_m15_e20 = (2.0 / 21.0) * mc + (19.0 / 21.0) * g_m15_e20; g_m15_e50 = (2.0 / 51.0) * mc + (49.0 / 51.0) * g_m15_e50;
         g_m15_e12 = (2.0 / 13.0) * mc + (11.0 / 13.0) * g_m15_e12; g_m15_e26 = (2.0 / 27.0) * mc + (25.0 / 27.0) * g_m15_e26;
         double macd = g_m15_e12 - g_m15_e26; g_m15_sig9 = (2.0 / 10.0) * macd + (8.0 / 10.0) * g_m15_sig9;
         g_m15_mhp = g_m15_mh; g_m15_mh = macd - g_m15_sig9;
         double dc = mc - g_m15_lc, gv = (dc > 0.0) ? dc : 0.0, lv = (dc < 0.0) ? -dc : 0.0;
         if(g_m15_rc < 14) { g_m15_rg += gv; g_m15_rl += lv; g_m15_rc++; if(g_m15_rc == 14) { g_m15_rg /= 14.0; g_m15_rl /= 14.0; } }
         else { g_m15_rg = (g_m15_rg * 13.0 + gv) / 14.0; g_m15_rl = (g_m15_rl * 13.0 + lv) / 14.0; }
         if(g_m15_rc >= 14) g_m15_rsi = (g_m15_rl <= 1e-12) ? 100.0 : (100.0 - 100.0 / (1.0 + g_m15_rg / g_m15_rl));
         if(!g_m15_r2_init) { g_m15_r2g = gv; g_m15_r2l = lv; g_m15_r2_init = true; }
         else { g_m15_r2g = 0.5 * g_m15_r2g + 0.5 * gv; g_m15_r2l = 0.5 * g_m15_r2l + 0.5 * lv; }
         g_m15_rsi2 = (g_m15_r2l <= 1e-12) ? 100.0 : (100.0 - 100.0 / (1.0 + g_m15_r2g / g_m15_r2l));
         g_m15_lc = mc;
      }
      g_m15_has = false; out_m15_ended = true;
   }'''
    s = rep(s, old_m15_blk, new_m15_blk, "M15 squeeze/box tracking")

    # 13. Power #5A (Conflict Block) & Power #5B (Soft DD Throttle) inside TryEnterPillar
    old_cl = '''   long win_s = (long)InpClusterWindowMin * 60;
   int n_cl = 0;
   for(int i = 0; i < g_cl_cnt; i++)
      if((now_utc - g_cl_utc[i]) <= win_s && g_cl_side[i] == side) n_cl++;

   double wt = conv_mult;
   if(InpClusterMode == 2)      { if(n_cl >= 1) return false; }'''

    new_cl = '''   // Power #5A: Anti-Whipsaw Opposite-Side Conflict Block
   if(InpConflictBlockMin > 0)
   {
      long cb_s = (long)InpConflictBlockMin * 60;
      datetime now_srv = TimeCurrent();
      for(int i = PositionsTotal() - 1; i >= 0; i--)
      {
         ulong tk = PositionGetTicket(i);
         if(tk == 0 || PositionGetString(POSITION_SYMBOL) != _Symbol) continue;
         if(MagicToPillar(PositionGetInteger(POSITION_MAGIC)) < 0) continue;
         int ps = (PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY) ? 1 : -1;
         if(ps == -side && ((long)now_srv - (long)PositionGetInteger(POSITION_TIME)) <= cb_s) return false;
      }
   }

   long win_s = (long)InpClusterWindowMin * 60;
   int n_cl = 0;
   for(int i = 0; i < g_cl_cnt; i++)
      if((now_utc - g_cl_utc[i]) <= win_s && g_cl_side[i] == side) n_cl++;

   double wt = conv_mult;
   if(g_dd_throttled) wt *= 0.75;
   if(InpClusterMode == 2)      { if(n_cl >= 1) return false; }'''
    s = rep(s, old_cl, new_cl, "Power #5A/5B in TryEnterPillar")

    # 14. Add BuildBrainV3Vector (44f) right after BuildBrainV2Vector (36f)
    old_bv2_end = '''   f[34] = MathIsValidNumber(sn.usd6_15)? (-sf * sn.usd6_15): g_nan;
   f[35] = MathIsValidNumber(sn.xag15)  ? (sf * sn.xag15)   : g_nan;
}'''
    new_bv2_end = '''   f[34] = MathIsValidNumber(sn.usd6_15)? (-sf * sn.usd6_15): g_nan;
   f[35] = MathIsValidNumber(sn.xag15)  ? (sf * sn.xag15)   : g_nan;
}

//+------------------------------------------------------------------+
//| Canonical 44-Feature AI Brain v3 Vector (1-to-1 with Python!)    |
//+------------------------------------------------------------------+
void BuildBrainV3Vector(const int fam_id, const int sd, const MqlRates &m1[],
                        const int ny_mins, const int utc_hr, const int py_dow,
                        const double sld, const LiveCrossSnap &sn, double &f[])
{
   BuildBrainV2Vector(fam_id, sd, m1, ny_mins, utc_hr, py_dow, sld, sn, f);
   double sf = (double)sd, ah1 = g_h1_atr24;
   f[36] = g_down_up_vol;
   f[37] = (double)g_m15_prev_sqz;
   f[38] = (g_m15_cnt >= 20 && ah1 > 1e-9) ? ((g_m15_prev_box_hi - g_m15_prev_box_lo) / ah1) : g_nan;
   f[39] = MathIsValidNumber(sn.rates60)     ? (-sf * sn.rates60)     : g_nan;
   f[40] = MathIsValidNumber(sn.rates_br60)  ? (-sf * sn.rates_br60)  : g_nan;
   f[41] = MathIsValidNumber(sn.safehaven60) ? (sf * sn.safehaven60)  : g_nan;
   f[42] = MathIsValidNumber(g_morn_vwap_frac) ? (sf * (g_morn_vwap_frac - 0.5)) : g_nan;
   f[43] = g_morn_eff;
}'''
    s = rep(s, old_bv2_end, new_bv2_end, "BuildBrainV3Vector")

    # 15. Replace dead TSMOM function with ALL 8 Brand-New v5 Champion Evaluators (P10..P17)!
    old_ts_fn = '''//+------------------------------------------------------------------+
//| PILLAR 10 (`P10_TSMOM_NY_AI` — Fixed NY Clocks + VG28 + Huber AI)|
//+------------------------------------------------------------------+
void UpdateAndEvaluatePillar10_TSMOM(const MqlRates &m1[], const long utc_s, const int ny_day,
                                     const int ny_mod, const int ny_mins, const int utc_hr,
                                     const int py_dow, const int ny_year, const LiveCrossSnap &sn, const bool allow_entry)
{
   double c = m1[0].close;
   for(int ci = 0; ci < 4; ci++)
   {
      if(ny_mod != g_ts_mods[ci] || ny_day == g_ts_last_day[ci]) continue;
      int sd = 0;
      if(g_ts_has_prev[ci])
      {
         double ret = c - g_ts_prev_c[ci];
         int cnt = g_ts_ret_cnt[ci];
         if(cnt >= 30)
         {
            int kn = MathMin(60, cnt);
            double s1 = 0.0, s2 = 0.0;
            for(int j = 0; j < kn; j++) { double v = g_ts_ret_ring[ci][j]; s1 += v; s2 += v * v; }
            double mu = s1 / (double)kn, var = (s2 - kn * mu * mu) / (double)(kn - 1);
            if(var > 1e-12) { double z = ret / MathSqrt(var); if(z >= 0.50) sd = 1; else if(z <= -0.50) sd = -1; }
         }
         g_ts_ret_ring[ci][cnt % 60] = ret; g_ts_ret_cnt[ci]++;
      }
      g_ts_prev_c[ci] = c; g_ts_has_prev[ci] = true; g_ts_last_day[ci] = ny_day;

      if(!allow_entry || !InpEnable_P10_TSMOM || sd == 0) continue;
      if(g_h1_cnt < 24 || g_h1_atr24 <= 1e-9 || g_ny_d1_atr <= 1e-9) continue;
      if(sd == 1  && (utc_s - g_p10_dedup_p) < 1800) continue;
      if(sd == -1 && (utc_s - g_p10_dedup_n) < 1800) continue;
      if(sd == 1) g_p10_dedup_p = utc_s; else g_p10_dedup_n = utc_s;

      double sld = ApplyHardStopFloor(1.50 * g_h1_atr24, g_datr, g_h1_atr24, 0.35, 1.50);
      double f[36]; BuildBrainV2Vector(0, sd, m1, ny_mins, utc_hr, py_dow, sld, sn, f);
      double raw_r = Score_P10(ny_year, f);
      double pct_r = CausalLeftPercentile(g_p10_srt, raw_r);
      AppendDayPred(g_p10_dp, raw_r);

      if(pct_r >= 0.70 && PassVG28(c))
         TryEnterPillar(PIL_P10, sd, sld, 0.0, utc_s, 0.0, CalcConvictionMult(pct_r, 0.70));
   }
}'''

    new_v5_fns = '''//+------------------------------------------------------------------+
//| P10 (`V10_Round100_AI` — $100 Gamma + 2R TP + CHOP + 36f CONS)   |
//+------------------------------------------------------------------+
void EvaluateV5_P10_Round100(const MqlRates &m1[], const long utc_s, const int ny_mins,
                             const int utc_hr, const int py_dow, const int ny_year, const LiveCrossSnap &sn)
{
   if(!InpEnable_V10_R100 || g_h1_cnt < 24 || g_h1_atr24 <= 1e-9 || g_ny_d1_atr <= 1e-9) return;
   double c = m1[0].close, pc = m1[1].close, a = g_h1_atr24;
   for(int k = 0; k < g_r100_cnt; k++)
      if(!g_r100_armed[k] && MathAbs(c - g_r100_lvl[k]) >= 1.5 * a) g_r100_armed[k] = true;
   if(ny_mins < 30 || ny_mins >= 21 * 60) return;

   double lu = MathFloor(pc / 100.0) * 100.0 + 100.0, ld = MathCeil(pc / 100.0) * 100.0 - 100.0;
   bool up = (pc < lu && c >= lu), dn = (pc > ld && c <= ld) && (!up);
   if(!up && !dn) return;
   double L = up ? lu : ld; int sd = up ? 1 : -1;

   int found = -1;
   for(int k = 0; k < g_r100_cnt; k++) if(MathAbs(g_r100_lvl[k] - L) < 1e-3) { found = k; break; }
   bool fire = false;
   if(found < 0) { if(g_r100_cnt < 16) { g_r100_lvl[g_r100_cnt] = L; g_r100_armed[g_r100_cnt] = false; g_r100_cnt++; fire = true; } }
   else if(g_r100_armed[found]) { g_r100_armed[found] = false; fire = true; }
   if(!fire) return;

   if(sd == 1  && (utc_s - g_v10_dedup_p) < 1800) return;
   if(sd == -1 && (utc_s - g_v10_dedup_n) < 1800) return;
   if(sd == 1) g_v10_dedup_p = utc_s; else g_v10_dedup_n = utc_s;

   int fid = (MathMod(MathAbs(L), 250.0) < 1e-3 || MathMod(MathAbs(L), 500.0) < 1e-3) ? 1 : 0;
   double sld = ApplyHardStopFloor(1.25 * a, g_datr, a, 0.35, 1.25);
   double f[36]; BuildBrainV2Vector(fid, sd, m1, ny_mins, utc_hr, py_dow, sld, sn, f);

   double r2 = Score_V10_2(ny_year, f), r3 = Score_V10_3(ny_year, f), rr = Score_V10_R(ny_year, f);
   double p2 = CausalLeftPercentile(g_v10_2_srt, r2), p3 = CausalLeftPercentile(g_v10_3_srt, r3), pr = CausalLeftPercentile(g_v10_r_srt, rr);
   AppendDayPred(g_v10_2_dp, r2); AppendDayPred(g_v10_3_dp, r3); AppendDayPred(g_v10_r_dp, rr);
   double cs = ComputeConsScore(p2, p3, pr);

   if(cs >= 0.60 && PassCHOP(ny_mins))
      TryEnterPillar(PIL_V10, sd, sld, sld * 2.00, utc_s, 0.0, CalcConvictionMult(cs, 0.60));
}

//+------------------------------------------------------------------+
//| P11 (`V11_NarrowAsia_AI` — Compressed Asia London BO + 44f BIN)  |
//+------------------------------------------------------------------+
void EvaluateV5_P11_NarrowAsia(const MqlRates &m1[], const long utc_s, const int ny_mins,
                               const int utc_hr, const int py_dow, const int ny_year, const LiveCrossSnap &sn)
{
   if(!InpEnable_V11_NAsia || ny_mins < 480 || ny_mins >= 900) return;
   if(!g_as_has || g_ny_med20_rng <= 1e-9 || g_h1_cnt < 24 || g_h1_atr24 <= 1e-9) return;
   double ar = (g_ash - g_asl) / g_ny_med20_rng;
   if(ar <= 0.03 || ar > 0.48) return;

   double c = m1[0].close, pc = m1[1].close, a = g_h1_atr24;
   int sd = 0;
   if(!g_v11_u_done && pc <= g_ash + 0.08 * a && c > g_ash + 0.08 * a) { g_v11_u_done = true; sd = 1; }
   else if(!g_v11_d_done && pc >= g_asl - 0.08 * a && c < g_asl - 0.08 * a) { g_v11_d_done = true; sd = -1; }
   if(sd == 0) return;

   double sld = ApplyHardStopFloor(1.25 * a, g_datr, a, 0.35, 1.25);
   double f[44]; BuildBrainV3Vector(0, sd, m1, ny_mins, utc_hr, py_dow, sld, sn, f);
   double r3 = Score_V11_3(ny_year, f);
   double p3 = CausalLeftPercentile(g_v11_3_srt, r3);
   AppendDayPred(g_v11_3_dp, r3);

   if(p3 >= 0.75 && PassVG28(c))
      TryEnterPillar(PIL_V11, sd, sld, 0.0, utc_s, 0.0, CalcConvictionMult(p3, 0.75));
}

//+------------------------------------------------------------------+
//| P12 (`V12_VolSpike_AI` — Down/Up Vol Spike + 1.6R TP + 44f DUAL) |
//+------------------------------------------------------------------+
void EvaluateV5_P12_VolSpike(const MqlRates &m1[], const long utc_s, const int ny_mins,
                             const int utc_hr, const int py_dow, const int ny_year,
                             const bool m15_ended, const LiveCrossSnap &sn)
{
   if(!InpEnable_V12_VolSpk || !m15_ended || ny_mins < 60 || ny_mins >= 20 * 60 + 30) return;
   if(g_m15_cnt < 20 || g_h4_cnt < 4 || g_h1_cnt < 24 || g_h1_atr24 <= 1e-9) return;
   double c = g_m15_cc, a = g_h1_atr24, e4 = g_h4_ema20, e4p = g_h4_ring[(g_h4_cnt - 4) % 4];
   double tv60 = 0.0; for(int i = 0; i < 60; i++) tv60 += (double)m1[i].tick_volume;
   double tv_rel = (tv60 > 1e-9) ? ((double)m1[0].tick_volume / (tv60 / 60.0)) : 1.0;
   if(tv_rel < 1.15) return;

   int sd = 0, fid = 0;
   if(g_down_up_vol >= 1.25 && c < g_m15_prev_box_lo && c < e4 && e4 < e4p) { sd = -1; fid = 0; }
   else if(g_down_up_vol <= 0.80 && c > g_m15_prev_box_hi && c > e4 && e4 > e4p) { sd = 1; fid = 1; }
   if(sd == 0) return;

   if(sd == 1  && (utc_s - g_v12_dedup_p) < 2700) return;
   if(sd == -1 && (utc_s - g_v12_dedup_n) < 2700) return;
   if(sd == 1) g_v12_dedup_p = utc_s; else g_v12_dedup_n = utc_s;

   double sld = ApplyHardStopFloor(1.25 * a, g_datr, a, 0.35, 1.25);
   double f[44]; BuildBrainV3Vector(fid, sd, m1, ny_mins, utc_hr, py_dow, sld, sn, f);
   double r3 = Score_V12_3(ny_year, f), rr = Score_V12_R(ny_year, f);
   double p3 = CausalLeftPercentile(g_v12_3_srt, r3), pr = CausalLeftPercentile(g_v12_r_srt, rr);
   double pd = 0.5 * p3 + 0.5 * pr;
   AppendDayPred(g_v12_3_dp, r3); AppendDayPred(g_v12_r_dp, rr);

   if(pd >= 0.75 && PassVG28(m1[0].close) && PassCHOP(ny_mins))
      TryEnterPillar(PIL_V12, sd, sld, sld * 1.60, utc_s, 0.0, CalcConvictionMult(pd, 0.75));
}

//+------------------------------------------------------------------+
//| P13 (`V13_Squeeze_AI` — M15 BB/KC Coil Release + 2R TP + 44f BIN)|
//+------------------------------------------------------------------+
void EvaluateV5_P13_Squeeze(const MqlRates &m1[], const long utc_s, const int ny_mins,
                            const int utc_hr, const int py_dow, const int ny_year,
                            const bool m15_ended, const LiveCrossSnap &sn)
{
   if(!InpEnable_V13_Squeeze || !m15_ended || ny_mins < 60 || ny_mins >= 20 * 60 + 30) return;
   if(g_m15_cnt < 20 || g_h1_cnt < 24 || g_h1_atr24 <= 1e-9) return;
   double a = g_h1_atr24, bhi = g_m15_prev_box_hi, blo = g_m15_prev_box_lo, bw = bhi - blo;
   bool is_sqz = (g_m15_prev_sqz >= 3), is_tight = (bw > 0.15 * a && bw <= 1.25 * a);
   if(!is_sqz && !is_tight) return;

   double o = g_m15_co, h = g_m15_ch, l = g_m15_cl, c = g_m15_cc, rng = h - l;
   if(rng < 0.15 * a || MathAbs(c - o) < 0.45 * rng) return;

   int sd = 0;
   if(c > bhi && c > o) sd = 1;
   else if(c < blo && c < o) sd = -1;
   if(sd == 0) return;

   if(sd == 1  && (utc_s - g_v13_dedup_p) < 2700) return;
   if(sd == -1 && (utc_s - g_v13_dedup_n) < 2700) return;
   if(sd == 1) g_v13_dedup_p = utc_s; else g_v13_dedup_n = utc_s;

   int fid = (is_sqz && is_tight) ? 0 : (is_sqz ? 1 : 2);
   double sld = ApplyHardStopFloor(1.25 * a, g_datr, a, 0.35, 1.25);
   double f[44]; BuildBrainV3Vector(fid, sd, m1, ny_mins, utc_hr, py_dow, sld, sn, f);
   double r3 = Score_V13_3(ny_year, f);
   double p3 = CausalLeftPercentile(g_v13_3_srt, r3);
   AppendDayPred(g_v13_3_dp, r3);

   if(p3 >= 0.75 && PassVG28(m1[0].close) && PassCHOP(ny_mins))
      TryEnterPillar(PIL_V13, sd, sld, sld * 2.00, utc_s, 0.0, CalcConvictionMult(p3, 0.75));
}

//+------------------------------------------------------------------+
//| P14 (`V14_H1Keltner_AI` — H1 Keltner Ignition + CHOP + 44f BIN)  |
//+------------------------------------------------------------------+
void EvaluateV5_P14_H1Keltner(const MqlRates &m1[], const long utc_s, const int ny_mins,
                              const int utc_hr, const int py_dow, const int ny_year,
                              const bool h1_ended, const LiveCrossSnap &sn, const bool allow_entry)
{
   if(!h1_ended) return;
   if(g_h1_cnt < 24 || g_h1_atr24 <= 1e-9 || g_h4_cnt < 4) { g_kelt_prev_st = 0; return; }
   double c = m1[0].close, e1 = g_h1_ema20, a = g_h1_atr24, e4 = g_h4_ema20, e4p = g_h4_ring[(g_h4_cnt - 4) % 4];
   int st = (c > e1 + 1.25 * a) ? 1 : ((c < e1 - 1.25 * a) ? -1 : 0);
   int prev_st = g_kelt_prev_st;
   g_kelt_prev_st = st;

   if(!allow_entry || !InpEnable_V14_H1Kelt || ny_mins < 30 || ny_mins >= 20 * 60 + 30) return;
   int sd = 0, fid = 0;
   double gi = g_ca_daily_valid ? g_gold_int_r1d : 0.0;
   if(st == 1 && prev_st <= 0 && c > e4 && e4 > e4p)       { sd =  1; fid = (gi > 0.0) ? 1 : 0; }
   else if(st == -1 && prev_st >= 0 && c < e4 && e4 < e4p) { sd = -1; fid = (gi < 0.0) ? 1 : 0; }
   if(sd == 0) return;

   double sld = ApplyHardStopFloor(1.50 * a, g_datr, a, 0.35, 1.50);
   double f[44]; BuildBrainV3Vector(fid, sd, m1, ny_mins, utc_hr, py_dow, sld, sn, f);
   double r3 = Score_V14_3(ny_year, f);
   double p3 = CausalLeftPercentile(g_v14_3_srt, r3);
   AppendDayPred(g_v14_3_dp, r3);

   if(p3 >= 0.65 && PassCHOP(ny_mins))
      TryEnterPillar(PIL_V14, sd, sld, 0.0, utc_s, 0.0, CalcConvictionMult(p3, 0.65));
}

//+------------------------------------------------------------------+
//| P15 (`V15_VWAPRec_AI` — M5 VWAP Reclaim + VG28 + 44f CONS)       |
//+------------------------------------------------------------------+
void EvaluateV5_P15_VWAPReclaim(const MqlRates &m1[], const long utc_s, const int ny_mins,
                                const int utc_hr, const int py_dow, const int ny_year,
                                const bool m5_ended, const LiveCrossSnap &sn)
{
   if(!InpEnable_V15_VWAPRec || !m5_ended || ny_mins < 120 || ny_mins >= 20 * 60) return;
   if(g_h1_cnt < 24 || g_h1_atr24 <= 1e-9 || g_h4_cnt < 4 || g_ny_vw_v <= 0.0) return;
   double o = g_m5_co, h = g_m5_ch, l = g_m5_cl, c = g_m5_cc, a = g_h1_atr24;
   if((h - l) < 0.12 * a) return;
   double vw = g_ny_vw_pv / g_ny_vw_v, e1 = g_h1_ema50, e4 = g_h4_ema20, e4p = g_h4_ring[(g_h4_cnt - 4) % 4];

   int sd = 0, fid = 0;
   if(c > e1 && c > e4 && e4 > e4p && l <= vw + 0.12 * a && c >= vw + 0.06 * a && c > o && (c - o) >= 0.35 * (h - l))
   { sd = 1; fid = (l < vw) ? 1 : 0; }
   else if(c < e1 && c < e4 && e4 < e4p && h >= vw - 0.12 * a && c <= vw - 0.06 * a && c < o && (o - c) >= 0.35 * (h - l))
   { sd = -1; fid = (h > vw) ? 1 : 0; }
   if(sd == 0) return;

   if(sd == 1  && (utc_s - g_v15_dedup_p) < 2700) return;
   if(sd == -1 && (utc_s - g_v15_dedup_n) < 2700) return;
   if(sd == 1) g_v15_dedup_p = utc_s; else g_v15_dedup_n = utc_s;

   double sld = ApplyHardStopFloor(1.25 * a, g_datr, a, 0.35, 1.25);
   double f[44]; BuildBrainV3Vector(fid, sd, m1, ny_mins, utc_hr, py_dow, sld, sn, f);
   double r2 = Score_V15_2(ny_year, f), r3 = Score_V15_3(ny_year, f), rr = Score_V15_R(ny_year, f);
   double p2 = CausalLeftPercentile(g_v15_2_srt, r2), p3 = CausalLeftPercentile(g_v15_3_srt, r3), pr = CausalLeftPercentile(g_v15_r_srt, rr);
   AppendDayPred(g_v15_2_dp, r2); AppendDayPred(g_v15_3_dp, r3); AppendDayPred(g_v15_r_dp, rr);
   double cs = ComputeConsScore(p2, p3, pr);

   if(cs >= 0.70 && PassVG28(m1[0].close))
      TryEnterPillar(PIL_V15, sd, sld, 0.0, utc_s, 0.0, CalcConvictionMult(cs, 0.70));
}

//+------------------------------------------------------------------+
//| P16 (`V16_Turtle5d_AI`) & P17 (`V17_Turtle20d_Rule`)             |
//+------------------------------------------------------------------+
void EvaluateV5_P16_P17_Turtles(const MqlRates &m1[], const long utc_s, const int ny_mins,
                                const int utc_hr, const int py_dow, const int ny_year, const LiveCrossSnap &sn)
{
   if(ny_mins < 30 || ny_mins >= 21 * 60 || g_h1_cnt < 24 || g_h1_atr24 <= 1e-9) return;
   double c = m1[0].close, pc = m1[1].close, a = g_h1_atr24;

   // P16: 5-Day Sovereign Donchian + 50% Partial @ 1R + BE + 1R Trail + CHOP + 44f REG_d3
   if(InpEnable_V16_Turt5d && g_has_d5)
   {
      int sd5 = 0;
      if(!g_v16_u_done && pc < g_d5_h && c > g_d5_h)      { g_v16_u_done = true; sd5 =  1; }
      else if(!g_v16_d_done && pc > g_d5_l && c < g_d5_l) { g_v16_d_done = true; sd5 = -1; }
      if(sd5 != 0)
      {
         double sld = ApplyHardStopFloor(1.50 * a, g_datr, a, 0.35, 1.50);
         double f[44]; BuildBrainV3Vector(0, sd5, m1, ny_mins, utc_hr, py_dow, sld, sn, f);
         double rr = Score_V16_R(ny_year, f);
         double pr = CausalLeftPercentile(g_v16_r_srt, rr);
         AppendDayPred(g_v16_r_dp, rr);
         if(pr >= 0.65 && PassCHOP(ny_mins))
            TryEnterPillar(PIL_V16, sd5, sld, 0.0, utc_s, sld * 1.00, CalcConvictionMult(pr, 0.65));
      }
   }

   // P17: 20-Day Sovereign Turtle + 50% Partial @ 1R + BE + 1R Trail + CHOP PURE RULE (0 ML!)
   if(InpEnable_V17_Turt20d && g_has_d20 && PassCHOP(ny_mins))
   {
      int sd20 = 0;
      if(!g_v17_u_done && pc < g_d20_h && c > g_d20_h)      { g_v17_u_done = true; sd20 =  1; }
      else if(!g_v17_d_done && pc > g_d20_l && c < g_d20_l) { g_v17_d_done = true; sd20 = -1; }
      if(sd20 != 0)
      {
         double sld = ApplyHardStopFloor(1.50 * a, g_datr, a, 0.35, 1.50);
         TryEnterPillar(PIL_V17, sd20, sld, 0.0, utc_s, sld * 1.00, 1.0);
      }
   }
}'''
    s = rep(s, old_ts_fn, new_v5_fns, "Replace TSMOM with 8 new v5 evaluators")

    # 16. UpdateDashboard, OnInit, OnDeinit, OnTick
    old_dash = '''      "=== GOLD APEX v4.01 (9-Pillar Real-Tick Champion + 4 Opt) [%s] ===\\n"'''
    new_dash = '''      "=== GOLD APEX v5.00 (17-Pillar Orthogonal AI | 20 LightGBM Heads) [%s] ===\\n"'''
    s = rep(s, old_dash, new_dash, "Dashboard title")

    old_init = '''   g_initial_balance = AccountInfoDouble(ACCOUNT_BALANCE);
   g_day_start_equity = AccountInfoDouble(ACCOUNT_EQUITY);
   g_filling_mode = DetectBestFillingMode(_Symbol);

   for(int k = 0; k < NUM_PIL; k++) { g_magic[k] = InpMagicBase + k; g_pil_trades_day[k] = 0; g_pil_last_entry_utc[k] = 0; }
   for(int k = 0; k < MAX_PART_TRACK; k++) g_part_pos[k].ticket = 0;
   for(int k = 0; k < 4; k++) { g_ts_prev_c[k] = 0.0; g_ts_has_prev[k] = false; g_ts_last_day[k] = -1; g_ts_ret_cnt[k] = 0; g_p12_sub_p[k] = -1000000000; g_p12_sub_n[k] = -1000000000; }'''

    new_init = '''   g_initial_balance = AccountInfoDouble(ACCOUNT_BALANCE);
   g_day_start_equity = AccountInfoDouble(ACCOUNT_EQUITY);
   g_eq_peak = g_day_start_equity; g_dd_throttled = false;
   g_morn_vwap_frac = g_nan; g_morn_eff = g_nan;
   g_filling_mode = DetectBestFillingMode(_Symbol);

   for(int k = 0; k < NUM_PIL; k++) { g_magic[k] = InpMagicBase + k; g_pil_trades_day[k] = 0; g_pil_last_entry_utc[k] = 0; }
   for(int k = 0; k < MAX_PART_TRACK; k++) g_part_pos[k].ticket = 0;
   for(int k = 0; k < 4; k++) { g_p12_sub_p[k] = -1000000000; g_p12_sub_n[k] = -1000000000; }'''
    s = rep(s, old_init, new_init, "OnInit vars")

    s = rep(s,
            'PrintFormat("[INIT] GOLD_APEX_v4.01 Ready on %s | Risk=%.2f%% | Conv=%d | VG28=$%.0f/%.0fbps | FlatNY=%02d:%02d",',
            'PrintFormat("[INIT] GOLD_APEX_v5.00 (17 Pillars / 20 Heads) Ready on %s | Risk=%.2f%% | Conv=%d | VG28=$%.0f/%.0fbps | FlatNY=%02d:%02d",',
            "OnInit banner")
    s = rep(s,
            'Print("GOLD_APEX_v4.01 (9-PILLAR VERIFIED CHAMPION + 4 OPT) — PER-PILLAR SUMMARY");',
            'Print("GOLD_APEX_v5.00 (17-PILLAR ORTHOGONAL AI CHAMPION) — PER-PILLAR SUMMARY");',
            "OnDeinit banner")

    # 17. OnTick wiring (update Soft DD peak + call all 17 Champions, remove dead P3c/P4/P8/P10!)
    old_tick = '''   // 2. ALWAYS update ALL incremental state on EVERY closed M1 bar (never skipped by flatten!)
   bool m5_ended = false, m15_ended = false;
   UpdateIncrementalState(m1[0], utc1, ny_day1, ny_mod1, ny_mins1, py_dow1, ny_year1, m5_ended, m15_ended);

   LiveCrossSnap sn;
   ComputeLiveCrossSnapshot(m1, sn);

   // 3. Mandatory NY-Clock Intraday / Friday / Holiday Flatten (100% Zero Overnight Holds!)
   bool can_trade = (!is_flat_time) && ((t0 - t1) <= 600) && (srv_day1 == srv_day0) && g_daily_valid && (g_datr > 0.0);
   if(is_flat_time)
   {
      UpdateAndEvaluatePillar10_TSMOM(m1, utc0, ny_day1, ny_mod1, ny_mins1, utc_hr1, py_dow1, ny_year1, sn, false);
      FlattenPositions(false, "EOD_FLATTEN");
      UpdateDashboard(utc0, m1[0].close);
      return;
   }

   // 4. Manage active positions + Pre-News -5m Exit
   ManageOpenPositions(m1[0]);
   long nxt_news = RefreshNextUsdHighNewsUtc(utc0);
   if(nxt_news > 0 && utc0 >= nxt_news - InpPreNewsExitMin * 60 && utc0 < nxt_news + 60)
      FlattenPositions(true, "PRE_NEWS_5M");

   UpdateDashboard(utc0, m1[0].close);

   // 5. Hard Account-Wide Daily Realized Loss Cap (-3.0%)
   if(!g_daily_halted && InpDailyLossLimitPct > 0.0 && g_day_start_equity > 0.0)
   {
      if(GetRealizedDailyPnL() <= -(InpDailyLossLimitPct / 100.0) * g_day_start_equity)
         g_daily_halted = true;
   }
   if(g_daily_halted) can_trade = false;

   // Always update TSMOM clocks; enter ONLY if can_trade!
   UpdateAndEvaluatePillar10_TSMOM(m1, utc0, ny_day1, ny_mod1, ny_mins1, utc_hr1, py_dow1, ny_year1, sn, can_trade);
   if(!can_trade) return;

   int mod1 = dt1.hour * 60 + dt1.min;
   double c1 = m1[0].close, pc1 = m1[1].close;

   // --- PILLAR 5 (`4005`): $50 Magnet + 50% Partial + 22f Binary AI ---
   EvaluatePillar5(m1, utc0, ny_mins1, utc_hr1, py_dow1, ny_year1, sn);

   // --- PILLAR 7 (`4007`): Pure Structural Levels (PD/PW/Asia/H4) + 36f Dual-Head AI ---
   EvaluatePillar7_StructLevels(m1, utc0, ny_mins1, utc_hr1, py_dow1, ny_year1, sn);

   // --- PILLAR 8 (`4008`): LBMA 15:00 London PM Fix (ny_mod==599) + 2R TP + VG28 Rule ---
   if(InpEnable_P8_FixPM && !g_p8_fixpm_done && ny_mod1 == 599 && g_h1_cnt >= 24 && g_h1_atr24 > 1e-9 && PassVG28(c1))
   {
      double mv60 = (c1 - m1[60].close) / g_h1_atr24;
      int sd8 = (mv60 >= 0.50) ? 1 : ((mv60 <= -0.50) ? -1 : 0);
      if(sd8 != 0)
      {
         g_p8_fixpm_done = true;
         double sld = ApplyHardStopFloor(1.25 * g_h1_atr24, g_datr, g_h1_atr24, 0.35, 1.25);
         TryEnterPillar(PIL_P8, sd8, sld, sld * 2.00, utc0);
      }
   }

   // --- PILLAR 9 (`4009`): 10-Day Extreme Breakout + 50% Partial @ 1R + BE + 1R Trail Rule ---
   if(InpEnable_P9_Ext10d && g_has_d10 && ny_mins1 >= 30 && ny_mins1 < 21 * 60 && g_h1_cnt >= 24 && g_h1_atr24 > 1e-9)
   {
      if(!g_p9_u_done && pc1 < g_d10_h && c1 > g_d10_h)
      {
         g_p9_u_done = true;
         double sld = ApplyHardStopFloor(1.50 * g_h1_atr24, g_datr, g_h1_atr24, 0.40, 1.50);
         TryEnterPillar(PIL_P9, 1, sld, 0.0, utc0, sld * 1.00);
      }
      else if(!g_p9_d_done && pc1 > g_d10_l && c1 < g_d10_l)
      {
         g_p9_d_done = true;
         double sld = ApplyHardStopFloor(1.50 * g_h1_atr24, g_datr, g_h1_atr24, 0.40, 1.50);
         TryEnterPillar(PIL_P9, -1, sld, 0.0, utc0, sld * 1.00);
      }
   }

   // --- PILLAR 11 (`4011`): Brand-New Asia / Shanghai SGE Flow + VG28 + 36f Huber AI ---
   EvaluatePillar11_AsiaSGE(m1, utc0, ny_mins1, utc_hr1, py_dow1, ny_year1, m5_ended, sn);

   // --- PILLAR 12 (`4012`): Rescued DIP8 H4 Pullbacks + 36f Dual-Head AI ---
   EvaluatePillar12_DipH4(m1, utc0, ny_mins1, utc_hr1, py_dow1, ny_year1, m5_ended, m15_ended, sn);

   // --- PILLAR 13 (`4013`): Rescued 12-Signal Swarm Consensus + VG28 + 36f Binary AI ---
   EvaluatePillar13_Swarm(m1, utc0, ny_mins1, utc_hr1, py_dow1, ny_year1, sn);'''

    new_tick = '''   // 2. ALWAYS update ALL incremental state + Soft DD peak on EVERY closed M1 bar!
   double cur_eq = AccountInfoDouble(ACCOUNT_EQUITY);
   if(cur_eq > g_eq_peak) g_eq_peak = cur_eq;
   if(InpSoftDdThrottlePct > 0.0 && g_eq_peak > 1.0)
   {
      double dd_now = (g_eq_peak - cur_eq) / g_eq_peak * 100.0;
      if(dd_now >= InpSoftDdThrottlePct) g_dd_throttled = true;
      else if(g_dd_throttled && dd_now <= 0.5 * InpSoftDdThrottlePct) g_dd_throttled = false;
   }
   else g_dd_throttled = false;

   bool m5_ended = false, m15_ended = false, h1_ended = false;
   UpdateIncrementalState(m1[0], utc1, ny_day1, ny_mod1, ny_mins1, py_dow1, ny_year1, m5_ended, m15_ended, h1_ended);

   LiveCrossSnap sn;
   ComputeLiveCrossSnapshot(m1, sn);

   // 3. Mandatory NY-Clock Intraday / Friday / Holiday Flatten (100% Zero Overnight Holds!)
   bool can_trade = (!is_flat_time) && ((t0 - t1) <= 600) && (srv_day1 == srv_day0) && g_daily_valid && (g_datr > 0.0);
   if(is_flat_time)
   {
      EvaluateV5_P14_H1Keltner(m1, utc0, ny_mins1, utc_hr1, py_dow1, ny_year1, h1_ended, sn, false);
      FlattenPositions(false, "EOD_FLATTEN");
      UpdateDashboard(utc0, m1[0].close);
      return;
   }

   // 4. Manage active positions + Pre-News -5m Exit
   ManageOpenPositions(m1[0]);
   long nxt_news = RefreshNextUsdHighNewsUtc(utc0);
   if(nxt_news > 0 && utc0 >= nxt_news - InpPreNewsExitMin * 60 && utc0 < nxt_news + 60)
      FlattenPositions(true, "PRE_NEWS_5M");

   UpdateDashboard(utc0, m1[0].close);

   // 5. Hard Account-Wide Daily Realized Loss Cap (-3.0%)
   if(!g_daily_halted && InpDailyLossLimitPct > 0.0 && g_day_start_equity > 0.0)
   {
      if(GetRealizedDailyPnL() <= -(InpDailyLossLimitPct / 100.0) * g_day_start_equity)
         g_daily_halted = true;
   }
   if(g_daily_halted) can_trade = false;

   // Always update H1 Keltner state; enter ONLY if can_trade!
   EvaluateV5_P14_H1Keltner(m1, utc0, ny_mins1, utc_hr1, py_dow1, ny_year1, h1_ended, sn, can_trade);
   if(!can_trade) return;

   int mod1 = dt1.hour * 60 + dt1.min;
   double c1 = m1[0].close, pc1 = m1[1].close;

   // --- PROVEN v4.01 CHAMPIONS ---
   EvaluatePillar5(m1, utc0, ny_mins1, utc_hr1, py_dow1, ny_year1, sn);
   EvaluatePillar7_StructLevels(m1, utc0, ny_mins1, utc_hr1, py_dow1, ny_year1, sn);

   if(InpEnable_P9_Ext10d && g_has_d10 && ny_mins1 >= 30 && ny_mins1 < 21 * 60 && g_h1_cnt >= 24 && g_h1_atr24 > 1e-9)
   {
      if(!g_p9_u_done && pc1 < g_d10_h && c1 > g_d10_h)
      {
         g_p9_u_done = true;
         double sld = ApplyHardStopFloor(1.50 * g_h1_atr24, g_datr, g_h1_atr24, 0.40, 1.50);
         TryEnterPillar(PIL_P9, 1, sld, 0.0, utc0, sld * 1.00);
      }
      else if(!g_p9_d_done && pc1 > g_d10_l && c1 < g_d10_l)
      {
         g_p9_d_done = true;
         double sld = ApplyHardStopFloor(1.50 * g_h1_atr24, g_datr, g_h1_atr24, 0.40, 1.50);
         TryEnterPillar(PIL_P9, -1, sld, 0.0, utc0, sld * 1.00);
      }
   }

   EvaluatePillar11_AsiaSGE(m1, utc0, ny_mins1, utc_hr1, py_dow1, ny_year1, m5_ended, sn);
   EvaluatePillar12_DipH4(m1, utc0, ny_mins1, utc_hr1, py_dow1, ny_year1, m5_ended, m15_ended, sn);
   EvaluatePillar13_Swarm(m1, utc0, ny_mins1, utc_hr1, py_dow1, ny_year1, sn);

   // --- BRAND-NEW PLACEBO-VERIFIED v5 CHAMPIONS (P10..P17!) ---
   EvaluateV5_P10_Round100(m1, utc0, ny_mins1, utc_hr1, py_dow1, ny_year1, sn);
   EvaluateV5_P11_NarrowAsia(m1, utc0, ny_mins1, utc_hr1, py_dow1, ny_year1, sn);
   EvaluateV5_P12_VolSpike(m1, utc0, ny_mins1, utc_hr1, py_dow1, ny_year1, m15_ended, sn);
   EvaluateV5_P13_Squeeze(m1, utc0, ny_mins1, utc_hr1, py_dow1, ny_year1, m15_ended, sn);
   EvaluateV5_P15_VWAPReclaim(m1, utc0, ny_mins1, utc_hr1, py_dow1, ny_year1, m5_ended, sn);
   EvaluateV5_P16_P17_Turtles(m1, utc0, ny_mins1, utc_hr1, py_dow1, ny_year1, sn);'''
    s = rep(s, old_tick, new_tick, "OnTick main dispatch")

    # 18. Clean up removed P4 & P3c blocks at very bottom of OnTick (keep P3a!)
    old_tail = '''   if(InpEnable_P3a_InstBO && eff60 >= 0.35 && vr >= 1.25 && c1 > don_h && g_ret_5d > 0.0)
      TryEnterPillar(PIL_P3A, 1, ApplyHardStopFloor(0.45 * g_datr, g_datr, g_h1_atr24, 0.45, 1.0), 0.0, utc0);

   if(InpEnable_P4_TrendDip && mod1 <= 1110 && ((g_datr / c1) * 10000.0) >= 100.0)
   {
      double e20_dist = (c1 - g_d_ema20) / g_datr;
      int side_p4 = 0;
      if(g_ret_5d >= 0.25 && e20_dist > 0.0 && g_trend_cons_10d >= 0.25 && pos60 <= 0.20 && ret_30m <= -1.2) side_p4 = 1;
      else if(g_ret_5d <= -0.25 && e20_dist < 0.0 && g_trend_cons_10d <= -0.25 && pos60 >= 0.80 && ret_30m >= 1.2) side_p4 = -1;
      if(side_p4 != 0)
      {
         double sld = ApplyHardStopFloor(0.50 * g_datr, g_datr, g_h1_atr24, 0.50, 1.0);
         TryEnterPillar(PIL_P4, side_p4, sld, sld * 1.50, utc0);
      }
   }

   if(InpEnable_P3c_MacroBO && g_cross_ready && g_ca_daily_valid && sn.ok_core)
   {
      bool bo_up = (c1 > don_h && g_iscore >= 0.40), bo_dn = (c1 < don_l && g_iscore <= -0.40);
      if(bo_up && sn.xag60 > 0.15 && sn.usd60 < -0.10)
         TryEnterPillar(PIL_P3C,  1, ApplyHardStopFloor(0.45 * g_datr, g_datr, g_h1_atr24, 0.45, 1.0), 0.0, utc0);
      else if(bo_dn && sn.xag60 < -0.15 && sn.usd60 > 0.10)
         TryEnterPillar(PIL_P3C, -1, ApplyHardStopFloor(0.45 * g_datr, g_datr, g_h1_atr24, 0.45, 1.0), 0.0, utc0);
   }'''

    new_tail = '''   if(InpEnable_P3a_InstBO && eff60 >= 0.35 && vr >= 1.25 && c1 > don_h && g_ret_5d > 0.0)
      TryEnterPillar(PIL_P3A, 1, ApplyHardStopFloor(0.45 * g_datr, g_datr, g_h1_atr24, 0.45, 1.0), 0.0, utc0);'''
    s = rep(s, old_tail, new_tail, "OnTick tail P3a clean")

    # Also remove unused ret_30m & pos60 locals from P3a tail to ensure 0 compiler warnings!
    old_loc = '''   double ret_30m = (c1 - m1[30].close) / m15_atr;
   double h60 = m1[0].high, l60 = m1[0].low, path60 = 0.0;
   for(int k = 0; k < 60; k++) { if(m1[k].high > h60) h60 = m1[k].high; if(m1[k].low < l60) l60 = m1[k].low; path60 += MathAbs(m1[k].close - m1[k + 1].close); }
   double pos60 = ((h60 - l60) > 1e-9) ? ((c1 - l60) / (h60 - l60)) : 0.5;
   double eff60 = (path60 > 1e-9) ? (MathAbs(c1 - m1[60].close) / path60) : 0.0;'''

    new_loc = '''   double path60 = 0.0;
   for(int k = 0; k < 60; k++) path60 += MathAbs(m1[k].close - m1[k + 1].close);
   double eff60 = (path60 > 1e-9) ? (MathAbs(c1 - m1[60].close) / path60) : 0.0;'''
    s = rep(s, old_loc, new_loc, "Remove unused locals for 0 warnings")

    DST_V5.write_text(s, encoding="utf-8")
    print(f"[SUCCESS] Generated {DST_V5} ({len(s.splitlines())} lines, {DST_V5.stat().st_size:,} bytes)!")


if __name__ == "__main__":
    main()
