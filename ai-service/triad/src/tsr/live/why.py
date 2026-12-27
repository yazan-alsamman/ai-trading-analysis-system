"""Per-signal SHAP explanation ("why") for the three TRIAD brains (docs/WHY_SHAP.md).

All three brains score with LightGBM trees, so exact TreeSHAP is available from LightGBM itself
(`booster_.predict(X, pred_contrib=True)`): one contribution per feature + a base value, and
base + Σ contributions = the model's raw score, exactly. No `shap` package is needed.

    LEVELS (v1.2)  one LGBMClassifier       → contributions in log-odds; score shown as probability
    TREND (INTRA-5) mean of 3 LGBMRegressor  → contributions in expected net R (mean of the 3 = SHAP of the mean)
    SWARM (INTRA-F) mean of 3 LGBMRegressor of the family that won the minute → expected net R

`why_*` functions return the `why` object that goes into the backend `signal` event (schema `triad-why/0.1`).
They never raise: a failure returns {"schema": ..., "error": "..."} so the trading loop cannot break.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

SCHEMA = "triad-why/0.1"
METHOD = "TreeSHAP (LightGBM pred_contrib, exact)"
TOP_K = 8

LEVEL_GROUP = {0: "previous day high/low", 1: "previous week high/low", 2: "Asia session high/low",
               3: "H4 high/low", 4: "round number ($25 step)", -1: "none"}
CTYPE = {0: "pullback in a trend", 1: "level break"}
DOW = {0: "Monday", 1: "Tuesday", 2: "Wednesday", 3: "Thursday", 4: "Friday", 5: "Saturday", 6: "Sunday"}

# plain-English meaning of every model input; "(trade-relative)" = sign flipped for sells, so > 0 always means
# "in favour of the trade's direction". ATR = average true range.
FEATURES: dict[str, str] = {
    "side": "trade direction (+1 buy, -1 sell)",
    "group": "which level was broken",
    "lgroup": "which level was broken (-1 = not a level break)",
    "ctype": "candidate type",
    "bbefore": "how many level breaks already happened today before this one",
    "breaks_before": "how many level breaks already happened today before this one",
    "with_trigger": "1 if the trade goes the same way as the trigger move, 0 if against it",
    "hour": "hour of day (UTC)",
    "dow": "day of week (trading day)",
    "mins": "minutes since the 18:00 New York reopen",
    "mins_open": "minutes since the 18:00 New York reopen",
    "vol_regime": "H1 ATR ÷ its 20-day median (>1 = more volatile than usual)",
    "m1_vs_h1_atr": "M1 ATR ÷ H1 ATR (how fast the last minutes are moving)",
    "h1_vs_d1_atr": "H1 ATR ÷ daily ATR",
    "day_range_rel": "today's high-low range ÷ daily ATR (how much of a normal day is already used)",
    "day_move": "move since today's open ÷ daily ATR (trade-relative)",
    "prev_day_ret": "yesterday's move ÷ daily ATR (trade-relative)",
    "trend_h1": "price minus H1 EMA50, in H1 ATRs (trade-relative)",
    "trend_h4": "price minus H4 EMA20, in daily ATRs (trade-relative)",
    "slope_h4": "slope of the H4 EMA20, in H1 ATRs (trade-relative)",
    "break_strength": "how far the close is past the broken level, in M1 ATRs (trade-relative)",
    "break_body": "body of the signal candle ÷ its range (trade-relative)",
    "candle_body": "body of the signal candle ÷ its range (trade-relative)",
    "tickvol_rel": "tick volume ÷ its 60-minute average",
    "spread_rel": "spread ÷ its 1-day median (>1 = wider than usual)",
    "mom_15": "15-minute move in H1 ATRs (trade-relative)",
    "mom_60": "60-minute move in H1 ATRs (trade-relative)",
    "mom_240": "4-hour move in H1 ATRs (trade-relative)",
    "pos_in_prev_day": "position inside yesterday's range, trade-relative (0 = yesterday's extreme against the trade, "
                       "1 = the extreme with it, > 1 = already beyond it)",
    "room": "distance to the next known level ahead of the trade, in H1 ATRs (max 5)",
    "ahead_1": "distance to the nearest level ahead of the trade, in H1 ATRs (max 5)",
    "ahead_2": "distance to the 2nd level ahead of the trade, in H1 ATRs (max 5)",
    "behind_1": "distance to the nearest level behind the trade, in H1 ATRs (max 5)",
    "behind_2": "distance to the 2nd level behind the trade, in H1 ATRs (max 5)",
    "rng_15": "15-minute high-low range in H1 ATRs",
    "rng_60": "60-minute high-low range in H1 ATRs",
    "stop_atr": "the fixed $15 stop ÷ H1 ATR",
    "noise": "M5 ATR ÷ the $15 stop",
    "inv": "distance from the 15-minute extreme against the trade, in stops",
}
for _g, _txt in (("lab", "research-lab"), ("strat", "classic-strategy"), ("levels", "level"), ("six", "six-family")):
    FEATURES[f"same_{_g}"] = f"signals of the user's old {_txt} strategies on the SAME side in the last 30 min"
    FEATURES[f"opp_{_g}"] = f"signals of the user's old {_txt} strategies on the OPPOSITE side in the last 30 min"

# Arabic labels (the site shows both languages); same keys as FEATURES
FEATURES_AR: dict[str, str] = {
    "side": "اتجاه الصفقة (+1 شراء، -1 بيع)",
    "group": "نوع المستوى المكسور",
    "lgroup": "نوع المستوى المكسور (-1 = مش كسر مستوى)",
    "ctype": "نوع المرشح",
    "bbefore": "عدد كسرات المستويات اليوم قبل هاد الكسر",
    "breaks_before": "عدد كسرات المستويات اليوم قبل هاد الكسر",
    "with_trigger": "1 إذا الصفقة بنفس اتجاه حركة الإشارة، 0 إذا عكسها",
    "hour": "الساعة (UTC)",
    "dow": "يوم الأسبوع (يوم التداول)",
    "mins": "الدقائق من افتتاح نيويورك 18:00",
    "mins_open": "الدقائق من افتتاح نيويورك 18:00",
    "vol_regime": "ATR الساعة ÷ وسيطه لآخر 20 يوم (أكبر من 1 = تذبذب أعلى من العادي)",
    "m1_vs_h1_atr": "ATR الدقيقة ÷ ATR الساعة (سرعة الحركة بآخر الدقائق)",
    "h1_vs_d1_atr": "ATR الساعة ÷ ATR اليوم",
    "day_range_rel": "مدى اليوم لهلق ÷ ATR اليوم (قديش استُهلك من يوم عادي)",
    "day_move": "الحركة من افتتاح اليوم ÷ ATR اليوم (نسبةً لاتجاه الصفقة)",
    "prev_day_ret": "حركة مبارح ÷ ATR اليوم (نسبةً لاتجاه الصفقة)",
    "trend_h1": "السعر ناقص EMA50 على الساعة، بوحدات ATR الساعة (نسبةً لاتجاه الصفقة)",
    "trend_h4": "السعر ناقص EMA20 على 4 ساعات، بوحدات ATR اليوم (نسبةً لاتجاه الصفقة)",
    "slope_h4": "ميل EMA20 على 4 ساعات، بوحدات ATR الساعة (نسبةً لاتجاه الصفقة)",
    "break_strength": "قديش السعر سكّر بعد المستوى المكسور، بوحدات ATR الدقيقة (نسبةً لاتجاه الصفقة)",
    "break_body": "جسم شمعة الإشارة ÷ مداها (نسبةً لاتجاه الصفقة)",
    "candle_body": "جسم شمعة الإشارة ÷ مداها (نسبةً لاتجاه الصفقة)",
    "tickvol_rel": "حجم التك ÷ متوسطه لآخر 60 دقيقة",
    "spread_rel": "السبريد ÷ وسيطه لآخر يوم (أكبر من 1 = أعرض من العادي)",
    "mom_15": "حركة آخر 15 دقيقة بوحدات ATR الساعة (نسبةً لاتجاه الصفقة)",
    "mom_60": "حركة آخر ساعة بوحدات ATR الساعة (نسبةً لاتجاه الصفقة)",
    "mom_240": "حركة آخر 4 ساعات بوحدات ATR الساعة (نسبةً لاتجاه الصفقة)",
    "pos_in_prev_day": "مكان السعر بمدى مبارح نسبةً للصفقة (0 = الطرف العكسي، 1 = الطرف مع الصفقة، أكبر من 1 = تجاوزه)",
    "room": "المسافة لأقرب مستوى قدّام الصفقة، بوحدات ATR الساعة (أقصى 5)",
    "ahead_1": "المسافة لأقرب مستوى قدّام الصفقة، بوحدات ATR الساعة (أقصى 5)",
    "ahead_2": "المسافة لتاني مستوى قدّام الصفقة، بوحدات ATR الساعة (أقصى 5)",
    "behind_1": "المسافة لأقرب مستوى ورا الصفقة، بوحدات ATR الساعة (أقصى 5)",
    "behind_2": "المسافة لتاني مستوى ورا الصفقة، بوحدات ATR الساعة (أقصى 5)",
    "rng_15": "مدى آخر 15 دقيقة بوحدات ATR الساعة",
    "rng_60": "مدى آخر ساعة بوحدات ATR الساعة",
    "stop_atr": "الستوب الثابت $15 ÷ ATR الساعة",
    "noise": "ATR الخمس دقائق ÷ الستوب $15",
    "inv": "المسافة عن طرف آخر 15 دقيقة العكسي، بوحدات الستوب",
}
for _g, _txt in (("lab", "استراتيجيات المختبر"), ("strat", "الاستراتيجيات الكلاسيكية"), ("levels", "استراتيجيات المستويات"),
                 ("six", "استراتيجيات العائلات الست")):
    FEATURES_AR[f"same_{_g}"] = f"إشارات {_txt} القديمة بنفس الاتجاه بآخر 30 دقيقة"
    FEATURES_AR[f"opp_{_g}"] = f"إشارات {_txt} القديمة بالاتجاه المعاكس بآخر 30 دقيقة"


def describe_value(name: str, v) -> str | None:
    """Readable form of coded values; None when the number speaks for itself."""
    if v is None or (isinstance(v, float) and not math.isfinite(v)):
        return "missing"
    if name == "side":
        return "buy" if v > 0 else "sell"
    if name in ("group", "lgroup"):
        return LEVEL_GROUP.get(int(v), str(v))
    if name == "ctype":
        return CTYPE.get(int(v), str(v))
    if name == "dow":
        return DOW.get(int(v), str(v))
    if name == "with_trigger":
        return "with the trigger" if v else "against the trigger"
    if name in ("mins", "mins_open"):
        return f"{int(v) // 60}h{int(v) % 60:02d} after the NY 18:00 reopen"
    return None


def _num(v):
    v = float(v)
    return round(v, 4) if math.isfinite(v) else None


def contributions(models, X: pd.DataFrame) -> np.ndarray:
    """(n, F + 1) SHAP matrix in raw model units; last column = base value. Several models → their mean."""
    ms = models if isinstance(models, (list, tuple)) else [models]
    return np.mean([m.booster_.predict(X, pred_contrib=True) for m in ms], axis=0)


def build(row: pd.Series, contrib: np.ndarray, *, brain: str, output: str, score: float,
          threshold: float | None = None, model: str | None = None, extra: dict | None = None,
          top_k: int = TOP_K) -> dict:
    """One `why` object from a feature row and its SHAP row (same column order, base value last)."""
    names = list(row.index)
    phi, base = contrib[:-1], float(contrib[-1])
    raw = base + float(phi.sum())
    order = np.argsort(-np.abs(phi), kind="stable")
    factors = []
    for rank, j in enumerate(order):
        n, v = names[j], row.iloc[j]
        f = {"feature": n, "value": _num(v) if v is not None else None,
             "shap": round(float(phi[j]), 5), "effect": "for" if phi[j] > 0 else ("against" if phi[j] < 0 else "none"),
             "top": rank < top_k}
        if rank < top_k:                       # meanings only on the top factors: keeps a signal event ≈ 3 KB
            f["meaning"] = FEATURES.get(n, n)
            f["meaning_ar"] = FEATURES_AR.get(n, n)
        t = describe_value(n, v)
        if t is not None:
            f["value_text"] = t
        factors.append(f)
    out = {"schema": SCHEMA, "method": METHOD, "brain": brain, "model": model, "output": output,
           "base_value": round(base, 5), "raw_score": round(raw, 5),
           "score": round(float(score), 5), "threshold": None if threshold is None else round(float(threshold), 5),
           "sum_for": round(float(phi[phi > 0].sum()), 5), "sum_against": round(float(phi[phi < 0].sum()), 5),
           "factors": factors}
    if output == "log_odds":
        out["base_prob"] = round(1 / (1 + math.exp(-base)), 4)
        out["prob"] = round(1 / (1 + math.exp(-raw)), 4)
    if extra:
        out.update(extra)
    return out


def _safe(fn):
    def wrap(*a, **k):
        try:
            return fn(*a, **k)
        except Exception as e:  # noqa: BLE001 — an explanation must never break the trading loop
            return {"schema": SCHEMA, "error": f"{type(e).__name__}: {e}"}
    wrap.__name__, wrap.__doc__ = fn.__name__, fn.__doc__
    return wrap


@_safe
def why_levels(model, X: pd.DataFrame, k: int, score: float, thr5: float | None = None, contrib=None) -> dict:
    """LEVELS v1.2: row k of the event-feature matrix X (model = art['v12']['model'])."""
    C = contributions(model, X.iloc[[k]]) if contrib is None else contrib[k:k + 1]
    return build(X.iloc[k], C[0], brain="LEVELS", output="log_odds", score=score, threshold=thr5,
                 model="v1.2 LightGBM classifier", extra={"score_unit": "probability the break wins (uncalibrated)"})


@_safe
def why_trend(models, X: pd.DataFrame, score: float, threshold: float, month: str | None = None) -> dict:
    """TREND (INTRA-5): X = one row of intra5.FEAT."""
    C = contributions(models, X)
    return build(X.iloc[0], C[0], brain="TREND", output="expected_net_R", score=score, threshold=threshold,
                 model=f"INTRA-5 C+D, 3 LightGBM regressions, month {month}", extra={"score_unit": "expected net R"})


@_safe
def why_swarm(models, X: pd.DataFrame, family: str, score: float, threshold: float, month: str | None = None) -> dict:
    """SWARM (INTRA-F-6): X = one row of intraf.FEAT; models = the winning family's 3 regressions."""
    C = contributions(models, X)
    return build(X.iloc[0], C[0], brain="SWARM", output="expected_net_R", score=score, threshold=threshold,
                 model=f"INTRA-F {family} family, 3 LightGBM regressions, month {month}",
                 extra={"score_unit": "expected net R", "family": family})


def top_only(w: dict | None) -> dict | None:
    """Short form for near-miss events: only the top factors (≈ 1.5 KB instead of ≈ 3.5 KB)."""
    if not w or "factors" not in w:
        return w
    return {**w, "factors": [f for f in w["factors"] if f.get("top")]}


def near_miss(brain: str, side: int, score: float, threshold: float, ref_price: float, why: dict | None,
              detail: dict | None = None, reason: str | None = None) -> dict:
    """`data` of a `candidate_scored` event: the best candidate of a minute in which the brain took no signal."""
    return {"side": "buy" if side > 0 else "sell", "score": round(float(score), 5),
            "threshold": None if threshold is None else round(float(threshold), 5),
            "gap": None if threshold is None else round(float(score) - float(threshold), 5),
            "ref_price": float(ref_price), "reason": reason or "below threshold", "detail": detail or {},
            "why": top_only(why)}
