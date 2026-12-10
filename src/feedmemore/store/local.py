"""Lokal geliştirme ve home lab için: SQLite dosyası diskte durur."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from feedmemore.store.base import StateStore
from feedmemore.store.db import Queries, connect


class LocalStore(StateStore):
    def __init__(self, db_path: str, runs_dir: str):
        self.db_path = Path(db_path)
        self.runs_dir = Path(runs_dir)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def session(self, write: bool = True) -> Iterator[Queries]:
        conn = connect(str(self.db_path))
        try:
            yield Queries(conn)
            if write:
                conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def save_artifact(self, day: str, name: str, content: str) -> None:
        target = self.runs_dir / day / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
