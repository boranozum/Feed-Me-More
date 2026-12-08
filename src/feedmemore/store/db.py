"""SQLite şeması ve sorgular. Store backend'inden bağımsızdır."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta

SCHEMA = """
CREATE TABLE IF NOT EXISTS sent_urls (
    url        TEXT PRIMARY KEY,
    sent_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS stories (
    id         TEXT PRIMARY KEY,          -- ör. 2026-12-08-3
    title      TEXT NOT NULL,
    alt_konu   TEXT NOT NULL,
    first_sent TEXT NOT NULL,
    last_sent  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS shown_repos (
    repo       TEXT PRIMARY KEY,          -- owner/name
    shown_at   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS star_snapshots (
    repo       TEXT NOT NULL,
    day        TEXT NOT NULL,             -- YYYY-MM-DD
    stars      INTEGER NOT NULL,
    PRIMARY KEY (repo, day)
);

CREATE TABLE IF NOT EXISTS runs (
    day        TEXT NOT NULL,
    job        TEXT NOT NULL,
    status     TEXT NOT NULL,             -- success | failed
    finished_at TEXT NOT NULL,
    detail     TEXT,
    PRIMARY KEY (day, job)
);
"""


def connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def _now() -> str:
    return datetime.now(UTC).isoformat()


class Queries:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    # --- URL dedup (pre-filter) ---
    def known_urls(self, urls: Iterable[str]) -> set[str]:
        urls = list(urls)
        if not urls:
            return set()
        placeholders = ",".join("?" * len(urls))
        rows = self.conn.execute(
            f"SELECT url FROM sent_urls WHERE url IN ({placeholders})", urls
        ).fetchall()
        return {r["url"] for r in rows}

    def mark_urls_sent(self, urls: Iterable[str]) -> None:
        now = _now()
        self.conn.executemany(
            "INSERT OR IGNORE INTO sent_urls (url, sent_at) VALUES (?, ?)",
            [(u, now) for u in urls],
        )

    # --- Story'ler (ranking'e "son story'ler" olarak gider) ---
    def recent_stories(self, days: int = 14) -> list[dict]:
        since = (datetime.now(UTC) - timedelta(days=days)).isoformat()
        rows = self.conn.execute(
            "SELECT id, title, alt_konu, last_sent FROM stories WHERE last_sent >= ? "
            "ORDER BY last_sent DESC",
            (since,),
        ).fetchall()
        return [dict(r) for r in rows]

    def upsert_story(self, story_id: str, title: str, alt_konu: str) -> None:
        now = _now()
        self.conn.execute(
            "INSERT INTO stories (id, title, alt_konu, first_sent, last_sent) "
            "VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET last_sent = excluded.last_sent, title = excluded.title",
            (story_id, title, alt_konu, now, now),
        )

    # --- Discovery lane ---
    def record_star_snapshot(self, repo: str, day: str, stars: int) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO star_snapshots (repo, day, stars) VALUES (?, ?, ?)",
            (repo, day, stars),
        )

    def star_delta(self, repo: str, day: str, window_days: int = 7) -> int | None:
        start = (datetime.fromisoformat(day) - timedelta(days=window_days)).date().isoformat()
        rows = self.conn.execute(
            "SELECT day, stars FROM star_snapshots WHERE repo = ? AND day BETWEEN ? AND ? "
            "ORDER BY day",
            (repo, start, day),
        ).fetchall()
        if len(rows) < 2:
            return None
        return rows[-1]["stars"] - rows[0]["stars"]

    def was_repo_shown(self, repo: str) -> bool:
        return (
            self.conn.execute("SELECT 1 FROM shown_repos WHERE repo = ?", (repo,)).fetchone()
            is not None
        )

    def mark_repo_shown(self, repo: str) -> None:
        self.conn.execute(
            "INSERT OR IGNORE INTO shown_repos (repo, shown_at) VALUES (?, ?)", (repo, _now())
        )

    # --- Run kayıtları (healthcheck bunu okur) ---
    def record_run(self, day: str, job: str, status: str, detail: dict | None = None) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO runs (day, job, status, finished_at, detail) "
            "VALUES (?, ?, ?, ?, ?)",
            (day, job, status, _now(), json.dumps(detail or {}, ensure_ascii=False)),
        )

    def run_status(self, day: str, job: str) -> str | None:
        row = self.conn.execute(
            "SELECT status FROM runs WHERE day = ? AND job = ?", (day, job)
        ).fetchone()
        return row["status"] if row else None
