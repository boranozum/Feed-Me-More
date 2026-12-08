"""AWS Lambda giriş noktası. Event: {"job": "daily" | "healthcheck"}."""

from __future__ import annotations

import logging

from feedmemore.cli import run_job
from feedmemore.config import Settings

logging.getLogger().setLevel(logging.INFO)

EVENT_TO_JOB = {"daily": "run-daily", "healthcheck": "healthcheck"}


def handler(event, context):
    job = EVENT_TO_JOB.get((event or {}).get("job", ""))
    if job is None:
        raise ValueError(f"bilinmeyen job: {event!r}")
    return run_job(job, Settings.from_env())
