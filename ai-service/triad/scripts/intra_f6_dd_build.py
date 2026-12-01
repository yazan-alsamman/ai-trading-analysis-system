"""INTRA-F-6 drawdown study: build one continuous TOP-7-6 book (and the scored pool) 2025-04 -> 2026-11 with the Phase L BASE
code (all features, exit NONE). Writes data/processed/intra_f6_dd_book.parquet and intra_f6_dd_pool.parquet."""
import sys
import pandas as pd
src = open("scripts/intra_f_l.py", encoding="utf-8").read().split("LENSES = {")[0]
ns = {"__name__": "x"}
sys.path.insert(0, "scripts")
exec(compile(src, "intra_f_l_head", "exec"), ns)
B, A = ns["build"](ns["FULL"], "r")
P = ns["P"]
B.to_parquet(P / "intra_f6_dd_book.parquet"); A.to_parquet(P / "intra_f6_dd_pool.parquet")
print(len(B), B.groupby("m").r.agg(["size", "mean", "sum"]).round(3).to_string())
