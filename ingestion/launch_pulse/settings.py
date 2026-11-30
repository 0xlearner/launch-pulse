"""Runtime settings from environment variables (and an optional .env file)."""

from __future__ import annotations

import datetime as dt
import os
import uuid
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[2]


def _pipeline_run_id() -> str:
    """One id shared by every layer of a run: the GitHub run id in CI, otherwise a local id."""
    if gh := os.getenv("GITHUB_RUN_ID"):
        return f"gh-{gh}-{os.getenv('GITHUB_RUN_ATTEMPT', '1')}"
    now = dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%SZ")
    return f"local-{now}-{uuid.uuid4().hex[:6]}"


@dataclass(frozen=True)
class Settings:
    apify_token: str | None
    project_config: Path
    budgets_config: Path
    actors_config: Path
    budget_profile: str
    max_run_cost_usd: float
    storage_backend: str
    local_data_dir: Path
    r2_account_id: str | None
    r2_access_key_id: str | None
    r2_secret_access_key: str | None
    r2_bucket: str | None
    pii_salt: str | None
    pipeline_run_id: str

    @classmethod
    def from_env(cls, env_file: Path | None = None) -> Settings:
        load_dotenv(env_file or REPO_ROOT / ".env", override=False)

        def path(name: str, default: str) -> Path:
            p = Path(os.getenv(name) or default)
            return p if p.is_absolute() else REPO_ROOT / p

        backend = (os.getenv("STORAGE_BACKEND") or "local").lower()
        if backend not in {"local", "r2"}:
            raise ValueError(f"STORAGE_BACKEND must be 'local' or 'r2', got {backend!r}")
        return cls(
            apify_token=os.getenv("APIFY_TOKEN") or None,
            project_config=path("PROJECT_CONFIG", "config/projects/gta6.yml"),
            budgets_config=path("BUDGETS_CONFIG", "config/budgets.yml"),
            actors_config=path("ACTORS_CONFIG", "config/actors.yml"),
            budget_profile=os.getenv("BUDGET_PROFILE") or "tiny",
            max_run_cost_usd=float(os.getenv("MAX_RUN_COST_USD") or 0.25),
            storage_backend=backend,
            local_data_dir=path("LOCAL_DATA_DIR", "data"),
            r2_account_id=os.getenv("R2_ACCOUNT_ID") or None,
            r2_access_key_id=os.getenv("R2_ACCESS_KEY_ID") or None,
            r2_secret_access_key=os.getenv("R2_SECRET_ACCESS_KEY") or None,
            r2_bucket=os.getenv("R2_BUCKET") or None,
            pii_salt=os.getenv("PII_SALT") or None,
            pipeline_run_id=os.getenv("PIPELINE_RUN_ID") or _pipeline_run_id(),
        )
