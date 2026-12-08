import io

import pytest
from botocore.exceptions import ClientError

from feedmemore.store.local import LocalStore
from feedmemore.store.s3 import ConcurrentWriteError, S3SqliteStore


def test_local_store_roundtrip(tmp_path):
    store = LocalStore(str(tmp_path / "db.sqlite"), str(tmp_path / "runs"))
    with store.session() as q:
        q.mark_urls_sent(["https://a", "https://b"])
        q.upsert_story("s1", "Django 6.1", "dev_tools")
        q.record_run("2026-12-08", "daily", "success", {"n": 1})
        q.record_star_snapshot("o/r", "2026-12-01", 100)
        q.record_star_snapshot("o/r", "2026-12-08", 350)
    with store.session(write=False) as q:
        assert q.known_urls(["https://a", "https://c"]) == {"https://a"}
        assert [s["id"] for s in q.recent_stories()] == ["s1"]
        assert q.run_status("2026-12-08", "daily") == "success"
        assert q.star_delta("o/r", "2026-12-08") == 250
    store.save_artifact("2026-12-08", "x.json", "{}")
    assert (tmp_path / "runs" / "2026-12-08" / "x.json").exists()


def test_readonly_session_does_not_commit(tmp_path):
    store = LocalStore(str(tmp_path / "db.sqlite"), str(tmp_path / "runs"))
    with store.session(write=False) as q:
        q.mark_urls_sent(["https://a"])
    with store.session(write=False) as q:
        assert q.known_urls(["https://a"]) == set()


class FakeS3:
    """Conditional write davranışını taklit eden minimal S3."""

    def __init__(self):
        self.objects: dict[str, tuple[bytes, str]] = {}
        self.version = 0

    def _err(self, code):
        return ClientError({"Error": {"Code": code}}, "op")

    def get_object(self, Bucket, Key):
        if Key not in self.objects:
            raise self._err("NoSuchKey")
        body, etag = self.objects[Key]
        return {"Body": io.BytesIO(body), "ETag": etag}

    def put_object(self, Bucket, Key, Body, IfMatch=None, IfNoneMatch=None):
        current = self.objects.get(Key)
        if IfMatch is not None and (current is None or current[1] != IfMatch):
            raise self._err("PreconditionFailed")
        if IfNoneMatch == "*" and current is not None:
            raise self._err("PreconditionFailed")
        self.version += 1
        self.objects[Key] = (Body, f'"v{self.version}"')


def test_s3_store_persists_between_sessions():
    s3 = FakeS3()
    store = S3SqliteStore("b", "state/db.sqlite", client=s3)
    with store.session() as q:
        q.mark_urls_sent(["https://a"])
    with store.session() as q:
        assert q.known_urls(["https://a"]) == {"https://a"}


def test_s3_store_detects_concurrent_write():
    s3 = FakeS3()
    store = S3SqliteStore("b", "state/db.sqlite", client=s3)
    with store.session() as q:
        q.mark_urls_sent(["https://a"])

    with pytest.raises(ConcurrentWriteError), store.session() as q:
        q.mark_urls_sent(["https://b"])
        # bu session sürerken başka bir yazar dosyayı değiştiriyor
        body, _ = s3.objects["state/db.sqlite"]
        s3.put_object("b", "state/db.sqlite", body)
