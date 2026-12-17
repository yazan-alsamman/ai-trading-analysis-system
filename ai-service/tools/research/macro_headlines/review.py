"""Addendum 2 §6.4: Yazan's human review of the macro headline labels, in a terminal.

Shows one headline at a time from ``review_yazan.csv`` (uid, split, headline; no LLM label, so
the 10% audit stays blind) and appends each answer to ``review_done.csv``. Resumes where it
stopped. Standard library only; run on the private server:

    python3 review.py --file labels/review_yazan.csv --out labels/review_done.csv

Keys: ``p`` positive, ``n`` negative, ``0`` neutral. Add flags after the label: ``x`` not_macro,
``m`` mixed, ``u`` unsure (any flag makes the label neutral, as the guide says), e.g. ``0x``.
Add a note after a space: ``p dollar falls``. ``q`` quits; answers are saved as you go.
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

LABELS = {"p": "positive", "n": "negative", "0": "neutral"}
FLAGS = {"x": "not_macro", "m": "mixed", "u": "unsure"}
FIELDS = ("uid", "split", "my_label", "flags", "note")
CHEAT = """For GOLD (guide table and clarification notes):
  negative: dollar up, USD/JPY USD/CHF USD/CAD up, EUR/GBP/AUD vs USD down, hawkish Fed or hike
            in play, yields up, strong US data (jobs, GDP, PMI, confidence), ceasefire/deal,
            gold falls, hotter US inflation WITH a rate angle
  positive: dollar down, dovish Fed or cut bets up, yields down, weak US data, sharp sell-off
            or risk-off, war/attack/escalation, new tariffs, shutdown, central-bank buying,
            gold rises, hotter US inflation with NO rate angle
  neutral:  non-US data and policy, previews and scheduled events, in-line data, plain rally,
            plain oil move, no direction; mixed (x/m/u flags) = neutral
Type ? to see this again."""


def parse(answer: str) -> tuple[str, list[str], str] | None:
    code, _, note = answer.strip().partition(" ")
    if not code or code[0] not in LABELS or any(c not in FLAGS for c in code[1:]):
        return None
    flags = sorted({FLAGS[c] for c in code[1:]})
    label = "neutral" if flags else LABELS[code[0]]
    return label, flags, note.strip()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    with args.file.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    done: set[str] = set()
    if args.out.exists():
        with args.out.open(newline="", encoding="utf-8") as f:
            done = {r["uid"] for r in csv.DictReader(f)}
    todo = [r for r in rows if r["uid"] not in done]
    new_file = not args.out.exists()
    print(__doc__.split("Keys:")[1].strip(), "\n")
    print(CHEAT, "\n")
    with args.out.open("a", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        if new_file:
            w.writeheader()
        for i, r in enumerate(todo, start=len(done) + 1):
            print(f"[{i}/{len(rows)}] {r['headline']}")
            while True:
                answer = input("> ").strip()
                if answer == "?":
                    print(CHEAT)
                    continue
                if answer == "q":
                    print(f"saved {i - 1} of {len(rows)}")
                    return 0
                got = parse(answer)
                if got:
                    break
                print("p / n / 0, optional x m u, optional note after a space; q to quit")
            label, flags, note = got
            w.writerow({"uid": r["uid"], "split": r["split"], "my_label": label,
                        "flags": ";".join(flags), "note": note})  # fmt: skip
            fh.flush()
    print(f"done: {len(rows)} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
