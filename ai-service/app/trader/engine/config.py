"""The engine's versioned settings file and its SHA-256. The engine uses config/score_v3.toml
(step E3b); config/score_v1.toml and config/score_v2.toml stay unchanged as records."""

import hashlib
import tomllib
from dataclasses import dataclass
from functools import cache
from pathlib import Path

CONFIG_DIR = Path(__file__).resolve().parents[1] / "config"
DEFAULT_PATH = CONFIG_DIR / "score_v3.toml"
V1_PATH = CONFIG_DIR / "score_v1.toml"
V2_PATH = CONFIG_DIR / "score_v2.toml"


@dataclass(frozen=True)
class EngineConfig:
    version: str
    sha256: str  # of the file's text with line endings normalised to LF
    minimum: dict
    features: dict
    detectors: dict
    score: dict


def file_hash(raw: bytes) -> str:
    """The same hash on every checkout: Windows may write the file with CRLF line endings."""
    return hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()


def load_engine_config(path: Path = DEFAULT_PATH) -> EngineConfig:
    raw = path.read_bytes()
    data = tomllib.loads(raw.decode("utf-8"))
    return EngineConfig(
        version=data["version"],
        sha256=file_hash(raw),
        minimum=data["minimum"],
        features=data["features"],
        detectors=data["detectors"],
        score=data["score"],
    )


@cache
def default_engine_config() -> EngineConfig:
    return load_engine_config()
