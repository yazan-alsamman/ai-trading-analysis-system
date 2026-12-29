# Stage C shadow: weekly run

Plan and decisions: `STAGE_C_SHADOW_PLAN.md`. Run once a week on the research laptop
(DESKTOP-30FR4CP). Flags stay off: this writes files only.

1. **Bars (server, read-only).** From the repo root on the server:
   `psql ... -v ON_ERROR_STOP=1 -f ai-service/docs/news/shadow_export.sql`, then copy
   `ctrader_xauusd_shadow.csv` to the laptop (for example `D:\trading_senior\tmp\shadow\`) and
   delete it on the server. Never commit it.
2. **Calendar (MT5).** Run `tools/mt5/ExportCalendar.mq5`, then
   `python -m app discovery calendar --file <export>` to a fresh `calendar.parquet`. The export must be new that day: a stale calendar
   has no actuals for recent releases, and those clusters are skipped for good (rows are
   append-only). The command also rewrites the tracked `docs/discovery/calendar_check.md`:
   restore it with `git checkout -- docs/discovery/calendar_check.md` before step 4.
3. **Clean checkout** of the branch, with the same training inputs as the read (`--clusters`,
   `--gvz`, `--dgs2`, `data/processed`).
4. **Run:**
   `python -m app research news-impact final shadow --clusters ... --calendar ... --gvz ...
   --dgs2 ... --bars ...\ctrader_xauusd_shadow.csv`. It refuses on a dirty worktree, a changed
   fingerprint or changed research code.
5. **Check:** `python -m app research news-impact final shadow-check` writes
   `docs/news/shadow/check.md` (progress until 30 scored clusters and 28 days, then the verdict).
6. **Commit** `docs/news/shadow/rows.csv`, `runs.csv` and `check.md` only.
