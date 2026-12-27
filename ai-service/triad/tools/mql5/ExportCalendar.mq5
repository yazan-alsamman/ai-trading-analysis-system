//+------------------------------------------------------------------+
//| ExportCalendar.mq5 - export the MT5 economic calendar to CSV     |
//| Output: <data folder>\MQL5\Files\calendar_export.tsv (tab-sep).  |
//| Times are trade-server time (FxPro: Europe/Athens).              |
//| Read-only: this script does not place or modify any orders.      |
//+------------------------------------------------------------------+
#property script_show_inputs
#property strict

input datetime InpFrom          = D'2015.01.01';
input string   InpCurrencies    = "USD,EUR,GBP,JPY,CNY,CHF";
input int      InpMinImportance = 2;   // 1=low, 2=moderate, 3=high

string Val(const long v)
  {
   if(v == LONG_MIN)
      return "";
   return DoubleToString(v / 1000000.0, 6);
  }

void OnStart()
  {
   int h = FileOpen("calendar_export.tsv", FILE_WRITE | FILE_CSV | FILE_ANSI, '\t');
   if(h == INVALID_HANDLE)
     {
      Print("FileOpen failed: ", GetLastError());
      return;
     }
   FileWrite(h, "value_id", "time_server", "currency", "importance", "event_id", "event_name",
             "actual", "forecast", "previous", "revised_previous", "impact");
   string cur[];
   int nc = StringSplit(InpCurrencies, ',', cur);
   datetime to = TimeTradeServer() + 7 * 86400;
   long total = 0;
   for(int c = 0; c < nc; c++)
     {
      for(datetime from = InpFrom; from < to; from += 90 * 86400)
        {
         datetime till = from + 90 * 86400;
         if(till > to)
            till = to;
         MqlCalendarValue vals[];
         int n = CalendarValueHistory(vals, from, till, NULL, cur[c]);
         for(int i = 0; i < n; i++)
           {
            MqlCalendarEvent ev;
            if(!CalendarEventById(vals[i].event_id, ev))
               continue;
            if((int)ev.importance < InpMinImportance)
               continue;
            string name = ev.name;
            StringReplace(name, "\t", " ");
            FileWrite(h, vals[i].id, TimeToString(vals[i].time, TIME_DATE | TIME_MINUTES), cur[c],
                      (int)ev.importance, vals[i].event_id, name,
                      Val(vals[i].actual_value), Val(vals[i].forecast_value),
                      Val(vals[i].prev_value), Val(vals[i].revised_prev_value), (int)vals[i].impact_type);
            total++;
           }
        }
      Print(cur[c], " done, rows so far: ", total);
     }
   FileClose(h);
   Print("Calendar rows written: ", total, "  ->  ", TerminalInfoString(TERMINAL_DATA_PATH),
         "\\MQL5\\Files\\calendar_export.tsv");
  }
//+------------------------------------------------------------------+
