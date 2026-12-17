"""Configuration, port 7860 cloud defaults, RAM <75% guard, and tier constants for SUTRA-Corp."""
from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = Path(__file__).resolve().parents[2]
LEGACY_DATA_DIR = BASE_DIR / "data"
DEFAULT_VAULT_DIR = PROJECT_ROOT / "SUTRA_DATA_VAULT"

_env_data_dir = os.environ.get("SUTRA_DATA_DIR", "").strip()
DATA_DIR = Path(_env_data_dir) if _env_data_dir else DEFAULT_VAULT_DIR
DATA_DIR.mkdir(parents=True, exist_ok=True)

# One-time seamless migration from legacy backend/data -> SUTRA_DATA_VAULT if vault is fresh
if not _env_data_dir and not (DATA_DIR / "vault_meta.json").exists() and (LEGACY_DATA_DIR / "vault_meta.json").exists():
    for _item in LEGACY_DATA_DIR.iterdir():
        if _item.is_file():
            shutil.copy2(_item, DATA_DIR / _item.name)

# Cloud & Local Server Bindings (Render $PORT / Hugging Face Spaces 7860)
DEFAULT_HOST: str = os.environ.get("SUTRA_HOST", "0.0.0.0")
DEFAULT_PORT: int = int(os.environ.get("PORT") or os.environ.get("SUTRA_PORT") or "7860")

# Permanent Cloud Database Adapter (PostgreSQL / Neon / Turso LibSQL via DATABASE_URL, fallback to local SQLite)
DATABASE_URL: str = os.environ.get("DATABASE_URL", "").strip()
TURSO_AUTH_TOKEN: str = os.environ.get("TURSO_AUTH_TOKEN", "").strip()
LOCAL_CLOUD_DB_PATH: Path = DATA_DIR / "sutra_cloud.db"

# 16,384-Bucket Whitened SimHash Router (128 x 128 Product-Key layout)
NUM_BUCKETS: int = 16_384
TOP_K_BUCKETS: int = 8
VSA_WORDS: int = 4  # 4 x uint64 = 256 bits

# Memory-mapped SoA Vault capacity (<= 850.6 MB max mmap budget / <500 MB active RAM)
INITIAL_NODE_CAPACITY: int = 16_384
INITIAL_EDGE_CAPACITY: int = 65_536

# 23-Bit Split Persistence thresholds
SPLIT_CARRY_THRESHOLD: int = 96       # +-96 overflow triggers carry into 16-bit NV MSB
SPLIT_RATE_LIMIT_HZ: float = 420.0    # >= 420 Hz / 2.38 ms coalescing bypass barrier
SPLIT_MIN_INTERVAL_S: float = 1.0 / SPLIT_RATE_LIMIT_HZ

# 256-bit SimHash Duplicate Blocker & Self-Practice cadence
DUPLICATE_SIMHASH_MAX_DIST: int = 18
SELF_PRACTICE_INTERVAL_S: float = 600.0  # 10-minute autonomous practice cadence

# Conditional Media Scan SUTRA Process RAM Gate (< 500 MB) & Background Worker Cap (< 350 MB)
MEDIA_SCAN_MAX_PROCESS_RAM_MB: float = 500.0
MEDIA_SCAN_MAX_RAM_PCT: float = 75.0
WORKER_MAX_RAM_MB: float = 350.0
WATCHDOG_MAX_RAM_MB: float = 480.0
WATCHDOG_MAX_LATENCY_MS: float = 80.0
WATCHDOG_MAX_THERMAL_C: float = 41.0
WATCHDOG_INTERVAL_S: float = 4.0

# 100% Offline Free-CPU / Zero External API Policy (public open knowledge REST feeds allowed for workers)
ZERO_EXTERNAL_API_LOCK: bool = True
EVENING_REPORT_HOUR: int = 18  # 6:00 PM local time automatic daily Evening Report trigger

# Optional Free SMTP Evening Report Email Delivery (Python built-in smtplib, e.g. Gmail SMTP)
SMTP_HOST: str = os.environ.get("SMTP_HOST", "").strip()
SMTP_PORT: int = int(os.environ.get("SMTP_PORT") or "587")
SMTP_USER: str = os.environ.get("SMTP_USER", "").strip()
SMTP_PASS: str = os.environ.get("SMTP_PASS", "").strip()
REPORT_TO_EMAIL: str = os.environ.get("REPORT_TO_EMAIL", "").strip()

# Trail retention
MAX_ROLLBACK_LOG: int = 256
MAX_CONFLICT_LOG: int = 256
MAX_DUPLICATE_LOG: int = 256


@dataclass(frozen=True)
class TierSpec:
    name: str
    display_name: str
    requests_per_minute: int
    burst_tokens: int
    allow_background_workers: bool
    allow_heavy_auto_3d: bool
    allow_media_retention: bool
    max_auto_3d_objects: int


TIERS: dict[str, TierSpec] = {
    "BASIC_FREE": TierSpec(
        name="BASIC_FREE",
        display_name="Basic / Free Tier",
        requests_per_minute=20,
        burst_tokens=5,
        allow_background_workers=False,
        allow_heavy_auto_3d=False,
        allow_media_retention=True,
        max_auto_3d_objects=12,
    ),
    "PRO_ENTERPRISE": TierSpec(
        name="PRO_ENTERPRISE",
        display_name="Pro / Enterprise Tier",
        requests_per_minute=300,
        burst_tokens=40,
        allow_background_workers=True,
        allow_heavy_auto_3d=True,
        allow_media_retention=True,
        max_auto_3d_objects=128,
    ),
}
