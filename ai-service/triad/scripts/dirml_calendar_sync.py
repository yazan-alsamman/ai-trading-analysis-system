"""Copy the TRIAD calendar (incl. future releases) into ai-service/data/processed/calendar.parquet for the DIRML recorder.

The recorder's news features (news_in, since_news) read that file; it ends where its last export ended. Run this after every
TRIAD calendar re-export (same reminder as TRIAD). Keeps older ai-service rows, adds/updates by value_id. Writes nothing else.
    .venv\\Scripts\\python.exe scripts\\dirml_calendar_sync.py
"""
import os
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from tsr import calendar as cal_mod  # noqa: E402

AI = Path(os.environ.get("TSR_OLD_PROJECT", r"C:\Users\LENOVO\Desktop\ai-trading-analysis-system\ai-service"))
OUT = AI / "data" / "processed" / "calendar.parquet"


def main():
    new = cal_mod.load_all().rename(columns={"ts": "ts_utc"})
    old = pd.read_parquet(OUT) if OUT.exists() else new.iloc[:0]
    before = old.ts_utc.max() if len(old) else None
    allc = pd.concat([old, new[old.columns] if len(old) else new], ignore_index=True)
    allc = allc.drop_duplicates("value_id", keep="last").sort_values("ts_utc").reset_index(drop=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    allc.to_parquet(OUT, index=False)
    print(f"{OUT}: {len(old):,} -> {len(allc):,} rows; last event {before} -> {allc.ts_utc.max()}")


if __name__ == "__main__":
    main()
