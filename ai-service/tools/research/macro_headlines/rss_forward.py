"""Forward collection of macro headlines from free public RSS feeds (Addendum 2, test split).

Run every 30 minutes by cron on the private server; standard library only:

    python3 rss_forward.py --out /root/macro-headlines/forward

Appends new items to ``rss.csv`` (published_at, fetched_at, feed, headline, url, tags,
gold_mention), deduplicated by URL and by normalised headline. Keeps only headlines that match
collect.py's macro tags or gold. No labels, no prices, no model scores. Nothing is committed.
The test split takes rows published after the approval commit's time (addendum §4).
"""

from __future__ import annotations

import argparse
import csv
import email.utils
import hashlib
import re
import sys
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import collect  # noqa: E402

FEEDS = {  # frozen list; changes after the approval commit need a dated note in TRIALS.md
    "investinglive_news": "https://investinglive.com/feed/news",
    "marketwatch_top": "https://feeds.content.dowjones.io/public/rss/mw_topstories",
    "bloomberg_markets": "https://feeds.bloomberg.com/markets/news.rss",
    "nyt_economy": "https://rss.nytimes.com/services/xml/rss/nyt/Economy.xml",
    "guardian_economics": "https://www.theguardian.com/business/economics/rss",
    "bbc_business": "https://feeds.bbci.co.uk/news/business/rss.xml",
    "yahoo_finance": "https://finance.yahoo.com/news/rssindex",
    "investing_economy": "https://www.investing.com/rss/news_14.rss",
}  # fmt: skip
FIELDS = ("published_at", "fetched_at", "feed", "headline", "url", "tags", "gold_mention")
ATOM = "{http://www.w3.org/2005/Atom}"


def _text(node: ET.Element | None) -> str:
    return (node.text or "").strip() if node is not None else ""


def _when(raw: str) -> datetime | None:
    raw = raw.strip()
    if not raw:
        return None
    try:
        t = email.utils.parsedate_tz(raw)
        if t:
            return datetime.fromtimestamp(email.utils.mktime_tz(t), UTC)
    except (TypeError, ValueError, OverflowError):
        pass
    try:
        d = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=UTC)
    except ValueError:
        return None


def items(body: bytes) -> list[tuple[str, str, datetime | None]]:
    root = ET.fromstring(body)
    out = []
    for it in root.iter("item"):
        out.append((_text(it.find("title")), _text(it.find("link")),
                    _when(_text(it.find("pubDate")) or _text(it.find("{http://purl.org/dc/elements/1.1/}date")))))  # fmt: skip  # noqa: E501
    for it in root.iter(f"{ATOM}entry"):
        link = it.find(f"{ATOM}link")
        href = link.get("href", "") if link is not None else ""
        out.append((_text(it.find(f"{ATOM}title")), href,
                    _when(_text(it.find(f"{ATOM}published")) or _text(it.find(f"{ATOM}updated")))))  # fmt: skip  # noqa: E501
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / "rss.csv"
    seen_url: set[str] = set()
    seen_text: set[str] = set()
    if path.exists():
        with path.open(newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                seen_url.add(r["url"])
                seen_text.add(re.sub(r"[^a-z ]", "", r["headline"].lower()).strip())
    now = datetime.now(UTC)
    new_rows = []
    for name, url in FEEDS.items():
        try:
            body = collect.get(url, timeout=30)
            got = items(body)
        except Exception as exc:  # noqa: BLE001 - one broken feed must not stop the others
            collect.log(f"{name}: {type(exc).__name__}: {str(exc)[:120]}")
            continue
        added = 0
        for title, link, when in got:
            headline = collect.norm(title)
            key = re.sub(r"[^a-z ]", "", headline.lower()).strip()
            if not headline or not link or link in seen_url or key in seen_text:
                continue
            tags = collect.tags_of(headline)
            gold = bool(collect.GOLD.search(headline))
            if not tags and not gold:
                continue
            seen_url.add(link)
            seen_text.add(key)
            pub = min(when or now, now)
            new_rows.append({
                "published_at": pub.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "fetched_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "feed": name, "headline": headline, "url": link,
                "tags": ";".join(tags), "gold_mention": int(gold),
            })  # fmt: skip
            added += 1
        collect.log(f"{name}: {len(got)} items, {added} new macro")
    write_header = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if write_header:
            w.writeheader()
        w.writerows(new_rows)
    collect.log(f"total new {len(new_rows)}; file rows {len(seen_url)}; "
                f"sha256 {hashlib.sha256(path.read_bytes()).hexdigest()[:16]}")  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main())
