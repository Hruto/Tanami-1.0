"""Error reporting to Sentry (tqa.md 12). Off unless ``TANAMI_SENTRY_DSN`` is set.

Sentry is a third party, so a report carries only what is needed to find the
bug: exception type, stack trace, request id, release and environment. Exception
*messages* are dropped because database and validation errors quote user input
(TQA 12: no personal data in logs); the full record is in our own log under the
same request id. The SDK's automatic integrations stay off for the same reason:
they would attach headers, URLs and log lines.
"""

from __future__ import annotations

import sentry_sdk
from sentry_sdk.transport import Transport
from sentry_sdk.types import Event, Hint

from app import __version__
from app.core.config import Settings
from app.core.context import get_request_id


def _strip_messages(event: Event, _: Hint) -> Event:
    for entry in event.get("exception", {}).get("values", []):
        entry["value"] = ""
    return event


def configure_error_reporting(settings: Settings, *, transport: Transport | None = None) -> bool:
    """Start the client; ``False`` when no DSN is configured."""
    if not settings.sentry_dsn:
        return False
    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        environment=settings.app_env,
        release=f"{settings.service_name}@{__version__}",
        default_integrations=False,
        send_default_pii=False,
        include_local_variables=False,
        max_breadcrumbs=0,
        before_send=_strip_messages,
        transport=transport,
    )
    return True


def report_exception(exc: BaseException, *, job: str | None = None) -> None:
    """Send one unexpected failure. Does nothing when reporting is off."""
    with sentry_sdk.new_scope() as scope:
        request_id = get_request_id()
        if request_id:
            scope.set_tag("request_id", request_id)
        if job:
            scope.set_tag("job", job)
        scope.capture_exception(exc)


def flush_reports() -> None:
    sentry_sdk.flush(timeout=2.0)
