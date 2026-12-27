"""Draw candlestick charts (PNG) for each trial packet from its CSV files. Run with a Python that has matplotlib:
    C:\\Users\\LENOVO\\AppData\\Local\\Programs\\Python\\Python311\\python.exe scripts/opus_trial_charts.py
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

PK = Path(__file__).resolve().parents[1] / "data" / "opus_trial" / "packets"
COL = {"previous_day_high": "#1f77b4", "previous_day_low": "#1f77b4", "previous_week_high": "#9467bd",
       "previous_week_low": "#9467bd", "asia_high": "#ff7f0e", "asia_low": "#ff7f0e"}


def draw(csv: Path, title: str, levels: dict, out: Path):
    d = pd.read_csv(csv, parse_dates=["time_server"])
    fig, ax = plt.subplots(figsize=(13, 6.5), dpi=90)
    x = range(len(d))
    w = 0.6
    for k, r in d.iterrows():
        up = r.close >= r.open
        c = "#26a69a" if up else "#ef5350"
        ax.vlines(k, r.low, r.high, color=c, linewidth=1)
        ax.add_patch(plt.Rectangle((k - w / 2, min(r.open, r.close)), w, max(abs(r.close - r.open), 1e-6), color=c))
    lo, hi = d.low.min(), d.high.max()
    pad = (hi - lo) * 0.08
    for name, v in levels.items():
        if name == "round_numbers":
            for rv in v:
                if lo - pad <= rv <= hi + pad:
                    ax.axhline(rv, color="#bbbbbb", linewidth=0.6, linestyle=":")
                    ax.text(len(d) + 0.5, rv, f"{rv:.0f}", fontsize=7, color="#888888", va="center")
            continue
        if name.startswith("today"):
            continue
        if lo - pad <= v <= hi + pad:
            ax.axhline(v, color=COL.get(name, "#555555"), linewidth=1, linestyle="--")
            ax.text(len(d) + 0.5, v, f"{name} {v:.2f}", fontsize=7, color=COL.get(name, "#555555"), va="center")
    ax.set_ylim(lo - pad, hi + pad)
    ax.set_xlim(-1, len(d) + 12)
    step = max(1, len(d) // 12)
    ax.set_xticks(list(x)[::step])
    ax.set_xticklabels([t.strftime("%m-%d %H:%M") for t in d.time_server[::step]], rotation=30, fontsize=7)
    ax.grid(alpha=0.2)
    ax.set_title(title + f"   (last close {d.close.iloc[-1]:.2f}, server time)", fontsize=10)
    fig.tight_layout()
    fig.savefig(out)
    plt.close(fig)


for folder in sorted(PK.iterdir()):
    levels = json.loads((folder / "levels.json").read_text(encoding="utf-8"))
    for tf, name in (("h4", "H4"), ("h1", "H1"), ("m15", "M15"), ("m5", "M5")):
        draw(folder / f"{tf}.csv", f"XAUUSD {name} — {folder.name}", levels, folder / f"chart_{tf}.png")
print("charts done for", len(list(PK.iterdir())), "packets")
