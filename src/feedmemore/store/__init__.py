"""Story store: SQLite, lokalde dosya olarak ya da S3 üzerinde."""

from __future__ import annotations

from feedmemore.config import Settings
from feedmemore.store.base import StateStore
from feedmemore.store.local import LocalStore


def open_store(settings: Settings) -> StateStore:
    if settings.store_backend == "s3":
        from feedmemore.store.s3 import S3SqliteStore

        if not settings.state_bucket:
            raise ValueError("FMM_STATE_BUCKET tanımlı değil")
        return S3SqliteStore(bucket=settings.state_bucket, key=settings.state_key)
    return LocalStore(db_path=settings.local_db_path, runs_dir=settings.local_runs_dir)


__all__ = ["StateStore", "open_store"]
