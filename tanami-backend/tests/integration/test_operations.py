"""Running the service: outages, metrics, alerts, error reports and backups (tqa.md 11-12)."""

from __future__ import annotations

import asyncio
import re
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
import sentry_sdk
import yaml
from app.core.metrics import render_metrics
from app.core.monitoring import configure_error_reporting
from app.core.rate_limit import RateLimiter
from app.core.state import AppState
from app.db.session import create_engine, create_session_factory
from app.jobs.scheduler import build_scheduler, run_weather_refresh
from httpx import AsyncClient
from redis.asyncio import Redis
from scripts.db_backup import STAMP, BackupError, Postgres, backup, newest, restore, verify
from sentry_sdk.envelope import Envelope
from sentry_sdk.transport import Transport
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.helpers import (
    FakeWeather,
    auth_headers,
    create_farm,
    create_plant,
    register,
    upload_scan,
)

ROOT = Path(__file__).resolve().parents[2]
ME = "/api/v1/users/me"


@pytest.mark.parametrize("service", ["redis", "database"])
async def test_an_outage_is_503_and_recovers(
    client: AsyncClient, state: AppState, service: str
) -> None:
    headers = auth_headers(await register(client))
    healthy = (state.redis, state.rate_limiter, state.session_factory, state.engine)

    if service == "redis":
        state.redis = Redis.from_url("redis://127.0.0.1:1/0", decode_responses=True)
        state.rate_limiter = RateLimiter(state.redis)
    else:
        dead = "postgresql+asyncpg://nobody:x@127.0.0.1:1/none"
        state.engine = create_engine(state.settings.model_copy(update={"database_url": dead}))
        state.session_factory = create_session_factory(state.engine)

    response = await client.get(ME, headers=headers)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "service_unavailable"
    assert response.headers["Retry-After"] == "10"
    assert (await client.get("/readyz")).status_code == 503
    assert (await client.get("/health")).status_code == 200

    state.redis, state.rate_limiter, state.session_factory, state.engine = healthy
    assert (await client.get(ME, headers=headers)).status_code == 200


async def test_requests_are_counted_by_route_template(client: AsyncClient) -> None:
    headers = auth_headers(await register(client))
    secret_id = str(uuid4())
    await client.get(f"/api/v1/plants/{secret_id}", headers=headers)
    await client.request("DIBUAT-BUAT", "/api/v1/plants")
    exposed = (await client.get("/metrics")).text
    assert 'backend_http_requests_total{method="GET",route="/plants/{plant_id}",status="404"}' in (
        exposed
    )
    assert secret_id not in exposed
    assert "DIBUAT-BUAT" not in exposed


def test_alert_rules_use_metrics_that_exist(state: AppState) -> None:
    build_scheduler(state)
    exposed = render_metrics().decode()
    rules = yaml.safe_load((ROOT / "ops/prometheus-alerts.yml").read_text(encoding="utf-8"))
    for rule in rules["groups"][0]["rules"]:
        for name in re.findall(r"backend_\w+", rule["expr"]):
            assert re.search(rf"^# TYPE {re.sub('_(bucket|total)$', '', name)}", exposed, re.M), (
                name
            )
    # Present at zero, so that the first failure already counts as an increase.
    assert 'backend_job_runs_total{job="fetch_weather",result="error"}' in exposed
    assert 'backend_job_runs_total{job="decay_health",result="error"}' in exposed


async def test_bmkg_outage_is_remembered_and_counted(
    client: AsyncClient, state: AppState, weather: FakeWeather
) -> None:
    headers = auth_headers(await register(client))
    farm = await create_farm(client, headers)
    url = f"/api/v1/farms/{farm['id']}/weather"
    weather.fail = True
    weather.calls.clear()

    for _ in range(3):
        assert (await client.get(url, headers=headers)).status_code == 503
    assert len(weather.calls) == 1, "satu permintaan menunggu BMKG, bukan semuanya"

    def failures() -> float:
        found = re.search(
            r'backend_job_runs_total\{job="fetch_weather",result="error"\} (\S+)',
            render_metrics().decode(),
        )
        return float(found[1]) if found else 0.0

    before = failures()
    await run_weather_refresh(state)
    assert failures() == before + 1

    # The scheduled job ignores the pause, and its forecast ends the outage.
    weather.fail = False
    await run_weather_refresh(state)
    assert (await client.get(url, headers=headers)).status_code == 200


async def test_one_village_asks_bmkg_once(client: AsyncClient, weather: FakeWeather) -> None:
    headers = auth_headers(await register(client))
    farm = await create_farm(client, headers)
    weather.calls.clear()
    url = f"/api/v1/farms/{farm['id']}/weather"
    responses = await asyncio.gather(*(client.get(url, headers=headers) for _ in range(8)))
    assert [response.status_code for response in responses] == [200] * 8
    assert len(weather.calls) == 1


class CapturingTransport(Transport):
    def __init__(self) -> None:
        super().__init__()
        self.sent: list[str] = []

    def capture_envelope(self, envelope: Envelope) -> None:
        self.sent.append(envelope.serialize().decode())


@pytest.fixture
def sentry(state: AppState) -> Iterator[CapturingTransport]:
    transport = CapturingTransport()
    settings = state.settings.model_copy(update={"sentry_dsn": "https://kunci@sentry.invalid/1"})
    assert configure_error_reporting(settings, transport=transport)
    yield transport
    sentry_sdk.get_global_scope().set_client(None)


async def test_error_reports_carry_no_user_data(
    client: AsyncClient,
    state: AppState,
    sentry: CapturingTransport,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tokens = await register(client)
    headers = auth_headers(tokens)
    plant = await create_plant(client, headers, (await create_farm(client, headers))["id"])
    private = uuid4().hex

    async def broken_put(*_: object) -> None:
        raise RuntimeError(private)

    monkeypatch.setattr(state.storage, "put", broken_put)
    response = await upload_scan(client, headers, plant_id=plant["id"])
    assert response.status_code == 500
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.json()["error"]["request_id"] == response.headers["X-Request-ID"]
    assert private not in response.text

    (report,) = sentry.sent
    assert "RuntimeError" in report
    assert response.headers["X-Request-ID"] in report
    for leak in (private, tokens["access_token"], "@example.com", "petani", "Authorization"):
        assert leak not in report, leak


def test_error_reporting_is_off_without_a_dsn(state: AppState) -> None:
    assert not configure_error_reporting(state.settings)


def test_backup_is_restorable_and_old_ones_are_pruned(
    clean_db: AsyncEngine, database_url: str, tmp_path: Path
) -> None:
    import pgserver

    tools = Path(pgserver.__file__).parent / "pginstall" / "bin"
    pg = Postgres(database_url, tools)
    now = datetime.now(UTC)
    expired = tmp_path / (now - timedelta(days=8)).strftime(STAMP)
    recent = tmp_path / (now - timedelta(days=6)).strftime(STAMP)
    manual = tmp_path / "tanami-sebelum-rilis.dump"
    for file in (expired, recent, manual):
        file.write_bytes(b"lama")

    made = backup(pg, tmp_path, keep_days=7, now=now)
    assert newest(tmp_path) == made
    assert not expired.exists()
    assert recent.exists()
    assert manual.exists()

    counts = verify(pg, made)
    assert counts["diseases"][0] == counts["diseases"][1] > 0
    assert all(live == copy for live, copy in counts.values())

    # Never over a database that already exists, and a broken file is noticed.
    with pytest.raises(BackupError, match="already exists"):
        restore(pg, made, pg.database)
    with pytest.raises(BackupError, match="pg_restore"):
        verify(pg, recent)
    leftovers = pg.query("postgres", "SELECT datname FROM pg_database WHERE datname ~ '_drill_'")
    assert leftovers == []


def test_a_failed_backup_leaves_no_file(tmp_path: Path) -> None:
    import pgserver

    tools = Path(pgserver.__file__).parent / "pginstall" / "bin"
    pg = Postgres("postgresql+asyncpg://nobody:x@127.0.0.1:1/none", tools)
    with pytest.raises(BackupError, match="pg_dump"):
        backup(pg, tmp_path, keep_days=7)
    assert list(tmp_path.iterdir()) == []
