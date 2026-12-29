//+------------------------------------------------------------------+
//|                                             GOLD_APEX_v5_EA.mq5  |
//|  GOLD APEX v5.00 — 17-Pillar Post-2024 Orthogonal AI Champion    |
//|    (20 Native MQL5 LightGBM Heads | 44f Brain v3 | Zero DLLs!)   |
//+------------------------------------------------------------------+
#property copyright "TRIAD v2 (GOLD APEX v5.06 Core) — Phase-1 Single-Source Decision Log + Phase-3 5-Family Risk Controls"
#property version   "5.06"
#property description "TRIAD v2 Senior Graduation Project Champion (GOLD APEX v5.06 Core): 17P + T2-3 Runners + Soft-SL Taper + Roll60d Shield + Single-Source JSONL Decision Writer + Optional 5-Family Risk Parity."

#include "apex_v5_models.mqh"
#include "apex_v501_extra_models.mqh"

//--- Safety & Mode
input group "=== Safety & Live Guard ==="
input bool   InpAllowReal          = false;     // SAFETY LOCK: must be true on REAL accounts (Demo & Tester always allowed)
input bool   InpShowDashboard      = true;      // Show compact on-chart status panel (live/demo & visual tester)
input bool   InpVerboseLog         = false;     // Print detailed signal & governor logs
input bool   InpPersistState       = true;      // Track-4 VPS Persistence: save/restore Partial/BE, Pyramid, Roll60d Shield & Day State via GlobalVariables (Live/Demo only)
input bool   InpEnablePushAlerts   = false;     // Track-4 Mobile Push Notifications (set true on Live VPS after setting MetaQuotes ID in MT5 Options)
input bool   InpPushOnTrades       = true;      // Include individual entry fills in Push alerts (false = risk/halt/shield/slippage alerts only)
input double InpSlipWarnPts        = 25.0;      // Live adverse entry slippage warning threshold in points (25pt = $0.25; 0 = disable)

//--- Phase-1 Single-Source-of-Truth JSONL Decision Writer (for VPS Sidecar)
input group "=== TRIAD v2 Phase-1 Decision Log & Phase-3 Family Risk Controls ==="
input bool   InpWriteDecisionLog   = true;      // Write every ACCEPTED & REJECTED entry decision to JSONL (Live/Demo only)
input string InpDecisionLogFile    = "triad_v2_decisions.jsonl"; // JSONL filename for sidecar tailer
input bool   InpDecisionLogCommon  = true;      // Write to Terminal\Common\Files\ (fixed shared path across terminals)
input bool   InpUseFamilyEqWeights = false;     // Phase-3 Proven Upgrade: 5-Family Causal Risk-Parity Weights (reduces DD on DEV & 2026)
input int    InpMaxOpenPerFamily   = 0;         // Phase-3 Optional Family Concurrency Cap: 0=OFF (v5.06), 1=Low-DD Cap1, 2=Cap2
input double InpFamily2ndMult      = 0.50;      // Risk multiplier for 2nd same-side open slot in same family (when Cap=2)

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
input bool   InpEnable_V13_Squeeze = false;     // 5113: [OFF] P13 M15 Squeeze (failed MT5 real ticks — replaced by P19 H1 Squeeze!)
input bool   InpEnable_V14_H1Kelt  = true;      // 5114: P14 H1 Keltner Channel Ignition (EOD) + CHOP + 44f BIN AI
input bool   InpEnable_V15_VWAPRec = true;      // 5115: P15 Institutional VWAP Reclaim (OptExit: Partial 1R) + VG28 + 44f CONS
input bool   InpEnable_V16_Turt5d  = true;      // 5116: P16 5-Day Sovereign Donchian (Partial+Trail) + CHOP + 44f REG AI
input bool   InpEnable_V17_Turt20d = true;      // 5117: P17 20-Day Sovereign Turtle (Partial+Trail) + CHOP PURE RULE (0 ML!)
input bool   InpEnable_V18_H4Don18 = false;     // 5118: [OFF] P18 H4 Donchian (disabled by default in v5.04 — pure 17-champion core!)
input bool   InpEnable_V19_H1Sqz   = true;      // 5119: P19 Quiet H1 BB/KC Squeeze Release (EOD) + VG28+CHOP PURE RULE (0 ML!)

//--- v5.01 Verified Growth & Stability Upgrades (Toggleable for A/B MT5 Testing!)
input group "=== v5.01 Verified Levers (OptExits + SmartRelax + BE Pyramid) ==="
input bool   InpUseOptExits        = true;      // Per-Pillar Optimal Exits (P05/P08/P09->2R TP, P11/P15->Partial 1R, P14->EOD)
input bool   InpSmartRelaxP03P07   = true;      // Surgical AI Relax ONLY on P03 (>=0.45) & P07 (>=0.55) w/ 0.60x marginal size
input bool   InpEnableBePyramid    = true;      // Risk-Free BE Pyramiding: allow 2nd same-side trade ONLY after trade #1 hits +1R & moves to BE!
input double InpSlTaperStartPct    = 0.95;      // Soft-SL Taper start (% price): full 1.0x size <= 0.95% (0=disable taper)
input double InpSlTaperMult        = 0.65;      // Risk multiplier for wide SLs in (TaperStart..MaxSlPct] (0.65=Track1 winner)
input double InpMaxSlPctPrice      = 1.60;      // Hard catastrophe SL cap (% price): blocks extreme >1.60% stops (0=disable)

//--- v5.04 Track-1 Verified Upgrades (17P FreqParity + RelSpread + Rolling 60d Closed-Bal Shield)
input group "=== v5.04 Track-1 Upgrades (FreqParity + RelSpread + Rolling Bal Shield) ==="
input bool   InpUseFreqParity      = true;      // Causal Zero-PF 17P Frequency-Parity (RP25-TW: boosts rare snipers, dampens noisy pillars)
input double InpMaxRelSpreadMult   = 1.75;      // Dynamic Rel-Spread Guard: skip entry if spread > Mult * 20d live avg (0=disable)
input double InpSoftDdThrottlePct  = 5.0;       // Closed-Balance DD Shield trigger % from rolling peak (5.0=v5.04, 0.0=OFF)
input double InpSoftDdMult         = 0.70;      // Risk multiplier while DD Shield is active (recovers at 0.5x trigger DD)
input int    InpDdPeakLookbackDays = 60;        // Rolling trading-day window for Closed-Balance Peak (60=Track1 winner, 0=all-time)

//--- v5.05 Track-2 Verified Payoff & Runner Upgrades (T2-3 Champion — All Toggleable!)
input group "=== v5.05 Track-2 Payoff & Runner Upgrades (T2-3 Champion) ==="
input bool   InpP03UseEodRunner    = true;      // P03_Round50_AI: pure EOD Runner (avoids premature BE stop-outs; false=partial)
input double InpPartialCloseFrac   = 0.30;      // Partial close fraction at TP1 (0.30=30/70 T2-3, 0.50=classic, 0.0=100% BE+Trail)
input double InpPartialTp1Mult     = 1.20;      // Partial/BE trigger multiple of SL (1.20=T2-3 winner, 1.00=classic)
input double InpPartialTrailMult   = 1.00;      // Trailing offset multiple of SL behind best close after TP1 (1.00=T2-3, 1.25=wide)

//--- Portfolio Risk Governor, AI Conviction Sizing & Power #5 Meta-Gates
input group "=== Portfolio Risk Governor & Power #5 Meta-Gates ==="
input double InpRiskPct            = 0.45;      // Base risk per trade (% equity: 0.45=WIN-3 w/ Shield, 0.40=WIN-1 w/o Shield)
input bool   InpConvictionSizing   = true;      // AI Conviction Sizing: top tier 1.30x, mid 1.00x, lower 0.70x
input bool   InpCompounded         = true;      // true = Compounded Day-Start Equity, false = Fixed Initial Balance
input double InpDailyLossLimitPct  = 3.00;      // Hard Account-Wide Daily Realized Loss Stop (%)
input double InpMaxNetDirRiskPct   = 4.50;      // Max Net Open Directional Risk (%) across 18 active pillars
input int    InpClusterMode        = 3;         // Same-Side Cluster: 3=SoftDecay (1.0/0.8/0.55/0.35), 0=Cap2, 1=Merge135, 2=Cap1
input int    InpClusterWindowMin   = 15;        // Anti-cluster lookback window (minutes)
input int    InpConflictBlockMin   = 0;         // Power #5A: Anti-Whipsaw opposite-side block window in minutes (0=disable)
input int    InpMaxDailyTrades     = 25;        // Hard portfolio daily trade cap
input double InpMaxLot             = 25.0;      // Hard maximum lot cap per trade
input int    InpMaxSpreadPts       = 75;        // Hard panic max spread cap in points at entry (0 = disable)
input int    InpSlippagePts        = 30;        // Max order deviation in points

//--- Physical Volatility Gate (Zero Calendar Overfitting!)
input group "=== Physical Vol/Cost Gate (VG28 for Modern Engines) ==="
input double InpVgMinDatrUsd       = 28.0;      // Min Daily ATR ($) for VG28 modern engines (P8/P10/P11/P13)
input double InpVgMinDatrBps       = 120.0;     // Min Daily ATR (bps) for VG28 modern engines

//--- Intraday Flatten & Pre-News Controls (New York Session Clock — 100% DST & Holiday Proof!)
input group "=== Intraday Flatten (NY Clock) & Pre-News ==="
input int    InpFlattenNyHour      = 16;        // Normal Mon-Thu flatten hour (NY Time: 16:45 NY)
input int    InpFlattenNyMinute    = 45;        // Normal Mon-Thu flatten minute (NY Time)
input int    InpFridayFlatNyHour   = 14;        // Friday early flatten hour (NY Time: 14:00 NY)
input int    InpFridayFlatNyMinute = 0;         // Friday early flatten minute (NY Time)
input int    InpHolidayFlatNyHour  = 12;        // US Early-Close Holiday flatten hour (NY Time: 12:30 NY)
input int    InpHolidayFlatNyMin   = 30;        // US Early-Close Holiday flatten minute (NY Time)
input int    InpPreNewsExitMin     = 5;         // Close news-sensitive AI pillars N min before USD High-Impact news

//--- Cross-Asset Symbols (7 Non-Expiring Live FxPro FX/Metals + 3 Mathematical Synthetics!)
input group "=== Cross-Asset Symbols (7 Live + Synthetics EURJPY/GBPJPY/GSR) ==="
input string InpSym_XAG            = "SILVER";  // Silver (auto-falls back to XAGUSD)
input string InpSym_EURUSD         = "EURUSD";  // EURUSD
input string InpSym_USDJPY         = "USDJPY";  // USDJPY
input string InpSym_USDCAD         = "USDCAD";  // USDCAD
input string InpSym_USDCHF         = "USDCHF";  // USDCHF
input string InpSym_AUDUSD         = "AUDUSD";  // AUDUSD
input string InpSym_GBPUSD         = "GBPUSD";  // GBPUSD

//--- Magic Numbers
input group "=== Magic Numbers ==="
input long   InpMagicBase          = 5101;      // Base Magic (5101..5119)

//--- Pillar Indices (18 Active Verified Champions + 1 Disabled Slot!)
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
#define PIL_V18  17
#define PIL_V19  18
#define NUM_PIL  19

#define MAX_PART_TRACK 64
#define MAX_PYR_TRACK  64
#define MAX_CL_REC     96

//--- Global Pillar Specs (Lever #2a: Fast Cooldown 15m + MaxDay+2!)
long   g_magic[NUM_PIL];
string g_pil_name[NUM_PIL] = {
   "P01_GlobalMacro", "P02_InstBO_L",     "P03_Round50_AI",    "P04_MACD_MetaAI",
   "P05_StructLvl",   "P06_Ext10d_Trail", "P07_AsiaSGE_AI",    "P08_DipH4_AI",
   "P09_Swarm_AI",    "P10_Round100_AI",  "P11_NarrowAsia_AI", "P12_VolSpike_AI",
   "P13_Squeeze_OFF", "P14_H1Keltner_AI", "P15_VWAPRec_AI",    "P16_Turtle5d_AI",
   "P17_Turtle20d",   "P18_H4Don18_AI",   "P19_H1Squeeze"
};
int g_pil_max_conc[NUM_PIL] = {1, 1, 2, 1, 2, 1, 1, 1, 1,  1, 1, 1, 1, 1, 1, 1, 1,  1, 1};
int g_pil_max_day[NUM_PIL]  = {1, 4, 5, 4, 5, 4, 4, 5, 5,  4, 4, 4, 4, 4, 4, 4, 4,  4, 4};
int g_pil_cd_min[NUM_PIL]   = {30, 15, 15, 15, 15, 15, 15, 15, 15,  15, 15, 15, 15, 15, 15, 15, 15,  15, 15};

ENUM_ORDER_TYPE_FILLING g_filling_mode = ORDER_FILLING_FOK;
double g_nan = 0.0;
double g_initial_balance = 0.0;
bool   g_is_tester = false;

//--- Cross-Asset Symbols (7 Live!)
string g_sym_xag = "", g_sym_eur = "", g_sym_jpy = "", g_sym_cad = "", g_sym_chf = "", g_sym_aud = "", g_sym_gbp = "";
bool   g_cross_ready = false;
bool   g_aud_ready = false, g_gbp_ready = false;

//--- Timing & Server-Day State
datetime g_last_bar_time    = 0;
long     g_bar_counter      = 0;
int      g_srv_day_key      = -1;
datetime g_srv_day_start    = 0;
double   g_day_start_equity = 0.0;
bool     g_daily_halted     = false;
int      g_port_trades_day  = 0;
int      g_pil_trades_day[NUM_PIL];
long     g_pil_last_entry_utc[NUM_PIL];
bool     g_ca1_fired_today  = false;

//--- Governor 30m Anti-Cluster History
long g_cl_utc[MAX_CL_REC];
int  g_cl_side[MAX_CL_REC];
int  g_cl_cnt = 0;

//--- Cached Completed D1 Indicators (Server Day)
bool   g_daily_valid    = false;
double g_datr           = 0.0;
double g_d_ema20        = 0.0;
double g_ret_5d         = 0.0;
double g_trend_cons_10d = 0.0;

bool   g_ca_daily_valid = false;
double g_dvol_gold = 0.0, g_dvol_xag = 0.0, g_dvol_eur = 0.0, g_dvol_jpy = 0.0;
double g_dvol_cad  = 0.0, g_dvol_chf = 0.0, g_dvol_aud = 0.0, g_dvol_gbp = 0.0;
double g_dvol_ejpy = 0.0, g_dvol_gjpy = 0.0, g_dvol_gsr = 0.0;
double g_gold_int_r1d = 0.0, g_gold_int_r5d = 0.0, g_iscore = 0.0, g_gsr_r1d = 0.0;

//--- Strictly Causal Incremental NY Session, Week, 10d, H4-Block & Asia State
int    g_ny_day_key = -1;
double g_ny_d_o = 0.0, g_ny_d_h = -1e18, g_ny_d_l = 1e18, g_ny_d_c = 0.0;
double g_pdh = 0.0, g_pdl = 0.0, g_pdc = 0.0, g_ny_prev_ret = 0.0;
bool   g_has_pd = false;
double g_ny_d1_atr = 0.0; int g_ny_d_cnt = 0;
double g_ny_vw_pv = 0.0, g_ny_vw_v = 0.0;

// Week H/L (P7)
double g_wk_h = -1e18, g_wk_l = 1e18, g_pwh = 0.0, g_pwl = 0.0;
bool   g_wk_has = false, g_has_pw = false;
int    g_last_ny_dow = -1; long g_last_ny_utc = -1;

// Asia (ny_mins < 480) & Asia Handover Return + SGE ORB (ny_mins 120..180)
double g_ash = -1e18, g_asl = 1e18; bool g_as_has = false;
double g_asia_close = 0.0; bool g_asia_has_c = false;
double g_asia_ret = 0.0;
double g_sge_hi = -1e18, g_sge_lo = 1e18; bool g_sge_has = false, g_sge_u_done = false, g_sge_d_done = false;

// NY H4 Block Level (P7)
long   g_b4_key = -1; double g_b4_h = -1e18, g_b4_l = 1e18; bool g_b4_has = false;
double g_prev_b4_h = 0.0, g_prev_b4_l = 0.0; bool g_has_prev_b4 = false;

// 20-Day NY Range Ring (20d Median Room + 5d/20d Expansion + 5d / 10d / 20d Turtle High/Low!)
double g_ny_rng_ring[20], g_d_hi_ring[20], g_d_lo_ring[20];
int    g_ny_rng_cnt = 0;
double g_ny_med20_rng = 0.0, g_atr_expand = 1.0;
double g_d5_h = 0.0, g_d5_l = 0.0, g_d10_h = 0.0, g_d10_l = 0.0, g_d20_h = 0.0, g_d20_l = 0.0;
bool   g_has_d5 = false, g_has_d10 = false, g_has_d20 = false;

// v5.04 Rolling Closed-Balance DD Shield state (zero floating-equity noise!)
double g_eq_peak = 0.0;
double g_alltime_bal_peak = 0.0;
double g_day_bal_hist[256];
int    g_day_bal_cnt = 0;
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
double g_m15_atr20 = 0.0, g_m15_box_hi = 0.0, g_m15_box_lo = 0.0, g_m15_prev_box_hi = 0.0, g_m15_prev_box_lo = 0.0;

long   g_h1_bucket = -1; double g_h1_o = 0.0, g_h1_h = -1e18, g_h1_l = 1e18, g_h1_c = 0.0; bool g_h1_has = false;
double g_h1_co = 0.0, g_h1_ch = 0.0, g_h1_cl = 0.0, g_h1_cc = 0.0;
double g_h1_last_c = 0.0, g_h1_atr24 = 0.0, g_h1_atr20 = 0.0, g_h1_ema20 = 0.0, g_h1_ema50 = 0.0, g_h1_abase = 0.0;
double g_h1_c_ring[20], g_h1_h_ring[12], g_h1_l_ring[12];
int    g_h1_cnt = 0, g_h1_sqz_run = 0, g_h1_prev_sqz = 0; bool g_h1_abase_init = false;
double g_h1_box_hi = 0.0, g_h1_box_lo = 0.0, g_h1_prev_box_hi = 0.0, g_h1_prev_box_lo = 0.0;
long   g_v19_dedup_p = -1000000000, g_v19_dedup_n = -1000000000;

long   g_h4_bucket = -1; double g_h4_h = -1e18, g_h4_l = 1e18, g_h4_c = 0.0; bool g_h4_has = false;
double g_h4_ema20 = 0.0, g_h4_ring[4], g_h4_ema50 = 0.0, g_h4_50ring[4]; int g_h4_cnt = 0;
double g_h4_h_ring[24], g_h4_l_ring[24];
double g_h4_ch_hi = 0.0, g_h4_ch_lo = 0.0, g_h4_prev_ch_hi = 0.0, g_h4_prev_ch_lo = 0.0;
bool   g_h4_has_ch = false, g_h4_has_prev_ch = false;
int    g_v18_prev_st = 0; bool g_v18_u_done = false, g_v18_d_done = false;

double g_m1_atr14 = 0.0, g_m1_prev_c = 0.0; int g_m1_atr_cnt = 0;
double g_sp_day_sum = 0.0; int g_sp_day_cnt = 0;
double g_sp_20d_ring[20]; int g_sp_20d_cnt = 0; double g_sp_20d_mean = 20.0;

//--- v5.03 Dedicated Live-Open Execution Spread Tracker (apples-to-apples w/ Ask-Bid!)
double g_exec_sp_day_sum = 0.0; int g_exec_sp_day_cnt = 0;
double g_exec_sp_ring[20]; int g_exec_sp_cnt = 0; double g_exec_sp_20d_mean = 0.0;
int    g_cur_ny_year = 2026;
long   g_cnt_blk_rel_sp = 0, g_cnt_blk_hard_sp = 0, g_cnt_blk_max_sl = 0, g_cnt_taper_tr = 0;
long   g_cnt_dd_shield_tr = 0, g_cnt_blk_dir = 0, g_cnt_blk_margin = 0;
string g_gv_prefix = ""; bool g_push_warned = false;
long   g_slip_cnt = 0, g_slip_warn_cnt = 0;
double g_slip_sum_pts = 0.0, g_slip_max_pts = 0.0, g_last_fill_slip_pts = 0.0;

//--- Causal Daily-Updated `side='left'` OOS Calibration Buffers (ALL 20 Heads!)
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
double g_v16_r_buf[], g_v16_r_srt[], g_v16_r_dp[]; int g_v16_r_yr = -1;
double g_v18_3_buf[], g_v18_3_srt[], g_v18_3_dp[]; int g_v18_3_yr = -1;

//--- P3a Trail, Unified 50% Partial+BE+Trail Tracker & Risk-Free BE Pyramiding Tracker!
ulong  g_p3a_ticket = 0; double g_p3a_init_sl = 0.0;
struct PartialTradeState
{
   ulong  ticket;
   long   magic;
   int    side;
   double entry_px;
   double init_sl;
   double tp1_px;
   bool   half_done;
   double best_px;
};
PartialTradeState g_part_pos[MAX_PART_TRACK];

struct PyrTrackState
{
   ulong  ticket;
   long   magic;
   int    side;
   double entry_px;
   double init_sl;
   bool   hit_1r;
   bool   be_moved;
};
PyrTrackState g_pyr_pos[MAX_PYR_TRACK];

//--- News Cache
long g_next_news_utc = 0, g_news_cache_utc = 0;

//+------------------------------------------------------------------+
//| Exact DST, NY Clock & US Holiday Helpers (100% Zero Overnights!) |
//+------------------------------------------------------------------+
int LastSundayDay(const int year, const int month)
{
   MqlDateTime d; ZeroMemory(d); d.year = year; d.mon = month; d.day = 31; d.hour = 12;
   TimeToStruct(StructToTime(d), d);
   return 31 - d.day_of_week;
}

int NthSundayDay(const int year, const int month, const int nth)
{
   MqlDateTime d; ZeroMemory(d); d.year = year; d.mon = month; d.day = 1; d.hour = 12;
   TimeToStruct(StructToTime(d), d);
   return 1 + ((7 - d.day_of_week) % 7) + 7 * (nth - 1);
}

bool IsEuDst(const datetime srv_t)
{
   MqlDateTime d; TimeToStruct(srv_t, d);
   if(d.mon < 3 || d.mon > 10) return false;
   if(d.mon > 3 && d.mon < 10) return true;
   if(d.mon == 3) { int ls = LastSundayDay(d.year, 3); return (d.day > ls) || (d.day == ls && d.hour >= 3); }
   int ls = LastSundayDay(d.year, 10);
   return (d.day < ls) || (d.day == ls && d.hour < 4);
}

bool IsUsDst(const long utc_s)
{
   MqlDateTime d; TimeToStruct((datetime)utc_s, d);
   if(d.mon < 3 || d.mon > 11) return false;
   if(d.mon > 3 && d.mon < 11) return true;
   if(d.mon == 3) { int s2 = NthSundayDay(d.year, 3, 2); return (d.day > s2) || (d.day == s2 && d.hour >= 7); }
   int s1 = NthSundayDay(d.year, 11, 1);
   return (d.day < s1) || (d.day == s1 && d.hour < 6);
}

void ServerToNYClock(const datetime srv_t, long &out_utc_s, int &out_ny_day_key,
                     int &out_ny_mod, int &out_ny_mins, int &out_utc_hr, int &out_py_dow, int &out_ny_year)
{
   long athens_off = IsEuDst(srv_t) ? 10800 : 7200;
   out_utc_s = (long)srv_t - athens_off;
   MqlDateTime du; TimeToStruct((datetime)out_utc_s, du);
   out_utc_hr = du.hour;

   long ny_off = IsUsDst(out_utc_s) ? -14400 : -18000;
   long ny_s   = out_utc_s + ny_off;
   MqlDateTime dny; TimeToStruct((datetime)ny_s, dny);
   out_ny_mod  = dny.hour * 60 + dny.min;
   out_ny_mins = (out_ny_mod - 18 * 60 + 1440) % 1440;

   MqlDateTime dsh; TimeToStruct((datetime)(ny_s + 21600), dsh);
   out_ny_day_key = dsh.year * 10000 + dsh.mon * 100 + dsh.day;
   out_ny_year    = dsh.year;
   out_py_dow     = (dsh.day_of_week == 0) ? 6 : (dsh.day_of_week - 1);
}

bool IsGoodFridayOrDayBefore(const int year, const int mon, const int day)
{
   int a = year % 19, b = year / 100, c = year % 100;
   int d = b / 4, e = b % 4, f = (b + 8) / 25, g = (b - f + 1) / 3;
   int h = (19 * a + b - d - g + 15) % 30;
   int i = c / 4, k = c % 4, l = (32 + 2 * e + 2 * i - h - k) % 7;
   int m = (a + 11 * h + 22 * l) / 451;
   int e_mon = (h + l - 7 * m + 114) / 31;
   int e_day = ((h + l - 7 * m + 114) % 31) + 1;

   MqlDateTime es; ZeroMemory(es); es.year = year; es.mon = e_mon; es.day = e_day; es.hour = 12;
   MqlDateTime cur; ZeroMemory(cur); cur.year = year; cur.mon = mon; cur.day = day; cur.hour = 12;
   long diff_d = ((long)StructToTime(es) - (long)StructToTime(cur)) / 86400;
   return (diff_d == 2 || diff_d == 3);
}

bool IsUsEarlyCloseHoliday(const int year, const int mon, const int day, const int py_dow)
{
   if((mon == 12 && (day == 24 || day == 25 || day == 31)) ||
      (mon == 7  && (day == 3  || day == 4)) ||
      (mon == 6  &&  day == 19)) return true;
   if(py_dow == 0)
   {
      if(mon == 1 && day >= 15 && day <= 21) return true;
      if(mon == 2 && day >= 15 && day <= 21) return true;
      if(mon == 5 && day >= 25)              return true;
      if(mon == 9 && day <= 7)               return true;
   }
   if(mon == 11 && day >= 22 && day <= 29 && (py_dow == 3 || py_dow == 4)) return true;
   if(IsGoodFridayOrDayBefore(year, mon, day)) return true;
   return false;
}

//+------------------------------------------------------------------+
//| Pre-News Lookup, Causal Calibration & Conviction Sizing          |
//+------------------------------------------------------------------+
long GetNextHistUsdNewsUtc(const long now_utc)
{
   int lo = 0, hi = ArraySize(g_usd_hi_utc);
   while(lo < hi)
   {
      int mid = (lo + hi) / 2;
      if(g_usd_hi_utc[mid] < now_utc) lo = mid + 1;
      else hi = mid;
   }
   return (lo < ArraySize(g_usd_hi_utc)) ? g_usd_hi_utc[lo] : 0;
}

long RefreshNextUsdHighNewsUtc(const long now_utc)
{
   if(g_is_tester) { g_next_news_utc = GetNextHistUsdNewsUtc(now_utc); return g_next_news_utc; }
   if(now_utc - g_news_cache_utc < 60 && g_next_news_utc > now_utc) return g_next_news_utc;
   g_news_cache_utc = now_utc;

   MqlCalendarValue vals[];
   long best = 0;
   datetime srv_now = TimeCurrent();
   if(CalendarValueHistory(vals, srv_now, srv_now + 86400, "US", "USD") > 0)
   {
      for(int i = 0; i < ArraySize(vals); i++)
      {
         MqlCalendarEvent ev;
         if(CalendarEventById(vals[i].event_id, ev) && ev.importance == CALENDAR_IMPORTANCE_HIGH)
         {
            long ev_utc = (long)vals[i].time - (IsEuDst(vals[i].time) ? 10800 : 7200);
            if(ev_utc >= now_utc && (best == 0 || ev_utc < best)) best = ev_utc;
         }
      }
   }
   g_next_news_utc = best;
   return best;
}

double CausalLeftPercentile(const double &sorted_buf[], const double val)
{
   int n = ArraySize(sorted_buf);
   if(n < 40) return 0.0;
   int lo = 0, hi = n;
   while(lo < hi)
   {
      int mid = (lo + hi) / 2;
      if(sorted_buf[mid] < val) lo = mid + 1;
      else hi = mid;
   }
   return (double)lo / (double)n;
}

void RollCalibrationDay(double &buf[], double &sorted_buf[], double &day_preds[], const int max_cap)
{
   int nd = ArraySize(day_preds);
   if(nd <= 0) return;
   int nb = ArraySize(buf), total = nb + nd;
   double merged[]; ArrayResize(merged, total);
   for(int i = 0; i < nb; i++) merged[i] = buf[i];
   for(int i = 0; i < nd; i++) merged[nb + i] = day_preds[i];
   int keep = (total > max_cap) ? max_cap : total, start = total - keep;
   ArrayResize(buf, keep); ArrayResize(sorted_buf, keep);
   for(int i = 0; i < keep; i++) { buf[i] = merged[start + i]; sorted_buf[i] = merged[start + i]; }
   ArraySort(sorted_buf);
   ArrayResize(day_preds, 0);
}

void AppendDayPred(double &day_preds[], const double v)
{
   int n = ArraySize(day_preds); ArrayResize(day_preds, n + 1); day_preds[n] = v;
}


//+------------------------------------------------------------------+
//| v5.04 Strictly Causal 17P Zero-PF Frequency-Parity Weights       |
//| Computed ONLY from prior-year trade counts (ZERO PF, ZERO 2026!) |
//+------------------------------------------------------------------+
double GetCausalFreqParityWeight(const int ny_year, const int pil_idx)
{
   if(pil_idx < 0 || pil_idx >= NUM_PIL) return 1.0;
   static const double w2021[NUM_PIL] = {
      0.9999, 1.2942, 0.9151, 1.1318, 0.9208, 1.1019, 1.0558, 0.8225, 0.9366,
      1.3048, 1.3048, 1.3048, 1.0000, 0.9009, 1.1996, 1.1857, 1.1791, 1.0000, 0.9609
   };
   static const double w2022[NUM_PIL] = {
      0.9914, 1.3067, 0.9219, 1.0410, 0.8893, 1.0429, 1.1480, 0.8223, 1.0546,
      1.2790, 1.3559, 1.3559, 1.0000, 0.9091, 1.2106, 1.0546, 1.1419, 1.0000, 1.0627
   };
   static const double w2023[NUM_PIL] = {
      0.9968, 1.3354, 0.9075, 1.0214, 0.8791, 1.0259, 1.1902, 0.8202, 1.0845,
      1.2843, 1.3570, 1.3570, 1.0000, 0.9382, 1.2572, 1.0830, 1.1247, 1.0000, 1.0845
   };
   static const double w2024[NUM_PIL] = {
      0.9922, 1.3367, 0.9228, 1.0321, 0.8534, 1.0020, 1.2462, 0.8170, 1.1005,
      1.3239, 1.3564, 1.3564, 1.0000, 0.9609, 1.2439, 1.1120, 1.1043, 1.0000, 1.1018
   };
   static const double w2025[NUM_PIL] = {
      0.9809, 1.3483, 0.9062, 1.0089, 0.8615, 0.9999, 1.1936, 0.8229, 1.0581,
      1.3144, 1.3545, 1.3545, 1.0000, 0.9849, 1.1952, 1.1385, 1.1063, 1.0000, 1.0640
   };
   // 2026+ permanently locked to strictly <= 2025-12-31 counts (ZERO 2026 peeking!)
   static const double w2026[NUM_PIL] = {
      0.9810, 1.3533, 0.8736, 1.0111, 0.8721, 1.0019, 1.1309, 0.8358, 1.0397,
      1.2828, 1.3533, 1.3533, 1.0000, 1.0175, 1.1441, 1.1655, 1.1049, 1.0000, 1.0321
   };
   if(ny_year <= 2020) return 1.0;
   if(ny_year == 2021) return w2021[pil_idx];
   if(ny_year == 2022) return w2022[pil_idx];
   if(ny_year == 2023) return w2023[pil_idx];
   if(ny_year == 2024) return w2024[pil_idx];
   if(ny_year == 2025) return w2025[pil_idx];
   return w2026[pil_idx];
}

double CalcConvictionMult(const double pct, const double thresh)
{
   if(!InpConvictionSizing) return 1.0;
   double span = MathMax(1.0 - thresh, 0.05);
   double rel = MathMax(0.0, MathMin(1.0, (pct - thresh) / span));
   if(rel < 0.30)  return 0.70;
   if(rel >= 0.70) return 1.30;
   return 1.00;
}

bool PassVG28(const double close_px)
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
}

//+------------------------------------------------------------------+
//| Track-4 VPS Persistence (GlobalVariables) & Mobile Push Alerts   |
//+------------------------------------------------------------------+
void NotifyPush(const string msg)
{
   if(g_is_tester || !InpEnablePushAlerts) return;
   if(!TerminalInfoInteger(TERMINAL_NOTIFICATIONS_ENABLED))
   {
      if(!g_push_warned)
      {
         Print("[PUSH] Enable MetaQuotes ID in MT5 Tools -> Options -> Notifications to receive mobile alerts.");
         g_push_warned = true;
      }
      return;
   }
   SendNotification(msg);
}

void GvSavePartialTicket(const int k)
{
   if(g_is_tester || !InpPersistState || k < 0 || k >= MAX_PART_TRACK) return;
   ulong tk = g_part_pos[k].ticket;
   if(tk == 0 || StringLen(g_gv_prefix) == 0) return;
   string p = g_gv_prefix + StringFormat("PT_%I64u_", tk);
   GlobalVariableSet(p + "MG", (double)g_part_pos[k].magic);
   GlobalVariableSet(p + "SD", (double)g_part_pos[k].side);
   GlobalVariableSet(p + "OP", g_part_pos[k].entry_px);
   GlobalVariableSet(p + "SL", g_part_pos[k].init_sl);
   GlobalVariableSet(p + "T1", g_part_pos[k].tp1_px);
   GlobalVariableSet(p + "HD", g_part_pos[k].half_done ? 1.0 : 0.0);
   GlobalVariableSet(p + "BP", g_part_pos[k].best_px);
}

void GvClearPartialTicket(const ulong tk)
{
   if(g_is_tester || tk == 0 || StringLen(g_gv_prefix) == 0) return;
   string p = g_gv_prefix + StringFormat("PT_%I64u_", tk);
   GlobalVariableDel(p + "MG"); GlobalVariableDel(p + "SD"); GlobalVariableDel(p + "OP");
   GlobalVariableDel(p + "SL"); GlobalVariableDel(p + "T1"); GlobalVariableDel(p + "HD"); GlobalVariableDel(p + "BP");
}

void GvSavePyrTicket(const int k)
{
   if(g_is_tester || !InpPersistState || k < 0 || k >= MAX_PYR_TRACK) return;
   ulong tk = g_pyr_pos[k].ticket;
   if(tk == 0 || StringLen(g_gv_prefix) == 0) return;
   string p = g_gv_prefix + StringFormat("PY_%I64u_", tk);
   GlobalVariableSet(p + "MG", (double)g_pyr_pos[k].magic);
   GlobalVariableSet(p + "SD", (double)g_pyr_pos[k].side);
   GlobalVariableSet(p + "OP", g_pyr_pos[k].entry_px);
   GlobalVariableSet(p + "SL", g_pyr_pos[k].init_sl);
   GlobalVariableSet(p + "H1", g_pyr_pos[k].hit_1r ? 1.0 : 0.0);
   GlobalVariableSet(p + "BE", g_pyr_pos[k].be_moved ? 1.0 : 0.0);
}

void GvClearPyrTicket(const ulong tk)
{
   if(g_is_tester || tk == 0 || StringLen(g_gv_prefix) == 0) return;
   string p = g_gv_prefix + StringFormat("PY_%I64u_", tk);
   GlobalVariableDel(p + "MG"); GlobalVariableDel(p + "SD"); GlobalVariableDel(p + "OP");
   GlobalVariableDel(p + "SL"); GlobalVariableDel(p + "H1"); GlobalVariableDel(p + "BE");
}

void GvSaveCoreState(const bool flush_now = false)
{
   if(g_is_tester || !InpPersistState || StringLen(g_gv_prefix) == 0) return;
   GlobalVariableSet(g_gv_prefix + "SRV_DAY",  (double)g_srv_day_key);
   GlobalVariableSet(g_gv_prefix + "DAY_EQ",   g_day_start_equity);
   GlobalVariableSet(g_gv_prefix + "HALTED",   g_daily_halted ? 1.0 : 0.0);
   GlobalVariableSet(g_gv_prefix + "PORT_TR",  (double)g_port_trades_day);
   GlobalVariableSet(g_gv_prefix + "CA1_DONE", g_ca1_fired_today ? 1.0 : 0.0);
   for(int k = 0; k < NUM_PIL; k++)
   {
      GlobalVariableSet(g_gv_prefix + StringFormat("PTR_%d", k), (double)g_pil_trades_day[k]);
      GlobalVariableSet(g_gv_prefix + StringFormat("PLU_%d", k), (double)g_pil_last_entry_utc[k]);
   }
   // Rolling 60d Closed-Balance Peak Shield history
   int bcnt = MathMin(g_day_bal_cnt, 256);
   GlobalVariableSet(g_gv_prefix + "BAL_CNT",  (double)bcnt);
   GlobalVariableSet(g_gv_prefix + "BAL_ATPK", g_alltime_bal_peak);
   GlobalVariableSet(g_gv_prefix + "EQ_PEAK",  g_eq_peak);
   GlobalVariableSet(g_gv_prefix + "DD_THROT", g_dd_throttled ? 1.0 : 0.0);
   for(int j = 0; j < bcnt; j++)
      GlobalVariableSet(g_gv_prefix + StringFormat("BH_%d", j), g_day_bal_hist[j]);

   // 20d Live Execution Spread baseline
   GlobalVariableSet(g_gv_prefix + "SP_CNT",  (double)g_exec_sp_cnt);
   GlobalVariableSet(g_gv_prefix + "SP_MEAN", g_exec_sp_20d_mean);
   int scnt = MathMin(g_exec_sp_cnt, 20);
   for(int j = 0; j < scnt; j++)
      GlobalVariableSet(g_gv_prefix + StringFormat("SR_%d", j), g_exec_sp_ring[j]);

   if(flush_now) GlobalVariablesFlush();
}

void GvCleanupClosedTicketVars()
{
   if(g_is_tester || StringLen(g_gv_prefix) == 0) return;
   string p_pt = g_gv_prefix + "PT_";
   string p_py = g_gv_prefix + "PY_";
   int len_pt = StringLen(p_pt), len_py = StringLen(p_py);
   for(int i = GlobalVariablesTotal() - 1; i >= 0; i--)
   {
      string nm = GlobalVariableName(i);
      bool is_pt = (StringFind(nm, p_pt) == 0);
      bool is_py = (!is_pt && StringFind(nm, p_py) == 0);
      if(!is_pt && !is_py) continue;
      string rest = StringSubstr(nm, is_pt ? len_pt : len_py);
      int us = StringFind(rest, "_");
      if(us <= 0) continue;
      ulong tk = (ulong)StringToInteger(StringSubstr(rest, 0, us));
      if(tk == 0 || !PositionSelectByTicket(tk)) GlobalVariableDel(nm);
   }
}

bool IsPartialManagedPillar(const int pil_idx)
{
   if(pil_idx == PIL_P9 || pil_idx == PIL_V16 || pil_idx == PIL_V17) return true;
   if(InpUseOptExits && (pil_idx == PIL_V11 || pil_idx == PIL_V15)) return true;
   if(pil_idx == PIL_P5 && !InpP03UseEodRunner) return true;
   return false;
}

void GvRestoreLiveState(const datetime now_t)
{
   if(g_is_tester || !InpPersistState || StringLen(g_gv_prefix) == 0) return;

   // 1. Restore Rolling Closed-Balance Peak DD Shield history
   int bcnt = 0;
   if(GlobalVariableCheck(g_gv_prefix + "BAL_CNT"))
   {
      bcnt = MathMax(0, MathMin((int)GlobalVariableGet(g_gv_prefix + "BAL_CNT"), 256));
      if(bcnt > 0)
      {
         for(int j = 0; j < bcnt; j++)
         {
            string kn = g_gv_prefix + StringFormat("BH_%d", j);
            g_day_bal_hist[j] = GlobalVariableCheck(kn) ? GlobalVariableGet(kn) : g_initial_balance;
         }
         g_day_bal_cnt = bcnt;
         double atpk = GlobalVariableGet(g_gv_prefix + "BAL_ATPK");
         if(atpk > g_alltime_bal_peak) g_alltime_bal_peak = atpk;
         double epk = GlobalVariableGet(g_gv_prefix + "EQ_PEAK");
         if(epk > 1.0) g_eq_peak = epk;
         g_dd_throttled = (GlobalVariableGet(g_gv_prefix + "DD_THROT") > 0.5);
      }
   }

   // 2. Restore 20d Live Execution Spread baseline
   if(GlobalVariableCheck(g_gv_prefix + "SP_CNT"))
   {
      int sc = MathMax(0, (int)GlobalVariableGet(g_gv_prefix + "SP_CNT"));
      double sm = GlobalVariableGet(g_gv_prefix + "SP_MEAN");
      if(sc > 0 && sm >= 5.0)
      {
         g_exec_sp_cnt = sc; g_exec_sp_20d_mean = sm;
         int kr = MathMin(sc, 20);
         for(int j = 0; j < kr; j++)
         {
            string kn = g_gv_prefix + StringFormat("SR_%d", j);
            g_exec_sp_ring[j] = GlobalVariableCheck(kn) ? GlobalVariableGet(kn) : sm;
         }
      }
   }

   // 3. Restore current server-day counters if restarting mid-day
   MqlDateTime dt; TimeToStruct(now_t, dt);
   int cur_srv_day = dt.year * 10000 + dt.mon * 100 + dt.day;
   datetime cur_srv_start = now_t - (dt.hour * 3600 + dt.min * 60 + dt.sec);
   if(GlobalVariableCheck(g_gv_prefix + "SRV_DAY") && (int)GlobalVariableGet(g_gv_prefix + "SRV_DAY") == cur_srv_day)
   {
      g_srv_day_key = cur_srv_day;
      g_srv_day_start = cur_srv_start;
      double eq = GlobalVariableGet(g_gv_prefix + "DAY_EQ");
      if(eq > 1.0) g_day_start_equity = eq;
      g_daily_halted    = (GlobalVariableGet(g_gv_prefix + "HALTED") > 0.5);
      g_port_trades_day = (int)GlobalVariableGet(g_gv_prefix + "PORT_TR");
      g_ca1_fired_today = (GlobalVariableGet(g_gv_prefix + "CA1_DONE") > 0.5);
      for(int k = 0; k < NUM_PIL; k++)
      {
         string kt = g_gv_prefix + StringFormat("PTR_%d", k);
         string ku = g_gv_prefix + StringFormat("PLU_%d", k);
         if(GlobalVariableCheck(kt)) g_pil_trades_day[k] = (int)GlobalVariableGet(kt);
         if(GlobalVariableCheck(ku)) g_pil_last_entry_utc[k] = (long)GlobalVariableGet(ku);
      }
   }

   // 4. Re-attach ALL live open positions into Partial+BE and BE-Pyramid trackers!
   int rest_part = 0, rest_pyr = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong tk = PositionGetTicket(i);
      if(tk == 0 || PositionGetString(POSITION_SYMBOL) != _Symbol) continue;
      long mg = PositionGetInteger(POSITION_MAGIC);
      int idx = MagicToPillar(mg);
      if(idx < 0) continue;

      int sd = (PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY) ? 1 : -1;
      double op = PositionGetDouble(POSITION_PRICE_OPEN), sl = PositionGetDouble(POSITION_SL);
      double est_sld = (sl > 0.0 && MathAbs(op - sl) > 1.0) ? MathAbs(op - sl) : MathMax(1.25 * g_h1_atr24, 5.0);

      // Re-attach Partial+BE tracker
      string pp = g_gv_prefix + StringFormat("PT_%I64u_", tk);
      if(GlobalVariableCheck(pp + "SL") || IsPartialManagedPillar(idx))
      {
         for(int k = 0; k < MAX_PART_TRACK; k++)
         {
            if(g_part_pos[k].ticket == 0)
            {
               g_part_pos[k].ticket    = tk;
               g_part_pos[k].magic     = mg;
               g_part_pos[k].side      = sd;
               g_part_pos[k].entry_px  = GlobalVariableCheck(pp + "OP") ? GlobalVariableGet(pp + "OP") : op;
               g_part_pos[k].init_sl   = GlobalVariableCheck(pp + "SL") ? GlobalVariableGet(pp + "SL") : est_sld;
               g_part_pos[k].tp1_px    = GlobalVariableCheck(pp + "T1") ? GlobalVariableGet(pp + "T1")
                                         : ((sd == 1) ? (op + g_part_pos[k].init_sl * InpPartialTp1Mult) : (op - g_part_pos[k].init_sl * InpPartialTp1Mult));
               bool sl_past_be = (sd == 1) ? (sl >= op) : (sl > 0.0 && sl <= op);
               g_part_pos[k].half_done = GlobalVariableCheck(pp + "HD") ? (GlobalVariableGet(pp + "HD") > 0.5) : sl_past_be;
               g_part_pos[k].best_px   = GlobalVariableCheck(pp + "BP") ? GlobalVariableGet(pp + "BP") : op;
               rest_part++;
               break;
            }
         }
      }

      // Re-attach BE Pyramid tracker
      string py = g_gv_prefix + StringFormat("PY_%I64u_", tk);
      for(int k = 0; k < MAX_PYR_TRACK; k++)
      {
         if(g_pyr_pos[k].ticket == 0)
         {
            g_pyr_pos[k].ticket   = tk;
            g_pyr_pos[k].magic    = mg;
            g_pyr_pos[k].side     = sd;
            g_pyr_pos[k].entry_px = GlobalVariableCheck(py + "OP") ? GlobalVariableGet(py + "OP") : op;
            g_pyr_pos[k].init_sl  = GlobalVariableCheck(py + "SL") ? GlobalVariableGet(py + "SL") : est_sld;
            g_pyr_pos[k].hit_1r   = GlobalVariableCheck(py + "H1") ? (GlobalVariableGet(py + "H1") > 0.5) : false;
            g_pyr_pos[k].be_moved = GlobalVariableCheck(py + "BE") ? (GlobalVariableGet(py + "BE") > 0.5) : false;
            rest_pyr++;
            break;
         }
      }
   }

   GvCleanupClosedTicketVars();
   PrintFormat("[VPS RESTORE] Prefix=%s | BalHist=%dd (Shield=%d, Peak=%.2f) | 20dSp=%.1fpt | DayTr=%d Halted=%d | Reattached Part=%d Pyr=%d",
               g_gv_prefix, bcnt, (int)g_dd_throttled, g_eq_peak, g_exec_sp_20d_mean, g_port_trades_day, (int)g_daily_halted, rest_part, rest_pyr);
}

//+------------------------------------------------------------------+
//| Native OrderSend & Position Management                           |
//+------------------------------------------------------------------+
ENUM_ORDER_TYPE_FILLING DetectBestFillingMode(const string sym)
{
   long f = SymbolInfoInteger(sym, SYMBOL_FILLING_MODE);
   if((f & SYMBOL_FILLING_FOK) != 0) return ORDER_FILLING_FOK;
   if((f & SYMBOL_FILLING_IOC) != 0) return ORDER_FILLING_IOC;
   return ORDER_FILLING_RETURN;
}

int MagicToPillar(const long magic)
{
   for(int k = 0; k < NUM_PIL; k++) if(g_magic[k] == magic) return k;
   return -1;
}

bool IsNewsSensitivePillar(const int idx)
{
   return (idx == PIL_P5 || idx == PIL_P7 || idx == PIL_P12 || idx == PIL_P13 || idx >= PIL_V10);
}

int CountOpenForPillar(const int pil_idx)
{
   long mg = g_magic[pil_idx]; int cnt = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong tk = PositionGetTicket(i);
      if(tk != 0 && PositionGetString(POSITION_SYMBOL) == _Symbol && PositionGetInteger(POSITION_MAGIC) == mg) cnt++;
   }
   return cnt;
}

ulong FindFirstOpenForPillar(const int pil_idx)
{
   long mg = g_magic[pil_idx];
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong tk = PositionGetTicket(i);
      if(tk != 0 && PositionGetString(POSITION_SYMBOL) == _Symbol && PositionGetInteger(POSITION_MAGIC) == mg) return tk;
   }
   return 0;
}

bool SendMarketOrder(const long magic, const int side, const double lots,
                     const double sl_px, const double tp_px, const string comment)
{
   MqlTradeRequest req; MqlTradeResult res;
   ZeroMemory(req); ZeroMemory(res);
   double req_px = (side == 1) ? SymbolInfoDouble(_Symbol, SYMBOL_ASK) : SymbolInfoDouble(_Symbol, SYMBOL_BID);
   req.action = TRADE_ACTION_DEAL; req.symbol = _Symbol; req.volume = lots;
   req.type   = (side == 1) ? ORDER_TYPE_BUY : ORDER_TYPE_SELL;
   req.price  = req_px;
   req.sl = sl_px; req.tp = tp_px; req.deviation = InpSlippagePts;
   req.magic = magic; req.comment = comment;
   req.type_filling = g_filling_mode; req.type_time = ORDER_TIME_GTC;
   bool sent = OrderSend(req, res);
   bool ok = (sent && (res.retcode == TRADE_RETCODE_DONE || res.retcode == TRADE_RETCODE_PLACED));
   g_last_fill_slip_pts = 0.0;
   if(ok && _Point > 0.0)
   {
      double fill_px = res.price;
      if(fill_px <= 0.0 && res.deal > 0 && HistoryDealSelect(res.deal))
         fill_px = HistoryDealGetDouble(res.deal, DEAL_PRICE);
      if(fill_px > 0.0 && req_px > 0.0)
      {
         double adv_pts = ((side == 1) ? (fill_px - req_px) : (req_px - fill_px)) / _Point;
         g_last_fill_slip_pts = adv_pts;
         g_slip_cnt++; g_slip_sum_pts += adv_pts;
         if(adv_pts > g_slip_max_pts) g_slip_max_pts = adv_pts;
         if(!g_is_tester && InpSlipWarnPts > 0.0 && adv_pts > InpSlipWarnPts)
         {
            g_slip_warn_cnt++;
            string sw = StringFormat("[SLIP WARN] %s %s slip=+%.1fpt (req=%.2f fill=%.2f)", comment, (side == 1 ? "BUY" : "SELL"), adv_pts, req_px, fill_px);
            Print(sw); NotifyPush(sw);
         }
      }
   }
   return ok;
}

bool ModifyPositionSL(const ulong ticket, const long magic, const double new_sl, const double cur_tp)
{
   MqlTradeRequest req; MqlTradeResult res;
   ZeroMemory(req); ZeroMemory(res);
   req.action = TRADE_ACTION_SLTP; req.position = ticket; req.symbol = _Symbol;
   req.sl = new_sl; req.tp = cur_tp; req.magic = magic;
   bool sent = OrderSend(req, res);
   return (sent && (res.retcode == TRADE_RETCODE_DONE || res.retcode == TRADE_RETCODE_NO_CHANGES));
}

bool CloseVolumeByTicket(const ulong ticket, const long magic, const double close_vol)
{
   if(!PositionSelectByTicket(ticket)) return false;
   long pt = PositionGetInteger(POSITION_TYPE);
   double cur_vol = PositionGetDouble(POSITION_VOLUME);
   double vol = (close_vol > 0.0 && close_vol < cur_vol) ? close_vol : cur_vol;

   MqlTradeRequest req; MqlTradeResult res;
   ZeroMemory(req); ZeroMemory(res);
   req.action = TRADE_ACTION_DEAL; req.position = ticket; req.symbol = _Symbol; req.volume = vol;
   req.type   = (pt == POSITION_TYPE_BUY) ? ORDER_TYPE_SELL : ORDER_TYPE_BUY;
   req.price  = (pt == POSITION_TYPE_BUY) ? SymbolInfoDouble(_Symbol, SYMBOL_BID) : SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   req.deviation = InpSlippagePts; req.magic = magic;
   req.type_filling = g_filling_mode; req.type_time = ORDER_TIME_GTC;
   bool sent = OrderSend(req, res);
   return (sent && (res.retcode == TRADE_RETCODE_DONE || res.retcode == TRADE_RETCODE_PLACED));
}

void FlattenPositions(const bool only_news_pillars, const string reason)
{
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong tk = PositionGetTicket(i);
      if(tk == 0 || PositionGetString(POSITION_SYMBOL) != _Symbol) continue;
      long mg = PositionGetInteger(POSITION_MAGIC);
      int idx = MagicToPillar(mg);
      if(idx < 0) continue;
      if(only_news_pillars && !IsNewsSensitivePillar(idx)) continue;
      if(CloseVolumeByTicket(tk, mg, 0.0) && InpVerboseLog)
         PrintFormat("[%s] Flattened #%I64u (%s)", g_pil_name[idx], tk, reason);
   }
}

//+------------------------------------------------------------------+
//| Cross-Asset Resolution & Causal Returns (7 Live + 3 Synthetics)  |
//+------------------------------------------------------------------+
string ResolveSymbol(const string primary, const string alt1, const string alt2)
{
   string cands[3]; cands[0] = primary; cands[1] = alt1; cands[2] = alt2;
   for(int k = 0; k < 3; k++)
      if(StringLen(cands[k]) > 0 && SymbolSelect(cands[k], true)) return cands[k];
   int total = SymbolsTotal(false); string best = ""; int best_len = 9999;
   for(int i = 0; i < total; i++)
   {
      string s = SymbolName(i, false), su = s; StringToUpper(su);
      for(int k = 0; k < 3; k++)
      {
         if(StringLen(cands[k]) == 0) continue;
         string cu = cands[k]; StringToUpper(cu);
         if(StringFind(su, cu) == 0 && StringLen(s) < best_len) { best = s; best_len = StringLen(s); }
      }
   }
   return (StringLen(best) > 0 && SymbolSelect(best, true)) ? best : "";
}

bool ComputeAssetDailyStats(const string sym, const datetime cur_day_start,
                            double &out_dvol, double &out_r1d, double &out_r5d)
{
   MqlRates d1[]; ArraySetAsSeries(d1, false);
   int raw_cnt = CopyRates(sym, PERIOD_D1, 0, 125, d1);
   if(raw_cnt < 25) return false;
   int cnt = raw_cnt;
   while(cnt > 0 && d1[cnt - 1].time >= cur_day_start) cnt--;
   if(cnt < 25) return false;

   double vol_ema = 0.0; bool has_vol = false;
   for(int k = 0; k < cnt; k++)
   {
      double c = d1[k].close;
      if(c <= 0.0) continue;
      double dr = (d1[k].high - d1[k].low) / c;
      if(dr > 1e-6) { vol_ema = has_vol ? (vol_ema + (dr - vol_ema) / 14.0) : dr; has_vol = true; }
   }
   if(!has_vol || vol_ema <= 1e-6) return false;
   double c1 = d1[cnt - 1].close, c2 = d1[cnt - 2].close, c6 = d1[cnt - 6].close;
   if(c1 <= 0.0 || c2 <= 0.0 || c6 <= 0.0) return false;
   out_dvol = vol_ema; out_r1d = ((c1 / c2) - 1.0) / vol_ema; out_r5d = ((c1 / c6) - 1.0) / vol_ema;
   return true;
}

bool ComputeSynthDailyStats(const string symA, const string symB, const bool is_mul,
                            const datetime cur_day_start, double &out_dvol, double &out_r1d)
{
   // Exact strictly-backward synchronized H1-built daily high/low/close of (A*B or A/B) — zero 2.5x D1 vol error!
   MqlRates ha[], hb[];
   ArraySetAsSeries(ha, false); ArraySetAsSeries(hb, false);
   int na = CopyRates(symA, PERIOD_H1, 0, 960, ha);
   int nb = CopyRates(symB, PERIOD_H1, 0, 1020, hb);
   if(na < 100 || nb < 100) return false;
   while(na > 0 && ha[na - 1].time >= cur_day_start) na--;
   while(nb > 0 && hb[nb - 1].time >= cur_day_start) nb--;
   if(na < 100 || nb < 100) return false;

   double vol_ema = 0.0; bool has_vol = false;
   int cur_dk = -1; double dh = -1e18, dl = 1e18, dc = 0.0;
   double prev_dc = 0.0, last_dc = 0.0;
   int jb = 0;

   for(int k = 0; k < na; k++)
   {
      datetime ta = ha[k].time;
      while(jb + 1 < nb && hb[jb + 1].time <= ta) jb++;
      if(hb[jb].time > ta || (ta - hb[jb].time) > 86400 * 4) continue;

      double ca = ha[k].close, cb = hb[jb].close;
      if(ca <= 0.0 || cb <= 0.0) continue;
      double pc = is_mul ? (ca * cb) : (ca / cb);
      double po = pc;
      if(hb[jb].time == ta && ha[k].open > 0.0 && hb[jb].open > 0.0)
         po = is_mul ? (ha[k].open * hb[jb].open) : (ha[k].open / hb[jb].open);

      MqlDateTime dt; TimeToStruct(ta, dt);
      int dk = dt.year * 10000 + dt.mon * 100 + dt.day;
      if(dk != cur_dk)
      {
         if(cur_dk > 0 && dc > 0.0 && dh > dl)
         {
            double dr = (dh - dl) / dc;
            if(dr > 1e-6) { vol_ema = has_vol ? (vol_ema + (dr - vol_ema) / 14.0) : dr; has_vol = true; }
            prev_dc = last_dc; last_dc = dc;
         }
         cur_dk = dk; dh = MathMax(po, pc); dl = MathMin(po, pc); dc = pc;
      }
      else
      {
         double hi_p = MathMax(po, pc), lo_p = MathMin(po, pc);
         if(hi_p > dh) dh = hi_p;
         if(lo_p < dl) dl = lo_p;
         dc = pc;
      }
   }
   if(cur_dk > 0 && dc > 0.0 && dh > dl)
   {
      double dr = (dh - dl) / dc;
      if(dr > 1e-6) { vol_ema = has_vol ? (vol_ema + (dr - vol_ema) / 14.0) : dr; has_vol = true; }
      prev_dc = last_dc; last_dc = dc;
   }
   if(!has_vol || vol_ema <= 1e-6 || prev_dc <= 0.0 || last_dc <= 0.0) return false;
   out_dvol = vol_ema;
   out_r1d = ((last_dc / prev_dc) - 1.0) / vol_ema;
   return true;
}

bool GetBackwardCloseM1(const string sym, const datetime target_t, double &out_close)
{
   int idx = iBarShift(sym, PERIOD_M1, target_t, false);
   if(idx < 0) return false;
   int bars = iBars(sym, PERIOD_M1);
   datetime bt = iTime(sym, PERIOD_M1, idx);
   while(bt > target_t && idx + 1 < bars) { idx++; bt = iTime(sym, PERIOD_M1, idx); }
   if(bt == 0 || bt > target_t || (target_t - bt) > 86400 * 4) return false;
   double c = iClose(sym, PERIOD_M1, idx);
   if(c <= 0.0) return false;
   out_close = c; return true;
}

bool ComputeAssetRet(const string sym, const double dvol, const datetime t_now, const datetime t_prev, double &out_r)
{
   if(dvol <= 1e-6) return false;
   double p0 = 0.0, p1 = 0.0;
   if(!GetBackwardCloseM1(sym, t_now, p1) || !GetBackwardCloseM1(sym, t_prev, p0) || p0 <= 0.0) return false;
   out_r = ((p1 / p0) - 1.0) / dvol; return true;
}

struct LiveCrossSnap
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
   }

   // 15m returns (XAG + 6-currency USD basket with graceful weight renormalization!)
   if(GetBackwardCloseM1(g_sym_xag, t15, x15) && x15 > 0.0) sn.xag15 = ((x0 / x15) - 1.0) / g_dvol_xag;
   double num = 0.0, den = 0.0;
   if(GetBackwardCloseM1(g_sym_eur, t15, e15) && e15 > 0.0) { num += -0.52 * (((e0 / e15) - 1.0) / g_dvol_eur); den += 0.52; }
   if(GetBackwardCloseM1(g_sym_jpy, t15, j15) && j15 > 0.0) { num +=  0.14 * (((j0 / j15) - 1.0) / g_dvol_jpy); den += 0.14; }
   if(has_g0 && GetBackwardCloseM1(g_sym_gbp, t15, g15) && g15 > 0.0) { num += -0.12 * (((g0 / g15) - 1.0) / g_dvol_gbp); den += 0.12; }
   if(GetBackwardCloseM1(g_sym_cad, t15, c15) && c15 > 0.0) { num +=  0.09 * (((c0 / c15) - 1.0) / g_dvol_cad); den += 0.09; }
   if(has_a0 && GetBackwardCloseM1(g_sym_aud, t15, a15) && a15 > 0.0) { num += -0.08 * (((a0 / a15) - 1.0) / g_dvol_aud); den += 0.08; }
   if(GetBackwardCloseM1(g_sym_chf, t15, f15) && f15 > 0.0) { num +=  0.05 * (((f0 / f15) - 1.0) / g_dvol_chf); den += 0.05; }
   if(den >= 0.50) sn.usd6_15 = num / den;
}

void RefreshDailyIndicators()
{
   g_daily_valid = false; g_ca_daily_valid = false;
   MqlRates d1[]; ArraySetAsSeries(d1, false);
   int raw_cnt = CopyRates(_Symbol, PERIOD_D1, 0, 125, d1);
   if(raw_cnt < 25) return;
   int cnt = raw_cnt;
   while(cnt > 0 && d1[cnt - 1].time >= g_srv_day_start) cnt--;
   if(cnt < 25) return;

   double datr = d1[0].high - d1[0].low, ema20 = d1[0].close;
   for(int k = 1; k < cnt; k++)
   {
      double pc = d1[k - 1].close;
      double tr = MathMax(d1[k].high - d1[k].low, MathMax(MathAbs(d1[k].high - pc), MathAbs(d1[k].low - pc)));
      datr  = datr + (tr - datr) / 14.0;
      ema20 = (2.0 / 21.0) * d1[k].close + (19.0 / 21.0) * ema20;
   }
   if(datr <= 1e-9) return;
   double c_last = d1[cnt - 1].close, c_5 = d1[cnt - 6].close, c_10 = d1[cnt - 11].close;
   double abs_sum = 0.0;
   for(int k = 1; k <= 10; k++) abs_sum += MathAbs(d1[cnt - k].close - d1[cnt - k - 1].close);

   g_datr = datr; g_d_ema20 = ema20;
   g_ret_5d = (c_last - c_5) / datr;
   g_trend_cons_10d = (abs_sum > 1e-9) ? ((c_last - c_10) / abs_sum) : 0.0;
   g_daily_valid = true;

   // Bootstrap NY 20d range ring, 10d high/low, 5d/20d expansion, PDH/PDL on startup!
   if(g_ny_d_cnt < 20)
   {
      g_ny_d1_atr = datr; g_pdh = d1[cnt - 1].high; g_pdl = d1[cnt - 1].low; g_pdc = c_last;
      g_ny_prev_ret = d1[cnt - 1].close - d1[cnt - 1].open; g_has_pd = true; g_ny_d_cnt = 20;
      int nr = MathMin(20, cnt); double tmp[]; ArrayResize(tmp, nr);
      double s20 = 0.0, s5 = 0.0, h5 = -1e18, l5 = 1e18, h10 = -1e18, l10 = 1e18, h20 = -1e18, l20 = 1e18;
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
      if(nr >= 20) { g_d20_h = h20; g_d20_l = l20; g_has_d20 = true; }
      // Also bootstrap PWH/PWL from prior 5 days if not yet rolled
      if(!g_has_pw && cnt >= 6)
      {
         double wh = -1e18, wl = 1e18;
         for(int k = 1; k <= 5; k++) { if(d1[cnt - k].high > wh) wh = d1[cnt - k].high; if(d1[cnt - k].low < wl) wl = d1[cnt - k].low; }
         g_pwh = wh; g_pwl = wl; g_has_pw = true;
      }
   }

   if(g_cross_ready)
   {
      double xr1, xr5, sr1, sr5, er1, er5, jr1, jr5, cr1, cr5, fr1, fr5, ar1, ar5, gr1, gr5;
      bool ok = ComputeAssetDailyStats(_Symbol,   g_srv_day_start, g_dvol_gold, xr1, xr5) &&
                ComputeAssetDailyStats(g_sym_xag, g_srv_day_start, g_dvol_xag,  sr1, sr5) &&
                ComputeAssetDailyStats(g_sym_eur, g_srv_day_start, g_dvol_eur,  er1, er5) &&
                ComputeAssetDailyStats(g_sym_jpy, g_srv_day_start, g_dvol_jpy,  jr1, jr5) &&
                ComputeAssetDailyStats(g_sym_cad, g_srv_day_start, g_dvol_cad,  cr1, cr5) &&
                ComputeAssetDailyStats(g_sym_chf, g_srv_day_start, g_dvol_chf,  fr1, fr5);
      if(ok)
      {
         double usd1 = -0.68 * er1 + 0.16 * jr1 + 0.11 * cr1 + 0.05 * fr1;
         double usd5 = -0.68 * er5 + 0.16 * jr5 + 0.11 * cr5 + 0.05 * fr5;
         g_gold_int_r1d = xr1 + usd1; g_gold_int_r5d = xr5 + usd5;
         g_iscore = 0.5 * g_gold_int_r1d + 0.25 * g_gold_int_r5d;

         if(g_aud_ready) ComputeAssetDailyStats(g_sym_aud, g_srv_day_start, g_dvol_aud, ar1, ar5);
         if(g_gbp_ready) ComputeAssetDailyStats(g_sym_gbp, g_srv_day_start, g_dvol_gbp, gr1, gr5);
         double ej1 = 0.0, gj1 = 0.0;
         ComputeSynthDailyStats(g_sym_eur, g_sym_jpy, true,  g_srv_day_start, g_dvol_ejpy, ej1);
         if(g_gbp_ready) ComputeSynthDailyStats(g_sym_gbp, g_sym_jpy, true,  g_srv_day_start, g_dvol_gjpy, gj1);
         ComputeSynthDailyStats(_Symbol,   g_sym_xag, false, g_srv_day_start, g_dvol_gsr,  g_gsr_r1d);
         g_ca_daily_valid = true;
      }
   }
}

//+------------------------------------------------------------------+
//| Bootstrap M5/M15/H1/H4 + TSMOM 60-Day Clocks on Startup          |
//+------------------------------------------------------------------+
void BootstrapIndicators(const datetime t_cur)
{
   MqlRates h1[]; ArraySetAsSeries(h1, false);
   int n1 = CopyRates(_Symbol, PERIOD_H1, 1, 500, h1);
   if(n1 >= 30)
   {
      g_h1_atr24 = h1[0].high - h1[0].low; g_h1_atr20 = g_h1_atr24;
      g_h1_ema20 = h1[0].close; g_h1_ema50 = h1[0].close;
      g_h1_last_c = h1[0].close; g_h1_c_ring[0] = h1[0].close; g_h1_h_ring[0] = h1[0].high; g_h1_l_ring[0] = h1[0].low;
      g_h1_cnt = 1; g_h1_abase_init = false; g_h1_sqz_run = 0; g_h1_prev_sqz = 0;
      for(int k = 1; k < n1; k++)
      {
         if(h1[k].time + 3600 > t_cur) break;
         double tr = MathMax(h1[k].high - h1[k].low, MathMax(MathAbs(h1[k].high - g_h1_last_c), MathAbs(h1[k].low - g_h1_last_c)));
         g_h1_atr24 = g_h1_atr24 + (tr - g_h1_atr24) / 24.0;
         g_h1_atr20 = g_h1_atr20 + (tr - g_h1_atr20) / 20.0;
         g_h1_ema20 = (2.0 / 21.0) * h1[k].close + (19.0 / 21.0) * g_h1_ema20;
         g_h1_ema50 = (2.0 / 51.0) * h1[k].close + (49.0 / 51.0) * g_h1_ema50;
         if(g_h1_cnt >= 24) { g_h1_abase = g_h1_abase_init ? (g_h1_abase + (g_h1_atr24 - g_h1_abase) / 240.0) : g_h1_atr24; g_h1_abase_init = true; }
         g_h1_c_ring[g_h1_cnt % 20] = h1[k].close;
         g_h1_h_ring[g_h1_cnt % 12] = h1[k].high;
         g_h1_l_ring[g_h1_cnt % 12] = h1[k].low;
         g_h1_last_c = h1[k].close; g_h1_cnt++;
         if(g_h1_cnt >= 20)
         {
            double sc = 0.0, vc = 0.0, bh = -1e18, bl = 1e18;
            for(int j = 0; j < 20; j++) sc += g_h1_c_ring[j];
            double mu = sc / 20.0;
            for(int j = 0; j < 20; j++) { double dv = g_h1_c_ring[j] - mu; vc += dv * dv; }
            g_h1_prev_sqz = g_h1_sqz_run;
            g_h1_sqz_run = (2.0 * MathSqrt(vc / 20.0) < 1.5 * g_h1_atr20) ? (g_h1_sqz_run + 1) : 0;
            for(int j = 0; j < 12; j++) { if(g_h1_h_ring[j] > bh) bh = g_h1_h_ring[j]; if(g_h1_l_ring[j] < bl) bl = g_h1_l_ring[j]; }
            g_h1_prev_box_hi = g_h1_box_hi; g_h1_prev_box_lo = g_h1_box_lo;
            g_h1_box_hi = bh; g_h1_box_lo = bl;
         }
      }
   }

   MqlRates h4[]; ArraySetAsSeries(h4, false);
   int n4 = CopyRates(_Symbol, PERIOD_H4, 1, 150, h4);
   if(n4 >= 10)
   {
      g_h4_cnt = 0; g_h4_has_ch = false; g_h4_has_prev_ch = false;
      for(int k = 0; k < n4; k++)
      {
         if(h4[k].time + 14400 > t_cur) break;
         g_h4_ema20 = (g_h4_cnt == 0) ? h4[k].close : ((2.0 / 21.0) * h4[k].close + (19.0 / 21.0) * g_h4_ema20);
         g_h4_ema50 = (g_h4_cnt == 0) ? h4[k].close : ((2.0 / 51.0) * h4[k].close + (49.0 / 51.0) * g_h4_ema50);
         g_h4_ring[g_h4_cnt % 4] = g_h4_ema20; g_h4_50ring[g_h4_cnt % 4] = g_h4_ema50;
         g_h4_h_ring[g_h4_cnt % 24] = h4[k].high; g_h4_l_ring[g_h4_cnt % 24] = h4[k].low;
         g_h4_cnt++;
         if(g_h4_cnt >= 18)
         {
            double mx = -1e18, mn = 1e18;
            for(int j = 0; j < 18; j++) { int idx = (g_h4_cnt - 1 - j) % 24; if(g_h4_h_ring[idx] > mx) mx = g_h4_h_ring[idx]; if(g_h4_l_ring[idx] < mn) mn = g_h4_l_ring[idx]; }
            g_h4_prev_ch_hi = g_h4_ch_hi; g_h4_prev_ch_lo = g_h4_ch_lo; g_h4_has_prev_ch = g_h4_has_ch;
            g_h4_ch_hi = mx; g_h4_ch_lo = mn; g_h4_has_ch = true;
         }
      }
   }

   MqlRates m15[]; ArraySetAsSeries(m15, false);
   int n15 = CopyRates(_Symbol, PERIOD_M15, 1, 200, m15);
   if(n15 >= 60)
   {
      g_m15_init = false; g_m15_rc = 0; g_m15_rg = 0.0; g_m15_rl = 0.0; g_m15_r2_init = false;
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
         if(!g_m15_init)
         {
            g_m15_e20 = mc; g_m15_e50 = mc; g_m15_e12 = mc; g_m15_e26 = mc;
            g_m15_sig9 = 0.0; g_m15_mh = 0.0; g_m15_mhp = 0.0; g_m15_lc = mc; g_m15_init = true;
         }
         else
         {
            g_m15_e20 = (2.0 / 21.0) * mc + (19.0 / 21.0) * g_m15_e20;
            g_m15_e50 = (2.0 / 51.0) * mc + (49.0 / 51.0) * g_m15_e50;
            g_m15_e12 = (2.0 / 13.0) * mc + (11.0 / 13.0) * g_m15_e12;
            g_m15_e26 = (2.0 / 27.0) * mc + (25.0 / 27.0) * g_m15_e26;
            double macd = g_m15_e12 - g_m15_e26;
            g_m15_sig9 = (2.0 / 10.0) * macd + (8.0 / 10.0) * g_m15_sig9;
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
      }
   }

   MqlRates m5[]; ArraySetAsSeries(m5, false);
   int n5 = CopyRates(_Symbol, PERIOD_M5, 1, 100, m5);
   if(n5 >= 20)
   {
      g_m5_init = false; g_m5_rc = 0; g_m5_rg = 0.0; g_m5_rl = 0.0;
      for(int k = 0; k < n5; k++)
      {
         if(m5[k].time + 300 > t_cur) break;
         double mc = m5[k].close;
         if(!g_m5_init) { g_m5_lc = mc; g_m5_init = true; }
         else
         {
            double dc = mc - g_m5_lc, gv = (dc > 0.0) ? dc : 0.0, lv = (dc < 0.0) ? -dc : 0.0;
            if(g_m5_rc < 14) { g_m5_rg += gv; g_m5_rl += lv; g_m5_rc++; if(g_m5_rc == 14) { g_m5_rg /= 14.0; g_m5_rl /= 14.0; } }
            else { g_m5_rg = (g_m5_rg * 13.0 + gv) / 14.0; g_m5_rl = (g_m5_rl * 13.0 + lv) / 14.0; }
            if(g_m5_rc >= 14) g_m5_rsi14 = (g_m5_rl <= 1e-12) ? 100.0 : (100.0 - 100.0 / (1.0 + g_m5_rg / g_m5_rl));
            g_m5_lc = mc;
         }
      }
   }

   // Initialize H1 Keltner state from bootstrapped H1 EMA20 & ATR24
   if(g_h1_cnt >= 24 && g_h1_atr24 > 1e-9)
   {
      if(g_h1_last_c > g_h1_ema20 + 1.25 * g_h1_atr24) g_kelt_prev_st = 1;
      else if(g_h1_last_c < g_h1_ema20 - 1.25 * g_h1_atr24) g_kelt_prev_st = -1;
      else g_kelt_prev_st = 0;
   }

   // Bootstrap fallback spread baseline from recent completed M1 bars (used ONLY during first 60m of Day 1)
   MqlRates m1_sp[]; ArraySetAsSeries(m1_sp, false);
   int n_sp = CopyRates(_Symbol, PERIOD_M1, 1, 5000, m1_sp);
   if(n_sp > 100)
   {
      double sp_acc = 0.0; int sp_n = 0;
      for(int k = 0; k < n_sp; k++)
      {
         double spv = (double)m1_sp[k].spread;
         if(spv >= 5.0 && spv <= 150.0) { sp_acc += spv; sp_n++; }
      }
      if(sp_n >= 50) g_exec_sp_20d_mean = sp_acc / (double)sp_n;
   }
}

void EnsureCalibrationLoaded(const int ny_year)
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
   if(g_v18_3_yr != ny_year) { LoadInitBuf_V18_3(ny_year, g_v18_3_buf); ArrayCopy(g_v18_3_srt, g_v18_3_buf); ArraySort(g_v18_3_srt); ArrayResize(g_v18_3_dp, 0); g_v18_3_yr = ny_year; }
}

//+------------------------------------------------------------------+
//| O(1) Incremental State Update on EVERY Closed M1 Bar             |
//+------------------------------------------------------------------+
void UpdateIncrementalState(const MqlRates &b1, const long utc_s, const int ny_day,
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
   g_m1_prev_c = c; g_m1_atr_cnt++;

   g_sp_day_sum += MathMax((double)b1.spread, 10.0); g_sp_day_cnt++;

   // 1. NY Day Roll & Calibration Roll
   if(ny_day != g_ny_day_key)
   {
      if(g_ny_day_key > 0 && g_ny_d_h > g_ny_d_l)
      {
         double dtr = g_ny_d_h - g_ny_d_l;
         if(g_has_pd) dtr = MathMax(dtr, MathMax(MathAbs(g_ny_d_h - g_pdc), MathAbs(g_ny_d_l - g_pdc)));
         g_ny_d1_atr = (g_ny_d_cnt > 0) ? (g_ny_d1_atr + (dtr - g_ny_d1_atr) / 14.0) : dtr;
         g_pdh = g_ny_d_h; g_pdl = g_ny_d_l; g_pdc = g_ny_d_c;
         g_ny_prev_ret = g_ny_d_c - g_ny_d_o; g_has_pd = true; g_ny_d_cnt++;

         int sl = g_ny_rng_cnt % 20;
         g_ny_rng_ring[sl] = g_ny_d_h - g_ny_d_l;
         g_d_hi_ring[sl] = g_ny_d_h; g_d_lo_ring[sl] = g_ny_d_l;
         g_ny_rng_cnt++;

         int kr = MathMin(20, g_ny_rng_cnt);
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

         if(g_exec_sp_day_cnt >= 30)
         {
            g_exec_sp_ring[g_exec_sp_cnt % 20] = g_exec_sp_day_sum / (double)g_exec_sp_day_cnt; g_exec_sp_cnt++;
            int ke = MathMin(20, g_exec_sp_cnt); double se = 0.0;
            for(int k = 0; k < ke; k++) se += g_exec_sp_ring[k];
            g_exec_sp_20d_mean = MathMax(se / (double)ke, 5.0);
         }
         g_exec_sp_day_sum = 0.0; g_exec_sp_day_cnt = 0;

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
         RollCalibrationDay(g_v18_3_buf, g_v18_3_srt, g_v18_3_dp, 800);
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
      g_v18_u_done = false; g_v18_d_done = false;
      g_morn_bars = 0; g_morn_above = 0; g_morn_has_start = false; g_morn_vwap_frac = g_nan; g_morn_eff = g_nan;
      g_swarm_prev_score = 0;
      for(int k = 0; k < 8; k++) g_p7_used[k] = false;
   }
   else
   {
      if(h > g_ny_d_h) g_ny_d_h = h;
      if(l < g_ny_d_l) g_ny_d_l = l;
      g_ny_d_c = c;
   }

   // Update week H/L AFTER preserving prior week
   if(!g_wk_has) { g_wk_h = h; g_wk_l = l; g_wk_has = true; }
   else { if(h > g_wk_h) g_wk_h = h; if(l < g_wk_l) g_wk_l = l; }
   g_last_ny_dow = py_dow; g_last_ny_utc = utc_s;

   // NY H4 Block level (known strictly before current 4h block!)
   long b4 = (long)ny_day * 6 + (ny_mins / 240);
   if(g_b4_has && b4 != g_b4_key)
   {
      g_prev_b4_h = g_b4_h; g_prev_b4_l = g_b4_l; g_has_prev_b4 = true;
      g_b4_h = h; g_b4_l = l; g_b4_key = b4;
   }
   else if(!g_b4_has) { g_b4_key = b4; g_b4_h = h; g_b4_l = l; g_b4_has = true; }
   else { if(h > g_b4_h) g_b4_h = h; if(l < g_b4_l) g_b4_l = l; }

   // Asia window (ny_mins < 480) & SGE Opening Range (ny_mins 120..180)
   if(ny_mins < 480)
   {
      if(!g_as_has) { g_ash = h; g_asl = l; g_as_has = true; }
      else { if(h > g_ash) g_ash = h; if(l < g_asl) g_asl = l; }
      g_asia_close = c; g_asia_has_c = true;
      g_asia_ret = c - g_ny_d_o;
   }
   else if(g_asia_has_c) g_asia_ret = g_asia_close - g_ny_d_o;

   if(ny_mins >= 120 && ny_mins <= 180)
   {
      if(!g_sge_has) { g_sge_hi = h; g_sge_lo = l; g_sge_has = true; }
      else { if(h > g_sge_hi) g_sge_hi = h; if(l < g_sge_lo) g_sge_lo = l; }
   }

   double tp = (h + l + c) / 3.0;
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
   }

   // Completed H1 (ATR24, ATR20, EMA20, EMA50, VolRegime + P19 H1 Squeeze/12h Box!)
   long hb = utc_s / 3600;
   if(g_h1_has && hb != g_h1_bucket)
   {
      double tr1 = MathMax(g_h1_h - g_h1_l, MathMax(MathAbs(g_h1_h - g_h1_last_c), MathAbs(g_h1_l - g_h1_last_c)));
      g_h1_atr24 = (g_h1_cnt > 0) ? (g_h1_atr24 + (tr1 - g_h1_atr24) / 24.0) : tr1;
      g_h1_atr20 = (g_h1_cnt > 0) ? (g_h1_atr20 + (tr1 - g_h1_atr20) / 20.0) : tr1;
      g_h1_ema20 = (g_h1_cnt > 0) ? ((2.0 / 21.0) * g_h1_c + (19.0 / 21.0) * g_h1_ema20) : g_h1_c;
      g_h1_ema50 = (g_h1_cnt > 0) ? ((2.0 / 51.0) * g_h1_c + (49.0 / 51.0) * g_h1_ema50) : g_h1_c;
      if(g_h1_cnt >= 24) { g_h1_abase = g_h1_abase_init ? (g_h1_abase + (g_h1_atr24 - g_h1_abase) / 240.0) : g_h1_atr24; g_h1_abase_init = true; }
      g_h1_c_ring[g_h1_cnt % 20] = g_h1_c; g_h1_h_ring[g_h1_cnt % 12] = g_h1_h; g_h1_l_ring[g_h1_cnt % 12] = g_h1_l;
      g_h1_last_c = g_h1_c; g_h1_cnt++;
      if(g_h1_cnt >= 20)
      {
         double sc = 0.0, vc = 0.0, bh = -1e18, bl = 1e18;
         for(int j = 0; j < 20; j++) sc += g_h1_c_ring[j];
         double mu = sc / 20.0;
         for(int j = 0; j < 20; j++) { double dv = g_h1_c_ring[j] - mu; vc += dv * dv; }
         g_h1_sqz_run = (2.0 * MathSqrt(vc / 20.0) < 1.5 * g_h1_atr20) ? (g_h1_sqz_run + 1) : 0;
         for(int j = 0; j < 12; j++) { if(g_h1_h_ring[j] > bh) bh = g_h1_h_ring[j]; if(g_h1_l_ring[j] < bl) bl = g_h1_l_ring[j]; }
         g_h1_box_hi = bh; g_h1_box_lo = bl;
      }
      g_h1_has = false;
   }
   if(!g_h1_has) { g_h1_bucket = hb; g_h1_o = o; g_h1_h = h; g_h1_l = l; g_h1_c = c; g_h1_has = true; }
   else { if(h > g_h1_h) g_h1_h = h; if(l < g_h1_l) g_h1_l = l; g_h1_c = c; }
   if(((utc_s / 60) % 60) == 59)
   {
      g_h1_co = g_h1_o; g_h1_ch = g_h1_h; g_h1_cl = g_h1_l; g_h1_cc = g_h1_c;
      // Preserve strictly PRIOR squeeze & 12h box BEFORE folding current H1 breakout bar!
      if(g_h1_cnt >= 20) { g_h1_prev_sqz = g_h1_sqz_run; g_h1_prev_box_hi = g_h1_box_hi; g_h1_prev_box_lo = g_h1_box_lo; }
      double tr1 = MathMax(g_h1_h - g_h1_l, MathMax(MathAbs(g_h1_h - g_h1_last_c), MathAbs(g_h1_l - g_h1_last_c)));
      g_h1_atr24 = (g_h1_cnt > 0) ? (g_h1_atr24 + (tr1 - g_h1_atr24) / 24.0) : tr1;
      g_h1_atr20 = (g_h1_cnt > 0) ? (g_h1_atr20 + (tr1 - g_h1_atr20) / 20.0) : tr1;
      g_h1_ema20 = (g_h1_cnt > 0) ? ((2.0 / 21.0) * g_h1_c + (19.0 / 21.0) * g_h1_ema20) : g_h1_c;
      g_h1_ema50 = (g_h1_cnt > 0) ? ((2.0 / 51.0) * g_h1_c + (49.0 / 51.0) * g_h1_ema50) : g_h1_c;
      if(g_h1_cnt >= 24) { g_h1_abase = g_h1_abase_init ? (g_h1_abase + (g_h1_atr24 - g_h1_abase) / 240.0) : g_h1_atr24; g_h1_abase_init = true; }
      g_h1_c_ring[g_h1_cnt % 20] = g_h1_c; g_h1_h_ring[g_h1_cnt % 12] = g_h1_h; g_h1_l_ring[g_h1_cnt % 12] = g_h1_l;
      g_h1_last_c = g_h1_c; g_h1_cnt++;
      if(g_h1_cnt >= 20)
      {
         double sc = 0.0, vc = 0.0, bh = -1e18, bl = 1e18;
         for(int j = 0; j < 20; j++) sc += g_h1_c_ring[j];
         double mu = sc / 20.0;
         for(int j = 0; j < 20; j++) { double dv = g_h1_c_ring[j] - mu; vc += dv * dv; }
         g_h1_sqz_run = (2.0 * MathSqrt(vc / 20.0) < 1.5 * g_h1_atr20) ? (g_h1_sqz_run + 1) : 0;
         for(int j = 0; j < 12; j++) { if(g_h1_h_ring[j] > bh) bh = g_h1_h_ring[j]; if(g_h1_l_ring[j] < bl) bl = g_h1_l_ring[j]; }
         g_h1_box_hi = bh; g_h1_box_lo = bl;
      }
      g_h1_has = false; out_h1_ended = true;
   }

   // Completed H4 (EMA20 + EMA50 + 18-bar Donchian Channel for P18!)
   long b4u = utc_s / 14400;
   if(g_h4_has && b4u != g_h4_bucket)
   {
      g_h4_ema20 = (g_h4_cnt == 0) ? g_h4_c : ((2.0 / 21.0) * g_h4_c + (19.0 / 21.0) * g_h4_ema20);
      g_h4_ema50 = (g_h4_cnt == 0) ? g_h4_c : ((2.0 / 51.0) * g_h4_c + (49.0 / 51.0) * g_h4_ema50);
      g_h4_ring[g_h4_cnt % 4] = g_h4_ema20; g_h4_50ring[g_h4_cnt % 4] = g_h4_ema50;
      g_h4_h_ring[g_h4_cnt % 24] = g_h4_h; g_h4_l_ring[g_h4_cnt % 24] = g_h4_l;
      g_h4_cnt++;
      if(g_h4_cnt >= 18)
      {
         double mx = -1e18, mn = 1e18;
         for(int j = 0; j < 18; j++) { int idx = (g_h4_cnt - 1 - j) % 24; if(g_h4_h_ring[idx] > mx) mx = g_h4_h_ring[idx]; if(g_h4_l_ring[idx] < mn) mn = g_h4_l_ring[idx]; }
         g_h4_ch_hi = mx; g_h4_ch_lo = mn; g_h4_has_ch = true;
      }
      g_h4_has = false;
   }
   if(!g_h4_has) { g_h4_bucket = b4u; g_h4_h = h; g_h4_l = l; g_h4_c = c; g_h4_has = true; }
   else { if(h > g_h4_h) g_h4_h = h; if(l < g_h4_l) g_h4_l = l; g_h4_c = c; }
   // Preserve strictly PRIOR completed 18-bar H4 channel BEFORE folding current closing H4 bar!
   g_h4_prev_ch_hi = g_h4_ch_hi; g_h4_prev_ch_lo = g_h4_ch_lo; g_h4_has_prev_ch = g_h4_has_ch;
   if(((utc_s / 60) % 240) == 239)
   {
      g_h4_ema20 = (g_h4_cnt == 0) ? g_h4_c : ((2.0 / 21.0) * g_h4_c + (19.0 / 21.0) * g_h4_ema20);
      g_h4_ema50 = (g_h4_cnt == 0) ? g_h4_c : ((2.0 / 51.0) * g_h4_c + (49.0 / 51.0) * g_h4_ema50);
      g_h4_ring[g_h4_cnt % 4] = g_h4_ema20; g_h4_50ring[g_h4_cnt % 4] = g_h4_ema50;
      g_h4_h_ring[g_h4_cnt % 24] = g_h4_h; g_h4_l_ring[g_h4_cnt % 24] = g_h4_l;
      g_h4_cnt++;
      if(g_h4_cnt >= 18)
      {
         double mx = -1e18, mn = 1e18;
         for(int j = 0; j < 18; j++) { int idx = (g_h4_cnt - 1 - j) % 24; if(g_h4_h_ring[idx] > mx) mx = g_h4_h_ring[idx]; if(g_h4_l_ring[idx] < mn) mn = g_h4_l_ring[idx]; }
         g_h4_ch_hi = mx; g_h4_ch_lo = mn; g_h4_has_ch = true;
      }
      g_h4_has = false;
   }

   // Completed M15 (OHLC + BB/KC Squeeze + 16-bar Box + EMA20/50 + MACD + RSI14 + RSI2!)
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
   }
}

//+------------------------------------------------------------------+
//| Hard Stop Floor & Portfolio Risk Governor                        |
//+------------------------------------------------------------------+
double ApplyHardStopFloor(const double raw_sl, const double datr, const double h1_atr,
                          const double min_datr_m, const double min_h1_m)
{
   double sp_usd = MathMax(SymbolInfoDouble(_Symbol, SYMBOL_ASK) - SymbolInfoDouble(_Symbol, SYMBOL_BID), 0.10);
   double s = MathMax(raw_sl, (sp_usd + 0.17) / 0.05);
   if(datr > 0.0 && min_datr_m * datr > s) s = min_datr_m * datr;
   if(h1_atr > 0.0 && min_h1_m * h1_atr > s) s = min_h1_m * h1_atr;
   return s;
}

double GetRealizedDailyPnL()
{
   if(!HistorySelect(g_srv_day_start, TimeCurrent() + 60)) return 0.0;
   double pnl = 0.0;
   for(int i = 0; i < HistoryDealsTotal(); i++)
   {
      ulong dt = HistoryDealGetTicket(i);
      if(dt == 0 || HistoryDealGetString(dt, DEAL_SYMBOL) != _Symbol) continue;
      if(MagicToPillar(HistoryDealGetInteger(dt, DEAL_MAGIC)) < 0) continue;
      long et = HistoryDealGetInteger(dt, DEAL_ENTRY);
      if(et == DEAL_ENTRY_OUT || et == DEAL_ENTRY_INOUT || et == DEAL_ENTRY_OUT_BY)
         pnl += HistoryDealGetDouble(dt, DEAL_PROFIT) + HistoryDealGetDouble(dt, DEAL_COMMISSION) + HistoryDealGetDouble(dt, DEAL_SWAP);
   }
   return pnl;
}

double EstimateNetOpenDirRiskPct()
{
   double base_eq = (g_day_start_equity > 0.0) ? g_day_start_equity : AccountInfoDouble(ACCOUNT_EQUITY);
   double ts = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_SIZE), tv = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_VALUE);
   if(base_eq <= 0.0 || ts <= 0.0 || tv <= 0.0) return 0.0;
   double net_rm = 0.0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong tk = PositionGetTicket(i);
      if(tk == 0 || PositionGetString(POSITION_SYMBOL) != _Symbol) continue;
      if(MagicToPillar(PositionGetInteger(POSITION_MAGIC)) < 0) continue;
      long pt = PositionGetInteger(POSITION_TYPE);
      double vol = PositionGetDouble(POSITION_VOLUME), op = PositionGetDouble(POSITION_PRICE_OPEN), sl = PositionGetDouble(POSITION_SL);
      double dist = (sl > 0.0) ? MathAbs(op - sl) : (g_datr * 0.5);
      double rm = (dist / ts) * tv * vol;
      net_rm += (pt == POSITION_TYPE_BUY) ? rm : -rm;
   }
   return (net_rm / base_eq) * 100.0;
}

double CalcOrderLots(const double sl_dist, const double risk_weight)
{
   if(sl_dist <= 0.0 || risk_weight <= 0.0) return 0.0;
   double base_eq = InpCompounded ? g_day_start_equity : g_initial_balance;
   if(base_eq <= 0.0) base_eq = AccountInfoDouble(ACCOUNT_EQUITY);
   double ts = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_SIZE), tv = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_VALUE);
   if(ts <= 0.0 || tv <= 0.0) return 0.0;
   double lpl = (sl_dist / ts) * tv;
   if(lpl <= 0.0) return 0.0;
   double lmin = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN);
   double lmax = MathMin(SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MAX), InpMaxLot);
   double lstep = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP); if(lstep <= 0.0) lstep = 0.01;
   double lots = MathFloor(((base_eq * (InpRiskPct * risk_weight / 100.0)) / lpl) / lstep) * lstep;
   if(lots < lmin) lots = lmin; if(lots > lmax) lots = lmax;
   return NormalizeDouble(lots, MathMax(0, (int)MathRound(-MathLog10(lstep))));
}


//--- TRIAD v2 Phase-3 Orthogonal 5-Family Mapping & Causal DEV (2020-2025) Family Weights
int PillarToFamilyIdx(const int pil_idx)
{
   if(pil_idx == PIL_P7 || pil_idx == PIL_P9 || pil_idx == PIL_V16 || pil_idx == PIL_V17) return 0; // F1_BREAKOUT
   if(pil_idx == PIL_P5 || pil_idx == PIL_V10)                                            return 1; // F2_MAGNET
   if(pil_idx == PIL_P11 || pil_idx == PIL_V11)                                           return 2; // F3_ASIA
   if(pil_idx == PIL_P2 || pil_idx == PIL_P3A || pil_idx == PIL_P6 ||
      pil_idx == PIL_P12 || pil_idx == PIL_P13 || pil_idx == PIL_V15)                     return 3; // F4_FLOW
   return 4;                                                                                        // F5_VOL
}

string FamilyIdxName(const int fam_idx)
{
   if(fam_idx == 0) return "F1_BREAKOUT";
   if(fam_idx == 1) return "F2_MAGNET";
   if(fam_idx == 2) return "F3_ASIA";
   if(fam_idx == 3) return "F4_FLOW";
   return "F5_VOL";
}

double GetCausalFamilyEqWeight(const int fam_idx)
{
   // Strictly causal 2020-2025 DEV family risk-parity weights (1 / N_fam^0.35 normalized, zero 2026 peeking)
   if(fam_idx == 0) return 0.920; // F1_BREAKOUT
   if(fam_idx == 1) return 1.135; // F2_MAGNET
   if(fam_idx == 2) return 1.350; // F3_ASIA
   if(fam_idx == 3) return 0.785; // F4_FLOW
   return 1.125;                  // F5_VOL
}

int CountOpenSameSideForFamily(const int fam_idx, const int side)
{
   int cnt = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
   {
      ulong tk = PositionGetTicket(i);
      if(tk == 0 || PositionGetString(POSITION_SYMBOL) != _Symbol) continue;
      int p = MagicToPillar(PositionGetInteger(POSITION_MAGIC));
      if(p < 0 || PillarToFamilyIdx(p) != fam_idx) continue;
      int ps = (PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY) ? 1 : -1;
      if(ps == side) cnt++;
   }
   return cnt;
}

void WriteDecisionJson(const string decision, const string reason, const int pil_idx,
                       const int side, const double entry_px, const double sl_px,
                       const double sl_dist, const double tp_px, const double part_tp1_px,
                       const double lots, const double conv_mult, const double ai_score,
                       const double threshold, const double sp_pts, const long now_utc,
                       const ulong ticket, const bool tapered, const int fam_id)
{
   if(!InpWriteDecisionLog || g_is_tester || StringLen(InpDecisionLogFile) == 0) return;
   int flags = FILE_READ | FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_SHARE_READ | FILE_SHARE_WRITE;
   if(InpDecisionLogCommon) flags |= FILE_COMMON;
   int fh = FileOpen(InpDecisionLogFile, flags);
   if(fh == INVALID_HANDLE) return;
   FileSeek(fh, 0, SEEK_END);

   string dir_s = (side > 0) ? "buy" : "sell";
   string sk_s  = (ai_score >= 0.0) ? "ai_percentile" : "rule";
   string sc_s  = (ai_score >= 0.0) ? DoubleToString(ai_score, 4) : "null";
   string tp_s  = (tp_px > 0.0) ? DoubleToString(tp_px, _Digits) : "null";
   string p1_s  = (part_tp1_px > 0.0) ? DoubleToString(part_tp1_px, _Digits) : "null";
   string fam_n = FamilyIdxName(PillarToFamilyIdx(pil_idx));
   string did   = StringFormat("ea_%I64d_%d_%s_%I64u", now_utc, pil_idx, decision, ticket);

   string line = StringFormat(
      "{\"decision_id\":\"%s\",\"engine_version\":\"TRIAD-v2/5.06.0\",\"decision\":\"%s\",\"reason\":\"%s\","
      "\"symbol\":\"%s\",\"pillar\":\"%s\",\"family\":\"%s\",\"magic\":%I64d,\"direction\":\"%s\","
      "\"utc_s\":%I64d,\"entry_price\":%.5f,\"sl_price\":%.5f,\"sl_dist\":%.5f,"
      "\"tp_price\":%s,\"partial_tp1_price\":%s,\"lots\":%.2f,\"conv_mult\":%.3f,"
      "\"score_kind\":\"%s\",\"percentile_score\":%s,\"threshold\":%.4f,"
      "\"spread_pts\":%.1f,\"sl_taper_applied\":%s,\"ticket\":%I64u,\"fam_id\":%d}",
      did, decision, reason, _Symbol, g_pil_name[pil_idx], fam_n, g_magic[pil_idx], dir_s,
      now_utc, entry_px, sl_px, sl_dist, tp_s, p1_s, lots, conv_mult,
      sk_s, sc_s, threshold, sp_pts, (tapered ? "true" : "false"), ticket, fam_id
   );
   FileWriteString(fh, line + "\n");
   FileFlush(fh);
   FileClose(fh);
}

bool TryEnterPillar(const int pil_idx, const int side, const double sl_dist, const double tp_dist,
                    const long now_utc, const double partial_tp1_dist = 0.0, const double conv_mult = 1.0,
                    const double ai_score = -1.0, const double ai_thresh = 0.0, const int fam_id = 0)
{
   double q_ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK), q_bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   double q_px  = (side == 1) ? q_ask : q_bid;
   double q_sp  = (q_ask > 0.0 && q_bid > 0.0 && _Point > 0.0) ? ((q_ask - q_bid) / _Point) : 0.0;
   double q_sl  = (q_px > 0.0) ? NormalizeDouble((side == 1) ? (q_px - sl_dist) : (q_px + sl_dist), _Digits) : 0.0;

   if(g_daily_halted || side == 0 || sl_dist <= 0.0)
   {
      if(g_daily_halted) WriteDecisionJson("REJECTED", "daily_halted", pil_idx, side, q_px, q_sl, sl_dist, 0.0, 0.0, 0.0, conv_mult, ai_score, ai_thresh, q_sp, now_utc, 0, false, fam_id);
      return false;
   }
   if(g_port_trades_day >= InpMaxDailyTrades)
   {
      WriteDecisionJson("REJECTED", "max_daily_trades", pil_idx, side, q_px, q_sl, sl_dist, 0.0, 0.0, 0.0, conv_mult, ai_score, ai_thresh, q_sp, now_utc, 0, false, fam_id);
      return false;
   }
   if(g_pil_trades_day[pil_idx] >= g_pil_max_day[pil_idx])
   {
      WriteDecisionJson("REJECTED", "pillar_max_day", pil_idx, side, q_px, q_sl, sl_dist, 0.0, 0.0, 0.0, conv_mult, ai_score, ai_thresh, q_sp, now_utc, 0, false, fam_id);
      return false;
   }
   int cur_open_pil = CountOpenForPillar(pil_idx);
   int pyr_be_slot = -1;
   if(cur_open_pil >= g_pil_max_conc[pil_idx])
   {
      // Lever #4a: Risk-Free Breakeven Pyramiding (allow 2nd same-side trade ONLY if trade #1 hit +1R & moves to BE!)
      if(InpEnableBePyramid && cur_open_pil == 1 && g_pil_max_conc[pil_idx] == 1)
      {
         long mg_chk = g_magic[pil_idx];
         for(int pk = 0; pk < MAX_PYR_TRACK; pk++)
         {
            if(g_pyr_pos[pk].ticket != 0 && g_pyr_pos[pk].magic == mg_chk && g_pyr_pos[pk].side == side && g_pyr_pos[pk].hit_1r)
            {
               if(PositionSelectByTicket(g_pyr_pos[pk].ticket)) { pyr_be_slot = pk; break; }
            }
         }
         if(pyr_be_slot < 0)
         {
            WriteDecisionJson("REJECTED", "pillar_max_conc", pil_idx, side, q_px, q_sl, sl_dist, 0.0, 0.0, 0.0, conv_mult, ai_score, ai_thresh, q_sp, now_utc, 0, false, fam_id);
            return false;
         }
      }
      else
      {
         WriteDecisionJson("REJECTED", "pillar_max_conc", pil_idx, side, q_px, q_sl, sl_dist, 0.0, 0.0, 0.0, conv_mult, ai_score, ai_thresh, q_sp, now_utc, 0, false, fam_id);
         return false;
      }
   }
   if(g_pil_cd_min[pil_idx] > 0 && (now_utc - g_pil_last_entry_utc[pil_idx]) < (long)g_pil_cd_min[pil_idx] * 60)
   {
      WriteDecisionJson("REJECTED", "cooldown", pil_idx, side, q_px, q_sl, sl_dist, 0.0, 0.0, 0.0, conv_mult, ai_score, ai_thresh, q_sp, now_utc, 0, false, fam_id);
      return false;
   }
   if(IsNewsSensitivePillar(pil_idx) && g_next_news_utc > 0 && now_utc >= g_next_news_utc - InpPreNewsExitMin * 60)
   {
      WriteDecisionJson("REJECTED", "pre_news_blackout", pil_idx, side, q_px, q_sl, sl_dist, 0.0, 0.0, 0.0, conv_mult, ai_score, ai_thresh, q_sp, now_utc, 0, false, fam_id);
      return false;
   }

   // Power #5A: Anti-Whipsaw Opposite-Side Conflict Block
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
         if(ps == -side && ((long)now_srv - (long)PositionGetInteger(POSITION_TIME)) <= cb_s)
         {
            WriteDecisionJson("REJECTED", "conflict_block", pil_idx, side, q_px, q_sl, sl_dist, 0.0, 0.0, 0.0, conv_mult, ai_score, ai_thresh, q_sp, now_utc, 0, false, fam_id);
            return false;
         }
      }
   }

   // Phase-3 Optional Family-Level Concurrency Cap
   double fam_mult = 1.0;
   int fam_idx = PillarToFamilyIdx(pil_idx);
   if(InpMaxOpenPerFamily > 0)
   {
      int fam_open = CountOpenSameSideForFamily(fam_idx, side);
      if(fam_open >= InpMaxOpenPerFamily)
      {
         WriteDecisionJson("REJECTED", "family_concurrency_cap", pil_idx, side, q_px, q_sl, sl_dist, 0.0, 0.0, 0.0, conv_mult, ai_score, ai_thresh, q_sp, now_utc, 0, false, fam_id);
         return false;
      }
      if(fam_open == 1) fam_mult = InpFamily2ndMult;
   }

   long win_s = (long)InpClusterWindowMin * 60;
   int n_cl = 0;
   for(int i = 0; i < g_cl_cnt; i++)
      if((now_utc - g_cl_utc[i]) <= win_s && g_cl_side[i] == side) n_cl++;

   double wt = conv_mult * fam_mult;
   if(InpUseFamilyEqWeights) wt *= GetCausalFamilyEqWeight(fam_idx);
   else if(InpUseFreqParity) wt *= GetCausalFreqParityWeight(g_cur_ny_year, pil_idx);
   if(g_dd_throttled)   wt *= InpSoftDdMult;
   if(InpClusterMode == 3)
   {
      // Lever #3a: SoftDecay diminishing cluster weights (1.0 / 0.80 / 0.55 / 0.35, block >= 4)
      if(n_cl == 1) wt *= 0.80;
      else if(n_cl == 2) wt *= 0.55;
      else if(n_cl == 3) wt *= 0.35;
      else if(n_cl >= 4)
      {
         WriteDecisionJson("REJECTED", "cluster_cap", pil_idx, side, q_px, q_sl, sl_dist, 0.0, 0.0, 0.0, conv_mult, ai_score, ai_thresh, q_sp, now_utc, 0, false, fam_id);
         return false;
      }
   }
   else if(InpClusterMode == 2) { if(n_cl >= 1) { WriteDecisionJson("REJECTED", "cluster_cap", pil_idx, side, q_px, q_sl, sl_dist, 0.0, 0.0, 0.0, conv_mult, ai_score, ai_thresh, q_sp, now_utc, 0, false, fam_id); return false; } }
   else if(InpClusterMode == 1) { if(n_cl >= 2) { WriteDecisionJson("REJECTED", "cluster_cap", pil_idx, side, q_px, q_sl, sl_dist, 0.0, 0.0, 0.0, conv_mult, ai_score, ai_thresh, q_sp, now_utc, 0, false, fam_id); return false; } if(n_cl == 1) wt *= 0.35; }
   else                         { if(n_cl >= 2) { WriteDecisionJson("REJECTED", "cluster_cap", pil_idx, side, q_px, q_sl, sl_dist, 0.0, 0.0, 0.0, conv_mult, ai_score, ai_thresh, q_sp, now_utc, 0, false, fam_id); return false; } }

   double ask = q_ask, bid = q_bid;
   if(ask <= 0.0 || bid <= 0.0) return false;
   double sp_px = ask - bid;
   double sp_pts_now = sp_px / _Point;
   if(InpMaxSpreadPts > 0 && sp_pts_now > InpMaxSpreadPts)
   {
      g_cnt_blk_hard_sp++;
      WriteDecisionJson("REJECTED", "hard_spread_cap", pil_idx, side, q_px, q_sl, sl_dist, 0.0, 0.0, 0.0, conv_mult, ai_score, ai_thresh, sp_pts_now, now_utc, 0, false, fam_id);
      return false;
   }
   if(InpMaxRelSpreadMult > 0.0)
   {
      double sp_base = (g_exec_sp_cnt >= 1) ? g_exec_sp_20d_mean
                       : ((g_exec_sp_day_cnt >= 60) ? (g_exec_sp_day_sum / (double)g_exec_sp_day_cnt) : g_exec_sp_20d_mean);
      if(sp_base >= 5.0 && sp_pts_now > sp_base * InpMaxRelSpreadMult)
      {
         g_cnt_blk_rel_sp++;
         WriteDecisionJson("REJECTED", "rel_spread_guard", pil_idx, side, q_px, q_sl, sl_dist, 0.0, 0.0, 0.0, conv_mult, ai_score, ai_thresh, sp_pts_now, now_utc, 0, false, fam_id);
         return false;
      }
   }
   double min_stop = (double)SymbolInfoInteger(_Symbol, SYMBOL_TRADE_STOPS_LEVEL) * _Point;
   if(sl_dist <= sp_px + 0.22 || sl_dist <= min_stop + _Point)
   {
      WriteDecisionJson("REJECTED", "min_stop_floor", pil_idx, side, q_px, q_sl, sl_dist, 0.0, 0.0, 0.0, conv_mult, ai_score, ai_thresh, sp_pts_now, now_utc, 0, false, fam_id);
      return false;
   }
   double ref_px_cap = (side == 1) ? ask : bid;
   double sl_pct_now = (ref_px_cap > 0.0) ? (sl_dist / ref_px_cap * 100.0) : 0.0;
   if(InpMaxSlPctPrice > 0.0 && sl_pct_now > InpMaxSlPctPrice)
   {
      g_cnt_blk_max_sl++;
      WriteDecisionJson("REJECTED", "max_sl_pct_cap", pil_idx, side, ref_px_cap, q_sl, sl_dist, 0.0, 0.0, 0.0, conv_mult, ai_score, ai_thresh, sp_pts_now, now_utc, 0, false, fam_id);
      return false;
   }
   bool is_tapered = false;
   if(InpSlTaperStartPct > 0.0 && InpSlTaperMult > 0.0 && InpSlTaperMult < 1.0 && sl_pct_now > InpSlTaperStartPct)
   {
      wt *= InpSlTaperMult;
      is_tapered = true;
   }

   double lots = CalcOrderLots(sl_dist, wt);
   if(lots <= 0.0)
   {
      WriteDecisionJson("REJECTED", "zero_lots", pil_idx, side, ref_px_cap, q_sl, sl_dist, 0.0, 0.0, 0.0, conv_mult, ai_score, ai_thresh, sp_pts_now, now_utc, 0, is_tapered, fam_id);
      return false;
   }

   // v5.04 TRUE actual-lot Net Open Directional Risk check (exact even if lots clamp to min_lot!)
   double base_eq_rk = InpCompounded ? g_day_start_equity : g_initial_balance;
   if(base_eq_rk <= 0.0) base_eq_rk = AccountInfoDouble(ACCOUNT_EQUITY);
   double ts_rk = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_SIZE), tv_rk = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_VALUE);
   if(ts_rk <= 0.0 || tv_rk <= 0.0 || base_eq_rk <= 0.0) return false;
   double act_risk_pct = (((sl_dist / ts_rk) * tv_rk * lots) / base_eq_rk) * 100.0;
   if(MathAbs(EstimateNetOpenDirRiskPct() + (double)side * act_risk_pct) > InpMaxNetDirRiskPct + 0.001)
   {
      g_cnt_blk_dir++;
      WriteDecisionJson("REJECTED", "net_dir_risk_cap", pil_idx, side, ref_px_cap, q_sl, sl_dist, 0.0, 0.0, lots, conv_mult, ai_score, ai_thresh, sp_pts_now, now_utc, 0, is_tapered, fam_id);
      return false;
   }

   // Free Margin 25% equity cushion guard (protects live low-leverage accounts)
   double req_margin = 0.0;
   ENUM_ORDER_TYPE m_otype = (side == 1) ? ORDER_TYPE_BUY : ORDER_TYPE_SELL;
   if(OrderCalcMargin(m_otype, _Symbol, lots, ref_px_cap, req_margin))
   {
      double free_m = AccountInfoDouble(ACCOUNT_MARGIN_FREE);
      if(req_margin > 0.0 && (free_m - req_margin) < 0.25 * AccountInfoDouble(ACCOUNT_EQUITY))
      {
         g_cnt_blk_margin++;
         WriteDecisionJson("REJECTED", "free_margin_cushion", pil_idx, side, ref_px_cap, q_sl, sl_dist, 0.0, 0.0, lots, conv_mult, ai_score, ai_thresh, sp_pts_now, now_utc, 0, is_tapered, fam_id);
         return false;
      }
   }

   // If pyramiding, FIRST tighten Trade #1 SL to Breakeven (confirm risk-free BEFORE opening Trade #2!)
   if(pyr_be_slot >= 0)
   {
      ulong tk0 = g_pyr_pos[pyr_be_slot].ticket;
      if(!PositionSelectByTicket(tk0)) return false;
      double op0 = PositionGetDouble(POSITION_PRICE_OPEN), sl0 = PositionGetDouble(POSITION_SL), tp0 = PositionGetDouble(POSITION_TP);
      double be0 = NormalizeDouble((side == 1) ? (op0 + 0.12) : (op0 - 0.12), _Digits);
      bool already_be = (side == 1) ? (sl0 >= op0) : (sl0 > 0.0 && sl0 <= op0);
      if(!already_be)
      {
         bool can_be = (side == 1) ? (be0 < bid - min_stop - _Point) : (be0 > ask + min_stop + _Point);
         if(!can_be || !ModifyPositionSL(tk0, g_magic[pil_idx], be0, tp0))
         {
            WriteDecisionJson("REJECTED", "be_pyramid_mod_fail", pil_idx, side, ref_px_cap, q_sl, sl_dist, 0.0, 0.0, lots, conv_mult, ai_score, ai_thresh, sp_pts_now, now_utc, 0, is_tapered, fam_id);
            return false;
         }
      }
      g_pyr_pos[pyr_be_slot].be_moved = true;
   }

   double entry_px = (side == 1) ? ask : bid;
   double sl_px = NormalizeDouble((side == 1) ? (entry_px - sl_dist) : (entry_px + sl_dist), _Digits);
   double tp_px = 0.0;
   if(tp_dist > 0.0 && tp_dist > min_stop + _Point && partial_tp1_dist <= 0.0)
      tp_px = NormalizeDouble((side == 1) ? (entry_px + tp_dist) : (entry_px - tp_dist), _Digits);
   double part_tp1_px = (partial_tp1_dist > 0.0)
      ? NormalizeDouble((side == 1) ? (entry_px + partial_tp1_dist) : (entry_px - partial_tp1_dist), _Digits)
      : 0.0;

   string cmt = (pil_idx == PIL_P3A) ? StringFormat("P3a|sl=%.4f", sl_dist) : g_pil_name[pil_idx];
   if(!SendMarketOrder(g_magic[pil_idx], side, lots, sl_px, tp_px, cmt))
   {
      WriteDecisionJson("REJECTED", "order_send_failed", pil_idx, side, entry_px, sl_px, sl_dist, tp_px, part_tp1_px, lots, conv_mult, ai_score, ai_thresh, sp_pts_now, now_utc, 0, is_tapered, fam_id);
      return false;
   }

   // Find the newly opened ticket and log authoritative ACCEPTED decision for Phase-1 sidecar!
   ulong opened_tk = 0;
   double filled_px = entry_px;
   {
      long mg_d = g_magic[pil_idx];
      for(int i = PositionsTotal() - 1; i >= 0; i--)
      {
         ulong tk = PositionGetTicket(i);
         if(tk != 0 && PositionGetString(POSITION_SYMBOL) == _Symbol && PositionGetInteger(POSITION_MAGIC) == mg_d)
         {
            if(tk > opened_tk) { opened_tk = tk; filled_px = PositionGetDouble(POSITION_PRICE_OPEN); }
         }
      }
   }
   WriteDecisionJson("ACCEPTED", "ok", pil_idx, side, filled_px, sl_px, sl_dist, tp_px, part_tp1_px, lots, conv_mult, ai_score, ai_thresh, sp_pts_now, now_utc, opened_tk, is_tapered, fam_id);

   // Register newly opened position in BE Pyramid tracker
   {
      long mg_p = g_magic[pil_idx];
      for(int i = PositionsTotal() - 1; i >= 0; i--)
      {
         ulong tk = PositionGetTicket(i);
         if(tk == 0 || PositionGetString(POSITION_SYMBOL) != _Symbol || PositionGetInteger(POSITION_MAGIC) != mg_p) continue;
         bool seen = false;
         for(int k = 0; k < MAX_PYR_TRACK; k++) if(g_pyr_pos[k].ticket == tk) seen = true;
         if(!seen)
         {
            for(int k = 0; k < MAX_PYR_TRACK; k++)
            {
               if(g_pyr_pos[k].ticket == 0)
               {
                  g_pyr_pos[k].ticket = tk; g_pyr_pos[k].magic = mg_p; g_pyr_pos[k].side = side;
                  g_pyr_pos[k].entry_px = PositionGetDouble(POSITION_PRICE_OPEN);
                  g_pyr_pos[k].init_sl = sl_dist; g_pyr_pos[k].hit_1r = false; g_pyr_pos[k].be_moved = false;
                  GvSavePyrTicket(k);
                  break;
               }
            }
         }
      }
   }

   g_port_trades_day++; g_pil_trades_day[pil_idx]++; g_pil_last_entry_utc[pil_idx] = now_utc;
   if(g_dd_throttled) g_cnt_dd_shield_tr++;
   if(is_tapered) g_cnt_taper_tr++;
   if(g_cl_cnt < MAX_CL_REC) { g_cl_utc[g_cl_cnt] = now_utc; g_cl_side[g_cl_cnt] = side; g_cl_cnt++; }
   else
   {
      for(int i = 1; i < MAX_CL_REC; i++) { g_cl_utc[i - 1] = g_cl_utc[i]; g_cl_side[i - 1] = g_cl_side[i]; }
      g_cl_utc[MAX_CL_REC - 1] = now_utc; g_cl_side[MAX_CL_REC - 1] = side;
   }

   if(pil_idx == PIL_P3A) { g_p3a_ticket = FindFirstOpenForPillar(PIL_P3A); g_p3a_init_sl = sl_dist; }
   else if(partial_tp1_dist > 0.0)
   {
      long mg = g_magic[pil_idx];
      for(int i = PositionsTotal() - 1; i >= 0; i--)
      {
         ulong tk = PositionGetTicket(i);
         if(tk == 0 || PositionGetString(POSITION_SYMBOL) != _Symbol || PositionGetInteger(POSITION_MAGIC) != mg) continue;
         bool tracked = false;
         for(int k = 0; k < MAX_PART_TRACK; k++) if(g_part_pos[k].ticket == tk) tracked = true;
         if(!tracked)
         {
            for(int k = 0; k < MAX_PART_TRACK; k++)
            {
               if(g_part_pos[k].ticket == 0)
               {
                  double op = PositionGetDouble(POSITION_PRICE_OPEN);
                  g_part_pos[k].ticket = tk; g_part_pos[k].magic = mg; g_part_pos[k].side = side;
                  g_part_pos[k].entry_px = op; g_part_pos[k].init_sl = sl_dist;
                  g_part_pos[k].tp1_px = (side == 1) ? (op + partial_tp1_dist) : (op - partial_tp1_dist);
                  g_part_pos[k].half_done = false; g_part_pos[k].best_px = op;
                  GvSavePartialTicket(k);
                  break;
               }
            }
         }
      }
   }
   GvSaveCoreState(true);
   if(InpPushOnTrades)
      NotifyPush(StringFormat("[GOLD v5.06] %s %s %.2f @ %.2f | SL=%.2f | Slip=%+.1fpt",
                              g_pil_name[pil_idx], (side == 1 ? "BUY" : "SELL"), lots, entry_px, sl_px, g_last_fill_slip_pts));
   return true;
}

//+------------------------------------------------------------------+
//| Manage Open Trailing (P3a) & 50% Partial+BE+1R Trail (P2/P5/P9)  |
//+------------------------------------------------------------------+
void ManageOpenPositions(const MqlRates &b1)
{
   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID), ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK), sp = ask - bid;
   double min_stop = (double)SymbolInfoInteger(_Symbol, SYMBOL_TRADE_STOPS_LEVEL) * _Point;

   // Update Risk-Free BE Pyramid MFE (+1.0R) tracker on every closed M1 bar
   for(int k = 0; k < MAX_PYR_TRACK; k++)
   {
      ulong tk = g_pyr_pos[k].ticket;
      if(tk == 0) continue;
      if(!PositionSelectByTicket(tk)) { GvClearPyrTicket(tk); g_pyr_pos[k].ticket = 0; continue; }
      if(!g_pyr_pos[k].hit_1r && g_pyr_pos[k].init_sl > 0.0)
      {
         double fav = (g_pyr_pos[k].side == 1) ? (b1.high - g_pyr_pos[k].entry_px) : (g_pyr_pos[k].entry_px - (b1.low + sp));
         if(fav >= 1.0 * g_pyr_pos[k].init_sl) { g_pyr_pos[k].hit_1r = true; GvSavePyrTicket(k); }
      }
   }

   if(InpEnable_P3a_InstBO)
   {
      ulong tk = FindFirstOpenForPillar(PIL_P3A);
      if(tk == 0) { g_p3a_ticket = 0; g_p3a_init_sl = 0.0; }
      else if(PositionSelectByTicket(tk))
      {
         double op = PositionGetDouble(POSITION_PRICE_OPEN), cur_sl = PositionGetDouble(POSITION_SL), cur_tp = PositionGetDouble(POSITION_TP);
         if(tk != g_p3a_ticket || g_p3a_init_sl <= 0.0)
         {
            g_p3a_ticket = tk; string cm = PositionGetString(POSITION_COMMENT); int p = StringFind(cm, "sl=");
            g_p3a_init_sl = (p >= 0) ? StringToDouble(StringSubstr(cm, p + 3)) : MathMax(op - cur_sl, 0.0);
         }
         if(g_p3a_init_sl > 0.0 && (b1.close - op) >= 1.0 * g_p3a_init_sl)
         {
            double nsl = NormalizeDouble(b1.close - 0.75 * g_p3a_init_sl, _Digits);
            if(nsl > cur_sl + _Point && nsl < bid - min_stop - _Point) ModifyPositionSL(tk, g_magic[PIL_P3A], nsl, cur_tp);
         }
      }
   }

   double lmin = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN), lstep = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP);
   if(lstep <= 0.0) lstep = 0.01;
   int ldig = MathMax(0, (int)MathRound(-MathLog10(lstep)));

   for(int k = 0; k < MAX_PART_TRACK; k++)
   {
      ulong tk = g_part_pos[k].ticket;
      if(tk == 0) continue;
      if(!PositionSelectByTicket(tk)) { GvClearPartialTicket(tk); g_part_pos[k].ticket = 0; continue; }
      long mg = g_part_pos[k].magic;
      int sd = g_part_pos[k].side; double op = g_part_pos[k].entry_px, sld = g_part_pos[k].init_sl;
      double cur_sl = PositionGetDouble(POSITION_SL), cur_tp = PositionGetDouble(POSITION_TP), vol = PositionGetDouble(POSITION_VOLUME);

      if(!g_part_pos[k].half_done)
      {
         bool hit = (sd == 1) ? (b1.high >= g_part_pos[k].tp1_px || bid >= g_part_pos[k].tp1_px)
                              : ((b1.low + sp) <= g_part_pos[k].tp1_px || ask <= g_part_pos[k].tp1_px);
         if(hit)
         {
            if(InpPartialCloseFrac > 0.0 && InpPartialCloseFrac < 1.0)
            {
               double hvol = NormalizeDouble(MathFloor((vol * InpPartialCloseFrac) / lstep) * lstep, ldig);
               if(hvol >= lmin && (vol - hvol) >= lmin) CloseVolumeByTicket(tk, mg, hvol);
            }
            g_part_pos[k].half_done = true;
            if(sd == 1)
            {
               if(b1.high > g_part_pos[k].best_px) g_part_pos[k].best_px = b1.high;
               double be = NormalizeDouble(op + 0.12, _Digits);
               if(be > cur_sl + _Point && be < bid - min_stop - _Point) ModifyPositionSL(tk, mg, be, cur_tp);
            }
            else
            {
               if((b1.low + sp) < g_part_pos[k].best_px) g_part_pos[k].best_px = b1.low + sp;
               double be = NormalizeDouble(op - 0.12, _Digits);
               if((cur_sl == 0.0 || be < cur_sl - _Point) && be > ask + min_stop + _Point) ModifyPositionSL(tk, mg, be, cur_tp);
            }
            GvSavePartialTicket(k);
            if(!g_is_tester && InpPersistState) GlobalVariablesFlush();
            int p_i = MagicToPillar(mg);
            NotifyPush(StringFormat("[GOLD v5.06] %s Partial(%.0f%%)+BE active (#%I64u)",
                                    (p_i >= 0 ? g_pil_name[p_i] : "Pillar"), InpPartialCloseFrac * 100.0, tk));
         }
      }

      if(g_part_pos[k].half_done && PositionSelectByTicket(tk))
      {
         double tr_m = (InpPartialTrailMult > 0.1) ? InpPartialTrailMult : 1.0;
         cur_sl = PositionGetDouble(POSITION_SL);
         if(sd == 1)
         {
            if(b1.close > g_part_pos[k].best_px) { g_part_pos[k].best_px = b1.close; GvSavePartialTicket(k); }
            double nsl = NormalizeDouble(g_part_pos[k].best_px - tr_m * sld, _Digits);
            if(nsl > cur_sl + _Point && nsl < bid - min_stop - _Point) ModifyPositionSL(tk, mg, nsl, cur_tp);
         }
         else
         {
            double ac = b1.close + sp;
            if(ac < g_part_pos[k].best_px) { g_part_pos[k].best_px = ac; GvSavePartialTicket(k); }
            double nsl = NormalizeDouble(g_part_pos[k].best_px + tr_m * sld, _Digits);
            if((cur_sl == 0.0 || nsl < cur_sl - _Point) && nsl > ask + min_stop + _Point) ModifyPositionSL(tk, mg, nsl, cur_tp);
         }
      }
   }
}

bool ComputeM15Donchian(const datetime t0, double &out_m15_atr, double &out_dh, double &out_dl)
{
   MqlRates m15[]; ArraySetAsSeries(m15, false);
   int raw_cnt = CopyRates(_Symbol, PERIOD_M15, 0, 105, m15);
   if(raw_cnt < 25) return false;
   int cnt = raw_cnt;
   while(cnt > 0 && (m15[cnt - 1].time + 900) > t0) cnt--;
   if(cnt < 25) return false;
   double atr = m15[0].high - m15[0].low;
   for(int k = 1; k < cnt; k++)
   {
      double pc = m15[k - 1].close;
      double tr = MathMax(m15[k].high - m15[k].low, MathMax(MathAbs(m15[k].high - pc), MathAbs(m15[k].low - pc)));
      atr = atr + (tr - atr) / 14.0;
   }
   if(atr <= 1e-9) return false;
   double dh = -1e18, dl = 1e18;
   for(int k = cnt - 21; k <= cnt - 2; k++) { if(m15[k].high > dh) dh = m15[k].high; if(m15[k].low < dl) dl = m15[k].low; }
   out_m15_atr = atr; out_dh = dh; out_dl = dl;
   return true;
}

//+------------------------------------------------------------------+
//| Canonical 36-Feature AI Brain v2 Vector (1-to-1 with Python!)    |
//+------------------------------------------------------------------+
void BuildBrainV2Vector(const int fam_id, const int sd, const MqlRates &m1[],
                        const int ny_mins, const int utc_hr, const int py_dow,
                        const double sld, const LiveCrossSnap &sn, double &f[])
{
   double sf = (double)sd, c = m1[0].close;
   double ah1 = g_h1_atr24, ad1 = g_ny_d1_atr, datr = g_datr;
   double vwap = (g_ny_vw_v > 0.0) ? (g_ny_vw_pv / g_ny_vw_v) : c;
   double tv60 = 0.0; for(int i = 0; i < 60; i++) tv60 += (double)m1[i].tick_volume;
   double tv_rel = (tv60 > 1e-9) ? ((double)m1[0].tick_volume / (tv60 / 60.0)) : 1.0;
   double sp_rel = MathMax((double)m1[0].spread, 10.0) / MathMax(g_sp_20d_mean, 10.0);
   double vol_reg = (g_h1_abase_init && g_h1_abase > 1e-9) ? (ah1 / g_h1_abase) : g_nan;
   double h4e = (g_h4_cnt >= 1) ? g_h4_ema20 : g_nan;
   double ep3 = (g_h4_cnt >= 4) ? g_h4_ring[(g_h4_cnt - 4) % 4] : g_nan;

   // Exact 36-feature order matching `apex_v4/features_v4.py` BRAIN_V2_FEATS!
   f[0]  = sf;
   f[1]  = (double)utc_hr;
   f[2]  = (double)py_dow;
   f[3]  = (double)ny_mins;
   f[4]  = vol_reg;
   f[5]  = g_m1_atr14 / ah1;
   f[6]  = ah1 / ad1;
   f[7]  = (g_ny_d_h - g_ny_d_l) / ad1;
   f[8]  = sf * (c - g_ny_d_o) / ah1;
   f[9]  = sf * (c - g_h1_ema50) / ah1;
   f[10] = MathIsValidNumber(h4e) ? (sf * (c - h4e) / ah1) : g_nan;
   f[11] = (MathIsValidNumber(h4e) && MathIsValidNumber(ep3)) ? (sf * (h4e - ep3) / ah1) : g_nan;
   f[12] = sf * (c - m1[15].close) / ah1;
   f[13] = sf * (c - m1[60].close) / ah1;
   f[14] = sf * (c - vwap) / ah1;
   f[15] = sp_rel;
   f[16] = tv_rel;
   f[17] = g_ca_daily_valid ? (sf * g_gold_int_r1d) : g_nan;
   f[18] = g_ca_daily_valid ? (sf * g_gold_int_r5d) : g_nan;
   f[19] = MathIsValidNumber(sn.xag60) ? (sf * sn.xag60) : g_nan;
   f[20] = MathIsValidNumber(sn.usd60) ? (-sf * sn.usd60) : g_nan;
   f[21] = (datr > 1e-6) ? (sld / datr) : g_nan;
   f[22] = (double)fam_id;
   // --- NEW 13 Post-2024 Stationary Features ---
   f[23] = (c > 1e-6) ? ((datr / c) * 10000.0) : g_nan;
   f[24] = g_atr_expand;
   f[25] = (c > 1e-6) ? ((sld / c) * 10000.0) : g_nan;
   f[26] = (datr > 1e-6) ? (sf * (c - g_d_ema20) / datr) : g_nan;
   f[27] = (datr > 1e-6) ? (sf * g_asia_ret / datr) : g_nan;
   f[28] = MathIsValidNumber(sn.aud60)  ? (sf * sn.aud60)   : g_nan;
   f[29] = MathIsValidNumber(sn.gbp60)  ? (sf * sn.gbp60)   : g_nan;
   f[30] = MathIsValidNumber(sn.ejpy60) ? (sf * sn.ejpy60)  : g_nan;
   f[31] = MathIsValidNumber(sn.gjpy60) ? (sf * sn.gjpy60)  : g_nan;
   f[32] = MathIsValidNumber(sn.gsr60)  ? (sf * sn.gsr60)   : g_nan;
   f[33] = g_ca_daily_valid ? (sf * g_gsr_r1d) : g_nan;
   f[34] = MathIsValidNumber(sn.usd6_15)? (-sf * sn.usd6_15): g_nan;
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
}

//+------------------------------------------------------------------+
//| PILLAR 5 (`P5_Round50_AI` — Crisp 22f Binary AI + 50% Partial)   |
//+------------------------------------------------------------------+
void EvaluatePillar5(const MqlRates &m1[], const long utc_s, const int ny_mins,
                     const int utc_hr, const int py_dow, const int ny_year, const LiveCrossSnap &sn)
{
   if(!InpEnable_P5_Round50 || g_h1_cnt < 24 || g_h1_atr24 <= 1e-9 || g_ny_d1_atr <= 1e-9) return;
   double c = m1[0].close, h = m1[0].high, l = m1[0].low, pc = m1[1].close;
   for(int k = 0; k < g_r50_cnt; k++)
      if(!g_r50_armed[k] && MathAbs(c - g_r50_lvl[k]) >= 1.0 * g_h1_atr24) g_r50_armed[k] = true;
   if(ny_mins < 30 || ny_mins >= 21 * 60) return;

   double lu = MathFloor(pc / 50.0) * 50.0 + 50.0, ld = MathCeil(pc / 50.0) * 50.0 - 50.0;
   bool up = (h >= lu), dn = (l <= ld) && (!up);
   if(!up && !dn) return;
   double L = up ? lu : ld; int sd = up ? 1 : -1;

   int found = -1;
   for(int k = 0; k < g_r50_cnt; k++) if(MathAbs(g_r50_lvl[k] - L) < 1e-4) { found = k; break; }
   bool fire = false;
   if(found < 0) { if(g_r50_cnt < 32) { g_r50_lvl[g_r50_cnt] = L; g_r50_armed[g_r50_cnt] = false; g_r50_cnt++; fire = true; } }
   else if(g_r50_armed[found]) { g_r50_armed[found] = false; fire = true; }
   if(!fire) return;

   double sld = ApplyHardStopFloor(1.25 * g_h1_atr24, g_ny_d1_atr, g_h1_atr24, 0.35, 1.25);
   double rem_room = (g_ny_med20_rng > 0.0) ? MathMax(g_ny_med20_rng - (g_ny_d_h - g_ny_d_l), 0.0) : 0.0;
   double r50_up = MathCeil(c / 50.0) * 50.0, r50_dn = MathFloor(c / 50.0) * 50.0;
   double vwap = (g_ny_vw_v > 0.0) ? (g_ny_vw_pv / g_ny_vw_v) : c;
   double cands[5];
   cands[0] = (sd > 0) ? (g_ny_d_h - c) : (c - g_ny_d_l);
   cands[1] = g_has_pd ? ((sd > 0) ? (g_pdh - c) : (c - g_pdl)) : -1.0;
   cands[2] = (sd > 0) ? (r50_up - c) : (c - r50_dn);
   cands[3] = (sd > 0) ? (r50_up + 50.0 - c) : (c - (r50_dn - 50.0));
   cands[4] = (sd > 0) ? (vwap - c) : (c - vwap);
   double d_min = 1e18;
   for(int k = 0; k < 5; k++) if(cands[k] >= sld && cands[k] < d_min) d_min = cands[k];
   if(d_min > 1e17) d_min = sld * 3.0;
   double tp1_dist = MathMax(sld, MathMin(d_min, MathMax(rem_room, sld)));

   double sf = (double)sd;
   double tv60 = 0.0; for(int i = 0; i < 60; i++) tv60 += (double)m1[i].tick_volume;
   double tv_rel = (tv60 > 1e-9) ? ((double)m1[0].tick_volume / (tv60 / 60.0)) : 1.0;
   double sp_rel = MathMax((double)m1[0].spread, 10.0) / MathMax(g_sp_20d_mean, 10.0);
   double vol_reg = (g_h1_abase_init && g_h1_abase > 1e-9) ? (g_h1_atr24 / g_h1_abase) : g_nan;
   double ep3 = (g_h4_cnt >= 4) ? g_h4_ring[(g_h4_cnt - 4) % 4] : g_nan;
   double h4e = (g_h4_cnt >= 1) ? g_h4_ema20 : g_nan;

   double f[22];
   f[0] = sf; f[1] = (double)utc_hr; f[2] = (double)py_dow; f[3] = (double)ny_mins;
   f[4] = vol_reg; f[5] = g_m1_atr14 / g_h1_atr24; f[6] = g_h1_atr24 / g_ny_d1_atr;
   f[7] = (g_ny_d_h - g_ny_d_l) / g_ny_d1_atr; f[8] = sf * (c - g_ny_d_o) / g_ny_d1_atr;
   f[9] = sf * (c - g_h1_ema50) / g_h1_atr24;
   f[10] = MathIsValidNumber(h4e) ? (sf * (c - h4e) / g_ny_d1_atr) : g_nan;
   f[11] = (MathIsValidNumber(h4e) && MathIsValidNumber(ep3)) ? (sf * (h4e - ep3) / g_h1_atr24) : g_nan;
   f[12] = sf * (c - m1[15].close) / g_h1_atr24; f[13] = sf * (c - m1[60].close) / g_h1_atr24;
   f[14] = rem_room / sld; f[15] = tp1_dist / sld; f[16] = sp_rel; f[17] = tv_rel;
   f[18] = g_ca_daily_valid ? (sf * g_gold_int_r1d) : g_nan;
   f[19] = g_ca_daily_valid ? (sf * g_gold_int_r5d) : g_nan;
   f[20] = MathIsValidNumber(sn.xag60) ? (sf * sn.xag60) : g_nan;
   f[21] = MathIsValidNumber(sn.usd60) ? (-sf * sn.usd60) : g_nan;

   double raw_p = Score_P5(ny_year, f);
   double pct_p = CausalLeftPercentile(g_p5_srt, raw_p);
   AppendDayPred(g_p5_dp, raw_p);
   double thr_p5 = InpSmartRelaxP03P07 ? 0.45 : 0.60;
   if(pct_p >= thr_p5)
   {
      double cm = (pct_p >= 0.60) ? CalcConvictionMult(pct_p, 0.60) : 0.60;
      double p5_part = InpP03UseEodRunner ? 0.0 : MathMax(tp1_dist, sld * InpPartialTp1Mult);
      TryEnterPillar(PIL_P5, sd, sld, 0.0, utc_s, p5_part, cm, pct_p, thr_p5, 0);
   }
}

//+------------------------------------------------------------------+
//| PILLAR 7 (`P7_StructLvl_AI` — Pure PD/PW/Asia/H4 + Dual-Head AI) |
//+------------------------------------------------------------------+
void EvaluatePillar7_StructLevels(const MqlRates &m1[], const long utc_s, const int ny_mins,
                                  const int utc_hr, const int py_dow, const int ny_year, const LiveCrossSnap &sn)
{
   if(!InpEnable_P7_StructLv || g_h1_cnt < 24 || g_h1_atr24 <= 1e-9 || g_ny_d1_atr <= 1e-9) return;
   if(ny_mins < 30 || ny_mins >= 21 * 60 + 30) return;

   double pc = m1[1].close, c = m1[0].close;
   double lhi[4], llo[4]; bool lok[4];
   lhi[0] = g_pdh;     llo[0] = g_pdl;     lok[0] = g_has_pd;
   lhi[1] = g_pwh;     llo[1] = g_pwl;     lok[1] = g_has_pw;
   lhi[2] = g_ash;     llo[2] = g_asl;     lok[2] = (g_as_has && ny_mins >= 480);
   lhi[3] = g_prev_b4_h; llo[3] = g_prev_b4_l; lok[3] = g_has_prev_b4;

   for(int g = 0; g < 4; g++)
   {
      if(!lok[g]) continue;
      int fire_sd = 0;
      if(!g_p7_used[g * 2]     && pc <= lhi[g] && c > lhi[g]) { g_p7_used[g * 2] = true;     fire_sd =  1; }
      else if(!g_p7_used[g * 2 + 1] && pc >= llo[g] && c < llo[g]) { g_p7_used[g * 2 + 1] = true; fire_sd = -1; }
      if(fire_sd == 0) continue;

      double sld = ApplyHardStopFloor(1.50 * g_h1_atr24, g_datr, g_h1_atr24, 0.35, 1.50);
      double f[36];
      BuildBrainV2Vector(g, fire_sd, m1, ny_mins, utc_hr, py_dow, sld, sn, f);

      double rc = Score_P7C(ny_year, f), rr = Score_P7R(ny_year, f);
      double pc_ = CausalLeftPercentile(g_p7c_srt, rc);
      double pr_ = CausalLeftPercentile(g_p7r_srt, rr);
      double pd_ = 0.5 * pc_ + 0.5 * pr_;
      AppendDayPred(g_p7c_dp, rc); AppendDayPred(g_p7r_dp, rr);

      double tp_p7 = InpUseOptExits ? (sld * 2.00) : 0.0;
      if(pd_ >= 0.80) TryEnterPillar(PIL_P7, fire_sd, sld, tp_p7, utc_s, 0.0, CalcConvictionMult(pd_, 0.80), pd_, 0.80, g);
   }
}

//+------------------------------------------------------------------+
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
      TryEnterPillar(PIL_V10, sd, sld, sld * 2.00, utc_s, 0.0, CalcConvictionMult(cs, 0.60), cs, 0.60, fid);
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
      TryEnterPillar(PIL_V11, sd, sld, 0.0, utc_s, InpUseOptExits ? (sld * InpPartialTp1Mult) : 0.0, CalcConvictionMult(p3, 0.75), p3, 0.75, 0);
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
      TryEnterPillar(PIL_V12, sd, sld, sld * 1.60, utc_s, 0.0, CalcConvictionMult(pd, 0.75), pd, 0.75, fid);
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
      TryEnterPillar(PIL_V13, sd, sld, sld * 2.00, utc_s, 0.0, CalcConvictionMult(p3, 0.75), p3, 0.75, fid);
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
      TryEnterPillar(PIL_V14, sd, sld, 0.0, utc_s, 0.0, CalcConvictionMult(p3, 0.65), p3, 0.65, fid);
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
      TryEnterPillar(PIL_V15, sd, sld, 0.0, utc_s, InpUseOptExits ? (sld * InpPartialTp1Mult) : 0.0, CalcConvictionMult(cs, 0.70), cs, 0.70, fid);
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
            TryEnterPillar(PIL_V16, sd5, sld, 0.0, utc_s, sld * InpPartialTp1Mult, CalcConvictionMult(pr, 0.65), pr, 0.65, 0);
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
         TryEnterPillar(PIL_V17, sd20, sld, 0.0, utc_s, sld * InpPartialTp1Mult, 1.0);
      }
   }
}

//+------------------------------------------------------------------+
//| PILLAR 11 (`P11_AsiaSGE_AI` — Asia/Shanghai Flow + VG28 + AI)    |
//+------------------------------------------------------------------+
void EvaluatePillar11_AsiaSGE(const MqlRates &m1[], const long utc_s, const int ny_mins,
                              const int utc_hr, const int py_dow, const int ny_year,
                              const bool m5_ended, const LiveCrossSnap &sn)
{
   if(!InpEnable_P11_AsiaSGE || ny_mins < 181 || ny_mins > 450) return;
   if(g_h1_cnt < 24 || g_h1_atr24 <= 1e-9 || g_ny_d1_atr <= 1e-9) return;
   double c = m1[0].close, a = g_h1_atr24;
   double xr15 = sn.xag15, xr60 = sn.xag60;

   int sd = 0, fid = -1;
   // fam 0: SGE ORB break with Silver confirmation
   if(g_sge_has && (g_sge_hi - g_sge_lo) >= 0.20 * a)
   {
      if(!g_sge_u_done && c > g_sge_hi && ((MathIsValidNumber(xr15) && xr15 > 0.08) || (MathIsValidNumber(xr60) && xr60 > 0.14)))
      { g_sge_u_done = true; sd = 1; fid = 0; }
      else if(!g_sge_d_done && c < g_sge_lo && ((MathIsValidNumber(xr15) && xr15 < -0.08) || (MathIsValidNumber(xr60) && xr60 < -0.14)))
      { g_sge_d_done = true; sd = -1; fid = 0; }
   }
   // fam 1: Asia VWAP Trend Pullback on M5 close
   if(sd == 0 && m5_ended && g_ny_vw_v > 0.0)
   {
      double vw = g_ny_vw_pv / g_ny_vw_v, mv = (c - g_ny_d_o) / a, o5 = m1[4].open;
      double l5 = m1[0].low, h5 = m1[0].high;
      for(int k = 1; k < 5; k++) { if(m1[k].low < l5) l5 = m1[k].low; if(m1[k].high > h5) h5 = m1[k].high; }
      if(mv >= 0.40 && l5 <= vw + 0.30 * a && c > vw && c > o5 && MathIsValidNumber(xr60) && xr60 > 0.10) { sd = 1; fid = 1; }
      else if(mv <= -0.40 && h5 >= vw - 0.30 * a && c < vw && c < o5 && MathIsValidNumber(xr60) && xr60 < -0.10) { sd = -1; fid = 1; }
   }
   if(sd == 0) return;

   if(sd == 1  && (utc_s - g_p11_dedup_p) < 2700) return;
   if(sd == -1 && (utc_s - g_p11_dedup_n) < 2700) return;
   if(sd == 1) g_p11_dedup_p = utc_s; else g_p11_dedup_n = utc_s;

   double sld = ApplyHardStopFloor(1.25 * a, g_datr, a, 0.35, 1.25);
   double f[36]; BuildBrainV2Vector(fid, sd, m1, ny_mins, utc_hr, py_dow, sld, sn, f);
   double raw_r = Score_P11(ny_year, f);
   double pct_r = CausalLeftPercentile(g_p11_srt, raw_r);
   AppendDayPred(g_p11_dp, raw_r);

   double thr_p11 = InpSmartRelaxP03P07 ? 0.55 : 0.70;
   if(pct_r >= thr_p11 && PassVG28(c))
   {
      double cm = (pct_r >= 0.70) ? CalcConvictionMult(pct_r, 0.70) : 0.60;
      TryEnterPillar(PIL_P11, sd, sld, sld * 1.60, utc_s, 0.0, cm, pct_r, thr_p11, fid);
   }
}

//+------------------------------------------------------------------+
//| PILLAR 12 (`P12_DipH4_AI` — 4-Sub DIP8 H4 + Dual-Head AI)        |
//+------------------------------------------------------------------+
void EvaluatePillar12_DipH4(const MqlRates &m1[], const long utc_s, const int ny_mins,
                            const int utc_hr, const int py_dow, const int ny_year,
                            const bool m5_ended, const bool m15_ended, const LiveCrossSnap &sn)
{
   if(!InpEnable_P12_DipH4 || ny_mins < 30 || ny_mins >= 21 * 60) return;
   if(g_h1_cnt < 24 || g_h1_atr24 <= 1e-9 || g_ny_d1_atr <= 1e-9 || g_h4_cnt < 4) return;

   double ep50_3 = g_h4_50ring[(g_h4_cnt - 4) % 4];
   int tr4 = (g_h4_ema50 > ep50_3) ? 1 : ((g_h4_ema50 < ep50_3) ? -1 : 0);
   if(tr4 == 0) return;

   double c = m1[0].close, h = m1[0].high, l = m1[0].low, a = g_h1_atr24;
   double vw = (g_ny_vw_v > 0.0) ? (g_ny_vw_pv / g_ny_vw_v) : c;

   int fire_sd = 0, fire_fid = -1;
   // sub 0: VWAP Dip H4 (gap 60m)
   double vd = (c - vw) / a;
   if(tr4 > 0 && vd <= -1.0 && (utc_s - g_p12_sub_p[0]) >= 3600) { g_p12_sub_p[0] = utc_s; fire_sd = 1; fire_fid = 0; }
   else if(tr4 < 0 && vd >= 1.0 && (utc_s - g_p12_sub_n[0]) >= 3600) { g_p12_sub_n[0] = utc_s; fire_sd = -1; fire_fid = 0; }

   // sub 1: M5 RSI14 Dip H4
   if(fire_sd == 0 && m5_ended && g_m5_rc >= 14)
   {
      if(tr4 > 0 && g_m5_rsi14 < 25.0 && (utc_s - g_p12_sub_p[1]) >= 3600) { g_p12_sub_p[1] = utc_s; fire_sd = 1; fire_fid = 1; }
      else if(tr4 < 0 && g_m5_rsi14 > 75.0 && (utc_s - g_p12_sub_n[1]) >= 3600) { g_p12_sub_n[1] = utc_s; fire_sd = -1; fire_fid = 1; }
   }
   // sub 2: M15 RSI2 Dip H4
   if(fire_sd == 0 && m15_ended && g_m15_r2_init)
   {
      if(tr4 > 0 && g_m15_rsi2 < 10.0 && (utc_s - g_p12_sub_p[2]) >= 3600) { g_p12_sub_p[2] = utc_s; fire_sd = 1; fire_fid = 2; }
      else if(tr4 < 0 && g_m15_rsi2 > 90.0 && (utc_s - g_p12_sub_n[2]) >= 3600) { g_p12_sub_n[2] = utc_s; fire_sd = -1; fire_fid = 2; }
   }
   // sub 3: Failed 120m Breakdown/Breakout H4
   if(fire_sd == 0)
   {
      double pl120 = 1e18, ph120 = -1e18;
      for(int k = 1; k <= 120; k++) { if(m1[k].low < pl120) pl120 = m1[k].low; if(m1[k].high > ph120) ph120 = m1[k].high; }
      if(tr4 > 0 && l < pl120 && c > pl120 && (utc_s - g_p12_sub_p[3]) >= 3600) { g_p12_sub_p[3] = utc_s; fire_sd = 1; fire_fid = 3; }
      else if(tr4 < 0 && h > ph120 && c < ph120 && (utc_s - g_p12_sub_n[3]) >= 3600) { g_p12_sub_n[3] = utc_s; fire_sd = -1; fire_fid = 3; }
   }
   if(fire_sd == 0) return;

   // Combined 30m per-side dedup
   if(fire_sd == 1  && (utc_s - g_p12_dedup_p) < 1800) return;
   if(fire_sd == -1 && (utc_s - g_p12_dedup_n) < 1800) return;
   if(fire_sd == 1) g_p12_dedup_p = utc_s; else g_p12_dedup_n = utc_s;

   double sld = ApplyHardStopFloor(1.25 * a, g_datr, a, 0.35, 1.25);
   double f[36]; BuildBrainV2Vector(fire_fid, fire_sd, m1, ny_mins, utc_hr, py_dow, sld, sn, f);
   double rc = Score_P12C(ny_year, f), rr = Score_P12R(ny_year, f);
   double pc_ = CausalLeftPercentile(g_p12c_srt, rc), pr_ = CausalLeftPercentile(g_p12r_srt, rr);
   double pd_ = 0.5 * pc_ + 0.5 * pr_;
   AppendDayPred(g_p12c_dp, rc); AppendDayPred(g_p12r_dp, rr);

   double tp_p12 = InpUseOptExits ? (sld * 2.00) : 0.0;
   if(pd_ >= 0.80) TryEnterPillar(PIL_P12, fire_sd, sld, tp_p12, utc_s, 0.0, CalcConvictionMult(pd_, 0.80), pd_, 0.80, fire_fid);
}

//+------------------------------------------------------------------+
//| PILLAR 13 (`P13_Swarm_AI` — Clean 12-Signal Consensus + VG28)    |
//+------------------------------------------------------------------+
void EvaluatePillar13_Swarm(const MqlRates &m1[], const long utc_s, const int ny_mins,
                            const int utc_hr, const int py_dow, const int ny_year, const LiveCrossSnap &sn)
{
   if(ny_mins < 60 || ny_mins >= 21 * 60 || g_h1_cnt < 24 || g_h1_atr24 <= 1e-9 || !g_m15_init)
   { g_swarm_prev_score = 0; return; }

   double c = m1[0].close, a = g_h1_atr24;
   double vw = (g_ny_vw_v > 0.0) ? (g_ny_vw_pv / g_ny_vw_v) : c;
   int tr4 = 0;
   if(g_h4_cnt >= 4)
   {
      double ep3 = g_h4_ring[(g_h4_cnt - 4) % 4];
      if(c > g_h4_ema20 && g_h4_ema20 > ep3) tr4 = 1;
      else if(c < g_h4_ema20 && g_h4_ema20 < ep3) tr4 = -1;
   }

   int sc = 0;
   if(g_m15_e20 > g_m15_e50) sc++; else if(g_m15_e20 < g_m15_e50) sc--;
   if(c > g_h1_ema20) sc++; else if(c < g_h1_ema20) sc--;
   if(c > g_h1_ema50) sc++; else if(c < g_h1_ema50) sc--;
   sc += tr4;
   if(c > vw) sc++; else if(c < vw) sc--;
   double m15 = (c - m1[15].close) / a; if(m15 > 0.25) sc++; else if(m15 < -0.25) sc--;
   double m60 = (c - m1[60].close) / a; if(m60 > 0.45) sc++; else if(m60 < -0.45) sc--;
   if(g_m15_mh > 0.0) sc++; else if(g_m15_mh < 0.0) sc--;
   if(MathIsValidNumber(sn.xag15))  { if(sn.xag15 > 0.12) sc++; else if(sn.xag15 < -0.12) sc--; }
   if(MathIsValidNumber(sn.xag60))  { if(sn.xag60 > 0.20) sc++; else if(sn.xag60 < -0.20) sc--; }
   if(MathIsValidNumber(sn.usd6_15)){ if(sn.usd6_15 < -0.08) sc++; else if(sn.usd6_15 > 0.08) sc--; }
   if(g_ca_daily_valid)             { if(g_gold_int_r1d > 0.25) sc++; else if(g_gold_int_r1d < -0.25) sc--; }

   int sd = 0;
   if(sc >= 9 && g_swarm_prev_score < 9) sd = 1;
   else if(sc <= -9 && g_swarm_prev_score > -9) sd = -1;
   g_swarm_prev_score = sc;

   if(!InpEnable_P13_Swarm || sd == 0) return;
   if(sd == 1  && (utc_s - g_p13_dedup_p) < 1800) return;
   if(sd == -1 && (utc_s - g_p13_dedup_n) < 1800) return;
   if(sd == 1) g_p13_dedup_p = utc_s; else g_p13_dedup_n = utc_s;

   double sld = ApplyHardStopFloor(1.25 * a, g_datr, a, 0.35, 1.25);
   double f[36]; BuildBrainV2Vector(0, sd, m1, ny_mins, utc_hr, py_dow, sld, sn, f);
   double raw_p = Score_P13(ny_year, f);
   double pct_p = CausalLeftPercentile(g_p13_srt, raw_p);
   AppendDayPred(g_p13_dp, raw_p);

   double tp_p13 = InpUseOptExits ? (sld * 2.00) : 0.0;
   if(pct_p >= 0.80 && PassVG28(c))
      TryEnterPillar(PIL_P13, sd, sld, tp_p13, utc_s, 0.0, CalcConvictionMult(pct_p, 0.80), pct_p, 0.80, 0);
}

//+------------------------------------------------------------------+
//| P18 (`V18_H4Don18_AI` — 3-Day H4 Donchian + CHOP + 44f BIN60)    |
//+------------------------------------------------------------------+
void EvaluateV501_P18_H4Don18(const MqlRates &m1[], const long utc_s, const int ny_mins,
                              const int utc_hr, const int py_dow, const int ny_year,
                              const bool m15_ended, const LiveCrossSnap &sn, const bool allow_entry)
{
   if(!m15_ended) return;
   if(!g_h4_has_prev_ch || g_h1_cnt < 24 || g_h1_atr24 <= 1e-9 || g_h4_cnt < 4) { g_v18_prev_st = 0; return; }
   double c = m1[0].close, a = g_h1_atr24, e4 = g_h4_ema20, e4p = g_h4_ring[(g_h4_cnt - 4) % 4];
   int st = (c > g_h4_prev_ch_hi + 0.05 * a) ? 1 : ((c < g_h4_prev_ch_lo - 0.05 * a) ? -1 : 0);
   int prev_st = g_v18_prev_st;
   g_v18_prev_st = st;

   if(!allow_entry || !InpEnable_V18_H4Don18 || ny_mins < 60 || ny_mins >= 20 * 60 + 30) return;
   int sd = 0;
   if(prev_st == 0 && st == 1 && !g_v18_u_done && e4 >= e4p)       { g_v18_u_done = true; sd =  1; }
   else if(prev_st == 0 && st == -1 && !g_v18_d_done && e4 <= e4p) { g_v18_d_done = true; sd = -1; }
   if(sd == 0) return;

   double sld = ApplyHardStopFloor(1.50 * a, g_datr, a, 0.35, 1.50);
   double f[44]; BuildBrainV3Vector(1, sd, m1, ny_mins, utc_hr, py_dow, sld, sn, f);
   double r3 = Score_V18_3(ny_year, f);
   double p3 = CausalLeftPercentile(g_v18_3_srt, r3);
   AppendDayPred(g_v18_3_dp, r3);

   if(p3 >= 0.60 && PassCHOP(ny_mins))
      TryEnterPillar(PIL_V18, sd, sld, 0.0, utc_s, 0.0, CalcConvictionMult(p3, 0.60), p3, 0.60, 1);
}

//+------------------------------------------------------------------+
//| P19 (`V19_H1Squeeze` — Quiet H1 BB/KC Squeeze Pure Rule 0 ML!)   |
//+------------------------------------------------------------------+
void EvaluateV501_P19_H1Squeeze(const MqlRates &m1[], const long utc_s, const int ny_mins, const bool h1_ended)
{
   if(!InpEnable_V19_H1Sqz || !h1_ended || ny_mins < 60 || ny_mins >= 20 * 60 + 30) return;
   if(g_h1_cnt < 21 || g_h1_atr24 <= 1e-9 || g_h1_prev_box_hi <= g_h1_prev_box_lo) return;
   double a = g_h1_atr24, bhi = g_h1_prev_box_hi, blo = g_h1_prev_box_lo, bw = bhi - blo;
   bool is_sqz = (g_h1_prev_sqz >= 2), is_tight = (bw > 0.30 * a && bw <= 2.40 * a);
   if(!is_sqz && !is_tight) return;

   double o = g_h1_co, h = g_h1_ch, l = g_h1_cl, c = g_h1_cc, rng = h - l;
   if(rng < 0.35 * a || MathAbs(c - o) < 0.45 * rng) return;

   int sd = 0;
   if(c > bhi && c > o) sd = 1;
   else if(c < blo && c < o) sd = -1;
   if(sd == 0) return;

   if(sd == 1  && (utc_s - g_v19_dedup_p) < 7200) return;
   if(sd == -1 && (utc_s - g_v19_dedup_n) < 7200) return;
   if(sd == 1) g_v19_dedup_p = utc_s; else g_v19_dedup_n = utc_s;

   if(PassVG28(c) && PassCHOP(ny_mins))
   {
      double sld = ApplyHardStopFloor(1.50 * a, g_datr, a, 0.35, 1.50);
      TryEnterPillar(PIL_V19, sd, sld, 0.0, utc_s, 0.0, 1.0);
   }
}

void UpdateDashboard(const long now_utc, const double close_px)
{
   if(!InpShowDashboard || (g_is_tester && !MQLInfoInteger(MQL_VISUAL_MODE))) return;
   string n_str = (g_next_news_utc > now_utc) ? StringFormat("in %dm", (int)((g_next_news_utc - now_utc) / 60)) : "none 24h";
   Comment(StringFormat(
      "=== TRIAD v2 LIVE (GOLD APEX v5.06 Core | 17P | Single-Source JSONL | Family Risk) [%s] ===\n"
      "Equity: $%.2f | Day Realized: %+.2f | Halted: %s | BalShield(%dd): %s | VG28: %s\n"
      "Trades Today: %d/%d | Net Open Risk: %+.2f%% / %.1f%% | 20d LiveSp: %.1f pt (Max %.2fx)\n"
      "DATR: $%.2f (%.0f bps) | H1_ATR24: $%.2f | iScore: %+.2f | SlipAvg: %+.1fpt (Max %+.1f) | News: %s",
      (AccountInfoInteger(ACCOUNT_TRADE_MODE) == ACCOUNT_TRADE_MODE_DEMO ? "DEMO" : "REAL"),
      AccountInfoDouble(ACCOUNT_EQUITY), GetRealizedDailyPnL(), (g_daily_halted ? "YES" : "NO"),
      InpDdPeakLookbackDays, (g_dd_throttled ? "THROTTLED" : "NORMAL"), (PassVG28(close_px) ? "ACTIVE" : "SLEEP"),
      g_port_trades_day, InpMaxDailyTrades, EstimateNetOpenDirRiskPct(), InpMaxNetDirRiskPct,
      g_exec_sp_20d_mean, InpMaxRelSpreadMult,
      g_datr, (close_px > 0 ? g_datr / close_px * 10000.0 : 0.0), g_h1_atr24, g_iscore,
      (g_slip_cnt > 0 ? g_slip_sum_pts / (double)g_slip_cnt : 0.0), g_slip_max_pts, n_str
   ));
}

//+------------------------------------------------------------------+
//| Initialization & Deinitialization                                |
//+------------------------------------------------------------------+
int OnInit()
{
   g_is_tester = (bool)MQLInfoInteger(MQL_TESTER);
   if(!g_is_tester && AccountInfoInteger(ACCOUNT_TRADE_MODE) == ACCOUNT_TRADE_MODE_REAL && !InpAllowReal)
   {
      Print("[SAFETY LOCK] Refusing REAL account while InpAllowReal=false. Validate on DEMO first!");
      return(INIT_FAILED);
   }

   g_nan = MathSqrt(-1.0);
   g_initial_balance = AccountInfoDouble(ACCOUNT_BALANCE);
   g_day_start_equity = AccountInfoDouble(ACCOUNT_EQUITY);
   g_eq_peak = g_initial_balance; g_alltime_bal_peak = g_initial_balance;
   g_day_bal_hist[0] = g_initial_balance; g_day_bal_cnt = 1; g_dd_throttled = false;
   g_morn_vwap_frac = g_nan; g_morn_eff = g_nan;
   g_filling_mode = DetectBestFillingMode(_Symbol);

   for(int k = 0; k < NUM_PIL; k++) { g_magic[k] = InpMagicBase + k; g_pil_trades_day[k] = 0; g_pil_last_entry_utc[k] = 0; }
   for(int k = 0; k < MAX_PART_TRACK; k++) g_part_pos[k].ticket = 0;
   for(int k = 0; k < MAX_PYR_TRACK; k++) g_pyr_pos[k].ticket = 0;
   for(int k = 0; k < 4; k++) { g_p12_sub_p[k] = -1000000000; g_p12_sub_n[k] = -1000000000; }
   for(int k = 0; k < 8; k++) g_p7_used[k] = false;

   g_sym_xag = ResolveSymbol(InpSym_XAG,    "XAGUSD", "SILVER");
   g_sym_eur = ResolveSymbol(InpSym_EURUSD, "EURUSD", "");
   g_sym_jpy = ResolveSymbol(InpSym_USDJPY, "USDJPY", "");
   g_sym_cad = ResolveSymbol(InpSym_USDCAD, "USDCAD", "");
   g_sym_chf = ResolveSymbol(InpSym_USDCHF, "USDCHF", "");
   g_sym_aud = ResolveSymbol(InpSym_AUDUSD, "AUDUSD", "");
   g_sym_gbp = ResolveSymbol(InpSym_GBPUSD, "GBPUSD", "");

   g_aud_ready = (StringLen(g_sym_aud) > 0);
   g_gbp_ready = (StringLen(g_sym_gbp) > 0);

   if(StringLen(g_sym_xag) > 0 && StringLen(g_sym_eur) > 0 && StringLen(g_sym_jpy) > 0 &&
      StringLen(g_sym_cad) > 0 && StringLen(g_sym_chf) > 0)
   {
      g_cross_ready = true;
      iBars(_Symbol, PERIOD_H1);
      iBars(g_sym_xag, PERIOD_D1); iBars(g_sym_xag, PERIOD_H1); iBars(g_sym_xag, PERIOD_M1);
      iBars(g_sym_eur, PERIOD_D1); iBars(g_sym_eur, PERIOD_H1); iBars(g_sym_eur, PERIOD_M1);
      iBars(g_sym_jpy, PERIOD_D1); iBars(g_sym_jpy, PERIOD_H1); iBars(g_sym_jpy, PERIOD_M1);
      iBars(g_sym_cad, PERIOD_D1); iBars(g_sym_cad, PERIOD_M1);
      iBars(g_sym_chf, PERIOD_D1); iBars(g_sym_chf, PERIOD_M1);
      if(g_aud_ready) { iBars(g_sym_aud, PERIOD_D1); iBars(g_sym_aud, PERIOD_M1); }
      if(g_gbp_ready) { iBars(g_sym_gbp, PERIOD_D1); iBars(g_sym_gbp, PERIOD_H1); iBars(g_sym_gbp, PERIOD_M1); }
      PrintFormat("[INIT] GOLD APEX v4 Cross-Assets Linked: XAG=%s EUR=%s JPY=%s CAD=%s CHF=%s AUD=%s GBP=%s",
                  g_sym_xag, g_sym_eur, g_sym_jpy, g_sym_cad, g_sym_chf, g_sym_aud, g_sym_gbp);
   }

   g_exec_sp_day_sum = 0.0; g_exec_sp_day_cnt = 0; g_exec_sp_cnt = 0; g_exec_sp_20d_mean = 0.0;
   g_cnt_blk_rel_sp = 0; g_cnt_blk_hard_sp = 0; g_cnt_blk_max_sl = 0; g_cnt_taper_tr = 0;
   g_cnt_dd_shield_tr = 0; g_cnt_blk_dir = 0; g_cnt_blk_margin = 0;
   g_slip_cnt = 0; g_slip_warn_cnt = 0; g_slip_sum_pts = 0.0; g_slip_max_pts = 0.0; g_last_fill_slip_pts = 0.0;
   g_gv_prefix = StringFormat("GAPX506_%I64d_%I64d_", AccountInfoInteger(ACCOUNT_LOGIN), InpMagicBase);
   BootstrapIndicators(TimeCurrent());
   if(!g_is_tester)
   {
      GvRestoreLiveState(TimeCurrent());
      if(!TerminalInfoInteger(TERMINAL_TRADE_ALLOWED) || !AccountInfoInteger(ACCOUNT_TRADE_ALLOWED))
         Print("[VPS WARN] AutoTrading is currently DISABLED in MT5!");
   }
   PrintFormat("[INIT] GOLD_APEX_v5.06 LIVE (17P | P03EOD=%d | Part=%.0f%%@%.2fR/T%.2fR | VPSPersist=%d | Push=%d) Ready on %s | Risk=%.2f%% | Roll%ddBal=%.1f%%->%.2fx | SL=%.2f%%->%.2f%%@%.2fx",
               (int)InpP03UseEodRunner, InpPartialCloseFrac * 100.0, InpPartialTp1Mult, InpPartialTrailMult,
               (int)InpPersistState, (int)InpEnablePushAlerts,
               _Symbol, InpRiskPct, InpDdPeakLookbackDays, InpSoftDdThrottlePct, InpSoftDdMult, InpSlTaperStartPct, InpMaxSlPctPrice, InpSlTaperMult);
   NotifyPush(StringFormat("[GOLD v5.06] Online on %s | Eq=$%.0f | Shield=%d | Risk=%.2f%%", _Symbol, AccountInfoDouble(ACCOUNT_EQUITY), (int)g_dd_throttled, InpRiskPct));
   return(INIT_SUCCEEDED);
}

void OnDeinit(const int reason)
{
   Comment("");
   GvSaveCoreState(true);
   if(!HistorySelect(0, TimeCurrent() + 60)) return;
   int tr_cnt[NUM_PIL], win_cnt[NUM_PIL]; double g_prof[NUM_PIL], g_loss[NUM_PIL];
   ArrayInitialize(tr_cnt, 0); ArrayInitialize(win_cnt, 0); ArrayInitialize(g_prof, 0.0); ArrayInitialize(g_loss, 0.0);

   for(int i = 0; i < HistoryDealsTotal(); i++)
   {
      ulong dt = HistoryDealGetTicket(i);
      if(dt == 0 || HistoryDealGetString(dt, DEAL_SYMBOL) != _Symbol) continue;
      int idx = MagicToPillar(HistoryDealGetInteger(dt, DEAL_MAGIC));
      if(idx < 0) continue;
      long et = HistoryDealGetInteger(dt, DEAL_ENTRY);
      if(et == DEAL_ENTRY_OUT || et == DEAL_ENTRY_INOUT || et == DEAL_ENTRY_OUT_BY)
      {
         double net = HistoryDealGetDouble(dt, DEAL_PROFIT) + HistoryDealGetDouble(dt, DEAL_COMMISSION) + HistoryDealGetDouble(dt, DEAL_SWAP);
         tr_cnt[idx]++;
         if(net > 0.0) { win_cnt[idx]++; g_prof[idx] += net; }
         else          { g_loss[idx] += (-net); }
      }
   }

   Print("==============================================================================");
   Print("GOLD_APEX_v5.06 LIVE (17P + T2-3 RUNNERS + SOFT-SL TAPER + ROLL60D SHIELD + VPS) — PER-PILLAR SUMMARY");
   Print("==============================================================================");
   int tot_tr = 0, tot_w = 0; double tot_gp = 0.0, tot_gl = 0.0;
   for(int k = 0; k < NUM_PIL; k++)
   {
      double wr = (tr_cnt[k] > 0) ? (100.0 * win_cnt[k] / tr_cnt[k]) : 0.0;
      double pf = (g_loss[k] > 1e-9) ? (g_prof[k] / g_loss[k]) : (g_prof[k] > 0.0 ? 99.0 : 0.0);
      PrintFormat("  Magic %I64d %-17s | OutDeals=%4d | WR=%5.1f%% | PF=%5.3f | Net=%+11.2f",
                  g_magic[k], g_pil_name[k], tr_cnt[k], wr, pf, g_prof[k] - g_loss[k]);
      tot_tr += tr_cnt[k]; tot_w += win_cnt[k]; tot_gp += g_prof[k]; tot_gl += g_loss[k];
   }
   double twr = (tot_tr > 0) ? (100.0 * tot_w / tot_tr) : 0.0;
   double tpf = (tot_gl > 1e-9) ? (tot_gp / tot_gl) : (tot_gp > 0.0 ? 99.0 : 0.0);
   Print("------------------------------------------------------------------------------");
   PrintFormat("  TOTAL PORTFOLIO            | OutDeals=%4d | WR=%5.1f%% | PF=%5.3f | Net=%+11.2f",
               tot_tr, twr, tpf, tot_gp - tot_gl);
   double avg_slp = (g_slip_cnt > 0) ? (g_slip_sum_pts / (double)g_slip_cnt) : 0.0;
   PrintFormat("  v5.06 GUARD TELEMETRY      | 20dLiveSp=%.1fpt | BlkRelSp=%I64d | BlkHardSp=%I64d | BlkMaxSL=%I64d | TaperTr=%I64d | ShieldTr=%I64d | BlkDir=%I64d | BlkMgn=%I64d | SlipAvg=%+.1fpt Max=%+.1fpt Warn=%I64d",
               g_exec_sp_20d_mean, g_cnt_blk_rel_sp, g_cnt_blk_hard_sp, g_cnt_blk_max_sl, g_cnt_taper_tr, g_cnt_dd_shield_tr, g_cnt_blk_dir, g_cnt_blk_margin, avg_slp, g_slip_max_pts, g_slip_warn_cnt);
   Print("==============================================================================");
}

//+------------------------------------------------------------------+
//| Main Tick Handler — Strictly Causal Closed-Bar Evaluation (1x/M1)|
//+------------------------------------------------------------------+
void OnTick()
{
   datetime t0 = iTime(_Symbol, PERIOD_M1, 0);
   if(t0 == 0 || t0 == g_last_bar_time) return;
   g_last_bar_time = t0;
   g_bar_counter++;

   MqlDateTime dt0; TimeToStruct(t0, dt0);
   long utc0 = 0; int ny_day0 = 0, ny_mod0 = 0, ny_mins0 = 0, utc_hr0 = 0, py_dow0_ny = 0, ny_year0 = 0;
   ServerToNYClock(t0, utc0, ny_day0, ny_mod0, ny_mins0, utc_hr0, py_dow0_ny, ny_year0);

   int ny_mon0 = (ny_day0 / 100) % 100, ny_d0 = ny_day0 % 100;
   int flat_ny_mins = ((InpFlattenNyHour * 60 + InpFlattenNyMinute) - 18 * 60 + 1440) % 1440;
   if(py_dow0_ny == 4)
      flat_ny_mins = MathMin(flat_ny_mins, ((InpFridayFlatNyHour * 60 + InpFridayFlatNyMinute) - 18 * 60 + 1440) % 1440);
   if(IsUsEarlyCloseHoliday(ny_year0, ny_mon0, ny_d0, py_dow0_ny))
      flat_ny_mins = MathMin(flat_ny_mins, ((InpHolidayFlatNyHour * 60 + InpHolidayFlatNyMin) - 18 * 60 + 1440) % 1440);
   bool is_flat_time = (ny_mins0 >= flat_ny_mins);

   MqlRates m1[]; ArraySetAsSeries(m1, true);
   int n_m1 = CopyRates(_Symbol, PERIOD_M1, 1, 245, m1);
   if(n_m1 < 245) { if(is_flat_time) FlattenPositions(false, "EOD_FLATTEN"); return; }

   datetime t1 = m1[0].time;
   MqlDateTime dt1; TimeToStruct(t1, dt1);
   int srv_day0 = dt0.year * 10000 + dt0.mon * 100 + dt0.day;
   int srv_day1 = dt1.year * 10000 + dt1.mon * 100 + dt1.day;

   long utc1 = 0; int ny_day1 = 0, ny_mod1 = 0, ny_mins1 = 0, utc_hr1 = 0, py_dow1 = 0, ny_year1 = 0;
   ServerToNYClock(t1, utc1, ny_day1, ny_mod1, ny_mins1, utc_hr1, py_dow1, ny_year1);

   // 1. Server-day or NY-day rollover -> sweep any unscheduled carryover immediately!
   if(g_ny_day_key > 0 && ny_day0 != g_ny_day_key)
      FlattenPositions(false, "NY_ROLLOVER_SAFETY");

   if(srv_day0 != g_srv_day_key)
   {
      bool had_prev_day = (g_srv_day_key > 0);
      if(had_prev_day) FlattenPositions(false, "OVERNIGHT_SAFETY");
      g_srv_day_key      = srv_day0;
      g_srv_day_start    = t0 - (dt0.hour * 3600 + dt0.min * 60 + dt0.sec);
      g_day_start_equity = InpCompounded ? AccountInfoDouble(ACCOUNT_EQUITY) : g_initial_balance;
      g_daily_halted     = false;
      g_port_trades_day  = 0;
      g_ca1_fired_today  = false;
      for(int k = 0; k < NUM_PIL; k++) g_pil_trades_day[k] = 0;

      // v5.04 Rolling Closed-Balance Peak DD Shield (1x/day on closed balance — zero floating-equity noise!)
      double cur_bal = AccountInfoDouble(ACCOUNT_BALANCE);
      if(had_prev_day)
      {
         if(g_day_bal_cnt < 256) g_day_bal_hist[g_day_bal_cnt++] = cur_bal;
         else
         {
            for(int j = 1; j < 256; j++) g_day_bal_hist[j - 1] = g_day_bal_hist[j];
            g_day_bal_hist[255] = cur_bal;
         }
      }
      else if(g_day_bal_cnt <= 0) { g_day_bal_hist[0] = cur_bal; g_day_bal_cnt = 1; }
      if(cur_bal > g_alltime_bal_peak) g_alltime_bal_peak = cur_bal;
      double ref_pk = g_alltime_bal_peak;
      if(InpDdPeakLookbackDays > 0)
      {
         int win = MathMin(g_day_bal_cnt, MathMin(InpDdPeakLookbackDays, 256));
         ref_pk = cur_bal;
         for(int j = g_day_bal_cnt - win; j < g_day_bal_cnt; j++)
            if(g_day_bal_hist[j] > ref_pk) ref_pk = g_day_bal_hist[j];
      }
      g_eq_peak = ref_pk;
      bool prev_throt = g_dd_throttled;
      if(InpSoftDdThrottlePct > 0.0 && g_eq_peak > 1.0)
      {
         double dd_now = (g_eq_peak - cur_bal) / g_eq_peak * 100.0;
         if(dd_now >= InpSoftDdThrottlePct) g_dd_throttled = true;
         else if(g_dd_throttled && dd_now <= 0.5 * InpSoftDdThrottlePct) g_dd_throttled = false;
         if(g_dd_throttled != prev_throt)
            NotifyPush(StringFormat("[GOLD v5.06] Roll%dd DD Shield %s (DD=%.2f%%, Bal=$%.0f, Pk=$%.0f)",
                                    InpDdPeakLookbackDays, (g_dd_throttled ? "ACTIVATED" : "RECOVERED"), dd_now, cur_bal, g_eq_peak));
      }
      else g_dd_throttled = false;

      GvSaveCoreState(true);
      GvCleanupClosedTicketVars();
      RefreshDailyIndicators();
   }
   else if(!g_daily_valid || (g_cross_ready && !g_ca_daily_valid))
   {
      RefreshDailyIndicators();
   }

   // 2. ALWAYS update ALL incremental state on EVERY closed M1 bar!

   g_cur_ny_year = ny_year1;
   // Sample actual live-open spread during active sessions (ny_mins 30..1320, excluding 17:00 NY rollover!)
   if(ny_mins0 >= 30 && ny_mins0 < 1320)
   {
      double ask_s = SymbolInfoDouble(_Symbol, SYMBOL_ASK), bid_s = SymbolInfoDouble(_Symbol, SYMBOL_BID);
      if(ask_s > bid_s && _Point > 0.0)
      {
         double sp_live = (ask_s - bid_s) / _Point;
         if(sp_live >= 5.0 && sp_live <= 150.0) { g_exec_sp_day_sum += sp_live; g_exec_sp_day_cnt++; }
      }
   }

   bool m5_ended = false, m15_ended = false, h1_ended = false;
   UpdateIncrementalState(m1[0], utc1, ny_day1, ny_mod1, ny_mins1, py_dow1, ny_year1, m5_ended, m15_ended, h1_ended);

   LiveCrossSnap sn;
   ComputeLiveCrossSnapshot(m1, sn);

   // 3. Mandatory NY-Clock Intraday / Friday / Holiday Flatten (100% Zero Overnight Holds!)
   bool can_trade = (!is_flat_time) && ((t0 - t1) <= 600) && (srv_day1 == srv_day0) && g_daily_valid && (g_datr > 0.0);
   if(is_flat_time)
   {
      EvaluateV5_P14_H1Keltner(m1, utc0, ny_mins1, utc_hr1, py_dow1, ny_year1, h1_ended, sn, false);
      EvaluateV501_P18_H4Don18(m1, utc0, ny_mins1, utc_hr1, py_dow1, ny_year1, m15_ended, sn, false);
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
      double d_pnl = GetRealizedDailyPnL();
      if(d_pnl <= -(InpDailyLossLimitPct / 100.0) * g_day_start_equity)
      {
         g_daily_halted = true;
         GvSaveCoreState(true);
         NotifyPush(StringFormat("[HALT] GOLD v5.06 daily loss limit hit: %+.2f (%.2f%%)", d_pnl, InpDailyLossLimitPct));
      }
   }
   if(g_daily_halted) can_trade = false;

   // Always update stateful breakout trackers; enter ONLY if can_trade!
   EvaluateV5_P14_H1Keltner(m1, utc0, ny_mins1, utc_hr1, py_dow1, ny_year1, h1_ended, sn, can_trade);
   EvaluateV501_P18_H4Don18(m1, utc0, ny_mins1, utc_hr1, py_dow1, ny_year1, m15_ended, sn, can_trade);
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
         TryEnterPillar(PIL_P9, 1, sld, 0.0, utc0, sld * InpPartialTp1Mult);
      }
      else if(!g_p9_d_done && pc1 > g_d10_l && c1 < g_d10_l)
      {
         g_p9_d_done = true;
         double sld = ApplyHardStopFloor(1.50 * g_h1_atr24, g_datr, g_h1_atr24, 0.40, 1.50);
         TryEnterPillar(PIL_P9, -1, sld, 0.0, utc0, sld * InpPartialTp1Mult);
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
   EvaluateV5_P16_P17_Turtles(m1, utc0, ny_mins1, utc_hr1, py_dow1, ny_year1, sn);
   EvaluateV501_P19_H1Squeeze(m1, utc0, ny_mins1, h1_ended);

   // --- PILLAR 2 (`4001`): CA1 Global Ex-USD Intrinsic Demand + Proven Native Broker 1.6R TP ---
   if(InpEnable_P2_Macro && g_cross_ready && g_ca_daily_valid && !g_ca1_fired_today && mod1 >= 540 && mod1 <= 555)
   {
      int side_p2 = (g_iscore >= 0.50) ? 1 : ((g_iscore <= -0.50) ? -1 : 0);
      if(side_p2 != 0)
      {
         double sld = ApplyHardStopFloor(0.60 * g_datr, g_datr, g_h1_atr24, 0.60, 1.0);
         g_ca1_fired_today = true;
         TryEnterPillar(PIL_P2, side_p2, sld, sld * 1.60, utc0);
      }
   }

   // --- PILLAR 6 (`4006`): M15 MACD + VolGate/Macro + Upgraded 36f Huber Meta-AI (keep 70%) ---
   if(InpEnable_P6_MACD_AI && m15_ended && ny_mins1 >= 30 && ny_mins1 < 21 * 60 && g_m15_rc >= 14 && g_h4_cnt >= 4 && g_h1_cnt >= 24)
   {
      if(((g_datr / c1) * 10000.0) >= 100.0 && g_ca_daily_valid)
      {
         double vwap = (g_ny_vw_v > 0.0) ? (g_ny_vw_pv / g_ny_vw_v) : c1;
         double ep3 = g_h4_ring[(g_h4_cnt - 4) % 4];
         int tr4 = (c1 > g_h4_ema20 && g_h4_ema20 > ep3) ? 1 : ((c1 < g_h4_ema20 && g_h4_ema20 < ep3) ? -1 : 0);
         int side_p6 = 0;
         if(g_m15_e20 > g_m15_e50 && g_m15_mhp <= 0.0 && g_m15_mh > 0.0 &&
            g_m15_rsi > 45.0 && g_m15_rsi < 65.0 && c1 > vwap && tr4 > 0 && g_gold_int_r1d >= 0.0) side_p6 = 1;
         else if(g_m15_e20 < g_m15_e50 && g_m15_mhp >= 0.0 && g_m15_mh < 0.0 &&
                 g_m15_rsi > 35.0 && g_m15_rsi < 55.0 && c1 < vwap && tr4 < 0 && g_gold_int_r1d <= 0.0) side_p6 = -1;
         if(side_p6 != 0)
         {
            double sld = ApplyHardStopFloor(1.50 * g_h1_atr24, g_datr, g_h1_atr24, 0.40, 1.50);
            double f[36]; BuildBrainV2Vector(0, side_p6, m1, ny_mins1, utc_hr1, py_dow1, sld, sn, f);
            double raw_r = Score_P6(ny_year1, f);
            double pct_r = CausalLeftPercentile(g_p6_srt, raw_r);
            AppendDayPred(g_p6_dp, raw_r);
            if(pct_r >= 0.30)
               TryEnterPillar(PIL_P6, side_p6, sld, sld * 2.00, utc0, 0.0, CalcConvictionMult(pct_r, 0.30), pct_r, 0.30, 0);
         }
      }
   }

   // --- M15-Closed Structural Core Pillars (P3a, P4, P3c | 08:45..19:00 Server) ---
   if((mod1 % 15) != 14 || mod1 < 525 || mod1 > 1140) return;

   double m15_atr = 0.0, don_h = 0.0, don_l = 0.0;
   if(!ComputeM15Donchian(t0, m15_atr, don_h, don_l)) return;

   double path60 = 0.0;
   for(int k = 0; k < 60; k++) path60 += MathAbs(m1[k].close - m1[k + 1].close);
   double eff60 = (path60 > 1e-9) ? (MathAbs(c1 - m1[60].close) / path60) : 0.0;
   double v15s = 0.0, v240s = 0.0;
   for(int k = 0; k < 240; k++) { double tv = (double)m1[k].tick_volume; v240s += tv; if(k < 15) v15s += tv; }
   double vr = (v240s > 1e-9) ? ((v15s / 15.0) / (v240s / 240.0)) : 1.0;

   if(InpEnable_P3a_InstBO && eff60 >= 0.35 && vr >= 1.25 && c1 > don_h && g_ret_5d > 0.0)
      TryEnterPillar(PIL_P3A, 1, ApplyHardStopFloor(0.45 * g_datr, g_datr, g_h1_atr24, 0.45, 1.0), 0.0, utc0);
}
//+------------------------------------------------------------------+
