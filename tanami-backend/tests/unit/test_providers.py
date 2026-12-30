"""HTTP providers against ``httpx.MockTransport``: no network, real clients."""

from __future__ import annotations

import json
import ssl
from typing import Any

import httpx
import pytest
from app.core.config import Settings
from app.core.errors import InvalidImage, ServiceUnavailable, ValidationError
from app.core.tls import public_ssl_context
from app.providers.push import FcmV1PushProvider, PushOutcome
from app.providers.vision import VisionClient
from app.providers.weather import BmkgWeatherProvider
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa


def settings(**overrides: Any) -> Settings:
    return Settings(_env_file=None, vision_retries=2, **overrides)  # type: ignore[call-arg]


def credentials() -> dict[str, str]:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
    return {"project_id": "tanami-test", "client_email": "svc@test.iam", "private_key": pem}


async def test_fcm_v1_sends_and_caches_token() -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        if request.url.host == "oauth2.googleapis.com":
            return httpx.Response(200, json={"access_token": "tok", "expires_in": 3600})
        body = json.loads(request.content)
        assert request.headers["Authorization"] == "Bearer tok"
        assert body["message"]["data"]["reminder_id"] == "r1"
        return httpx.Response(200, json={"name": "projects/x/messages/1"})

    provider = FcmV1PushProvider(credentials(), transport=httpx.MockTransport(handler))
    assert await provider.send(token="device", data={"reminder_id": "r1"}) is PushOutcome.SENT
    assert await provider.send(token="device", data={"reminder_id": "r1"}) is PushOutcome.SENT
    assert calls.count("/token") == 1
    await provider.aclose()


async def test_fcm_v1_reports_unregistered_tokens() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "oauth2.googleapis.com":
            return httpx.Response(200, json={"access_token": "tok", "expires_in": 3600})
        return httpx.Response(
            404,
            json={"error": {"status": "NOT_FOUND", "details": [{"errorCode": "UNREGISTERED"}]}},
        )

    provider = FcmV1PushProvider(credentials(), transport=httpx.MockTransport(handler))
    assert await provider.send(token="gone", data={}) is PushOutcome.INVALID_TOKEN


async def test_fcm_v1_server_error_is_failed_not_invalid() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "oauth2.googleapis.com":
            return httpx.Response(200, json={"access_token": "tok", "expires_in": 3600})
        return httpx.Response(503, json={"error": {"status": "UNAVAILABLE"}})

    provider = FcmV1PushProvider(credentials(), transport=httpx.MockTransport(handler))
    assert await provider.send(token="t", data={}) is PushOutcome.FAILED


def vision_ok() -> dict[str, Any]:
    return {
        "data": {
            "type": "disease",
            "status": "confident",
            "model_version": "disease-mango-v0.1.0",
            "commodity_code": "mango",
            "confidence": 0.9,
            "quality": {"blur": "ok", "brightness": "ok"},
            "result": {"top": None, "alternatives": [], "is_healthy": None, "severity": None},
            "inference_ms": 10,
        }
    }


async def predict(client: VisionClient) -> Any:
    return await client.predict(
        scan_type="disease",
        image=b"x",
        content_type="image/jpeg",
        client_uuid="u",
        commodity_code="mango",
    )


async def test_vision_retries_503_then_succeeds() -> None:
    attempts = iter([503, 200])

    def handler(request: httpx.Request) -> httpx.Response:
        status = next(attempts)
        return httpx.Response(status, json=vision_ok() if status == 200 else {})

    client = VisionClient(settings(), transport=httpx.MockTransport(handler))
    assert (await predict(client)).model_version == "disease-mango-v0.1.0"


async def test_vision_slow_failure_is_not_sent_again(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = [0.0]
    monkeypatch.setattr("app.providers.vision.monotonic", lambda: clock[0])
    seen = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal seen
        seen += 1
        clock[0] += 15
        raise httpx.ReadTimeout("model masih bekerja", request=request)

    client = VisionClient(settings(), transport=httpx.MockTransport(handler))
    with pytest.raises(ServiceUnavailable):
        await predict(client)
    assert seen == 1


async def test_vision_4xx_is_not_retried() -> None:
    seen = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal seen
        seen += 1
        return httpx.Response(422, json={"error": {"code": "invalid_image"}})

    client = VisionClient(settings(), transport=httpx.MockTransport(handler))
    with pytest.raises(InvalidImage):
        await predict(client)
    assert seen == 1


async def test_vision_exhausted_and_bad_payload_are_503() -> None:
    down = VisionClient(settings(), transport=httpx.MockTransport(lambda r: httpx.Response(503)))
    with pytest.raises(ServiceUnavailable):
        await predict(down)
    garbled = VisionClient(
        settings(), transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"x": 1}))
    )
    with pytest.raises(ServiceUnavailable):
        await predict(garbled)


async def test_bmkg_provider_maps_failures_to_503() -> None:
    provider = BmkgWeatherProvider(
        settings(), transport=httpx.MockTransport(lambda r: httpx.Response(500))
    )
    with pytest.raises(ServiceUnavailable):
        await provider.fetch("31.71.01.1001")
    empty = BmkgWeatherProvider(
        settings(), transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"data": []}))
    )
    with pytest.raises(ServiceUnavailable):
        await empty.fetch("31.71.01.1001")


async def test_vision_names_a_commodity_without_a_model() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        error = {"code": "validation_error", "details": {"field": "commodity_code"}}
        return httpx.Response(400, json={"error": error})

    client = VisionClient(settings(), transport=httpx.MockTransport(handler))
    with pytest.raises(ValidationError, match="belum tersedia"):
        await client.predict(
            scan_type="disease",
            image=b"x",
            content_type="image/jpeg",
            client_uuid="u",
            commodity_code="citrus",
        )


def fcm_reply(status: int, error: dict[str, Any]) -> FcmV1PushProvider:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "oauth2.googleapis.com":
            return httpx.Response(200, json={"access_token": "tok", "expires_in": 3600})
        return httpx.Response(status, json={"error": error})

    return FcmV1PushProvider(credentials(), transport=httpx.MockTransport(handler))


FCM_INVALID = {
    "@type": "type.googleapis.com/google.firebase.fcm.v1.FcmError",
    "errorCode": "INVALID_ARGUMENT",
}
BAD_FIELD = {
    "@type": "type.googleapis.com/google.rpc.BadRequest",
    "fieldViolations": [{"field": "message.data[0].value", "description": "Invalid value"}],
}


@pytest.mark.parametrize(
    ("status", "details", "expected"),
    [
        (400, [FCM_INVALID], PushOutcome.INVALID_TOKEN),
        # Our payload is at fault: the device must survive.
        (400, [BAD_FIELD], PushOutcome.FAILED),
        (400, [FCM_INVALID, BAD_FIELD], PushOutcome.FAILED),
        # Credentials of another Firebase project: every device would be wiped.
        (403, [{"errorCode": "SENDER_ID_MISMATCH"}], PushOutcome.FAILED),
        (404, [], PushOutcome.FAILED),
    ],
)
async def test_fcm_v1_only_drops_tokens_fcm_calls_dead(
    status: int, details: list[dict[str, Any]], expected: PushOutcome
) -> None:
    provider = fcm_reply(status, {"status": "INVALID_ARGUMENT", "details": details})
    assert await provider.send(token="t", data={}) is expected


def bmkg_live_shape() -> dict[str, Any]:
    """Trimmed copy of a real reply (2026-12-27): no ``tp`` field any more."""
    slot = {
        "datetime": "2026-12-28T00:00:00Z",
        "t": 27,
        "tcc": 100,
        "weather": 61,
        "weather_desc": "Hujan Ringan",
        "wd": "SW",
        "ws": 6.1,
        "hu": 88,
        "local_datetime": "2026-12-28 07:00:00",
    }
    return {"lokasi": {"adm4": "31.71.01.1001"}, "data": [{"lokasi": {}, "cuaca": [[slot]]}]}


async def test_bmkg_provider_reads_the_current_endpoint() -> None:
    urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        urls.append(str(request.url))
        return httpx.Response(200, json=bmkg_live_shape())

    provider = BmkgWeatherProvider(settings(), transport=httpx.MockTransport(handler))
    forecast = await provider.fetch("31.71.01.1001")
    assert urls == ["https://www.bmkg.go.id/publik/cuaca/31.71.01.1001"]
    slot = forecast.days[0].slots[0]
    assert (slot.temperature_c, slot.weather_desc) == (27.0, "Hujan Ringan")
    assert slot.precipitation_mm is None


async def test_bmkg_provider_follows_a_moved_endpoint() -> None:
    """BMKG answered 301 at the old address and every forecast failed."""

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.startswith("/publik/cuaca/"):
            return httpx.Response(301, headers={"Location": "https://www.bmkg.go.id/baru"})
        return httpx.Response(200, json=bmkg_live_shape())

    provider = BmkgWeatherProvider(settings(), transport=httpx.MockTransport(handler))
    assert (await provider.fetch("31.71.01.1001")).days


def test_public_tls_context_keeps_verification_on() -> None:
    context = public_ssl_context()
    assert context.verify_mode is ssl.CERT_REQUIRED and context.check_hostname is True
