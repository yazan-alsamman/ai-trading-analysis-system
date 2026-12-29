"""Collect a blind Finnhub pilot into a local zip, using the research machine only."""

import asyncio
import csv
import io
import json
import os
import sys
import tempfile
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import httpx
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from app.news.finnhub import CATEGORIES, fetch_category  # noqa: E402 - after sys.path


def annotation_sheet(rows):
    content = io.StringIO()
    writer = csv.writer(content)
    writer.writerow(["id", "headline", "label", "note"])
    for row in rows:
        title = row["title"]
        if title.lstrip().startswith(("=", "+", "-", "@")):
            title = "'" + title
        writer.writerow([row["external_id"], title, "", ""])
    return content.getvalue().encode("utf-8-sig")


async def main():
    key = os.getenv("FINNHUB_API_KEY") or dotenv_values(ROOT / ".env").get("FINNHUB_API_KEY")
    if not key or not key.strip():
        raise SystemExit("Missing FINNHUB_API_KEY in the workspace .env or process environment.")
    now = datetime.now(UTC)
    async with httpx.AsyncClient() as client:
        rows = []
        for category in CATEGORIES:
            rows.extend(await fetch_category(client, category, key.strip(), now))
    seen_ids, seen_titles, seen_urls = set(), set(), set()
    unique = []
    for row in sorted(rows, key=lambda r: (r["published_at"], r["external_id"])):
        identity, title, url = (
            row["external_id"],
            " ".join(row["title"].casefold().split()),
            row["url"],
        )
        if identity in seen_ids or title in seen_titles or url in seen_urls:
            continue
        seen_ids.add(identity)
        seen_titles.add(title)
        seen_urls.add(url)
        unique.append(row)
    if not unique:
        raise SystemExit("No eligible Finnhub headlines returned.")
    folder = ROOT / "ai-service/data/sentiment/finnhub-pilot"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / now.strftime("batch-%Y%m%dT%H%M%S%fZ.zip")
    sheet = annotation_sheet(unique)
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        archive = Path(tmp) / target.name
        with zipfile.ZipFile(archive, "x", zipfile.ZIP_DEFLATED) as bundle:
            bundle.writestr("annotator-A.csv", sheet)
            bundle.writestr("annotator-B.csv", sheet)
            bundle.writestr("source.json", json.dumps(unique, default=str, ensure_ascii=False))
        archive.rename(target)
    print(f"{len(unique)} headlines: {target}")


if __name__ == "__main__":
    asyncio.run(main())
