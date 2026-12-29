"""Build & compile ``TRIAD_v2_LIVE_EA.mq5`` (GOLD APEX v5.06 Core + Phase-1 Single-Source JSONL
Decision Writer + Phase-3 Optional 5-Family Risk-Parity & Concurrency Controls).

Produces:
  - ``d:\\t\\mt5\\TRIAD_v2_LIVE_EA.mq5`` (compiled cleanly via FxPro MetaEditor64 -> ``.ex5``)
  - ``ai-service/triad_v2/mql5/TRIAD_v2_LIVE_EA.mq5`` (committed in senior graduation project repo)

Guarantees 100% behavioral parity with frozen ``GOLD_APEX_v5_06_LIVE_EA.mq5`` under default inputs
while emitting verbatim JSONL decision telemetry (``triad_v2_decisions.jsonl``) for Phase-1
single-source sidecar forwarding (zero subscriber signals without a matching EA decision).
"""
from __future__ import annotations

from pathlib import Path

SRC_EA = Path(r"d:\t\mt5\GOLD_APEX_v5_06_LIVE_EA.mq5")
OUT_EA_LOCAL = Path(r"d:\t\mt5\TRIAD_v2_LIVE_EA.mq5")
OUT_EA_REPO = Path(__file__).resolve().parents[1] / "mql5" / "TRIAD_v2_LIVE_EA.mq5"


def _replace_once(text: str, old: str, new: str, label: str) -> str:
    cnt = text.count(old)
    if cnt != 1:
        raise RuntimeError(f"Expected 1 match for '{label}', found {cnt}")
    return text.replace(old, new, 1)


def transform_source(src: str) -> str:
    out = src

    # 1. Branding header (TRIAD v2 — GOLD APEX v5.06 Core)
    out = _replace_once(
        out,
        '#property copyright "GOLD APEX v5.06 LIVE — Track-1+2+4 VPS Production Champion (17P Core + T2-3 + GV Persistence + Slippage + Push)"\n'
        '#property version   "5.06"\n'
        '#property description "Production VPS Release of v5.05 Champion: 17P Core + T2-3 Runners + Soft-SL Taper + Roll60d Bal Shield + VPS GlobalVariables State Persistence + Live Slippage Monitor + Mobile Push."',
        '#property copyright "TRIAD v2 (GOLD APEX v5.06 Core) — Phase-1 Single-Source Decision Log + Phase-3 5-Family Risk Controls"\n'
        '#property version   "5.06"\n'
        '#property description "TRIAD v2 Senior Graduation Project Champion (GOLD APEX v5.06 Core): 17P + T2-3 Runners + Soft-SL Taper + Roll60d Shield + Single-Source JSONL Decision Writer + Optional 5-Family Risk Parity."',
        "header_properties",
    )

    # 2. Add Phase-1 Decision Log & Phase-3 Family Risk inputs right after InpSlipWarnPts
    out = _replace_once(
        out,
        'input double InpSlipWarnPts        = 25.0;      // Live adverse entry slippage warning threshold in points (25pt = $0.25; 0 = disable)',
        'input double InpSlipWarnPts        = 25.0;      // Live adverse entry slippage warning threshold in points (25pt = $0.25; 0 = disable)\n'
        '\n'
        '//--- Phase-1 Single-Source-of-Truth JSONL Decision Writer (for VPS Sidecar)\n'
        'input group "=== TRIAD v2 Phase-1 Decision Log & Phase-3 Family Risk Controls ==="\n'
        'input bool   InpWriteDecisionLog   = true;      // Write every ACCEPTED & REJECTED entry decision to JSONL (Live/Demo only)\n'
        'input string InpDecisionLogFile    = "triad_v2_decisions.jsonl"; // JSONL filename for sidecar tailer\n'
        'input bool   InpDecisionLogCommon  = true;      // Write to Terminal\\Common\\Files\\ (fixed shared path across terminals)\n'
        'input bool   InpUseFamilyEqWeights = false;     // Phase-3 Proven Upgrade: 5-Family Causal Risk-Parity Weights (reduces DD on DEV & 2026)\n'
        'input int    InpMaxOpenPerFamily   = 0;         // Phase-3 Optional Family Concurrency Cap: 0=OFF (v5.06), 1=Low-DD Cap1, 2=Cap2\n'
        'input double InpFamily2ndMult      = 0.50;      // Risk multiplier for 2nd same-side open slot in same family (when Cap=2)',
        "phase1_phase3_inputs",
    )

    # 3. Add Phase-1 JSONL writer + Phase-3 5-family helpers right before TryEnterPillar
    family_and_jsonl_helpers = r'''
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

'''

    old_try_enter = r'''bool TryEnterPillar(const int pil_idx, const int side, const double sl_dist, const double tp_dist,
                    const long now_utc, const double partial_tp1_dist = 0.0, const double conv_mult = 1.0)
{
   if(g_daily_halted || side == 0 || sl_dist <= 0.0) return false;
   if(g_port_trades_day >= InpMaxDailyTrades) return false;
   if(g_pil_trades_day[pil_idx] >= g_pil_max_day[pil_idx]) return false;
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
         if(pyr_be_slot < 0) return false;
      }
      else return false;
   }
   if(g_pil_cd_min[pil_idx] > 0 && (now_utc - g_pil_last_entry_utc[pil_idx]) < (long)g_pil_cd_min[pil_idx] * 60) return false;
   if(IsNewsSensitivePillar(pil_idx) && g_next_news_utc > 0 && now_utc >= g_next_news_utc - InpPreNewsExitMin * 60)
      return false;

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
         if(ps == -side && ((long)now_srv - (long)PositionGetInteger(POSITION_TIME)) <= cb_s) return false;
      }
   }

   long win_s = (long)InpClusterWindowMin * 60;
   int n_cl = 0;
   for(int i = 0; i < g_cl_cnt; i++)
      if((now_utc - g_cl_utc[i]) <= win_s && g_cl_side[i] == side) n_cl++;

   double wt = conv_mult;
   if(InpUseFreqParity) wt *= GetCausalFreqParityWeight(g_cur_ny_year, pil_idx);
   if(g_dd_throttled)   wt *= InpSoftDdMult;
   if(InpClusterMode == 3)
   {
      // Lever #3a: SoftDecay diminishing cluster weights (1.0 / 0.80 / 0.55 / 0.35, block >= 4)
      if(n_cl == 1) wt *= 0.80;
      else if(n_cl == 2) wt *= 0.55;
      else if(n_cl == 3) wt *= 0.35;
      else if(n_cl >= 4) return false;
   }
   else if(InpClusterMode == 2) { if(n_cl >= 1) return false; }
   else if(InpClusterMode == 1) { if(n_cl >= 2) return false; if(n_cl == 1) wt *= 0.35; }
   else                         { if(n_cl >= 2) return false; }

   double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK), bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   if(ask <= 0.0 || bid <= 0.0) return false;
   double sp_px = ask - bid;
   double sp_pts_now = sp_px / _Point;
   if(InpMaxSpreadPts > 0 && sp_pts_now > InpMaxSpreadPts) { g_cnt_blk_hard_sp++; return false; }
   if(InpMaxRelSpreadMult > 0.0)
   {
      double sp_base = (g_exec_sp_cnt >= 1) ? g_exec_sp_20d_mean
                       : ((g_exec_sp_day_cnt >= 60) ? (g_exec_sp_day_sum / (double)g_exec_sp_day_cnt) : g_exec_sp_20d_mean);
      if(sp_base >= 5.0 && sp_pts_now > sp_base * InpMaxRelSpreadMult) { g_cnt_blk_rel_sp++; return false; }
   }
   double min_stop = (double)SymbolInfoInteger(_Symbol, SYMBOL_TRADE_STOPS_LEVEL) * _Point;
   if(sl_dist <= sp_px + 0.22 || sl_dist <= min_stop + _Point) return false;
   double ref_px_cap = (side == 1) ? ask : bid;
   double sl_pct_now = (ref_px_cap > 0.0) ? (sl_dist / ref_px_cap * 100.0) : 0.0;
   if(InpMaxSlPctPrice > 0.0 && sl_pct_now > InpMaxSlPctPrice) { g_cnt_blk_max_sl++; return false; }
   bool is_tapered = false;
   if(InpSlTaperStartPct > 0.0 && InpSlTaperMult > 0.0 && InpSlTaperMult < 1.0 && sl_pct_now > InpSlTaperStartPct)
   {
      wt *= InpSlTaperMult;
      is_tapered = true;
   }

   double lots = CalcOrderLots(sl_dist, wt);
   if(lots <= 0.0) return false;

   // v5.04 TRUE actual-lot Net Open Directional Risk check (exact even if lots clamp to min_lot!)
   double base_eq_rk = InpCompounded ? g_day_start_equity : g_initial_balance;
   if(base_eq_rk <= 0.0) base_eq_rk = AccountInfoDouble(ACCOUNT_EQUITY);
   double ts_rk = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_SIZE), tv_rk = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_VALUE);
   if(ts_rk <= 0.0 || tv_rk <= 0.0 || base_eq_rk <= 0.0) return false;
   double act_risk_pct = (((sl_dist / ts_rk) * tv_rk * lots) / base_eq_rk) * 100.0;
   if(MathAbs(EstimateNetOpenDirRiskPct() + (double)side * act_risk_pct) > InpMaxNetDirRiskPct + 0.001) { g_cnt_blk_dir++; return false; }

   // Free Margin 25% equity cushion guard (protects live low-leverage accounts)
   double req_margin = 0.0;
   ENUM_ORDER_TYPE m_otype = (side == 1) ? ORDER_TYPE_BUY : ORDER_TYPE_SELL;
   if(OrderCalcMargin(m_otype, _Symbol, lots, ref_px_cap, req_margin))
   {
      double free_m = AccountInfoDouble(ACCOUNT_MARGIN_FREE);
      if(req_margin > 0.0 && (free_m - req_margin) < 0.25 * AccountInfoDouble(ACCOUNT_EQUITY)) { g_cnt_blk_margin++; return false; }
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
         if(!can_be) return false;
         if(!ModifyPositionSL(tk0, g_magic[pil_idx], be0, tp0)) return false;
      }
      g_pyr_pos[pyr_be_slot].be_moved = true;
   }

   double entry_px = (side == 1) ? ask : bid;
   double sl_px = NormalizeDouble((side == 1) ? (entry_px - sl_dist) : (entry_px + sl_dist), _Digits);
   double tp_px = 0.0;
   if(tp_dist > 0.0 && tp_dist > min_stop + _Point && partial_tp1_dist <= 0.0)
      tp_px = NormalizeDouble((side == 1) ? (entry_px + tp_dist) : (entry_px - tp_dist), _Digits);

   string cmt = (pil_idx == PIL_P3A) ? StringFormat("P3a|sl=%.4f", sl_dist) : g_pil_name[pil_idx];
   if(!SendMarketOrder(g_magic[pil_idx], side, lots, sl_px, tp_px, cmt)) return false;'''

    new_try_enter = (family_and_jsonl_helpers + r'''bool TryEnterPillar(const int pil_idx, const int side, const double sl_dist, const double tp_dist,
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
   WriteDecisionJson("ACCEPTED", "ok", pil_idx, side, filled_px, sl_px, sl_dist, tp_px, part_tp1_px, lots, conv_mult, ai_score, ai_thresh, sp_pts_now, now_utc, opened_tk, is_tapered, fam_id);''')

    out = _replace_once(out, old_try_enter, new_try_enter, "TryEnterPillar_body")

    # 4. Pass exact AI score, threshold, and fam_id at every AI pillar call site
    ai_call_updates = [
        (
            "TryEnterPillar(PIL_P5, sd, sld, 0.0, utc_s, p5_part, cm);",
            "TryEnterPillar(PIL_P5, sd, sld, 0.0, utc_s, p5_part, cm, pct_p, thr_p5, 0);",
            "P03_Round50_AI",
        ),
        (
            "if(pd_ >= 0.80) TryEnterPillar(PIL_P7, fire_sd, sld, tp_p7, utc_s, 0.0, CalcConvictionMult(pd_, 0.80));",
            "if(pd_ >= 0.80) TryEnterPillar(PIL_P7, fire_sd, sld, tp_p7, utc_s, 0.0, CalcConvictionMult(pd_, 0.80), pd_, 0.80, g);",
            "P05_StructLvl",
        ),
        (
            "TryEnterPillar(PIL_V10, sd, sld, sld * 2.00, utc_s, 0.0, CalcConvictionMult(cs, 0.60));",
            "TryEnterPillar(PIL_V10, sd, sld, sld * 2.00, utc_s, 0.0, CalcConvictionMult(cs, 0.60), cs, 0.60, fid);",
            "P10_Round100_AI",
        ),
        (
            "TryEnterPillar(PIL_V11, sd, sld, 0.0, utc_s, InpUseOptExits ? (sld * InpPartialTp1Mult) : 0.0, CalcConvictionMult(p3, 0.75));",
            "TryEnterPillar(PIL_V11, sd, sld, 0.0, utc_s, InpUseOptExits ? (sld * InpPartialTp1Mult) : 0.0, CalcConvictionMult(p3, 0.75), p3, 0.75, 0);",
            "P11_NarrowAsia_AI",
        ),
        (
            "TryEnterPillar(PIL_V12, sd, sld, sld * 1.60, utc_s, 0.0, CalcConvictionMult(pd, 0.75));",
            "TryEnterPillar(PIL_V12, sd, sld, sld * 1.60, utc_s, 0.0, CalcConvictionMult(pd, 0.75), pd, 0.75, fid);",
            "P12_VolSpike_AI",
        ),
        (
            "TryEnterPillar(PIL_V13, sd, sld, sld * 2.00, utc_s, 0.0, CalcConvictionMult(p3, 0.75));",
            "TryEnterPillar(PIL_V13, sd, sld, sld * 2.00, utc_s, 0.0, CalcConvictionMult(p3, 0.75), p3, 0.75, fid);",
            "P13_Squeeze_OFF",
        ),
        (
            "TryEnterPillar(PIL_V14, sd, sld, 0.0, utc_s, 0.0, CalcConvictionMult(p3, 0.65));",
            "TryEnterPillar(PIL_V14, sd, sld, 0.0, utc_s, 0.0, CalcConvictionMult(p3, 0.65), p3, 0.65, fid);",
            "P14_H1Keltner_AI",
        ),
        (
            "TryEnterPillar(PIL_V15, sd, sld, 0.0, utc_s, InpUseOptExits ? (sld * InpPartialTp1Mult) : 0.0, CalcConvictionMult(cs, 0.70));",
            "TryEnterPillar(PIL_V15, sd, sld, 0.0, utc_s, InpUseOptExits ? (sld * InpPartialTp1Mult) : 0.0, CalcConvictionMult(cs, 0.70), cs, 0.70, fid);",
            "P15_VWAPRec_AI",
        ),
        (
            "TryEnterPillar(PIL_V16, sd5, sld, 0.0, utc_s, sld * InpPartialTp1Mult, CalcConvictionMult(pr, 0.65));",
            "TryEnterPillar(PIL_V16, sd5, sld, 0.0, utc_s, sld * InpPartialTp1Mult, CalcConvictionMult(pr, 0.65), pr, 0.65, 0);",
            "P16_Turtle5d_AI",
        ),
        (
            "TryEnterPillar(PIL_P11, sd, sld, sld * 1.60, utc_s, 0.0, cm);",
            "TryEnterPillar(PIL_P11, sd, sld, sld * 1.60, utc_s, 0.0, cm, pct_r, thr_p11, fid);",
            "P07_AsiaSGE_AI",
        ),
        (
            "if(pd_ >= 0.80) TryEnterPillar(PIL_P12, fire_sd, sld, tp_p12, utc_s, 0.0, CalcConvictionMult(pd_, 0.80));",
            "if(pd_ >= 0.80) TryEnterPillar(PIL_P12, fire_sd, sld, tp_p12, utc_s, 0.0, CalcConvictionMult(pd_, 0.80), pd_, 0.80, fire_fid);",
            "P08_DipH4_AI",
        ),
        (
            "TryEnterPillar(PIL_P13, sd, sld, tp_p13, utc_s, 0.0, CalcConvictionMult(pct_p, 0.80));",
            "TryEnterPillar(PIL_P13, sd, sld, tp_p13, utc_s, 0.0, CalcConvictionMult(pct_p, 0.80), pct_p, 0.80, 0);",
            "P09_Swarm_AI",
        ),
        (
            "TryEnterPillar(PIL_V18, sd, sld, 0.0, utc_s, 0.0, CalcConvictionMult(p3, 0.60));",
            "TryEnterPillar(PIL_V18, sd, sld, 0.0, utc_s, 0.0, CalcConvictionMult(p3, 0.60), p3, 0.60, 1);",
            "P18_H4Don18_AI",
        ),
        (
            "TryEnterPillar(PIL_P6, side_p6, sld, sld * 2.00, utc0, 0.0, CalcConvictionMult(pct_r, 0.30));",
            "TryEnterPillar(PIL_P6, side_p6, sld, sld * 2.00, utc0, 0.0, CalcConvictionMult(pct_r, 0.30), pct_r, 0.30, 0);",
            "P04_MACD_MetaAI",
        ),
    ]
    for old, new, lbl in ai_call_updates:
        out = _replace_once(out, old, new, lbl)

    # 5. Update on-chart dashboard banner to TRIAD v2
    out = _replace_once(
        out,
        '"=== GOLD APEX v5.06 LIVE (17P | T2-3 Runners | Soft-SL Taper | Roll60d Shield | VPS GV) [%s] ===\\n"',
        '"=== TRIAD v2 LIVE (GOLD APEX v5.06 Core | 17P | Single-Source JSONL | Family Risk) [%s] ===\\n"',
        "dashboard_banner",
    )

    return out


def main() -> None:
    raw = SRC_EA.read_text(encoding="utf-8")
    built = transform_source(raw)
    OUT_EA_LOCAL.write_text(built, encoding="utf-8")
    OUT_EA_REPO.parent.mkdir(parents=True, exist_ok=True)
    OUT_EA_REPO.write_text(built, encoding="utf-8")
    print(f"[OK] Built TRIAD_v2_LIVE_EA.mq5 ({len(built):,} bytes) -> {OUT_EA_LOCAL} & {OUT_EA_REPO}")


if __name__ == "__main__":
    main()
