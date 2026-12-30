"""Prometheus metrics.

Only aggregate counters and histograms. User id, request id, image content and
anything else personal never become a label (TQA 12).
"""

from __future__ import annotations

import os

from prometheus_client import CollectorRegistry, Counter, Histogram, generate_latest, multiprocess

HTTP_REQUESTS = Counter(
    "backend_http_requests_total",
    "Requests by method, route template and status code.",
    labelnames=("method", "route", "status"),
)

HTTP_LATENCY = Histogram(
    "backend_http_request_duration_seconds",
    "Request handling time by method and route template.",
    labelnames=("method", "route"),
    buckets=(0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.0, 3.0, 5.0, 10.0),
)

SCANS_TOTAL = Counter(
    "backend_scans_total",
    "Scan requests by type and resulting status.",
    labelnames=("scan_type", "status"),
)

SCAN_LATENCY = Histogram(
    "backend_scan_duration_seconds",
    "End-to-end scan handling time, including the vision call.",
    labelnames=("scan_type",),
    buckets=(0.1, 0.25, 0.5, 1.0, 2.0, 3.0, 5.0, 8.0, 13.0),
)

VISION_ERRORS = Counter(
    "backend_vision_errors_total",
    "Vision calls that failed, by reason.",
    labelnames=("reason",),
)

JOB_RUNS = Counter(
    "backend_job_runs_total",
    "Scheduled job outcomes.",
    labelnames=("job", "result"),
)

REMINDERS_CREATED = Counter(
    "backend_reminders_created_total",
    "Reminders created, by type.",
    labelnames=("type",),
)

PUSHES_SENT = Counter(
    "backend_pushes_sent_total",
    "Push notifications dispatched, by channel result.",
    labelnames=("result",),
)


def render_metrics() -> bytes:
    """Text exposition; sums every worker when uvicorn runs more than one.

    ``PROMETHEUS_MULTIPROC_DIR`` is the client library's own switch: with it each
    worker writes to shared files, without it a scrape would only see the worker
    that happened to answer.
    """
    if not os.environ.get("PROMETHEUS_MULTIPROC_DIR"):
        return generate_latest()
    registry = CollectorRegistry()
    multiprocess.MultiProcessCollector(registry)  # type: ignore[no-untyped-call]
    return generate_latest(registry)
