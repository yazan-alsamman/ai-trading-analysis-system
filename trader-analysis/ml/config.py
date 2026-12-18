"""``config/model_v1.toml`` (this package) and ``[market]`` of ``config/rules_v1.toml`` (shared)."""

import hashlib
import json
import tomllib
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

from app.ledger.config import DEFAULT_PATH as RULES_PATH
from ml import ROOT

MODEL_PATH = ROOT / "config" / "model_v1.toml"


@dataclass(frozen=True)
class Horizon:
    name: str
    timeframe: str
    barrier: timedelta
    entry_grid_minutes: int  # entries at every close of a bar of this many minutes


@dataclass(frozen=True)
class ModelConfig:
    raw: dict
    version: str
    data_first_date: date
    train_start: datetime  # naive UTC; starts are inclusive
    train_end: datetime  # exclusive: the start of the day after the configured end date
    validation_start: datetime
    validation_end: datetime
    test_start: datetime  # SEALED; to the end of the export
    horizons: dict[str, Horizon]
    embargo: timedelta
    longest_barrier: timedelta
    data: dict
    labels: dict
    features: dict
    sessions: dict
    time_check: dict
    market: dict  # [market] of rules_v1.toml
    context: dict  # [context] of rules_v1.toml: ATR period and warm-up of rule C01
    sha256: str  # of both files: part of every dataset's version id

    def window_span(self, horizon: "Horizon") -> timedelta:
        """The longest CALENDAR time a label window can take: T open-market minutes plus the one
        daily break it may cross. This is what purging and the lockbox use."""
        m = self.market
        return horizon.barrier + timedelta(
            hours=m["schedule_break_end_hour"] - m["schedule_break_start_hour"]
        )


def _day(text: str, *, end: bool = False) -> datetime:
    start = datetime.fromisoformat(text)
    return start + timedelta(days=1) if end else start


def load_model_config(model_path: Path = MODEL_PATH, rules_path: Path = RULES_PATH) -> ModelConfig:
    text = model_path.read_bytes()
    raw = tomllib.loads(text.decode("utf-8"))
    with rules_path.open("rb") as file:
        rules = tomllib.load(file)
    market, context = rules["market"], rules["context"]
    periods = raw["periods"]
    horizons = {
        name: Horizon(
            name,
            h["timeframe"],
            timedelta(minutes=h["barrier_minutes"]),
            h["entry_grid_minutes"],
        )
        for name, h in raw["horizons"].items()
    }
    longest = max(h.barrier for h in horizons.values())
    breaking = timedelta(
        hours=market["schedule_break_end_hour"] - market["schedule_break_start_hour"]
    )
    embargo = max(
        longest + breaking + timedelta(hours=raw["embargo"]["longest_feature_lookback_hours"]),
        timedelta(hours=raw["embargo"]["min_hours"]),
    )
    config = ModelConfig(
        raw=raw,
        version=raw["version"],
        data_first_date=date.fromisoformat(periods["data_first_date"]),
        train_start=_day(periods["train_start"]),
        train_end=_day(periods["train_end"], end=True),
        validation_start=_day(periods["validation_start"]),
        validation_end=_day(periods["validation_end"], end=True),
        test_start=_day(periods["final_test_start"]),
        horizons=horizons,
        embargo=embargo,
        longest_barrier=longest,
        data=raw["data"],
        labels=raw["labels"],
        features=raw["features"],
        sessions=raw["sessions"],
        time_check=raw["time_check"],
        market=market,
        context=context,
        sha256=hashlib.sha256(
            text.replace(b"\r\n", b"\n") + json.dumps([market, context], sort_keys=True).encode()
        ).hexdigest(),
    )
    ordered = [
        config.train_start,
        config.train_end,
        config.validation_start,
        config.validation_end,
        config.test_start,
    ]
    if ordered != sorted(ordered) or config.train_end > config.validation_start:
        raise ValueError("The periods in model_v1.toml are not in order.")
    if config.validation_end > config.test_start:
        raise ValueError("The validation period overlaps the sealed final test.")
    return config
