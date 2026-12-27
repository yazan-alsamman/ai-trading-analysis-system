"""Figures in the standard layout of docs/trader/reporting.md: a PNG, a CSV of the exact numbers it
plots and a two-line caption, under docs/trader/figures/<step>/ (or, for figures about the real
trader, under TRADER_ANALYSIS_PRIVATE_DIR/figures/<step>/), plus the one index
docs/trader/figures/README.md. Nothing is ever written anywhere else.

    from tools.trader_synth import reporting
    reporting.apply_style()
    fig, ax = reporting.figure()
    ...
    reporting.save(fig, step="E2c", name="spread_by_month", rows=rows,
                   caption=("What it shows.", "Data, split and seed."))
    reporting.write_index()
"""

import csv
import io
import os
import re
from pathlib import Path

FIGURES = Path(__file__).resolve().parents[2] / "docs" / "trader" / "figures"
INDEX = FIGURES / "README.md"
PRIVATE_ENV = "TRADER_ANALYSIS_PRIVATE_DIR"
SAFE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_\-]*$")
# the index order; any other step comes after
STEPS = ("E2c", "E3a", "E3a2", "E3a3", "E3b", "E3", "E4", "E4a", "E4b", "E4c", "E4d", "E4e", "E5",
         "E5c", "E5d", "E6", "E8", "final")  # fmt: skip
COLORS = ("#2563eb", "#d97706", "#059669", "#dc2626", "#7c3aed", "#0891b2", "#4b5563")
DPI = 150


class FigurePathError(ValueError):
    """A figure would be written outside docs/trader/figures/ or the private folder."""


def _inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
    except ValueError:
        return False
    return True


def target_dir(step: str, private: bool = False, figures: Path = FIGURES) -> Path:
    """The folder a step's figures go to. Refuses names that could leave it, and a private
    figure without TRADER_ANALYSIS_PRIVATE_DIR."""
    if not SAFE.match(step):
        raise FigurePathError(f"not a step name: {step!r}")
    if private:
        folder = os.environ.get(PRIVATE_ENV)
        if not folder:
            raise FigurePathError(f"a private figure needs {PRIVATE_ENV}")
        root = Path(folder) / "figures"
    else:
        root = figures
    target = root / step
    if not _inside(target, root):
        raise FigurePathError(f"{target} is outside {root}")
    return target


def apply_style() -> None:
    """One look for every figure."""
    import matplotlib

    matplotlib.use("Agg")
    from matplotlib import pyplot as plt

    plt.rcParams.update(
        {
            "figure.dpi": 100,
            "savefig.dpi": DPI,
            "font.size": 9,
            "axes.titlesize": 9,
            "axes.labelsize": 9,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": True,
            "grid.alpha": 0.3,
            "axes.prop_cycle": matplotlib.cycler(color=list(COLORS)),
            "legend.frameon": False,
            "svg.hashsalt": "trader",
        }
    )


def figure(*args, **kwargs):
    from matplotlib import pyplot as plt

    return plt.subplots(*args, **kwargs)


def csv_text(rows: list[dict]) -> str:
    if not rows:
        raise ValueError("a figure needs the rows it plots")
    out = io.StringIO()
    # every column of every row, in the order first seen
    fields = list(dict.fromkeys(key for row in rows for key in row))
    writer = csv.DictWriter(out, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def save(
    fig,
    *,
    step: str,
    name: str,
    rows: list[dict],
    caption: tuple[str, str],
    private: bool = False,
    figures: Path = FIGURES,
) -> dict[str, Path]:
    """Writes <name>.png, <name>.csv and <name>.txt (the two caption lines) and closes the
    figure. Returns the three paths."""
    if not SAFE.match(name):
        raise FigurePathError(f"not a figure name: {name!r}")
    if len(caption) != 2 or not all(line.strip() and "\n" not in line for line in caption):
        raise ValueError("the caption is two non-empty lines")
    folder = target_dir(step, private, figures)
    paths = {kind: folder / f"{name}.{kind}" for kind in ("png", "csv", "txt")}
    for path in paths.values():
        if not _inside(path, folder):
            raise FigurePathError(f"{path} is outside {folder}")
    text = csv_text(rows)
    folder.mkdir(parents=True, exist_ok=True)
    fig.savefig(paths["png"], metadata={"Software": None}, bbox_inches="tight")
    paths["csv"].write_text(text, encoding="utf-8", newline="")
    paths["txt"].write_text(f"{caption[0].strip()}\n{caption[1].strip()}\n", encoding="utf-8")
    from matplotlib import pyplot as plt

    plt.close(fig)
    return paths


def _step_key(step: str) -> tuple:
    return (STEPS.index(step), step) if step in STEPS else (len(STEPS), step)


def index_text(figures: Path = FIGURES) -> str:
    """docs/trader/figures/README.md: every committed figure, grouped by step."""
    lines = [
        "# Trader analysis figures",
        "",
        "One index of every committed figure, grouped by step (docs/trader/reporting.md). Each",
        "figure has a CSV of the exact numbers it plots and a two-line caption next to it.",
        "Generated by `tools.trader_synth.reporting.write_index()`; do not edit by hand.",
    ]
    steps = sorted((p for p in figures.iterdir() if p.is_dir()), key=lambda p: _step_key(p.name))
    for step in steps:
        captions = sorted(step.glob("*.txt"))
        if not captions:
            continue
        lines += ["", f"## {step.name}", ""]
        for caption in captions:
            what, data = caption.read_text(encoding="utf-8").splitlines()[:2]
            stem = caption.stem
            lines.append(
                f"- **{stem}** ([PNG]({step.name}/{stem}.png), [CSV]({step.name}/{stem}.csv)): "
                f"{what} {data}"
            )
    return "\n".join(lines) + "\n"


def write_index(figures: Path = FIGURES) -> Path:
    index = figures / "README.md"
    index.write_text(index_text(figures), encoding="utf-8", newline="")
    return index
