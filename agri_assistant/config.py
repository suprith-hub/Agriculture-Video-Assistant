"""Central configuration. Every value can be overridden with an environment
variable (or a `.env` file in the project root, see `.env.example`)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

try:  # python-dotenv is optional
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
except ImportError:  # pragma: no cover
    pass


def _path(name: str, default: str) -> Path:
    p = Path(os.getenv(name, default)).expanduser()
    return p if p.is_absolute() else ROOT / p


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except ValueError:
        return default


def _float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except ValueError:
        return default


@dataclass
class Settings:
    # --- classifier -------------------------------------------------------
    model_path: Path = field(default_factory=lambda: _path("MODEL_PATH", "models/crop_classifier.keras"))
    labels_path: Path = field(default_factory=lambda: _path("LABELS_PATH", "models/labels.json"))
    min_confidence: float = field(default_factory=lambda: _float("MIN_CONFIDENCE", 0.5))
    # --- video ------------------------------------------------------------
    frames_sampled: int = field(default_factory=lambda: _int("FRAMES_SAMPLED", 16))
    frames_kept: int = field(default_factory=lambda: _int("FRAMES_KEPT", 5))
    # --- RAG / LLM --------------------------------------------------------
    knowledge_dir: Path = field(default_factory=lambda: _path("KNOWLEDGE_DIR", "PDF Data"))
    vector_dir: Path = field(default_factory=lambda: _path("VECTOR_DIR", ".vectorstore"))
    openai_model: str = field(default_factory=lambda: os.getenv("OPENAI_MODEL", "gpt-4o-mini"))
    embedding_model: str = field(default_factory=lambda: os.getenv("EMBEDDING_MODEL", "text-embedding-3-small"))
    chunk_size: int = field(default_factory=lambda: _int("CHUNK_SIZE", 1000))
    chunk_overlap: int = field(default_factory=lambda: _int("CHUNK_OVERLAP", 150))
    top_k: int = field(default_factory=lambda: _int("TOP_K", 4))
    # --- ThingSpeak (IoT soil sensors) -------------------------------------
    thingspeak_channel: str = field(default_factory=lambda: os.getenv("THINGSPEAK_CHANNEL_ID", ""))
    thingspeak_read_key: str = field(default_factory=lambda: os.getenv("THINGSPEAK_READ_API_KEY", ""))
    # ThingSpeak field -> measurement. Must match hardware/gateway/gateway.ino
    field_moisture: int = 1
    field_temperature: int = 2
    field_nitrogen: int = 3
    field_phosphorus: int = 4
    field_potassium: int = 5
    # Soil readings older than this are ignored (seconds)
    sensor_max_age_s: int = field(default_factory=lambda: _int("SENSOR_MAX_AGE_S", 3600))

    @property
    def sensors_configured(self) -> bool:
        return bool(self.thingspeak_channel)


def get_settings() -> Settings:
    return Settings()
