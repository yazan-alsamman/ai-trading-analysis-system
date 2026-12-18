//+------------------------------------------------------------------+
//| GoldDataExport.mq5                                               |
//| Exports everything the research phase needs, as CSV files in     |
//| <Data Folder>\MQL5\Files\gold_export\                            |
//|   spec.csv      symbol + account specification, server GMT offset|
//|   m1_<SYM>.csv  M1 bars (time = server time, unix seconds)       |
//|   ticks_<SYM>.csv  bid/ask ticks (time_msc = server time, ms)    |
//|   news.csv      economic calendar events (server time)           |
//|   deals.csv     account deal history                             |
//|   summary.csv   row counts and covered date ranges               |
//| Run it on any chart; set "Max bars in chart" to Unlimited first. |
//+------------------------------------------------------------------+
#property copyright "Gold Engine"
#property version   "1.00"
#property script_show_inputs

input string InpSymbol       = "GOLD"; // Symbol to export
input int    InpYearsM1      = 5;      // Years of M1 bars
input int    InpDaysTicks    = 30;     // Days of ticks (0 = skip)
input int    InpYearsNews    = 5;      // Years of calendar events (0 = skip)
input string InpNewsCurrency = "USD";  // Calendar currency
input int    InpYearsDeals   = 3;      // Years of deal history (0 = skip)

#define OUT_DIR "gold_export"

string g_sym;
int    g_digits;
int    g_summary = INVALID_HANDLE;

//--- helpers --------------------------------------------------------
string P(double v)        { return DoubleToString(v, g_digits); }
string T(datetime t)      { return TimeToString(t, TIME_DATE | TIME_SECONDS); }
string Clean(string s)
  {
   StringReplace(s, ",", ";");
   StringReplace(s, "\r", " ");
   StringReplace(s, "\n", " ");
   return s;
  }

int OpenCsv(string name)
  {
   int h = FileOpen(OUT_DIR + "\\" + name, FILE_WRITE | FILE_CSV | FILE_ANSI, ',');
   if(h == INVALID_HANDLE)
      PrintFormat("Cannot open %s, error %d", name, GetLastError());
   return h;
  }

void KV(int h, string k, string v) { FileWrite(h, k, v); }

void Summary(string part, long rows, string first, string last, string note)
  {
   if(g_summary != INVALID_HANDLE)
      FileWrite(g_summary, part, rows, first, last, Clean(note));
   PrintFormat("%s: %I64d rows, %s .. %s %s", part, rows, first, last, note);
  }

//--- spec -----------------------------------------------------------
void ExportSpec()
  {
   int h = OpenCsv("spec.csv");
   if(h == INVALID_HANDLE)
      return;
   FileWrite(h, "key", "value");

   long offset = (long)TimeTradeServer() - (long)TimeGMT();
   offset = (long)MathRound(offset / 900.0) * 900;   // round to 15 minutes

   KV(h, "symbol", g_sym);
   KV(h, "description", Clean(SymbolInfoString(g_sym, SYMBOL_DESCRIPTION)));
   KV(h, "export_time_server", T(TimeTradeServer()));
   KV(h, "export_time_gmt", T(TimeGMT()));
   KV(h, "server_gmt_offset_sec", IntegerToString(offset));
   KV(h, "terminal_build", IntegerToString(TerminalInfoInteger(TERMINAL_BUILD)));
   KV(h, "terminal_maxbars", IntegerToString(TerminalInfoInteger(TERMINAL_MAXBARS)));

   KV(h, "account_company", Clean(AccountInfoString(ACCOUNT_COMPANY)));
   KV(h, "account_server", Clean(AccountInfoString(ACCOUNT_SERVER)));
   KV(h, "account_currency", AccountInfoString(ACCOUNT_CURRENCY));
   KV(h, "account_leverage", IntegerToString(AccountInfoInteger(ACCOUNT_LEVERAGE)));
   KV(h, "account_trade_mode", EnumToString((ENUM_ACCOUNT_TRADE_MODE)AccountInfoInteger(ACCOUNT_TRADE_MODE)));
   KV(h, "account_margin_mode", EnumToString((ENUM_ACCOUNT_MARGIN_MODE)AccountInfoInteger(ACCOUNT_MARGIN_MODE)));
   KV(h, "account_margin_so_call", DoubleToString(AccountInfoDouble(ACCOUNT_MARGIN_SO_CALL), 2));
   KV(h, "account_margin_so_so", DoubleToString(AccountInfoDouble(ACCOUNT_MARGIN_SO_SO), 2));

   KV(h, "digits", IntegerToString(g_digits));
   KV(h, "point", DoubleToString(SymbolInfoDouble(g_sym, SYMBOL_POINT), 8));
   KV(h, "contract_size", DoubleToString(SymbolInfoDouble(g_sym, SYMBOL_TRADE_CONTRACT_SIZE), 2));
   KV(h, "tick_size", DoubleToString(SymbolInfoDouble(g_sym, SYMBOL_TRADE_TICK_SIZE), 8));
   KV(h, "tick_value", DoubleToString(SymbolInfoDouble(g_sym, SYMBOL_TRADE_TICK_VALUE), 8));
   KV(h, "tick_value_profit", DoubleToString(SymbolInfoDouble(g_sym, SYMBOL_TRADE_TICK_VALUE_PROFIT), 8));
   KV(h, "tick_value_loss", DoubleToString(SymbolInfoDouble(g_sym, SYMBOL_TRADE_TICK_VALUE_LOSS), 8));
   KV(h, "volume_min", DoubleToString(SymbolInfoDouble(g_sym, SYMBOL_VOLUME_MIN), 2));
   KV(h, "volume_max", DoubleToString(SymbolInfoDouble(g_sym, SYMBOL_VOLUME_MAX), 2));
   KV(h, "volume_step", DoubleToString(SymbolInfoDouble(g_sym, SYMBOL_VOLUME_STEP), 2));
   KV(h, "stops_level_points", IntegerToString(SymbolInfoInteger(g_sym, SYMBOL_TRADE_STOPS_LEVEL)));
   KV(h, "freeze_level_points", IntegerToString(SymbolInfoInteger(g_sym, SYMBOL_TRADE_FREEZE_LEVEL)));
   KV(h, "spread_now_points", IntegerToString(SymbolInfoInteger(g_sym, SYMBOL_SPREAD)));
   KV(h, "spread_float", SymbolInfoInteger(g_sym, SYMBOL_SPREAD_FLOAT) ? "true" : "false");
   KV(h, "calc_mode", EnumToString((ENUM_SYMBOL_CALC_MODE)SymbolInfoInteger(g_sym, SYMBOL_TRADE_CALC_MODE)));
   KV(h, "trade_mode", EnumToString((ENUM_SYMBOL_TRADE_MODE)SymbolInfoInteger(g_sym, SYMBOL_TRADE_MODE)));
   KV(h, "execution_mode", EnumToString((ENUM_SYMBOL_TRADE_EXECUTION)SymbolInfoInteger(g_sym, SYMBOL_TRADE_EXEMODE)));
   KV(h, "filling_flags", IntegerToString(SymbolInfoInteger(g_sym, SYMBOL_FILLING_MODE)));
   KV(h, "swap_mode", EnumToString((ENUM_SYMBOL_SWAP_MODE)SymbolInfoInteger(g_sym, SYMBOL_SWAP_MODE)));
   KV(h, "swap_long", DoubleToString(SymbolInfoDouble(g_sym, SYMBOL_SWAP_LONG), 4));
   KV(h, "swap_short", DoubleToString(SymbolInfoDouble(g_sym, SYMBOL_SWAP_SHORT), 4));
   KV(h, "swap_triple_day", EnumToString((ENUM_DAY_OF_WEEK)SymbolInfoInteger(g_sym, SYMBOL_SWAP_ROLLOVER3DAYS)));
   KV(h, "margin_hedged", DoubleToString(SymbolInfoDouble(g_sym, SYMBOL_MARGIN_HEDGED), 2));

   double margin = 0.0;
   if(OrderCalcMargin(ORDER_TYPE_BUY, g_sym, 1.0, SymbolInfoDouble(g_sym, SYMBOL_ASK), margin))
      KV(h, "margin_1_lot_now", DoubleToString(margin, 2));

   KV(h, "history_first_m1_local", T((datetime)SeriesInfoInteger(g_sym, PERIOD_M1, SERIES_FIRSTDATE)));
   KV(h, "history_first_m1_server", T((datetime)SeriesInfoInteger(g_sym, PERIOD_M1, SERIES_SERVER_FIRSTDATE)));

   // trade sessions: seconds from midnight, server time; day 0 = Sunday
   for(int d = 0; d < 7; d++)
     {
      for(uint s = 0; s < 10; s++)
        {
         datetime from, to;
         if(!SymbolInfoSessionTrade(g_sym, (ENUM_DAY_OF_WEEK)d, s, from, to))
            break;
         KV(h, StringFormat("session_trade_day%d_%d", d, s),
            StringFormat("%I64d-%I64d", (long)from, (long)to));
        }
     }
   FileClose(h);
   Summary("spec", 1, "", "", "server_gmt_offset_sec=" + IntegerToString(offset));
  }

//--- M1 bars --------------------------------------------------------
void ExportM1()
  {
   int h = OpenCsv("m1_" + g_sym + ".csv");
   if(h == INVALID_HANDLE)
      return;
   FileWrite(h, "time", "open", "high", "low", "close", "tick_volume", "spread", "real_volume");

   long to   = (long)TimeCurrent();
   long from = to - (long)InpYearsM1 * 365 * 86400;
   const long CHUNK = 7 * 86400;
   MqlRates r[];
   long total = 0;
   datetime first = 0, last = 0;
   int failed = 0;

   for(long t = from; t <= to && !IsStopped(); t += CHUNK)
     {
      long e = MathMin(t + CHUNK - 1, to);
      int n = -1;
      for(int attempt = 0; attempt < 20 && n < 0; attempt++)
        {
         n = CopyRates(g_sym, PERIOD_M1, (datetime)t, (datetime)e, r);
         if(n < 0)
            Sleep(250);
        }
      if(n < 0)
        {
         failed++;
         continue;
        }
      for(int i = 0; i < n; i++)
        {
         FileWrite(h, (long)r[i].time, P(r[i].open), P(r[i].high), P(r[i].low), P(r[i].close),
                   (long)r[i].tick_volume, r[i].spread, (long)r[i].real_volume);
         if(first == 0)
            first = r[i].time;
         last = r[i].time;
        }
      total += n;
     }
   FileClose(h);
   Summary("m1", total, T(first), T(last),
           StringFormat("requested_from=%s failed_chunks=%d", T((datetime)from), failed));
  }

//--- ticks ----------------------------------------------------------
void ExportTicks()
  {
   if(InpDaysTicks <= 0)
      return;
   int h = OpenCsv("ticks_" + g_sym + ".csv");
   if(h == INVALID_HANDLE)
      return;
   FileWrite(h, "time_msc", "bid", "ask", "flags");

   const ulong DAY = 86400000;
   ulong to   = (ulong)TimeCurrent() * 1000;
   ulong from = to - (ulong)InpDaysTicks * DAY;
   MqlTick tk[];
   long total = 0;
   long first = 0, last = 0;
   int failed = 0;

   for(ulong t = from; t <= to && !IsStopped(); t += DAY)
     {
      ulong e = MathMin(t + DAY - 1, to);
      int n = -1;
      for(int attempt = 0; attempt < 20 && n < 0; attempt++)
        {
         n = CopyTicksRange(g_sym, tk, COPY_TICKS_INFO, t, e);
         if(n < 0)
            Sleep(250);
        }
      if(n < 0)
        {
         failed++;
         continue;
        }
      for(int i = 0; i < n; i++)
        {
         FileWrite(h, tk[i].time_msc, P(tk[i].bid), P(tk[i].ask), tk[i].flags);
         if(first == 0)
            first = tk[i].time_msc;
         last = tk[i].time_msc;
        }
      total += n;
     }
   FileClose(h);
   Summary("ticks", total, T((datetime)(first / 1000)), T((datetime)(last / 1000)),
           StringFormat("failed_days=%d", failed));
  }

//--- economic calendar ---------------------------------------------
string CalVal(long v) { return v == LONG_MIN ? "" : DoubleToString(v / 1000000.0, 4); }

void ExportNews()
  {
   if(InpYearsNews <= 0)
      return;
   int h = OpenCsv("news.csv");
   if(h == INVALID_HANDLE)
      return;
   FileWrite(h, "time", "time_str", "currency", "importance", "time_mode", "event_id",
             "event", "actual", "forecast", "previous");

   long now  = (long)TimeTradeServer();
   long to   = now + 30L * 86400;                     // include upcoming month
   long from = now - (long)InpYearsNews * 365 * 86400;
   const long CHUNK = 90L * 86400;
   MqlCalendarValue v[];
   long total = 0;
   datetime first = 0, last = 0;

   for(long t = from; t <= to && !IsStopped(); t += CHUNK)
     {
      long e = MathMin(t + CHUNK - 1, to);
      int n = CalendarValueHistory(v, (datetime)t, (datetime)e, NULL, InpNewsCurrency);
      if(n <= 0)
         continue;
      for(int i = 0; i < n; i++)
        {
         MqlCalendarEvent ev;
         if(!CalendarEventById(v[i].event_id, ev))
            continue;
         if((int)ev.importance < (int)CALENDAR_IMPORTANCE_MODERATE)
            continue;
         FileWrite(h, (long)v[i].time, T(v[i].time), InpNewsCurrency,
                   EnumToString(ev.importance), (int)ev.time_mode, (long)ev.id, Clean(ev.name),
                   CalVal(v[i].actual_value), CalVal(v[i].forecast_value), CalVal(v[i].prev_value));
         if(first == 0)
            first = v[i].time;
         last = v[i].time;
         total++;
        }
     }
   FileClose(h);
   Summary("news", total, T(first), T(last), "importance>=moderate currency=" + InpNewsCurrency);
  }

//--- deal history ---------------------------------------------------
void ExportDeals()
  {
   if(InpYearsDeals <= 0)
      return;
   datetime to   = TimeCurrent() + 86400;
   datetime from = (datetime)((long)to - (long)InpYearsDeals * 365 * 86400);
   if(!HistorySelect(from, to))
     {
      Summary("deals", 0, "", "", "HistorySelect failed");
      return;
     }
   int h = OpenCsv("deals.csv");
   if(h == INVALID_HANDLE)
      return;
   FileWrite(h, "time", "time_msc", "ticket", "position_id", "order", "symbol", "type", "entry",
             "volume", "price", "sl", "tp", "profit", "commission", "swap", "fee", "magic",
             "reason", "comment");

   int n = HistoryDealsTotal();
   datetime first = 0, last = 0;
   for(int i = 0; i < n; i++)
     {
      ulong tk = HistoryDealGetTicket(i);
      if(tk == 0)
         continue;
      datetime tm = (datetime)HistoryDealGetInteger(tk, DEAL_TIME);
      string sym = HistoryDealGetString(tk, DEAL_SYMBOL);
      int dg = sym == "" ? 2 : (int)SymbolInfoInteger(sym, SYMBOL_DIGITS);
      FileWrite(h, (long)tm, HistoryDealGetInteger(tk, DEAL_TIME_MSC), (long)tk,
                HistoryDealGetInteger(tk, DEAL_POSITION_ID), HistoryDealGetInteger(tk, DEAL_ORDER), sym,
                EnumToString((ENUM_DEAL_TYPE)HistoryDealGetInteger(tk, DEAL_TYPE)),
                EnumToString((ENUM_DEAL_ENTRY)HistoryDealGetInteger(tk, DEAL_ENTRY)),
                DoubleToString(HistoryDealGetDouble(tk, DEAL_VOLUME), 2),
                DoubleToString(HistoryDealGetDouble(tk, DEAL_PRICE), dg),
                DoubleToString(HistoryDealGetDouble(tk, DEAL_SL), dg),
                DoubleToString(HistoryDealGetDouble(tk, DEAL_TP), dg),
                DoubleToString(HistoryDealGetDouble(tk, DEAL_PROFIT), 2),
                DoubleToString(HistoryDealGetDouble(tk, DEAL_COMMISSION), 2),
                DoubleToString(HistoryDealGetDouble(tk, DEAL_SWAP), 2),
                DoubleToString(HistoryDealGetDouble(tk, DEAL_FEE), 2),
                HistoryDealGetInteger(tk, DEAL_MAGIC),
                EnumToString((ENUM_DEAL_REASON)HistoryDealGetInteger(tk, DEAL_REASON)),
                Clean(HistoryDealGetString(tk, DEAL_COMMENT)));
      if(first == 0)
         first = tm;
      last = tm;
     }
   FileClose(h);
   Summary("deals", n, T(first), T(last), "");
  }

//--- entry ----------------------------------------------------------
void OnStart()
  {
   g_sym = InpSymbol == "" ? _Symbol : InpSymbol;
   if(!SymbolSelect(g_sym, true))
     {
      Alert("Symbol not found: ", g_sym);
      return;
     }
   g_digits = (int)SymbolInfoInteger(g_sym, SYMBOL_DIGITS);
   FolderCreate(OUT_DIR);

   long maxbars = TerminalInfoInteger(TERMINAL_MAXBARS);
   long needed  = (long)InpYearsM1 * 260 * 1440;
   if(maxbars < needed)
      PrintFormat("WARNING: Max bars in chart = %I64d, about %I64d M1 bars are needed. "
                  "Set Tools > Options > Charts > Max bars in chart = Unlimited, restart, run again.",
                  maxbars, needed);

   g_summary = OpenCsv("summary.csv");
   if(g_summary != INVALID_HANDLE)
      FileWrite(g_summary, "part", "rows", "first", "last", "note");

   ExportSpec();
   ExportM1();
   ExportTicks();
   ExportNews();
   ExportDeals();

   if(g_summary != INVALID_HANDLE)
      FileClose(g_summary);

   string path = TerminalInfoString(TERMINAL_DATA_PATH) + "\\MQL5\\Files\\" + OUT_DIR;
   Print("Export finished: ", path);
   Alert("Gold export finished. Files: ", path);
  }
//+------------------------------------------------------------------+
