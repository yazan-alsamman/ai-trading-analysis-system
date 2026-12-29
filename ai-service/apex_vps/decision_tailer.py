"""Phase-1 Single-Source-of-Truth EA Decision Log Tailer for TRIAD v2 (GOLD APEX v5.06 Core).

Reads newline-delimited JSON decisions appended by ``TRIAD_v2_LIVE_EA.mq5``
(``MQL5/Files/triad_v2_decisions.jsonl`` or ``Common/Files/triad_v2_decisions.jsonl``),
guaranteeing **ZERO** published subscriber signals without a matching verified EA decision!

Responsibilities:
1. Crash-safe byte-offset + size-truncation/rotation persistence on disk.
2. Strict deduplication by ``decision_id`` across sidecar restarts.
3. Enriches every ``ACCEPTED`` EA decision with live TreeSHAP (for AI pillars) or structured
   Rule Evidence (for pure-rule pillars) + Multi-TP plans using the live feature state, while
   keeping the EA's exact entry price, SL, TP, lot, score, and UTC timestamp authoritative.
4. Tracks ``REJECTED`` EA gate counts per reason for transparent heartbeat telemetry.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.apex_core.config import ALL_PILLARS, SYMBOL_SPECS, canonical_symbol
from app.apex_core.features import CrossAssetSnapshot, IncrementalAssetState, utc_to_ny_clock
from app.apex_core.models_loader import ApexModelBundle
from app.apex_core.multi_tp import build_multi_tp_plan
from app.apex_core.schemas import Direction
from app.apex_core.shap_explainer import explain_rule_evidence, explain_tree_shap

logger = logging.getLogger("apex_vps.decision_tailer")

_HEAD_BYTES = 256  # leading bytes fingerprinted to detect log rotation


@dataclass(frozen=True)
class EaDecisionRecord:
    """Single verbatim decision record emitted by ``TRIAD_v2_LIVE_EA.mq5``."""

    decision_id: str
    decision: str  # "ACCEPTED" or "REJECTED"
    reason: str
    symbol: str
    pillar: str
    magic: int
    direction: Direction
    utc_s: int
    entry_price: float
    sl_price: float
    sl_dist: float
    tp_price: float | None
    partial_tp1_price: float | None
    lots: float
    conv_mult: float
    score_kind: str  # "ai_percentile" or "rule"
    percentile_score: float | None
    threshold: float
    spread_pts: float
    sl_taper_applied: bool
    ticket: int
    engine_version: str
    fam_id: int = 0
    raw: dict[str, Any] = field(default_factory=dict)


def _make_decision_id(rec: dict[str, Any]) -> str:
    explicit = str(rec.get("decision_id") or "").strip()
    if explicit:
        return explicit
    key = (
        f"{rec.get('decision')}|{rec.get('symbol')}|{rec.get('pillar')}|"
        f"{rec.get('direction')}|{rec.get('utc_s')}|{rec.get('ticket', 0)}|"
        f"{rec.get('entry_price', 0)}"
    )
    return "ead_" + hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]


def _make_setup_id(rec: EaDecisionRecord) -> str:
    if rec.ticket > 0:
        return f"triad2_{rec.symbol.lower()}_{rec.pillar.lower()}_{rec.utc_s}_t{rec.ticket}"
    h = hashlib.sha1(f"{rec.symbol}|{rec.pillar}|{rec.direction}|{rec.utc_s}".encode()).hexdigest()[
        :12
    ]
    return f"triad2_{rec.symbol.lower()}_{rec.pillar.lower()}_{rec.utc_s}_{h}"


def parse_decision_line(line: str) -> EaDecisionRecord | None:
    """Parse one JSONL decision line; returns None on blank or malformed lines."""
    txt = line.strip()
    if not txt:
        return None
    try:
        obj = json.loads(txt)
    except json.JSONDecodeError:
        logger.warning("Skipping malformed EA decision JSON line: %s", txt[:120])
        return None
    if not isinstance(obj, dict):
        return None

    decision = str(obj.get("decision") or "").upper()
    if decision not in ("ACCEPTED", "REJECTED"):
        return None

    pillar = str(obj.get("pillar") or "").strip()
    if not pillar:
        return None

    sym = canonical_symbol(str(obj.get("symbol") or "XAUUSD"))
    raw_dir = str(obj.get("direction") or "buy").lower()
    direction: Direction = "sell" if raw_dir in ("sell", "-1", "short") else "buy"
    raw_score = obj.get("percentile_score")
    pct_score: float | None = None
    if raw_score is not None:
        try:
            v = float(raw_score)
            if math.isfinite(v) and v >= 0.0:
                pct_score = round(v, 4)
        except (TypeError, ValueError):
            pct_score = None

    spec = ALL_PILLARS.get(pillar)
    default_kind = "ai_percentile" if (spec and spec.heads) else "rule"
    score_kind = str(obj.get("score_kind") or default_kind)
    if score_kind == "rule":
        pct_score = None

    tp_raw = obj.get("tp_price")
    tp_val = float(tp_raw) if tp_raw is not None and float(tp_raw) > 0.0 else None
    part_raw = obj.get("partial_tp1_price")
    part_val = float(part_raw) if part_raw is not None and float(part_raw) > 0.0 else None

    return EaDecisionRecord(
        decision_id=_make_decision_id(obj),
        decision=decision,
        reason=str(obj.get("reason") or ("ok" if decision == "ACCEPTED" else "blocked")),
        symbol=sym,
        pillar=pillar,
        magic=int(obj.get("magic") or (spec.magic if spec else 0)),
        direction=direction,
        utc_s=int(obj.get("utc_s") or 0),
        entry_price=float(obj.get("entry_price") or 0.0),
        sl_price=float(obj.get("sl_price") or 0.0),
        sl_dist=float(obj.get("sl_dist") or 0.0),
        tp_price=tp_val,
        partial_tp1_price=part_val,
        lots=float(obj.get("lots") or 0.0),
        conv_mult=float(obj.get("conv_mult") or 1.0),
        score_kind=score_kind,
        percentile_score=pct_score,
        threshold=float(obj.get("threshold") or (spec.threshold if spec else 0.0)),
        spread_pts=float(obj.get("spread_pts") or 0.0),
        sl_taper_applied=bool(obj.get("sl_taper_applied", False)),
        ticket=int(obj.get("ticket") or 0),
        engine_version=str(obj.get("engine_version") or "TRIAD-v2/5.06.0"),
        fam_id=int(obj.get("fam_id") or 0),
        raw=obj,
    )


class EaDecisionTailer:
    """Crash-safe incremental tailer for ``triad_v2_decisions.jsonl``."""

    def __init__(
        self,
        log_path: Path,
        *,
        state_path: Path | None = None,
        start_at_end_if_new: bool = False,
    ) -> None:
        self.log_path = log_path
        self.state_path = state_path
        self.offset: int = 0
        self.head_hash: str = ""
        self.head_len: int = 0
        self.seen_ids: list[str] = []
        self._seen_set: set[str] = set()
        self.rejected_counts: dict[str, int] = {}
        self.accepted_count: int = 0

        loaded = self._load_state()
        if not loaded and start_at_end_if_new:
            # First ever start: skip decisions already in the log. If the log does not exist yet
            # the cursor is saved at 0, so everything the EA writes from now on is forwarded.
            if self.log_path.exists():
                self.offset = self.log_path.stat().st_size
                self._remember_head()
            self._save_state()

    def _read_head_hash(self, length: int) -> str:
        if length <= 0 or not self.log_path.exists():
            return ""
        with self.log_path.open("rb") as fh:
            head = fh.read(length)
        return hashlib.sha1(head).hexdigest() if head else ""

    def _remember_head(self) -> None:
        """Fingerprint only bytes already in the file, so appending never looks like a rotation."""
        self.head_len = min(_HEAD_BYTES, self.log_path.stat().st_size)
        self.head_hash = self._read_head_hash(self.head_len)

    def _load_state(self) -> bool:
        if self.state_path is None or not self.state_path.exists():
            return False
        try:
            payload = json.loads(self.state_path.read_text(encoding="utf-8"))
            self.offset = int(payload.get("offset", 0))
            self.head_hash = str(payload.get("head_hash", ""))
            self.head_len = int(payload.get("head_len", _HEAD_BYTES))
            self.seen_ids = [str(x) for x in payload.get("seen_ids", [])][-4000:]
            self._seen_set = set(self.seen_ids)
            self.rejected_counts = {
                str(k): int(v) for k, v in (payload.get("rejected_counts") or {}).items()
            }
            self.accepted_count = int(payload.get("accepted_count", 0))
            return True
        except Exception:  # noqa: BLE001 - corrupt cursor should not crash live sidecar
            logger.exception("Failed loading EA decision tailer state; starting at offset 0")
            return False

    def _save_state(self) -> None:
        if self.state_path is None:
            return
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.state_path.with_suffix(".tmp")
        payload = {
            "offset": self.offset,
            "head_hash": self.head_hash,
            "head_len": self.head_len,
            "seen_ids": self.seen_ids[-4000:],
            "rejected_counts": self.rejected_counts,
            "accepted_count": self.accepted_count,
        }
        tmp.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
        tmp.replace(self.state_path)

    def poll(self) -> list[EaDecisionRecord]:
        """Read all newly appended EA decisions; handles file truncation/rotation safely."""
        if not self.log_path.exists():
            return []

        size = self.log_path.stat().st_size
        rotated = (size < self.offset) or (
            bool(self.head_hash) and self._read_head_hash(self.head_len) != self.head_hash
        )
        if rotated:
            logger.info(
                "EA decision log rotated/truncated (size=%d offset=%d); resetting offset",
                size,
                self.offset,
            )
            self.offset = 0
        if size == self.offset:
            return []
        self._remember_head()

        records: list[EaDecisionRecord] = []
        with self.log_path.open("rb") as fh:
            fh.seek(self.offset)
            chunk = fh.read()

        # Only consume up to the last complete newline so an in-flight write is never cut in half
        last_nl = chunk.rfind(b"\n")
        if last_nl < 0:
            return []
        complete = chunk[: last_nl + 1]
        self.offset += len(complete)

        for raw_line in complete.decode("utf-8", errors="replace").splitlines():
            rec = parse_decision_line(raw_line)
            if rec is None or rec.decision_id in self._seen_set:
                continue
            self._seen_set.add(rec.decision_id)
            self.seen_ids.append(rec.decision_id)
            if len(self.seen_ids) > 4000:
                drop = self.seen_ids.pop(0)
                self._seen_set.discard(drop)

            if rec.decision == "REJECTED":
                self.rejected_counts[rec.reason] = self.rejected_counts.get(rec.reason, 0) + 1
            else:
                self.accepted_count += 1
            records.append(rec)

        self._save_state()
        return records


def build_signal_event_from_ea_decision(
    rec: EaDecisionRecord,
    *,
    state: IncrementalAssetState | None = None,
    cross: CrossAssetSnapshot | None = None,
    bundle: ApexModelBundle | None = None,
) -> dict[str, Any]:
    """Convert an ``ACCEPTED`` EA decision into a canonical ``signal_detected`` event payload.

    Preserves the EA's verbatim execution values (entry, SL, TP, score, lots, ticket) while
    attaching TreeSHAP / Rule Evidence and Multi-TP options for subscriber explanations.
    """
    spec = ALL_PILLARS.get(rec.pillar)
    sym_spec = SYMBOL_SPECS.get(rec.symbol, SYMBOL_SPECS["XAUUSD"])
    side = 1 if rec.direction == "buy" else -1
    sl_pct = (rec.sl_dist / rec.entry_price) * 100.0 if rec.entry_price > 0 else 0.0

    # Structural levels for Multi-TP enrichment (optional if state is warmed up)
    levels: list[float] = []
    if state is not None and state.m1_hist:
        if state.vwap > 0:
            levels.append(state.vwap)
        if state.has_pd:
            levels.extend([state.pdh, state.pdl])
        if state.as_has:
            levels.extend([state.ash, state.asl])
    r50 = math.floor(rec.entry_price / 50.0) * 50.0
    levels.extend([r50, r50 + 50.0, r50 + 100.0, r50 - 50.0])

    multi_tp = build_multi_tp_plan(
        symbol=rec.symbol,
        pillar=rec.pillar,
        direction=rec.direction,
        entry_price=rec.entry_price,
        sl_price=rec.sl_price,
        sl_dist=rec.sl_dist,
        structural_levels=levels,
        datr=state.datr if (state is not None and state.datr > 0) else None,
    )

    # Enrich with exact TreeSHAP if AI pillar + live feature state available; else Rule Evidence
    shap = None
    if (
        spec is not None
        and spec.heads
        and rec.percentile_score is not None
        and state is not None
        and state.daily_valid
        and state.h1_cnt >= 24
        and state.h1_atr24 > 1e-9
    ):
        try:
            clk = utc_to_ny_clock(rec.utc_s)
            snap_cross = cross or CrossAssetSnapshot()
            if spec.feature_set == "22f":
                rem_room = (
                    max(state.ny_med20_rng - (state.ny_d_h - state.ny_d_l), 0.0)
                    if state.ny_med20_rng > 0.0
                    else 0.0
                )
                x_vec = state.build_22f_vector(
                    side=side,
                    clk=clk,
                    sl_dist=rec.sl_dist,
                    rem_room=rem_room,
                    tp1_dist=state.round50_tp1_dist(
                        side=side,
                        close=state.m1_hist[-1].close,
                        sl_dist=rec.sl_dist,
                        rem_room=rem_room,
                    ),
                    cross=snap_cross,
                )
            elif spec.feature_set == "36f":
                x_vec = state.build_36f_vector(
                    fam_id=rec.fam_id,
                    side=side,
                    clk=clk,
                    sl_dist=rec.sl_dist,
                    cross=snap_cross,
                )
            else:
                x_vec = state.build_44f_vector(
                    fam_id=rec.fam_id,
                    side=side,
                    clk=clk,
                    sl_dist=rec.sl_dist,
                    cross=snap_cross,
                )
            shap = explain_tree_shap(
                pillar_id=rec.pillar,
                x_row=x_vec,
                percentile_score=rec.percentile_score,
                threshold=rec.threshold,
                bundle=bundle,
            )
        except Exception:  # noqa: BLE001 - never block authoritative EA signal on SHAP error
            logger.exception("TreeSHAP enrichment fallback for EA decision %s", rec.decision_id)
            shap = None

    if shap is None:
        px_txt = f"{rec.entry_price:.{sym_spec.digits}f}"
        checks = [
            {
                "key": "ea_verified_decision",
                "passed": True,
                "value": round(rec.entry_price, sym_spec.digits),
                "weight": 0.70,
                "label_en": f"Verified TRIAD v2 EA execution ({rec.pillar}) at {px_txt}",
                "label_ar": f"قرار تنفيذ موثّق من محرك TRIAD v2 ({rec.pillar}) عند {px_txt}",
            },
            {
                "key": "spread_gate",
                "passed": True,
                "value": round(rec.spread_pts, 1),
                "weight": 0.30,
                "label_en": f"Live spread {rec.spread_pts:.1f}pt within EA guard",
                "label_ar": f"السبريد الحي {rec.spread_pts:.1f} نقطة ضمن حدود حماية المحرك",
            },
        ]
        shap = explain_rule_evidence(pillar_id=rec.pillar, checks=checks)

    ctx: dict[str, Any] = state.context_summary(cross) if state is not None else {}
    ctx.update(
        {
            "signal_source": "ea_decision_log",
            "decision_id": rec.decision_id,
            "ea_ticket": rec.ticket,
            "ea_lots": rec.lots,
            "score_kind": rec.score_kind,
            "spread_pts": round(rec.spread_pts, 1),
        }
    )

    setup_id = _make_setup_id(rec)
    return {
        "setup_id": setup_id,
        "symbol": rec.symbol,
        "pillar": rec.pillar,
        "magic": rec.magic,
        "direction": rec.direction,
        "utc_s": rec.utc_s,
        "entry_price": round(rec.entry_price, sym_spec.digits),
        "sl_price": round(rec.sl_price, sym_spec.digits),
        "sl_dist": round(rec.sl_dist, sym_spec.digits),
        "sl_pct_price": round(sl_pct, 3),
        "sl_taper_applied": rec.sl_taper_applied,
        "tp_price": round(rec.tp_price, sym_spec.digits) if rec.tp_price is not None else None,
        "partial_tp1_price": (
            round(rec.partial_tp1_price, sym_spec.digits)
            if rec.partial_tp1_price is not None
            else None
        ),
        "percentile_score": rec.percentile_score,
        "score_kind": rec.score_kind,
        "engine_version": rec.engine_version,
        "threshold": round(rec.threshold, 4),
        "conviction_mult": round(rec.conv_mult, 2),
        "rp25_weight": spec.rp25_weight_2026 if spec else 1.0,
        "shap": shap.model_dump(mode="json"),
        "multi_tp": multi_tp.model_dump(mode="json"),
        "context": ctx,
    }
