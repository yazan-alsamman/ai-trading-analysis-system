"""Shared figure style and small helpers of the committee notebooks
(tools/trader_synth/notebooks/committee/).

The committee notebooks show the real training and evaluation code of each experiment with its
output saved below it. This module keeps their figures consistent and gives them three helpers:

- ``apply()``: one figure style everywhere (colour-blind-safe palette, font sizes, dpi 110);
- the ``%%needs_private`` cell magic: a cell that needs the private data folder runs only when
  TRADER_ANALYSIS_PRIVATE_DIR is set, and otherwise prints one line saying it was not run;
- ``proof()``: asserts that a quantity computed in the notebook equals the saved one within a
  tolerance and prints "matches the saved model" (or the saved result).

Nothing here writes a file, and nothing reads a test split.
"""

from __future__ import annotations

import os
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np

PRIVATE_ENV = "TRADER_ANALYSIS_PRIVATE_DIR"
DPI = 110

# Okabe-Ito, colour-blind safe; one fixed colour per role
PALETTE = ["#0072B2", "#E69F00", "#009E73", "#D55E00", "#CC79A7", "#56B4E9", "#F0E442", "#000000"]
BLUE, ORANGE, GREEN, RED, PURPLE, SKY, YELLOW, BLACK = PALETTE
GREY = "#8C8C8C"
TYPES = ["conservative", "disciplined", "aggressive", "gambler", "revenge", "martingale",
         "overtrader", "novice"]  # fmt: skip
TYPE_COLOURS = dict(zip(TYPES, PALETTE, strict=True))
SIZES = {"wide": (9.0, 3.6), "square": (5.2, 4.6), "pair": (10.0, 4.2), "tall": (9.0, 5.6)}


def apply() -> None:
    """The one style of every committee figure."""
    mpl.rcParams.update({
        "figure.dpi": DPI, "savefig.dpi": DPI, "figure.figsize": SIZES["wide"],
        "font.size": 9, "axes.titlesize": 10, "axes.titleweight": "bold", "axes.labelsize": 9,
        "xtick.labelsize": 8, "ytick.labelsize": 8, "legend.fontsize": 8,
        "legend.frameon": False, "axes.spines.top": False, "axes.spines.right": False,
        "axes.grid": True, "grid.color": "#E5E5E5", "grid.linewidth": 0.6,
        "axes.axisbelow": True, "axes.prop_cycle": mpl.cycler(color=PALETTE),
        "figure.constrained_layout.use": True,
    })  # fmt: skip


def figure(size: str = "wide", ncols: int = 1, nrows: int = 1, **kw):
    """A new figure in one of the fixed sizes."""
    return plt.subplots(nrows, ncols, figsize=SIZES[size], **kw)


def confusion(ax, counts, labels, *, shares: bool = False, title: str = "", cmap: str = "Blues"):
    """A confusion matrix: counts, or row shares (each true class sums to 1)."""
    m = np.asarray(counts, dtype=float)
    shown = m / np.maximum(m.sum(axis=1, keepdims=True), 1) if shares else m
    ax.imshow(shown, cmap=cmap, vmin=0, vmax=1 if shares else max(shown.max(), 1))
    top = 1 if shares else shown.max()
    for i in range(m.shape[0]):
        for j in range(m.shape[1]):
            text = f"{shown[i, j]:.2f}" if shares else f"{int(m[i, j])}"
            ax.text(j, i, text, ha="center", va="center", fontsize=7,
                    color="white" if shown[i, j] > 0.55 * top else "black")  # fmt: skip
    ax.set_xticks(range(len(labels)), labels, rotation=45, ha="right")
    ax.set_yticks(range(len(labels)), labels)
    ax.set_xlabel("predicted type")
    ax.set_ylabel("true type")
    ax.grid(False)
    ax.set_title(title)


def reliability(ax, predicted, observed, *, label: str, colour: str, counts=None) -> None:
    """One reliability curve (predicted against observed share) with the diagonal."""
    ax.plot([0, 1], [0, 1], color=GREY, lw=0.8, ls=":")
    ax.plot(predicted, observed, marker="o", ms=3.5, lw=1.4, color=colour, label=label)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.set_xlabel("mean predicted probability")
    ax.set_ylabel("observed share")


def private_dir() -> Path | None:
    value = os.environ.get(PRIVATE_ENV, "").strip()
    return Path(value) if value else None


def proof(what: str, computed, saved, tol: float, *, kind: str = "model") -> None:
    """Assert |computed - saved| <= tol (elementwise maximum) and print the pass line."""
    a = np.asarray(computed, dtype=float)
    b = np.asarray(saved, dtype=float)
    if a.shape != b.shape:
        raise AssertionError(f"{what}: shapes differ {a.shape} vs {b.shape}")
    diff = float(np.nanmax(np.abs(a - b))) if a.size else 0.0
    same_nan = bool((np.isnan(a) == np.isnan(b)).all())
    ok = diff <= tol and same_nan
    words = "matches the saved model" if kind == "model" else "matches the saved result"
    status = words if ok else "DOES NOT MATCH the saved " + kind
    print(f"{what}: largest difference {diff:.2e} (tolerance {tol:g}): {status}")
    if not ok:
        raise AssertionError(f"{what}: {diff} > {tol}")


def proof_equal(what: str, computed, saved, *, kind: str = "model") -> None:
    """Assert exact equality (labels, chosen settings, counts) and print the pass line."""
    words = "matches the saved model" if kind == "model" else "matches the saved result"
    shown = repr(computed)
    if len(shown) > 100:
        n = len(computed) if hasattr(computed, "__len__") else 1
        shown = f"{n} entries, all equal"
    if computed != saved:
        print(f"{what}: DOES NOT MATCH the saved {kind}")
        raise AssertionError(what)
    print(f"{what}: {shown}: {words}")


def _needs_private(line, cell):
    from IPython import get_ipython

    if private_dir() is None:
        print("not run here: this cell needs the private data folder (TRADER_ANALYSIS_PRIVATE_DIR)")
        return
    result = get_ipython().run_cell(cell)
    if result.error_in_exec is not None:
        raise result.error_in_exec
    if result.error_before_exec is not None:
        raise result.error_before_exec


def register() -> None:
    """Register ``%%needs_private`` in the running IPython kernel."""
    from IPython import get_ipython

    get_ipython().register_magic_function(_needs_private, "cell", "needs_private")
