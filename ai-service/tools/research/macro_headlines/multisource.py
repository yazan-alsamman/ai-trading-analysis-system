"""Extract 2014-2025 macro headlines from the gated HF dataset
``Brianferrell787/financial-news-multisource`` (research-only, non-commercial terms accepted by
Yazan on 2026-12-02). Streams the parquet files column by column (no full 21 GB download), keeps
rows whose text looks like a headline and matches collect.py's macro tags, and keeps a fixed-seed
random sample of at most ``--per-year`` rows per year.

    python multisource.py --token-file /root/macro-headlines/.hf_token --out ms.csv --inspect
    python multisource.py --token-file ... --out ms.csv [--text-col title] [--date-col date]

Output columns: published_at, title, url, subset. Never committed; feed it to
``collect.py --multisource-csv``.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from datetime import UTC
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import collect  # noqa: E402

REPO = "datasets/Brianferrell787/financial-news-multisource"
TEXT_CANDIDATES = ("title", "headline", "text")
SEED = 20261202


def fs_and_files(token: str):
    from huggingface_hub import HfFileSystem

    fs = HfFileSystem(token=token)
    files = [f for f in fs.find(REPO) if f.endswith(".parquet")]
    return fs, sorted(files)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--token-file", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--inspect", action="store_true", help="print files, schemas, 3 rows; stop")
    ap.add_argument("--text-col")
    ap.add_argument("--date-col", default="date")
    ap.add_argument("--from-year", type=int, default=2014)
    ap.add_argument("--to-year", type=int, default=2025)
    ap.add_argument("--per-year", type=int, default=3000)
    ap.add_argument("--max-len", type=int, default=200, help="longer texts are not headlines")
    ap.add_argument(
        "--subsets",
        default="",
        help="comma list; only files whose path contains one of these are read",
    )
    ap.add_argument(
        "--raw",
        action="store_true",
        help="no macro filter, length cap or per-year sample (gold dataset)",
    )
    ap.add_argument(
        "--first-line",
        action="store_true",
        help="text is headline + body joined by newlines: keep the first line",
    )
    args = ap.parse_args(argv)

    import pyarrow.parquet as pq

    token = args.token_file.read_text().strip()
    fs, files = fs_and_files(token)
    collect.log(f"{len(files)} parquet files")

    if args.inspect:
        for f in files:
            info = fs.info(f)
            pf = pq.ParquetFile(fs.open(f, "rb"))
            print(json.dumps({"file": f, "mb": round(info["size"] / 1e6, 1),
                              "rows": pf.metadata.num_rows,
                              "columns": pf.schema_arrow.names}))  # fmt: skip
        pf = pq.ParquetFile(fs.open(files[0], "rb"))
        print(pf.read_row_group(0).slice(0, 3).to_pylist())
        return 0

    wanted = [x.strip() for x in args.subsets.split(",") if x.strip()]
    if wanted:
        files = [f for f in files if any(f"/{w}/" in f or f"/{w}-" in f or f"/{w}." in f
                                         or f"/{w}_" in f for w in wanted)]  # fmt: skip
        collect.log(f"{len(files)} files after the subset filter: {files}")
    rng = random.Random(SEED)
    seen_per_year: dict[int, int] = {}
    keep: dict[int, list[dict]] = {}
    for f in files:
        pf = pq.ParquetFile(fs.open(f, "rb"))
        names = pf.schema_arrow.names
        tcol = args.text_col or next((c for c in TEXT_CANDIDATES if c in names), None)
        if tcol not in names or args.date_col not in names:
            collect.log(f"skip {f}: no {tcol}/{args.date_col}")
            continue
        cols = [tcol, args.date_col] + [c for c in ("url", "link") if c in names][:1]
        subset = f.split("/")[-2] if "/" in f else f
        n_file = 0
        for batch in pf.iter_batches(columns=cols, batch_size=50_000):
            df = batch.to_pandas()
            dates = collect_dates(df[args.date_col])
            for i, (text, when) in enumerate(zip(df[tcol], dates, strict=True)):
                if when is None and not args.raw:
                    continue
                if when is not None and not (args.from_year <= when.year <= args.to_year):
                    continue
                text = str(text or "")
                if args.first_line:
                    text = text.strip().split("\n", 1)[0]
                text = collect.norm(text)
                if not args.raw:
                    if not (15 <= len(text) <= args.max_len) or "\n" in text:
                        continue
                    if not collect.tags_of(text) and not collect.GOLD.search(text):
                        continue
                url = str(df[cols[2]].iloc[i]) if len(cols) > 2 else ""
                stamp = when.strftime("%Y-%m-%dT%H:%M:%SZ") if when else ""
                item = {"published_at": stamp, "title": text,
                        "url": url, "subset": subset}  # fmt: skip
                y = when.year if when else 0
                seen_per_year[y] = seen_per_year.get(y, 0) + 1
                bucket = keep.setdefault(y, [])
                if args.raw or len(bucket) < args.per_year:  # reservoir sample per year
                    bucket.append(item)
                else:
                    j = rng.randrange(seen_per_year[y])
                    if j < args.per_year:
                        bucket[j] = item
                n_file += 1
        collect.log(f"{subset}: {n_file} macro headlines in range")

    rows = [r for y in sorted(keep) for r in keep[y]]
    with args.out.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=("published_at", "title", "url", "subset"))
        w.writeheader()
        w.writerows(rows)
    kept = {y: len(v) for y, v in keep.items()}
    print(json.dumps({"matched_per_year": seen_per_year, "kept_per_year": kept}, indent=2))
    return 0


def collect_dates(values):
    import pandas as pd

    parsed = pd.to_datetime(values, utc=True, errors="coerce")
    return [None if pd.isna(d) else d.to_pydatetime().astimezone(UTC) for d in parsed]


if __name__ == "__main__":
    sys.exit(main())
