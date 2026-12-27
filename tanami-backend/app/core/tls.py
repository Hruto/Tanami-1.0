"""TLS trust for calls to public APIs (BMKG, FCM)."""

from __future__ import annotations

import ssl

import certifi


def public_ssl_context() -> ssl.SSLContext:
    """Verify against the operating system's store plus the certifi bundle.

    httpx trusts certifi alone, so on a machine where an antivirus or a campus
    proxy re-signs HTTPS every call fails even though the system trusts it.
    Slim containers can lack a system store, which is why certifi stays.
    Verification is never turned off.
    """
    context = ssl.create_default_context()
    context.load_verify_locations(cafile=certifi.where())
    return context
