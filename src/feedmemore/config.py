"""Runtime ayarları (env) ve repo içindeki config dosyalarının yüklenmesi."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path
from typing import Any

import yaml

DEFAULT_CONFIG_DIR = Path(__file__).resolve().parents[2] / "config"


@dataclass(frozen=True)
class Settings:
    """Ortamdan okunan ayarlar. Lambda'da env, lokalde `.env` (docker compose) ile gelir."""

    store_backend: str = "local"  # local | s3
    local_db_path: str = "data/feedmemore.sqlite"
    local_runs_dir: str = "data/runs"
    state_bucket: str | None = None
    state_key: str = "state/feedmemore.sqlite"
    secrets_parameter: str | None = None  # SSM SecureString, JSON
    bedrock_model_id: str = "global.anthropic.claude-haiku-5-5"
    bedrock_region: str = "eu-central-1"
    timezone: str = "Europe/Istanbul"
    discovery_weekday: int = 4  # 0 = Pazartesi, 4 = Cuma
    dry_run: bool = False
    config_dir: Path = field(default=DEFAULT_CONFIG_DIR)

    @classmethod
    def from_env(cls) -> Settings:
        env = os.environ
        return cls(
            store_backend=env.get("FMM_STORE_BACKEND", "local"),
            local_db_path=env.get("FMM_LOCAL_DB_PATH", "data/feedmemore.sqlite"),
            local_runs_dir=env.get("FMM_LOCAL_RUNS_DIR", "data/runs"),
            state_bucket=env.get("FMM_STATE_BUCKET"),
            state_key=env.get("FMM_STATE_KEY", "state/feedmemore.sqlite"),
            secrets_parameter=env.get("FMM_SECRETS_PARAMETER"),
            bedrock_model_id=env.get("FMM_BEDROCK_MODEL_ID", "global.anthropic.claude-haiku-5-5"),
            bedrock_region=env.get("FMM_BEDROCK_REGION", env.get("AWS_REGION", "eu-central-1")),
            timezone=env.get("FMM_TIMEZONE", "Europe/Istanbul"),
            discovery_weekday=int(env.get("FMM_DISCOVERY_WEEKDAY", "4")),
            dry_run=env.get("FMM_DRY_RUN", "false").lower() in {"1", "true", "yes"},
            config_dir=Path(env.get("FMM_CONFIG_DIR", str(DEFAULT_CONFIG_DIR))),
        )


@dataclass(frozen=True)
class Secrets:
    telegram_bot_token: str
    telegram_bulletin_chat_id: str  # kanal ya da grup
    telegram_admin_chat_id: str  # healthcheck ve hata uyarıları
    github_token: str | None = None


def load_secrets(settings: Settings) -> Secrets:
    """Secret'ları SSM'den (tek JSON SecureString) ya da lokal env'den okur."""
    if settings.secrets_parameter:
        import boto3

        ssm = boto3.client("ssm")
        raw = ssm.get_parameter(Name=settings.secrets_parameter, WithDecryption=True)
        data = json.loads(raw["Parameter"]["Value"])
    else:
        data = {
            "telegram_bot_token": os.environ.get("TELEGRAM_BOT_TOKEN", ""),
            "telegram_bulletin_chat_id": os.environ.get("TELEGRAM_BULLETIN_CHAT_ID", ""),
            "telegram_admin_chat_id": os.environ.get("TELEGRAM_ADMIN_CHAT_ID", ""),
            "github_token": os.environ.get("GITHUB_TOKEN"),
        }
    return Secrets(
        telegram_bot_token=data["telegram_bot_token"],
        telegram_bulletin_chat_id=str(data["telegram_bulletin_chat_id"]),
        telegram_admin_chat_id=str(data["telegram_admin_chat_id"]),
        github_token=data.get("github_token"),
    )


class AppConfig:
    """Repo içindeki config/ dosyaları: sources, taxonomy, scoring weight'leri, profil."""

    def __init__(self, config_dir: Path):
        self.config_dir = config_dir

    def _yaml(self, name: str) -> Any:
        with open(self.config_dir / name, encoding="utf-8") as f:
            return yaml.safe_load(f)

    @cached_property
    def all_sources(self) -> list[dict[str, Any]]:
        return self._yaml("sources.yaml")["sources"]

    @property
    def sources(self) -> list[dict[str, Any]]:
        return [s for s in self.all_sources if s.get("enabled", True)]

    @cached_property
    def taxonomy(self) -> dict[str, Any]:
        return self._yaml("taxonomy.yaml")

    @cached_property
    def scoring(self) -> dict[str, Any]:
        return self._yaml("scoring.yaml")

    @cached_property
    def discovery(self) -> dict[str, Any]:
        return self._yaml("discovery.yaml")

    @cached_property
    def discovery_profile(self) -> str:
        return (self.config_dir / "discovery_profile.md").read_text(encoding="utf-8")

    @cached_property
    def profile(self) -> str:
        return (self.config_dir / "profile.md").read_text(encoding="utf-8")

    @property
    def category_ids(self) -> list[str]:
        t = self.taxonomy
        return [c["id"] for c in t["core"]] + list(t["edge"])

    @property
    def edge_ids(self) -> set[str]:
        return set(self.taxonomy["edge"])
