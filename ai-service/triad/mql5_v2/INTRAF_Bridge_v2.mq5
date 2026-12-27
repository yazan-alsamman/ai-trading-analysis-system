//+------------------------------------------------------------------+
//| INTRAF_Bridge.mq5  (INTRA-F, docs/INTRA_F.md)                     |
//| Separate copy of INTRA5_Bridge for INTRA-F: fixed-dollar stop      |
//| ($15 per signal in the file), no target, time exit, optional       |
//| FIXED LOT (InpFixedLot, e.g. 0.01) instead of risk-% sizing.       |
//| Live: reads <Common>\Files\intraf_signals.csv                     |
//|   id,sig_utc,side,sl_dist,exit_utc,score,ref_price[,weight] (UTC)  |
//| Tester: reads InpTesterFile (server-time epochs, written by        |
//| scripts/intra_f_export_mt5.py).                                    |
//| Own magic, files, comment prefix (IF_) and global variables (IFX_) |
//| so it never interferes with INTRA5_Bridge on the same terminal.    |
//| Safety: DEMO accounts only unless InpAllowReal = true.             |
//+------------------------------------------------------------------+
#property copyright "trading_senior"
#property version   "2.00"
#property strict
// TRIAD v2 (2026-11-30): copy of INTRAF_Bridge.mq5 + a side cap across all TRIAD brains (InpSideCap,
// InpCapMagics). Nothing else changed. See docs/TRIAD_V2.md.
#include <Trade\Trade.mqh>

input string InpSymbol          = "GOLD";               // symbol to trade
input double InpFixedLot        = 0.01;                 // fixed lots per trade (0 = use InpRiskPct sizing)
input double InpRiskPct         = 0.5;                  // risk per trade, % of equity (only if InpFixedLot = 0)
input double InpTargetR         = 0.0;                  // take-profit in R; INTRA-F tested with NO target (0)
input int    InpMaxOpen         = 0;                    // max open INTRA-F positions (0 = unlimited, as tested)
input double InpMaxOpenRiskPct  = 0.0;                  // max total open risk, % of equity (0 = off)
input double InpDailyLossPct    = 0.0;                  // stop opening new trades after this daily loss % (0 = off)
input int    InpMaxAgeSec       = 120;                  // ignore signals older than this
input int    InpSlippagePts     = 50;                   // max deviation in points
input bool   InpAllowReal       = false;                // allow trading on a NON-demo account
input long   InpMagic           = 550020;               // magic number (INTRA-5 uses 550005, v1.2 550012)
input string InpSignalFile      = "intraf_signals.csv"; // in the terminal Common\Files folder
input string InpDoneFile        = "intraf_done.csv";    // processed signal ids (Common\Files)
input string InpTesterFile      = "intraf_signals_hist.csv"; // Strategy Tester signals (Common\Files, server time)
input int    InpSideCap         = 30;                   // TRIAD v2: max open GOLD positions per SIDE on this account, all TRIAD brains together (0 = off)
input string InpCapMagics       = "550012,550005,550020"; // TRIAD v2: magics counted by the side cap (LEVELS, TREND, SWARM)

CTrade  trade;
long    g_done[];
long    g_sig_id[];
long    g_sig_exit[];
string  g_status = "";
datetime g_day = 0;
double  g_day_start_eq = 0;
bool    g_tester = false;
long    t_id[], t_sig[], t_exit[];
int     t_side[];
double  t_sl[];
int     t_ptr = 0;
int     t_opened = 0, t_skipped = 0;

// live: real UTC; tester: simulated server time (the tester file is written in server-time epochs)
datetime Now() { return g_tester ? TimeCurrent() : TimeGMT(); }

//+------------------------------------------------------------------+
bool IsDone(long id)
{
   for(int k = ArraySize(g_done) - 1; k >= 0; k--)
      if(g_done[k] == id) return true;
   return false;
}

void MarkDone(long id, string why)
{
   int n = ArraySize(g_done);
   ArrayResize(g_done, n + 1);
   g_done[n] = id;
   int h = FileOpen(InpDoneFile, FILE_READ | FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_COMMON | FILE_SHARE_READ);
   if(h != INVALID_HANDLE)
   {
      FileSeek(h, 0, SEEK_END);
      FileWriteString(h, IntegerToString(id) + "," + why + "\r\n");
      FileClose(h);
   }
}

void LoadDone()
{
   ArrayResize(g_done, 0);
   int h = FileOpen(InpDoneFile, FILE_READ | FILE_TXT | FILE_ANSI | FILE_COMMON | FILE_SHARE_READ | FILE_SHARE_WRITE);
   if(h == INVALID_HANDLE) return;
   while(!FileIsEnding(h))
   {
      string line = FileReadString(h);
      string p[];
      if(StringSplit(line, ',', p) >= 1 && StringLen(p[0]) > 0)
      {
         int n = ArraySize(g_done);
         ArrayResize(g_done, n + 1);
         g_done[n] = StringToInteger(p[0]);
      }
   }
   FileClose(h);
}

//+------------------------------------------------------------------+
bool TradingAllowed(string &why)
{
   if(!g_tester && AccountInfoInteger(ACCOUNT_TRADE_MODE) != ACCOUNT_TRADE_MODE_DEMO && !InpAllowReal)
   { why = "NOT A DEMO ACCOUNT - trading blocked (InpAllowReal = false)"; return false; }
   if(!g_tester && (!TerminalInfoInteger(TERMINAL_TRADE_ALLOWED) || !MQLInfoInteger(MQL_TRADE_ALLOWED)))
   { why = "Algo trading is switched off"; return false; }
   if(InpDailyLossPct > 0 && g_day_start_eq > 0)
   {
      double loss = (g_day_start_eq - AccountInfoDouble(ACCOUNT_EQUITY)) / g_day_start_eq * 100.0;
      if(loss >= InpDailyLossPct) { why = StringFormat("daily loss limit hit (%.2f%%)", loss); return false; }
   }
   why = "";
   return true;
}

double PositionRiskMoney(ulong ticket)
{
   if(!PositionSelectByTicket(ticket)) return 0;
   double sl = PositionGetDouble(POSITION_SL), op = PositionGetDouble(POSITION_PRICE_OPEN);
   if(sl <= 0) return 0;
   double ts = SymbolInfoDouble(InpSymbol, SYMBOL_TRADE_TICK_SIZE), tv = SymbolInfoDouble(InpSymbol, SYMBOL_TRADE_TICK_VALUE);
   long type = PositionGetInteger(POSITION_TYPE);
   double dist = (type == POSITION_TYPE_BUY) ? op - sl : sl - op;
   if(dist <= 0) return 0;                       // stop already beyond entry: no risk left
   return dist / ts * tv * PositionGetDouble(POSITION_VOLUME);
}

void OpenStats(int &n, double &risk)
{
   n = 0; risk = 0;
   for(int k = PositionsTotal() - 1; k >= 0; k--)
   {
      ulong t = PositionGetTicket(k);
      if(t == 0) continue;
      if(PositionGetInteger(POSITION_MAGIC) != InpMagic || PositionGetString(POSITION_SYMBOL) != InpSymbol) continue;
      n++;
      risk += PositionRiskMoney(t);
   }
}

double LotsFor(double sl_dist, double risk_money)
{
   double ts = SymbolInfoDouble(InpSymbol, SYMBOL_TRADE_TICK_SIZE), tv = SymbolInfoDouble(InpSymbol, SYMBOL_TRADE_TICK_VALUE);
   double step = SymbolInfoDouble(InpSymbol, SYMBOL_VOLUME_STEP);
   double vmin = SymbolInfoDouble(InpSymbol, SYMBOL_VOLUME_MIN), vmax = SymbolInfoDouble(InpSymbol, SYMBOL_VOLUME_MAX);
   if(ts <= 0 || tv <= 0 || sl_dist <= 0) return 0;
   double per_lot = sl_dist / ts * tv;
   double lots = MathFloor(risk_money / per_lot / step) * step;
   if(lots < vmin) return 0;                     // never round UP past the chosen risk
   return MathMin(lots, vmax);
}


double NormalizeLots(double v)
{
   double step = SymbolInfoDouble(InpSymbol, SYMBOL_VOLUME_STEP);
   double vmin = SymbolInfoDouble(InpSymbol, SYMBOL_VOLUME_MIN), vmax = SymbolInfoDouble(InpSymbol, SYMBOL_VOLUME_MAX);
   if(step <= 0) return 0;
   double lots = MathFloor(v / step + 1e-9) * step;
   if(lots < vmin) return 0;
   return MathMin(lots, vmax);
}

//+------------------------------------------------------------------+
//| TRIAD v2 side cap (docs/TRIAD_V2.md): counts open positions of    |
//| ALL TRIAD magics on this account and symbol, on one side.         |
//+------------------------------------------------------------------+
long g_cap_magics[];

void ParseCapMagics()
{
   string p[];
   int n = StringSplit(InpCapMagics, ',', p);
   ArrayResize(g_cap_magics, 0);
   for(int k = 0; k < n; k++)
   {
      StringTrimLeft(p[k]); StringTrimRight(p[k]);
      if(StringLen(p[k]) == 0) continue;
      int m = ArraySize(g_cap_magics);
      ArrayResize(g_cap_magics, m + 1);
      g_cap_magics[m] = StringToInteger(p[k]);
   }
   bool own = false;
   for(int k = 0; k < ArraySize(g_cap_magics); k++) if(g_cap_magics[k] == InpMagic) own = true;
   if(!own) { int m = ArraySize(g_cap_magics); ArrayResize(g_cap_magics, m + 1); g_cap_magics[m] = InpMagic; }
}

bool IsCapMagic(long mg)
{
   for(int k = 0; k < ArraySize(g_cap_magics); k++) if(g_cap_magics[k] == mg) return true;
   return false;
}

int SideCount(int side)
{
   int n = 0;
   for(int k = PositionsTotal() - 1; k >= 0; k--)
   {
      ulong t = PositionGetTicket(k);
      if(t == 0) continue;
      if(PositionGetString(POSITION_SYMBOL) != InpSymbol || !IsCapMagic(PositionGetInteger(POSITION_MAGIC))) continue;
      long type = PositionGetInteger(POSITION_TYPE);
      if((side > 0 && type == POSITION_TYPE_BUY) || (side < 0 && type == POSITION_TYPE_SELL)) n++;
   }
   return n;
}

// opens one signal; returns true if a position was opened. `why` = what happened (for the done-file / tester counts)
bool OpenSignal(long id, int side, double sl_dist, long ex, string &why, double weight = 1.0)
{
   int nopen; double risk_open;
   OpenStats(nopen, risk_open);
   double eq = AccountInfoDouble(ACCOUNT_EQUITY);
   double ts_ = SymbolInfoDouble(InpSymbol, SYMBOL_TRADE_TICK_SIZE), tv_ = SymbolInfoDouble(InpSymbol, SYMBOL_TRADE_TICK_VALUE);
   double risk_money = (InpFixedLot > 0 && ts_ > 0) ? sl_dist / ts_ * tv_ * InpFixedLot * MathMax(weight, 0.0)
                                                    : eq * InpRiskPct / 100.0 * MathMax(weight, 0.0);
   if(InpMaxOpen > 0 && nopen >= InpMaxOpen) { why = "max-open"; return false; }
   if(InpSideCap > 0 && SideCount(side) >= InpSideCap) { why = "side-cap"; return false; }   // TRIAD v2
   if(InpMaxOpenRiskPct > 0 && (risk_open + risk_money) / eq * 100.0 > InpMaxOpenRiskPct) { why = "max-open-risk"; return false; }
   double lots = InpFixedLot > 0 ? NormalizeLots(InpFixedLot * MathMax(weight, 0.0)) : LotsFor(sl_dist, risk_money);
   if(lots <= 0) { why = "lot-below-min"; return false; }
   bool res;
   string cm = "IF_" + IntegerToString(id);
   if(side > 0)
   {
      double ask = SymbolInfoDouble(InpSymbol, SYMBOL_ASK);
      double tp = InpTargetR > 0 ? NormalizeDouble(ask + InpTargetR * sl_dist, _Digits) : 0;
      res = trade.Buy(lots, InpSymbol, 0, NormalizeDouble(ask - sl_dist, _Digits), tp, cm);
   }
   else
   {
      double bid = SymbolInfoDouble(InpSymbol, SYMBOL_BID);
      double tp = InpTargetR > 0 ? NormalizeDouble(bid - InpTargetR * sl_dist, _Digits) : 0;
      res = trade.Sell(lots, InpSymbol, 0, NormalizeDouble(bid + sl_dist, _Digits), tp, cm);
   }
   if(res && (trade.ResultRetcode() == TRADE_RETCODE_DONE || trade.ResultRetcode() == TRADE_RETCODE_PLACED))
   {
      ulong pos = trade.ResultOrder();
      GlobalVariableSet("IFX_" + IntegerToString((long)pos), (double)ex);     // exit time, survives restarts
      why = StringFormat("opened %.2f lots", lots);
      if(!g_tester)
         PrintFormat("INTRAF opened %s %.2f lots, stop %.2f, exit %s UTC (id %I64d)", side > 0 ? "BUY" : "SELL", lots, sl_dist,
                     TimeToString((datetime)ex), id);
      return true;
   }
   why = "order-failed:" + IntegerToString(trade.ResultRetcode());
   PrintFormat("INTRAF order failed (id %I64d): %d %s", id, trade.ResultRetcode(), trade.ResultRetcodeDescription());
   return false;
}

void LoadTester()
{
   int h = FileOpen(InpTesterFile, FILE_READ | FILE_TXT | FILE_ANSI | FILE_COMMON | FILE_SHARE_READ);
   if(h == INVALID_HANDLE) { Print("INTRAF tester: cannot open Common/Files/", InpTesterFile); return; }
   int n = 0;
   while(!FileIsEnding(h))
   {
      string p[];
      if(StringSplit(FileReadString(h), ',', p) < 5 || p[0] == "id") continue;
      ArrayResize(t_id, n + 1); ArrayResize(t_sig, n + 1); ArrayResize(t_side, n + 1); ArrayResize(t_sl, n + 1); ArrayResize(t_exit, n + 1);
      t_id[n] = StringToInteger(p[0]); t_sig[n] = StringToInteger(p[1]); t_side[n] = (int)StringToInteger(p[2]);
      t_sl[n] = StringToDouble(p[3]); t_exit[n] = StringToInteger(p[4]);
      n++;
   }
   FileClose(h);
   PrintFormat("INTRAF tester: %d signals loaded", n);
}

void TesterStep()
{
   long now = (long)TimeCurrent();
   string why;
   bool ok = TradingAllowed(why);
   while(t_ptr < ArraySize(t_id) && t_sig[t_ptr] <= now)
   {
      long age = now - t_sig[t_ptr];
      if(age <= InpMaxAgeSec && t_exit[t_ptr] > now + 60 && ok)
      {
         string res_txt;
         if(OpenSignal(t_id[t_ptr], t_side[t_ptr], t_sl[t_ptr], t_exit[t_ptr], res_txt)) t_opened++; else t_skipped++;
      }
      else t_skipped++;
      t_ptr++;
   }
}

//+------------------------------------------------------------------+
void ReadSignals()
{
   int h = FileOpen(InpSignalFile, FILE_READ | FILE_TXT | FILE_ANSI | FILE_COMMON | FILE_SHARE_READ | FILE_SHARE_WRITE);
   if(h == INVALID_HANDLE) { g_status = "waiting for " + InpSignalFile; return; }
   ArrayResize(g_sig_id, 0); ArrayResize(g_sig_exit, 0);
   string why;
   bool ok = TradingAllowed(why);
   datetime now = Now();
   while(!FileIsEnding(h))
   {
      string line = FileReadString(h);
      string p[];
      if(StringSplit(line, ',', p) < 7) continue;
      if(p[0] == "id") continue;
      long id = StringToInteger(p[0]);
      long sig = StringToInteger(p[1]);
      int side = (int)StringToInteger(p[2]);
      double sl_dist = StringToDouble(p[3]);
      long ex = StringToInteger(p[4]);
      int n = ArraySize(g_sig_id);
      ArrayResize(g_sig_id, n + 1); ArrayResize(g_sig_exit, n + 1);
      g_sig_id[n] = id; g_sig_exit[n] = ex;
      if(IsDone(id)) continue;
      long age = (long)now - sig;
      if(age > InpMaxAgeSec || age < -120) { MarkDone(id, "stale"); continue; }
      if(ex <= (long)now + 60) { MarkDone(id, "exit-time-passed"); continue; }
      if(!ok) { MarkDone(id, "blocked:" + why); continue; }
      double w = (ArraySize(p) >= 8 && StringLen(p[7]) > 0) ? StringToDouble(p[7]) : 1.0;
      string res_txt;
      OpenSignal(id, side, sl_dist, ex, res_txt, w);
      MarkDone(id, res_txt);
   }
   FileClose(h);
}

long ExitFor(ulong ticket, string comment)
{
   string gv = "IFX_" + IntegerToString((long)ticket);
   if(GlobalVariableCheck(gv)) return (long)GlobalVariableGet(gv);
   if(StringFind(comment, "IF_") == 0)
   {
      long id = StringToInteger(StringSubstr(comment, 3));
      for(int k = 0; k < ArraySize(g_sig_id); k++)
         if(g_sig_id[k] == id) return g_sig_exit[k];
   }
   return 0;
}

void ManageExits()
{
   datetime now = Now();
   for(int k = PositionsTotal() - 1; k >= 0; k--)
   {
      ulong t = PositionGetTicket(k);
      if(t == 0) continue;
      if(PositionGetInteger(POSITION_MAGIC) != InpMagic || PositionGetString(POSITION_SYMBOL) != InpSymbol) continue;
      long ex = ExitFor(t, PositionGetString(POSITION_COMMENT));
      if(ex > 0 && (long)now >= ex)
      {
         if(trade.PositionClose(t))
         {
            GlobalVariableDel("IFX_" + IntegerToString((long)t));
            PrintFormat("INTRAF time exit, ticket %I64u", t);
         }
      }
   }
   // tidy exit-time variables of positions that are gone (once a minute)
   static long last_tidy = 0;
   if((long)now / 60 == last_tidy) return;
   last_tidy = (long)now / 60;
   for(int g = GlobalVariablesTotal() - 1; g >= 0; g--)
   {
      string nm = GlobalVariableName(g);
      if(StringFind(nm, "IFX_") != 0) continue;
      ulong tk = (ulong)StringToInteger(StringSubstr(nm, 4));
      if(!PositionSelectByTicket(tk) && (long)GlobalVariableGet(nm) < (long)now - 86400) GlobalVariableDel(nm);
   }
}

void DayRoll()
{
   MqlDateTime d; TimeToStruct(Now(), d);
   datetime day = StringToTime(StringFormat("%04d.%02d.%02d", d.year, d.mon, d.day));
   if(day != g_day) { g_day = day; g_day_start_eq = AccountInfoDouble(ACCOUNT_EQUITY); }
}

//+------------------------------------------------------------------+
int OnInit()
{
   trade.SetExpertMagicNumber(InpMagic);
   ParseCapMagics();                                   // TRIAD v2
   trade.SetDeviationInPoints(InpSlippagePts);
   trade.SetTypeFillingBySymbol(InpSymbol);
   if(!SymbolSelect(InpSymbol, true)) { Print("INTRAF: symbol not found: ", InpSymbol); return INIT_FAILED; }
   if(AccountInfoInteger(ACCOUNT_MARGIN_MODE) != ACCOUNT_MARGIN_MODE_RETAIL_HEDGING)
      Print("INTRAF WARNING: account is not HEDGING - several positions on the same symbol will be netted.");
   g_tester = (bool)MQLInfoInteger(MQL_TESTER);
   DayRoll();
   if(g_tester) { LoadTester(); return INIT_SUCCEEDED; }
   LoadDone();
   EventSetTimer(1);
   return INIT_SUCCEEDED;
}

void OnTick()
{
   if(!g_tester) return;
   DayRoll();
   ManageExits();
   TesterStep();
}

void OnDeinit(const int reason)
{
   EventKillTimer(); Comment("");
   if(g_tester) PrintFormat("INTRAF tester: opened %d, skipped %d of %d signals", t_opened, t_skipped, ArraySize(t_id));
}

void OnTimer()
{
   DayRoll();
   ManageExits();
   ReadSignals();
   string why; bool ok = TradingAllowed(why);
   int n; double r; OpenStats(n, r);
   double eq = AccountInfoDouble(ACCOUNT_EQUITY);
   Comment(StringFormat("INTRA-F bridge | %s | open %d | open risk %.2f%% | size %s | %s",
                        ok ? "ACTIVE" : "BLOCKED: " + why, n, eq > 0 ? r / eq * 100 : 0, InpFixedLot > 0 ? DoubleToString(InpFixedLot, 2) + " lot" : DoubleToString(InpRiskPct, 2) + "%", g_status));
}
