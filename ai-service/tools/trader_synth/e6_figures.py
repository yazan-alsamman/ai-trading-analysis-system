"""Figures of step E6 (notebook 08_narrative): the offline evaluation of the narrative template on
200 validation traders, with prices and with prices removed, in English and Arabic. The input is
the per-row table written by ``python -m tools.trader_synth.e6 offline``; each function returns
(figure, aggregate rows, caption). The rows hold counts and rates only, never a trader.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from tools.trader_synth import reporting

GROUPS = (("with", "en"), ("with", "ar"), ("without", "en"), ("without", "ar"))
COLOR = {"en": "#2563eb", "ar": "#d97706"}
DATA = (
    "Template only (no language model), narrative_v1; 200 validation traders of dataset"
    " e3a3-b39bbd64962b (seed 60006), each with prices and with prices removed, in English and"
    " Arabic; the test split is not read."
)


def _group(df: pd.DataFrame, prices: str, lang: str) -> pd.DataFrame:
    return df[(df.prices == (prices == "with")) & (df.lang == lang)]


def _name(prices: str, lang: str) -> str:
    return f"{prices} prices, {lang}"


def number_check(df: pd.DataFrame):
    """Pass rate of the number check per group, with the outcome status of the histories."""
    from matplotlib import pyplot as plt

    rows = []
    for prices, lang in GROUPS:
        g = _group(df, prices, lang)
        rows.append({"group": _name(prices, lang), "histories": len(g),
                     "passed": int(g.passed.sum()),
                     "pass_rate": round(float(g.passed.mean()), 4) if len(g) else None,
                     "scored": int((g.status == "scored").sum()),
                     "withheld": int((g.status == "withheld").sum()),
                     "not_scored": int((g.status == "not_scored").sum())})  # fmt: skip
    fig, (a, b) = plt.subplots(1, 2, figsize=(11, 3.8))
    x = np.arange(len(rows))
    colors = [COLOR[lang] for _, lang in GROUPS]
    a.bar(x, [100 * (r["pass_rate"] or 0) for r in rows], color=colors)
    for i, r in enumerate(rows):
        a.text(i, 101, f"{r['passed']}/{r['histories']}", ha="center", va="bottom", fontsize=8)
    a.set_xticks(x, [r["group"] for r in rows], rotation=15)
    a.set_ylim(0, 112)
    a.set_ylabel("number check passed (%)")
    a.set_title("Template number check")
    bottom = np.zeros(len(rows))
    for status, shade in (
        ("scored", "#059669"),
        ("withheld", "#9ca3af"),
        ("not_scored", "#4b5563"),
    ):
        values = np.array([r[status] for r in rows], float)
        b.bar(x, values, bottom=bottom, color=shade, label=status)
        bottom += values
    b.set_xticks(x, [r["group"] for r in rows], rotation=15)
    b.set_ylabel("histories")
    b.set_title("Outcome status of the histories")
    b.legend(fontsize=8)
    caption = ("Narrative template: share of texts that pass the number and wording check (left;"
               " required 100%) and the outcome status of the histories (right), per group.",
               DATA)  # fmt: skip
    return fig, rows, caption


def rule_coverage(df: pd.DataFrame, rules: list[str]):
    """How many histories each A2 and A3 rule reached, per group."""
    from matplotlib import pyplot as plt

    counts = np.zeros((len(rules), len(GROUPS)), int)
    for j, (prices, lang) in enumerate(GROUPS):
        used = _group(df, prices, lang).rules.str.split(";")
        for i, rule in enumerate(rules):
            counts[i, j] = int(used.apply(lambda xs, r=rule: r in xs).sum())
    rows = [{"rule": r, **{_name(p, lang): int(counts[i, j]) for j, (p, lang) in enumerate(GROUPS)}}
            for i, r in enumerate(rules)]  # fmt: skip
    fig, ax = plt.subplots(figsize=(8, 0.28 * len(rules) + 1.5))
    ax.imshow(np.where(counts > 0, np.log1p(counts), np.nan), cmap="Blues", aspect="auto")
    for i in range(len(rules)):
        for j in range(len(GROUPS)):
            ax.text(j, i, str(counts[i, j]), ha="center", va="center", fontsize=7,
                    color="#dc2626" if counts[i, j] == 0 else "black")  # fmt: skip
    ax.set_xticks(range(len(GROUPS)), [_name(p, lang) for p, lang in GROUPS], rotation=15)
    ax.set_yticks(range(len(rules)), rules, fontsize=7)
    ax.set_title("A2 and A3 rules reached (histories)")
    caption = ("Narrative template: number of histories in which each A2 (structure) and A3"
               " (wording) rule was applied, per group; 0 in red (a rule not reached here).",
               DATA)  # fmt: skip
    return fig, rows, caption


def length(df: pd.DataFrame):
    """Length of the template text in words, per group."""
    from matplotlib import pyplot as plt

    rows, data = [], []
    for prices, lang in GROUPS:
        w = _group(df, prices, lang).words
        data.append(w.to_numpy())
        rows.append({"group": _name(prices, lang), "histories": len(w),
                     "words_min": int(w.min()), "words_p5": float(w.quantile(0.05)),
                     "words_median": float(w.median()), "words_p95": float(w.quantile(0.95)),
                     "words_max": int(w.max())})  # fmt: skip
    fig, ax = plt.subplots(figsize=(7, 3.5))
    parts = ax.boxplot(data, patch_artist=True, showfliers=False)
    for patch, (_, lang) in zip(parts["boxes"], GROUPS, strict=True):
        patch.set_facecolor(COLOR[lang])
        patch.set_alpha(0.6)
    ax.set_xticks(range(1, len(GROUPS) + 1), [r["group"] for r in rows], rotation=15)
    ax.set_ylabel("words")
    ax.set_title("Template length")
    caption = ("Narrative template: length in words per group (box = quartiles, whiskers = 1.5"
               " IQR, outliers not drawn); Arabic needs fewer words for the same content.",
               DATA)  # fmt: skip
    return fig, rows, caption


FIGURES = {"number_check": number_check, "rule_coverage": rule_coverage, "length": length}


def save_all(df: pd.DataFrame, rules: list[str], step: str = "E6") -> list[str]:
    reporting.apply_style()
    saved = []
    for name, fn in FIGURES.items():
        fig, rows, caption = fn(df, rules) if name == "rule_coverage" else fn(df)
        reporting.save(fig, step=step, name=name, rows=rows, caption=caption)
        saved.append(name)
    return saved


# --- E6b: the live language-model evaluation ------------------------------------------------------

LIVE_DATA = (
    "Live language model (gemini-3.6-flash, temperature 0, narrative_v1.1 limits: 20 s a call, 30 s"
    " a request); 50 validation traders of dataset e3a3-b39bbd64962b (seed 60006, with prices),"
    " English and Arabic; synthetic payloads only, the test split is not read."
)
LANGS = ("en", "ar")


def llm_pass_rate(agg: dict):
    """Number-check pass rate at the first attempt and after the one regeneration, by language,
    with the share that fell back to the template."""
    from matplotlib import pyplot as plt

    rows = [{"lang": lang, "narratives": agg["groups"][lang]["narratives"],
             "first_attempt_pass_rate": agg["groups"][lang]["first_attempt_pass_rate"],
             "pass_rate_after_regeneration": agg["groups"][lang]["pass_rate_after_regeneration"],
             "template_share": agg["groups"][lang]["template_share"]}
            for lang in LANGS]  # fmt: skip
    fig, ax = plt.subplots(figsize=(7, 3.8))
    x, w = np.arange(len(LANGS)), 0.26
    bars = (("first_attempt_pass_rate", "first attempt", "#93c5fd"),
            ("pass_rate_after_regeneration", "after the regeneration", "#2563eb"),
            ("template_share", "template fallback", "#9ca3af"))  # fmt: skip
    for k, (key, label, color) in enumerate(bars):
        values = [100 * r[key] for r in rows]
        ax.bar(x + (k - 1) * w, values, w, color=color, label=label)
        for i, v in enumerate(values):
            ax.text(x[i] + (k - 1) * w, v + 1, f"{v:.0f}", ha="center", va="bottom", fontsize=8)
    ax.set_xticks(x, ["English", "Arabic"])
    ax.set_ylim(0, 125)
    ax.set_ylabel("narratives (%)")
    ax.set_title("Language model: number check passed")
    ax.legend(fontsize=8, loc="upper center", ncol=3)
    caption = ("Live language model: share of narratives whose text passed the number and wording"
               " check at the first attempt and after the one regeneration, and the share that"
               " fell back to the template, by language.", LIVE_DATA)  # fmt: skip
    return fig, rows, caption


def llm_rejections(agg: dict):
    """Call outcomes (passed, rejected, timeout, error, rate limit) and the rejection reason kinds,
    by language."""
    from matplotlib import pyplot as plt

    outcomes = ("passed", "rejected", "timeout", "error", "no_text", "rate_limit")
    reasons = sorted({k for lang in LANGS for k in agg["groups"][lang]["rejection_reasons"]})
    rows = [{"lang": lang, "what": "call outcome", "name": o,
             "count": agg["groups"][lang]["call_outcomes"].get(o, 0)}
            for lang in LANGS for o in outcomes]  # fmt: skip
    rows += [{"lang": lang, "what": "rejection reason", "name": r,
              "count": agg["groups"][lang]["rejection_reasons"].get(r, 0)}
             for lang in LANGS for r in reasons]  # fmt: skip
    fig, (a, b) = plt.subplots(1, 2, figsize=(12, 3.8))
    for axis, what, names in ((a, "call outcome", outcomes), (b, "rejection reason", reasons)):
        y, h = np.arange(len(names)), 0.38
        for k, lang in enumerate(LANGS):
            counts = [next(r["count"] for r in rows if r["lang"] == lang and r["what"] == what
                           and r["name"] == n) for n in names]  # fmt: skip
            axis.barh(y + (k - 0.5) * h, counts, h, color=COLOR[lang],
                      label="English" if lang == "en" else "Arabic")  # fmt: skip
        axis.set_yticks(y, names if names else [], fontsize=8)
        axis.invert_yaxis()
        axis.set_xlabel("calls")
        axis.legend(fontsize=8)
    if not reasons:
        b.cla()
        b.axis("off")
        b.text(0.5, 0.5, "No call was rejected by the number check", ha="center",
               va="center", fontsize=10, transform=b.transAxes)  # fmt: skip
    a.set_title("Outcome of each call")
    b.set_title("Rejected calls by reason" if reasons else "Rejected calls by reason (none)")
    caption = ("Live language model: outcome of every call (rate-limit or quota errors apart from"
               " model failures) and the number of rejected calls for each reason kind of the"
               " check, by language.", LIVE_DATA)  # fmt: skip
    return fig, rows, caption


def llm_latency(calls: pd.DataFrame, agg: dict):
    """Every call that returned a text, as a point, by language, against the 20 s limit. An
    answer after the limit (not used: the template answered) is marked apart. The first rows
    of the CSV are the summary of the calls answered in time; one row per answered call
    follows (no trader id)."""
    from matplotlib import pyplot as plt

    rows, calls_rows, ticks = [], [], []
    fig, ax = plt.subplots(figsize=(7, 3.6))
    for k, lang in enumerate(LANGS):
        s = agg["groups"][lang]["latency_answered_s"]
        rows.append({"lang": lang, "answered_calls": s["n"], "median_s": s["median"],
                     "p95_s": s["p95"], "max_s": s["max"], "row": "summary"})  # fmt: skip
        got = calls[(calls.lang == lang) & calls.answered].sort_values("latency_s")
        in_time = got.outcome.isin(["passed", "rejected"]).to_numpy()
        lat = got.latency_s.to_numpy(float)
        x = (
            k + 1 + np.linspace(-0.12, 0.12, len(lat))
            if len(lat) > 1
            else np.full(len(lat), k + 1.0)
        )
        name = "English" if lang == "en" else "Arabic"
        ax.scatter(x[in_time], lat[in_time], s=40, color=COLOR[lang], zorder=3,
                   label=f"{name}, answered in time")  # fmt: skip
        late_label = "answered after the limit (not used)" if (~in_time).any() else None
        ax.scatter(x[~in_time], lat[~in_time], s=60, marker="x", color="#dc2626", zorder=3,
                   label=late_label)  # fmt: skip
        ticks.append(
            f"{name}\nn = {int(in_time.sum())} in time"
            + (f", {int((~in_time).sum())} late" if (~in_time).any() else "")
        )
        for i, (v, ok) in enumerate(zip(lat, in_time, strict=True)):
            calls_rows.append({"lang": lang, "row": "call", "call": i + 1,
                               "latency_s": round(float(v), 3), "in_time": bool(ok)})  # fmt: skip
    ax.axhline(20, color="#dc2626", linestyle="--", linewidth=1)
    ax.text(2.45, 20.3, "20 s limit", color="#dc2626", fontsize=8, ha="right")
    ax.set_xticks([1, 2], ticks)
    ax.set_xlim(0.5, 2.5)
    ax.set_ylim(0, 26)
    ax.set_ylabel("seconds")
    ax.set_title("Language model: latency of every answered call")
    handles, labels = ax.get_legend_handles_labels()
    ax.legend(handles, labels, fontsize=8, loc="upper left")
    caption = ("Live language model: latency of every call that returned a text (points; too few"
               " for a box plot), by language, with the 20 s limit a call; an answer after the"
               " limit is marked with a cross. Summary of the in-time answers and one row per"
               " call in the CSV.", LIVE_DATA)  # fmt: skip
    return fig, rows + calls_rows, caption


def save_live(agg: dict, calls: pd.DataFrame, step: str = "E6") -> list[str]:
    reporting.apply_style()
    out = []
    for name, (fig, rows, caption) in (("llm_pass_rate", llm_pass_rate(agg)),
                                       ("llm_rejections", llm_rejections(agg)),
                                       ("llm_latency", llm_latency(calls, agg))):  # fmt: skip
        reporting.save(fig, step=step, name=name, rows=rows, caption=caption)
        out.append(name)
    return out
