"""Descriptor breakdowns on the labelled DEV candidates (run after study.py).
Writes out/breakdowns.txt."""
import sys

sys.path.insert(0, "research/design/generator")
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from study import summarize  # noqa: E402

OUT = "research/design/generator/out"
COLS = ["n", "per_day", "win_g%", "win_n%", "exp_n", "base_exp_n", "lift_g", "t_lift_g", "lift_n", "yrs_pos", "cost_r"]


def main():
    c = pd.read_parquet(f"{OUT}/candidates_dev.parquet")
    r = pd.read_parquet(f"{OUT}/random_dev.parquet")
    c, r = c[c["traded"]], r[r["traded"]]
    ndays = 2039          # DEV trading days in ctx (study_log.txt)
    out = []

    def sec(title, df, keys):
        s, _ = summarize(df, r, keys, ndays)
        out.append(f"\n## {title}\n" + s[(keys if isinstance(keys, list) else [keys]) + COLS].to_string(index=False, float_format=lambda x: f"{x:.3f}"))

    # 1. Fibonacci vs generic retracement depth
    x = c[c["setup"] == "retrace_M15leg"].copy()
    x["retr_bin"] = pd.cut(x["ev_retr"].astype(float), [0.30, 0.382, 0.5, 0.618, 0.70, 0.80], include_lowest=True).astype(str)
    sec("retracement depth bins (retrace_M15leg)", x, ["retr_bin"])
    v = x["ev_retr"].astype(float)
    near = np.min(np.abs(v.to_numpy()[:, None] - np.array([0.382, 0.5, 0.618])[None, :]), axis=1) <= 0.025
    x["near_fib"] = np.where(near, "within0.025_of_fib", "away")
    sec("near a Fibonacci ratio vs not (retrace_M15leg)", x, ["near_fib"])
    # 2. round-number class
    x = c[c["family"] == "round"].copy()
    x["cls"] = x["ev_round_class"].astype(float).astype(int).astype(str)
    sec("round numbers by class", x, ["cls"])
    sec("round numbers by class x event", x, ["setup", "cls"])
    # 3. level name x event
    x = c[c["family"] == "key_levels"].copy()
    sec("key levels: level x event", x, ["ev_level", "setup"])
    # 4. donchian width terciles
    x = c[c["setup"].str.startswith("donchian")].copy()
    x["w_q"] = x.groupby("setup")["ev_width_atr"].transform(lambda s: pd.qcut(s.astype(float), 3, labels=["narrow", "mid", "wide"])).astype(str)
    sec("donchian by range width tercile", x, ["setup", "w_q"])
    # 5. swing structure
    x = c[c["family"] == "swings"].copy()
    sec("swings by event", x, ["setup"])
    # 6. news by category
    x = c[c["family"] == "news_after"].copy()
    sec("news aftermath by category", x, ["setup", "ev_cat"])
    # 7. families by year
    sec("families by year", c, ["family", "year"])
    # 8. hour profile of all candidates vs random
    sec("all candidates by session", c, ["session"])
    with open(f"{OUT}/breakdowns.txt", "w") as fh:
        fh.write("\n".join(out))
    print("\n".join(out))


if __name__ == "__main__":
    main()
