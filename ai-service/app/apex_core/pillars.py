"""17-Pillar GOLD APEX v5.06 Mirror + Multi-Asset Companion Evaluators (USDJPY, DAX40, WTI, N225).

100% strictly causal closed-bar evaluation matching ``GOLD_APEX_v5_06_LIVE_EA.mq5``,
``USDJPY_NarrowAsia_v1_01_EA.mq5``, and ``APEX_Turtle20d_MultiAsset_v1_00_EA.mq5``.
Every detected signal includes:
- Exact TreeSHAP attribution (for all 12 AI pillars) or structured Rule Evidence (for pure rules)
- 3-option physical ``MultiTpPlan`` (Conservative / Balanced [v5.06 official] / Runner)
- AI percentile score, conviction multiplier, Soft-SL Taper flag, and causal context snapshot
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field
from typing import Any, Literal

import numpy as np

from app.apex_core.config import (
    ALL_PILLARS,
    SYMBOL_SPECS,
    V506_LIVE_DEFAULTS,
    active_symbols,
    canonical_symbol,
)
from app.apex_core.features import (
    CrossAssetSnapshot,
    IncrementalAssetState,
    M1Bar,
    NyClock,
)
from app.apex_core.models_loader import (
    ApexModelBundle,
    CausalCalibrationBuffer,
    calc_conviction_mult,
    compute_consensus_score,
    get_model_bundle,
)
from app.apex_core.multi_tp import build_multi_tp_plan
from app.apex_core.schemas import Direction, MultiTpPlan, ShapExplanation
from app.apex_core.shap_explainer import explain_rule_evidence, explain_tree_shap


@dataclass
class DetectedSignal:
    setup_id: str
    symbol: str
    pillar: str
    magic: int
    direction: Direction
    utc_s: int
    entry_price: float
    sl_price: float
    sl_dist: float
    sl_pct_price: float
    sl_taper_applied: bool
    tp_price: float | None
    partial_tp1_price: float | None
    percentile_score: float | None
    threshold: float
    conviction_mult: float
    rp25_weight: float
    shap: ShapExplanation
    multi_tp: MultiTpPlan
    score_kind: Literal["ai_percentile", "rule"] = "ai_percentile"
    engine_version: str = "5.06.0"
    context: dict[str, Any] = field(default_factory=dict)

    def to_event_data(self) -> dict[str, Any]:
        return {
            "setup_id": self.setup_id,
            "symbol": self.symbol,
            "pillar": self.pillar,
            "magic": self.magic,
            "direction": self.direction,
            "utc_s": self.utc_s,
            "entry_price": self.entry_price,
            "sl_price": self.sl_price,
            "sl_dist": self.sl_dist,
            "sl_pct_price": self.sl_pct_price,
            "sl_taper_applied": self.sl_taper_applied,
            "tp_price": self.tp_price,
            "partial_tp1_price": self.partial_tp1_price,
            "percentile_score": self.percentile_score,
            "score_kind": self.score_kind,
            "engine_version": self.engine_version,
            "threshold": self.threshold,
            "conviction_mult": self.conviction_mult,
            "rp25_weight": self.rp25_weight,
            "shap": self.shap.model_dump(mode="json"),
            "multi_tp": self.multi_tp.model_dump(mode="json"),
            "context": self.context,
        }


def _apply_hard_stop_floor(
    raw_sl: float,
    datr: float,
    h1_atr: float,
    spread_usd: float,
    min_datr_m: float,
    min_h1_m: float,
) -> float:
    s = max(raw_sl, (max(spread_usd, 0.10) + 0.17) / 0.05)
    if datr > 0.0 and min_datr_m * datr > s:
        s = min_datr_m * datr
    if h1_atr > 0.0 and min_h1_m * h1_atr > s:
        s = min_h1_m * h1_atr
    return s


def _make_setup_id(symbol: str, pillar: str, direction: Direction, utc_s: int) -> str:
    raw = f"{symbol}|{pillar}|{direction}|{utc_s}"
    h = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]
    return f"apx_{symbol.lower()}_{pillar.lower()}_{utc_s}_{h}"


class GoldApexV506Engine:
    """Stateful 17-pillar GOLD APEX v5.06 closed-bar mirror with exact TreeSHAP & Multi-TP."""

    def __init__(
        self,
        bundle: ApexModelBundle | None = None,
        *,
        use_opt_exits: bool = True,
        smart_relax_p03_p07: bool = True,
        p03_eod_runner: bool = True,
        news_utc_s: list[int] | set[int] | None = None,
    ) -> None:
        self.bundle = bundle or get_model_bundle()
        self.cal: dict[str, CausalCalibrationBuffer] = self.bundle.make_calibration_buffers()
        self.state = IncrementalAssetState(symbol="XAUUSD")
        self.use_opt_exits = use_opt_exits
        self.smart_relax = smart_relax_p03_p07
        self.p03_eod_runner = p03_eod_runner
        self.news_utc_s: list[int] = sorted(int(t) for t in (news_utc_s or []))
        if not self.news_utc_s:
            news_path = self.bundle.models_dir / "news_utc.json"
            if news_path.exists():
                try:
                    loaded = json.loads(news_path.read_text(encoding="utf-8"))
                    if isinstance(loaded, list):
                        self.news_utc_s = sorted(int(t) for t in loaded)
                except Exception:  # noqa: BLE001
                    self.news_utc_s = []

        # Per-day & stateful deduplication + EA execution gate trackers
        self._reset_day_flags()
        self.kelt_prev_st: int = 0
        self.swarm_prev_score: int = 0
        self.dedup: dict[str, int] = {}
        self.pillar_last_ts: dict[str, int] = {}
        self.recent_same_side: list[tuple[int, int]] = []
        self._current_bar_spread_pts: float = 0.0

    def set_news_events(self, events_utc_s: list[int] | set[int]) -> None:
        """Load high-impact USD macro news timestamps (Unix UTC seconds) for 5m blackout."""
        self.news_utc_s = sorted(int(t) for t in events_utc_s)

    def _reset_day_flags(self) -> None:
        self.p7_used: list[bool] = [False] * 8
        self.p9_u_done = False
        self.p9_d_done = False
        self.sge_u_done = False
        self.sge_d_done = False
        self.v11_u_done = False
        self.v11_d_done = False
        self.v16_u_done = False
        self.v16_d_done = False
        self.v17_u_done = False
        self.v17_d_done = False
        self.ca1_fired_today = False
        self.r50_levels: dict[float, bool] = {}  # level -> armed
        self.r100_levels: dict[float, bool] = {}
        self.swarm_prev_score = 0
        self.pillar_day_counts: dict[str, int] = {}
        self.day_trade_count: int = 0

    def _is_news_blackout(self, utc_s: int, window_s: int = 300) -> bool:
        """Return True if a scheduled high-impact news release is within ``[0, window_s]`` ahead."""
        if not self.news_utc_s:
            return False
        for ts in self.news_utc_s:
            delta = ts - utc_s
            if 0 <= delta <= window_s:
                return True
            if delta > window_s:
                break
        return False

    def _passes_ea_execution_gates(
        self, pillar_id: str, side: int, clk: NyClock
    ) -> tuple[bool, int]:
        """Mirror GOLD_APEX_v5_06_LIVE_EA.mq5 execution gates before publishing a signal.

        Enforces:
        1. Hard panic spread cap (``max_spread_pts`` = 75pt)
        2. Dynamic 20-day relative spread guard (``max_rel_spread_mult`` = 1.75x)
        3. 5-minute pre-news blackout for ``news_sensitive`` pillars
        4. Per-pillar daily trade limit (``spec.max_day``) and cooldown (``spec.cooldown_min``)
        5. Portfolio daily trade cap (``max_daily_trades`` = 25) & 15m same-side cluster cap (4)
        """
        spec = ALL_PILLARS[pillar_id]
        sp = self._current_bar_spread_pts
        max_sp = float(V506_LIVE_DEFAULTS["max_spread_pts"])
        if max_sp > 0.0 and sp > max_sp:
            return False, 0

        rel_mult = float(V506_LIVE_DEFAULTS["max_rel_spread_mult"])
        if (
            rel_mult > 0.0
            and len(self.state.exec_sp_ring) >= 5
            and self.state.exec_sp_20d_mean > 0.0
            and sp > rel_mult * self.state.exec_sp_20d_mean
        ):
            return False, 0

        if spec.news_sensitive and self._is_news_blackout(clk.utc_s, window_s=300):
            return False, 0

        if self.pillar_day_counts.get(pillar_id, 0) >= spec.max_day:
            return False, 0

        last_ts = self.pillar_last_ts.get(pillar_id, -(10**12))
        if (clk.utc_s - last_ts) < spec.cooldown_min * 60:
            return False, 0

        if self.day_trade_count >= int(V506_LIVE_DEFAULTS["max_daily_trades"]):
            return False, 0

        # Prune 15m same-side cluster history and check cap
        self.recent_same_side = [
            (ts, s) for ts, s in self.recent_same_side if 0 <= (clk.utc_s - ts) <= 900
        ]
        cluster_rank = sum(1 for _, s in self.recent_same_side if s == side)
        if cluster_rank >= len(V506_LIVE_DEFAULTS["cluster_weights"]):
            return False, cluster_rank

        return True, cluster_rank

    def _check_dedup(self, key: str, utc_s: int, gap_s: int) -> bool:
        prev = self.dedup.get(key, -(10**12))
        if (utc_s - prev) < gap_s:
            return False
        self.dedup[key] = utc_s
        return True

    def _build_signal(
        self,
        *,
        pillar_id: str,
        side: int,
        clk: NyClock,
        entry_px: float,
        sl_dist: float,
        tp_dist: float,
        partial_tp1_dist: float,
        pct_score: float | None,
        threshold: float,
        conv_mult: float,
        shap: ShapExplanation,
        cross: CrossAssetSnapshot,
        score_kind: Literal["ai_percentile", "rule"] = "ai_percentile",
    ) -> DetectedSignal | None:
        spec = ALL_PILLARS[pillar_id]
        sym = SYMBOL_SPECS["XAUUSD"]
        sl_pct = (sl_dist / entry_px) * 100.0 if entry_px > 0 else 0.0
        if sl_pct > V506_LIVE_DEFAULTS["max_sl_pct_price"]:
            return None

        gates_ok, cluster_rank = self._passes_ea_execution_gates(pillar_id, side, clk)
        if not gates_ok:
            return None

        # Record accepted signal against EA execution gates
        self.pillar_day_counts[pillar_id] = self.pillar_day_counts.get(pillar_id, 0) + 1
        self.pillar_last_ts[pillar_id] = clk.utc_s
        self.day_trade_count += 1
        self.recent_same_side.append((clk.utc_s, side))

        tapered = sl_pct > V506_LIVE_DEFAULTS["sl_taper_start_pct"]
        direction: Direction = "buy" if side > 0 else "sell"
        sl_px = round(entry_px - sl_dist if side > 0 else entry_px + sl_dist, sym.digits)
        tp_px = (
            round(entry_px + tp_dist if side > 0 else entry_px - tp_dist, sym.digits)
            if tp_dist > 0.0
            else None
        )
        part_px = (
            round(
                entry_px + partial_tp1_dist if side > 0 else entry_px - partial_tp1_dist,
                sym.digits,
            )
            if partial_tp1_dist > 0.0
            else None
        )

        # Gather structural levels for smart Multi-TP alignment
        levels = [self.state.vwap]
        if self.state.has_pd:
            levels.extend([self.state.pdh, self.state.pdl])
        if self.state.as_has:
            levels.extend([self.state.ash, self.state.asl])
        r50 = math.floor(entry_px / 50.0) * 50.0
        levels.extend([r50, r50 + 50.0, r50 + 100.0, r50 - 50.0])

        multi_tp = build_multi_tp_plan(
            symbol="XAUUSD",
            pillar=pillar_id,
            direction=direction,
            entry_price=entry_px,
            sl_price=sl_px,
            sl_dist=sl_dist,
            structural_levels=levels,
            datr=self.state.datr if self.state.datr > 0 else None,
        )
        ctx = self.state.context_summary(cross)
        ctx["cluster_rank"] = cluster_rank
        ctx["score_kind"] = score_kind
        ctx["spread_pts"] = round(self._current_bar_spread_pts, 1)

        return DetectedSignal(
            setup_id=_make_setup_id("XAUUSD", pillar_id, direction, clk.utc_s),
            symbol="XAUUSD",
            pillar=pillar_id,
            magic=spec.magic,
            direction=direction,
            utc_s=clk.utc_s,
            entry_price=round(entry_px, sym.digits),
            sl_price=sl_px,
            sl_dist=round(sl_dist, sym.digits),
            sl_pct_price=round(sl_pct, 3),
            sl_taper_applied=tapered,
            tp_price=tp_px,
            partial_tp1_price=part_px,
            percentile_score=round(pct_score, 4) if pct_score is not None else None,
            score_kind=score_kind,
            engine_version=self.bundle.version,
            threshold=round(threshold, 4),
            conviction_mult=round(conv_mult, 2),
            rp25_weight=spec.rp25_weight_2026,
            shap=shap,
            multi_tp=multi_tp,
            context=ctx,
        )

    def _score_single(self, head: str, x_vec: np.ndarray, record: bool = True) -> float:
        raw = self.bundle.predict_head(head, x_vec)
        buf = self.cal[head]
        pct = buf.percentile(raw)
        if record:
            buf.record_day_pred(raw)
        return pct

    def step(
        self,
        bar: M1Bar,
        cross: CrossAssetSnapshot,
        *,
        allow_signals: bool = True,
    ) -> list[DetectedSignal]:
        """Consume ONE closed M1 bar and emit any triggered GOLD APEX v5.06 signals."""
        self._current_bar_spread_pts = float(bar.spread_pts)
        clk, rolled, m5_end, m15_end, h1_end = self.state.update(bar)
        if rolled:
            for buf in self.cal.values():
                buf.roll_day()
            self._reset_day_flags()

        if len(self.state.m1_hist) < 2:
            return []

        st = self.state
        c = bar.close
        pc = st.m1_hist[-2].close
        h = bar.high
        low = bar.low
        sp_usd = max(bar.spread_pts * 0.01, 0.10)
        part_tp1_mult = V506_LIVE_DEFAULTS["partial_tp1_mult"]

        # Check NY flatten cutoff (no new signals after flatten)
        flat_mins = (16 * 60 + 45 - 18 * 60) % 1440
        if clk.py_dow == 4:
            flat_mins = min(flat_mins, (14 * 60 - 18 * 60) % 1440)
        if clk.is_early_close_holiday:
            flat_mins = min(flat_mins, (12 * 60 + 30 - 18 * 60) % 1440)
        can_trade = allow_signals and (clk.ny_mins < flat_mins) and st.daily_valid and st.datr > 0.0

        signals: list[DetectedSignal] = []

        # --- Stateful P14 H1 Keltner tracker (always updated on h1_end!) ---
        if h1_end:
            if st.h1_cnt >= 24 and st.h1_atr24 > 1e-9 and st.h4_cnt >= 4:
                a = st.h1_atr24
                e1 = st.h1_ema20
                e4 = st.h4_ema20
                e4p = st.h4_ring[0]
                cur_st = 1 if c > e1 + 1.25 * a else (-1 if c < e1 - 1.25 * a else 0)
                prev_st = self.kelt_prev_st
                self.kelt_prev_st = cur_st
                if can_trade and 30 <= clk.ny_mins < 20 * 60 + 30:
                    sd14 = 0
                    fid14 = 0
                    gi = cross.gold_int_r1d if math.isfinite(cross.gold_int_r1d) else 0.0
                    if cur_st == 1 and prev_st <= 0 and c > e4 and e4 > e4p:
                        sd14 = 1
                        fid14 = 1 if gi > 0.0 else 0
                    elif cur_st == -1 and prev_st >= 0 and c < e4 and e4 < e4p:
                        sd14 = -1
                        fid14 = 1 if gi < 0.0 else 0
                    if sd14 != 0:
                        sld = _apply_hard_stop_floor(1.50 * a, st.datr, a, sp_usd, 0.35, 1.50)
                        vec = st.build_44f_vector(
                            fam_id=fid14, side=sd14, clk=clk, sl_dist=sld, cross=cross
                        )
                        p3 = self._score_single("V14_3", vec)
                        if p3 >= 0.65 and st.pass_chop(clk.ny_mins):
                            shap = explain_tree_shap(
                                pillar_id="P14_H1Keltner_AI",
                                x_row=vec,
                                percentile_score=p3,
                                threshold=0.65,
                                bundle=self.bundle,
                            )
                            sig = self._build_signal(
                                pillar_id="P14_H1Keltner_AI",
                                side=sd14,
                                clk=clk,
                                entry_px=c,
                                sl_dist=sld,
                                tp_dist=0.0,
                                partial_tp1_dist=0.0,
                                pct_score=p3,
                                threshold=0.65,
                                conv_mult=calc_conviction_mult(p3, 0.65),
                                shap=shap,
                                cross=cross,
                            )
                            if sig:
                                signals.append(sig)
            else:
                self.kelt_prev_st = 0

        if not can_trade or st.h1_cnt < 24 or st.h1_atr24 <= 1e-9:
            return signals

        a = st.h1_atr24
        ad1 = st.ny_d1_atr if st.ny_d1_atr > 1e-9 else st.datr

        # --- P03_Round50_AI (22f Binary) ---
        for lv in list(self.r50_levels.keys()):
            if not self.r50_levels[lv] and abs(c - lv) >= 1.0 * a:
                self.r50_levels[lv] = True
        if 30 <= clk.ny_mins < 21 * 60:
            lu = math.floor(pc / 50.0) * 50.0 + 50.0
            ld = math.ceil(pc / 50.0) * 50.0 - 50.0
            up = h >= lu
            dn = (low <= ld) and not up
            if up or dn:
                lvl = lu if up else ld
                sd = 1 if up else -1
                fire = (lvl not in self.r50_levels) or self.r50_levels[lvl]
                if fire:
                    self.r50_levels[lvl] = False
                    sld = _apply_hard_stop_floor(1.25 * a, ad1, a, sp_usd, 0.35, 1.25)
                    rem_room = (
                        max(st.ny_med20_rng - (st.ny_d_h - st.ny_d_l), 0.0)
                        if st.ny_med20_rng > 0.0
                        else 0.0
                    )
                    r50_u = math.ceil(c / 50.0) * 50.0
                    r50_d = math.floor(c / 50.0) * 50.0
                    vw = st.vwap
                    cands = [
                        (st.ny_d_h - c) if sd > 0 else (c - st.ny_d_l),
                        ((st.pdh - c) if sd > 0 else (c - st.pdl)) if st.has_pd else -1.0,
                        (r50_u - c) if sd > 0 else (c - r50_d),
                        (r50_u + 50.0 - c) if sd > 0 else (c - (r50_d - 50.0)),
                        (vw - c) if sd > 0 else (c - vw),
                    ]
                    valid_c = [x for x in cands if x >= sld]
                    d_min = min(valid_c) if valid_c else sld * 3.0
                    tp1_d = max(sld, min(d_min, max(rem_room, sld)))
                    vec22 = st.build_22f_vector(
                        side=sd,
                        clk=clk,
                        sl_dist=sld,
                        rem_room=rem_room,
                        tp1_dist=tp1_d,
                        cross=cross,
                    )
                    pct5 = self._score_single("P5", vec22)
                    thr5 = 0.45 if self.smart_relax else 0.60
                    if pct5 >= thr5:
                        cm = calc_conviction_mult(pct5, 0.60) if pct5 >= 0.60 else 0.60
                        p_part = 0.0 if self.p03_eod_runner else max(tp1_d, sld * part_tp1_mult)
                        shap = explain_tree_shap(
                            pillar_id="P03_Round50_AI",
                            x_row=vec22,
                            percentile_score=pct5,
                            threshold=thr5,
                            bundle=self.bundle,
                        )
                        sig = self._build_signal(
                            pillar_id="P03_Round50_AI",
                            side=sd,
                            clk=clk,
                            entry_px=c,
                            sl_dist=sld,
                            tp_dist=0.0,
                            partial_tp1_dist=p_part,
                            pct_score=pct5,
                            threshold=thr5,
                            conv_mult=cm,
                            shap=shap,
                            cross=cross,
                        )
                        if sig:
                            signals.append(sig)

        # --- P05_StructLvl (PD/PW/Asia/H4 Dual-Head 36f) ---
        if 30 <= clk.ny_mins < 21 * 60 + 30:
            lvl_pairs = [
                (st.pdh, st.pdl, st.has_pd),
                (st.pwh, st.pwl, st.has_pw),
                (st.ash, st.asl, st.as_has and clk.ny_mins >= 480),
                (st.prev_b4_h, st.prev_b4_l, st.has_prev_b4),
            ]
            for g, (lhi, llo, ok) in enumerate(lvl_pairs):
                if not ok:
                    continue
                fsd = 0
                if not self.p7_used[g * 2] and pc <= lhi < c:
                    self.p7_used[g * 2] = True
                    fsd = 1
                elif not self.p7_used[g * 2 + 1] and pc >= llo > c:
                    self.p7_used[g * 2 + 1] = True
                    fsd = -1
                if fsd == 0:
                    continue
                sld = _apply_hard_stop_floor(1.50 * a, st.datr, a, sp_usd, 0.35, 1.50)
                vec = st.build_36f_vector(fam_id=g, side=fsd, clk=clk, sl_dist=sld, cross=cross)
                pc_ = self._score_single("P7C", vec)
                pr_ = self._score_single("P7R", vec)
                pd_ = 0.5 * pc_ + 0.5 * pr_
                if pd_ >= 0.80:
                    shap = explain_tree_shap(
                        pillar_id="P05_StructLvl",
                        x_row=vec,
                        percentile_score=pd_,
                        threshold=0.80,
                        bundle=self.bundle,
                    )
                    sig = self._build_signal(
                        pillar_id="P05_StructLvl",
                        side=fsd,
                        clk=clk,
                        entry_px=c,
                        sl_dist=sld,
                        tp_dist=sld * 2.0 if self.use_opt_exits else 0.0,
                        partial_tp1_dist=0.0,
                        pct_score=pd_,
                        threshold=0.80,
                        conv_mult=calc_conviction_mult(pd_, 0.80),
                        shap=shap,
                        cross=cross,
                    )
                    if sig:
                        signals.append(sig)

        # --- P06_Ext10d_Trail (Pure Rule) ---
        if st.has_d10 and 30 <= clk.ny_mins < 21 * 60:
            sd6 = 0
            if not self.p9_u_done and pc < st.d10_h < c:
                self.p9_u_done = True
                sd6 = 1
            elif not self.p9_d_done and pc > st.d10_l > c:
                self.p9_d_done = True
                sd6 = -1
            if sd6 != 0:
                sld = _apply_hard_stop_floor(1.50 * a, st.datr, a, sp_usd, 0.40, 1.50)
                lvl10 = st.d10_h if sd6 > 0 else st.d10_l
                shap = explain_rule_evidence(
                    pillar_id="P06_Ext10d_Trail",
                    checks=[
                        {
                            "key": "d10_break",
                            "passed": True,
                            "value": round(lvl10, 2),
                            "weight": 0.65,
                            "label_en": f"10-day extreme broken at {lvl10:.2f}",
                            "label_ar": f"اختراق قمة/قاع 10 أيام عند {lvl10:.2f}",
                        },
                        {
                            "key": "ny_window",
                            "passed": True,
                            "value": clk.ny_mins,
                            "weight": 0.35,
                            "label_en": "Active NY session window",
                            "label_ar": "ضمن نافذة جلسة نيويورك النشطة",
                        },
                    ],
                )
                sig = self._build_signal(
                    pillar_id="P06_Ext10d_Trail",
                    side=sd6,
                    clk=clk,
                    entry_px=c,
                    sl_dist=sld,
                    tp_dist=0.0,
                    partial_tp1_dist=sld * part_tp1_mult,
                    pct_score=None,
                    threshold=0.0,
                    conv_mult=1.0,
                    shap=shap,
                    cross=cross,
                    score_kind="rule",
                )
                if sig:
                    signals.append(sig)

        # --- P07_AsiaSGE_AI (36f Huber Reg + VG28) ---
        if 181 <= clk.ny_mins <= 450:
            sd7, fid7 = 0, -1
            xr15, xr60 = cross.xag15, cross.xag60
            if st.sge_has and (st.sge_hi - st.sge_lo) >= 0.20 * a:
                if (
                    not self.sge_u_done
                    and c > st.sge_hi
                    and (
                        (math.isfinite(xr15) and xr15 > 0.08)
                        or (math.isfinite(xr60) and xr60 > 0.14)
                    )
                ):
                    self.sge_u_done = True
                    sd7, fid7 = 1, 0
                elif (
                    not self.sge_d_done
                    and c < st.sge_lo
                    and (
                        (math.isfinite(xr15) and xr15 < -0.08)
                        or (math.isfinite(xr60) and xr60 < -0.14)
                    )
                ):
                    self.sge_d_done = True
                    sd7, fid7 = -1, 0
            if sd7 == 0 and m5_end and st.ny_vw_v > 0.0 and len(st.m1_hist) >= 5:
                vw = st.vwap
                mv = (c - st.ny_d_o) / a
                last5 = list(st.m1_hist)[-5:]
                o5 = last5[0].open
                l5 = min(b.low for b in last5)
                h5 = max(b.high for b in last5)
                if (
                    mv >= 0.40
                    and l5 <= vw + 0.30 * a
                    and c > vw
                    and c > o5
                    and math.isfinite(xr60)
                    and xr60 > 0.10
                ):
                    sd7, fid7 = 1, 1
                elif (
                    mv <= -0.40
                    and h5 >= vw - 0.30 * a
                    and c < vw
                    and c < o5
                    and math.isfinite(xr60)
                    and xr60 < -0.10
                ):
                    sd7, fid7 = -1, 1
            if sd7 != 0 and self._check_dedup(f"p07_{sd7}", clk.utc_s, 2700):
                sld = _apply_hard_stop_floor(1.25 * a, st.datr, a, sp_usd, 0.35, 1.25)
                vec = st.build_36f_vector(fam_id=fid7, side=sd7, clk=clk, sl_dist=sld, cross=cross)
                pr7 = self._score_single("P11", vec)
                thr7 = 0.55 if self.smart_relax else 0.70
                if pr7 >= thr7 and st.pass_vg28(c):
                    cm = calc_conviction_mult(pr7, 0.70) if pr7 >= 0.70 else 0.60
                    shap = explain_tree_shap(
                        pillar_id="P07_AsiaSGE_AI",
                        x_row=vec,
                        percentile_score=pr7,
                        threshold=thr7,
                        bundle=self.bundle,
                    )
                    sig = self._build_signal(
                        pillar_id="P07_AsiaSGE_AI",
                        side=sd7,
                        clk=clk,
                        entry_px=c,
                        sl_dist=sld,
                        tp_dist=sld * 1.60,
                        partial_tp1_dist=0.0,
                        pct_score=pr7,
                        threshold=thr7,
                        conv_mult=cm,
                        shap=shap,
                        cross=cross,
                    )
                    if sig:
                        signals.append(sig)

        # --- P08_DipH4_AI (4-Sub DIP8 H4 + Dual-Head 36f) ---
        if 30 <= clk.ny_mins < 21 * 60 and len(st.h4_50ring) >= 4:
            tr4 = (
                1 if st.h4_ema50 > st.h4_50ring[0] else (-1 if st.h4_ema50 < st.h4_50ring[0] else 0)
            )
            if tr4 != 0:
                vw = st.vwap
                fsd8, ffid8 = 0, -1
                vd = (c - vw) / a
                if tr4 > 0 and vd <= -1.0 and self._check_dedup("p08_s0_1", clk.utc_s, 3600):
                    fsd8, ffid8 = 1, 0
                elif tr4 < 0 and vd >= 1.0 and self._check_dedup("p08_s0_-1", clk.utc_s, 3600):
                    fsd8, ffid8 = -1, 0
                if fsd8 == 0 and m5_end and st.m5_rc >= 14:
                    if (
                        tr4 > 0
                        and st.m5_rsi14 < 25.0
                        and self._check_dedup("p08_s1_1", clk.utc_s, 3600)
                    ):
                        fsd8, ffid8 = 1, 1
                    elif (
                        tr4 < 0
                        and st.m5_rsi14 > 75.0
                        and self._check_dedup("p08_s1_-1", clk.utc_s, 3600)
                    ):
                        fsd8, ffid8 = -1, 1
                if fsd8 == 0 and m15_end and st.m15_r2_init:
                    if (
                        tr4 > 0
                        and st.m15_rsi2 < 10.0
                        and self._check_dedup("p08_s2_1", clk.utc_s, 3600)
                    ):
                        fsd8, ffid8 = 1, 2
                    elif (
                        tr4 < 0
                        and st.m15_rsi2 > 90.0
                        and self._check_dedup("p08_s2_-1", clk.utc_s, 3600)
                    ):
                        fsd8, ffid8 = -1, 2
                if fsd8 == 0 and len(st.m1_hist) >= 121:
                    prev120 = list(st.m1_hist)[-121:-1]
                    pl120 = min(b.low for b in prev120)
                    ph120 = max(b.high for b in prev120)
                    if (
                        tr4 > 0
                        and low < pl120 < c
                        and self._check_dedup("p08_s3_1", clk.utc_s, 3600)
                    ):
                        fsd8, ffid8 = 1, 3
                    elif (
                        tr4 < 0
                        and h > ph120 > c
                        and self._check_dedup("p08_s3_-1", clk.utc_s, 3600)
                    ):
                        fsd8, ffid8 = -1, 3
                if fsd8 != 0 and self._check_dedup(f"p08_all_{fsd8}", clk.utc_s, 1800):
                    sld = _apply_hard_stop_floor(1.25 * a, st.datr, a, sp_usd, 0.35, 1.25)
                    vec = st.build_36f_vector(
                        fam_id=ffid8, side=fsd8, clk=clk, sl_dist=sld, cross=cross
                    )
                    pc_ = self._score_single("P12C", vec)
                    pr_ = self._score_single("P12R", vec)
                    pd_ = 0.5 * pc_ + 0.5 * pr_
                    if pd_ >= 0.80:
                        shap = explain_tree_shap(
                            pillar_id="P08_DipH4_AI",
                            x_row=vec,
                            percentile_score=pd_,
                            threshold=0.80,
                            bundle=self.bundle,
                        )
                        sig = self._build_signal(
                            pillar_id="P08_DipH4_AI",
                            side=fsd8,
                            clk=clk,
                            entry_px=c,
                            sl_dist=sld,
                            tp_dist=sld * 2.0 if self.use_opt_exits else 0.0,
                            partial_tp1_dist=0.0,
                            pct_score=pd_,
                            threshold=0.80,
                            conv_mult=calc_conviction_mult(pd_, 0.80),
                            shap=shap,
                            cross=cross,
                        )
                        if sig:
                            signals.append(sig)

        # --- P09_Swarm_AI (12-Signal Swarm Consensus + 36f Bin + VG28) ---
        if 60 <= clk.ny_mins < 21 * 60 and st.m15_init:
            vw = st.vwap
            tr4s = 0
            if len(st.h4_ring) >= 4:
                if c > st.h4_ema20 and st.h4_ema20 > st.h4_ring[0]:
                    tr4s = 1
                elif c < st.h4_ema20 and st.h4_ema20 < st.h4_ring[0]:
                    tr4s = -1
            sc = tr4s
            sc += 1 if st.m15_e20 > st.m15_e50 else (-1 if st.m15_e20 < st.m15_e50 else 0)
            sc += 1 if c > st.h1_ema20 else (-1 if c < st.h1_ema20 else 0)
            sc += 1 if c > st.h1_ema50 else (-1 if c < st.h1_ema50 else 0)
            sc += 1 if c > vw else (-1 if c < vw else 0)
            m15_d = (c - st.lag_close(15)) / a
            sc += 1 if m15_d > 0.25 else (-1 if m15_d < -0.25 else 0)
            m60_d = (c - st.lag_close(60)) / a
            sc += 1 if m60_d > 0.45 else (-1 if m60_d < -0.45 else 0)
            sc += 1 if st.m15_mh > 0.0 else (-1 if st.m15_mh < 0.0 else 0)
            if math.isfinite(cross.xag15):
                sc += 1 if cross.xag15 > 0.12 else (-1 if cross.xag15 < -0.12 else 0)
            if math.isfinite(cross.xag60):
                sc += 1 if cross.xag60 > 0.20 else (-1 if cross.xag60 < -0.20 else 0)
            if math.isfinite(cross.usd6_15):
                sc += 1 if cross.usd6_15 < -0.08 else (-1 if cross.usd6_15 > 0.08 else 0)
            if math.isfinite(cross.gold_int_r1d):
                sc += 1 if cross.gold_int_r1d > 0.25 else (-1 if cross.gold_int_r1d < -0.25 else 0)
            sd9 = 0
            if sc >= 9 and self.swarm_prev_score < 9:
                sd9 = 1
            elif sc <= -9 and self.swarm_prev_score > -9:
                sd9 = -1
            self.swarm_prev_score = sc
            if sd9 != 0 and self._check_dedup(f"p09_{sd9}", clk.utc_s, 1800):
                sld = _apply_hard_stop_floor(1.25 * a, st.datr, a, sp_usd, 0.35, 1.25)
                vec = st.build_36f_vector(fam_id=0, side=sd9, clk=clk, sl_dist=sld, cross=cross)
                p9 = self._score_single("P13", vec)
                if p9 >= 0.80 and st.pass_vg28(c):
                    shap = explain_tree_shap(
                        pillar_id="P09_Swarm_AI",
                        x_row=vec,
                        percentile_score=p9,
                        threshold=0.80,
                        bundle=self.bundle,
                    )
                    sig = self._build_signal(
                        pillar_id="P09_Swarm_AI",
                        side=sd9,
                        clk=clk,
                        entry_px=c,
                        sl_dist=sld,
                        tp_dist=sld * 2.0 if self.use_opt_exits else 0.0,
                        partial_tp1_dist=0.0,
                        pct_score=p9,
                        threshold=0.80,
                        conv_mult=calc_conviction_mult(p9, 0.80),
                        shap=shap,
                        cross=cross,
                    )
                    if sig:
                        signals.append(sig)
        else:
            self.swarm_prev_score = 0

        # --- P10_Round100_AI ($100 Strike + CHOP + 36f 3-Head CONS) ---
        for lv in list(self.r100_levels.keys()):
            if not self.r100_levels[lv] and abs(c - lv) >= 1.5 * a:
                self.r100_levels[lv] = True
        if 30 <= clk.ny_mins < 21 * 60:
            lu100 = math.floor(pc / 100.0) * 100.0 + 100.0
            ld100 = math.ceil(pc / 100.0) * 100.0 - 100.0
            up100 = pc < lu100 <= c
            dn100 = (pc > ld100 >= c) and not up100
            if up100 or dn100:
                lvl100 = lu100 if up100 else ld100
                sd10 = 1 if up100 else -1
                fire10 = (lvl100 not in self.r100_levels) or self.r100_levels[lvl100]
                if fire10:
                    self.r100_levels[lvl100] = False
                    if self._check_dedup(f"p10_{sd10}", clk.utc_s, 1800):
                        fid10 = (
                            1 if (abs(lvl100 % 250.0) < 1e-3 or abs(lvl100 % 500.0) < 1e-3) else 0
                        )
                        sld = _apply_hard_stop_floor(1.25 * a, st.datr, a, sp_usd, 0.35, 1.25)
                        vec = st.build_36f_vector(
                            fam_id=fid10, side=sd10, clk=clk, sl_dist=sld, cross=cross
                        )
                        p2 = self._score_single("V10_2", vec)
                        p3 = self._score_single("V10_3", vec)
                        pr = self._score_single("V10_R", vec)
                        cs = compute_consensus_score(p2, p3, pr)
                        if cs >= 0.60 and st.pass_chop(clk.ny_mins):
                            shap = explain_tree_shap(
                                pillar_id="P10_Round100_AI",
                                x_row=vec,
                                percentile_score=cs,
                                threshold=0.60,
                                bundle=self.bundle,
                            )
                            sig = self._build_signal(
                                pillar_id="P10_Round100_AI",
                                side=sd10,
                                clk=clk,
                                entry_px=c,
                                sl_dist=sld,
                                tp_dist=sld * 2.0,
                                partial_tp1_dist=0.0,
                                pct_score=cs,
                                threshold=0.60,
                                conv_mult=calc_conviction_mult(cs, 0.60),
                                shap=shap,
                                cross=cross,
                            )
                            if sig:
                                signals.append(sig)

        # --- P11_NarrowAsia_AI (44f BIN + VG28 + Partial) ---
        if 480 <= clk.ny_mins < 900 and st.as_has and st.ny_med20_rng > 1e-9:
            ar = (st.ash - st.asl) / st.ny_med20_rng
            if 0.03 < ar <= 0.48:
                sd11 = 0
                if not self.v11_u_done and pc <= st.ash + 0.08 * a < c:
                    self.v11_u_done = True
                    sd11 = 1
                elif not self.v11_d_done and pc >= st.asl - 0.08 * a > c:
                    self.v11_d_done = True
                    sd11 = -1
                if sd11 != 0:
                    sld = _apply_hard_stop_floor(1.25 * a, st.datr, a, sp_usd, 0.35, 1.25)
                    vec = st.build_44f_vector(
                        fam_id=0, side=sd11, clk=clk, sl_dist=sld, cross=cross
                    )
                    p11 = self._score_single("V11_3", vec)
                    if p11 >= 0.75 and st.pass_vg28(c):
                        shap = explain_tree_shap(
                            pillar_id="P11_NarrowAsia_AI",
                            x_row=vec,
                            percentile_score=p11,
                            threshold=0.75,
                            bundle=self.bundle,
                        )
                        sig = self._build_signal(
                            pillar_id="P11_NarrowAsia_AI",
                            side=sd11,
                            clk=clk,
                            entry_px=c,
                            sl_dist=sld,
                            tp_dist=0.0,
                            partial_tp1_dist=(sld * part_tp1_mult) if self.use_opt_exits else 0.0,
                            pct_score=p11,
                            threshold=0.75,
                            conv_mult=calc_conviction_mult(p11, 0.75),
                            shap=shap,
                            cross=cross,
                        )
                        if sig:
                            signals.append(sig)

        # --- P12_VolSpike_AI (M15 Box + Down/Up Vol + 44f Dual + VG28 + CHOP) ---
        if (
            m15_end
            and 60 <= clk.ny_mins < 20 * 60 + 30
            and st.m15_cnt >= 20
            and len(st.h4_ring) >= 4
        ):
            if st.tickvol_rel60() >= 1.15:
                cm15 = st.m15_cc
                e4 = st.h4_ema20
                e4p = st.h4_ring[0]
                sd12, fid12 = 0, 0
                if st.down_up_vol >= 1.25 and cm15 < st.m15_prev_box_lo and cm15 < e4 and e4 < e4p:
                    sd12, fid12 = -1, 0
                elif (
                    st.down_up_vol <= 0.80 and cm15 > st.m15_prev_box_hi and cm15 > e4 and e4 > e4p
                ):
                    sd12, fid12 = 1, 1
                if sd12 != 0 and self._check_dedup(f"p12_{sd12}", clk.utc_s, 2700):
                    sld = _apply_hard_stop_floor(1.25 * a, st.datr, a, sp_usd, 0.35, 1.25)
                    vec = st.build_44f_vector(
                        fam_id=fid12, side=sd12, clk=clk, sl_dist=sld, cross=cross
                    )
                    p3 = self._score_single("V12_3", vec)
                    pr = self._score_single("V12_R", vec)
                    pd12 = 0.5 * p3 + 0.5 * pr
                    if pd12 >= 0.75 and st.pass_vg28(c) and st.pass_chop(clk.ny_mins):
                        shap = explain_tree_shap(
                            pillar_id="P12_VolSpike_AI",
                            x_row=vec,
                            percentile_score=pd12,
                            threshold=0.75,
                            bundle=self.bundle,
                        )
                        sig = self._build_signal(
                            pillar_id="P12_VolSpike_AI",
                            side=sd12,
                            clk=clk,
                            entry_px=c,
                            sl_dist=sld,
                            tp_dist=sld * 1.60,
                            partial_tp1_dist=0.0,
                            pct_score=pd12,
                            threshold=0.75,
                            conv_mult=calc_conviction_mult(pd12, 0.75),
                            shap=shap,
                            cross=cross,
                        )
                        if sig:
                            signals.append(sig)

        # --- P15_VWAPRec_AI (M5 VWAP Reclaim + 44f 3-Head CONS + VG28) ---
        if m5_end and 120 <= clk.ny_mins < 20 * 60 and len(st.h4_ring) >= 4 and st.ny_vw_v > 0.0:
            o5, h5, l5, c5 = st.m5_co, st.m5_ch, st.m5_cl, st.m5_cc
            if (h5 - l5) >= 0.12 * a:
                vw = st.vwap
                e1 = st.h1_ema50
                e4 = st.h4_ema20
                e4p = st.h4_ring[0]
                sd15, fid15 = 0, 0
                if (
                    c5 > e1
                    and c5 > e4
                    and e4 > e4p
                    and l5 <= vw + 0.12 * a
                    and c5 >= vw + 0.06 * a
                    and c5 > o5
                    and (c5 - o5) >= 0.35 * (h5 - l5)
                ):
                    sd15, fid15 = 1, (1 if l5 < vw else 0)
                elif (
                    c5 < e1
                    and c5 < e4
                    and e4 < e4p
                    and h5 >= vw - 0.12 * a
                    and c5 <= vw - 0.06 * a
                    and c5 < o5
                    and (o5 - c5) >= 0.35 * (h5 - l5)
                ):
                    sd15, fid15 = -1, (1 if h5 > vw else 0)
                if sd15 != 0 and self._check_dedup(f"p15_{sd15}", clk.utc_s, 2700):
                    sld = _apply_hard_stop_floor(1.25 * a, st.datr, a, sp_usd, 0.35, 1.25)
                    vec = st.build_44f_vector(
                        fam_id=fid15, side=sd15, clk=clk, sl_dist=sld, cross=cross
                    )
                    p2 = self._score_single("V15_2", vec)
                    p3 = self._score_single("V15_3", vec)
                    pr = self._score_single("V15_R", vec)
                    cs = compute_consensus_score(p2, p3, pr)
                    if cs >= 0.70 and st.pass_vg28(c):
                        shap = explain_tree_shap(
                            pillar_id="P15_VWAPRec_AI",
                            x_row=vec,
                            percentile_score=cs,
                            threshold=0.70,
                            bundle=self.bundle,
                        )
                        sig = self._build_signal(
                            pillar_id="P15_VWAPRec_AI",
                            side=sd15,
                            clk=clk,
                            entry_px=c,
                            sl_dist=sld,
                            tp_dist=0.0,
                            partial_tp1_dist=(sld * part_tp1_mult) if self.use_opt_exits else 0.0,
                            pct_score=cs,
                            threshold=0.70,
                            conv_mult=calc_conviction_mult(cs, 0.70),
                            shap=shap,
                            cross=cross,
                        )
                        if sig:
                            signals.append(sig)

        # --- P16_Turtle5d_AI (44f REG + CHOP) & P17_Turtle20d (Pure Rule + CHOP) ---
        if 30 <= clk.ny_mins < 21 * 60:
            if st.has_d5:
                sd16 = 0
                if not self.v16_u_done and pc < st.d5_h < c:
                    self.v16_u_done = True
                    sd16 = 1
                elif not self.v16_d_done and pc > st.d5_l > c:
                    self.v16_d_done = True
                    sd16 = -1
                if sd16 != 0:
                    sld = _apply_hard_stop_floor(1.50 * a, st.datr, a, sp_usd, 0.35, 1.50)
                    vec = st.build_44f_vector(
                        fam_id=0, side=sd16, clk=clk, sl_dist=sld, cross=cross
                    )
                    pr16 = self._score_single("V16_R", vec)
                    if pr16 >= 0.65 and st.pass_chop(clk.ny_mins):
                        shap = explain_tree_shap(
                            pillar_id="P16_Turtle5d_AI",
                            x_row=vec,
                            percentile_score=pr16,
                            threshold=0.65,
                            bundle=self.bundle,
                        )
                        sig = self._build_signal(
                            pillar_id="P16_Turtle5d_AI",
                            side=sd16,
                            clk=clk,
                            entry_px=c,
                            sl_dist=sld,
                            tp_dist=0.0,
                            partial_tp1_dist=sld * part_tp1_mult,
                            pct_score=pr16,
                            threshold=0.65,
                            conv_mult=calc_conviction_mult(pr16, 0.65),
                            shap=shap,
                            cross=cross,
                        )
                        if sig:
                            signals.append(sig)

            if st.has_d20 and st.pass_chop(clk.ny_mins):
                sd17 = 0
                if not self.v17_u_done and pc < st.d20_h < c:
                    self.v17_u_done = True
                    sd17 = 1
                elif not self.v17_d_done and pc > st.d20_l > c:
                    self.v17_d_done = True
                    sd17 = -1
                if sd17 != 0:
                    sld = _apply_hard_stop_floor(1.50 * a, st.datr, a, sp_usd, 0.35, 1.50)
                    lvl20 = st.d20_h if sd17 > 0 else st.d20_l
                    shap = explain_rule_evidence(
                        pillar_id="P17_Turtle20d",
                        checks=[
                            {
                                "key": "d20_break",
                                "passed": True,
                                "value": round(lvl20, 2),
                                "weight": 0.65,
                                "label_en": f"20-day Sovereign Turtle breakout at {lvl20:.2f}",
                                "label_ar": f"اختراق قناة السلحفاة 20 يوماً عند {lvl20:.2f}",
                            },
                            {
                                "key": "morn_chop",
                                "passed": True,
                                "value": round(st.morn_eff, 3)
                                if math.isfinite(st.morn_eff)
                                else 1.0,
                                "weight": 0.35,
                                "label_en": "Morning chop efficiency gate passed (>= 0.25)",
                                "label_ar": "اجتياز فلتر كفاءة الحركة الصباحية (>= 0.25)",
                            },
                        ],
                    )
                    sig = self._build_signal(
                        pillar_id="P17_Turtle20d",
                        side=sd17,
                        clk=clk,
                        entry_px=c,
                        sl_dist=sld,
                        tp_dist=0.0,
                        partial_tp1_dist=sld * part_tp1_mult,
                        pct_score=None,
                        threshold=0.0,
                        conv_mult=1.0,
                        shap=shap,
                        cross=cross,
                        score_kind="rule",
                    )
                    if sig:
                        signals.append(sig)

        # --- P19_H1Squeeze (Pure Rule H1 Squeeze Release) ---
        if (
            h1_end
            and 60 <= clk.ny_mins < 20 * 60 + 30
            and st.h1_cnt >= 21
            and st.h1_prev_box_hi > st.h1_prev_box_lo
        ):
            bhi, blo = st.h1_prev_box_hi, st.h1_prev_box_lo
            bw = bhi - blo
            is_sqz = st.h1_prev_sqz >= 2
            is_tight = 0.30 * a < bw <= 2.40 * a
            o1, h1p, l1p, c1p = st.h1_co, st.h1_ch, st.h1_cl, st.h1_cc
            rng1 = h1p - l1p
            if (is_sqz or is_tight) and rng1 >= 0.35 * a and abs(c1p - o1) >= 0.45 * rng1:
                sd19 = 1 if (c1p > bhi and c1p > o1) else (-1 if (c1p < blo and c1p < o1) else 0)
                if sd19 != 0 and self._check_dedup(f"p19_{sd19}", clk.utc_s, 7200):
                    if st.pass_vg28(c1p) and st.pass_chop(clk.ny_mins):
                        sld = _apply_hard_stop_floor(1.50 * a, st.datr, a, sp_usd, 0.35, 1.50)
                        shap = explain_rule_evidence(
                            pillar_id="P19_H1Squeeze",
                            checks=[
                                {
                                    "key": "h1_squeeze",
                                    "passed": True,
                                    "value": st.h1_prev_sqz,
                                    "weight": 0.50,
                                    "label_en": (
                                        f"H1 BB/KC squeeze release "
                                        f"(bars={st.h1_prev_sqz}, box={bw:.2f})"
                                    ),
                                    "label_ar": (
                                        f"انفجار انضغاط الساعة ({st.h1_prev_sqz} شمعة، "
                                        f"عرض الصندوق {bw:.2f})"
                                    ),
                                },
                                {
                                    "key": "vg28_chop",
                                    "passed": True,
                                    "value": round(st.datr, 2),
                                    "weight": 0.50,
                                    "label_en": f"VG28 & Chop active (DATR=${st.datr:.2f})",
                                    "label_ar": f"بوابات التقلب والاتجاه نشطة (DATR={st.datr:.2f})",
                                },
                            ],
                        )
                        sig = self._build_signal(
                            pillar_id="P19_H1Squeeze",
                            side=sd19,
                            clk=clk,
                            entry_px=c,
                            sl_dist=sld,
                            tp_dist=0.0,
                            partial_tp1_dist=0.0,
                            pct_score=None,
                            threshold=0.0,
                            conv_mult=1.0,
                            shap=shap,
                            cross=cross,
                            score_kind="rule",
                        )
                        if sig:
                            signals.append(sig)

        # --- P01_GlobalMacro (CA1 Intrinsic Demand at EU Open: ~09:00-09:15 Server / 07:00 UTC) ---
        utc_mod = (clk.utc_s // 60) % 1440
        if not self.ca1_fired_today and math.isfinite(cross.iscore) and 360 <= utc_mod <= 435:
            sd1 = 1 if cross.iscore >= 0.50 else (-1 if cross.iscore <= -0.50 else 0)
            if sd1 != 0:
                self.ca1_fired_today = True
                sld = _apply_hard_stop_floor(0.60 * st.datr, st.datr, a, sp_usd, 0.60, 1.0)
                shap = explain_rule_evidence(
                    pillar_id="P01_GlobalMacro",
                    checks=[
                        {
                            "key": "iscore",
                            "passed": True,
                            "value": round(cross.iscore, 3),
                            "weight": 0.70,
                            "label_en": (
                                f"Ex-USD Intrinsic Gold Score = {cross.iscore:+.2f} (|>=0.50|)"
                            ),
                            "label_ar": f"مؤشر الطلب الجوهري خارج الدولار = {cross.iscore:+.2f}",
                        },
                        {
                            "key": "gold_int_1d",
                            "passed": True,
                            "value": round(cross.gold_int_r1d, 3),
                            "weight": 0.30,
                            "label_en": f"1d intrinsic return = {cross.gold_int_r1d:+.2f} sigma",
                            "label_ar": f"العائد الجوهري لليوم = {cross.gold_int_r1d:+.2f}",
                        },
                    ],
                )
                sig = self._build_signal(
                    pillar_id="P01_GlobalMacro",
                    side=sd1,
                    clk=clk,
                    entry_px=c,
                    sl_dist=sld,
                    tp_dist=sld * 1.60,
                    partial_tp1_dist=0.0,
                    pct_score=None,
                    threshold=0.50,
                    conv_mult=1.0,
                    shap=shap,
                    cross=cross,
                    score_kind="rule",
                )
                if sig:
                    signals.append(sig)

        # --- P04_MACD_MetaAI (M15 MACD + VG/Macro + 36f Huber Reg) ---
        if (
            m15_end
            and 30 <= clk.ny_mins < 21 * 60
            and st.m15_rc >= 14
            and len(st.h4_ring) >= 4
            and ((st.datr / c) * 10000.0) >= 100.0
            and math.isfinite(cross.gold_int_r1d)
        ):
            vw = st.vwap
            e4 = st.h4_ema20
            e4p = st.h4_ring[0]
            tr4m = 1 if (c > e4 and e4 > e4p) else (-1 if (c < e4 and e4 < e4p) else 0)
            sd4 = 0
            if (
                st.m15_e20 > st.m15_e50
                and st.m15_mhp <= 0.0 < st.m15_mh
                and 45.0 < st.m15_rsi < 65.0
                and c > vw
                and tr4m > 0
                and cross.gold_int_r1d >= 0.0
            ):
                sd4 = 1
            elif (
                st.m15_e20 < st.m15_e50
                and st.m15_mhp >= 0.0 > st.m15_mh
                and 35.0 < st.m15_rsi < 55.0
                and c < vw
                and tr4m < 0
                and cross.gold_int_r1d <= 0.0
            ):
                sd4 = -1
            if sd4 != 0:
                sld = _apply_hard_stop_floor(1.50 * a, st.datr, a, sp_usd, 0.40, 1.50)
                vec = st.build_36f_vector(fam_id=0, side=sd4, clk=clk, sl_dist=sld, cross=cross)
                pr4 = self._score_single("P6", vec)
                if pr4 >= 0.30:
                    shap = explain_tree_shap(
                        pillar_id="P04_MACD_MetaAI",
                        x_row=vec,
                        percentile_score=pr4,
                        threshold=0.30,
                        bundle=self.bundle,
                    )
                    sig = self._build_signal(
                        pillar_id="P04_MACD_MetaAI",
                        side=sd4,
                        clk=clk,
                        entry_px=c,
                        sl_dist=sld,
                        tp_dist=sld * 2.0,
                        partial_tp1_dist=0.0,
                        pct_score=pr4,
                        threshold=0.30,
                        conv_mult=calc_conviction_mult(pr4, 0.30),
                        shap=shap,
                        cross=cross,
                    )
                    if sig:
                        signals.append(sig)

        # --- P02_InstBO_L (M15 Donchian20 Long + Efficiency + Volume Surge) ---
        if (
            m15_end
            and 360 <= utc_mod <= 1020
            and math.isfinite(st.m15_don20_hi)
            and len(st.m1_hist) >= 240
        ):
            hist_list = list(st.m1_hist)
            path60 = sum(abs(hist_list[-1 - k].close - hist_list[-2 - k].close) for k in range(60))
            eff60 = abs(c - hist_list[-61].close) / path60 if path60 > 1e-9 else 0.0
            v15 = sum(b.tick_volume for b in hist_list[-15:]) / 15.0
            v240 = sum(b.tick_volume for b in hist_list[-240:]) / 240.0
            vr = (v15 / v240) if v240 > 1e-9 else 1.0
            if eff60 >= 0.35 and vr >= 1.25 and c > st.m15_don20_hi and st.ret_5d > 0.0:
                sld = _apply_hard_stop_floor(0.45 * st.datr, st.datr, a, sp_usd, 0.45, 1.0)
                shap = explain_rule_evidence(
                    pillar_id="P02_InstBO_L",
                    checks=[
                        {
                            "key": "don20_break",
                            "passed": True,
                            "value": round(st.m15_don20_hi, 2),
                            "weight": 0.45,
                            "label_en": f"M15 20-bar Donchian breakout > {st.m15_don20_hi:.2f}",
                            "label_ar": f"اختراق قناة M15 (20 شمعة) فوق {st.m15_don20_hi:.2f}",
                        },
                        {
                            "key": "vol_surge",
                            "passed": True,
                            "value": round(vr, 2),
                            "weight": 0.30,
                            "label_en": f"Volume surge {vr:.2f}x (>= 1.25x)",
                            "label_ar": f"اندفاع حجم التداول {vr:.2f}x",
                        },
                        {
                            "key": "eff60",
                            "passed": True,
                            "value": round(eff60, 2),
                            "weight": 0.25,
                            "label_en": f"60m price efficiency {eff60:.2f} (>= 0.35)",
                            "label_ar": f"كفاءة حركة 60 دقيقة {eff60:.2f}",
                        },
                    ],
                )
                sig = self._build_signal(
                    pillar_id="P02_InstBO_L",
                    side=1,
                    clk=clk,
                    entry_px=c,
                    sl_dist=sld,
                    tp_dist=0.0,
                    partial_tp1_dist=0.0,
                    pct_score=None,
                    threshold=0.0,
                    conv_mult=1.0,
                    shap=shap,
                    cross=cross,
                    score_kind="rule",
                )
                if sig:
                    signals.append(sig)

        return signals


class MultiAssetCompanionEngine:
    """Pure-rule multi-asset companion engines (USDJPY NarrowAsia + DAX40/WTI/N225 Turtle20d).

    Activated automatically if a symbol is included in ``APEX_ACTIVE_SYMBOLS``.
    """

    _PILLAR_MAP = {
        "USDJPY": "FX_USDJPY_NarrowAsia",
        "GERMANY40": "MA_DAX40_Turtle20d",
        "WTI": "MA_WTI_Turtle20d",
        "JAPAN225": "MA_N225_Turtle20d",
    }

    def __init__(self, symbol: str) -> None:
        self.symbol = canonical_symbol(symbol)
        if self.symbol not in self._PILLAR_MAP:
            raise ValueError(f"Unsupported companion symbol: {symbol}")
        self.pillar_id = self._PILLAR_MAP[self.symbol]
        self.state = IncrementalAssetState(symbol=self.symbol)
        self.u_done = False
        self.d_done = False
        self.day_count = 0
        self.last_sig_ts = -(10**12)

    def step(self, bar: M1Bar, *, allow_signals: bool = True) -> list[DetectedSignal]:
        clk, rolled, _, _, _ = self.state.update(bar)
        if rolled:
            self.u_done = False
            self.d_done = False
            self.day_count = 0
        if not allow_signals or len(self.state.m1_hist) < 2:
            return []

        st = self.state
        spec = ALL_PILLARS[self.pillar_id]
        sym_spec = SYMBOL_SPECS[self.symbol]
        flat_h, flat_m = sym_spec.flatten_ny_hm
        flat_mins = (flat_h * 60 + flat_m - 18 * 60) % 1440
        if clk.py_dow == 4:
            flat_mins = min(flat_mins, (14 * 60 - 18 * 60) % 1440)
        if clk.is_early_close_holiday:
            flat_mins = min(flat_mins, (12 * 60 + 30 - 18 * 60) % 1440)
        if clk.ny_mins >= flat_mins or st.h1_cnt < 24 or st.h1_atr24 <= 1e-9 or not st.daily_valid:
            return []

        c = bar.close
        pc = st.m1_hist[-2].close
        a = st.h1_atr24
        sd = 0
        checks: list[dict[str, Any]] = []

        if self.symbol == "USDJPY":
            if 480 <= clk.ny_mins < 960 and st.as_has and st.datr > 1e-9:
                ar = (st.ash - st.asl) / st.datr
                h4_ok_u = len(st.h4_ring) < 4 or st.h4_ema20 >= st.h4_ring[0]
                h4_ok_d = len(st.h4_ring) < 4 or st.h4_ema20 <= st.h4_ring[0]
                if 0.12 <= ar <= 0.45:
                    if not self.u_done and h4_ok_u and pc <= st.ash < c:
                        self.u_done = True
                        sd = 1
                    elif not self.d_done and h4_ok_d and pc >= st.asl > c:
                        self.d_done = True
                        sd = -1
                    if sd != 0:
                        checks.append(
                            {
                                "key": "narrow_asia",
                                "passed": True,
                                "value": round(ar, 3),
                                "weight": 0.60,
                                "label_en": f"Compressed Asia range ({ar:.2f}x DATR) broken",
                                "label_ar": f"اختراق نطاق آسيا المضغوط ({ar:.2f}x DATR)",
                            }
                        )
        else:
            if st.has_d20 and 30 <= clk.ny_mins < flat_mins and st.pass_chop(clk.ny_mins):
                if not self.u_done and pc < st.d20_h < c:
                    self.u_done = True
                    sd = 1
                elif not self.d_done and pc > st.d20_l > c:
                    self.d_done = True
                    sd = -1
                if sd != 0:
                    lv = st.d20_h if sd > 0 else st.d20_l
                    checks.append(
                        {
                            "key": "turtle20d",
                            "passed": True,
                            "value": round(lv, sym_spec.digits),
                            "weight": 0.65,
                            "label_en": f"20-day Donchian breakout at {lv:.{sym_spec.digits}f}",
                            "label_ar": f"اختراق قناة 20 يوماً عند {lv:.{sym_spec.digits}f}",
                        }
                    )

        if sd == 0:
            return []

        sld = max(spec.sl_h1_mult * a, spec.sl_datr_floor * st.datr)
        # Companion execution gates: spread cap, max_day, cooldown
        if self.day_count >= spec.max_day:
            return []
        if (clk.utc_s - self.last_sig_ts) < spec.cooldown_min * 60:
            return []
        if self.symbol == "USDJPY" and bar.spread_pts > 35.0:
            return []
        if self.symbol != "USDJPY" and sld > 0.0 and (bar.spread_pts * sym_spec.point) / sld > 0.15:
            return []
        self.day_count += 1
        self.last_sig_ts = clk.utc_s

        direction: Direction = "buy" if sd > 0 else "sell"
        sl_px = round(c - sld if sd > 0 else c + sld, sym_spec.digits)
        shap = explain_rule_evidence(pillar_id=self.pillar_id, checks=checks)
        multi_tp = build_multi_tp_plan(
            symbol=self.symbol,
            pillar=self.pillar_id,
            direction=direction,
            entry_price=c,
            sl_price=sl_px,
            sl_dist=sld,
            datr=st.datr,
        )
        ctx = st.context_summary(None)
        ctx["score_kind"] = "rule"
        ctx["spread_pts"] = round(float(bar.spread_pts), 1)
        return [
            DetectedSignal(
                setup_id=_make_setup_id(self.symbol, self.pillar_id, direction, clk.utc_s),
                symbol=self.symbol,
                pillar=self.pillar_id,
                magic=spec.magic,
                direction=direction,
                utc_s=clk.utc_s,
                entry_price=round(c, sym_spec.digits),
                sl_price=sl_px,
                sl_dist=round(sld, sym_spec.digits),
                sl_pct_price=round((sld / c) * 100.0, 3),
                sl_taper_applied=False,
                tp_price=None,
                partial_tp1_price=None,
                percentile_score=None,
                score_kind="rule",
                threshold=0.0,
                conviction_mult=1.0,
                rp25_weight=1.0,
                shap=shap,
                multi_tp=multi_tp,
                context=ctx,
            )
        ]


def build_active_engines(
    symbols: list[str] | None = None,
    bundle: ApexModelBundle | None = None,
) -> dict[str, GoldApexV506Engine | MultiAssetCompanionEngine]:
    """Instantiate engines ONLY for active symbols (defaults to ``['XAUUSD']``)."""
    syms = [canonical_symbol(s) for s in (symbols or active_symbols())]
    engines: dict[str, GoldApexV506Engine | MultiAssetCompanionEngine] = {}
    for sym in syms:
        if sym == "XAUUSD":
            engines[sym] = GoldApexV506Engine(bundle=bundle)
        elif sym in ("USDJPY", "GERMANY40", "WTI", "JAPAN225"):
            engines[sym] = MultiAssetCompanionEngine(sym)
    return engines
