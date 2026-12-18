"""Configuration and environment loader for Lead Finder."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def load_env() -> None:
    """Load environment variables from .env in the project root."""
    env_path = PROJECT_ROOT / ".env"
    load_dotenv(dotenv_path=env_path, override=False)


def load_config(config_path: str | Path | None = None) -> dict[str, Any]:
    """Load config.yaml and resolve relative paths against PROJECT_ROOT."""
    load_env()
    path = Path(config_path) if config_path else PROJECT_ROOT / "config.yaml"
    with path.open("r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}

    db_cfg = cfg.setdefault("database", {})
    for key, default_rel in (
        ("path", "leads.db"),
        ("csv_export_path", "leads.csv"),
        ("backup_dir", "backups"),
        ("cache_path", "cache/seen_posts.json"),
    ):
        raw = db_cfg.get(key, default_rel)
        p = Path(raw)
        if not p.is_absolute():
            p = PROJECT_ROOT / p
        db_cfg[key] = str(p)

    return cfg


def get_env(name: str, default: str = "") -> str:
    """Read an environment variable safely."""
    return os.getenv(name, default).strip()
