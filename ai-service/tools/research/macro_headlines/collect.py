"""Collect a candidate pool of macro / market headlines for a gold-perspective label set.

No labels, no prices: this script only downloads public headline sources, keeps the ones that
match a macro keyword list, and writes one pool file with UTC timestamps. Nothing it writes is
committed (this repository is public and some sources are licensed); run it on a private machine:

    python collect.py --out /root/macro-headlines [--investinglive-csv FILE] [--skip-gdelt]

Sources (licence in the ``license`` column of every row):
- zenodo_fx: Forex News Annotated Dataset (Fatouros et al. 2023, Zenodo 7976208), CC BY 4.0,
  ForexLive + FXStreet headlines Jan-May 2023 with timestamps. Its pair labels are NOT used.
- reuters_2006_2013: danidanou/Reuters_Financial_News on Hugging Face, apache-2.0 tag,
  Reuters headlines 2006-2013 with dates.
- twitter_topic: zeroshot/twitter-financial-news-topic, MIT, no timestamps (train-only pool);
  only the macro topics are kept (Fed, Treasuries, Currencies, Macro, Gold, Energy, Politics,
  Markets).
- gdelt_doc: GDELT DOC 2.0 API article lists (titles + seen time), last ~3 months only,
  restricted to a few financial domains; free with citation of the GDELT Project.
- investinglive_db: optional CSV exported from the platform's own news_articles table
  (published_at, title, url), the backend's investingLive RSS feed.
Finnhub is deliberately not a source (its terms forbid redistribution).

Needs pandas + pyarrow (for the Hugging Face parquet files). Standard library otherwise.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path

UA = "research-headline-collector/1.0 (non-commercial academic project)"
ZENODO_URL = "https://zenodo.org/records/7976208/files/sentiment_annotated_with_texts.csv?download=1"
HF_PARQUET_API = "https://huggingface.co/api/datasets/{repo}/parquet"
HF_REUTERS = "danidanou/Reuters_Financial_News"
HF_TOPIC = "zeroshot/twitter-financial-news-topic"
TOPIC_KEEP = {  # label id -> name, macro-relevant topics only
    1: "Fed | Central Banks",
    4: "Energy | Oil",  # noqa
    8: "Currencies",
    10: "Gold | Metals | Materials",
    14: "Macro",
    15: "Markets",
    16: "Politics",
    3: "Treasuries | Corporate Debt",
}
GDELT_DOMAINS = ("reuters.com", "cnbc.com", "fxstreet.com", "kitco.com", "marketwatch.com",
                 "investinglive.com", "forexlive.com", "apnews.com")  # fmt: skip
GDELT_TERMS = ("dollar", "fed", "yields", "inflation", "payrolls", "treasury", "tariff", "yen",
               "rates", "gold")  # fmt: skip

# Macro tags: a headline enters the pool when it matches at least one. Word-boundary regexes,
# case-insensitive. ``gold`` is a flag of its own (F2's domain), not a reason to keep a row.
TAGS: dict[str, str] = {
    "usd": r"\b(dollar|greenback|usd|dxy|dollar index|buck)\b",
    "fx": r"\b(usd/jpy|usdjpy|eur/usd|eurusd|gbp/usd|gbpusd|aud/usd|usd/chf|usd/cad|yen|euro|"
          r"sterling|pound|swiss franc|yuan|renminbi|loonie|aussie|kiwi)\b",
    "fed": r"\b(fed|fomc|powell|federal reserve|rate cut|rate hike|rate cuts|rate hikes|"
           r"interest rates?|dot plot|taper|qe|quantitative|balance sheet|central bank)\b",
    "other_cb": r"\b(ecb|boj|bank of japan|boe|bank of england|snb|rba|boc|pboc|lagarde|ueda|"
                r"kuroda|bailey)\b",
    "yields": r"\b(yields?|treasur(y|ies)|bonds?|t-notes?|10-year|2-year|real rates?|tips|"
              r"bund|jgb|gilts?)\b",
    "inflation": r"\b(inflation|cpi|pce|ppi|prices rose|price pressures|deflation|"
                 r"stagflation|core prices)\b",
    "jobs": r"\b(payrolls?|nfp|jobs|jobless|unemployment|employment|labor market|labour market|"
            r"wages|adp|claims)\b",
    "growth": r"\b(gdp|recession|ism|pmi|retail sales|consumer confidence|sentiment index|"
              r"industrial production|durable goods|housing starts|slowdown|soft landing)\b",
    "risk": r"\b(stocks?|equities|s&p|nasdaq|dow|wall street|risk appetite|risk-on|risk-off|"
            r"risk aversion|sell-?off|rally|vix|volatility|safe[- ]haven|haven)\b",
    "geopolitics": r"\b(war|missile|strike|attack|invasion|troops|sanctions?|conflict|"
                   r"ceasefire|nuclear|iran|israel|russia|ukraine|north korea|taiwan|"
                   r"middle east|geopolitic\w*)\b",
    "trade_fiscal": r"\b(tariffs?|trade war|trade deal|debt ceiling|shutdown|deficit|"
                    r"stimulus|fiscal|downgrade)\b",
    "commodities": r"\b(oil|crude|brent|wti|opec|silver|copper|platinum|commodit(y|ies))\b",
}
GOLD = re.compile(r"\b(gold|bullion|xau|xau/usd|xauusd|precious metals?)\b", re.I)
_TAG_RE = {k: re.compile(v, re.I) for k, v in TAGS.items()}
FIELDS = ("uid", "source", "published_at", "time_precision", "headline", "url", "gold_mention",
          "tags", "license")  # fmt: skip


def log(msg: str) -> None:
    print(f"[{datetime.now(UTC):%H:%M:%S}] {msg}", flush=True)


def get(url: str, timeout: float = 60.0) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 - fixed https URLs
        return r.read()


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(text or "").replace(" ", " ")).strip()


def tags_of(headline: str) -> list[str]:
    return [k for k, rx in _TAG_RE.items() if rx.search(headline)]


def row(source: str, when: datetime | None, precision: str, headline: str, url: str,
        license_: str) -> dict | None:  # fmt: skip
    headline = norm(headline)
    if len(headline) < 15:
        return None
    tags = tags_of(headline)
    gold = bool(GOLD.search(headline))
    if not tags and not gold:
        return None
    uid = hashlib.sha1(f"{source}|{headline.lower()}".encode()).hexdigest()[:16]
    return {
        "uid": uid,
        "source": source,
        "published_at": when.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ") if when else "",
        "time_precision": precision if when else "none",
        "headline": headline,
        "url": url or "",
        "gold_mention": int(gold),
        "tags": ";".join(tags),
        "license": license_,
    }


# ---------------------------------------------------------------------------------- sources


def zenodo_fx(raw: Path) -> list[dict]:
    path = raw / "zenodo_fx.csv"
    if not path.exists():
        path.write_bytes(get(ZENODO_URL, timeout=120))
    import pandas as pd

    df = pd.read_csv(path)
    log(f"zenodo_fx: {len(df)} rows, columns {list(df.columns)}")
    tcol = next((c for c in df.columns if c.lower() in ("published_at", "date", "datetime",
                                                         "time", "timestamp")), None)  # fmt: skip
    hcol = next((c for c in df.columns if c.lower() in ("title", "headline", "news")), None)
    ucol = next((c for c in df.columns if c.lower() in ("url", "link")), None)
    out = []
    for _, r in df.iterrows():
        when = pd.to_datetime(r[tcol], utc=True, errors="coerce") if tcol else None
        when = None if when is None or pd.isna(when) else when.to_pydatetime()
        x = row("zenodo_fx", when, "minute", str(r[hcol]), str(r[ucol]) if ucol else "",
                "CC-BY-4.0")  # fmt: skip
        if x:
            out.append(x)
    return out


def hf_parquet_urls(repo: str) -> list[str]:
    meta = json.loads(get(HF_PARQUET_API.format(repo=repo)))
    urls: list[str] = []

    def walk(node: object) -> None:
        if isinstance(node, str) and node.endswith(".parquet"):
            urls.append(node)
        elif isinstance(node, dict):
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(meta)
    return urls


def hf_frames(repo: str, raw: Path):
    import pandas as pd

    frames = []
    for i, url in enumerate(hf_parquet_urls(repo)):
        path = raw / f"{repo.replace('/', '__')}_{i}.parquet"
        if not path.exists():
            path.write_bytes(get(url, timeout=600))
        frames.append(pd.read_parquet(path))
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def reuters_dates(values):
    """Reuters dates look like "Mon Nov 13, 2006 3:16am EST" (New York time) -> UTC."""
    import pandas as pd

    text = values.astype(str).str.replace(r"\s+(EST|EDT|ET)$", "", regex=True).str.strip()
    local = pd.to_datetime(text, format="%a %b %d, %Y %I:%M%p", errors="coerce")
    return local.dt.tz_localize("America/New_York", ambiguous="NaT",
                                nonexistent="shift_forward").dt.tz_convert("UTC")


def reuters(raw: Path) -> list[dict]:
    import pandas as pd

    df = hf_frames(HF_REUTERS, raw)
    log(f"reuters_2006_2013: {len(df)} rows, columns {list(df.columns)}")
    hcol = next(c for c in df.columns if c.lower() in ("headline", "title"))
    dcol = next(c for c in df.columns if c.lower() in ("date", "published", "published_at"))
    ucol = next((c for c in df.columns if c.lower() in ("link", "url")), None)
    dates = reuters_dates(df[dcol])
    out = []
    for h, d, u in zip(df[hcol], dates, df[ucol] if ucol else [""] * len(df), strict=True):
        when = None if pd.isna(d) else d.to_pydatetime()
        prec = "day" if when and when.hour == 0 and when.minute == 0 else "minute"
        x = row("reuters_2006_2013", when, prec, str(h), str(u or ""), "apache-2.0 (HF tag)")
        if x:
            out.append(x)
    return out


def twitter_topic(raw: Path) -> list[dict]:
    df = hf_frames(HF_TOPIC, raw)
    log(f"twitter_topic: {len(df)} rows, columns {list(df.columns)}")
    out = []
    for text, label in zip(df["text"], df["label"], strict=True):
        if int(label) not in TOPIC_KEEP:
            continue
        clean = re.sub(r"https?://\S+", "", str(text))
        x = row("twitter_topic", None, "none", clean, "", "MIT")
        if x:
            topic = TOPIC_KEEP[int(label)].replace(" | ", "/")
            x["tags"] = (x["tags"] + ";topic:" + topic).strip(";")
            out.append(x)
    return out


def gdelt(days: int) -> list[dict]:
    terms = " OR ".join(GDELT_TERMS)
    doms = " OR ".join(f"domainis:{d}" for d in GDELT_DOMAINS)
    query = f"({terms}) ({doms}) sourcelang:english"
    end = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    out: list[dict] = []
    for d in range(days):
        stop = end - timedelta(hours=12 * d)
        start = stop - timedelta(hours=12)
        params = {
            "query": query, "mode": "artlist", "format": "json", "maxrecords": "250",
            "sort": "datedesc", "startdatetime": f"{start:%Y%m%d%H%M%S}",
            "enddatetime": f"{stop:%Y%m%d%H%M%S}",
        }  # fmt: skip
        url = "https://api.gdeltproject.org/api/v2/doc/doc?" + urllib.parse.urlencode(params)
        for attempt in range(3):
            try:
                body = get(url, timeout=60)
                arts = json.loads(body or b"{}").get("articles", [])
                break
            except Exception as exc:  # noqa: BLE001 - GDELT is best effort
                log(f"gdelt {start:%Y-%m-%d %H}h attempt {attempt + 1}: {type(exc).__name__}")
                arts = []
                time.sleep(10)
        for a in arts:
            when = datetime.strptime(a["seendate"], "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
            x = row("gdelt_doc", when, "minute", a.get("title", ""), a.get("url", ""),
                    "GDELT (cite); headline (c) publisher")  # fmt: skip
            if x:
                out.append(x)
        time.sleep(6)  # GDELT asks for at most one request every 5 seconds
        if d % 20 == 0:
            log(f"gdelt: {d}/{days} half-days, {len(out)} kept")
    return out


def investinglive(path: Path) -> list[dict]:
    out = []
    with path.open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            when = datetime.fromisoformat(r["published_at"].replace("Z", "+00:00"))
            if when.tzinfo is None:
                when = when.replace(tzinfo=UTC)
            x = row("investinglive_db", when, "minute", r["title"], r.get("url", ""),
                    "headline (c) investingLive; internal research only")  # fmt: skip
            if x:
                out.append(x)
    return out


def multisource(path: Path) -> list[dict]:
    """CSV from multisource.py (published_at, title, url, subset); research-only terms."""
    out = []
    with path.open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            when = datetime.fromisoformat(r["published_at"].replace("Z", "+00:00"))
            prec = "day" if when.hour == 0 and when.minute == 0 and when.second == 0 else "minute"
            x = row("multisource_2014_2025", when, prec, r["title"], r.get("url", ""),
                    f"HF financial-news-multisource ({r.get('subset', '')}); research only")
            if x:
                out.append(x)
    return out


# ------------------------------------------------------------------------------------- main


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--investinglive-csv", type=Path)
    ap.add_argument("--multisource-csv", type=Path)
    ap.add_argument("--skip-gdelt", action="store_true")
    ap.add_argument("--gdelt-days", type=int, default=90, help="days back (~3 months max)")
    args = ap.parse_args(argv)
    raw = args.out / "raw"
    raw.mkdir(parents=True, exist_ok=True)

    sources = {
        "zenodo_fx": lambda: zenodo_fx(raw),
        "reuters_2006_2013": lambda: reuters(raw),
        "twitter_topic": lambda: twitter_topic(raw),
    }
    if args.investinglive_csv:
        sources["investinglive_db"] = lambda: investinglive(args.investinglive_csv)
    if args.multisource_csv:
        sources["multisource_2014_2025"] = lambda: multisource(args.multisource_csv)
    if not args.skip_gdelt:
        sources["gdelt_doc"] = lambda: gdelt(args.gdelt_days * 2)

    rows: list[dict] = []
    errors: dict[str, str] = {}
    for name, fn in sources.items():
        try:
            got = fn()
            log(f"{name}: kept {len(got)}")
            rows += got
        except Exception as exc:  # noqa: BLE001 - report and continue with the others
            errors[name] = f"{type(exc).__name__}: {exc}"[:300]
            log(f"{name}: FAILED {errors[name]}")

    # exact-duplicate removal on normalised text across all sources (keep the earliest)
    def key(r: dict) -> str:
        return re.sub(r"[^a-z ]", "", r["headline"].lower()).strip()

    rows.sort(key=lambda r: (r["published_at"] or "9999", r["source"]))
    seen: set[str] = set()
    pool = []
    for r in rows:
        k = key(r)
        if k in seen:
            continue
        seen.add(k)
        pool.append(r)

    out = args.out / "pool.csv"
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(pool)

    counts: dict[str, dict[str, int]] = {}
    for r in pool:
        year = r["published_at"][:4] or "undated"
        counts.setdefault(r["source"], {}).setdefault(year, 0)
        counts[r["source"]][year] += 1
    tag_counts: dict[str, int] = {}
    for r in pool:
        for t in filter(None, r["tags"].split(";")):
            if not t.startswith("topic:"):
                tag_counts[t] = tag_counts.get(t, 0) + 1
    manifest = {
        "created_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "rows_before_dedup": len(rows),
        "rows": len(pool),
        "gold_mention": sum(r["gold_mention"] for r in pool),
        "on_or_after_2026_01_10": sum(r["published_at"] >= "2026-01-10" for r in pool),
        "per_source_year": counts,
        "per_tag": dict(sorted(tag_counts.items(), key=lambda kv: -kv[1])),
        "errors": errors,
        "pool_sha256": hashlib.sha256(out.read_bytes()).hexdigest(),
    }
    (args.out / "manifest.json").write_text(json.dumps(manifest, indent=2))
    print(json.dumps(manifest, indent=2))
    return 0 if pool else 1


if __name__ == "__main__":
    sys.exit(main())
