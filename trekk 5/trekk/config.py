"""All settings in one place. Every value can be overridden with an environment variable.

Two folders:
  * ROOT/data           read-only inputs that ship with the repo (network workbook, seed availability)
  * TREKK_STATE_DIR     writable: the live availability workbook, its JSON cache and the SQLite database.
                        On a host, point this at a persistent disk (for example /var/data).
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _env(name, default):
    return os.environ.get(name, default)


def _bool(name, default):
    return str(_env(name, str(default))).strip().lower() in ("1", "true", "yes", "on")


@dataclass
class Settings:
    # --- files ------------------------------------------------------------------------------
    network_path: Path = field(default_factory=lambda: Path(_env("TREKK_NETWORK_PATH", ROOT / "data" / "grand_canyon_network.xlsx")))
    seed_availability_path: Path = field(default_factory=lambda: ROOT / "data" / "grand_canyon_availability.xlsx")
    state_dir: Path = field(default_factory=lambda: Path(_env("TREKK_STATE_DIR", ROOT / "data")))

    # --- product scope ----------------------------------------------------------------------
    # The whole park: every trailhead and every campsite / use area in the network workbook.
    # An empty tuple means "all of them"; list codes to limit the app (the old MVP was
    # trailheads=("TH-HER", "TH-BA", "TH-SK", "TH-GV") and the 16 South Rim campsites).
    trailheads: tuple = ()
    camps: tuple = ()
    timezone: str = "America/Phoenix"          # Grand Canyon time (Arizona, no daylight saving)
    max_group: int = 11
    default_group: int = 2

    # --- scraper ------------------------------------------------------------------------------
    permit_id: str = "4675337"
    scrape_scope: str = field(default_factory=lambda: _env("TREKK_SCRAPE_SCOPE", "app"))   # "app" or "all"
    scrape_months_ahead: int = field(default_factory=lambda: int(_env("TREKK_SCRAPE_MONTHS", "7")))
    scrape_concurrency: int = field(default_factory=lambda: int(_env("TREKK_SCRAPE_CONCURRENCY", "4")))
    scrape_rate_per_sec: float = field(default_factory=lambda: float(_env("TREKK_SCRAPE_RATE", "4")))
    scrape_interval_min: int = field(default_factory=lambda: int(_env("TREKK_SCRAPE_INTERVAL_MIN", "30")))  # full sweep; 0 = off
    # Quick check of just the months someone is watching (and the next 2 months), between full sweeps. 0 = off.
    hot_interval_min: int = field(default_factory=lambda: int(_env("TREKK_HOT_INTERVAL_MIN", "5")))
    scrape_on_start: bool = field(default_factory=lambda: _bool("TREKK_SCRAPE_ON_START", False))
    contact_email: str = field(default_factory=lambda: _env("TREKK_CONTACT_EMAIL", ""))

    # --- alerts -------------------------------------------------------------------------------
    base_url: str = field(default_factory=lambda: _env("TREKK_BASE_URL", "http://localhost:8000").rstrip("/"))
    email_from: str = field(default_factory=lambda: _env("TREKK_EMAIL_FROM", ""))
    resend_api_key: str = field(default_factory=lambda: _env("RESEND_API_KEY", ""))   # email over HTTPS (preferred on hosts that block SMTP)
    smtp_host: str = field(default_factory=lambda: _env("SMTP_HOST", ""))
    smtp_port: int = field(default_factory=lambda: int(_env("SMTP_PORT", "587")))
    smtp_user: str = field(default_factory=lambda: _env("SMTP_USER", ""))
    smtp_password: str = field(default_factory=lambda: _env("SMTP_PASSWORD", ""))
    smtp_starttls: bool = field(default_factory=lambda: _bool("SMTP_STARTTLS", True))
    twilio_sid: str = field(default_factory=lambda: _env("TWILIO_ACCOUNT_SID", ""))
    twilio_token: str = field(default_factory=lambda: _env("TWILIO_AUTH_TOKEN", ""))
    twilio_from: str = field(default_factory=lambda: _env("TWILIO_FROM_NUMBER", ""))
    alert_min_gap_min: int = field(default_factory=lambda: int(_env("TREKK_ALERT_MIN_GAP_MIN", "30")))
    contact_retention_days: int = field(default_factory=lambda: int(_env("TREKK_CONTACT_RETENTION_DAYS", "30")))

    # --- trail conditions (closures + water) ------------------------------------------------------
    # Read from the NPS "Key Hiking Messages" page and the NPS API alerts; nothing is hard-coded.
    nps_api_key: str = field(default_factory=lambda: _env("NPS_API_KEY", ""))      # free key: developer.nps.gov
    conditions_interval_min: int = field(default_factory=lambda: int(_env("TREKK_CONDITIONS_INTERVAL_MIN", "180")))  # 0 = off
    conditions_seed_path: Path | None = field(default_factory=lambda: ROOT / "data" / "conditions_seed.json")

    # --- admin ---------------------------------------------------------------------------------
    admin_token: str = field(default_factory=lambda: _env("TREKK_ADMIN_TOKEN", ""))
    admin_email: str = field(default_factory=lambda: _env("TREKK_ADMIN_EMAIL", ""))    # unclear closures, source failures

    @property
    def availability_path(self) -> Path:
        return self.state_dir / "grand_canyon_availability.xlsx"

    @property
    def availability_json(self) -> Path:
        return self.state_dir / "availability.json"

    @property
    def conditions_path(self) -> Path:
        return self.state_dir / "conditions.json"

    @property
    def db_path(self) -> Path:
        return self.state_dir / "trekk.sqlite3"


settings = Settings()
