"""Runtime settings. Every value that could differ per deployment comes from the environment."""
import os
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
RUNTIME_DIR = REPO_ROOT / "runtime"


@dataclass(frozen=True)
class Settings:
    database_url: str
    org_id: str
    site_id: str
    static_dir: Path
    default_actor: str
    seed_on_startup: bool


def default_database_url() -> str:
    RUNTIME_DIR.mkdir(parents=True, exist_ok=True)
    return "sqlite+pysqlite:///" + (RUNTIME_DIR / "crm.db").as_posix()


def load_settings() -> Settings:
    """Read settings from environment variables only (no secret ever lives in the repo)."""
    return Settings(
        database_url=os.environ.get("DATABASE_URL") or default_database_url(),
        org_id=os.environ.get("APP_ORG_ID", "org-demo"),
        site_id=os.environ.get("APP_SITE_ID", "site-hq"),
        static_dir=Path(os.environ.get("APP_STATIC_DIR") or (REPO_ROOT / "frontend" / "dist")),
        default_actor=os.environ.get("APP_DEFAULT_ACTOR", "会员经理"),
        seed_on_startup=os.environ.get("APP_SEED_ON_STARTUP", "1") == "1",
    )
