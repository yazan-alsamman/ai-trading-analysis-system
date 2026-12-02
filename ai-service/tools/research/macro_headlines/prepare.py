"""Addendum 2, §4 and §6.2: gold-dataset overlap filter, date splits, cross-split dedup and the
fixed-seed labelling samples. No label, no model, no price.

    python prepare.py --pool out/pool.csv --gold gold.csv --out prep

``--gold`` is a CSV of the gold dataset's headlines (column ``title``, every split), e.g. the
``gold_news_kaggle`` subset written by ``multisource.py --raw``. Writes ``prep/sample_train.csv``,
``sample_v1.csv``, ``sample_v2.csv`` (uid, split, source, headline: the only columns a labeller
or LLM sees, besides the guide) and ``prep/manifest.json`` (counts only). Nothing is committed.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

SEED = 20261202
TRAIN_END = "2019-12-31T23:59:59Z"
V1_END = "2025-12-31T23:59:59Z"
SIZES = {"train": 4000, "v1": 800}
GOLD_CAP = 0.15
GEO_ONLY_CAP = 0.25
JACCARD = 0.8
V2_SOURCE = "investinglive_db"


def g1_norm(text: str) -> str:
    """G1 normalisation (PREREG_SENTIMENT §3): lower case, strip punctuation and digits."""
    text = re.sub(r"[^a-z\s]", " ", text.lower())
    return re.sub(r"\s+", " ", text).strip()


class NearDupIndex:
    """Exact and token-Jaccard >= t lookup against a fixed reference set (prefix filtering)."""

    def __init__(self, texts: list[str], t: float = JACCARD) -> None:
        self.t = t
        self.exact = set(texts)
        self.sets = [frozenset(x.split()) for x in texts if x]
        df = Counter(tok for s in self.sets for tok in s)
        self.rank = {tok: (n, tok) for tok, n in df.items()}  # rarer first
        self.index: dict[str, list[int]] = defaultdict(list)
        for i, s in enumerate(self.sets):
            for tok in self._prefix(s):
                self.index[tok].append(i)

    def _order(self, s: frozenset[str]) -> list[str]:
        return sorted(s, key=lambda tok: self.rank.get(tok, (0, tok)))

    def _prefix(self, s: frozenset[str]) -> list[str]:
        n = len(s)
        return self._order(s)[: n - math.ceil(self.t * n) + 1] if n else []

    def hit(self, text: str) -> bool:
        if text in self.exact:
            return True
        a = frozenset(text.split())
        if not a:
            return False
        seen: set[int] = set()
        for tok in self._prefix(a):
            for i in self.index.get(tok, ()):
                if i in seen:
                    continue
                seen.add(i)
                b = self.sets[i]
                if min(len(a), len(b)) < self.t * max(len(a), len(b)):
                    continue
                inter = len(a & b)
                if inter / (len(a) + len(b) - inter) >= self.t:
                    return True
        return False


def split_of(row: dict) -> str:
    if row["source"] == V2_SOURCE:
        return "v2"
    when = row["published_at"]
    if not when or when <= TRAIN_END:
        return "train"
    if when <= V1_END:
        return "v1"
    return "after_2025"  # not used here: the test is forward-only (addendum §4)


def stratified_sample(rows: list[dict], n: int, rng: random.Random) -> list[dict]:
    """Proportional by (source, first tag), then the gold-mention and geopolitics-only caps."""
    if len(rows) <= n:
        return list(rows)
    gold = [r for r in rows if r["gold_mention"] == "1"]
    geo = [r for r in rows if r["gold_mention"] != "1" and r["tags"] == "geopolitics"]
    rest = [r for r in rows if r["gold_mention"] != "1" and r["tags"] != "geopolitics"]
    take_gold = min(len(gold), int(GOLD_CAP * n), round(n * len(gold) / len(rows)))
    take_geo = min(len(geo), int(GEO_ONLY_CAP * n), round(n * len(geo) / len(rows)))
    take_rest = min(len(rest), n - take_gold - take_geo)

    def strat(pool: list[dict], k: int) -> list[dict]:
        groups: dict[tuple, list[dict]] = defaultdict(list)
        for r in pool:
            groups[(r["source"], (r["tags"].split(";") or [""])[0])].append(r)
        keys = sorted(groups)
        quota = {g: k * len(groups[g]) / len(pool) for g in keys}
        out: list[dict] = []
        for g in keys:
            out += rng.sample(groups[g], min(len(groups[g]), int(quota[g])))
        taken = {id(r) for r in out}
        left = [r for r in pool if id(r) not in taken] if len(out) < k else []
        out += rng.sample(left, min(len(left), k - len(out)))
        return out

    return strat(gold, take_gold) + strat(geo, take_geo) + strat(rest, take_rest)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pool", type=Path, required=True)
    ap.add_argument("--gold", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)

    with args.gold.open(newline="", encoding="utf-8") as f:
        gold_texts = [g1_norm(r["title"]) for r in csv.DictReader(f)]
    index = NearDupIndex([t for t in gold_texts if t])
    with args.pool.open(newline="", encoding="utf-8") as f:
        pool = list(csv.DictReader(f))

    removed: dict[str, Counter] = defaultdict(Counter)
    kept: list[dict] = []
    for r in pool:
        r["split"] = split_of(r)
        if index.hit(g1_norm(r["headline"])):
            removed[r["split"]][r["source"]] += 1
        else:
            kept.append(r)

    # cross-split dedup (G1): a text in an earlier split is dropped from later ones
    order = ("train", "v1", "v2", "after_2025")
    seen: set[str] = set()
    cross: Counter = Counter()
    by_split: dict[str, list[dict]] = defaultdict(list)
    for split in order:
        for r in [x for x in kept if x["split"] == split]:
            k = g1_norm(r["headline"])
            if k in seen:
                cross[split] += 1
                continue
            by_split[split].append(r)
        seen |= {g1_norm(r["headline"]) for r in by_split[split]}

    rng = random.Random(SEED)
    samples = {
        "train": stratified_sample(by_split["train"], SIZES["train"], rng),
        "v1": stratified_sample(by_split["v1"], SIZES["v1"], rng),
        "v2": list(by_split["v2"]),
    }
    hashes = {}
    for split, rows in samples.items():
        rng.shuffle(rows)  # labellers see a random order, not time or source order
        path = args.out / f"sample_{split}.csv"
        with path.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=("uid", "split", "source", "headline"))
            w.writeheader()
            for r in rows:
                w.writerow({"uid": r["uid"], "split": split, "source": r["source"],
                            "headline": r["headline"]})  # fmt: skip
        hashes[split] = hashlib.sha256(path.read_bytes()).hexdigest()

    manifest = {
        "seed": SEED,
        "pool_sha256": hashlib.sha256(args.pool.read_bytes()).hexdigest(),
        "gold_rows": len(gold_texts),
        "gold_overlap_removed": {k: dict(v) for k, v in removed.items()},
        "gold_overlap_removed_total": sum(sum(v.values()) for v in removed.values()),
        "cross_split_dups_removed": dict(cross),
        "available": {k: len(v) for k, v in by_split.items()},
        "sampled": {k: len(v) for k, v in samples.items()},
        "sampled_gold_mention": {k: sum(r["gold_mention"] == "1" for r in v)
                                 for k, v in samples.items()},  # fmt: skip
        "sampled_by_source": {k: dict(Counter(r["source"] for r in v))
                              for k, v in samples.items()},  # fmt: skip
        "sample_sha256": hashes,
    }
    (args.out / "manifest.json").write_text(json.dumps(manifest, indent=2))
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
