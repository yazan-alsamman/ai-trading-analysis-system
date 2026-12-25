"""Layer A: the rule-based part of the score (guide 8.1, decisions 70 and 72). Not the final score:
decision 77 combines it with Layer B later.

    points(feature)  piecewise-linear through the feature's anchors, held at the end anchors
    axis             weighted mean of the points of its available scored features; an axis with
                     none available is "not available" and its weight is spread over the
                     available axes in proportion (decision 70)
    total            weighted mean of the available axes (Risk 30, Discipline 20, Psychology 20,
                     Entry quality 15, Performance 15)
    caps             applied after the total: martingale flagged -> at most 40; no_sl_rate above
                     0.5 -> at most 50
    points lost      per feature: its effective weight x (100 - its points); they sum to
                     100 - the total before caps. A cap adds a line for what it removes.
"""

from dataclasses import dataclass, field

from app.trader.engine.detectors import Detection
from app.trader.engine.features import AXES, Feature

LABEL = "Layer A: the rule-based part of the score, not the final score"


def points(value: float, anchors: list[list[float]]) -> float:
    """Linear between anchors (in order of value), held at the end anchors beyond them."""
    if value <= anchors[0][0]:
        return float(anchors[0][1])
    for (x0, y0), (x1, y1) in zip(anchors, anchors[1:], strict=False):
        if value <= x1:
            return y0 + (y1 - y0) * (value - x0) / (x1 - x0)
    return float(anchors[-1][1])


@dataclass
class AxisScore:
    axis: str
    weight: float  # configured
    effective_weight: float  # after spreading the weights of unavailable axes; 0 if unavailable
    score: float | None
    features: dict[str, float]  # scored feature -> points
    reason: str | None = None


@dataclass
class RuleScore:
    status: str  # "scored" or "not_scored"
    reason: str | None
    confidence: str | None  # "full", "low", or None without a score
    trades: int
    total: float | None = None
    total_before_caps: float | None = None
    axes: list[AxisScore] = field(default_factory=list)
    caps_applied: list[dict] = field(default_factory=list)
    points_lost: list[dict] = field(default_factory=list)


def rule_score(
    features: dict[str, Feature],
    detectors: dict[str, Detection],
    trades: int,
    score: dict,
    minimum: dict,
) -> RuleScore:
    """``score``: the config's [score] table; ``minimum``: its [minimum] table."""
    if trades < minimum["no_score_below"]:
        reason = f"fewer than {minimum['no_score_below']} closed trades ({trades})"
        return RuleScore("not_scored", reason, None, trades)
    confidence = "low" if trades < minimum["low_confidence_below"] else "full"

    specs = score["features"]
    axes: list[AxisScore] = []
    for axis in AXES:
        own = {
            name: points(features[name].value, spec["anchors"])
            for name, spec in specs.items()
            if spec["axis"] == axis and features[name].value is not None
        }
        weights = {name: specs[name]["weight"] for name in own}
        if own and sum(weights.values()) > 0:
            value = sum(own[n] * weights[n] for n in own) / sum(weights.values())
            axes.append(AxisScore(axis, score["axes"][axis], 0.0, value, own))
        else:
            reason = "every scored feature of this axis is unavailable"
            axes.append(AxisScore(axis, score["axes"][axis], 0.0, None, {}, reason))

    available = [a for a in axes if a.score is not None]
    if not available:
        return RuleScore("not_scored", "every axis is unavailable", None, trades, axes=axes)
    weight_sum = sum(a.weight for a in available)
    for a in available:
        a.effective_weight = a.weight / weight_sum
    total = sum(a.effective_weight * a.score for a in available)

    lost = []
    for a in available:
        feature_weights = {n: specs[n]["weight"] for n in a.features}
        share_sum = sum(feature_weights.values())
        for name, value in a.features.items():
            weight = a.effective_weight * feature_weights[name] / share_sum
            lost.append(
                {
                    "feature": name,
                    "axis": a.axis,
                    "points": value,
                    "effective_weight": weight,
                    "points_lost": weight * (100 - value),
                }
            )

    caps = score["caps"]
    capped, applied = total, []
    martingale = detectors.get("martingale")
    if martingale is not None and martingale.flag:
        applied.append({"id": "martingale", "cap": caps["martingale"]})
    no_sl = features.get("no_sl_rate")
    if (
        no_sl is not None
        and no_sl.value is not None
        and no_sl.value > caps["no_stop_majority_share"]
    ):
        applied.append({"id": "no_stop_majority", "cap": caps["no_stop_majority"]})
    for cap in sorted(applied, key=lambda c: c["cap"]):
        cap["binding"] = capped > cap["cap"]  # the total was above it
        if cap["binding"]:
            lost.append(
                {
                    "feature": f"cap:{cap['id']}",
                    "axis": None,
                    "points": None,
                    "effective_weight": None,
                    "points_lost": capped - cap["cap"],
                }
            )
            capped = cap["cap"]
    lost.sort(key=lambda item: (-item["points_lost"], item["feature"]))
    return RuleScore(
        "scored",
        None,
        confidence,
        trades,
        total=capped,
        total_before_caps=total,
        axes=axes,
        caps_applied=applied,
        points_lost=lost,
    )
