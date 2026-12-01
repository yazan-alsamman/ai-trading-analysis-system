"""Phase 0: copy the raw MT5 export into the project and build dev + lockbox parquet files.

Usage: python scripts/build_data.py XAUUSD D:/GOLD_M1_201501020000_202611052359.csv
"""
import json
import shutil
import sys
from pathlib import Path

from tsr import config
from tsr.data import build

symbol, src = sys.argv[1], Path(sys.argv[2])
config.RAW.mkdir(parents=True, exist_ok=True)
dst = config.RAW / src.name
if not dst.exists():
    shutil.copy2(src, dst)
print(json.dumps(build(symbol, dst), indent=2))
