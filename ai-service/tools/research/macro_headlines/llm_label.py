"""Addendum 2 §6.3: LLM pre-labels for the train / V1 / V2 samples (never the test).

Each model sees only the frozen guide (MACRO_LABEL_GUIDE_v1.md) and the headlines: no date, no
source, no model output. Temperature 0, OpenRouter with provider data collection denied.
Standard library only.

    python3 llm_label.py --key-file .openrouter_key --guide MACRO_LABEL_GUIDE_v1.md \
        --model <openrouter model id> --samples prep/sample_train.csv prep/sample_v1.csv \
        prep/sample_v2.csv --out labels

Writes ``labels/llm_<model>.csv`` (uid, split, label, flags, driver, served_model, provider) and
``labels/llm_<model>.json`` (model id asked, models and providers that answered, prompt SHA-256,
guide SHA-256, counts). Resumes: rows already in the CSV are skipped.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
import time
import urllib.request
from collections import Counter
from pathlib import Path

URL = "https://openrouter.ai/api/v1/chat/completions"
BATCH = 20
LABELS = {"positive", "negative", "neutral"}
FLAGS = {"not_macro", "mixed", "unsure"}
SYSTEM = """You label financial headlines for a research dataset, following the guide below exactly.

{guide}

Output format: a JSON array, one object per headline, in the same order, each
{{"id": <the id given>, "label": "positive"|"negative"|"neutral", "flags": [zero or more of
"not_macro", "mixed", "unsure"], "driver": "<the driver row you used, or none>"}}.
Return only the JSON array."""


def prompt_sha(guide: str) -> str:
    return hashlib.sha256(SYSTEM.format(guide=guide).encode()).hexdigest()


def call(key: str, model: str, system: str, items: list[tuple[str, str]]) -> dict:
    user = "\n".join(f'{{"id": "{i}", "headline": {json.dumps(h)}}}' for i, h in items)
    body = {
        "model": model,
        "temperature": 0,
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": user}],
        "provider": {"data_collection": "deny"},
    }  # fmt: skip
    req = urllib.request.Request(URL, data=json.dumps(body).encode(), method="POST", headers={
        "Authorization": f"Bearer {key}", "Content-Type": "application/json",
        "X-Title": "research-headline-labelling"})  # fmt: skip
    with urllib.request.urlopen(req, timeout=180) as r:  # noqa: S310 - fixed https URL
        return json.loads(r.read())


def parse(content: str) -> list[dict]:
    m = re.search(r"\[.*\]", content, re.S)
    return json.loads(m.group(0)) if m else []


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--key-file", type=Path, required=True)
    ap.add_argument("--guide", type=Path, required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--samples", type=Path, nargs="+", required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    key = args.key_file.read_text().strip()
    guide = args.guide.read_text(encoding="utf-8")
    system = SYSTEM.format(guide=guide)
    slug = re.sub(r"[^a-z0-9]+", "_", args.model.lower())
    out_csv = args.out / f"llm_{slug}.csv"

    rows = []
    for p in args.samples:
        if "test" in p.name:
            sys.exit("refusing: the test split is labelled by humans only (addendum §6.5)")
        with p.open(newline="", encoding="utf-8") as f:
            rows += list(csv.DictReader(f))
    done: set[str] = set()
    if out_csv.exists():
        with out_csv.open(newline="", encoding="utf-8") as f:
            done = {r["uid"] for r in csv.DictReader(f)}
    todo = [r for r in rows if r["uid"] not in done]
    print(f"{len(rows)} rows, {len(done)} done, {len(todo)} to label", flush=True)

    served: Counter = Counter()
    providers: Counter = Counter()
    new_file = not out_csv.exists()
    with out_csv.open("a", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=("uid", "split", "label", "flags", "driver",
                                           "served_model", "provider"))  # fmt: skip
        if new_file:
            w.writeheader()
        for start in range(0, len(todo), BATCH):
            chunk = todo[start : start + BATCH]
            ids = {str(k): r for k, r in enumerate(chunk)}
            for attempt in range(4):
                try:
                    batch = [(k, r["headline"]) for k, r in ids.items()]
                    resp = call(key, args.model, system, batch)
                    answer = parse(resp["choices"][0]["message"]["content"])
                    got = {str(x.get("id")): x for x in answer}
                    if set(got) >= set(ids):
                        break
                    raise ValueError(f"answer covers {len(got)} of {len(ids)} ids")
                except Exception as exc:  # noqa: BLE001 - retry, then leave the batch for a rerun
                    print(f"batch {start}: attempt {attempt + 1}: {type(exc).__name__}: "
                          f"{str(exc)[:150]}", flush=True)  # fmt: skip
                    time.sleep(5 * (attempt + 1))
            else:
                continue
            served[resp.get("model", "")] += 1
            providers[resp.get("provider", "")] += 1
            for k, r in ids.items():
                x = got[k]
                label = str(x.get("label", "")).lower()
                flags = [f for f in x.get("flags") or [] if f in FLAGS]
                if label not in LABELS:
                    label, flags = "neutral", sorted(set(flags) | {"unsure"})
                w.writerow({"uid": r["uid"], "split": r["split"], "label": label,
                            "flags": ";".join(flags), "driver": str(x.get("driver", ""))[:80],
                            "served_model": resp.get("model", ""),
                            "provider": resp.get("provider", "")})  # fmt: skip
            fh.flush()
            print(f"{min(start + BATCH, len(todo))}/{len(todo)}", flush=True)

    meta = {
        "model_requested": args.model,
        "served_models": dict(served),
        "providers": dict(providers),
        "temperature": 0,
        "data_collection": "deny",
        "prompt_sha256": prompt_sha(guide),
        "guide_sha256": hashlib.sha256(guide.encode()).hexdigest(),
        "batch_size": BATCH,
    }
    (args.out / f"llm_{slug}.json").write_text(json.dumps(meta, indent=2))
    print(json.dumps(meta, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
