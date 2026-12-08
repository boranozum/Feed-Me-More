"""AWS için: SQLite dosyası S3'te durur.

Akış: GetObject -> /tmp -> pipeline -> PutObject(If-Match=<ETag>).
Arada başka bir yazma olduysa S3 412 döner ve dosyanın üzerine yazılmaz.
Lambda'nın reserved concurrency = 1 ayarı birinci koruma, If-Match ikinci korumadır.
"""

from __future__ import annotations

import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

from feedmemore.store.base import StateStore
from feedmemore.store.db import Queries, connect


class ConcurrentWriteError(RuntimeError):
    """State dosyası bu çalışma sırasında başka biri tarafından değiştirildi."""


class S3SqliteStore(StateStore):
    def __init__(self, bucket: str, key: str, client=None):
        self.bucket = bucket
        self.key = key
        self.s3 = client or boto3.client("s3")

    def _download(self, target: Path) -> str | None:
        """Dosyayı indirir ve ETag'ini döner. Dosya yoksa (ilk çalışma) None döner."""
        try:
            obj = self.s3.get_object(Bucket=self.bucket, Key=self.key)
        except ClientError as e:
            if e.response["Error"]["Code"] in {"NoSuchKey", "404"}:
                return None
            raise
        target.write_bytes(obj["Body"].read())
        return obj["ETag"]

    def _upload(self, source: Path, etag: str | None) -> None:
        kwargs = {"Bucket": self.bucket, "Key": self.key, "Body": source.read_bytes()}
        if etag:
            kwargs["IfMatch"] = etag
        else:
            kwargs["IfNoneMatch"] = "*"  # ilk yazma: dosya hâlâ yoksa yaz
        try:
            self.s3.put_object(**kwargs)
        except ClientError as e:
            if e.response["Error"]["Code"] in {
                "PreconditionFailed",
                "412",
                "ConditionalRequestConflict",
                "409",
            }:
                raise ConcurrentWriteError(
                    f"s3://{self.bucket}/{self.key} bu çalışma sırasında değişti; yazılmadı"
                ) from e
            raise

    @contextmanager
    def session(self, write: bool = True) -> Iterator[Queries]:
        with tempfile.TemporaryDirectory() as tmp:
            local = Path(tmp) / "feedmemore.sqlite"
            etag = self._download(local)
            conn = connect(str(local))
            try:
                yield Queries(conn)
                conn.commit()
            except Exception:
                conn.rollback()
                conn.close()
                raise
            conn.close()
            if write:
                self._upload(local, etag)

    def save_artifact(self, day: str, name: str, content: str) -> None:
        self.s3.put_object(
            Bucket=self.bucket,
            Key=f"runs/{day}/{name}",
            Body=content.encode("utf-8"),
        )
