"""Application configuration, loaded from environment / .env."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache

from dotenv import load_dotenv

load_dotenv()


def _getbool(name: str, default: bool) -> bool:
    v = os.getenv(name)
    if v is None:
        return default
    return v.strip().lower() in ("1", "true", "yes", "on")


def _getint(name: str, default: int) -> int:
    v = os.getenv(name)
    if v is None:
        return default
    try:
        return int(str(v).strip())
    except ValueError:
        return default


def _getfloat(name: str, default: float) -> float:
    v = os.getenv(name)
    if v is None:
        return default
    try:
        return float(str(v).strip())
    except ValueError:
        return default


@dataclass(slots=True)
class Settings:
    upstream_host: str = os.getenv("NEPSE_UPSTREAM_HOST", "https://sharehubnepal.com").rstrip("/")
    user_agent: str = os.getenv(
        "NEPSE_UPSTREAM_UA",
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131 Safari/537.36",
    )
    accept: str = os.getenv("NEPSE_UPSTREAM_ACCEPT", "application/json")
    timeout: float = _getfloat("NEPSE_UPSTREAM_TIMEOUT", 40.0)
    retries: int = _getint("NEPSE_UPSTREAM_RETRIES", 3)
    backoff: float = _getfloat("NEPSE_UPSTREAM_BACKOFF_SECONDS", 0.6)
    concurrency: int = _getint("NEPSE_UPSTREAM_CONCURRENCY", 24)
    fanout_concurrency: int = _getint("NEPSE_FANOUT_CONCURRENCY", 10)

    fresh_ttl_open: int = _getint("NEPSE_FRESH_TTL_OPEN", 20)
    fresh_ttl_closed: int = _getint("NEPSE_FRESH_TTL_CLOSED", 300)
    history_ttl: int = _getint("NEPSE_HISTORY_TTL", 600)

    cache_max_entries: int = _getint("NEPSE_CACHE_MAX_ENTRIES", 4096)
    disk_cache: bool = _getbool("NEPSE_DISK_CACHE", True)
    raw_disk_cache: bool = _getbool("NEPSE_RAW_DISK_CACHE", True)
    raw_disk_max_files: int = _getint("NEPSE_RAW_DISK_MAX_FILES", 512)
    cache_dir: str = os.getenv("NEPSE_CACHE_DIR", ".cache/nepse_api")
    warm_days: int = _getint("NEPSE_WARM_DAYS", 30)

    host: str = os.getenv("NEPSE_HOST", "0.0.0.0")
    port: int = _getint("NEPSE_PORT", 8000)

    # Flexible optional API keys. No key is required by default so the
    # ShareHub-compatible API stays drop-in; set NEPSE_REQUIRE_KEY=1 to enforce.
    require_key: bool = _getbool("NEPSE_REQUIRE_KEY", False)
    admin_key: str = os.getenv("NEPSE_ADMIN_KEY", "")
    bootstrap_key: str = os.getenv("NEPSE_BOOTSTRAP_KEY", "")
    key_file: str = os.getenv("NEPSE_KEY_FILE", "")
    public_url: str = os.getenv("NEPSE_PUBLIC_URL", "").rstrip("/")
    quick_rate_per_hour: int = _getint("NEPSE_QUICK_RATE_PER_HOUR", 20)
    log_requests: bool = _getbool("NEPSE_LOG_REQUESTS", True)

    cors_origins: list[str] = field(
        default_factory=lambda: [s.strip() for s in os.getenv("NEPSE_CORS_ALLOW_ORIGINS", "*").split(",") if s.strip()]
    )

    # Upstream hosts (ShareHub public website APIs — undocumented, unofficial)
    CJ: str = "https://sharehubnepal.com/data/api/v1"   # day-wise/paged data API
    IR: str = "https://sharehubnepal.com/live/api/v2"   # live home summary API
    vH: str = "https://sharehubnepal.com/live/api/v1"   # live floorsheet & market-status API
    oS: str = "https://arthakendra.com/api/v1"          # public stock news API
    aC: str = "https://sharehubnepal.com/account/api/v1"  # public broker reviews/ratings API

    # NEPSE market session: Sunday–Thursday, 11:00–15:00 NPT (Nepal Time UTC+05:45)
    # Changed/closed days are handled via /market/status from upstream.
    def fresh_ttl(self, open_now: bool) -> int:
        return self.fresh_ttl_open if open_now else self.fresh_ttl_closed


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.upstream_host = s.upstream_host.rstrip("/")
    s.CJ = s.upstream_host + "/data/api/v1"
    s.IR = s.upstream_host + "/live/api/v2"
    s.vH = s.upstream_host + "/live/api/v1"
    s.oS = os.getenv("NEPSE_ARTHAKENDRA_HOST", "https://arthakendra.com").rstrip("/") + "/api/v1"
    s.aC = s.upstream_host + "/account/api/v1"
    return s
