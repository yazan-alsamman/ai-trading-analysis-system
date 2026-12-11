# The single read of the 2026 cTrader test: runbook

For `PREREG_E7_FINAL.md` (Parts 1 and 2) and Addendum 2 of `PREREG_NEWS_REVISED.md` (B2 display).
Written 2026-12-10, before Fadi's reply to the freeze record and before any 2026 price is read.
Every command below that touches prices runs **once**, and only after step 0.

## 0. Before anything (no price read)

- Fadi has replied to the freeze record (`final_freeze.json`, commit 9fb3ebb) and signed
  `PREREG_E7_FINAL.md`. His approval is recorded in its "## Approval" section and committed.
- `docs/news/final_result.json` does not exist (the read refuses if it does).
- Laptop (DESKTOP-30FR4CP): worktree `D:\trading_senior\tmp\news-run-997772a` on the PR branch,
  `git pull`, clean `git status`. Inputs as in the freeze:
  - clusters `D:\trading_senior\tmp\news-run\clusters.parquet` (read-only; do not delete)
  - calendar `C:\Users\LENOVO\Desktop\ai-trading-analysis-system\ai-service\data\share_yazan_news\calendar.parquet`
  - FRED `docs/news/fred_2026-12-04/GVZCLS.csv` and `DGS2.csv` (in the repo, hashes in the freeze)

Optional now (no price read): `b2-params` without `--result` writes the frozen B2 with
`coverage: null`. The live service answers `not_ready` with it.

```powershell
cd D:\trading_senior\tmp\news-run-997772a\ai-service
$py = "C:\Users\LENOVO\Desktop\ai-trading-analysis-system\ai-service\.venv\Scripts\python.exe"
$in = @("--clusters", "D:\trading_senior\tmp\news-run\clusters.parquet",
        "--calendar", "C:\Users\LENOVO\Desktop\ai-trading-analysis-system\ai-service\data\share_yazan_news\calendar.parquet",
        "--gvz", "docs\news\fred_2026-12-04\GVZCLS.csv", "--dgs2", "docs\news\fred_2026-12-04\DGS2.csv")
& $py -m app research news-impact final b2-params @in
```

Fadi's review of 2026-12-10: the read refuses unless `ai-service/app/research` equals the freeze's
`code_commit` and `git status` is clean. So no research-code change after the freeze; and run every
step from a clean worktree.

## 1. Export the bars (production server, read-only)

On srv1614440, from `/opt/trading`, with the query file copied from the repo:

```bash
cd /opt/trading
dc() { docker compose -f docker-compose.yml --env-file .env --env-file image.env "$@"; }
dc exec -T -w /tmp db psql -U trading -d trading -v ON_ERROR_STOP=1 -f - < final_export_2026.sql
dc cp db:/tmp/ctrader_xauusd_2026.csv ./ctrader_xauusd_2026.csv
sha256sum ctrader_xauusd_2026.csv && wc -l ctrader_xauusd_2026.csv
dc exec -T db rm /tmp/ctrader_xauusd_2026.csv
```

The query runs in a `READ ONLY` transaction and stops at D + 1 day + 2 h (2026-11-11 02:00 UTC).
Copy the CSV to the laptop (`D:\trading_senior\tmp\final-read\`). Do not open, plot or summarise
it: the read is the first and only look.

## 2. The read (laptop, once)

```powershell
& $py -m app research news-impact final read @in --bars D:\trading_senior\tmp\final-read\ctrader_xauusd_2026.csv
```

It refuses unless the freeze is committed and unchanged, no result exists, D matches and the six
refitted models reproduce the freeze fingerprints. It then runs the bid-bar check and writes
`docs/news/final_result.json`. Commit it at once, unchanged (`git add docs/news/final_result.json`).

## 3. Report and B2 params (laptop, no new read)

```powershell
& $py -m app research news-impact final report
& $py -m app research news-impact final b2-params @in --result docs\news\final_result.json
```

`report` writes `docs/news/final_result.md` from the JSON. `b2-params --result` rewrites
`app/config/news_b2_v1.json` with each lead's 2026 coverage and whether it is inside 45-65%.
Commit both, push, and send Fadi the result before anything is served.

## 4. Serving (only after Fadi's decision)

- B2 display (P2.7): ai-service `POST /v1/news/pre-release`, off until `NEWS_B2_ENABLED=true`;
  backend `GET /api/v1/ai/news/pre-release`, off until `AI_NEWS_PRE_RELEASE_ENABLED=true`. Leads
  outside 45-65% are hidden. Label: size estimate, no direction, a baseline and not a model that
  passed.
- E7 (F1, F2) and stage C (F3 and F4 both) are served only by a separate decision from Fadi
  (§10, P2.6). Nothing for them is wired yet.

## Known differences between research and live (tell Fadi with the result)

- The live calendar is ForexFactory; the research used MT5. `app/news/pre_release.py`
  (`FF_TO_MT5`) maps the lead titles; FF "high" is taken as MT5 importance 3; a cluster with no
  mapped lead is not shown.
- B2 needs the hour before t0. Before t0 - 1m the answer uses the last 60 minutes available and is
  marked `provisional`; at t0 - 1m it is the registered B2 input.
