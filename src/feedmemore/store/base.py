"""Store arayüzü: SQLite bağlantısını açar/kapatır ve run artifact'lerini saklar."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from feedmemore.store.db import Queries


class StateStore(ABC):
    """Kullanım:

    with store.session() as q:
        q.known_urls(...)
        ...
    # session başarıyla biterse değişiklikler kalıcı hale gelir (S3'te: If-Match ile upload)
    """

    @abstractmethod
    def session(self, write: bool = True) -> Any:  # context manager -> Queries
        ...

    @abstractmethod
    def save_artifact(self, day: str, name: str, content: str) -> None:
        """runs/YYYY-MM-DD/<name> altına debug/tuning artifact'i yazar."""


__all__ = ["Queries", "StateStore"]
