//+------------------------------------------------------------------+
//|                                       Export_APEX_2026_Full.mq5  |
//|  GOLD APEX v5.07 (2027) Complete 2026 M1 + Cross-Assets + News   |
//|  Month-by-Month Non-Blocking Exporter for FxPro MetaTrader 5     |
//+------------------------------------------------------------------+
#property copyright "GOLD APEX Research — Full 2026 Dataset Exporter v2.00"
#property version   "2.00"
#property script_show_inputs

input datetime InpStartDate          = D'2025.12.15 00:00'; // Overlap start (verifies exact TZ/price alignment!)
input datetime InpEndDate            = D'2026.12.31 23:59'; // End of 2026 (captures all bars up to today)
input bool     InpIncludeMultiAsset  = true;                // Also export #Germany40, #Japan225, WTI for Multi-Asset
input bool     InpExportCalendar     = true;                // Export MT5 Economic Calendar (2026-01 -> 2027-03)
input bool     InpOverwriteExisting  = true;                // Overwrite previous files in Export_APEX_2026

struct SymTarget
{
   string canonical;
   string primary_sym;
   string fallback_sym;
};

int CopyRatesMonth(const string sym, const datetime t_from, const datetime t_to, MqlRates &rates[])
{
   for(int attempt = 0; attempt < 10 && !IsStopped(); attempt++)
   {
      ResetLastError();
      ArraySetAsSeries(rates, false);
      int n = CopyRates(sym, PERIOD_M1, t_from, t_to, rates);
      if(n > 0) return n;
      int err = GetLastError();
      // 4401 = history not found yet, 4402 = wrong param / still syncing
      if(err != 4401 && err != 4402 && attempt >= 2) break;
      Sleep(350);
   }
   return 0;
}

string ResolveBrokerSymbol(const string primary_sym, const string fallback_sym)
{
   if(StringLen(primary_sym) > 0 && SymbolSelect(primary_sym, true))
      return primary_sym;
   if(StringLen(fallback_sym) > 0 && SymbolSelect(fallback_sym, true))
      return fallback_sym;
   return "";
}

datetime MonthStart(const int yr, const int mo)
{
   MqlDateTime dt;
   ZeroMemory(dt);
   dt.year = yr;
   dt.mon  = mo;
   dt.day  = 1;
   return StructToTime(dt);
}

datetime MonthEnd(const int yr, const int mo)
{
   int ny = yr;
   int nm = mo + 1;
   if(nm > 12) { nm = 1; ny++; }
   return MonthStart(ny, nm) - 1;
}

void ExportCalendarCsv(const string folder, const long srv_gmt_diff)
{
   string path = folder + "\\calendar_2026_2027.csv";
   int fh = FileOpen(path, FILE_WRITE | FILE_CSV | FILE_ANSI | FILE_COMMON, ',');
   if(fh == INVALID_HANDLE)
   {
      PrintFormat("[CAL ERROR] Cannot open %s (err=%d)", path, GetLastError());
      return;
   }
   FileWrite(fh, "time_srv", "currency", "event", "importance", "actual", "forecast", "previous", "srv_gmt_diff_sec");

   MqlCalendarValue vals[];
   datetime t_from = D'2025.12.01 00:00';
   datetime t_to   = D'2027.03.31 23:59';
   ResetLastError();
   int cnt = CalendarValueHistory(vals, t_from, t_to);
   if(cnt <= 0)
   {
      PrintFormat("[CAL WARN] CalendarValueHistory returned %d (err=%d) — skipping calendar.", cnt, GetLastError());
      FileClose(fh);
      return;
   }

   int written = 0;
   for(int i = 0; i < cnt && !IsStopped(); i++)
   {
      MqlCalendarEvent ev;
      MqlCalendarCountry co;
      if(!CalendarEventById(vals[i].event_id, ev)) continue;
      if(!CalendarCountryById(ev.country_id, co)) continue;

      int imp = (int)ev.importance;
      if(imp < 2 && co.currency != "USD") continue; // Keep all USD + medium/high global events

      string ev_name = ev.name;
      StringReplace(ev_name, ",", ";");
      StringReplace(ev_name, "\r", " ");
      StringReplace(ev_name, "\n", " ");

      string s_act = vals[i].HasActualValue()   ? DoubleToString(vals[i].GetActualValue(), 4)   : "";
      string s_fc  = vals[i].HasForecastValue() ? DoubleToString(vals[i].GetForecastValue(), 4) : "";
      string s_prv = vals[i].HasPreviousValue() ? DoubleToString(vals[i].GetPreviousValue(), 4) : "";

      FileWrite(fh, (long)vals[i].time, co.currency, ev_name, imp, s_act, s_fc, s_prv, srv_gmt_diff);
      written++;
   }
   FileClose(fh);
   PrintFormat("[OK] CALENDAR -> calendar_2026_2027.csv | Events=%d (2025-12 -> 2027-03)", written);
}

void OnStart()
{
   string folder = "Export_APEX_2026";
   string full_dir = TerminalInfoString(TERMINAL_COMMONDATA_PATH) + "\\Files\\" + folder;
   long srv_gmt_diff = (long)TimeCurrent() - (long)TimeGMT();

   Print("=================================================================================");
   PrintFormat("[APEX 2026 EXPORTER v2.00] Range: %s -> %s",
               TimeToString(InpStartDate, TIME_DATE), TimeToString(InpEndDate, TIME_DATE));
   PrintFormat("[APEX 2026 EXPORTER v2.00] Output: %s | Srv-GMT=%I64ds", full_dir, srv_gmt_diff);
   Print("=================================================================================");

   // Core GOLD + 7 Live Cross-Assets + optional 3 Multi-Asset targets (11 symbols total)
   SymTarget targets[];
   int n_base = 8;
   int n_total = InpIncludeMultiAsset ? 11 : n_base;
   ArrayResize(targets, n_total);

   targets[0].canonical = "XAUUSD";    targets[0].primary_sym = "GOLD";       targets[0].fallback_sym = "XAUUSD";
   targets[1].canonical = "XAGUSD";    targets[1].primary_sym = "SILVER";     targets[1].fallback_sym = "XAGUSD";
   targets[2].canonical = "EURUSD";    targets[2].primary_sym = "EURUSD";     targets[2].fallback_sym = "EURUSDm";
   targets[3].canonical = "USDJPY";    targets[3].primary_sym = "USDJPY";     targets[3].fallback_sym = "USDJPYm";
   targets[4].canonical = "USDCAD";    targets[4].primary_sym = "USDCAD";     targets[4].fallback_sym = "USDCADm";
   targets[5].canonical = "USDCHF";    targets[5].primary_sym = "USDCHF";     targets[5].fallback_sym = "USDCHFm";
   targets[6].canonical = "AUDUSD";    targets[6].primary_sym = "AUDUSD";     targets[6].fallback_sym = "AUDUSDm";
   targets[7].canonical = "GBPUSD";    targets[7].primary_sym = "GBPUSD";     targets[7].fallback_sym = "GBPUSDm";

   if(InpIncludeMultiAsset)
   {
      targets[8].canonical  = "GERMANY40"; targets[8].primary_sym  = "#Germany40"; targets[8].fallback_sym  = "GER40";
      targets[9].canonical  = "JAPAN225";  targets[9].primary_sym  = "#Japan225";  targets[9].fallback_sym  = "JPN225";
      targets[10].canonical = "WTI";       targets[10].primary_sym = "WTI";        targets[10].fallback_sym = "USOIL";
   }

   int sfh = FileOpen(folder + "\\apex_2026_specs.csv", FILE_WRITE | FILE_CSV | FILE_ANSI | FILE_COMMON, ',');
   if(sfh == INVALID_HANDLE)
   {
      PrintFormat("[ERROR] Cannot open specs file (err=%d)", GetLastError());
      return;
   }
   FileWrite(sfh, "canonical", "broker_symbol", "digits", "point", "tick_size", "tick_value",
             "contract_size", "vol_min", "vol_step", "live_spread_pts", "bars_exported",
             "first_bar", "last_bar", "srv_gmt_diff_sec");

   MqlDateTime d_start, d_end;
   TimeToStruct(InpStartDate, d_start);
   TimeToStruct(InpEndDate, d_end);

   int ok_count = 0;
   for(int idx = 0; idx < n_total && !IsStopped(); idx++)
   {
      string canon = targets[idx].canonical;
      string sym   = ResolveBrokerSymbol(targets[idx].primary_sym, targets[idx].fallback_sym);
      if(StringLen(sym) == 0)
      {
         PrintFormat("[SKIP] (%d/%d) %s — neither '%s' nor '%s' found in Market Watch!",
                     idx + 1, n_total, canon, targets[idx].primary_sym, targets[idx].fallback_sym);
         continue;
      }

      string csv_name = canon + "_2026_m1.csv";
      string csv_path = folder + "\\" + csv_name;
      if(!InpOverwriteExisting && FileIsExist(csv_path, FILE_COMMON))
      {
         PrintFormat("[KEEP] (%d/%d) %s already exists — skipped.", idx + 1, n_total, csv_name);
         continue;
      }

      int    digits = (int)SymbolInfoInteger(sym, SYMBOL_DIGITS);
      double pt     = SymbolInfoDouble(sym, SYMBOL_POINT);
      double ts     = SymbolInfoDouble(sym, SYMBOL_TRADE_TICK_SIZE);
      double tv     = SymbolInfoDouble(sym, SYMBOL_TRADE_TICK_VALUE);
      double cs     = SymbolInfoDouble(sym, SYMBOL_TRADE_CONTRACT_SIZE);
      double vmin   = SymbolInfoDouble(sym, SYMBOL_VOLUME_MIN);
      double vstp   = SymbolInfoDouble(sym, SYMBOL_VOLUME_STEP);
      long   sp     = SymbolInfoInteger(sym, SYMBOL_SPREAD);

      // Warm up M1 cache with last 7 days first
      MqlRates probe[];
      CopyRatesMonth(sym, TimeCurrent() - 7 * 86400, TimeCurrent(), probe);

      int fh = FileOpen(csv_path, FILE_WRITE | FILE_CSV | FILE_ANSI | FILE_COMMON, ',');
      if(fh == INVALID_HANDLE)
      {
         PrintFormat("[ERROR] Cannot open %s (err=%d)", csv_path, GetLastError());
         continue;
      }
      FileWrite(fh, "time_srv", "open", "high", "low", "close", "tick_volume", "spread_pts");

      long total_bars = 0;
      datetime first_t = 0, last_t = 0;

      int cur_y = d_start.year;
      int cur_m = d_start.mon;
      while(!IsStopped() && (cur_y < d_end.year || (cur_y == d_end.year && cur_m <= d_end.mon)))
      {
         datetime m_from = MathMax(InpStartDate, MonthStart(cur_y, cur_m));
         datetime m_to   = MathMin(InpEndDate,   MonthEnd(cur_y, cur_m));
         if(m_from <= TimeCurrent() && m_from <= m_to)
         {
            MqlRates rates[];
            int cnt = CopyRatesMonth(sym, m_from, m_to, rates);
            for(int i = 0; i < cnt; i++)
            {
               if(rates[i].time <= last_t) continue;
               if(first_t == 0) first_t = rates[i].time;
               last_t = rates[i].time;
               FileWrite(fh,
                         (long)rates[i].time,
                         DoubleToString(rates[i].open, digits),
                         DoubleToString(rates[i].high, digits),
                         DoubleToString(rates[i].low, digits),
                         DoubleToString(rates[i].close, digits),
                         (long)rates[i].tick_volume,
                         (int)rates[i].spread);
               total_bars++;
            }
         }
         cur_m++;
         if(cur_m > 12) { cur_m = 1; cur_y++; }
      }
      FileClose(fh);

      string ft_s = (first_t > 0) ? TimeToString(first_t, TIME_DATE | TIME_MINUTES) : "NONE";
      string lt_s = (last_t > 0)  ? TimeToString(last_t, TIME_DATE | TIME_MINUTES)  : "NONE";
      FileWrite(sfh, canon, sym, digits, pt, ts, tv, cs, vmin, vstp, sp, total_bars, ft_s, lt_s, srv_gmt_diff);

      PrintFormat("[OK] (%d/%d) %-10s (%-10s) -> %-22s | Bars=%6I64d | %s -> %s | Sp=%I64dpt",
                  idx + 1, n_total, canon, sym, csv_name, total_bars, ft_s, lt_s, sp);
      ok_count++;
   }

   FileClose(sfh);

   if(InpExportCalendar && !IsStopped())
      ExportCalendarCsv(folder, srv_gmt_diff);

   Print("=================================================================================");
   PrintFormat("[DONE] Exported %d/%d symbols + calendar into: %s", ok_count, n_total, full_dir);
   Print("=================================================================================");
   Alert(StringFormat("Export_APEX_2026_Full DONE! (%d/%d symbols exported)", ok_count, n_total));
}
//+------------------------------------------------------------------+
