//+------------------------------------------------------------------+
//| RefReplay.mq5                                                    |
//| Replays the reference book (BOOK5 + TRIAD) trade list exported   |
//| by gold_ai/experiments/ref_mt5_export.py (ref_trades.csv) inside |
//| the Strategy Tester, with the broker's real spreads, commission  |
//| and swaps. Entry/exit decisions come from the file; SL/TP and    |
//| the $50 trailing second half are managed here.                   |
//| Needs a HEDGING account (many positions, both sides at once).    |
//+------------------------------------------------------------------+
#property copyright "gold_ai"
#property version   "1.00"
#property tester_file "ref_trades.csv"

#include <Trade\Trade.mqh>

input string InpFile          = "ref_trades.csv"; // trade list (MQL5\Files, or Common\Files)
input double InpRiskPct       = 0.25;   // % of base balance risked per 1R at weight 1
input bool   InpCompound      = false;  // false: base = starting balance; true: current balance
input bool   InpIncludeSunday = true;   // include TRIAD trades dated Sunday (Monday Asia open)
input string InpEngines       = "ALL";  // ALL or a list, e.g. "MODEL,$50,ZONES,LEVELS,COMP,T_LEVELS,T_TREND,T_SWARM"
input bool   InpMinLotUp      = false;  // lot below the minimum: true = trade the minimum lot, false = skip
input int    InpMaxLateSec    = 300;    // skip an entry if the first tick comes later than this after its time
input double InpExtraCommLot  = 0.0;    // extra round-turn commission per lot in $ (only if the tester charges none)
input double InpBeCostUsd     = 0.07;   // $ per oz added to break-even when the trailing half arms (commission)
input ulong  InpMagic         = 5051;
input string InpResultFile    = "ref_replay_results.csv"; // written to Common\Files at the end

struct Row
  {
   long     id;
   string   grp;
   int      leg;
   string   eng;
   int      side;
   datetime tin;
   datetime tout;
   double   sl;
   double   tp;
   int      trail;
   double   w;
   double   rpy;
   int      sun;
  };

struct Pos
  {
   ulong    ticket;
   int      row;
   double   fill;
   double   lots;
   double   risk_usd;
   double   sib_tp;     // price where the sibling first half takes profit (trail legs)
   bool     armed;
   double   best;
   double   be;         // break-even level once armed
   double   cur_sl;
   datetime opened;
  };

struct Done
  {
   int      row;
   datetime opened;
   datetime closed;
   double   lots;
   double   fill;
   double   pnl;
   double   r;
  };

Row    rows[];
Pos    open_[];
Done   done[];
int    nxt = 0;
double base_balance = 0;
double csize = 100;
CTrade trade;
int    n_late = 0, n_minlot = 0, n_filter = 0, n_sunday = 0, n_fail = 0, n_before = 0;

//+------------------------------------------------------------------+
bool EngineOn(const string e)
  {
   if(InpEngines == "ALL" || InpEngines == "")
      return true;
   string parts[];
   int k = StringSplit(InpEngines, ',', parts);
   for(int i = 0; i < k; i++)
     {
      string p = parts[i];
      StringTrimLeft(p);
      StringTrimRight(p);
      if(p == e)
         return true;
     }
   return false;
  }

//+------------------------------------------------------------------+
bool LoadRows()
  {
   int h = FileOpen(InpFile, FILE_READ | FILE_CSV | FILE_ANSI, ';');
   if(h == INVALID_HANDLE)
      h = FileOpen(InpFile, FILE_READ | FILE_CSV | FILE_ANSI | FILE_COMMON, ';');
   if(h == INVALID_HANDLE)
     {
      PrintFormat("Cannot open %s (put it in MQL5\\Files or Terminal\\Common\\Files). Error %d", InpFile, GetLastError());
      return false;
     }
   for(int i = 0; i < 13 && !FileIsEnding(h); i++)   // header
      FileReadString(h);
   int n = 0;
   ArrayResize(rows, 0, 20000);
   while(!FileIsEnding(h))
     {
      string sid = FileReadString(h);
      if(sid == "")
         break;
      Row r;
      r.id    = StringToInteger(sid);
      r.grp   = FileReadString(h);
      r.leg   = (int)StringToInteger(FileReadString(h));
      r.eng   = FileReadString(h);
      r.side  = (int)StringToInteger(FileReadString(h));
      r.tin   = StringToTime(FileReadString(h));
      r.tout  = StringToTime(FileReadString(h));
      r.sl    = StringToDouble(FileReadString(h));
      r.tp    = StringToDouble(FileReadString(h));
      r.trail = (int)StringToInteger(FileReadString(h));
      r.w     = StringToDouble(FileReadString(h));
      r.rpy   = StringToDouble(FileReadString(h));
      r.sun   = (int)StringToInteger(FileReadString(h));
      ArrayResize(rows, n + 1, 20000);
      rows[n++] = r;
     }
   FileClose(h);
   PrintFormat("Loaded %d legs from %s (first %s, last %s)", n, InpFile,
               n > 0 ? TimeToString(rows[0].tin) : "-", n > 0 ? TimeToString(rows[n - 1].tin) : "-");
   return n > 0;
  }

//+------------------------------------------------------------------+
int OnInit()
  {
   if(AccountInfoInteger(ACCOUNT_MARGIN_MODE) != ACCOUNT_MARGIN_MODE_RETAIL_HEDGING)
     {
      Print("RefReplay needs a HEDGING account: many positions are open at the same time, on both sides.");
      return INIT_FAILED;
     }
   if(!LoadRows())
      return INIT_FAILED;
   csize = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_CONTRACT_SIZE);
   base_balance = AccountInfoDouble(ACCOUNT_BALANCE);
   trade.SetExpertMagicNumber(InpMagic);
   trade.SetDeviationInPoints(1000);
   trade.SetTypeFillingBySymbol(_Symbol);
   PrintFormat("Symbol %s, contract %.0f oz, base balance %.2f, risk %.3f%% per 1R", _Symbol, csize, base_balance, InpRiskPct);
   return INIT_SUCCEEDED;
  }

//+------------------------------------------------------------------+
double LotFor(const Row &r)
  {
   double base = InpCompound ? AccountInfoDouble(ACCOUNT_BALANCE) : base_balance;
   double risk = base * InpRiskPct / 100.0 * r.w;
   if(r.sl <= 0 || risk <= 0)
      return 0;
   double lots = risk / (r.sl * csize);
   double step = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP);
   double vmin = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN);
   double vmax = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MAX);
   lots = MathFloor(lots / step) * step;
   if(lots < vmin)
     {
      if(!InpMinLotUp)
         return -1;
      lots = vmin;
     }
   return MathMin(lots, vmax);
  }

//+------------------------------------------------------------------+
void OpenRow(const int i)
  {
   Row r = rows[i];
   double lots = LotFor(r);
   if(lots < 0)
     {
      n_minlot++;
      return;
     }
   if(lots == 0)
     {
      n_fail++;
      return;
     }
   double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK), bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   double px = r.side > 0 ? ask : bid;
   double sl = NormalizeDouble(px - r.side * r.sl, _Digits);
   double tp = r.tp > 0 ? NormalizeDouble(px + r.side * r.tp, _Digits) : 0.0;
   string cmt = StringFormat("%s#%I64d", r.eng, r.id);
   bool ok = r.side > 0 ? trade.Buy(lots, _Symbol, 0, sl, tp, cmt) : trade.Sell(lots, _Symbol, 0, sl, tp, cmt);
   if(!ok || trade.ResultRetcode() != TRADE_RETCODE_DONE)
     {
      n_fail++;
      PrintFormat("open failed %s: %d %s", cmt, trade.ResultRetcode(), trade.ResultRetcodeDescription());
      return;
     }
   ulong deal = trade.ResultDeal();
   ulong ticket = 0;
   if(HistoryDealSelect(deal))
      ticket = (ulong)HistoryDealGetInteger(deal, DEAL_POSITION_ID);
   if(ticket == 0)
      ticket = trade.ResultOrder();
   double fill = trade.ResultPrice() > 0 ? trade.ResultPrice() : px;
   if(PositionSelectByTicket(ticket))      // re-anchor SL/TP to the real fill
     {
      double sl2 = NormalizeDouble(fill - r.side * r.sl, _Digits);
      double tp2 = r.tp > 0 ? NormalizeDouble(fill + r.side * r.tp, _Digits) : 0.0;
      if(MathAbs(sl2 - sl) > _Point || MathAbs(tp2 - tp) > _Point)
         trade.PositionModify(ticket, sl2, tp2);
      sl = sl2;
     }
   Pos p;
   p.ticket = ticket;
   p.row = i;
   p.fill = fill;
   p.lots = lots;
   p.risk_usd = lots * r.sl * csize;
   p.sib_tp = 0;
   p.armed = false;
   p.best = fill;
   p.cur_sl = sl;
   p.opened = TimeCurrent();
   p.be = fill + r.side * ((ask - bid) + InpBeCostUsd);
   if(r.trail == 1 && i > 0 && rows[i - 1].grp == r.grp && rows[i - 1].tp > 0)
      p.sib_tp = fill + r.side * rows[i - 1].tp;
   int n = ArraySize(open_);
   ArrayResize(open_, n + 1, 1000);
   open_[n] = p;
  }

//+------------------------------------------------------------------+
void Record(const int k)
  {
   Pos p = open_[k];
   double pnl = 0;
   datetime closed = TimeCurrent();
   if(HistorySelectByPosition(p.ticket))
     {
      int nd = HistoryDealsTotal();
      for(int j = 0; j < nd; j++)
        {
         ulong d = HistoryDealGetTicket(j);
         pnl += HistoryDealGetDouble(d, DEAL_PROFIT) + HistoryDealGetDouble(d, DEAL_COMMISSION) + HistoryDealGetDouble(d, DEAL_SWAP);
         if(HistoryDealGetInteger(d, DEAL_ENTRY) == DEAL_ENTRY_OUT)
            closed = (datetime)HistoryDealGetInteger(d, DEAL_TIME);
        }
     }
   pnl -= InpExtraCommLot * p.lots;
   Done x;
   x.row = p.row;
   x.opened = p.opened;
   x.closed = closed;
   x.lots = p.lots;
   x.fill = p.fill;
   x.pnl = pnl;
   x.r = p.risk_usd > 0 ? pnl / p.risk_usd : 0;
   int n = ArraySize(done);
   ArrayResize(done, n + 1, 20000);
   done[n] = x;
  }

//+------------------------------------------------------------------+
void Manage()
  {
   datetime now = TimeCurrent();
   double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK), bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   for(int k = ArraySize(open_) - 1; k >= 0; k--)
     {
      Row r = rows[open_[k].row];
      if(!PositionSelectByTicket(open_[k].ticket))          // closed by SL/TP on the server
        {
         Record(k);
         ArrayRemove(open_, k, 1);
         continue;
        }
      if(now >= r.tout)                                     // exit time from the file
        {
         if(trade.PositionClose(open_[k].ticket))
           {
            Record(k);
            ArrayRemove(open_, k, 1);
           }
         continue;
        }
      if(r.trail == 1 && open_[k].sib_tp > 0)               // $50 second half: trail 1R behind the best after the first half's target
        {
         double mark = r.side > 0 ? bid : ask;
         if(!open_[k].armed && r.side * (mark - open_[k].sib_tp) >= 0)
            open_[k].armed = true;
         open_[k].best = r.side > 0 ? MathMax(open_[k].best, bid) : MathMin(open_[k].best, ask);
         if(open_[k].armed)
           {
            double want = r.side > 0 ? MathMax(open_[k].be, open_[k].best - r.sl) : MathMin(open_[k].be, open_[k].best + r.sl);
            want = NormalizeDouble(want, _Digits);
            if(r.side * (want - open_[k].cur_sl) > 10 * _Point && r.side * (mark - want) > 0)
              {
               if(trade.PositionModify(open_[k].ticket, want, PositionGetDouble(POSITION_TP)))
                  open_[k].cur_sl = want;
              }
           }
        }
     }
  }

//+------------------------------------------------------------------+
void OnTick()
  {
   datetime now = TimeCurrent();
   int n = ArraySize(rows);
   while(nxt < n && rows[nxt].tin <= now)
     {
      Row r = rows[nxt];
      if(!InpIncludeSunday && r.sun == 1)
         n_sunday++;
      else
         if(!EngineOn(r.eng))
            n_filter++;
         else
            if(now - r.tin > InpMaxLateSec)
              {
               if(ArraySize(done) == 0 && ArraySize(open_) == 0 && n_late == 0 && now - r.tin > 86400)
                  n_before++;                                  // rows before the tester start
               else
                  n_late++;
              }
            else
               OpenRow(nxt);
      nxt++;
     }
   Manage();
  }

//+------------------------------------------------------------------+
void OnDeinit(const int reason)
  {
   for(int k = ArraySize(open_) - 1; k >= 0; k--)
     {
      if(PositionSelectByTicket(open_[k].ticket))
         trade.PositionClose(open_[k].ticket);
      Record(k);
     }
   ArrayResize(open_, 0);
   string engs[] = {"MODEL", "$50", "ZONES", "LEVELS", "COMP", "T_LEVELS", "T_TREND", "T_SWARM"};
   double tot_book = 0, tot_book_py = 0, tot_pnl = 0;
   int nt = ArraySize(done);
   PrintFormat("=== RefReplay: %d legs closed | skipped: late %d, below min lot %d, engine filter %d, Sunday %d, failed %d, before start %d",
               nt, n_late, n_minlot, n_filter, n_sunday, n_fail, n_before);
   for(int e = 0; e < ArraySize(engs); e++)
     {
      int c = 0;
      double sr = 0, sb = 0, sbp = 0, sp = 0;
      for(int i = 0; i < nt; i++)
        {
         Row r = rows[done[i].row];
         if(r.eng != engs[e])
            continue;
         c++;
         sr += done[i].r;
         sb += done[i].r * r.w;
         sbp += r.rpy * r.w;
         sp += done[i].pnl;
        }
      if(c > 0)
         PrintFormat("%-9s legs %5d | R/leg MT5 %+.3f | book R MT5 %+8.1f vs Python %+8.1f | P&L %+.2f", engs[e], c, sr / c, sb, sbp, sp);
      tot_book += sb;
      tot_book_py += sbp;
      tot_pnl += sp;
     }
   PrintFormat("TOTAL book R MT5 %+.1f vs Python %+.1f | P&L %+.2f", tot_book, tot_book_py, tot_pnl);
   int h = FileOpen(InpResultFile, FILE_WRITE | FILE_CSV | FILE_ANSI | FILE_COMMON, ';');
   if(h != INVALID_HANDLE)
     {
      FileWrite(h, "id", "grp", "leg", "engine", "side", "entry_file", "opened", "closed", "lots", "fill", "pnl", "r_mt5", "r_py", "weight", "sunday");
      for(int i = 0; i < nt; i++)
        {
         Row r = rows[done[i].row];
         FileWrite(h, r.id, r.grp, r.leg, r.eng, r.side, TimeToString(r.tin), TimeToString(done[i].opened, TIME_DATE | TIME_SECONDS),
                   TimeToString(done[i].closed, TIME_DATE | TIME_SECONDS), DoubleToString(done[i].lots, 2), DoubleToString(done[i].fill, _Digits),
                   DoubleToString(done[i].pnl, 2), DoubleToString(done[i].r, 4), DoubleToString(r.rpy, 4), DoubleToString(r.w, 4), r.sun);
        }
      FileClose(h);
      PrintFormat("Per-trade results: Common\\Files\\%s", InpResultFile);
     }
  }
//+------------------------------------------------------------------+
